# routers/avisos.py
"""Avisos internos del usuario (campana). Cada usuario ve solo los suyos (steering 26)."""
from fastapi import APIRouter, Depends
from security import obtener_usuario_actual
from services import aviso_service

router = APIRouter(prefix="/avisos", tags=["Avisos"])


@router.get("")
def listar(solo_no_leidos: bool = False, usuario: dict = Depends(obtener_usuario_actual)):
    return aviso_service.listar_avisos(usuario, solo_no_leidos)


@router.get("/conteo")
def conteo(usuario: dict = Depends(obtener_usuario_actual)):
    return {"no_leidos": aviso_service.contar_no_leidos(usuario)}


@router.post("/leidos")
def marcar_todos(usuario: dict = Depends(obtener_usuario_actual)):
    return aviso_service.marcar_todos_leidos(usuario)


@router.post("/{id_aviso}/leido")
def marcar_uno(id_aviso: int, usuario: dict = Depends(obtener_usuario_actual)):
    return aviso_service.marcar_leido(id_aviso, usuario)
