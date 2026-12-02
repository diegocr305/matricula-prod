import { useState } from 'react';
import { Send, RefreshCw, AlertTriangle } from 'lucide-react';
import Badge from '../../components/Badge';
import { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './components/ModalBase';
import type { EstadoCorreoInfo } from './api';

interface EstadoCorreoProps {
  estado: EstadoCorreoInfo | null;
  enviando: boolean;
  onRefrescar: () => void;
  onEnviarPrueba: (destino?: string) => void;
}

/** Diagnóstico del correo saliente y envío de correo de prueba (solo TI). */
export default function EstadoCorreo({ estado, enviando, onRefrescar, onEnviarPrueba }: EstadoCorreoProps) {
  const [destino, setDestino] = useState('');

  if (!estado) return <p className="text-sm text-gray-500" role="status">Cargando estado del correo…</p>;

  const filas: { etiqueta: string; valor: React.ReactNode }[] = [
    {
      etiqueta: 'Dirección de los enlaces (FRONTEND_URL)',
      valor: (
        <span className="flex flex-wrap items-center gap-2">
          <code className="text-xs bg-gray-100 px-1.5 py-0.5 rounded">{estado.frontend_url || '(vacía)'}</code>
          {estado.frontend_url_es_localhost
            ? <Badge tono="peligro">Apunta a un equipo local</Badge>
            : <Badge tono="exito">Correcta</Badge>}
        </span>
      ),
    },
    {
      etiqueta: 'Remitente',
      valor: estado.remitente_configurado
        ? <span className="flex items-center gap-2"><code className="text-xs bg-gray-100 px-1.5 py-0.5 rounded">{estado.remitente}</code><Badge tono="exito">Configurado</Badge></span>
        : <Badge tono="peligro">Sin configurar</Badge>,
    },
    {
      etiqueta: 'Contraseña de aplicación',
      valor: estado.password_configurado ? <Badge tono="exito">Configurada</Badge> : <Badge tono="peligro">Sin configurar</Badge>,
    },
    { etiqueta: 'Servidor de correo', valor: <code className="text-xs bg-gray-100 px-1.5 py-0.5 rounded">{estado.smtp_server}:{estado.smtp_port}</code> },
  ];

  return (
    <div className="space-y-4 max-w-3xl">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-[#25306B]">Estado del correo</h2>
        <button type="button" onClick={onRefrescar} className={CLASE_SECUNDARIO}>
          <RefreshCw size={14} aria-hidden="true" /> Actualizar
        </button>
      </div>

      {estado.advertencias.length > 0 && (
        <ul role="alert" className="space-y-1.5">
          {estado.advertencias.map(a => (
            <li key={a} className="flex items-start gap-2 text-sm text-amber-800 bg-amber-50 border border-amber-300 rounded-md px-3 py-2">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden="true" />
              {a}
            </li>
          ))}
        </ul>
      )}

      <dl className="bg-white rounded-lg border border-gray-200 shadow-sm divide-y divide-gray-100">
        {filas.map(f => (
          <div key={f.etiqueta} className="px-4 py-2.5 flex flex-wrap items-center justify-between gap-2">
            <dt className="text-sm text-gray-600">{f.etiqueta}</dt>
            <dd className="text-sm text-gray-800">{f.valor}</dd>
          </div>
        ))}
      </dl>

      <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 space-y-2">
        <label htmlFor="correo-prueba" className="block text-sm font-bold text-[#25306B]">Enviar correo de prueba</label>
        <p className="text-xs text-gray-500">Si deja el campo vacío, se envía a su propio correo. Solo se aceptan destinos @slepvalparaiso.cl.</p>
        <div className="flex flex-wrap gap-2">
          <input
            id="correo-prueba" type="email" value={destino} onChange={e => setDestino(e.target.value)}
            placeholder="destino@slepvalparaiso.cl" className={`${CLASE_INPUT} max-w-sm`}
          />
          <button type="button" disabled={enviando} onClick={() => onEnviarPrueba(destino.trim() || undefined)} className={CLASE_PRIMARIO}>
            <Send size={14} aria-hidden="true" /> {enviando ? 'Enviando…' : 'Enviar correo de prueba'}
          </button>
        </div>
      </div>
    </div>
  );
}
