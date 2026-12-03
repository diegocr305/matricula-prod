import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface EstadoFirma {
  migracion_aplicada: boolean;
  firma_obligatoria: boolean;
  respaldo_configurado: boolean;
  configurado: boolean;
  tiene_run: boolean;
  run: string | null;
  totp_enrolado: boolean;
  totp_pendiente: boolean;
  bloqueado_hasta: string | null;
  /** Hubo al menos una verificación Mineduc válida de su RUN (condición para activar el respaldo). */
  mineduc_verificado?: boolean;
}

export interface FirmaProvisoria {
  id: number;
  fecha: string;
  firmado_en: string | null;
  curso: string;
  firmante: string | null;
  es_propia: boolean;
}

export interface InicioTotp {
  secreto: string;
  uri_otpauth: string;
}

/** Valida el dígito verificador de un RUN chileno (módulo 11). Acepta puntos y guion. */
export const validarRunCliente = (valor: string): boolean => {
  const limpio = valor.replace(/[.\s-]/g, '').toUpperCase();
  if (!/^\d{7,8}[0-9K]$/.test(limpio)) return false;
  const cuerpo = limpio.slice(0, -1);
  const dv = limpio.slice(-1);
  let suma = 0;
  let factor = 2;
  for (let i = cuerpo.length - 1; i >= 0; i--) {
    suma += Number(cuerpo[i]) * factor;
    factor = factor === 7 ? 2 : factor + 1;
  }
  const resto = 11 - (suma % 11);
  const esperado = resto === 11 ? '0' : resto === 10 ? 'K' : String(resto);
  return esperado === dv;
};

/** Estado de la firma del usuario y acciones de Mi firma (RUN y respaldo TOTP). Nunca guarda códigos. */
export const useFirmaDocente = () => {
  const [estado, setEstado] = useState<EstadoFirma | null>(null);
  const [cargando, setCargando] = useState(false);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      setEstado(await llamarApi<EstadoFirma>('/firma/estado'));
    } catch (e: any) {
      setEstado(null);
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { cargar(); }, [cargar]);

  const ejecutar = async <T,>(accion: () => Promise<T>, exito: string): Promise<T | null> => {
    setTrabajando(true);
    setError('');
    setAviso('');
    try {
      const r = await accion();
      setAviso(exito);
      await cargar();
      return r;
    } catch (e: any) {
      setError(e.message);
      return null;
    } finally {
      setTrabajando(false);
    }
  };

  const registrarRun = (run: string) =>
    ejecutar(() => llamarApi('/firma/run', { metodo: 'POST', cuerpo: { run } }), 'RUN registrado.');

  const iniciarTotp = async (): Promise<InicioTotp | null> => {
    setTrabajando(true);
    setError('');
    setAviso('');
    try {
      const r = await llamarApi<InicioTotp>('/firma/totp/iniciar', { metodo: 'POST' });
      await cargar();
      return r;
    } catch (e: any) {
      setError(e.message);
      return null;
    } finally {
      setTrabajando(false);
    }
  };

  const confirmarTotp = (codigo: string) =>
    ejecutar(() => llamarApi('/firma/totp/confirmar', { metodo: 'POST', cuerpo: { codigo } }), 'Respaldo activado.');

  const revocarTotp = () =>
    ejecutar(() => llamarApi('/firma/totp', { metodo: 'DELETE' }), 'Respaldo desactivado.');

  /** Solo TI: corrige el RUN de otro usuario. */
  const corregirRun = (idUsuario: number, run: string) =>
    ejecutar(() => llamarApi(`/firma/run/${idUsuario}`, { metodo: 'PUT', cuerpo: { run } }), 'RUN actualizado.');

  const [provisorias, setProvisorias] = useState<FirmaProvisoria[]>([]);
  const cargarProvisorias = useCallback(async () => {
    try {
      setProvisorias(await llamarApi<FirmaProvisoria[]>('/firma/provisorias'));
    } catch {
      setProvisorias([]);
    }
  }, []);
  useEffect(() => { cargarProvisorias(); }, [cargarProvisorias]);
  /** Ratifica una firma provisoria con un código Mineduc. El código no se conserva. */
  const ratificar = async (idFirma: number, codigo: string) => {
    const r = await ejecutar(
      () => llamarApi(`/firma/${idFirma}/ratificar`, { metodo: 'POST', cuerpo: { codigo } }),
      'Firma ratificada.',
    );
    await cargarProvisorias();
    return r;
  };
  return { estado, provisorias, ratificar, cargando, trabajando, error, aviso, recargar: cargar, registrarRun, iniciarTotp, confirmarTotp, revocarTotp, corregirRun };
};
