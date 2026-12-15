# routers/vista_ejecutiva.py
"""Vista ejecutiva del proceso de matricula (Director Ejecutivo, UATP): solo nivel central y solo conteos.
Errores de dato: 403, 404, 422, 503. Nunca 401. El Excel es el existente /proceso-anual/monitoreo/exportar."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

import roles
from reglas_vista_ejecutiva import anio_admision_vigente
from security import es_usuario_slep, requiere_pestana
import config
from services import informe_service, pdf_vista_ejecutiva, vista_ejecutiva_service
from services.auditoria_exportacion_service import registrar_exportacion
from services.matricula_service import info_anios_matricula

router = APIRouter(prefix="/vista-ejecutiva", tags=["Vista ejecutiva"])
_guardia = requiere_pestana(roles.TAB_OFERTA)


def _exigir_central(usuario: dict) -> None:
    if not (es_usuario_slep(usuario) and roles.puede_ver_vista_ejecutiva(usuario.get("rol"))):
        raise HTTPException(status_code=403, detail="La vista ejecutiva es del nivel central.")


def _anio(anio: Optional[int]) -> int:
    return int(anio) if anio else anio_admision_vigente(info_anios_matricula())


@router.get("")
def resumen(anio: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_central(usuario)
    datos = vista_ejecutiva_service.resumen(_anio(anio))
    if roles.es_ti(usuario.get("rol")):
        datos = {**datos, "informes": {"uatp_activo": config.INFORME_UATP_ACTIVO, "director_activo": config.INFORME_DIRECTOR_ACTIVO,
                                       "dia": config.INFORME_DIA_SEMANA, "dias": list(config.INFORME_DIAS_SEMANA), "hora": config.INFORME_HORA}}
    return datos


@router.get("/semaforo-avance")
def semaforo_avance(anio: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_central(usuario)
    return vista_ejecutiva_service.semaforo_avance(_anio(anio))


@router.get("/exportar-pdf")
def exportar_pdf(anio: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_central(usuario)
    a = _anio(anio)
    datos = vista_ejecutiva_service.resumen(a)
    buffer = pdf_vista_ejecutiva.generar(datos)
    registrar_exportacion(usuario, "vista_ejecutiva", "pdf", None, {"anio": a}, len(datos["colegios"]))
    nombre = f"vista_ejecutiva_{a}_{datetime.now():%Y%m%d}.pdf"
    return StreamingResponse(buffer, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"', "Cache-Control": "no-store"})

def _exigir_ti(usuario: dict) -> None:
    if not roles.es_ti(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo TI puede usar los informes por correo.")


@router.post("/informe-uatp/enviar")
def enviar_informe_uatp(anio: Optional[int] = None, usuario: dict = Depends(_guardia)):
    """TI: envia ahora el informe a UATP y TI aunque el envio semanal este apagado. No consume el registro semanal."""
    _exigir_ti(usuario)
    a = _anio(anio)
    try:
        r = informe_service.enviar_uatp_ahora(a)
    except informe_service.InformeNoDisponible as e:
        raise HTTPException(status_code=503, detail=str(e))
    registrar_exportacion(usuario, "informe_uatp_manual", "correo", None, {"anio": a, "destinatarios": r["destinatarios"]}, r["destinatarios"])
    return {"ok": True, **r}


@router.get("/informe-director/vista-previa")
def vista_previa_informe_director(establecimiento_id: int, anio: Optional[int] = None, usuario: dict = Depends(_guardia)):
    """TI: HTML del correo que recibiria el Director/a de un colegio. No envía nada."""
    _exigir_ti(usuario)
    a = _anio(anio)
    previa = informe_service.vista_previa_director(establecimiento_id, a)
    if previa is None:
        raise HTTPException(status_code=404, detail="Establecimiento no encontrado en el proceso.")
    registrar_exportacion(usuario, "informe_director_vista_previa", "html", establecimiento_id, {"anio": a}, 1)
    return previa
