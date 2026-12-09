import { ShieldAlert, FileText } from 'lucide-react';
import { abrirDocumento, coincidePersona } from './api';
import type { Restriccion } from './api';

export const formatearFecha = (iso?: string | null): string => {
  if (!iso) return '';
  const [a, m, d] = iso.slice(0, 10).split('-');
  return a && m && d ? `${d}-${m}-${a}` : iso;
};

export const textoVigencia = (r: Restriccion): string =>
  `${r.vigente_hasta ? `Hasta el ${formatearFecha(r.vigente_hasta)}` : 'Vigencia indefinida'} · desde el ${formatearFecha(r.vigente_desde)}`;

interface Props {
  restricciones: Restriccion[];
  /** Texto de contexto bajo el título (por ejemplo, qué debe cuidar quien está haciendo la gestión). */
  contexto?: string;
  /** RUN de apoderados ingresados en la pantalla: una coincidencia se destaca con una advertencia propia. */
  rutsIngresados?: (string | null | undefined)[];
  onError?: (mensaje: string) => void;
  children?: React.ReactNode;
}

/**
 * Aviso rojo destacado con las restricciones vigentes sobre un estudiante. Solo presenta; no bloquea nada.
 * Si un RUN ingresado coincide con una persona restringida, la fila lo indica expresamente.
 */
export default function BannerRestricciones({ restricciones, contexto, rutsIngresados = [], onError, children }: Props) {
  if (restricciones.length === 0) return null;
  const abrir = async (id: number) => {
    try { await abrirDocumento(id); } catch (e: any) { onError?.(e?.message ?? 'No se pudo abrir el documento.'); }
  };
  return (
    <section role="alert" aria-label="Restricciones sobre el estudiante" data-testid="banner-restricciones"
      className="border-2 border-red-600 bg-red-50 p-4 text-red-900 rounded-lg shadow-sm">
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 shrink-0 text-red-700" size={24} aria-hidden="true" />
        <div className="min-w-0 flex-1 space-y-2">
          <p className="text-sm font-extrabold uppercase tracking-wide">Atención: este estudiante tiene personas con restricciones vigentes</p>
          {contexto && <p className="text-sm font-medium">{contexto}</p>}
          <ul className="space-y-2">
            {restricciones.map((r) => {
              const coincide = rutsIngresados.some((x) => coincidePersona(x, r.run_persona));
              return (
                <li key={r.id} className={`rounded border bg-white p-3 text-sm ${coincide ? 'border-red-600 ring-2 ring-red-400' : 'border-red-200'}`}>
                  {coincide && (
                    <p className="mb-1 font-bold text-red-700" data-testid="restriccion-coincide">
                      El RUN ingresado como apoderado coincide con esta persona restringida.
                    </p>
                  )}
                  <p className="font-bold text-gray-900">{r.nombre_persona} <span className="font-mono font-normal text-gray-600">{r.run_persona}</span></p>
                  <p className="font-semibold text-red-800">{r.tipo_etiqueta}</p>
                  <p className="text-gray-700">{r.descripcion}</p>
                  <p className="text-xs text-gray-500">
                    {textoVigencia(r)}{r.de_otro_colegio ? ' · registrada por otro establecimiento' : ''}
                  </p>
                  {r.tiene_documento && (
                    <button type="button" onClick={() => abrir(r.id)}
                      className="mt-1 inline-flex items-center gap-1 text-xs font-bold text-[#006BB9] underline hover:text-[#25306B]">
                      <FileText size={14} aria-hidden="true" /> Ver documento de respaldo
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {children}
        </div>
      </div>
    </section>
  );
}
