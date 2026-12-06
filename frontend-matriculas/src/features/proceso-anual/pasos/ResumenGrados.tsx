import { ETIQUETA_ESTADO_GRADO, type Proyeccion } from '../hooks/useProcesoAnual';

/** Demanda contra cupos por grado (resumen compacto del paso Cursos y cupos). */
export default function ResumenGrados({ proyeccion }: { proyeccion: Proyeccion | null }) {
  if (!proyeccion || proyeccion.grados.length === 0) return null;
  return (
    <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2">
      <p className="text-sm font-semibold text-blue-900">Demanda proyectada contra cupos</p>
      <p className="text-xs text-gray-500">Demanda = alumnos que continúan + alumnos nuevos del SAE. Úsela para decidir cuántos cursos y cupos ofrecer.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b">
            <tr><th className="py-1 pr-3 font-medium">Grado</th><th className="py-1 pr-3 font-medium">Demanda</th><th className="py-1 pr-3 font-medium">Cupos</th><th className="py-1 pr-3 font-medium">Diferencia</th><th className="py-1 font-medium">Estado</th></tr>
          </thead>
          <tbody>
            {proyeccion.grados.map((g) => {
              const e = ETIQUETA_ESTADO_GRADO[g.estado];
              return (
                <tr key={`${g.cod_tipo_ensenanza}-${g.cod_grado}`} className="border-b last:border-0">
                  <td className="py-1 pr-3 font-semibold text-blue-900">{g.etiqueta}</td>
                  <td className="py-1 pr-3 tabular-nums">{g.demanda}</td>
                  <td className="py-1 pr-3 tabular-nums">{g.oferta}</td>
                  <td className={`py-1 pr-3 tabular-nums font-semibold ${g.diferencia < 0 ? 'text-red-700' : ''}`}>{g.diferencia}</td>
                  <td className="py-1"><span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${e.clase}`}>{e.texto}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
