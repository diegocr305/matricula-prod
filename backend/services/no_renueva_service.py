# services/no_renueva_service.py
"""«No renueva» general (steering 23, 27 y 28): el Director/a (o TI / Admision SLEP) marca una pre-matricula
«Por renovar» o «Pendiente firma» como que no volvera, con motivo obligatorio. No borra nada ni cambia `estado`;
`estado_renovacion` pasa a 'No renueva' y la matricula deja de contar como «por confirmar» (libera el cupo).
La auditoria la deja el trigger fn_auditoria_registro de matricula (mismo camino que «No renueva (SAE)»)."""
from fastapi import HTTPException

import roles
from database import get_db_connection
from reglas_anulacion import validar_motivo
from services.sae_service import ESTADOS_PRE, _agregar_observacion

MARCA_NO_RENUEVA = "[No renueva]"
ESTADOS_VIGENTES = ("Activa", "Pendiente Firma")


def validar_pre_matricula(estado, estado_renovacion, fecha_retiro) -> None:
    """409 si la matricula no es una pre-matricula vigente que espera confirmacion."""
    if fecha_retiro is not None or estado not in ESTADOS_VIGENTES or estado_renovacion not in ESTADOS_PRE:
        raise HTTPException(status_code=409, detail="Solo una pre-matricula «Por renovar» o «Pendiente firma» puede marcarse «No renueva».")


def marcar_no_renueva_general(id_matricula: int, usuario: dict, motivo) -> dict:
    if not roles.puede_marcar_no_renueva(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a, TI o Admision SLEP marcan una pre-matricula como «No renueva».")
    motivo = validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_estudiante, id_establecimiento FROM matricula WHERE id_matricula = %s", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matricula no encontrada.")
        id_estudiante, id_est = f
        if not roles.opera_en_cualquier_colegio(usuario.get("rol")):
            propio = usuario.get("id_establecimiento")
            if not propio or int(id_est) != int(propio):
                raise HTTPException(status_code=403, detail="No tiene permisos sobre matriculas de otro establecimiento.")
        from services.matricula_service import bloquear_estudiante  # import diferido (evita ciclo)
        bloquear_estudiante(cur, id_estudiante)
        cur.execute("SELECT estado, estado_renovacion, fecha_retiro FROM matricula WHERE id_matricula = %s FOR UPDATE", (id_matricula,))
        estado, renov, retiro = cur.fetchone()
        validar_pre_matricula(estado, renov, retiro)
        cur.execute("UPDATE matricula SET estado_renovacion = 'No renueva' WHERE id_matricula = %s", (id_matricula,))
        _agregar_observacion(cur, id_matricula, f"{MARCA_NO_RENUEVA} {motivo}")
        conn.commit()
        return {"ok": True, "id_matricula": id_matricula, "estado_renovacion": "No renueva"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
