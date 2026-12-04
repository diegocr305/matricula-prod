"""Limitador de tasa en memoria para los endpoints publicos (verificador). Steering 25, decision 12.

Ventana deslizante con lock: 15 consultas por minuto y 120 por hora por IP, y un tope global de 600 por minuto.
El servicio corre con un solo proceso uvicorn; con varios procesos cada uno llevaria su propia cuenta.
"""
import threading
import time
from collections import deque
from typing import Callable, Optional

POR_MINUTO = 15
POR_HORA = 120
GLOBAL_POR_MINUTO = 600
_MAX_IPS = 20000  # tope de memoria: al superarlo se purgan las IP sin actividad reciente


class LimitadorPublico:
    def __init__(self, por_minuto: int = POR_MINUTO, por_hora: int = POR_HORA, global_por_minuto: int = GLOBAL_POR_MINUTO,
                 reloj: Callable[[], float] = time.monotonic):
        self.por_minuto, self.por_hora, self.global_por_minuto = por_minuto, por_hora, global_por_minuto
        self._reloj = reloj
        self._lock = threading.Lock()
        self._por_ip: dict = {}
        self._global: deque = deque()

    @staticmethod
    def _podar(cola: deque, desde: float) -> None:
        while cola and cola[0] <= desde:
            cola.popleft()

    def _purgar(self, ahora: float) -> None:
        for ip in [i for i, c in self._por_ip.items() if not c or c[-1] <= ahora - 3600]:
            del self._por_ip[ip]

    def intentar(self, ip: str) -> tuple:
        """(permitido, segundos_para_reintentar). Solo las consultas permitidas cuentan."""
        ahora = self._reloj()
        with self._lock:
            self._podar(self._global, ahora - 60)
            if len(self._global) >= self.global_por_minuto:
                return False, max(1, int(self._global[0] + 60 - ahora) + 1)
            cola = self._por_ip.setdefault(ip or "desconocida", deque())
            self._podar(cola, ahora - 3600)
            if len(cola) >= self.por_hora:
                return False, max(1, int(cola[0] + 3600 - ahora) + 1)
            ultimo_minuto = [t for t in cola if t > ahora - 60]
            if len(ultimo_minuto) >= self.por_minuto:
                return False, max(1, int(ultimo_minuto[0] + 60 - ahora) + 1)
            cola.append(ahora)
            self._global.append(ahora)
            if len(self._por_ip) > _MAX_IPS:
                self._purgar(ahora)
            return True, 0

    def reiniciar(self) -> None:
        with self._lock:
            self._por_ip.clear()
            self._global.clear()


limitador = LimitadorPublico()


PROXIES_CONFIABLES = ("127.0.0.1", "::1")


def ip_cliente(request) -> str:
    """IP para el limitador. CF-Connecting-IP / X-Real-IP solo se creen si la conexion llega del proxy local
    (Nginx en 127.0.0.1): si el origen se alcanza directo, esas cabeceras son falsificables y se ignoran."""
    cliente: Optional[object] = getattr(request, "client", None)
    socket_host = (getattr(cliente, "host", None) or "desconocida")[:64]
    if socket_host in PROXIES_CONFIABLES:
        for cabecera in ("cf-connecting-ip", "x-real-ip"):
            valor = (request.headers.get(cabecera) or "").strip()
            if valor:
                return valor[:64]
    return socket_host