import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { UserPlus, X } from 'lucide-react';
import InfoTip from '../../components/InfoTip';
import type { NuevoSaePendiente } from './hooks/useNuevosSaePorMatricular';

export const AYUDA_NUEVOS_SAE_POR_MATRICULAR =
  'Alumnos «nuevo» de la lista SAE vigente del colegio, de este grado, que todavía no tienen matrícula del año (las anuladas no cuentan). '
  + 'No son pre-matrículas: el SAE no trae fecha de nacimiento ni el RUN del apoderado, por eso el colegio debe matricularlos con el apoderado presente.';

interface ContadorProps {
  cantidad: number;
  onVer?: () => void;
}

/** Contador «Nuevos SAE por matricular: N» de la barra del curso. El botón solo existe si el perfil puede ver la lista. */
export function ContadorNuevosSae({ cantidad, onVer }: ContadorProps) {
  return (
    <span className="inline-flex items-center gap-1.5" data-testid="nuevos-sae-por-matricular">
      <span>Nuevos SAE por matricular <strong>{cantidad}</strong></span>
      <InfoTip titulo="Nuevos SAE por matricular" texto={AYUDA_NUEVOS_SAE_POR_MATRICULAR} />
      {onVer && cantidad > 0 && (
        <button type="button" onClick={onVer}
          className="rounded border border-[#006BB9] bg-white px-2 py-0.5 text-xs font-semibold text-[#006BB9] hover:bg-blue-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
          Ver lista
        </button>
      )}
    </span>
  );
}

interface ModalProps {
  titulo: string;
  anio: number;
  items: NuevoSaePendiente[];
  /** Solo los perfiles que escriben pueden iniciar la matrícula; los de lectura ven la lista sin botón. */
  puedeMatricular: boolean;
  onCerrar: () => void;
}

/** Lista nominal (RUN, nombre y grado del SAE; sin contactos) con «Matricular» por alumno: abre el asistente con el RUN y la precarga SAE. */
export function ModalNuevosSae({ titulo, anio, items, puedeMatricular, onCerrar }: ModalProps) {
  const navigate = useNavigate();
  useEffect(() => {
    const alPulsar = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', alPulsar);
    return () => document.removeEventListener('keydown', alPulsar);
  }, [onCerrar]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-label={titulo}>
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded-xl bg-white shadow-xl">
        <div className="flex items-start justify-between gap-3 border-b border-gray-200 p-4">
          <div>
            <h2 className="font-bold text-[#25306B]">{titulo}</h2>
            <p className="text-xs text-gray-600">
              {puedeMatricular
                ? 'Matricule a cada alumno con su apoderado presente: el asistente abre con el RUN y los datos sugeridos por el SAE.'
                : 'Su perfil solo consulta la lista; la matrícula la realiza el colegio.'}
            </p>
          </div>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="rounded p-1 text-gray-500 hover:bg-gray-100"><X size={18} aria-hidden="true" /></button>
        </div>
        <div className="overflow-auto p-2">
          {items.length === 0 ? (
            <p className="p-6 text-center text-sm text-gray-500">No hay alumnos nuevos del SAE por matricular.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="text-[11px] uppercase text-gray-500">
                <tr><th scope="col" className="px-3 py-2">RUN</th><th scope="col" className="px-3 py-2">Nombre</th><th scope="col" className="px-3 py-2">Grado SAE</th>{puedeMatricular && <th scope="col" className="px-3 py-2 text-right">Acción</th>}</tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {items.map((i) => (
                  <tr key={i.run}>
                    <td className="px-3 py-1.5 tabular-nums">{i.run}</td>
                    <td className="px-3 py-1.5">{i.nombre}</td>
                    <td className="px-3 py-1.5 text-gray-700">{i.grado_texto || '—'}</td>
                    {puedeMatricular && (
                      <td className="px-3 py-1.5 text-right">
                        <button type="button"
                          onClick={() => navigate('/matriculas/nueva', { state: { rutNuevoSae: i.run, anioNuevoSae: anio } })}
                          className="inline-flex items-center gap-1 rounded bg-[#25306B] px-2.5 py-1 text-xs font-semibold text-white hover:bg-[#1d2650] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
                          <UserPlus size={13} aria-hidden="true" /> Matricular
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
