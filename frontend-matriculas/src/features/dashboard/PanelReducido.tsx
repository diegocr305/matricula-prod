import { useEffect, useState } from 'react';
import { FileSignature, Loader2, ShieldCheck } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';

interface Renovacion {
  activa: boolean;
  por_renovar: number;
  pendiente_firma: number;
  firmada: number;
  no_renueva: number;
  egresado: number;
  total_a_renovar: number;
  avance_pct: number;
}

interface CursoCalidad {
  curso: string;
  total: number;
  con_direccion: number;
  con_apoderado: number;
  pct_direccion: number;
  pct_apoderado: number;
}

interface PanelReducidoData {
  anio: number | null;
  anios_disponibles: number[];
  renovacion: Renovacion;
  calidad_por_curso: CursoCalidad[];
}

// Color segun umbral (semaforo): >=80 verde, >=40 amarillo, <40 rojo.
function colorBarra(pct: number): string {
  if (pct >= 80) return 'bg-emerald-500';
  if (pct >= 40) return 'bg-amber-500';
  return 'bg-red-500';
}

function Barra({ pct }: { pct: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-2.5 bg-gray-100 rounded-full overflow-hidden min-w-[60px]">
        <div className={`h-full rounded-full transition-all duration-500 ${colorBarra(pct)}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs font-bold text-gray-600 w-12 text-right">{pct}%</span>
    </div>
  );
}

/** Panel de Control reducido (Matriculador / Profesor jefe): datos filtrados en el servidor por su alcance. */
export default function PanelReducido() {
  const [datos, setDatos] = useState<PanelReducidoData | null>(null);
  const [anio, setAnio] = useState('');
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const token = localStorage.getItem('token');
    setCargando(true);
    setError('');
    const params = new URLSearchParams();
    if (anio) params.append('anio', anio);
    fetch(`${API_BASE_URL}/dashboard/panel-reducido?${params.toString()}`, {
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    })
      .then((r) => {
        if (r.status === 401) throw new Error('Sesión expirada. Por favor, inicia sesión nuevamente.');
        if (!r.ok) throw new Error('No se pudo cargar el panel');
        return r.json();
      })
      .then((d: PanelReducidoData) => { setDatos(d); setCargando(false); })
      .catch((e) => { setError(e.message); setCargando(false); });
  }, [anio]);

  const ren = datos?.renovacion;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 border-b border-gray-200 pb-4">
        <div>
          <h2 className="text-2xl font-extrabold text-blue-950">Panel de Control</h2>
          <p className="text-sm text-gray-500 font-medium">Renovación de matrícula y calidad del dato de sus cursos</p>
        </div>
        <div className="bg-white px-4 py-2 rounded-md border border-gray-300 shadow-sm flex items-center gap-3">
          <label className="text-xs font-bold text-gray-500 uppercase tracking-wider">Año Escolar:</label>
          <select
            value={anio || String(datos?.anio ?? '')}
            onChange={(e) => setAnio(e.target.value)}
            className="border-none bg-transparent font-extrabold text-blue-900 focus:ring-0 cursor-pointer outline-none text-sm"
          >
            {(datos?.anios_disponibles ?? []).map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>
        </div>
      </div>

      {cargando ? (
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-12 flex items-center justify-center text-gray-500">
          <Loader2 className="animate-spin mr-2" size={18} /> Consultando indicadores...
        </div>
      ) : error ? (
        <div className="bg-red-50 rounded-xl border border-red-200 p-8 text-center shadow-sm">
          <p className="text-red-700 font-bold text-lg mb-1">Error de Sistema</p>
          <p className="text-red-600 text-sm">{error}</p>
        </div>
      ) : (
        <>
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-indigo-900 to-blue-900 text-white">
              <h3 className="font-bold text-lg flex items-center gap-2">
                <FileSignature size={20} /> Proceso de Renovación de Matrícula
              </h3>
              <p className="text-blue-200 text-xs mt-0.5">
                Avance de la renovación y firma de apoderados {datos?.anio ? `· Año ${datos.anio}` : ''}
              </p>
            </div>
            {ren && ren.activa ? (
              <div className="p-6 space-y-6">
                <div>
                  <div className="flex justify-between items-end mb-2">
                    <span className="text-sm font-bold text-gray-700">Avance de firmas</span>
                    <span className="text-2xl font-black text-emerald-600">{ren.avance_pct}%</span>
                  </div>
                  <div className="w-full h-4 bg-gray-100 rounded-full overflow-hidden">
                    <div className="h-full bg-emerald-500 rounded-full transition-all duration-500" style={{ width: `${ren.avance_pct}%` }} />
                  </div>
                  <p className="text-xs text-gray-500 mt-1.5">
                    {ren.firmada} de {ren.total_a_renovar} matrículas firmadas por el apoderado.
                  </p>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="p-4 rounded-lg bg-blue-50 border border-blue-100">
                    <p className="text-2xl font-black text-blue-700">{ren.por_renovar}</p>
                    <p className="text-[11px] font-bold text-blue-900 uppercase tracking-wide">Por renovar</p>
                  </div>
                  <div className="p-4 rounded-lg bg-amber-50 border border-amber-100">
                    <p className="text-2xl font-black text-amber-700">{ren.pendiente_firma}</p>
                    <p className="text-[11px] font-bold text-amber-900 uppercase tracking-wide">Pendiente firma</p>
                  </div>
                  <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-100">
                    <p className="text-2xl font-black text-emerald-700">{ren.firmada}</p>
                    <p className="text-[11px] font-bold text-emerald-900 uppercase tracking-wide">Firmada</p>
                  </div>
                  <div className="p-4 rounded-lg bg-gray-50 border border-gray-200">
                    <p className="text-2xl font-black text-gray-600">{ren.egresado + ren.no_renueva}</p>
                    <p className="text-[11px] font-bold text-gray-500 uppercase tracking-wide">Egresa / No renueva</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-6 text-sm text-gray-500">Sin proceso de renovación para este año en sus cursos.</div>
            )}
          </div>

          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-slate-800 to-slate-700 text-white">
              <h3 className="font-bold text-lg flex items-center gap-2">
                <ShieldCheck size={20} /> Semáforo de Calidad del Dato
              </h3>
              <p className="text-slate-300 text-xs mt-0.5">
                Completitud por curso: dirección geolocalizable y apoderado registrado
              </p>
            </div>
            <div className="max-h-[420px] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-gray-50 border-b border-gray-200 text-[11px] uppercase tracking-wider text-gray-500">
                  <tr>
                    <th className="text-left p-3 font-medium">Curso</th>
                    <th className="text-center p-3 font-medium w-20">Alumnos</th>
                    <th className="text-left p-3 font-medium w-44">Dirección</th>
                    <th className="text-left p-3 font-medium w-44">Apoderado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {(datos?.calidad_por_curso ?? []).map((c) => (
                    <tr key={c.curso} className="hover:bg-gray-50">
                      <td className="p-3 font-semibold text-gray-800 leading-tight">{c.curso}</td>
                      <td className="p-3 text-center font-bold text-gray-700">{c.total}</td>
                      <td className="p-3"><Barra pct={c.pct_direccion} /></td>
                      <td className="p-3"><Barra pct={c.pct_apoderado} /></td>
                    </tr>
                  ))}
                  {(datos?.calidad_por_curso ?? []).length === 0 && (
                    <tr><td colSpan={4} className="p-6 text-center text-gray-500">Sin datos para este periodo.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="px-5 py-3 bg-gray-50 border-t border-gray-100 text-[11px] text-gray-500 flex gap-4">
              <span className="flex items-center gap-1"><span className="w-3 h-2 rounded bg-emerald-500 inline-block" /> ≥80%</span>
              <span className="flex items-center gap-1"><span className="w-3 h-2 rounded bg-amber-500 inline-block" /> 40–79%</span>
              <span className="flex items-center gap-1"><span className="w-3 h-2 rounded bg-red-500 inline-block" /> &lt;40%</span>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
