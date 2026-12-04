"""Endpoints publicos (sin sesion). Steering 25, decision 12.

GET /publico/verificar?codigo= no depende de autenticacion: cualquiera (un apoderado, un tercero) puede comprobar un
documento. Mismo cuerpo para un codigo inexistente o mal formado, datos minimos, limite de tasa por IP (429 con
Retry-After) y cabeceras no-store / noindex. Nunca responde 401: el interceptor del frontend cierra la sesion.
"""
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from services import limitador_publico, verificacion_publica_service

router = APIRouter(prefix="/publico", tags=["Verificador público"])

_CABECERAS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}


@router.get("/verificar")
def verificar(request: Request, codigo: str = Query("")):
    permitido, espera = limitador_publico.limitador.intentar(limitador_publico.ip_cliente(request))
    if not permitido:
        return JSONResponse(status_code=429, content={"valido": False, "mensaje": "Demasiadas consultas. Intente nuevamente en unos minutos."},
                            headers={**_CABECERAS, "Retry-After": str(espera)})
    return JSONResponse(content=verificacion_publica_service.verificar_codigo(codigo), headers=_CABECERAS)
