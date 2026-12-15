import { Download, FileText, LayoutDashboard } from 'lucide-react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { useVistaEjecutiva } from './hooks/useVistaEjecutiva';
import Indicadores from './components/Indicadores';
import TotalesSlep from './components/TotalesSlep';
import EstadoConfiguracion from './components/EstadoConfiguracion';
import CurvaAvance from './components/CurvaAvance';
import RankingAvance from './components/RankingAvance';
import TablaEstablecimientos from './components/TablaEstablecimientos';
import InformesCorreo from './components/InformesCorreo';
import { esTi, rolActual } from '../../config/roles';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';

/** Vista del Director Ejecutivo: avance del proceso de matricula del SLEP. Solo conteos, sin datos personales. */
export default function VistaEjecutiva() {
  const h = useVistaEjecutiva();
  const navigate = useNavigate();
  const ctx = useOutletContext<{ setColegioSeleccionado?: (id: string) => void }>() || {};

  const verEstablecimiento = (id: number) => {
    ctx.setColegioSeleccionado?.(String(id));
    navigate('/inicio');
  };

  const anios = h.anioVigente === null ? [] : [h.anioVigente - 1, h.anioVigente];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <LayoutDashboard className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Vista ejecutiva del proceso de matrícula</h1>
            <p className="text-sm text-gray-500">Avance del SLEP por establecimiento. Solo cifras, sin datos personales.</p>
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm text-gray-600 flex flex-col gap-1">
            Año
            <select className={entrada} value={h.anio ?? ''} onChange={(e) => h.setAnio(Number(e.target.value))} disabled={h.anio === null}>
              {anios.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <button
            className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
            onClick={h.exportarPdf} disabled={!h.datos}
          >
            <FileText className="w-4 h-4" /> Exportar PDF
          </button>
          <button
            className="inline-flex items-center gap-2 bg-white text-blue-900 border border-blue-900 px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-50 disabled:opacity-50"
            onClick={h.exportarExcel} disabled={!h.datos}
          >
            <Download className="w-4 h-4" /> Exportar Excel
          </button>
        </div>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.error}</p>}
      {h.errorDescarga && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.errorDescarga}</p>}

      {h.cargando ? (
        <p className="text-sm text-gray-500">Cargando… el cálculo de los establecimientos puede tardar unos segundos.</p>
      ) : h.datos && (
        <>
          <TotalesSlep t={h.datos.totales} curva={h.datos.curva_disponible ? h.datos.curva : []} />
          <Indicadores i={h.datos.indicadores} />
          <EstadoConfiguracion c={h.datos.configuracion} activos={h.datos.indicadores.colegios_activos} />
          <CurvaAvance curva={h.datos.curva} disponible={h.datos.curva_disponible} />
          <RankingAvance masAvance={h.datos.ranking.mas_avance} masAtrasados={h.datos.ranking.mas_atrasados} />
          <TablaEstablecimientos colegios={h.datos.colegios} alVer={verEstablecimiento} />
          {esTi(rolActual()) && (
            <details className="group">
              <summary className="cursor-pointer select-none text-sm font-semibold text-blue-900 bg-white border border-gray-200 rounded-xl px-4 py-3">
                Informes por correo (solo TI)
              </summary>
              <div className="mt-2"><InformesCorreo anio={h.datos.anio} informes={h.datos.informes} colegios={h.datos.colegios} /></div>
            </details>
          )}
        </>
      )}
    </div>
  );
}
