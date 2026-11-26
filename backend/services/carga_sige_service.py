# -*- coding: utf-8 -*-
"""Módulo de carga SIGE (solo TI): trabajos en segundo plano sobre los archivos que se suben desde la pantalla.

Flujo: crear trabajo -> subir archivos -> analizar (clasifica por colegio y SIMULA con datos reales, sin guardar)
-> aplicar por colegio -> (opcional) revertir una carga. La lógica de datos vive en el paquete `etl`
(plan_carga.py / cargar.py); aquí solo hay archivos, estado y permisos. Diseño: .kiro/steering/19-modulo-carga-sige.md
"""
import csv
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

from fastapi import HTTPException

import config
import roles
from database import get_db_connection
from etl import cargar as etl_cargar
from etl.extraer_planilla import leer_planilla
from etl.extraer_sige import _leer_archivo

RAIZ = Path(getattr(config, "CARGA_SIGE_DIR", "") or (Path(tempfile.gettempdir()) / "rgm_carga_sige"))
LIMITE_BYTES = 15 * 1024 * 1024
VIGENCIA_HORAS = 48
MIN_COLEGIOS_PARA_TODOS = 3          # "aplicar varios a la vez" se habilita tras 3 colegios aplicados sin problemas
COINCIDENCIA_MINIMA = 0.30           # una planilla se asigna al colegio cuyos RUT SIGE contienen al menos 30% de los suyos
EN_CURSO = ("CLASIFICANDO", "ANALIZANDO", "APLICANDO")
_ID = re.compile(r"^[0-9a-f]{32}$")
_RBD = re.compile(r"^\d{1,8}$")
_ocupado = threading.Lock()          # un solo proceso de carga a la vez
_estado_lock = threading.RLock()


# ------------------------------------------------------------------ permisos
def permitido(usuario: dict) -> bool:
    """Solo los correos de TI autorizados (config.CARGA_SIGE_USUARIOS) con rol SLEP."""
    return str((usuario or {}).get("sub", "")).strip().lower() in config.CARGA_SIGE_USUARIOS and roles.es_slep((usuario or {}).get("rol"))


def colegios_aplicados() -> int:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(DISTINCT id_establecimiento) FROM sige_carga WHERE estado = 'COMPLETADA' AND revierte_a IS NULL")
        return cur.fetchone()[0]
    finally:
        conn.close()


def info_permiso(usuario: dict) -> dict:
    if not permitido(usuario):
        return {"permitido": False}
    n = colegios_aplicados()
    return {"permitido": True, "colegios_aplicados": n, "minimo_para_todos": MIN_COLEGIOS_PARA_TODOS,
            "puede_aplicar_todos": n >= MIN_COLEGIOS_PARA_TODOS}


# ------------------------------------------------------------------ estado del trabajo (en disco: sobrevive a un reinicio)
def _dir(id_trabajo: str) -> Path:
    if not _ID.match(id_trabajo or ""):
        raise HTTPException(status_code=404, detail="Trabajo no encontrado")
    return RAIZ / id_trabajo


def leer_estado(id_trabajo: str) -> dict:
    ruta = _dir(id_trabajo) / "estado.json"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail="Trabajo no encontrado")
    with _estado_lock:
        return json.loads(ruta.read_text(encoding="utf-8"))


def _mutar(id_trabajo: str, fn):
    with _estado_lock:
        ruta = _dir(id_trabajo) / "estado.json"
        est = json.loads(ruta.read_text(encoding="utf-8"))
        fn(est)
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(est, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, ruta)
        return est


def obtener_trabajo(id_trabajo: str) -> dict:
    est = leer_estado(id_trabajo)
    if est["estado"] in EN_CURSO and not _ocupado.locked():       # el servidor se reinició a mitad del proceso
        def reparar(e):
            for c in e["colegios"].values():
                if c["estado"] in ("ANALIZANDO", "APLICANDO"):
                    c["estado"], c["error"] = "ERROR", "El proceso se interrumpió (reinicio del servidor); la transacción se deshizo"
            e["estado"] = "LISTO" if e["estado"] == "APLICANDO" else "ERROR"
            e["mensaje"] = "El proceso se interrumpió. " + ("Puedes volver a aplicar." if e["estado"] == "LISTO" else "Vuelve a subir los archivos.")
        est = _mutar(id_trabajo, reparar)
    return est


