import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { llamarApi } from '../usuarios/api';
import { ANIO_PROCESO, type Proyeccion } from './hooks/useProcesoAnual';

/** Resumen de la demanda proyectada contra los cupos en el Inicio del Director/a y TI. Si no hay datos, no se muestra. */
export default function TarjetaProyeccion({ colegio }: { colegio: string }) {
  const [p, setP] = useState<Proyeccion | null>(null);
  useEffect(() => {
    let vigente = true;
    const qs = colegio ? `&establecimiento_id=${colegio}` : '';
    llamarApi<Proyeccion>(`/proceso-anual/proyeccion?anio=${ANIO_PROCESO}${qs}`)
      .then((d) => { if (vigente) setP(d); })
      .catch(() => { if (vigente) setP(null); });
    return () => { vigente = false; };
  }, [colegio]);
  if (!p) return null;
  const t = p.totales;
  const criticas = p.alertas_por_nivel?.critica ?? 0;
  return (
    <section aria-label={`Proyección ${ANIO_PROCESO}`} className="bg-white rounded-lg border border-gray-200 shadow-sm px-4 py-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-bold uppercase tracking-wider text-gray-500">Proyección {ANIO_PROCESO}</p>
        <Link to="/proceso-anual" className="text-sm font-semibold text-blue-900 underline">Ver detalle</Link>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        <div><p className="text-xs text-gray-500">Demanda</p><p className="text-xl font-bold text-[#25306B] tabular-nums">{t.demanda}</p></div>
        <div><p className="text-xs text-gray-500">Cupos</p><p className="text-xl font-bold text-[#25306B] tabular-nums">{t.oferta}</p></div>
        <div>
          <p className="text-xs text-gray-500">Diferencia</p>
          <p className={`text-xl font-bold tabular-nums ${t.diferencia < 0 ? 'text-red-700' : 'text-[#25306B]'}`}>{t.diferencia}</p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Alertas críticas</p>
          <p className={`text-xl font-bold tabular-nums ${criticas > 0 ? 'text-red-700' : 'text-[#25306B]'}`}>{criticas}</p>
        </div>
      </div>
    </section>
  );
}
