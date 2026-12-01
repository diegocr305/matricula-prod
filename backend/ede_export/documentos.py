"""Documentos de respaldo del RGM incrustados en el EDE (tabla Document con fileScanBase64 en base64).

Cómo los espera el validador oficial (ver validation_functions/fn2_registro_matricula y fn1_registro_entrega_informacion):
  * fn2DA  : cada alumno con PersonStatus 27 (matrícula definitiva) debe tener ESA fila con fileScanBase64 = documentId.
  * fn28A/B: cada alumno con IPE (sistema 52) debe tener un PersonStatus 34 (convalidación de estudios) con documento,
             docNumber y Description no vacíos. Una fila 34 con archivo por alumno.
  * fn2CA  : el PersonStatus 30 (retirado definitivamente) lleva fechas, Description (motivo) y documento.
  * fn2CB / fn1FC : además del estado 30, el apoderado titular debe tener un IncidentPerson (tipo Apoderado) cuyo Incident
             sea de entrega de documentos de retiro, con fecha y documento.

Las funciones de este módulo son puras salvo `cargar_contenidos`, que recibe la función de descarga por parámetro
(solo lectura sobre Storage). Nunca se registran RUN, nombres ni rutas: solo conteos."""
import base64
from collections import Counter

MAX_BYTES_DEFECTO = 5 * 1024 * 1024  # mismo límite de subida del RGM (MAX_FILE_SIZE_BYTES)

# Destino de cada tipo de documento del RGM dentro del EDE
DESTINO_ALTA = "alta"                  # PersonStatus 27
DESTINO_CONVALIDACION = "convalidacion"  # PersonStatus 34
DESTINO_BAJA = "baja"                  # PersonStatus 30 + Incident/IncidentPerson (entrega de documentos de retiro)
DESTINO_RESOLUCION = "resolucion"      # PersonStatus 24 (excedente sin subvención)

TIPO_A_DESTINO = {
    "certificado_promocion": DESTINO_ALTA,
    "certificado_traslado": DESTINO_ALTA,
    "convalidacion_estudios": DESTINO_CONVALIDACION,
    "declaracion_baja": DESTINO_BAJA,
    "resolucion": DESTINO_RESOLUCION,
}
# 'informe_ausencia' y 'otro' no tienen contraparte en las reglas del validador: no se incrustan.

# Un PersonStatus admite un solo documento: si hay varios para el mismo destino se elige por esta prioridad
_PRIORIDAD_ALTA = {"certificado_promocion": 0, "certificado_traslado": 1}


def tipo_mapeado(tipo) -> bool:
    return tipo in TIPO_A_DESTINO


def documentos_legacy(matriculas, rutas_existentes):
    """Documentos de las columnas de archivo único de matricula (traslado y resolución) como si fueran filas de
    documento_matricula. Se omiten los que ya existen allí (misma ruta). Sin id_documento (id None)."""
    existentes = set(rutas_existentes)
    salida = []
    for m in matriculas:
        for col, tipo in (("ruta_documento_traslado", "certificado_traslado"), ("ruta_documento_resolucion", "resolucion")):
            ruta = m.get(col)
            if ruta and ruta not in existentes:
                existentes.add(ruta)
                salida.append({"id_documento": None, "id_matricula": m["id_matricula"], "id_estudiante": m["id_estudiante"],
                               "tipo": tipo, "ruta": ruta, "fecha_documento": None, "observacion": None,
                               "fecha_carga": None})
    return salida


def contar_tutor_sin_destino(matriculas, apoderados):
    """Cuenta los alumnos cuyo apoderado titular tiene documento de tutor (apoderado.ruta_documento_tutor).
    El validador oficial no tiene regla que lo use (fn1FB/fn1FC/fn2CB solo piden el vínculo Apoderado(a)/Tutor(a)),
    así que NO se descarga ni se incrusta; se informa el conteo para que el operador sepa que no salió en el EDE."""
    n = 0
    for m in matriculas:
        a = apoderados.get(m.get("id_apoderado_principal")) or {}
        if a.get("ruta_documento_tutor"):
            n += 1
    return n


def cargar_contenidos(documentos, obtener, max_bytes=MAX_BYTES_DEFECTO):
    """Descarga y codifica en base64 (clave 'base64') los documentos de tipo mapeado. `obtener(ruta)` devuelve bytes
    (o una tupla cuyo primer elemento son los bytes). Devuelve Counter con conteos; nunca registra rutas ni nombres."""
    cont = Counter()
    for d in documentos:
        if not tipo_mapeado(d.get("tipo")):
            cont["documentos_sin_mapeo"] += 1
            continue
        if not d.get("ruta"):
            cont["documentos_sin_ruta"] += 1
            continue
        try:
            r = obtener(d["ruta"])
            contenido = r[0] if isinstance(r, tuple) else r
        except Exception as e:  # el detalle puede incluir la ruta: se informa solo el tipo de error
            cont["documentos_descarga_fallida"] += 1
            cont[f"documentos_descarga_fallida_{type(e).__name__}"] += 1
            continue
        if not contenido:
            cont["documentos_vacios"] += 1
        elif len(contenido) > max_bytes:
            cont["documentos_sobre_limite_de_tamano"] += 1
        else:
            d["base64"] = base64.b64encode(contenido).decode("ascii")
            cont["documentos_descargados"] += 1
    return cont


def planificar(docs):
    """Elige, para un alumno, el documento de cada destino (solo los que ya tienen base64).
    Devuelve (elegidos {destino: doc}, conteos). Un PersonStatus admite un único archivo."""
    cont = Counter()
    por_destino = {}
    for d in docs:
        destino = TIPO_A_DESTINO.get(d.get("tipo"))
        if destino is None:
            continue
        if not d.get("base64"):
            cont["documentos_sin_contenido"] += 1
            continue
        por_destino.setdefault(destino, []).append(d)

    def clave(d):
        # más prioritario primero y, a igualdad, el más reciente (mayor id; los legacy sin id quedan al final)
        return (_PRIORIDAD_ALTA.get(d["tipo"], 0), -(d.get("id_documento") or 0))

    elegidos = {}
    for destino, lista in por_destino.items():
        lista.sort(key=clave)
        elegidos[destino] = lista[0]
        cont["documentos_sobrantes_mismo_destino"] += len(lista) - 1
    return elegidos, cont