def limpiar_antiguos():
    if not RAIZ.exists():
        return
    limite = time.time() - VIGENCIA_HORAS * 3600
    for d in RAIZ.iterdir():
        try:
            if d.is_dir() and _ID.match(d.name) and (d / "estado.json").exists() and (d / "estado.json").stat().st_mtime < limite:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def crear_trabajo(usuario: dict) -> dict:
    limpiar_antiguos()
    id_trabajo = uuid.uuid4().hex
    (RAIZ / id_trabajo / "in").mkdir(parents=True, exist_ok=True)
    est = {"id": id_trabajo, "creado": time.strftime("%Y-%m-%d %H:%M:%S"), "usuario": usuario.get("sub"), "estado": "SUBIENDO",
           "anio": None, "archivos": [], "colegios": {}, "progreso": {"hecho": 0, "total": 0, "actual": ""}, "mensaje": ""}
    (RAIZ / id_trabajo / "estado.json").write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    return est


def guardar_archivo(id_trabajo: str, nombre: str, contenido: bytes) -> dict:
    est = leer_estado(id_trabajo)
    if est["estado"] != "SUBIENDO":
        raise HTTPException(status_code=409, detail="Este trabajo ya no admite más archivos. Crea uno nuevo.")
    ext = Path(nombre or "").suffix.lower()
    if ext not in (".xls", ".xlsx"):
        raise HTTPException(status_code=400, detail=f"'{nombre}': solo se aceptan nóminas SIGE (.xls) y planillas del colegio (.xlsx)")
    if not contenido:
        raise HTTPException(status_code=400, detail=f"'{nombre}' está vacío")
    if len(contenido) > LIMITE_BYTES:
        raise HTTPException(status_code=413, detail=f"'{nombre}' supera el máximo de {LIMITE_BYTES // 1024 // 1024} MB")
    limpio = re.sub(r"[^\w.\- ()]", "_", Path(nombre).name)[:120]
    guardado = f"{len(est['archivos']) + 1:03d}_{limpio}"
    (_dir(id_trabajo) / "in" / guardado).write_bytes(contenido)
    ficha = {"nombre": Path(nombre).name, "guardado": guardado, "tipo": "SIGE" if ext == ".xls" else "PLANILLA",
             "tam": len(contenido), "estado": "SUBIDO", "rbd": None, "motivo": ""}
    _mutar(id_trabajo, lambda e: e["archivos"].append(ficha))
    return ficha


# ------------------------------------------------------------------ segundo plano
def _lanzar(fn, *args, antes=None):
    """Ejecuta fn en un hilo. `antes` corre con el candado ya tomado y antes de lanzar el hilo (para fijar el estado sin carreras)."""
    if not _ocupado.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Hay otro proceso de carga en curso. Espera a que termine.")
    try:
        if antes:
            antes()
    except BaseException:
        _ocupado.release()
        raise

    def correr():
        try:
            fn(*args)
        finally:
            _ocupado.release()
    threading.Thread(target=correr, daemon=True).start()


def iniciar_analisis(id_trabajo: str, usuario: dict) -> dict:
    est = leer_estado(id_trabajo)
    if est["estado"] != "SUBIENDO" or not est["archivos"]:
        raise HTTPException(status_code=409, detail="Sube al menos un archivo antes de analizar")
    _lanzar(_flujo_analisis, id_trabajo, usuario.get("sub"),
            antes=lambda: _mutar(id_trabajo, lambda e: e.update(estado="CLASIFICANDO", mensaje="Identificando el colegio de cada archivo...")))
    return leer_estado(id_trabajo)


def _flujo_analisis(id_trabajo, correo):
    try:
        _clasificar(id_trabajo)
        _analizar(id_trabajo, correo)
        _mutar(id_trabajo, lambda e: e.update(estado="LISTO", mensaje="Análisis listo. Revisa cada colegio y aplica."))
    except BaseException as ex:
        _mutar(id_trabajo, lambda e: e.update(estado="ERROR", mensaje=f"{type(ex).__name__}: {ex}"[:500]))


