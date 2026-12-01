"""CLI del exportador EDE (solo lectura sobre el RGM).

  python -m ede_export --rbd 1520 --anio 2026 --salida <dir> [--datos-establecimiento f.json]
         [--env-file ruta/.env] [--relleno-validador] [--incluir-salud] [--incluir-prematricula]
         [--diagnostico-solo-completos] [--sin-documentos]

Códigos de salida: 0 ok; 2 error de uso/datos (RBD excluido, faltan datos del local, RBD inexistente, sin conexión)."""
import argparse
import sys

from . import datos_establecimiento as de
from .exclusiones import rbd_excluido


def _parser():
    p = argparse.ArgumentParser(prog="ede_export", description="Exporta el Registro de Matrícula del RGM a CSV del EDE (V1).")
    p.add_argument("--rbd", required=True)
    p.add_argument("--anio", required=True, type=int)
    p.add_argument("--salida", required=True, help="directorio de los CSV (p. ej. <DockerEdeCode>/csv)")
    p.add_argument("--datos-establecimiento", help="JSON con dirección, teléfonos, correo, web y jornada del local")
    p.add_argument("--env-file", help="archivo .env con DATABASE_URL (no se imprime nunca)")
    p.add_argument("--incluir-salud", action="store_true", help="exporta PersonHealth (dato sensible; apagado por defecto)")
    p.add_argument("--incluir-prematricula", action="store_true", help="incluye 'Por renovar'/'Pendiente firma'")
    p.add_argument("--sin-documentos", action="store_true",
                   help="no descarga ni incrusta los documentos de respaldo (corrida más rápida; fn2DA/28A/28B/2CA/2CB/1FC fallarán)")
    p.add_argument("--relleno-validador", action="store_true",
                   help="usa valores PLACEHOLDER para datos que el RGM no tiene (se listan en el informe); NO para entregar")
    p.add_argument("--diagnostico-solo-completos", action="store_true",
                   help="solo alumnos con todos sus datos (para demostrar que fn2EA aprueba; nunca para entregar)")
    return p


def _obtener_archivo(ruta):
    """Descarga de solo lectura desde Storage (S3 o disco local). Importa perezosamente la configuración del backend."""
    from services.storage_service import obtener_archivo_bytes
    return obtener_archivo_bytes(ruta)


def main(argv=None) -> int:
    a = _parser().parse_args(argv)
    if rbd_excluido(a.rbd):
        print(f"RBD {a.rbd} excluido de la exportación (jardín VTF 33425..33442 o RBD de prueba 1234-5).", file=sys.stderr)
        return 2

    crudo = de.cargar_json(a.datos_establecimiento) if a.datos_establecimiento else {}
    datos_local, faltantes, rellenados, invalidos = de.resolver(crudo, a.relleno_validador)
    if faltantes:
        print("Faltan datos del local (use --datos-establecimiento o --relleno-validador): " + ", ".join(faltantes),
              file=sys.stderr)
        return 2

    if a.env_file and not a.sin_documentos:
        # Storage (S3_*, STORAGE_PROVIDER) se configura con el mismo .env; sin esto un worktree sin backend/.env
        # cae a disco local y todas las descargas fallan con FileNotFoundError. Se carga antes de importar `config`.
        from dotenv import load_dotenv
        load_dotenv(a.env_file, override=True)

    # importaciones perezosas: el camino de rechazo anterior no necesita BD ni catálogos
    from . import construccion, documentos, escritura_csv, informe_exportacion, lectura_rgm
    try:
        conn = lectura_rgm.abrir_conexion(a.env_file)
    except lectura_rgm.ConexionError as e:
        print(str(e), file=sys.stderr)
        return 2
    try:
        lectura = lectura_rgm.leer(conn, a.rbd, a.anio, incluir_salud=a.incluir_salud,
                                   incluir_prematricula=a.incluir_prematricula,
                                   incluir_documentos=not a.sin_documentos)
    finally:
        conn.close()
    if lectura is None:
        print(f"No existe el establecimiento con RBD {a.rbd}.", file=sys.stderr)
        return 2

    c_carga = {}
    if a.sin_documentos:
        lectura["documentos"] = []
    else:
        # solo lectura sobre Storage (descarga); se informan únicamente conteos
        c_carga = dict(documentos.cargar_contenidos(lectura.get("documentos") or [], _obtener_archivo))
        print("Documentos: " + (", ".join(f"{k}={v}" for k, v in sorted(c_carga.items())) or "ninguno"))

    tablas, informe = construccion.construir_tablas(
        lectura, datos_local, incluir_salud=a.incluir_salud, relleno=a.relleno_validador,
        solo_completos=a.diagnostico_solo_completos)
    informe["omitidos_por_motivo"] = dict(sorted({**informe["omitidos_por_motivo"], **c_carga}.items()))
    escritos = escritura_csv.escribir(tablas, a.salida)
    opciones = {"incluir_salud": a.incluir_salud, "incluir_prematricula": a.incluir_prematricula,
                "relleno_validador": a.relleno_validador, "diagnostico_solo_completos": a.diagnostico_solo_completos,
                "sin_documentos": a.sin_documentos}
    informe_exportacion.escribir_informe(a.salida, informe, datos_local=datos_local, rellenados=rellenados,
                                         invalidos=invalidos, opciones=opciones, csv_escritos=escritos)
    print(f"Exportados {informe['omitidos_por_motivo'].get('alumnos_exportados', 0)} alumnos a {len(escritos)} CSV en {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
