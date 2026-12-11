import { useMemo } from 'react';
import AyudaTermino from '../../components/AyudaTermino';
import { calcularVacantes, TEXTO_SOLO_CAPACIDAD } from '../../utils/vacantesCurso';
import { Copy, Save, School } from 'lucide-react';
import { ETIQUETA_SEMAFORO, useOfertaColegio } from './hooks/useOfertaColegio';

const entradaClase = 'border border-gray-300 rounded-lg px-2 py-1 text-sm bg-white disabled:bg-gray-100 disabled:text-gray-500';

const numeroONulo = (valor: string): number | null => (valor === '' ? null : Math.max(0, Math.floor(Number(valor))));

export default function OfertaColegio() {
  const h = useOfertaColegio();
  const editable = h.puedeEscribir;
  const vacantes = useMemo(() => calcularVacantes(h.filas.map((f) => ({ ...f, matriculados: f.matriculados, en_proceso: f.en_proceso }))), [h.filas]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <School className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Oferta educativa</h1>
            <p className="text-sm text-gray-500">
              Reconocimiento oficial y capacidad autorizada por curso. Las vacantes las calcula el sistema.
              {!editable && ' Vista de solo lectura.'}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select className={entradaClase} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))} aria-label="Año">
            {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
          {editable && (
            <>
              <button
                className="inline-flex items-center gap-2 border border-blue-900 text-blue-900 px-3 py-2 rounded-lg text-sm font-semibold hover:bg-blue-50 disabled:opacity-50"
                onClick={h.copiarAnioAnterior} disabled={h.guardando}
              >
                <Copy className="w-4 h-4" /> Copiar del año anterior
              </button>
              <button
                className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
                onClick={h.guardar} disabled={h.guardando || h.filas.length === 0}
              >
                <Save className="w-4 h-4" /> Guardar
              </button>
            </>
          )}
        </div>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.error}</p>}
      {h.mensaje && <p className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-lg p-3">{h.mensaje}</p>}

      <p role="note" className="text-sm text-blue-900 bg-blue-50 border border-blue-200 rounded-lg p-3">{TEXTO_SOLO_CAPACIDAD}</p>
      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4 overflow-x-auto">
        {h.cargando ? (
          <p className="text-sm text-gray-500">Cargando…</p>
        ) : h.filas.length === 0 ? (
          <p className="text-sm text-gray-500">No hay cursos para este año. Los cursos se crean al poblar la estructura académica del colegio.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-gray-500 border-b">
              <tr>
                <th className="py-2 pr-3 font-medium">Curso</th>
                <th className="py-2 pr-3 font-medium">Reconocimiento oficial <AyudaTermino termino="reconocimiento_oficial" /></th>
                <th className="py-2 pr-3 font-medium">N° resolución</th>
                <th className="py-2 pr-3 font-medium">Fecha resolución</th>
                <th className="py-2 pr-3 font-medium">Capacidad <AyudaTermino termino="capacidad_autorizada" /></th>
                <th className="py-2 pr-3 font-medium">Continúan (por confirmar) <AyudaTermino termino="continuan_por_confirmar" /></th>
                <th className="py-2 pr-3 font-medium">Nuevos SAE <AyudaTermino termino="nuevos_sae" /></th>
                <th className="py-2 pr-3 font-medium">Matriculados <AyudaTermino termino="matriculados" /></th>
                <th className="py-2 pr-3 font-medium">Vacantes <AyudaTermino termino="vacantes" /></th>
                <th className="py-2 pr-3 font-medium">Vacantes hoy <AyudaTermino termino="vacantes_hoy" /></th>
                <th className="py-2 pr-3 font-medium">Estado</th>
              </tr>
            </thead>
            <tbody>
              {h.filas.map((f, i) => {
                const estado = ETIQUETA_SEMAFORO[f.semaforo];
                const valorRec = f.reconocimiento_oficial === null ? '' : f.reconocimiento_oficial ? 'si' : 'no';
                return (
                  <tr key={`${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`} className="border-b last:border-0 align-middle">
                    <td className="py-2 pr-3 font-semibold text-blue-900">{f.curso_etiqueta}</td>
                    <td className="py-2 pr-3">
                      <select
                        className={entradaClase} disabled={!editable} value={valorRec} aria-label={`Reconocimiento oficial ${f.curso_etiqueta}`}
                        onChange={(e) => h.cambiar(i, { reconocimiento_oficial: e.target.value === '' ? null : e.target.value === 'si' })}
                      >
                        <option value="">Sin registrar</option>
                        <option value="si">Sí</option>
                        <option value="no">No</option>
                      </select>
                    </td>
                    <td className="py-2 pr-3">
                      <input
                        className={`${entradaClase} w-28`} disabled={!editable} maxLength={40} value={f.rex_reconocimiento_numero ?? ''}
                        aria-label={`Resolución ${f.curso_etiqueta}`}
                        onChange={(e) => h.cambiar(i, { rex_reconocimiento_numero: e.target.value })}
                      />
                    </td>
                    <td className="py-2 pr-3">
                      <input
                        type="date" className={entradaClase} disabled={!editable} value={f.rex_reconocimiento_fecha ?? ''}
                        aria-label={`Fecha de resolución ${f.curso_etiqueta}`}
                        onChange={(e) => h.cambiar(i, { rex_reconocimiento_fecha: e.target.value || null })}
                      />
                    </td>
                    <td className="py-2 pr-3">
                      <input
                        type="number" min={0} className={`${entradaClase} w-20`} disabled={!editable} value={f.capacidad_autorizada ?? ''}
                        aria-label={`Capacidad ${f.curso_etiqueta}`}
                        onChange={(e) => h.cambiar(i, { capacidad_autorizada: numeroONulo(e.target.value) })}
                      />
                    </td>
                    <td className="py-2 pr-3 text-center">{f.en_proceso}</td>
                    <td className="py-2 pr-3 text-center">{f.nuevos_sae_grado ?? 0}{(f.cursos_en_grado ?? 1) > 1 && <span className="block text-xs text-gray-500">(del grado)</span>}</td>
                    <td className="py-2 pr-3 text-center">{f.matriculados}</td>
                    {(() => {
                      const v = vacantes[`${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`];
                      return (
                        <>
                          <td className={`py-2 pr-3 text-center font-semibold ${v?.vacantes != null && v.vacantes < 0 ? 'text-red-700' : ''}`}>
                            {v?.vacantes ?? '—'}{v?.delGrado && <span className="block text-xs font-normal text-gray-500">(del grado)</span>}
                          </td>
                          <td className="py-2 pr-3 text-center">{v?.hoy ?? '—'}</td>
                        </>
                      );
                    })()}
                    <td className="py-2 pr-3">
                      <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${estado.clase}`}>{estado.texto}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        <p className="text-xs text-gray-400 mt-3">
          Matriculados: matrículas activas del año (incluye retiros pendientes). Continúan (por confirmar): pre-matrículas por renovar o pendientes de firma. Vacantes = capacidad - matriculados - por confirmar - nuevos SAE.
        </p>
      </section>
    </div>
  );
}