def _clasificar(id_trabajo):
    """Identifica el colegio (RBD) y año de cada nómina SIGE por su contenido, y asigna cada planilla al colegio con el que
    comparte más RUT. Deja los archivos ordenados en colegios/<rbd>/ para que el ETL los trabaje como siempre."""
    est = leer_estado(id_trabajo)
    d = _dir(id_trabajo)
    base = d / "colegios"
    shutil.rmtree(base, ignore_errors=True)
    archivos = est["archivos"]
    claves_por_rbd, anios = defaultdict(set), Counter()
    for a in (x for x in archivos if x["tipo"] == "SIGE"):
        por_clave, _crudo, inf = _leer_archivo(d / "in" / a["guardado"])
        filas = [f for lista in por_clave.values() for f in lista]
        rbd = Counter(f["rbd"] for f in filas if _RBD.match(f["rbd"] or "")).most_common(1)
        if not filas or not rbd:
            a.update(estado="NO_VALIDO", motivo=inf.get("motivo") or "no trae RBD ni alumnos: ¿es una nómina SIGE?")
            continue
        anio = Counter(f["anio"] for f in filas if (f["anio"] or "").isdigit()).most_common(1)
        a.update(estado="OK", rbd=rbd[0][0], alumnos=len(por_clave), codigos=inf["codigos"], anio=int(anio[0][0]) if anio else None)
        anios[a["anio"]] += 1
        claves_por_rbd[a["rbd"]] |= set(por_clave)
    for a in (x for x in archivos if x["tipo"] == "PLANILLA"):
        P, inf = leer_planilla(d / "in" / a["guardado"])
        if not P:
            a.update(estado="NO_VALIDO", motivo=inf.get("motivo") or "no se pudo leer la planilla")
            continue
        ks = set(P)
        mejor = max(claves_por_rbd, key=lambda r: len(ks & claves_por_rbd[r]), default=None)
        cobertura = len(ks & claves_por_rbd[mejor]) / len(ks) if mejor else 0
        if cobertura >= COINCIDENCIA_MINIMA:
            a.update(estado="OK", rbd=mejor, alumnos=len(P), coincidencia=round(cobertura, 2))
        else:
            a.update(estado="SIN_COLEGIO", alumnos=len(P),
                     motivo=f"solo {cobertura:.0%} de sus RUT están en las nóminas SIGE subidas: sube también la nómina de su colegio")
    colegios = {}
    for a in archivos:
        if a.get("estado") == "OK":
            destino = base / a["rbd"]
            destino.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "in" / a["guardado"], destino / a["guardado"])
            c = colegios.setdefault(a["rbd"], {"estado": "PENDIENTE", "nombre": None, "archivos_sige": [], "planilla": None,
                                              "resumen": None, "id_carga": None, "aplicado": None, "error": None})
            if a["tipo"] == "SIGE":
                c["archivos_sige"].append(a["nombre"])
            else:
                c["planilla"] = a["nombre"]
    if not colegios:
        raise ValueError("Ninguno de los archivos subidos es una nómina SIGE válida")
    anio = anios.most_common(1)[0][0] if anios else None
    if anio is None:
        raise ValueError("No se pudo determinar el año escolar de las nóminas")
    _mutar(id_trabajo, lambda e: e.update(archivos=archivos, colegios=colegios, anio=anio,
                                          progreso={"hecho": 0, "total": len(colegios), "actual": ""}))


def _nombres_colegios(rbds):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT rbd, nombre FROM matriculas.establecimiento WHERE rbd = ANY(%s)", (list(rbds),))
        return {r: n for r, n in cur.fetchall()}
    finally:
        conn.close()


def _resumen(r) -> dict:
    return {"plan": r["stats"]["ops"], "revisar": r["stats"]["revisar"], "protegido": r["stats"]["protegido"],
            "cambios": r["cambios"], "avisos": r["avisos"], "info": r.get("info", {}), "segundos": r["seg"]}


def _analizar(id_trabajo, correo):
    """SIMULA la carga de cada colegio con los datos reales (ejecuta el SQL y deshace la transacción)."""
    est = leer_estado(id_trabajo)
    d = _dir(id_trabajo)
    base, salida, anio = d / "colegios", d / "salida", est["anio"]
    nombres = _nombres_colegios(est["colegios"])
    cross = etl_cargar.indice_vigentes_sige(base, anio)
    _mutar(id_trabajo, lambda e: e.update(estado="ANALIZANDO", mensaje="Simulando la carga con los datos reales (no se guarda nada)..."))
    for i, rbd in enumerate(sorted(est["colegios"], key=lambda x: (len(x), x)), start=1):
        _mutar(id_trabajo, lambda e: (e["colegios"][rbd].update(estado="ANALIZANDO", nombre=nombres.get(rbd)),
                                      e["progreso"].update(hecho=i - 1, actual=rbd)))
        if rbd not in nombres:
            _mutar(id_trabajo, lambda e: e["colegios"][rbd].update(estado="ERROR", error=f"El RBD {rbd} no existe en el sistema"))
            continue
        try:
            r = etl_cargar.procesar_colegio(rbd, anio, base, correo, False, cross, salida, False)
            _mutar(id_trabajo, lambda e: e["colegios"][rbd].update(estado="ANALIZADO", resumen=_resumen(r)))
        except (Exception, SystemExit) as ex:
            _mutar(id_trabajo, lambda e: e["colegios"][rbd].update(estado="ERROR", error=f"{ex}"[:400]))
    _mutar(id_trabajo, lambda e: e["progreso"].update(hecho=len(e["colegios"]), actual=""))


