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
from services import pdf_vista_ejecutiva, vista_ejecutiva_service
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
    return vista_ejecutiva_service.resumen(_anio(anio))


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
