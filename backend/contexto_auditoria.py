"""Contexto de auditoría por petición: quién (usuario del JWT), desde dónde (IP) y origen.

Un middleware ASGI lo fija al inicio de cada petición; `database.get_db_connection()` lo copia a
la sesión de PostgreSQL (`app.id_usuario`, `app.correo`, `app.ip`, `app.origen`) y el trigger
`matriculas.fn_auditoria_registro` lo guarda junto a cada cambio. Así la trazabilidad no depende
de que cada servicio recuerde auditar (Res. Ex. 0030/2021 5.1; ORD 1355/2023 punto 5).

Scripts y cargas fuera de la API quedan con origen 'script' (o 'directo:<rol>' si nadie lo fija).
"""
from contextvars import ContextVar

from jose import jwt

from config import ALGORITHM, SECRET_KEY

_VACIO = {"id_usuario": "", "correo": "", "ip": "", "origen": "script"}
contexto = ContextVar("contexto_auditoria", default=_VACIO)


def ip_cliente(headers: dict, cliente) -> str:
    """IP real del usuario: Cloudflare -> Nginx -> conexión directa."""
    for h in ("cf-connecting-ip", "x-real-ip"):
        if headers.get(h):
            return headers[h].strip()[:64]
    xff = headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (cliente[0] if cliente else "")[:64]


def usuario_de_token(token: str) -> dict:
    """Datos del usuario del JWT, o {} si no hay token válido (la autorización real la hace security.py)."""
    if not token:
        return {}
    try:
        p = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return {}
    return {"id_usuario": str(p.get("id_usuario") or ""), "correo": str(p.get("sub") or "")[:200]}


class MiddlewareContextoAuditoria:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        token = ""
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
        elif b"token=" in scope.get("query_string", b""):
            from urllib.parse import parse_qs
            token = (parse_qs(scope["query_string"].decode("latin-1")).get("token") or [""])[0]
        ctx = {**_VACIO, "origen": "api", "ip": ip_cliente(headers, scope.get("client"))}
        ctx.update(usuario_de_token(token))
        marca = contexto.set(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            contexto.reset(marca)


def valores_actuales() -> tuple:
    c = contexto.get()
    return (c.get("id_usuario", ""), c.get("correo", ""), c.get("ip", ""), c.get("origen", "script"))
