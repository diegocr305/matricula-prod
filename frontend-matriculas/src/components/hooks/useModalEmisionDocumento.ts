import { useState, useEffect } from 'react';
import { API_BASE_URL } from '../../config/api';

export interface EstadoCertificadoMatricula {
  variante: 'alumno_regular' | 'matricula_anticipada' | 'bloqueado';
  mensaje: string;
  aviso: string | null;
  habilitado_desde: string | null;
  envio_automatico: boolean;
  correo_titular: string | null;
}

const CORREO_VALIDO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
// Espejo de reglas_certificado_regular.MAX_DESTINATARIOS_CERTIFICADO: el titular y hasta 2 correos adicionales.
export const MAX_DESTINATARIOS_CERTIFICADO = 3;

export const useModalEmisionDocumento = (
  idMatricula: number,
  tipoDocumento: 'MATRICULA' | 'RETIRO' | 'CAMBIO_CURSO',
  emailApoderado?: string,
  onClose?: () => void
) => {
  const [enviarApoderado, setEnviarApoderado] = useState(false);
  const [correoApoderado, setCorreoApoderado] = useState('');
  const [enviarOtro, setEnviarOtro] = useState(false);
  const [correoOtro, setCorreoOtro] = useState('');
  const [cargando, setCargando] = useState(false);
  const [mensajeExito, setMensajeExito] = useState('');
  const [mostrarVisor, setMostrarVisor] = useState(false);
  const [estadoCert, setEstadoCert] = useState<EstadoCertificadoMatricula | null>(null);

  // Correo registrado del titular: por defecto se envía a él
  useEffect(() => {
    if (emailApoderado && CORREO_VALIDO.test(emailApoderado)) {
      setCorreoApoderado(emailApoderado);
      setEnviarApoderado(true);
    }
  }, [emailApoderado]);

  // Regla del certificado de alumno regular (solo aplica al certificado de matrícula)
  useEffect(() => {
    if (tipoDocumento !== 'MATRICULA') return;
    let activo = true;
    const token = localStorage.getItem('token');
    fetch(`${API_BASE_URL}/certificado-regular/estado-matricula/${idMatricula}`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (activo && d) setEstadoCert(d); })
      .catch(() => { /* sin estado: el servidor igual aplica la regla al emitir */ });
    return () => { activo = false; };
  }, [idMatricula, tipoDocumento]);

  const getTitulo = () => {
    switch (tipoDocumento) {
      case 'MATRICULA': return 'Emitir Certificado de Matrícula';
      case 'RETIRO': return 'Emitir Comprobante de Retiro';
      case 'CAMBIO_CURSO': return 'Emitir Certificado de Cambio';
    }
  };

  const bloqueado = estadoCert?.variante === 'bloqueado';
  const automatico = !!estadoCert?.envio_automatico && tipoDocumento === 'MATRICULA';

  const destinatarios = () => {
    const lista: string[] = [];
    if (enviarApoderado && correoApoderado.trim() !== '') lista.push(correoApoderado.trim());
    if (enviarOtro && correoOtro.trim() !== '') lista.push(correoOtro.trim());
    return lista;
  };

  const puedeEnviar = !bloqueado && (destinatarios().length > 0 || automatico);

  const handleEnviarCorreos = async () => {
    const lista = destinatarios();
    const invalido = lista.find((c) => !CORREO_VALIDO.test(c));
    if (invalido) {
      alert(`El correo "${invalido}" no es válido.`);
      return;
    }
    const distintos = new Set(lista.map((c) => c.toLowerCase()));
    if (distintos.size > MAX_DESTINATARIOS_CERTIFICADO) {
      alert(`Un envío admite como máximo ${MAX_DESTINATARIOS_CERTIFICADO} destinatarios (el titular y hasta 2 correos adicionales).`);
      return;
    }
    if (lista.length === 0 && !automatico) {
      alert('Debe ingresar y marcar al menos un correo electrónico para realizar el envío.');
      return;
    }
    setCargando(true);
    const token = localStorage.getItem('token');
    try {
      const res = await fetch(`${API_BASE_URL}/documentos/emitir`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({ id_matricula: idMatricula, tipo_documento: tipoDocumento, destinatarios: lista })
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        const detalle = typeof data?.detail === 'string' ? data.detail : 'Error al enviar los documentos por correo';
        throw new Error(detalle);
      }
      setMensajeExito(data.message);
      setTimeout(() => {
        setMensajeExito('');
        if (onClose) onClose();
      }, 2500);
    } catch (error: any) {
      alert(error.message);
    } finally {
      setCargando(false);
    }
  };

  const handleDescargarLocal = () => {
    const token = localStorage.getItem('token') || '';
    window.open(`${API_BASE_URL}/matriculas/${idMatricula}/certificado?tipo=${tipoDocumento}&token=${token}`, '_blank');
  };

  return {
    enviarApoderado, setEnviarApoderado,
    correoApoderado, setCorreoApoderado,
    enviarOtro, setEnviarOtro,
    correoOtro, setCorreoOtro,
    cargando,
    mensajeExito,
    mostrarVisor, setMostrarVisor,
    estadoCert, bloqueado, automatico, puedeEnviar,
    getTitulo,
    handleEnviarCorreos,
    handleDescargarLocal
  };
};
