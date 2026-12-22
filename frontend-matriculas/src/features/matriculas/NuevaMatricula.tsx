// NuevaMatricula.tsx
// Asistente único "Matricular estudiante" (5 pasos): Buscar, Situación, Datos y curso, Respaldos, Confirmar.
// Cubre: traslado desde otro colegio SLEP, nueva matrícula/reingreso y estudiante que viene de fuera del SLEP.
import AyudaTermino from '../../components/AyudaTermino';
import React from 'react';
import { Search, UserCheck, AlertCircle, CheckCircle, Mail, ChevronRight, ChevronLeft, AlertTriangle, Calendar, Edit3, Loader2, Globe, UserPlus, Info } from 'lucide-react';
import { etiquetaPlan } from '../../config/ensenanza';
import { useNuevaMatricula, ETIQUETAS_RESPALDO, MOTIVO_PENDIENTE_MIN } from './hooks/useNuevaMatricula';
import type { TipoRespaldo } from './hooks/useNuevaMatricula';
import Stepper from '../../components/Stepper';
import BannerSae from '../sae/BannerSae';
import DeclaracionAdmision from './components/DeclaracionAdmision';
import AvisoRestriccionesEstudiante from '../restricciones/AvisoRestriccionesEstudiante';
import { rolActual } from '../../config/roles';
import { ModalFaltantes } from './components/ModalFaltantes';
import { ModalExito } from './components/ModalExito';
import { ModalSalida } from './components/ModalSalida';
import { MAX_FILE_SIZE_BYTES } from '../../utils/fileValidation';
import SubirArchivo from '../../components/SubirArchivo';
import FormEstudianteNuevo from '../estudiantes/components/FormEstudianteNuevo';
import { etiquetaColegio } from '../../utils/colegio';
import ContadorOcupacionCurso from '../../components/ContadorOcupacionCurso';
import { motivoSaltoValido, MOTIVO_SALTO_MIN, MOTIVO_SALTO_MAX } from './utils/reingreso';

const TIPOS_ARCHIVO = '.pdf,.png,.jpg,.jpeg';
const CLASE_PRIMARIO = 'inline-flex items-center gap-2 h-10 px-5 bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-bold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] focus-visible:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed';
const CLASE_SECUNDARIO = 'inline-flex items-center gap-2 h-10 px-5 border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 text-sm font-bold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]';
const CLASE_TARJETA = 'bg-white border border-gray-200 p-6 space-y-5';
const CLASE_CAMPO = 'w-full border border-gray-300 p-2 text-sm outline-none focus:ring-2 focus:ring-[#006BB9] bg-white';

const TONOS = {
  info: 'bg-blue-50 border-blue-200 text-blue-900',
  alerta: 'bg-amber-50 border-amber-300 text-amber-900',
  exito: 'bg-emerald-50 border-emerald-300 text-emerald-900',
} as const;

