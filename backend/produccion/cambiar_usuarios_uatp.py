"""Cambia los 7 funcionarios de UATP al rol UATP. DRY-RUN por defecto; --apply para ejecutar.

  python produccion/cambiar_usuarios_uatp.py            # muestra el plan, no cambia nada
  python produccion/cambiar_usuarios_uatp.py --apply    # aplica el cambio en una transaccion

Solo cambia a quien hoy es Visualizador_SLEP (no pisa a un admin_slep ni a nadie ya cambiado).
Reporta los correos que no existen en matriculas.usuario y los que ya tienen otro rol.
Ejecutar DESPUES de aplicar apply_acceso_curso_migration.py (el CHECK de rol debe admitir 'UATP').
El cambio queda en auditoria_registro con origen 'script:cambiar usuarios UATP'.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DOMINIO = "@slepvalparaiso.cl"
USUARIOS_UATP = (
    "ignacio.melo",
    "anibal.galdames",
    "karina.ponce.ramirez",
    "marinella.bonazzi",
    "carlos.torres",
    "daphne.cabezas",
    "maria.ibacetaq",
)
CORREOS_UATP = tuple(f"{u}{DOMINIO}" for u in USUARIOS_UATP)
ROL_ORIGEN = "Visualizador_SLEP"
ROL_DESTINO = "UATP"


def clasificar(filas, correos=CORREOS_UATP):
    """filas: [(id_usuario, email, rol, activo)] -> (a_cambiar, ya_cambiados, otro_rol, inexistentes)."""
    por_correo = {str(f[1]).lower(): f for f in filas}
    a_cambiar, ya, otro, faltan = [], [], [], []
    for correo in correos:
        f = por_correo.get(correo)
        if f is None:
            faltan.append(correo)
        elif str(f[2]).lower() == ROL_ORIGEN.lower():
            a_cambiar.append(f)
        elif str(f[2]).lower() == ROL_DESTINO.lower():
            ya.append(f)
        else:
            otro.append(f)
    return a_cambiar, ya, otro, faltan


def main():
    from database import get_db_connection  # import perezoso: importar el modulo no toca la BD

    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT set_config('app.origen','script:cambiar usuarios UATP',false), "
                    "set_config('app.motivo','Asignar rol UATP (TI)',false)")
        cur.execute("SELECT id_usuario, email_institucional, rol, activo FROM matriculas.usuario "
                    "WHERE lower(email_institucional) = ANY(%s)", (list(CORREOS_UATP),))
        a_cambiar, ya, otro, faltan = clasificar(cur.fetchall())

        print(f"Modo: {'APPLY' if aplicar else 'DRY-RUN'}")
        for f in a_cambiar:
            print(f"  cambiar  {f[1]}  {f[2]} -> {ROL_DESTINO}")
        for f in ya:
            print(f"  ya UATP  {f[1]}")
        for f in otro:
            print(f"  OMITIDO  {f[1]} tiene rol {f[2]} (no es {ROL_ORIGEN})")
        for c in faltan:
            print(f"  NO EXISTE {c} (debe ingresar una vez con Google o crearse en Usuarios SLEP)")

        if aplicar and a_cambiar:
            cur.execute("UPDATE matriculas.usuario SET rol = %s "
                        "WHERE lower(email_institucional) = ANY(%s) AND rol ILIKE %s",
                        (ROL_DESTINO, [f[1].lower() for f in a_cambiar], ROL_ORIGEN))
            print(f"Filas actualizadas: {cur.rowcount}")
            conn.commit()
        else:
            conn.rollback()
            if not aplicar:
                print("DRY-RUN: no se cambio nada. Usar --apply para ejecutar.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
