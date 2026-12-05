"""
apply_prematricula_2027.py
Envoltorio delgado: pre-crea las matriculas 2027 (renovacion) del colegio PILOTO (RBD 1520) llamando al script
generalizado produccion/21_prematricula_anual.py con --rbd 1520 (el mapa de promocion vive en reglas_promocion.py).

Modelo (ver 21_prematricula_anual.py):
- Cada alumno Activo 2026 que CONTINUA recibe una fila 2027 'Activa' / 'Pendiente' / 'Por renovar' con el curso promovido.
- 4 medio egresa: su fila 2026 queda estado_renovacion = 'Egresado'.
- Idempotente: no crea 2027 si el estudiante ya tiene matricula 2027 en el colegio.

Uso:
    python apply_prematricula_2027.py            # DRY-RUN (no escribe)
    python apply_prematricula_2027.py --apply    # aplica

Prerequisito: correr antes apply_renovacion_migration.py (columna estado_renovacion).
"""
import importlib.util
import os
import sys

RBD_PILOTO = "1520"


def _cargar_script():
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "produccion", "21_prematricula_anual.py")
    spec = importlib.util.spec_from_file_location("prematricula_anual", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    args = ["--rbd", RBD_PILOTO, "--anio-origen", "2026", "--anio-destino", "2027"]
    if "--apply" in argv:
        args.append("--apply")
    return _cargar_script().main(args)


if __name__ == "__main__":
    sys.exit(main())
