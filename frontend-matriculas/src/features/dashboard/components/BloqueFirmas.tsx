import InfoTip from '../../../components/InfoTip';
/** Bloque «Proceso de matrícula»: renovaciones y matrículas nuevas, avance de firmas y egresos del año anterior. */
export interface ProcesoMatricula {
  activa: boolean;
  por_confirmar?: number;
  por_renovar: number;
  pendiente_renovacion?: number;
  pendiente_nuevas?: number;
  pendiente_firma: number;
  firmada: number;
  firmada_clave_unica?: number;
  firmada_papel?: number;
  no_renueva: number;
  egresado: number;
  egresa_no_renueva?: number;
  total_a_renovar: number;
  avance_pct: number;
}

function Tarjeta({ valor, titulo, ayuda, clase, valorClase, tituloClase }: {
  valor: number; titulo: string; ayuda: string; clase: string; valorClase: string; tituloClase: string;
}) {
  return (
    <div className={`p-4 rounded-lg border ${clase}`}>
      <p className={`text-2xl font-black ${valorClase}`}>{valor}</p>
      <p className={`text-[11px] font-bold uppercase tracking-wide ${tituloClase} flex items-center gap-1`}>{titulo}<InfoTip titulo={titulo} texto={ayuda} /></p>
      <p className="text-[10px] text-gray-500 mt-1 leading-snug">{ayuda}</p>
    </div>
  );
}

export default function BloqueFirmas({ ren }: { ren: ProcesoMatricula }) {
  const porConfirmar = ren.por_confirmar ?? ren.por_renovar;
  const cu = ren.firmada_clave_unica ?? ren.firmada;
  const papel = ren.firmada_papel ?? 0;
  const egresa = ren.egresa_no_renueva ?? ren.egresado + ren.no_renueva;
  return (
    <div className="space-y-6">
      <div>
        <div className="flex justify-between items-end mb-2">
          <span className="text-sm font-bold text-gray-700">Avance de firmas</span>
          <span className="text-2xl font-black text-emerald-600">{ren.avance_pct}%</span>
        </div>
        <div className="w-full h-4 bg-gray-100 rounded-full overflow-hidden">
          <div className="h-full bg-emerald-500 rounded-full transition-all duration-500" style={{ width: `${Math.min(100, ren.avance_pct)}%` }} />
        </div>
        <p className="text-xs text-gray-500 mt-1.5">
          {ren.firmada} firmadas de {ren.total_a_renovar} (por confirmar + pendientes de firma + firmadas). Incluye renovaciones y matrículas nuevas.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <Tarjeta valor={porConfirmar} titulo="Por confirmar" clase="bg-blue-50 border-blue-100" valorClase="text-blue-700" tituloClase="text-blue-900"
          ayuda="Pre-matrículas de continuidad que el apoderado aún no confirma. Pueden no concretarse." />
        <Tarjeta valor={ren.pendiente_firma} titulo="Pendiente firma" clase="bg-amber-50 border-amber-100" valorClase="text-amber-700" tituloClase="text-amber-900"
          ayuda={`Esperan la firma del apoderado: ${ren.pendiente_renovacion ?? 0} renovaciones y ${ren.pendiente_nuevas ?? 0} matrículas nuevas.`} />
        <Tarjeta valor={cu} titulo="Firmada · Clave Única" clase="bg-emerald-50 border-emerald-100" valorClase="text-emerald-700" tituloClase="text-emerald-900"
          ayuda="Firmadas por el apoderado en SIMPLE con Clave Única." />
        <Tarjeta valor={papel} titulo="Firmada · papel" clase="bg-teal-50 border-teal-100" valorClase="text-teal-700" tituloClase="text-teal-900"
          ayuda="Firmadas en papel y registradas con el escaneo por el establecimiento." />
        <Tarjeta valor={egresa} titulo="Egresa / No renueva" clase="bg-gray-50 border-gray-200" valorClase="text-gray-600" tituloClase="text-gray-500"
          ayuda={`Egresados (${ren.egresado}) y marcados «No renueva» (${ren.no_renueva}) que ya no continúan este año, incluida la matrícula del año anterior.`} />
      </div>
    </div>
  );
}