def iniciar_aplicacion(id_trabajo: str, rbds, usuario: dict) -> dict:
    est = leer_estado(id_trabajo)
    if est["estado"] != "LISTO":
        raise HTTPException(status_code=409, detail="El análisis aún no está listo")
    rbds = [str(r) for r in dict.fromkeys(rbds or [])]
    if not rbds:
        raise HTTPException(status_code=400, detail="Indica qué colegio aplicar")
    for r in rbds:
        if r not in est["colegios"] or est["colegios"][r]["estado"] != "ANALIZADO":
            raise HTTPException(status_code=409, detail=f"El colegio {r} no está listo para aplicar (ya aplicado, con error o sin analizar)")
    if len(rbds) > 1 and colegios_aplicados() < MIN_COLEGIOS_PARA_TODOS:
        raise HTTPException(status_code=403, detail=f"Aplicar varios colegios a la vez se habilita después de aplicar {MIN_COLEGIOS_PARA_TODOS} colegios sin problemas")
    _lanzar(_flujo_aplicar, id_trabajo, rbds, usuario.get("sub"),
            antes=lambda: _mutar(id_trabajo, lambda e: e.update(estado="APLICANDO", mensaje="Aplicando...",
                                                                 progreso={"hecho": 0, "total": len(rbds), "actual": ""})))
    return leer_estado(id_trabajo)


def _flujo_aplicar(id_trabajo, rbds, correo):
    est = leer_estado(id_trabajo)
    d = _dir(id_trabajo)
    base, salida, anio = d / "colegios", d / "salida", est["anio"]
    try:
        cross = etl_cargar.indice_vigentes_sige(base, anio)
        for i, rbd in enumerate(rbds, start=1):
            _mutar(id_trabajo, lambda e: (e["colegios"][rbd].update(estado="APLICANDO"), e["progreso"].update(hecho=i - 1, actual=rbd)))
            try:
                r = etl_cargar.procesar_colegio(rbd, anio, base, correo, True, cross, salida, True)
                _mutar(id_trabajo, lambda e: e["colegios"][rbd].update(estado="APLICADO", id_carga=r["id_carga"], aplicado=r["res"], resumen=_resumen(r)))
            except (Exception, SystemExit) as ex:
                _mutar(id_trabajo, lambda e: e["colegios"][rbd].update(estado="ERROR", error=f"{ex}"[:400]))
        _mutar(id_trabajo, lambda e: e.update(estado="LISTO", mensaje="Aplicación terminada.", progreso=dict(e["progreso"], hecho=len(rbds), actual="")))
    except BaseException as ex:
        _mutar(id_trabajo, lambda e: e.update(estado="LISTO", mensaje=f"Error al aplicar: {ex}"[:300]))


# ------------------------------------------------------------------ listas, historial y reversa
def lista_revisar(id_trabajo: str, rbd: str, limite: int = 300):
    if not _RBD.match(rbd or ""):
        raise HTTPException(status_code=404, detail="Colegio no encontrado")
    est = leer_estado(id_trabajo)
    ruta = _dir(id_trabajo) / "salida" / str(est["anio"]) / rbd / "lista_revisar.csv"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail="Este colegio no tiene lista para revisar (aún no se analizó)")
    return ruta


def lista_revisar_filas(id_trabajo: str, rbd: str, limite: int = 300):
    ruta = lista_revisar(id_trabajo, rbd)
    with open(ruta, encoding="utf-8-sig", newline="") as fh:
        filas = list(csv.DictReader(fh))
    return {"total": len(filas), "filas": filas[:limite]}


def listar_cargas(limite: int = 40):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT c.id_carga, c.rbd, e.nombre, c.anio, c.correo, c.fecha_inicio, c.estado, c.revierte_a, c.protegido,
                      (SELECT count(*) FROM sige_carga_cambio x WHERE x.id_carga = c.id_carga), c.resumen -> 'aplicado'
               FROM sige_carga c LEFT JOIN matriculas.establecimiento e ON e.id_establecimiento = c.id_establecimiento
               ORDER BY c.id_carga DESC LIMIT %s""", (limite,))
        return [{"id_carga": r[0], "rbd": r[1], "colegio": r[2], "anio": r[3], "usuario": r[4], "fecha": str(r[5])[:19], "estado": r[6],
                 "revierte_a": r[7], "protegido": r[8], "cambios": r[9], "aplicado": r[10],
                 "reversible": r[6] == "COMPLETADA" and r[7] is None} for r in cur.fetchall()]
    finally:
        conn.close()


def revertir_carga(id_carga: int, usuario: dict) -> dict:
    if not _ocupado.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Hay otro proceso de carga en curso. Espera a que termine.")
    try:
        return etl_cargar.revertir(id_carga, usuario.get("sub"), True)
    except SystemExit as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    finally:
        _ocupado.release()


def eliminar_trabajo(id_trabajo: str):
    est = leer_estado(id_trabajo)
    if est["estado"] in EN_CURSO and _ocupado.locked():
        raise HTTPException(status_code=409, detail="El trabajo está en proceso")
    shutil.rmtree(_dir(id_trabajo), ignore_errors=True)
    return {"eliminado": True}
