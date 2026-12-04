import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';

export interface ResultadoVerificacion {
  valido: boolean;
  mensaje?: string;
  estado?: 'vigente' | 'anulado';
  tipo?: string;
  colegio?: string;
  fecha_emision?: string | null;
  huella?: string | null;
  iniciales?: string | null;
  sensible?: boolean;
  legado?: boolean;
}

const MENSAJE_RED = 'No pudimos conectar con el servicio de verificación. Intente nuevamente en unos minutos.';

/**
 * Verificacion publica: GET /publico/verificar?codigo= SIN cabecera Authorization.
 * El codigo puede venir del QR del documento (?c=) y se consulta de inmediato.
 */
export const useVerificador = () => {
  const [params] = useSearchParams();
  const [codigo, setCodigo] = useState((params.get('c') ?? '').toUpperCase().slice(0, 40));
  const [cargando, setCargando] = useState(false);
  const [resultado, setResultado] = useState<ResultadoVerificacion | null>(null);
  const [error, setError] = useState<string | null>(null);
  const consultado = useRef(false);

  const consultar = useCallback(async (valor: string) => {
    const limpio = valor.trim().toUpperCase();
    if (!limpio) return;
    setCargando(true);
    setError(null);
    setResultado(null);
    try {
      const respuesta = await fetch(`${API_BASE_URL}/publico/verificar?codigo=${encodeURIComponent(limpio)}`, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        credentials: 'omit',
        cache: 'no-store',
      });
      let datos: any = null;
      try { datos = await respuesta.json(); } catch { /* sin cuerpo */ }
      if (respuesta.status === 429) {
        const espera = Number(respuesta.headers.get('Retry-After'));
        setError(datos?.mensaje || (espera > 0
          ? `Realizó demasiadas consultas. Espere ${espera} segundos e intente de nuevo.`
          : 'Realizó demasiadas consultas. Espere un momento e intente de nuevo.'));
        return;
      }
      if (!respuesta.ok || datos === null) {
        setError(MENSAJE_RED);
        return;
      }
      setResultado(datos as ResultadoVerificacion);
    } catch {
      setError(MENSAJE_RED);
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    const inicial = params.get('c');
    if (inicial && !consultado.current) {
      consultado.current = true;
      void consultar(inicial);
    }
  }, [params, consultar]);

  const manejarVerificacion = async (e: React.FormEvent) => {
    e.preventDefault();
    await consultar(codigo);
  };

  return { codigo, setCodigo, cargando, resultado, error, manejarVerificacion };
};