export default function NuevaMatricula() {
  const {
    navigate, cargando, error, matriculaExitosa,
    rutBusqueda, estudiante,
    sugerencias, mostrarSugerencias, setMostrarSugerencias,
    handleEscribirBuscador, seleccionarEstudiante,
    modalFaltantes, setModalFaltantes, sinApoderado, idEstablecimientoActual,
    formulario, handleChange, establecimientosDb, esPerfilColegio,
    codigosDisponibles, cursosDisponibles, seleccionarCurso,
    colegioProcedencia, esTraslado, idEstablecimientoPrevio,
    alertasTransicion, tipoTransicion, motivoSalto, setMotivoSalto,
    alertasOferta, sobrecupoBloqueado, ocupacionOferta, cursoNoConfirmado,
    checkCertNotas, setCheckCertNotas, checkCertRetiro, setCheckCertRetiro,
    handleSubmit, generarComprobantePDF,
    cuposOcupados, limiteCupos, capacidadDeOferta,
    archivoResolucion, setArchivoResolucion,
    archivoTraslado, setArchivoTraslado,
    pasoActual, irSiguientePaso, irPasoAnterior,
    modalSalidaAbierto, confirmarSalida, cancelarSalida,
    modalAnioAbierto, setModalAnioAbierto, anioSiguiente, anioActualForm, cambiarAAnioSiguiente,
    fichaConfirmada, estadoActualizacion, mensajeAntiguedad, fechaUltimaActualizacion,
    formFaltantes, setFormFaltantes, handleFaltantesChange, guardarDatosFaltantes, guardandoFaltantes, copiarDomicilio,
    cargandoPreseleccion,
    busquedaGlobal, toggleBusquedaGlobal, buscarEstudianteDirecto, buscandoSugerencias, buscandoDirecto,
    situacion, sinResultados, modoEstudianteNuevo, registrarComoNuevo, alCrearseEstudiante, reiniciarBusqueda,
    esMigrante, setEsMigrante, idEstudianteCreado, archivoPromocion, setArchivoPromocion,
    subidas, reintentarSubida, idMatriculaCreada, invitacionFirma,
    aniosDisponibles,
    rutSae, evaluacionSae, cargandoSae, refrescarSae, bloqueoSae, precargaSae,
    textosDeclaracion, requiereDeclaracion, declaracionOpcion, setDeclaracionOpcion, declaracionMotivo, setDeclaracionMotivo,
    declaracionAceptada, setDeclaracionAceptada, declaracionCompleta,
    tipoRespaldo, cambiarTipoRespaldo, archivoRespaldo, setArchivoRespaldo, respaldoNoAplica,
    noPresento, setNoPresento, motivoPendiente, setMotivoPendiente, respaldoCompleto,
  } = useNuevaMatricula();

  const formatearFechaDisplay = (fechaStr: string | null) => {
    if (!fechaStr) return 'Sin registro previo';
    const d = new Date(fechaStr);
    return isNaN(d.getTime()) ? fechaStr : d.toLocaleDateString('es-CL', { day: '2-digit', month: 'short', year: 'numeric' });
  };

  const colegioDestino = establecimientosDb.find(e => String(e.id_establecimiento) === String(formulario.id_establecimiento));
  const hayPeligro = alertasTransicion.some(a => a.tipo === 'peligro');
  const necesitaTraslado = situacion.situacion === 'traslado' || (!!estudiante && !modoEstudianteNuevo && idEstablecimientoPrevio !== null && idEstablecimientoPrevio !== String(formulario.id_establecimiento));
  const etiquetaPromocion = modoEstudianteNuevo && esMigrante ? 'Convalidación de estudios' : 'Certificado de promoción';
  const pendientes = subidas.filter(s => s.estado === 'error');
  // Sobrecupo: al entrar al paso 4 se lleva al funcionario al bloque de la resolución (obligatoria).
  const panelResolucionRef = React.useRef<HTMLDivElement | null>(null);
  React.useEffect(() => {
    if (pasoActual === 4 && formulario.es_excedente) {
      panelResolucionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [pasoActual, formulario.es_excedente]);
  const mostrarFormNuevo = pasoActual === 3 && modoEstudianteNuevo && !idEstudianteCreado;
  const sinCoincidencias = mostrarSugerencias && !estudiante && !buscandoSugerencias && !buscandoDirecto && sugerencias.length === 0 && rutBusqueda.trim() !== '';

  const irAConfirmarRenovacion = () => {
    const fila = situacion.filaRelacionada;
    if (!fila?.id) return;
    navigate(`/matriculas/confirmar-renovacion/${fila.id}`, { state: { rut: estudiante?.run, curso: fila.curso, anio: fila.anio, idEstablecimiento: formulario.id_establecimiento } });
  };

  const tarjetaEstudiante = estudiante && (
    <div className="flex items-start gap-4 border border-gray-200 bg-slate-50 p-4">
      <UserCheck size={26} className="mt-1 shrink-0 text-[#006BB9]" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-lg font-bold text-gray-900">{estudiante.nombres} {estudiante.apellidos}</p>
        <p className="font-mono text-sm text-gray-600">RUN / IPE: {estudiante.run}</p>
        <p className="mt-0.5 flex items-center gap-1 text-xs text-gray-500">
          <Calendar size={13} aria-hidden="true" /> Última actualización: {formatearFechaDisplay(fechaUltimaActualizacion)}
        </p>
      </div>
    </div>
  );

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-10">

      {cargandoPreseleccion && !estudiante && (
        <div role="status" className="flex items-center gap-4 border border-blue-200 bg-blue-50 px-5 py-4">
          <Loader2 className="animate-spin text-[#006BB9] shrink-0" size={24} aria-hidden="true" />
          <div>
            <p className="font-bold text-blue-900 text-sm">Cargando los datos del estudiante...</p>
            <p className="text-xs text-blue-700 mt-0.5">Por favor espere mientras el sistema carga la información.</p>
          </div>
        </div>
      )}

      <div>
        <h2 className="text-2xl font-bold text-gray-800 mb-6">Matricular estudiante</h2>
        <Stepper
          pasoActual={pasoActual}
          pasos={[
            { titulo: 'Buscar', descripcion: 'RUN o IPE' },
            { titulo: 'Situación', descripcion: 'Ficha y procedencia' },
            { titulo: 'Datos y curso', descripcion: 'Colegio, plan y curso' },
            { titulo: 'Respaldos', descripcion: 'Documentos' },
            { titulo: 'Confirmar', descripcion: 'Firma y registro' },
          ]}
          className="max-w-3xl mx-auto"
        />
      </div>

      {/* Caso (c), paso 3: el estudiante nuevo se registra con su propio formulario (fuera del <form> de la matrícula). */}
      {mostrarFormNuevo && (
        <div className={CLASE_TARJETA}>
          <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 3: Datos del estudiante nuevo y curso</h3>
          <p className="text-sm text-gray-600">Registre al estudiante con sus apoderados y ficha médica. Luego elegirá el curso.</p>
          <FormEstudianteNuevo rutInicial={rutBusqueda} onCreado={alCrearseEstudiante} ocultarCabecera precarga={precargaSae} sinApoderado={sinApoderado} idEstablecimiento={idEstablecimientoActual} />
          <div className="pt-2">
            <button type="button" onClick={irPasoAnterior} className={CLASE_SECUNDARIO}><ChevronLeft size={18} aria-hidden="true" /> Volver</button>
          </div>
        </div>
      )}

      {!mostrarFormNuevo && (
      <form onSubmit={handleSubmit}>

        {/* PASO 1: BUSCAR */}
        {pasoActual === 1 && (
          <div className={CLASE_TARJETA}>
            <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 1: Buscar al estudiante</h3>
            <p className="text-sm text-gray-600">Busque por RUN, IPE o nombre. La búsqueda abarca todo el RGM del SLEP, así se detecta si viene de otro colegio.</p>

            {!estudiante && (
              <label className="inline-flex cursor-pointer select-none items-center gap-2 text-xs font-semibold text-gray-700">
                <input
                  type="checkbox" checked={!busquedaGlobal} onChange={(e) => toggleBusquedaGlobal(!e.target.checked)} disabled={buscandoDirecto}
                  className="h-4 w-4 cursor-pointer"
                />
                Buscar solo en este establecimiento
              </label>
            )}

            <div className="relative">
              <div className="flex gap-3">
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-2.5 text-gray-400" size={20} aria-hidden="true" />
                  <input
                    type="text" aria-label="RUN, IPE o nombre del estudiante"
                    placeholder={busquedaGlobal ? 'RUN, IPE o nombre en todo el RGM...' : 'RUN, IPE o nombre en este colegio...'}
                    value={rutBusqueda}
                    onChange={(e) => handleEscribirBuscador(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); buscarEstudianteDirecto(); } }}
                    onFocus={() => { if (sugerencias.length > 0 || buscandoSugerencias) setMostrarSugerencias(true); }}
                    className={`${CLASE_CAMPO} pl-10 pr-10 h-10`}
                    disabled={estudiante !== null || buscandoDirecto}
                  />
                  {buscandoSugerencias && <Loader2 size={18} className="absolute right-3 top-3 animate-spin text-[#006BB9]" aria-hidden="true" />}
                </div>
                {estudiante ? (
                  <button type="button" onClick={reiniciarBusqueda} className={CLASE_SECUNDARIO}>Cambiar alumno</button>
                ) : (
                  <button type="button" onClick={() => buscarEstudianteDirecto()} disabled={buscandoDirecto || !rutBusqueda.trim()} className={CLASE_PRIMARIO}>
                    {buscandoDirecto ? <><Loader2 className="animate-spin" size={18} aria-hidden="true" /> Buscando...</> : <><Search size={18} aria-hidden="true" /> Buscar</>}
                  </button>
                )}
              </div>

              {mostrarSugerencias && !estudiante && (buscandoSugerencias || sugerencias.length > 0) && (
                <ul className="absolute z-50 mt-1 max-h-64 w-full overflow-y-auto border border-gray-200 bg-white shadow-xl md:w-[calc(100%-120px)]">
                  {buscandoSugerencias ? (
                    <li className="flex items-center justify-center gap-2 bg-blue-50 p-4 text-sm text-blue-700"><Loader2 className="animate-spin" size={18} aria-hidden="true" /> Buscando...</li>
                  ) : (
                    sugerencias.map((est, idx) => (
                      <li key={est.id || est.run || idx}>
                        <button type="button" onClick={() => seleccionarEstudiante(est)} className="flex w-full flex-col border-b border-gray-100 p-3 text-left transition-colors hover:bg-blue-50">
                          <span className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-gray-800">{est.nombre_completo}</span>
                            <span className="flex items-center gap-1.5">
                              {est.curso && est.curso !== 'Sin Curso' && <span className="bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">{est.curso}</span>}
                              {busquedaGlobal && est.colegio && <span className="bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">{etiquetaColegio({ nombre: est.colegio })}</span>}
                            </span>
                          </span>
                          <span className="font-mono text-xs text-gray-500">RUN: {est.run || est.run_ipe || 'Sin registro'}</span>
                        </button>
                      </li>
                    ))
                  )}
                </ul>
              )}
            </div>

            {/* Sin coincidencias: bloque en el flujo de la página (no flota sobre el contenido). */}
            {sinCoincidencias && (
              <div role="status" className="flex flex-col gap-3 border border-gray-200 bg-gray-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm text-gray-700">No hay coincidencias para «{rutBusqueda.trim()}».</p>
                {!busquedaGlobal && (
                  <button type="button" onClick={() => toggleBusquedaGlobal(true)} className={CLASE_SECUNDARIO}><Globe size={16} aria-hidden="true" /> Buscar en todo el RGM</button>
                )}
              </div>
            )}

            {cargando && !estudiante && (
              <div role="status" className="flex items-center gap-3 border border-blue-200 bg-blue-50 p-4 text-blue-900">
                <Loader2 className="animate-spin text-[#006BB9] shrink-0" size={22} aria-hidden="true" />
                <p className="text-sm font-bold">Cargando el expediente del estudiante...</p>
              </div>
            )}

            {error && <div role="alert" className="border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

            <BannerSae
                evaluacion={evaluacionSae} cargando={cargandoSae} rut={rutSae} anio={formulario.anio_escolar}
                idEstablecimiento={formulario.id_establecimiento} rol={rolActual()} onCambio={refrescarSae}
                nombreAlumno={estudiante ? `${estudiante.nombres ?? ''} ${estudiante.apellidos ?? ''}`.trim() : undefined}
              />

            {estudiante && <AvisoRestriccionesEstudiante rut={rutSae} contexto="Verifique que el apoderado titular o suplente de esta matrícula no sea una de estas personas." rutsIngresados={[formFaltantes.rut_apoderado, formFaltantes.rut_suplente]} />}
            {sinResultados && !estudiante && (
              <div className="flex flex-col gap-3 border border-blue-200 bg-blue-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm text-blue-900">No encontramos a este estudiante en el SLEP Valparaíso. Si viene de otro sostenedor, de un colegio particular o del extranjero, regístrelo aquí y quedará matriculado al terminar.</p>
                <button type="button" onClick={registrarComoNuevo} disabled={bloqueoSae} className={`${CLASE_PRIMARIO} disabled:opacity-50`}><UserPlus size={18} aria-hidden="true" /> Registrar como estudiante nuevo</button>
              </div>
            )}
            {!estudiante && !sinResultados && (
              <button type="button" onClick={registrarComoNuevo} disabled={bloqueoSae} className="text-sm font-semibold text-[#006BB9] underline hover:text-[#25306B] disabled:opacity-50">
                El estudiante no está en el RGM: registrarlo como estudiante nuevo
              </button>
            )}

            {tarjetaEstudiante}

            <div className="flex justify-end border-t border-gray-100 pt-4">
              <button type="button" onClick={irSiguientePaso} disabled={!estudiante || bloqueoSae} className={CLASE_PRIMARIO}>Continuar <ChevronRight size={18} aria-hidden="true" /></button>
            </div>
          </div>
        )}

        {/* PASO 2: SITUACIÓN */}
        {pasoActual === 2 && (
          <div className={CLASE_TARJETA}>
            <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 2: Situación del estudiante</h3>

            {tarjetaEstudiante}

            <div role="status" className={`flex items-start gap-3 border p-4 text-sm ${TONOS[situacion.banner.tono]}`}>
              <Info size={20} className="mt-0.5 shrink-0" aria-hidden="true" />
              <p className="font-medium">{situacion.banner.texto}</p>
            </div>

            {modoEstudianteNuevo && (
              <label className="flex cursor-pointer items-start gap-3 border border-gray-200 bg-gray-50 p-3">
                <input type="checkbox" checked={esMigrante} onChange={(e) => setEsMigrante(e.target.checked)} className="mt-1 h-4 w-4" />
                <span>
                  <span className="block text-sm font-bold text-gray-800">Estudiante migrante</span>
                  <span className="block text-xs text-gray-500">Se solicitará la convalidación de estudios en lugar del certificado de promoción.</span>
                </span>
              </label>
            )}

            {situacion.situacion === 'renovacion' && (
              <div className="space-y-3 border border-amber-300 bg-amber-50 p-4">
                <p className="text-sm font-bold text-amber-900">Este estudiante tiene una renovación pendiente</p>
                <p className="text-xs text-amber-800">No se crea una matrícula nueva: la renovación se completa y se firma desde «Confirmar renovación».</p>
                <button type="button" onClick={irAConfirmarRenovacion} className={CLASE_PRIMARIO}>Ir a Confirmar renovación <ChevronRight size={18} aria-hidden="true" /></button>
              </div>
            )}

            {situacion.situacion === 'duplicado' && (
              <p className="text-xs text-gray-600">
                Puede revisar la matrícula vigente en <button type="button" onClick={() => navigate('/matriculas')} className="font-semibold text-[#006BB9] underline">Admisión Escolar</button>.
              </p>
            )}

            {estudiante && situacion.situacion !== 'renovacion' && (
              estadoActualizacion === 'vigente' && fichaConfirmada ? (
                <div className="flex items-center justify-between gap-3 border border-emerald-300 bg-emerald-50 p-4">
                  <div className="flex items-start gap-3">
                    <CheckCircle className="mt-0.5 shrink-0 text-emerald-600" size={22} aria-hidden="true" />
                    <div>
                      <p className="text-sm font-bold text-emerald-900">Ficha vigente (actualizada hace menos de 1 año)</p>
                      <p className="mt-0.5 text-xs text-emerald-700">{mensajeAntiguedad} Puede continuar o modificar los antecedentes si algo cambió.</p>
                    </div>
                  </div>
                  <button type="button" onClick={() => setModalFaltantes(true)} className={`${CLASE_SECUNDARIO} shrink-0`}><Edit3 size={14} aria-hidden="true" /> Modificar antecedentes</button>
                </div>
              ) : (
                <div className="space-y-3 border-2 border-amber-300 bg-amber-50 p-4">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="mt-0.5 shrink-0 text-amber-600" size={24} aria-hidden="true" />
                    <div>
                      <h4 className="text-sm font-black uppercase tracking-wide text-amber-900">Actualización obligatoria de la ficha</h4>
                      <p className="mt-1 text-xs leading-relaxed text-amber-800">
                        {mensajeAntiguedad} Cuando la información tiene más de 1 año o está incompleta, <strong>es obligatorio revisar y guardar nuevamente los antecedentes</strong> antes de matricular.
                      </p>
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <button type="button" onClick={() => setModalFaltantes(true)} className={CLASE_PRIMARIO}><UserCheck size={18} aria-hidden="true" /> Actualizar y validar ficha</button>
                  </div>
                </div>
              )
            )}

            <div className="flex justify-between border-t border-gray-100 pt-4">
              <button type="button" onClick={irPasoAnterior} className={CLASE_SECUNDARIO}><ChevronLeft size={18} aria-hidden="true" /> Volver</button>
              <button
                type="button" onClick={irSiguientePaso}
                disabled={situacion.situacion === 'renovacion' || bloqueoSae || (!!estudiante && !fichaConfirmada)}
                className={CLASE_PRIMARIO}
              >Continuar <ChevronRight size={18} aria-hidden="true" /></button>
            </div>
          </div>
        )}

        {/* PASO 3: DATOS Y CURSO */}
        {pasoActual === 3 && (
          <div className={CLASE_TARJETA}>
            <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 3: Datos y curso</h3>

            {estudiante && (
              <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-2 border border-gray-200 bg-slate-50 px-4 py-2 text-sm">
                <span className="font-bold text-gray-900">{estudiante.nombres} {estudiante.apellidos}</span>
                <span className="font-mono text-xs text-gray-600">{estudiante.run}</span>
              </div>
            )}

            <div>
              <div className="mb-1 flex items-center gap-1"><label htmlFor="nm-establecimiento" className="block text-sm font-medium text-gray-700">Establecimiento educacional</label><AyudaTermino termino="rbd" /></div>
              <select id="nm-establecimiento" name="id_establecimiento" value={formulario.id_establecimiento} onChange={handleChange} required disabled={esPerfilColegio} className={`${CLASE_CAMPO} font-medium ${esPerfilColegio ? 'bg-gray-100 text-gray-500' : ''}`}>
                {establecimientosDb.map((est) => (
                  <option key={est.id_establecimiento} value={est.id_establecimiento}>{etiquetaColegio(est)}</option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium text-gray-700">Colegio de procedencia</label>
                <input type="text" disabled value={colegioProcedencia || '—'} className={`${CLASE_CAMPO} ${esTraslado ? 'border-orange-300 bg-orange-50 text-orange-800' : 'bg-gray-100 text-gray-600'}`} />
              </div>
              <div>
                <label htmlFor="nm-anio" className="mb-1 block text-sm font-medium text-gray-700">Año escolar</label>
                <select id="nm-anio" required name="anio_escolar" value={formulario.anio_escolar} onChange={handleChange} className={CLASE_CAMPO}>
                  {aniosDisponibles.map(a => <option key={a} value={String(a)}>{a}</option>)}
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="nm-fecha" className="mb-1 block text-sm font-medium text-gray-700">Fecha de matrícula</label>
              <input id="nm-fecha" required type="date" name="fecha_matricula" value={formulario.fecha_matricula} onChange={handleChange} className={CLASE_CAMPO} />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex items-center gap-1"><label htmlFor="nm-plan" className="block text-sm font-medium text-gray-700">Plan de estudio</label><AyudaTermino termino="tipo_ensenanza" /></div>
                <select id="nm-plan" name="cod_tipo_ensenanza" value={formulario.cod_tipo_ensenanza} onChange={handleChange} required className={CLASE_CAMPO}>
                  {codigosDisponibles.length === 0 ? <option value="">No hay planes</option> : codigosDisponibles.map(item => <option key={item.codigo} value={item.codigo}>{etiquetaPlan(item.codigo, item.nombre)}</option>)}
                </select>
              </div>
              <div>
                <div className="mb-1 flex items-end justify-between">
                  <label htmlFor="nm-curso" className="block text-sm font-medium text-gray-700">Curso (sala)</label>
                  {formulario.cursoSeleccionado && (
                    <span className={`px-2 py-0.5 text-[10px] font-bold ${limiteCupos - cuposOcupados <= 0 ? 'bg-red-100 text-red-700' : 'border border-emerald-200 bg-emerald-50 text-emerald-700'}`}>
                      Vacantes: {Math.max(0, limiteCupos - cuposOcupados)} (capacidad {limiteCupos}{capacidadDeOferta ? ', según Oferta educativa' : ', referencial: no registrada en Oferta educativa'})
                    </span>
                  )}
                </div>
                <select
                  id="nm-curso" name="cursoSeleccionado" value={formulario.cursoSeleccionado} onChange={(e) => seleccionarCurso(e.target.value)} required
                  className={`${CLASE_CAMPO} font-bold ${cuposOcupados >= limiteCupos ? 'border-red-300 bg-red-50 text-red-800' : 'text-blue-800'}`}
                >
                  {cursosDisponibles.length === 0 ? <option value="">Seleccione un plan</option> : cursosDisponibles.map(curso => <option key={curso} value={curso}>{curso}</option>)}
                </select>
              </div>
            </div>

            {alertasTransicion.length > 0 && (
              <div className="flex flex-col gap-2">
                {alertasTransicion.map((alerta, index) => (
                  <div key={index} role={alerta.tipo === 'peligro' ? 'alert' : undefined} className={`flex items-start gap-2 border p-3 text-sm font-medium ${alerta.tipo === 'info' ? 'border-blue-200 bg-blue-50 text-blue-800' : alerta.tipo === 'alerta' ? 'border-orange-200 bg-orange-50 text-orange-800' : 'border-red-200 bg-red-50 text-red-800'}`}>
                    <span aria-hidden="true">{alerta.tipo === 'info' ? '✅' : alerta.tipo === 'alerta' ? '⚠️' : '🚨'}</span>
                    <p>{alerta.texto}</p>
                  </div>
                ))}
                {tipoTransicion === 'salto' && (
                  <div className="border border-red-200 bg-white p-3" data-testid="motivo-salto">
                    <label htmlFor="nm-motivo-salto" className="mb-1 block text-sm font-medium text-gray-700">
                      Motivo del salto de curso <span className="text-red-600">*</span>
                    </label>
                    <textarea
                      id="nm-motivo-salto" rows={2} value={motivoSalto} onChange={(e) => setMotivoSalto(e.target.value)}
                      maxLength={MOTIVO_SALTO_MAX}
                      placeholder="Ej: Estudió en un colegio particular y rindió validación de estudios."
                      aria-invalid={!motivoSaltoValido(motivoSalto)}
                      className={CLASE_CAMPO}
                    />
                    <p className="mt-1 text-xs text-gray-500">De {MOTIVO_SALTO_MIN} a {MOTIVO_SALTO_MAX} caracteres. Queda en las observaciones de la matrícula como «[Salto de curso]».</p>
                  </div>
                )}
              </div>
            )}

            {evaluacionSae?.grado_sugerido?.texto && (
              <p className="text-xs text-gray-600" data-testid="sae-grado-sugerido">
                Según el SAE, el alumno postuló a <strong>{evaluacionSae.grado_sugerido.texto}</strong>{evaluacionSae.grado_sugerido.jornada ? ` (${evaluacionSae.grado_sugerido.jornada})` : ''}. Es una referencia: usted elige el curso.
              </p>
            )}
            <BannerSae
                evaluacion={evaluacionSae} cargando={cargandoSae} rut={rutSae} anio={formulario.anio_escolar}
                idEstablecimiento={formulario.id_establecimiento} rol={rolActual()} onCambio={refrescarSae}
                nombreAlumno={estudiante ? `${estudiante.nombres ?? ''} ${estudiante.apellidos ?? ''}`.trim() : undefined}
                codTipo={formulario.cursoSeleccionado ? formulario.cod_tipo_ensenanza : undefined}
                codGrado={formulario.cursoSeleccionado ? formulario.cod_grado : undefined}
              />
            {formulario.cursoSeleccionado && evaluacionSae?.aviso_edad && (
              <div className="flex items-start gap-2 border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900" data-testid="aviso-edad">
                <span aria-hidden="true">⚠</span>
                <p>{evaluacionSae.aviso_edad.mensaje}</p>
              </div>
            )}

            {cursoNoConfirmado && (
              <div className="flex items-start gap-2 border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900" data-testid="aviso-curso-no-confirmado">
                <span aria-hidden="true">⚠</span>
                <p>Este curso no está en la estructura de cursos confirmada por el Director/a para el año. Pida que lo confirme antes de matricular.</p>
              </div>
            )}
            {formulario.cursoSeleccionado && <ContadorOcupacionCurso ocupacion={ocupacionOferta} curso={formulario.cursoSeleccionado} />}
            {alertasOferta.length > 0 && (
              <div className="flex flex-col gap-2" data-testid="alertas-oferta">
                {alertasOferta.map((alerta) => (
                  <div key={alerta.codigo} className={`flex items-start gap-2 border p-3 text-sm font-medium ${alerta.nivel === 'rojo' ? 'border-red-200 bg-red-50 text-red-800' : 'border-yellow-300 bg-yellow-50 text-yellow-900'}`}>
                    <span aria-hidden="true">{alerta.nivel === 'rojo' ? '🚨' : '⚠️'}</span>
                    <p>{alerta.texto}{alerta.codigo === 'sin_vacantes_rol' ? '' : ' Este aviso no impide matricular.'}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="border-t border-gray-200 pt-4">
              <h4 className="mb-2 text-sm font-bold uppercase tracking-wider text-gray-700">Tipo de matrícula</h4>
              <div className="flex flex-wrap gap-3">
                {['Definitiva', 'Provisoria'].map(t => (
                  <label key={t} className={`flex cursor-pointer items-center gap-2 border px-4 py-2 text-sm ${formulario.tipo_matricula === t ? 'border-[#006BB9] bg-blue-50 font-bold text-blue-900' : 'border-gray-300 bg-white text-gray-700'}`}>
                    <input type="radio" name="tipo_matricula" value={t} checked={formulario.tipo_matricula === t} onChange={handleChange} />
                    {t}
                  </label>
                ))}
              </div>
              <p className="mt-1 text-xs text-gray-500">Provisoria: el estudiante tiene documentos pendientes (ej. certificado de estudios o convalidación).</p>
            </div>

            {/* Avanzado: sobrecupo. Se abre solo cuando el curso no tiene vacantes. */}
            <details open={formulario.es_excedente} className="border-t border-gray-200 pt-4">
              <summary className="cursor-pointer text-sm font-bold uppercase tracking-wider text-gray-700">Condición de matrícula (cupos)</summary>
              <div className={`mt-3 border p-4 ${formulario.es_excedente ? (cuposOcupados >= limiteCupos ? 'border-red-200 bg-red-50' : 'border-orange-200 bg-orange-50') : 'border-gray-200 bg-gray-50'}`}>
                <label className="flex cursor-pointer items-start gap-3">
                  <input type="checkbox" name="es_excedente" checked={formulario.es_excedente} onChange={handleChange} disabled={cuposOcupados >= limiteCupos} className="mt-1 h-4 w-4" />
                  <span className={`text-sm font-bold ${cuposOcupados >= limiteCupos ? 'text-red-900' : 'text-gray-800'}`}>Matricular como estudiante excedente (sobrecupo autorizado) <AyudaTermino termino="sobrecupo" /></span>
                </label>
                {formulario.es_excedente && (
                  <div className="mt-4 space-y-4 border-t border-orange-200 pt-4">
                    <div>
                      <label htmlFor="nm-res-tipo" className="mb-1 block text-xs font-bold text-orange-800">Tipo de resolución <span className="text-red-500">*</span></label>
                      <select id="nm-res-tipo" required name="res_tipo" value={formulario.res_tipo} onChange={handleChange} className={CLASE_CAMPO}>
                        <option value="">Seleccione el tipo...</option>
                        <option value="Administrativa">Resolución Administrativa</option>
                        <option value="Judicial">Resolución Judicial</option>
                      </select>
                    </div>
                    {formulario.res_tipo && (
                      <div className="grid grid-cols-1 gap-4 border border-orange-200 bg-white p-4 sm:grid-cols-2">
                        <div className="sm:col-span-2">
                          <label htmlFor="nm-res-causa" className="mb-1 block text-xs font-bold text-gray-700">Causa / materia <span className="text-red-500">*</span></label>
                          <input id="nm-res-causa" required type="text" name="res_causa" value={formulario.res_causa} onChange={handleChange} placeholder="Ej: Vulneración de derechos..." className={CLASE_CAMPO} />
                        </div>
                        <div>
                          <label htmlFor="nm-res-num" className="mb-1 block text-xs font-bold text-gray-700">N° de resolución <span className="text-red-500">*</span></label>
                          <input id="nm-res-num" required type="text" name="res_numero" value={formulario.res_numero} onChange={handleChange} className={CLASE_CAMPO} />
                        </div>
                        <div>
                          <label htmlFor="nm-res-anio" className="mb-1 block text-xs font-bold text-gray-700">Año <span className="text-red-500">*</span></label>
                          <input id="nm-res-anio" required type="number" name="res_anio" value={formulario.res_anio} onChange={handleChange} className={CLASE_CAMPO} />
                        </div>
                        <div>
                          <label htmlFor="nm-res-trib" className="mb-1 block text-xs font-bold text-gray-700">Tribunal / entidad <span className="text-red-500">*</span></label>
                          <input id="nm-res-trib" required type="text" name="res_tribunal" value={formulario.res_tribunal} onChange={handleChange} className={CLASE_CAMPO} />
                        </div>
                        <div>
                          <label htmlFor="nm-res-fecha" className="mb-1 block text-xs font-bold text-gray-700">Fecha de emisión <span className="text-red-500">*</span></label>
                          <input id="nm-res-fecha" required type="date" name="fecha_resolucion_excedente" value={formulario.fecha_resolucion_excedente} onChange={handleChange} className={CLASE_CAMPO} />
                        </div>
                        <div role="note" className="sm:col-span-2 flex items-start gap-2 border-2 border-orange-400 bg-white p-3 text-sm font-bold text-orange-900">
                          <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                          <span>Deberá adjuntar el PDF de la resolución en el paso 4 (obligatorio). Sin el archivo no podrá continuar ni confirmar la matrícula.</span>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </details>

            <div className="flex justify-between border-t border-gray-100 pt-4">
              <button type="button" onClick={irPasoAnterior} className={CLASE_SECUNDARIO}><ChevronLeft size={18} aria-hidden="true" /> Volver</button>
              <button type="button" onClick={irSiguientePaso} disabled={hayPeligro || bloqueoSae || sobrecupoBloqueado || !formulario.cursoSeleccionado || (tipoTransicion === 'salto' && !motivoSaltoValido(motivoSalto))} className={CLASE_PRIMARIO}>Continuar <ChevronRight size={18} aria-hidden="true" /></button>
            </div>
          </div>
        )}

        {/* PASO 4: RESPALDOS */}
        {pasoActual === 4 && (
          <div className={CLASE_TARJETA}>
            <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 4: Respaldos</h3>
            <p className="text-sm text-gray-600">Adjunte el documento de respaldo. Si el apoderado no lo presentó, márquelo e indique el motivo: la matrícula se registra igual y queda pendiente en «Respaldos».</p>

            {respaldoNoAplica && (
              <p className="border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">
                Ingreso a educación parvularia sin curso anterior: no se requiere certificado de promoción. Puede continuar.
              </p>
            )}
            <div className={`space-y-3 border border-gray-200 p-4 ${respaldoNoAplica ? 'hidden' : ''}`}>
              <h4 className="text-sm font-bold text-gray-800">Documento de respaldo <span className="text-red-600">*</span></h4>
              <p className="text-xs text-gray-500">
                {situacion.situacion === 'traslado'
                  ? 'El estudiante viene de otro colegio durante el año: se pide el certificado de traslado o de alumno regular del colegio de origen. El colegio de origen será notificado.'
                  : modoEstudianteNuevo && esMigrante
                    ? 'Reconocimiento de estudios cursados en el extranjero.'
                    : 'Acredita la aprobación o repitencia del último curso (por ejemplo, si viene de otro sostenedor al inicio del año).'}
              </p>

              <div>
                <label htmlFor="nm-tipo-respaldo" className="mb-1 block text-sm font-medium text-gray-700">Tipo de documento</label>
                <select id="nm-tipo-respaldo" value={tipoRespaldo} onChange={(e) => cambiarTipoRespaldo(e.target.value as TipoRespaldo)} className={CLASE_CAMPO}>
                  {(Object.keys(ETIQUETAS_RESPALDO) as TipoRespaldo[]).map(t => <option key={t} value={t}>{ETIQUETAS_RESPALDO[t]}</option>)}
                </select>
              </div>

              {(tipoTransicion === 'reingreso' || tipoTransicion === 'salto') && (
                <p className="border border-amber-300 bg-amber-50 p-3 text-sm font-medium text-amber-900" data-testid="aviso-certificado-reingreso">
                  Obligatorio: certificado de promoción del último curso aprobado. Suba el archivo o marque «No presentó documento» e indique la fecha o nota de entrega.
                </p>
              )}
              <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-700">
                <input type="checkbox" checked={noPresento} onChange={(e) => setNoPresento(e.target.checked)} className="h-4 w-4" />
                No presentó documento
              </label>

              {noPresento ? (
                <div>
                  <label htmlFor="nm-motivo-pendiente" className="mb-1 block text-sm font-medium text-gray-700">Motivo <span className="text-red-600">*</span></label>
                  <textarea
                    id="nm-motivo-pendiente" rows={2} value={motivoPendiente} onChange={(e) => setMotivoPendiente(e.target.value)}
                    placeholder="Ej: El apoderado lo entregará la próxima semana."
                    aria-invalid={motivoPendiente.trim().length < MOTIVO_PENDIENTE_MIN}
                    className={CLASE_CAMPO}
                  />
                  <p className="mt-1 text-xs text-gray-500">La matrícula se registra igual y queda «Documento pendiente» en Respaldos (mínimo {MOTIVO_PENDIENTE_MIN} caracteres).</p>
                </div>
              ) : (
                <SubirArchivo
                  etiqueta={ETIQUETAS_RESPALDO[tipoRespaldo]} accept={TIPOS_ARCHIVO} maxBytes={MAX_FILE_SIZE_BYTES} ayuda="PDF, JPG o PNG. Máximo 5 MB."
                  archivos={archivoRespaldo ? [{ archivo: archivoRespaldo }] : []}
                  onAgregar={(a) => setArchivoRespaldo(a[0])} onQuitar={() => setArchivoRespaldo(null)}
                />
              )}
            </div>

            {formulario.es_excedente && (
              <div ref={panelResolucionRef} className={`space-y-2 border-2 p-4 ${archivoResolucion ? 'border-green-500 bg-green-50' : 'border-orange-500 bg-orange-50'}`}>
                <h4 className="flex items-center gap-2 text-sm font-bold text-orange-900">
                  <AlertTriangle size={18} aria-hidden="true" /> Resolución de sobrecupo obligatoria <span className="text-red-600">*</span>
                </h4>
                <p className="text-xs text-orange-900">Esta matrícula se registra como sobrecupo: adjunte el PDF de la resolución indicada en el paso anterior para continuar.</p>
                <SubirArchivo
                  etiqueta="Resolución de sobrecupo" accept=".pdf" maxBytes={MAX_FILE_SIZE_BYTES} ayuda="Formato PDF. Máximo 5 MB."
                  archivos={archivoResolucion ? [{ archivo: archivoResolucion }] : []}
                  onAgregar={(a) => setArchivoResolucion(a[0])} onQuitar={() => setArchivoResolucion(null)}
                />
              </div>
            )}

            <div className="flex justify-between border-t border-gray-100 pt-4">
              <button type="button" onClick={irPasoAnterior} className={CLASE_SECUNDARIO}><ChevronLeft size={18} aria-hidden="true" /> Volver</button>
              <button type="button" onClick={irSiguientePaso} disabled={(formulario.es_excedente && !archivoResolucion) || !respaldoCompleto} className={CLASE_PRIMARIO}>Continuar <ChevronRight size={18} aria-hidden="true" /></button>
            </div>
          </div>
        )}

        {/* PASO 5: CONFIRMAR */}
        {pasoActual === 5 && (
          <div className={CLASE_TARJETA}>
            <h3 className="font-semibold text-gray-700 border-b pb-2">Paso 5: Confirmar y enviar a firma</h3>

            <dl className="grid grid-cols-1 gap-x-6 gap-y-2 border border-gray-200 bg-slate-50 p-4 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-gray-500">Estudiante</dt><dd className="font-bold text-gray-900">{estudiante?.nombres} {estudiante?.apellidos}</dd></div>
              <div><dt className="text-xs text-gray-500">RUN / IPE</dt><dd className="font-mono">{estudiante?.run}</dd></div>
              <div><dt className="text-xs text-gray-500">Establecimiento</dt><dd>{colegioDestino ? etiquetaColegio(colegioDestino) : '—'}</dd></div>
              <div><dt className="text-xs text-gray-500">Curso y año</dt><dd>{formulario.cursoSeleccionado || '—'} · {formulario.anio_escolar}</dd></div>
              <div className="sm:col-span-2"><dt className="text-xs text-gray-500">Situación</dt><dd>{situacion.banner.texto}</dd></div>
              <div className="sm:col-span-2">
                <dt className="text-xs text-gray-500">Documentos adjuntos</dt>
                <dd>{[noPresento ? ('Pendiente: ' + ETIQUETAS_RESPALDO[tipoRespaldo] + ' (no presentó)') : (archivoRespaldo && ETIQUETAS_RESPALDO[tipoRespaldo]), formulario.es_excedente && archivoResolucion && 'Resolución de sobrecupo'].filter(Boolean).join(', ') || 'Ninguno'}</dd>
              </div>
            </dl>

            <div className="flex items-start gap-3 border border-blue-200 bg-blue-50 p-4">
              <AlertCircle className="mt-0.5 shrink-0 text-blue-600" size={20} aria-hidden="true" />
              <p className="text-xs text-blue-800">
                La religión, el acta de compromiso y las autorizaciones las responde el apoderado. Si el envío es <strong>Digital</strong>, las completa en el enlace de firma con Clave Única;
                si es <strong>Manual (papel)</strong>, los documentos impresos incluyen esos casilleros en blanco.
              </p>
            </div>

            <fieldset>
              <legend className="mb-3 font-bold text-gray-800">Método de firma de documentos</legend>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <label className={`flex cursor-pointer flex-col border-2 p-4 transition-all ${formulario.metodo_firma === 'Digital' ? 'border-[#006BB9] bg-blue-50/50' : 'border-gray-200 bg-white hover:border-blue-300'}`}>
                  <span className="mb-2 flex items-center justify-between">
                    <span className="flex items-center gap-2 font-bold text-blue-900"><Mail size={18} aria-hidden="true" /> Envío digital (Clave Única)</span>
                    <input type="radio" name="metodo_firma" value="Digital" checked={formulario.metodo_firma === 'Digital'} onChange={handleChange} className="h-5 w-5" />
                  </span>
                  <span className="text-xs leading-relaxed text-gray-600">El apoderado firma con su Clave Única, desde su celular, escaneando un código QR. <strong className="text-emerald-600">Recomendado.</strong></span>
                </label>
                <label className={`flex cursor-pointer flex-col border-2 p-4 transition-all ${formulario.metodo_firma === 'Manual' ? 'border-orange-500 bg-orange-50/50' : 'border-gray-200 bg-white hover:border-orange-300'}`}>
                  <span className="mb-2 flex items-center justify-between">
                    <span className="font-bold text-orange-900">Firma presencial (papel)</span>
                    <input type="radio" name="metodo_firma" value="Manual" checked={formulario.metodo_firma === 'Manual'} onChange={handleChange} className="h-5 w-5" />
                  </span>
                  <span className="text-xs leading-relaxed text-gray-600">Se genera un PDF con los documentos para imprimir y firmar en el establecimiento.</span>
                </label>
              </div>
            </fieldset>

            {subidas.length > 0 && (
              <ul className="space-y-2" aria-live="polite">
                {subidas.map(s => (
                  <li key={s.clave} className="border border-gray-200 px-3 py-2 text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-gray-800">{s.etiqueta}</span>
                      <span className={`text-xs font-semibold ${s.estado === 'error' ? 'text-red-700' : s.estado === 'completado' ? 'text-green-700' : 'text-gray-500'}`}>
                        {s.estado === 'subiendo' ? `Subiendo ${s.progreso}%` : s.estado === 'completado' ? 'Completado' : s.estado === 'error' ? (s.mensaje || 'Error al subir') : 'En cola'}
                      </span>
                      {s.estado === 'error' && <button type="button" onClick={() => reintentarSubida(s.clave)} className="text-xs font-semibold text-[#006BB9] underline">Reintentar</button>}
                    </div>
                  </li>
                ))}
              </ul>
            )}

            {requiereDeclaracion && textosDeclaracion && !idMatriculaCreada && (
              <DeclaracionAdmision
                textos={textosDeclaracion} nombre={`${estudiante?.nombres ?? ''} ${estudiante?.apellidos ?? ''}`.trim()} run={estudiante?.run ?? ''}
                opcion={declaracionOpcion} setOpcion={setDeclaracionOpcion} motivo={declaracionMotivo} setMotivo={setDeclaracionMotivo}
                aceptada={declaracionAceptada} setAceptada={setDeclaracionAceptada} deshabilitado={cargando}
              />
            )}
            {error && <div role="alert" className="border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

            <div className="flex justify-between border-t border-gray-100 pt-4">
              <button type="button" onClick={irPasoAnterior} disabled={cargando || !!idMatriculaCreada} className={CLASE_SECUNDARIO}><ChevronLeft size={18} aria-hidden="true" /> Volver</button>
              <button type="submit" disabled={cargando || bloqueoSae || sobrecupoBloqueado || (!declaracionCompleta && !idMatriculaCreada) || (formulario.es_excedente && !archivoResolucion && !idMatriculaCreada)} className={CLASE_PRIMARIO}>
                {cargando ? 'Procesando...' : idMatriculaCreada ? 'Reintentar subida de documentos' : (formulario.metodo_firma === 'Digital' ? 'Registrar y enviar a firma' : 'Generar documentos para firma')}
              </button>
            </div>
          </div>
        )}
      </form>
      )}

      <ModalFaltantes
        isOpen={modalFaltantes}
        onClose={() => setModalFaltantes(false)}
        estudiante={estudiante}
        formFaltantes={formFaltantes}
        handleFaltantesChange={handleFaltantesChange}
        setFormFaltantes={setFormFaltantes}
        guardarDatosFaltantes={guardarDatosFaltantes}
        guardandoFaltantes={guardandoFaltantes}
        copiarDomicilio={copiarDomicilio}
        sinApoderado={sinApoderado}
      />

      <ModalExito
        isOpen={matriculaExitosa}
        metodoFirma={formulario.metodo_firma}
        generarComprobantePDF={generarComprobantePDF}
        onVolver={() => navigate('/matriculas')}
        rutAlumno={estudiante?.run || estudiante?.run_ipe}
        anioEscolar={formulario.anio_escolar}
        documentosPendientes={pendientes}
        invitacionFirma={invitacionFirma}
        idMatricula={idMatriculaCreada}
        nombreEstudiante={[estudiante?.nombres, estudiante?.apellido_paterno].filter(Boolean).join(' ') + (formulario.cursoSeleccionado ? ` · ${formulario.cursoSeleccionado}` : '')}
        onReintentarDocumento={(clave) => reintentarSubida(clave as 'resolucion' | 'traslado' | 'promocion')}
      />

      {modalAnioAbierto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-labelledby="modal-anio-titulo">
          <div className="w-full max-w-lg rounded-lg bg-white p-6 shadow-xl">
            <h2 id="modal-anio-titulo" className="mb-3 text-lg font-semibold text-amber-800">¿Matricular en {anioActualForm}?</h2>
            <p className="mb-2 text-sm text-gray-700">
              El período vigente de admisión es el año <strong>{anioSiguiente}</strong>. Matricular en {anioActualForm} solo corresponde a un ingreso o
              traslado para el año que está terminando.
            </p>
            <p className="mb-5 text-sm text-gray-700">
              Si el alumno viene de otro colegio, esta matrícula cerrará como traslado la matrícula del colegio de origen.
            </p>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={() => { setModalAnioAbierto(false); handleSubmit({ preventDefault() {} } as React.FormEvent, true); }}
                className="rounded border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                Sí, matricular en {anioActualForm}
              </button>
              <button
                type="button"
                onClick={cambiarAAnioSiguiente}
                className="rounded bg-[#25306B] px-4 py-2 text-sm font-medium text-white hover:bg-[#1d2650]"
              >
                Cambiar a {anioSiguiente}
              </button>
            </div>
          </div>
        </div>
      )}

      <ModalSalida isOpen={modalSalidaAbierto} onCancelar={cancelarSalida} onConfirmar={confirmarSalida} />

    </div>
  );
}
