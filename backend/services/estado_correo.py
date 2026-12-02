"""Diagnóstico de la configuración de correo (sin BD, sin red).

Nunca devuelve la contraseña de aplicación: solo si está configurada. El remitente se
enmascara parcialmente para que el panel de TI lo reconozca sin exponerlo completo.
"""
from typing import Iterable, Optional
from urllib.parse import urlparse

_HOSTS_LOCALES = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def es_url_local(url: Optional[str]) -> bool:
    """True si la URL está vacía o apunta a la máquina local (los enlaces de los correos no servirían)."""
    texto = (url or "").strip()
    if not texto:
        return True
    if "://" not in texto:
        texto = "//" + texto
    host = (urlparse(texto).hostname or "").lower()
    return host in _HOSTS_LOCALES or host.endswith(".localhost")


def enmascarar_correo(correo: Optional[str]) -> str:
    """'tecnologia@slepvalparaiso.cl' -> 'te***@slepvalparaiso.cl'."""
    texto = (correo or "").strip()
    if "@" not in texto:
        return ""
    usuario, dominio = texto.split("@", 1)
    visibles = usuario[:2] if len(usuario) > 2 else usuario[:1]
    return f"{visibles}***@{dominio}"


def evaluar_estado_correo(
    frontend_url: Optional[str],
    remitente: Optional[str],
    password: Optional[str],
    cors_origins: Optional[Iterable[str]] = None,
    smtp_server: str = "",
    smtp_port: int = 0,
) -> dict:
    advertencias = []
    url_local = es_url_local(frontend_url)
    if url_local:
        advertencias.append(
            "FRONTEND_URL apunta a localhost o está vacía: los enlaces de los correos "
            "(retiro, cambio de curso) no funcionarán para los apoderados. Defina el dominio de producción."
        )
    if not (remitente or "").strip():
        advertencias.append("EMAIL_REMITENTE no está configurado: no se enviarán correos.")
    if not (password or "").strip():
        advertencias.append("PASSWORD_APP no está configurada: no se enviarán correos.")
    origenes = [o for o in (cors_origins or []) if o]
    if origenes and all(es_url_local(o) for o in origenes) and not url_local:
        advertencias.append("CORS_ORIGINS solo contiene localhost: el frontend de producción quedaría bloqueado.")
    return {
        "frontend_url": (frontend_url or "").strip(),
        "frontend_url_es_localhost": url_local,
        "remitente_configurado": bool((remitente or "").strip()),
        "remitente": enmascarar_correo(remitente),
        "password_configurado": bool((password or "").strip()),
        "smtp_server": smtp_server,
        "smtp_port": smtp_port,
        "advertencias": advertencias,
    }


def estado_correo_actual() -> dict:
    """Evalúa la configuración vigente del proceso."""
    import config
    return evaluar_estado_correo(
        config.FRONTEND_URL, config.EMAIL_REMITENTE, config.PASSWORD_APP,
        config.CORS_ORIGINS, config.SMTP_SERVER, config.SMTP_PORT,
    )
