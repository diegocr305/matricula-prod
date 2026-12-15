import { useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { useDescarga } from '../../academico/hooks/useCursosPermitidos';
import { obtenerAnioAdmision } from '../../../config/anioAdmision';
import type { ColegioAvance } from '../../dashboard/hooks/useSemaforoAvance';

export interface ColegioRef { id_establecimiento: number; rbd: string | null; nombre: string | null }
export interface ColegioRanking extends ColegioRef { pct_avance: number | null; proyectados: number; matriculados: number }
export interface PuntoCurva { fecha: string; matriculados: number; firmadas: number; firmadas_cu: number; firmadas_papel: number }

export interface GrupoTotales {
  proyectados: number; matriculados: number; pct_avance: number | null; por_confirmar: number; pendientes_firma: number;
  firmadas_cu: number; firmadas_papel: number; nuevos_sae_sin_matricular: number; colegios_activos: number; colegios_total: number;
}
export interface SubgrupoTotales extends GrupoTotales { clave: 'vtf' | 'especial' | 'adultos' | 'otros'; titulo: string; rbds: string[] }
export interface TotalesPorGrupo {
  sae: GrupoTotales; subgrupos?: SubgrupoTotales[]; no_requiere: GrupoTotales; total_slep: GrupoTotales;
  /** Misma suma con la base del cuadro Proyección del Panel (sin educación especial ni adultos). */
  equivalente_panel?: { proyectados: number; matriculados: number; por_confirmar: number; pct_avance: number | null };
}
export interface VistaEjecutivaDatos {
  anio: number;
  indicadores: {
    proyectados: number; matriculados: number; pct_avance: number | null;
    firmadas_cu: number; firmadas_papel: number; nuevos_sae_sin_matricular: number;
    colegios_activos: number; colegios_total: number;
  };
  totales: TotalesPorGrupo;
  configuracion: {
    no_iniciado: ColegioRef[];
    en_configuracion: ColegioRef[];
    estructura_confirmada_sin_activar: ColegioRef[];
    con_cursos_sin_capacidad: ColegioRef[];
    con_cursos_sin_capacidad_cantidad?: number;
    activos_sin_firmas: ColegioRef[];
  };
  ranking: { mas_avance: ColegioRanking[]; mas_atrasados: ColegioRanking[] };
  colegios: ColegioAvance[];
  curva: PuntoCurva[];
  curva_disponible: boolean;
  /** Solo para TI: estado del envio semanal automatico. */
  informes?: { uatp_activo: boolean; director_activo: boolean; dia: number; dias?: number[]; hora: number };
}

/** Vista ejecutiva del proceso (GET /vista-ejecutiva). Solo conteos y nombres de colegios. */
export const useVistaEjecutiva = () => {
  const [anio, setAnio] = useState<number | null>(null);
  const [anioVigente, setAnioVigente] = useState<number | null>(null);
  const [datos, setDatos] = useState<VistaEjecutivaDatos | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const { descargar, error: errorDescarga } = useDescarga();

  useEffect(() => {
    let vigente = true;
    obtenerAnioAdmision().then((a) => { if (vigente) { setAnioVigente(a); setAnio(a); } });
    return () => { vigente = false; };
  }, []);

  useEffect(() => {
    if (anio === null) return;
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<VistaEjecutivaDatos>(`/vista-ejecutiva?anio=${anio}`)
      .then((d) => { if (vigente) setDatos(d); })
      .catch((e: any) => { if (vigente) { setDatos(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio]);

  const exportarPdf = () => anio !== null && descargar(`/vista-ejecutiva/exportar-pdf?anio=${anio}`, `Vista_ejecutiva_${anio}.pdf`);
  const exportarExcel = () => anio !== null && descargar(`/proceso-anual/monitoreo/exportar?anio=${anio}`, `Proceso_anual_${anio}.xlsx`);

  return { anio, setAnio, anioVigente, datos, cargando, error, errorDescarga, exportarPdf, exportarExcel };
};
