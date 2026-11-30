import { useId, useRef, useState } from 'react';
import { CloudUpload, FileText, CheckCircle2, AlertCircle, X } from 'lucide-react';

export type EstadoArchivo = 'listo' | 'subiendo' | 'completado' | 'error';

export interface ItemArchivo {
  archivo: File;
  estado?: EstadoArchivo; // por defecto 'listo' (elegido, aún sin subir)
  progreso?: number; // 0-100, solo con estado 'subiendo'
  mensaje?: string; // texto de error propio, si el servidor devolvió uno
}

interface Props {
  archivos: ItemArchivo[];
  onAgregar: (archivos: File[]) => void;
  onQuitar?: (indice: number) => void;
  onReintentar?: (indice: number) => void;
  multiple?: boolean;
  accept?: string; // ej. ".pdf,.jpg,.png" (también se aplica al soltar archivos)
  maxBytes?: number; // sin valor = sin límite en el cliente
  disabled?: boolean;
  etiqueta?: string; // nombre accesible de la zona
  ayuda?: string; // texto bajo la zona (formatos y peso)
  className?: string;
}

const kb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

function cumpleAccept(f: File, accept?: string): boolean {
  if (!accept) return true;
  const reglas = accept.split(',').map((r) => r.trim().toLowerCase()).filter(Boolean);
  const nombre = f.name.toLowerCase();
  return reglas.some((r) => (r.startsWith('.') ? nombre.endsWith(r) : r.endsWith('/*') ? f.type.startsWith(r.slice(0, -1)) : f.type === r));
}

// Componente "Subir archivo" del Kit Digital del Estado: zona punteada con arrastrar y soltar,
// botón primario cuadrado y una fila por archivo con barra de avance (azul / verde / roja).
export default function SubirArchivo({
  archivos, onAgregar, onQuitar, onReintentar, multiple = false, accept, maxBytes, disabled = false,
  etiqueta = 'Subir archivo', ayuda, className = '',
}: Props) {
  const idAyuda = useId();
  const entrada = useRef<HTMLInputElement>(null);
  const [arrastrando, setArrastrando] = useState(false);
  const [rechazo, setRechazo] = useState('');

  const recibir = (lista: FileList | File[]) => {
    if (disabled) return;
    const todos = Array.from(lista);
    const validos: File[] = [];
    const motivos: string[] = [];
    for (const f of todos) {
      if (!cumpleAccept(f, accept)) motivos.push(`"${f.name}": formato no permitido.`);
      else if (maxBytes && f.size > maxBytes) motivos.push(`"${f.name}" pesa ${kb(f.size)} y supera el máximo de ${kb(maxBytes)}.`);
      else validos.push(f);
    }
    setRechazo(motivos.join(' '));
    if (validos.length) onAgregar(multiple ? validos : validos.slice(0, 1));
  };
  const abrir = () => { if (!disabled) entrada.current?.click(); };

  return (
    <div className={className}>
      <div
        role="group" aria-label={etiqueta} aria-describedby={ayuda ? idAyuda : undefined}
        onDragOver={(e) => { e.preventDefault(); if (!disabled) setArrastrando(true); }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={(e) => { e.preventDefault(); setArrastrando(false); recibir(e.dataTransfer.files); }}
        onClick={abrir}
        className={`flex flex-col items-center gap-2 border-2 border-dashed px-4 py-6 text-center transition-colors ${
          disabled ? 'cursor-not-allowed opacity-60 border-gray-300 bg-gray-50'
            : arrastrando ? 'cursor-copy border-[#0F69C4] bg-blue-50' : 'cursor-pointer border-gray-300 bg-white hover:border-[#0F69C4]'}`}
      >
        <CloudUpload size={36} className="text-[#0F69C4]" aria-hidden="true" />
        <p className="text-sm font-semibold text-[#25306B]">Arrastra {multiple ? 'archivos' : 'archivo'} para subirlo{multiple ? 's' : ''}</p>
        <p className="text-xs text-gray-500">o haz clic para buscarlo{multiple ? 's' : ''}</p>
        <button
          type="button" disabled={disabled} onClick={(e) => { e.stopPropagation(); abrir(); }}
          className="mt-1 bg-[#0F69C4] px-5 py-2 text-sm font-bold text-white hover:bg-[#0B4F96] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4] focus-visible:ring-offset-2 disabled:bg-gray-300"
        >
          Cargar archivo
        </button>
        <input
          ref={entrada} type="file" className="sr-only" tabIndex={-1} aria-label={etiqueta} multiple={multiple} accept={accept} disabled={disabled}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => { if (e.target.files) recibir(e.target.files); e.target.value = ''; }}
        />
      </div>
      {ayuda && <p id={idAyuda} className="mt-1 text-xs text-gray-500">{ayuda}</p>}
      {rechazo && <p role="alert" className="mt-1 text-xs font-semibold text-red-700">{rechazo}</p>}

      {archivos.length > 0 && (
        <ul className="mt-3 space-y-2" aria-live="polite">
          {archivos.map((it, i) => {
            const estado = it.estado ?? 'listo';
            const pct = Math.max(0, Math.min(100, Math.round(it.progreso ?? 0)));
            const color = estado === 'error' ? 'bg-red-600' : estado === 'completado' ? 'bg-green-600' : 'bg-[#0F69C4]';
            const ancho = estado === 'completado' || estado === 'error' ? 100 : estado === 'subiendo' ? pct : 0;
            return (
              <li key={`${it.archivo.name}-${it.archivo.size}-${i}`} className="border border-gray-200 bg-white px-3 py-2">
                <div className="flex items-center gap-3 text-sm">
                  <FileText size={18} className="shrink-0 text-gray-500" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-gray-800" title={it.archivo.name}>{it.archivo.name}</p>
                    <p className={`text-xs ${estado === 'error' ? 'font-semibold text-red-700' : estado === 'completado' ? 'font-semibold text-green-700' : 'text-gray-500'}`}>
                      {estado === 'listo' && kb(it.archivo.size)}
                      {estado === 'subiendo' && `Subiendo ${pct}%`}
                      {estado === 'completado' && 'Completado'}
                      {estado === 'error' && (it.mensaje || 'Error al subir el archivo')}
                    </p>
                  </div>
                  {estado === 'completado' && <CheckCircle2 size={18} className="shrink-0 text-green-600" aria-hidden="true" />}
                  {estado === 'error' && <AlertCircle size={18} className="shrink-0 text-red-600" aria-hidden="true" />}
                  {estado === 'error' && onReintentar && (
                    <button type="button" onClick={() => onReintentar(i)} className="text-sm font-semibold text-[#0F69C4] underline hover:text-[#0B4F96] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4]">Reintentar</button>
                  )}
                  {onQuitar && estado !== 'subiendo' && !disabled && (
                    <button type="button" onClick={() => onQuitar(i)} aria-label={`Quitar ${it.archivo.name}`} className="text-gray-400 hover:text-red-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4]"><X size={16} /></button>
                  )}
                </div>
                {estado !== 'listo' && (
                  <div className="mt-2 h-1 bg-gray-200" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={ancho} aria-label={`Avance de ${it.archivo.name}`}>
                    <div className={`h-full transition-all ${color}`} style={{ width: `${ancho}%` }} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
