# services/sige_ws/errores.py
"""Errores tipados del cliente SIGE. Ningún mensaje contiene credenciales ni semillas."""


class SigeError(Exception):
    """Base de los errores de la integración SIGE."""


class SigeNoConfigurado(SigeError):
    """Faltan credenciales o URLs del ambiente (se responde 503)."""


class SigeRed(SigeError):
    """Timeout o error de conexión, agotados los reintentos (se responde 502)."""


class SigeHttp(SigeError):
    """Respuesta HTTP no exitosa (se responde 502)."""

    def __init__(self, estado: int, mensaje: str = ""):
        super().__init__(mensaje or f"El servicio SIGE respondió HTTP {estado}.")
        self.estado = estado


class SigeRespuestaInvalida(SigeError):
    """La respuesta no es un XML SOAP interpretable o falta un elemento esperado."""


class SigeSemillaCaducada(SigeError):
    """La semilla caducó incluso tras renovarla una vez."""


class SigeNegocio(SigeError):
    """Código de negocio distinto de éxito, cuando el llamador exige éxito."""

    def __init__(self, codigo: int, glosa: str, mensajes=None):
        super().__init__(glosa)
        self.codigo = codigo
        self.glosa = glosa
        self.mensajes = list(mensajes or [])


class FechaFueraDeMesEnCurso(SigeError):
    """SIGE solo acepta asistencia del mes y año escolar en curso (pág. 18)."""


class EnvioNoPermitido(SigeError):
    """El día no se puede enviar: no lectivo, no tomado o sin datos (se responde 422)."""
