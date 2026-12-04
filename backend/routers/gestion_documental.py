"""Gestion documental: actas y memorandum con firma OTP (steering 25).

id_usuario sale siempre del JWT. Un codigo de firma incorrecto responde 422 (nunca 401). Sin migracion: 503.
"""
import io
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import roles
from security import requiere_pestana, verificar_escritura
from services import documento_gestion_service as svc

router = APIRouter(prefix="/gestion-documental", tags=["Gestión documental"],
                   dependencies=[Depends(requiere_pestana(roles.TAB_DOCUMENTOS))])


class DestinatarioIn(BaseModel):
    id_usuario: Optional[int] = None
    correo: Optional[str] = None
    nombre: Optional[str] = None
    tipo: str = "para"


class BorradorIn(BaseModel):
    tipo: str
    contenido: dict
    sensible: bool = False
    destinatarios: List[DestinatarioIn] = []
    anio: Optional[int] = None


class EdicionIn(BaseModel):
    contenido: dict
    sensible: bool = False
    destinatarios: List[DestinatarioIn] = []


class EnviarFirmaIn(BaseModel):
    firmantes_extra: List[int] = []


class FirmaIn(BaseModel):
    via: str = "mineduc"
    codigo: str = Field(repr=False)


class MotivoIn(BaseModel):
    motivo: str


class AdendaIn(BaseModel):
    motivo: str
    contenido: Optional[dict] = None
    destinatarios: Optional[List[DestinatarioIn]] = None


class AccesoIn(BaseModel):
    id_usuario: Optional[int] = None
    rol: Optional[str] = None
    motivo: Optional[str] = None


def _dests(lista):
    return None if lista is None else [d.model_dump() for d in lista]


# --- catalogos y listas (rutas fijas antes de /{id_documento})
@router.get("/tipos")
def tipos():
    return svc.tipos()


@router.get("/firmantes-posibles")
def firmantes_posibles(usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.firmantes_posibles(usuario)


@router.get("/destinatarios-internos")
def destinatarios_internos(usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.destinatarios_internos(usuario)


@router.get("/acuerdos")
def acuerdos(usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.acuerdos_pendientes(usuario)


@router.post("/acuerdos/{id_acuerdo}/cumplido")
def acuerdo_cumplido(id_acuerdo: int, usuario: dict = Depends(verificar_escritura)):
    return svc.marcar_cumplido(usuario, id_acuerdo)


@router.get("")
def listar(tipo: Optional[str] = None, estado: Optional[str] = None, anio: Optional[int] = None,
           texto: Optional[str] = Query(None, max_length=100),
           usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.listar(usuario, {"tipo": tipo, "estado": estado, "anio": anio, "texto": texto})


@router.post("")
def crear(datos: BorradorIn, usuario: dict = Depends(verificar_escritura)):
    return svc.crear_borrador(usuario, datos.tipo, datos.contenido, datos.sensible, _dests(datos.destinatarios), datos.anio)


# --- un documento
@router.get("/{id_documento}")
def detalle(id_documento: int, usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.obtener(usuario, id_documento)


@router.put("/{id_documento}")
def editar(id_documento: int, datos: EdicionIn, usuario: dict = Depends(verificar_escritura)):
    return svc.editar_borrador(usuario, id_documento, datos.contenido, datos.sensible, _dests(datos.destinatarios))


@router.delete("/{id_documento}")
def eliminar(id_documento: int, usuario: dict = Depends(verificar_escritura)):
    return svc.eliminar_borrador(usuario, id_documento)


@router.post("/{id_documento}/enviar-a-firma")
def enviar_a_firma(id_documento: int, datos: EnviarFirmaIn, usuario: dict = Depends(verificar_escritura)):
    return svc.enviar_a_firma(usuario, id_documento, datos.firmantes_extra)


@router.post("/{id_documento}/retirar-de-firma")
def retirar_de_firma(id_documento: int, usuario: dict = Depends(verificar_escritura)):
    return svc.retirar_de_firma(usuario, id_documento)


@router.post("/{id_documento}/firmar")
def firmar(id_documento: int, datos: FirmaIn, usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.firmar(usuario, id_documento, datos.via, datos.codigo)


@router.post("/{id_documento}/rechazar")
def rechazar(id_documento: int, datos: MotivoIn, usuario: dict = Depends(verificar_escritura)):
    return svc.rechazar(usuario, id_documento, datos.motivo)


@router.post("/{id_documento}/anular")
def anular(id_documento: int, datos: MotivoIn, usuario: dict = Depends(verificar_escritura)):
    return svc.anular(usuario, id_documento, datos.motivo)


@router.post("/{id_documento}/adenda")
def adenda(id_documento: int, datos: AdendaIn, usuario: dict = Depends(verificar_escritura)):
    return svc.crear_adenda(usuario, id_documento, datos.motivo, datos.contenido, _dests(datos.destinatarios))


@router.get("/{id_documento}/pdf")
def pdf(id_documento: int, usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    contenido, nombre = svc.descargar_pdf(usuario, id_documento)
    return StreamingResponse(io.BytesIO(contenido), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"', "Cache-Control": "no-store"})


@router.post("/{id_documento}/acceso")
def dar_acceso(id_documento: int, datos: AccesoIn, usuario: dict = Depends(verificar_escritura)):
    return svc.compartir(usuario, id_documento, datos.id_usuario, datos.rol, datos.motivo)


@router.delete("/{id_documento}/acceso/{id_acceso}")
def quitar_acceso(id_documento: int, id_acceso: int, usuario: dict = Depends(verificar_escritura)):
    return svc.revocar_acceso(usuario, id_documento, id_acceso)


@router.post("/{id_documento}/distribuir")
def distribuir(id_documento: int, background_tasks: BackgroundTasks, usuario: dict = Depends(verificar_escritura)):
    return svc.distribuir_memorandum(usuario, id_documento, background_tasks)


@router.get("/{id_documento}/eventos")
def eventos(id_documento: int, usuario: dict = Depends(requiere_pestana(roles.TAB_DOCUMENTOS))):
    return svc.eventos(usuario, id_documento)
