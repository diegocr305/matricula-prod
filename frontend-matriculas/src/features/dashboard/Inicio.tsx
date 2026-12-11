import React, { useState, useMemo } from 'react';
import { Users, UserMinus, GraduationCap, ChevronDown, ChevronUp, BarChart3, ChevronRight, AlertTriangle, RefreshCw, FileSignature, ClipboardCheck } from 'lucide-react';
import { useOutletContext } from 'react-router-dom';
import { useInicio2 } from './hooks/useInicio2';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import SemaforoCalidad from './components/SemaforoCalidad';
import MapaEjemplo from './components/MapaEjemplo';
import NivelFiltro from './components/NivelFiltro';
import BloqueFirmas from './components/BloqueFirmas';
import CuadroProyeccion from './components/CuadroProyeccion';
import InfoTip from '../../components/InfoTip';
import { ANIO_PROCESO } from '../proceso-anual/hooks/useProcesoAnual';
import SemaforoAvanceProceso from './components/SemaforoAvanceProceso';
import { puedeVerVistaEjecutiva, rolActual } from '../../config/roles';

export default function Inicio() {
  const { colegioSeleccionado } = useOutletContext<{ colegioSeleccionado: string }>();
  const {
    estadisticas,
    cargando,
    error,
    anioSeleccionado,
    setAnioSeleccionado,
    anioAdmision,
    nivelesSeleccionados,
    setNivelesSeleccionados
  } = useInicio2();

  const verSemaforoAvance = !colegioSeleccionado && puedeVerVistaEjecutiva(rolActual());
  const anioAvance = Number(anioSeleccionado) || anioAdmision || ANIO_PROCESO;
  const [tipoExpandido, setTipoExpandido] = useState<string | null>(null);
  const [nivelExpandido, setNivelExpandido] = useState<string | null>(null);
  // Estado para controlar qué datos estamos viendo (activos o retiros)
  const [vistaPrincipal, setVistaPrincipal] = useState<'activos' | 'retiros'>('activos');
  const [graficoActivo, setGraficoActivo] = useState<string>('activos');

  const categorizarNivel = (nombre: string) => {
    const textoNormalizado = nombre.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    
    if (
      textoNormalizado.includes('parvulo') || 
      textoNormalizado.includes('transicion') || 
      textoNormalizado.includes('kinder') || 
      textoNormalizado.includes('sala cuna') ||
      textoNormalizado.includes('medio mayor') ||
      textoNormalizado.includes('medio menor') ||
      textoNormalizado.includes('heterogeneo')
    ) {
      return 'Educación Parvularia';
    }
    
    if (textoNormalizado.includes('basico') || textoNormalizado.includes('basica')) {
      return 'Educación Básica';
    }
    
    if (textoNormalizado.includes('medio') || textoNormalizado.includes('media')) {
      return 'Educación Media';
    }
    
    if (textoNormalizado.includes('adulto')) {
      return 'Educación de Adultos';
    }
    
    return 'Otra Enseñanza';
  };

  // Función genérica para construir el árbol basada en un dataset (por_curso o por_curso_retiros)
  const construirArbol = (datos: any[]) => {
    if (!datos || !Array.isArray(datos)) return [];
    
    const categorias: Record<string, { tipo: string, total: number, niveles: Record<string, { display: string, total: number, cursos: any[] }> }> = {};
    
    datos.forEach((curso: any) => {
      const nombreSeguro = String(curso?.nombre || "");
      if (!nombreSeguro) return;

      const match = nombreSeguro.match(/^(.*?)\s+([A-Za-z])$/);
      const displayNivel = match ? match[1].trim() : nombreSeguro.trim(); 
      
      const tipoCategoria = categorizarNivel(displayNivel);

      if (!categorias[tipoCategoria]) {
        categorias[tipoCategoria] = { tipo: tipoCategoria, total: 0, niveles: {} };
      }
      
      const keyNivel = displayNivel
        .toLowerCase()
        .normalize("NFD") 
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/[º°]/g, "°")
        .replace(/\s+/g, "")
        .trim();

      if (!categorias[tipoCategoria].niveles[keyNivel]) {
        let nombreBonito = displayNivel.replace(/[º]/g, "°"); 
        nombreBonito = nombreBonito.charAt(0).toUpperCase() + nombreBonito.slice(1);

        categorias[tipoCategoria].niveles[keyNivel] = { display: nombreBonito, total: 0, cursos: [] };
      }
      
      const cantidad = Number(curso?.cantidad || 0);
      categorias[tipoCategoria].total += cantidad;
      categorias[tipoCategoria].niveles[keyNivel].total += cantidad;
      categorias[tipoCategoria].niveles[keyNivel].cursos.push(curso);
    });
    
    return Object.values(categorias).map(cat => ({
      ...cat,
      niveles: Object.values(cat.niveles)
    }));
  };

  // 🌟 NUEVO: Creamos los dos árboles independientemente
  const arbolActivos = useMemo(() => construirArbol(estadisticas?.por_curso || []), [estadisticas]);
  const arbolRetiros = useMemo(() => construirArbol(estadisticas?.por_curso_retiros || []), [estadisticas]); // Asume que el backend envía 'por_curso_retiros'

  // Decidimos qué árbol mostrar basado en la vista actual
  const arbolVisualizado = vistaPrincipal === 'activos' ? arbolActivos : arbolRetiros;

  const toggleTipo = (tipo: string) => {
    if (tipoExpandido === tipo) {
      setTipoExpandido(null);
      setNivelExpandido(null);
      setGraficoActivo(vistaPrincipal); // Retorna a 'activos' o 'retiros'
    } else {
      setTipoExpandido(tipo);
      setNivelExpandido(null);
      setGraficoActivo(tipo); 
    }
  };

  const toggleNivel = (nivelDisplay: string, tipoParent: string) => {
    if (nivelExpandido === nivelDisplay) {
      setNivelExpandido(null);
      setGraficoActivo(tipoParent); 
    } else {
      setNivelExpandido(nivelDisplay);
      setGraficoActivo(nivelDisplay); 
    }
  };

  const datosGrafico = useMemo(() => {
    if (!estadisticas?.historico || !Array.isArray(estadisticas.historico)) return [];

    return estadisticas.historico.map((hist: any) => {
      let valorParaGrafico = 0;

      if (graficoActivo === 'activos') {
        valorParaGrafico = hist.activos || 0;
      } else if (graficoActivo === 'retiros') {
        valorParaGrafico = hist.retiros || 0;
      } else {
        // Usamos el árbol actual para saber a qué categoría pertenece
        const esCategoria = arbolVisualizado.find(cat => cat.tipo === graficoActivo);
        // Dependiendo de la vista, extraemos los datos de la propiedad correspondiente del histórico
        const cursosHistorico = vistaPrincipal === 'activos' ? (hist.cursos || {}) : (hist.cursos_retiros || {}); // Asume 'cursos_retiros' en backend

        if (esCategoria) {
          let sumaCategoria = 0;
          Object.keys(cursosHistorico).forEach(nombreCurso => {
            if (categorizarNivel(nombreCurso) === graficoActivo) {
              sumaCategoria += cursosHistorico[nombreCurso];
            }
          });
          valorParaGrafico = sumaCategoria;
        } else {
          const llaveEncontrada = Object.keys(cursosHistorico).find(
            k => k.toLowerCase() === graficoActivo.toLowerCase()
          );
          valorParaGrafico = llaveEncontrada ? cursosHistorico[llaveEncontrada] : 0;
        }
      }

      return {
        anio: String(hist.anio),
        cantidad: valorParaGrafico
      };
    }); 
  }, [estadisticas, graficoActivo, arbolVisualizado, vistaPrincipal]);

  let tituloGrafico = "";
  let colorCabecera = "";
  const esVistaCategoria = arbolVisualizado.some(c => c.tipo === graficoActivo);

  if (graficoActivo === 'activos') {
    tituloGrafico = "Estudiantes Activos (General)";
    colorCabecera = "bg-blue-950";
  } else if (graficoActivo === 'retiros') {
    tituloGrafico = "Retiros Netos (General)";
    colorCabecera = "bg-red-700";
  } else if (esVistaCategoria) {
    tituloGrafico = `Análisis ${vistaPrincipal === 'retiros' ? 'Retiros' : 'Ocupación'}: ${graficoActivo}`;
    colorCabecera = vistaPrincipal === 'retiros' ? "bg-red-900" : "bg-indigo-900"; 
  } else {
    tituloGrafico = `${vistaPrincipal === 'retiros' ? 'Bajas' : 'Ocupación'}: ${graficoActivo}`;
    colorCabecera = vistaPrincipal === 'retiros' ? "bg-orange-700" : "bg-emerald-700"; 
  }

  // Clases de color para el acordeón, ESTÁTICAS (Tailwind no compila clases
  // construidas por interpolación como `bg-${x}-900`, por eso se definen completas).
  const esRetiros = vistaPrincipal === 'retiros';
  const tema = esRetiros
    ? { headerOn: 'bg-red-900 text-white', panel: 'bg-red-50/30',
        badgeOn: 'bg-white text-red-800', badgeOff: 'bg-red-100 text-red-800' }
    : { headerOn: 'bg-indigo-900 text-white', panel: 'bg-indigo-50/30',
        badgeOn: 'bg-white text-indigo-800', badgeOff: 'bg-indigo-100 text-indigo-800' };
  const sub = esRetiros
    ? { border: 'border-orange-100', nivelOn: 'bg-orange-700 text-white',
        nivelOff: 'hover:bg-orange-50 text-gray-700', chevron: 'text-orange-600',
        badgeOn: 'bg-white text-orange-800', badgeOff: 'bg-orange-100 text-orange-800',
        panel: 'bg-orange-50/50 border-orange-100', cursoBorder: 'border-orange-200',
        cursoText: 'text-orange-900' }
    : { border: 'border-emerald-100', nivelOn: 'bg-emerald-700 text-white',
        nivelOff: 'hover:bg-emerald-50 text-gray-700', chevron: 'text-emerald-600',
        badgeOn: 'bg-white text-emerald-800', badgeOff: 'bg-emerald-100 text-emerald-800',
        panel: 'bg-emerald-50/50 border-emerald-100', cursoBorder: 'border-emerald-200',
        cursoText: 'text-emerald-900' };

  return (
    <div className="space-y-6">
      
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 border-b border-gray-200 pb-4">
        <div>
          <h2 className="text-2xl font-extrabold text-blue-950">Panel de Control General</h2>
          <p className="text-sm text-gray-500 font-medium">Indicadores y estadísticas de matrícula oficial</p>
          <div className="mt-2 inline-flex items-center gap-2 px-3 py-1.5 bg-blue-50 border border-blue-200 rounded-lg text-xs font-medium text-blue-900 shadow-sm">
            <RefreshCw size={15} className="text-blue-600 shrink-0" />
            <span>
              Datos oficiales de matrícula (SIGE).
              {estadisticas?.ultima_actualizacion
                ? ` Última actualización: ${new Date(estadisticas.ultima_actualizacion).toLocaleString('es-CL', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}`
                : ''}
            </span>
          </div>
        </div>

        
        <div className="bg-white px-4 py-2 rounded-md border border-gray-300 shadow-sm flex items-center gap-3">
          <label className="text-xs font-bold text-gray-500 uppercase tracking-wider">
            Año Escolar:
          </label>
          <select 
            value={anioSeleccionado || ''} 
            onChange={(e) => setAnioSeleccionado(e.target.value)}
            className="border-none bg-transparent font-extrabold text-blue-900 focus:ring-0 cursor-pointer outline-none text-sm"
          >
            <option value="">Histórico (Todos)</option>
            {anioSeleccionado && !estadisticas?.anios_disponibles?.includes(Number(anioSeleccionado)) && (
              <option value={anioSeleccionado}>{anioSeleccionado}</option>
            )}
            {estadisticas?.anios_disponibles?.map((anio: number) => (
              <option key={anio} value={anio}>{anio}</option>
            ))}
          </select>
        </div>
        <NivelFiltro seleccionados={nivelesSeleccionados} onChange={setNivelesSeleccionados} />
      </div>

      {cargando ? (
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-12 flex flex-col items-center justify-center">
          <div className="w-10 h-10 border-4 border-blue-100 border-t-blue-900 rounded-full animate-spin mb-4"></div>
          <p className="text-gray-500 font-medium text-sm">Consultando indicadores oficiales...</p>
        </div>
      ) : error ? (
        <div className="bg-red-50 rounded-xl border border-red-200 p-8 text-center shadow-sm">
          <p className="text-red-700 font-bold text-lg mb-1">Error de Sistema</p>
          <p className="text-red-600 text-sm">{error}</p>
        </div>
      ) : (
        <>
          {(Number(anioSeleccionado) || ANIO_PROCESO) >= ANIO_PROCESO && (
            <CuadroProyeccion colegio={colegioSeleccionado} anio={Number(anioSeleccionado) || ANIO_PROCESO} niveles={nivelesSeleccionados} />
          )}
          <div className={`grid grid-cols-1 gap-6 ${estadisticas?.renovacion?.activa ? 'md:grid-cols-3' : 'md:grid-cols-2'}`}>
            <div 
              onClick={(e) => { 
                e.preventDefault(); 
                setVistaPrincipal('activos');
                setGraficoActivo('activos'); 
                setTipoExpandido(null); 
                setNivelExpandido(null); 
              }}
              className={`bg-white p-6 rounded-r-lg shadow-sm border transition-all cursor-pointer flex items-center gap-5 group relative ${vistaPrincipal === 'activos' ? 'border-blue-900 ring-2 ring-blue-100 bg-blue-50/30' : 'border-gray-200 border-l-4 border-l-blue-900 hover:bg-blue-50'}`}
            >
              <div className={`p-3 rounded-md transition-transform ${vistaPrincipal === 'activos' ? 'bg-blue-900 text-white shadow-md scale-110' : 'bg-blue-100 text-blue-900 group-hover:scale-110'}`}>
                <Users size={24} />
              </div>
              <div>
                <p className={`text-[11px] font-bold uppercase tracking-wider flex items-center gap-1 ${vistaPrincipal === 'activos' ? 'text-blue-900' : 'text-gray-500'}`}>
                  Matriculados {anioSeleccionado || ''}
                  <InfoTip titulo="Matriculados" texto="Alumnos con matrícula vigente (activa o pendiente de retiro, sin fecha de retiro) más la firmada que espera pasar a activa. No incluye pre-matrículas por confirmar, pendientes de firma, «No renueva» ni anuladas. Incluye todos los niveles, también educación especial y adultos." />
                </p>
                <p className="text-3xl font-black text-blue-950">{estadisticas?.matriculados ?? estadisticas?.total_activos ?? 0}</p>
                <p className="text-[10px] text-gray-400 mt-0.5">Todos los niveles, incluye educación especial y adultos</p>
              </div>
              <div className="ml-auto text-blue-300">
                 <BarChart3 size={24} className={vistaPrincipal === 'activos' ? 'text-blue-900' : 'opacity-50'} />
              </div>
            </div>

            {estadisticas?.renovacion?.activa && (
              <div
                className="bg-white p-6 rounded-r-lg shadow-sm border border-gray-200 border-l-4 border-l-amber-500 flex items-center gap-5"
              >
                <div className="p-3 rounded-md bg-amber-100 text-amber-700">
                  <RefreshCw size={24} />
                </div>
                <div>
                  <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500 flex items-center gap-1">
                    Pre-matrículas por confirmar
                    <InfoTip titulo="Pre-matrículas por confirmar" texto="Pre-matrículas generadas desde el año anterior en estado «Por renovar» que el apoderado aún no confirma. Pueden no concretarse. No cuenta retiradas ni anuladas. Incluye todos los niveles, también educación especial y adultos." />
                  </p>
                  <p className="text-3xl font-black text-amber-700">{estadisticas?.prematriculas_por_confirmar ?? 0}</p>
                  <p className="text-[10px] text-gray-400 mt-0.5">Todos los niveles, incluye educación especial y adultos</p>
                </div>
              </div>
            )}

            <div 
              onClick={(e) => { 
                e.preventDefault(); 
                setVistaPrincipal('retiros');
                setGraficoActivo('retiros'); 
                setTipoExpandido(null); 
                setNivelExpandido(null); 
              }}
              className={`bg-white p-6 rounded-r-lg shadow-sm border transition-all cursor-pointer flex items-center gap-5 group relative ${vistaPrincipal === 'retiros' ? 'border-red-600 ring-2 ring-red-100 bg-red-50/30' : 'border-gray-200 border-l-4 border-l-red-600 hover:bg-red-50'}`}
            >
              <div className={`p-3 rounded-md transition-transform ${vistaPrincipal === 'retiros' ? 'bg-red-600 text-white shadow-md scale-110' : 'bg-red-100 text-red-600 group-hover:scale-110'}`}>
                <UserMinus size={24} />
              </div>
              <div>
                <p className={`text-[11px] font-bold uppercase tracking-wider ${vistaPrincipal === 'retiros' ? 'text-red-700' : 'text-gray-500'}`}>
                  <span className="inline-flex items-center gap-1">
                    Retiros Netos
                    <InfoTip titulo="Retiros netos" texto="Alumnos con estado retirado o inactivo que no tienen otra matrícula activa, promovida o repitente en el mismo colegio y año. Un alumno cuenta una vez; las anuladas no se cuentan. Incluye todos los niveles." />
                  </span>
                </p>
                <p className="text-3xl font-black text-gray-800">{estadisticas?.total_inactivos || 0}</p>
                <p className="text-[10px] text-gray-400 mt-0.5">Excluye cambios de curso y anulaciones</p>
              </div>

              <div className="ml-auto text-red-300">
                 <BarChart3 size={24} className={vistaPrincipal === 'retiros' ? 'text-red-600' : 'opacity-50'} />
              </div>
            </div>
          </div>

          {/* SECCIÓN: PROCESO DE RENOVACIÓN (piloto) — solo si hay datos de renovación */}
          {estadisticas?.renovacion?.activa && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
              <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-indigo-900 to-blue-900 text-white">
                <h3 className="font-bold text-lg flex items-center gap-2">
                  <FileSignature size={20} /> Proceso de Renovación de Matrícula
                </h3>
                <p className="text-blue-200 text-xs mt-0.5">
                  Renovaciones y matrículas nuevas: confirmación y firma del apoderado {anioSeleccionado ? `· Año ${anioSeleccionado}` : ''}
                </p>
              </div>

              <div className="p-6 space-y-6">
                <BloqueFirmas ren={estadisticas.renovacion} />

                {/* Calidad del dato */}
                {estadisticas?.calidad_dato?.total > 0 && (
                  <div className="flex items-start gap-3 p-4 rounded-lg bg-slate-50 border border-slate-200">
                    <ClipboardCheck className="text-slate-500 mt-0.5 shrink-0" size={20} />
                    <div className="flex-1">
                      <p className="text-sm font-bold text-slate-700">
                        Calidad del dato: {estadisticas.calidad_dato.pct_con_apoderado}% con apoderado registrado
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {estadisticas.calidad_dato.con_apoderado} de {estadisticas.calidad_dato.total} estudiantes tienen apoderado cargado.
                        {estadisticas.calidad_dato.sin_apoderado > 0 && (
                          <span className="text-amber-700 font-semibold"> {estadisticas.calidad_dato.sin_apoderado} pendientes de completar en la renovación.</span>
                        )}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
            
            <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
              <div className="flex items-center gap-3 mb-5 border-b border-gray-200 pb-3">
                <GraduationCap className={vistaPrincipal === 'activos' ? "text-blue-900" : "text-red-700"} size={24} />
                <h3 className="text-lg font-extrabold text-gray-800 uppercase tracking-wide">
                  Estructura Académica {vistaPrincipal === 'retiros' && '(Bajas)'}
                </h3>
              </div>
              
              <div className="space-y-3 max-h-[450px] overflow-y-auto pr-2 custom-scrollbar">
                {arbolVisualizado.map((categoria: any, indexCat: number) => {
                  const estaCategoriaExpandida = tipoExpandido === categoria.tipo;

                  return (
                    <div key={indexCat} className="border border-gray-200 rounded-lg overflow-hidden transition-all shadow-sm">
                      <button 
                        type="button"
                        onClick={() => toggleTipo(categoria.tipo)}
                        className={`w-full flex justify-between items-center p-3 sm:p-4 transition-colors ${estaCategoriaExpandida ? tema.headerOn : 'bg-gray-50 hover:bg-gray-100 text-gray-800'}`}
                      >
                        <span className="font-extrabold text-sm sm:text-base text-left tracking-wide">{categoria.tipo}</span>
                        <div className="flex items-center gap-3 shrink-0">
                          <span className={`font-black px-3 py-1 rounded-full text-xs shadow-sm ${estaCategoriaExpandida ? tema.badgeOn : tema.badgeOff}`}>
                            {categoria.total}
                          </span>
                          {estaCategoriaExpandida ? <ChevronUp size={20} /> : <ChevronDown size={20} />}
                        </div>
                      </button>

                      {estaCategoriaExpandida && (
                        <div className={`${tema.panel} p-2 sm:p-4 animate-in slide-in-from-top-2 space-y-2`}>
                          {categoria.niveles.map((nivel: any, indexNiv: number) => {
                            const esteNivelExpandido = nivelExpandido === nivel.display;

                            return (
                              <div key={indexNiv} className={`border ${sub.border} rounded-lg bg-white overflow-hidden shadow-sm`}>
                                <button 
                                  type="button"
                                  onClick={() => toggleNivel(nivel.display, categoria.tipo)}
                                  className={`w-full flex justify-between items-center p-3 transition-colors ${esteNivelExpandido ? sub.nivelOn : sub.nivelOff}`}
                                >
                                  <div className="flex items-center gap-2">
                                    {!esteNivelExpandido && <ChevronRight size={16} className={sub.chevron} />}
                                    <span className="font-bold text-sm text-left">{nivel.display}</span>
                                  </div>
                                  <div className="flex items-center gap-2 shrink-0">
                                    <span className={`font-bold px-2.5 py-0.5 rounded text-xs ${esteNivelExpandido ? sub.badgeOn : sub.badgeOff}`}>
                                      {nivel.total}
                                    </span>
                                  </div>
                                </button>

                                {esteNivelExpandido && (
                                  <div className={`p-3 border-t ${sub.panel}`}>
                                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                      {nivel.cursos.map((curso: any, idx: number) => (
                                        <div key={idx} className={`flex justify-between items-center bg-white border ${sub.cursoBorder} px-3 py-2 rounded-md`}>
                                          <span className={`${sub.cursoText} text-xs font-bold truncate pr-2`} title={curso.nombre}>
                                            {curso.nombre}
                                          </span>
                                          <span className="font-black text-gray-600 text-xs">
                                            {curso.cantidad}
                                          </span>
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
                
                {arbolVisualizado.length === 0 && (
                  <div className="text-center py-8 bg-gray-50 rounded-lg border border-dashed border-gray-300">
                    <p className="text-sm text-gray-500 font-medium">No hay registros {vistaPrincipal === 'retiros' ? 'de retiros' : 'académicos'} para este periodo.</p>
                  </div>
                )}
              </div>
            </div>

            <div className="bg-white rounded-xl shadow-sm border border-gray-200 flex flex-col h-full min-h-[400px]">
              <div className={`p-5 border-b rounded-t-xl text-white transition-colors duration-300 ${colorCabecera}`}>
                <h3 className="font-bold text-lg flex items-center gap-2">
                  <BarChart3 size={20} />
                  Comparativa Anual: {tituloGrafico}
                </h3>
              </div>

              <div className="p-6 flex-1 flex flex-col justify-center min-h-[300px]">
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={datosGrafico} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E5E7EB" />
                    <XAxis dataKey="anio" axisLine={false} tickLine={false} tick={{ fill: '#6B7280', fontWeight: 600, fontSize: 12 }} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#6B7280', fontSize: 12 }} />
                    <Tooltip 
                      cursor={{ fill: 'transparent' }}
                      contentStyle={{ borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                    />
                    <Bar dataKey="cantidad" radius={[4, 4, 0, 0]}>
                      {datosGrafico.map((entry, index) => {
                        const anioActualView = anioSeleccionado || String(new Date().getFullYear());
                        const esSeleccionado = entry.anio === String(anioActualView);
                        
                        let color = '#D1D5DB'; 
                        if (graficoActivo === 'activos') {
                          color = esSeleccionado ? '#1E3A8A' : '#93C5FD'; 
                        } else if (graficoActivo === 'retiros') {
                          color = esSeleccionado ? '#DC2626' : '#FCA5A5'; 
                        } else if (arbolVisualizado.some(c => c.tipo === graficoActivo)) {
                          color = esSeleccionado ? (vistaPrincipal === 'retiros' ? '#7F1D1D' : '#312E81') : (vistaPrincipal === 'retiros' ? '#FCA5A5' : '#A5B4FC'); 
                        } else {
                          color = esSeleccionado ? (vistaPrincipal === 'retiros' ? '#C2410C' : '#047857') : (vistaPrincipal === 'retiros' ? '#FDBA74' : '#6EE7B7'); 
                        }

                        return <Cell key={`cell-${index}`} fill={color} className="transition-all duration-300" />;
                      })}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              
              <div className="px-6 py-4 bg-gray-50 rounded-b-xl border-t border-gray-100 text-xs text-gray-500 text-center">
                Visualizando línea de tiempo real extraída de los registros históricos del sistema SIGE.
              </div>
            </div>

          </div>

          {/* Semáforo de calidad del dato + Mapa de georreferenciación */}
          {verSemaforoAvance && <SemaforoAvanceProceso anio={anioAvance} />}
          <SemaforoCalidad anio={anioSeleccionado} />
          <MapaEjemplo anio={anioSeleccionado} establecimientoId={colegioSeleccionado} />
        </>
      )}
    </div>
  );
}
