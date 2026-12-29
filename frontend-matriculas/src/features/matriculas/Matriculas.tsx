import React, { useEffect, useState } from 'react';
import { etiquetaPlan } from '../../config/ensenanza';
import { etiquetaColegio } from '../../utils/colegio';
import { Link } from 'react-router-dom';
import { AlertOctagon, CheckCircle2, Users, ChevronDown, ChevronUp, AlertCircle, Search, UserPlus, X } from 'lucide-react';
import Badge from '../../components/Badge';
import AyudaTermino from '../../components/AyudaTermino';
import { claveGlosarioRenovacion } from '../../config/glosarioEstados';
import MenuAcciones from '../../components/MenuAcciones';
import type { ItemMenuAcciones } from '../../components/MenuAcciones';
import { badgeEstadoMatricula, badgeRenovacion, badgeFirmaPendiente, firmaDigitalPendiente, esRepitenteRenovacion } from './utils/estadoBadge';
import { ModalQrFirma } from './components/ModalQrFirma';
import { listaParaEmitir } from './utils/reingreso';
import ModalFirmaManual from './components/ModalFirmaManual';
import ModalMarcarRepitente from './components/ModalMarcarRepitente';
import { faltaFichaFirmadaPapel, firmaManualDisponible, firmadaEnPapel, verEscaneoFirmaManual } from './utils/firmaManual';
import ModalEmisionDocumento from '../../components/ModalEmisionDocumento';
import IconoRestriccion from '../restricciones/IconoRestriccion';
import BannerRestricciones from '../restricciones/BannerRestricciones';
import { useMarcasRestricciones, useRestriccionesEstudiante } from '../restricciones/hooks/useRestricciones';
import ModalDescargaExcel from './components/ModalDescargaExcel';
import ModalLibroMatricula from './components/ModalLibroMatricula';
import BotonFichaEnBlanco from './components/BotonFichaEnBlanco';
import ModalDetalleMotivo from './components/ModalDetalleMotivo';
import ModalRespaldos from './components/ModalRespaldos';
import AlertasOtroColegio from './components/AlertasOtroColegio';
import ChecklistProceso from '../proceso-anual/ChecklistProceso';
import ModalAnularMatricula from '../../components/ModalAnularMatricula';
import ModalFormalizarRetiro from './components/ModalFormalizarRetiro';
import ModalSolicitudesAnulacion from '../../components/ModalSolicitudesAnulacion';
import { puedeDescargarPendientes, puedeVerNuevosSaePendientes, puedeAnularMatricula, puedeSolicitarAnulacion, puedeAutorizarExcepcionSae, puedeMarcarNoRenueva, puedeRegistrarFirmaManual, esSlep } from '../../config/roles';
import OcupacionPorCurso from './OcupacionPorCurso';
import BarraCursoFiltrado from './BarraCursoFiltrado';
import { useOcupacionPorCurso, buscarFilaCurso } from './hooks/useOcupacionPorCurso';
import { useNuevosSaePorMatricular, type NuevoSaePendiente } from './hooks/useNuevosSaePorMatricular';
import { ModalNuevosSae } from './NuevosSaePorMatricular';
import { ANIO_PROCESO } from '../proceso-anual/hooks/useProcesoAnual';
import ModalNoRenueva from './ModalNoRenueva';
import { useSaeGrilla, claveRunSae } from '../sae/hooks/useSae';
import ModalNoRenuevaSae from '../sae/ModalNoRenuevaSae';
import ModalSolicitudesSae from '../sae/ModalSolicitudesSae';
import { useMatriculas } from './hooks/useMatriculas';
import { obtenerAnioAdmision } from '../../config/anioAdmision'; 
import { API_BASE_URL } from '../../config/api';

const ESTADOS_ANULABLES = ['Activa', 'Pendiente Firma', 'Pendiente Retiro'];

export default function Matriculas() {
  const {
    colegioSeleccionado, setColegioSeleccionado, establecimientos, esPerfilGlobal,
    puedeEditar, puedeCargarSIGE, anioActual,
    cargando, error, subiendoArchivo,
    busqueda, setBusqueda,
    filtroAnio, setFiltroAnio,
    filtroCodigo, setFiltroCodigo,
    filtroCurso, setFiltroCurso,
    filtroEstado, setFiltroEstado, conteosEstado, descargandoPendientes, descargarPendientes,
    ordenEstado, setOrdenEstado,
    cargarMatriculas, aniosUnicos, codigosUnicos, cursosUnicos, estructuraColegio, matriculasProcesadas,
    modalCursoAbierto, setModalCursoAbierto, procesandoCurso,
    planDestino, setPlanDestino, cursoDestino, setCursoDestino, advertenciaNivel,
    enviarApoderadoCurso, setEnviarApoderadoCurso, correoApoderadoCurso, setCorreoApoderadoCurso,
    descargarLocalCurso, setDescargarLocalCurso,
    modalAbierto, setModalAbierto, procesandoRetiro, fechaRetiro, setFechaRetiro,
    enviarApoderadoRetiro, setEnviarApoderadoRetiro, correoApoderadoRetiro, setCorreoApoderadoRetiro,
    descargarLocalRetiro, setDescargarLocalRetiro,
    modalEmisionAbierto, setModalEmisionAbierto, datosEmision,
    matriculaSeleccionada,
    manejarSubidaCSV, abrirModalEmision, iniciarRetiro, confirmarRetiro, 
    iniciarCambioCurso, confirmarCambioCurso,
    motivoCambio, setMotivoCambio, corregirNivel, setCorregirNivel,
    mostrarCupos, cuposOcupados, capacidadSala, ocupacionSala, descargandoExcel, exportarAExcel,
    capacidadCursoDestino, cargandoCapacidadDestino, matriculadosCursoDestino, cursoDestinoLleno, cuposPorCurso, conteoCurso,
    cursoActual, estudiantesCursoDestino, cargandoEstudiantesDestino, esMismoCurso,
    modalExcelAbierto, setModalExcelAbierto,
    page, setPage, totalPages, total,
  } = useMatriculas();
  const [modalLibroAbierto, setModalLibroAbierto] = React.useState(false);
  const rolUsuario = (() => { try { return JSON.parse(localStorage.getItem('usuario') || 'null')?.rol as string | undefined; } catch { return undefined; } })();
  const puedeAnular = puedeAnularMatricula(rolUsuario);
  const puedeSolicitar = puedeSolicitarAnulacion(rolUsuario);
  const [anulando, setAnulando] = useState<{ id: number; nombre: string } | null>(null);
  const puedeFirmaManual = puedeRegistrarFirmaManual(rolUsuario);
  const [firmaManual, setFirmaManual] = useState<{ id: number; nombre: string; paso?: 1 | 2 } | null>(null);
  // SAE: excepciones usadas (badge), alumnos que se van con pre-matricula abierta (No renueva) y solicitudes pendientes.
  const puedeAutorizarSae = puedeAutorizarExcepcionSae(rolUsuario);
  const puedeNoRenueva = puedeMarcarNoRenueva(rolUsuario);
  const { excepciones: excepcionesSae, seVa: seVaSae, recargar: recargarSae } = useSaeGrilla(Number(filtroAnio) || anioActual, colegioSeleccionado, puedeAutorizarSae);
  // Restricciones de personas (orden judicial): ícono en la grilla y aviso en el retiro (no_retirar pide confirmación explícita).
  const { tieneRestriccion } = useMarcasRestricciones(matriculasProcesadas.map((m: any) => m.estudiante_rut));
  const { restricciones: restriccionesRetiro } = useRestriccionesEstudiante(modalAbierto ? matriculaSeleccionada?.estudiante_rut : null);
  const [confirmaNoRetirar, setConfirmaNoRetirar] = useState(false);
  const hayNoRetirar = restriccionesRetiro.some((r) => r.tipo === 'no_retirar');
  const bloqueaRetiro = hayNoRetirar && !confirmaNoRetirar;
  React.useEffect(() => { if (!modalAbierto) setConfirmaNoRetirar(false); }, [modalAbierto]);
  const excepcionPorMatricula = React.useMemo(() => {
    const m = new Map<number, string>();
    excepcionesSae.forEach(e => { if (e.estado === 'usada' && e.id_matricula != null) m.set(e.id_matricula, e.motivo); });
    return m;
  }, [excepcionesSae]);
  const pendientesSae = excepcionesSae.filter(e => e.estado === 'solicitada').length;
  const [noRenueva, setNoRenueva] = useState<{ id: number; nombre: string } | null>(null);
  const [noRenuevaGeneral, setNoRenuevaGeneral] = useState<{ id: number; nombre: string } | null>(null);
  // Ocupación por curso: una sola consulta para la tabla plegable y la barra del curso filtrado.
  const [tablaOcupacionAbierta, setTablaOcupacionAbierta] = useState(false);
  const anioOcupacion = Number(filtroAnio) || anioActual;
  const ocupacionCursos = useOcupacionPorCurso(anioOcupacion, colegioSeleccionado, Boolean(colegioSeleccionado) && (tablaOcupacionAbierta || (filtroCurso !== '' && filtroAnio !== '')));
  // Nuevos SAE por matricular (steering 27): del colegio para el aviso del proceso y del grado del curso filtrado para la barra.
  const filaCursoFiltrado = filtroCurso !== '' && filtroAnio !== '' ? buscarFilaCurso(ocupacionCursos.filas, filtroCurso) : null;
  const nuevosSaeColegio = useNuevosSaePorMatricular(ANIO_PROCESO, colegioSeleccionado, Boolean(colegioSeleccionado));
  const nuevosSaeCurso = useNuevosSaePorMatricular(anioOcupacion, colegioSeleccionado, Boolean(colegioSeleccionado && filaCursoFiltrado), filaCursoFiltrado?.cod_tipo_ensenanza, filaCursoFiltrado?.cod_grado);
  const puedeVerListaNuevosSae = puedeVerNuevosSaePendientes(rolUsuario);
  const [listaNuevosSae, setListaNuevosSae] = useState<{ titulo: string; anio: number; items: NuevoSaePendiente[] } | null>(null);
  const [modalSaeAbierto, setModalSaeAbierto] = useState(false);
  // Reenvío de la invitación a firmar en SIMPLE (al titular y suplente, o a otro correo).
  const reenviarInvitacion = async (id: number, otroCorreo: boolean) => {
    let correo: string | null = null;
    if (otroCorreo) {
      correo = (window.prompt('Correo al que enviar la invitación a firmar:') || '').trim();
      if (!correo) return;
    }
    try {
      const resp = await fetch(`${API_BASE_URL}/matriculas/${id}/invitacion-firma`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem('token')}` },
        body: JSON.stringify({ correo }),
      });
      const datos = await resp.json().catch(() => ({}));
      window.alert(resp.ok ? `Invitación a firmar en cola de envío a: ${(datos.destinos || []).join(', ')}` : (datos.detail || 'No se pudo reenviar la invitación.'));
    } catch {
      window.alert('No se pudo reenviar la invitación. Revise su conexión.');
    }
  };
  const [modalSolicitudesAbierto, setModalSolicitudesAbierto] = useState(false);
  const [pendientesAnulacion, setPendientesAnulacion] = useState(0);
  const cargarPendientesAnulacion = React.useCallback(async () => {
    if (!puedeAnular) return;
    try {
      const resp = await fetch(`${API_BASE_URL}/anulaciones`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
      if (resp.ok) setPendientesAnulacion((await resp.json()).length);
    } catch { /* sin migración o sin red: el botón simplemente no muestra contador */ }
  }, [puedeAnular]);
  React.useEffect(() => { cargarPendientesAnulacion(); }, [cargarPendientesAnulacion]);

  const [mostrarListaDestino, setMostrarListaDestino] = useState(false);
  const [modalDetalleMotivoAbierto, setModalDetalleMotivoAbierto] = useState(false);
  const [idMatriculaDetalleMotivo, setIdMatriculaDetalleMotivo] = useState<number | null>(null);
  const [modoDetalleMotivo, setModoDetalleMotivo] = useState<'retiro' | 'cambio_curso'>('retiro');

  const [respaldos, setRespaldos] = useState<{ id: number; nombre: string; observaciones?: string; firmaPendiente?: boolean } | null>(null);

  const abrirModalDetalleMotivo = (id: number, modo: 'retiro' | 'cambio_curso') => {
    setIdMatriculaDetalleMotivo(id);
    setModoDetalleMotivo(modo);
    setModalDetalleMotivoAbierto(true);
  };

  const formatearNombreCorto = (nombre?: string) => {
    if (!nombre || nombre === 'Pendiente' || nombre === 'Sin registro') {
      return nombre || 'Pendiente';
    }
    const palabras = nombre.trim().split(/\s+/);
    if (palabras.length <= 2) return nombre;
    return `${palabras[0]} ${palabras[1]}`;
  };

  // "Más filtros" parte desplegado para que plan, curso y estado se vean sin un clic extra.
  const [masFiltros, setMasFiltros] = useState(true);
  const [qrFirma, setQrFirma] = useState<{ nombre: string; rut: string; anio: number | string } | null>(null);
  const [repitenteMat, setRepitenteMat] = useState<{ id: number; nombre: string } | null>(null);
  const [retiroSinEncuesta, setRetiroSinEncuesta] = useState<{ id: number; nombre: string } | null>(null);

  const abrirAdjunto = (tipo: 'resolucion' | 'traslado', id: number) => {
    const token = localStorage.getItem('token');
    window.open(`${API_BASE_URL}/documentos/adjunto?tipo=${tipo}&id=${id}&token=${token}`, '_blank');
  };

  const limpiarFiltros = () => {
    setBusqueda('');
    setFiltroCodigo('');
    setFiltroCurso('');
    setFiltroEstado('');
    setPage(1);
  };

  const ETIQUETA_ESTADO: Record<string, string> = {
    matriculados: 'Matriculados (firmados)',
    faltan_por_renovar: 'Faltan por renovar',
    pendientes_firma: 'Pendientes de firma',
    Activa: 'Solo activas',
    traslados: 'Traslados intercolegio',
    Inactiva: 'Inactivas / retirados',
    'Pendiente Retiro': 'Pendientes de retiro',
    Pendiente_Traslado: 'Traslados pendientes',
    Anulada: 'Anuladas',
    por_confirmar: 'Por confirmar (pre-matrículas)',
  };

  // Chips de filtros activos (cada uno se puede quitar)
  const chips: { clave: string; texto: string; quitar: () => void }[] = [
    ...(busqueda ? [{ clave: 'busqueda', texto: `Búsqueda: ${busqueda}`, quitar: () => setBusqueda('') }] : []),
    ...(filtroCodigo ? [{ clave: 'plan', texto: `Plan: ${etiquetaPlan(filtroCodigo, estructuraColegio[String(filtroCodigo)]?.nombrePlan)}`, quitar: () => setFiltroCodigo('') }] : []),
    ...(filtroCurso ? [{ clave: 'curso', texto: `Curso: ${filtroCurso}`, quitar: () => setFiltroCurso('') }] : []),
    ...(filtroEstado ? [{ clave: 'estado', texto: `Estado: ${ETIQUETA_ESTADO[filtroEstado] || filtroEstado}`, quitar: () => setFiltroEstado('') }] : []),
  ];

  // Anios en que se puede mover de curso: el calendario y, si el periodo de admision esta abierto, el de admision (nunca anios pasados).
  const [anioAdmision, setAnioAdmision] = useState<number>(anioActual);
  useEffect(() => { obtenerAnioAdmision().then(setAnioAdmision).catch(() => undefined); }, []);
  const claseControl = 'h-9 border border-gray-300 rounded-md px-2 text-sm bg-white text-gray-800 focus:outline-none focus:ring-2 focus:ring-[#006BB9] disabled:bg-gray-100 disabled:text-gray-400';

  // Una acción principal visible según el estado + menú "⋯" con el resto (mismas condiciones que la grilla anterior)
  const renderAcciones = (mat: any) => {
    const pendienteTraslado = !!mat.motivo_cambio_curso?.startsWith('PENDIENTE_TRASLADO');
    // «Pendiente Firma» con firma digital ya recibida (Firmada) está lista para emitir mientras el barrido la pasa a Activa.
    const esActiva = mat.estado === 'Activa';
    // Mover de curso: Activa o Pendiente Firma (la firma pertenece a la matricula, no al curso); las pre-matriculas "Por renovar" usan Confirmar renovacion.
    const puedeMoverCurso = (esActiva || mat.estado === 'Pendiente Firma') && puedeEditar && !pendienteTraslado
      && (mat.anio_escolar === anioActual || mat.anio_escolar === anioAdmision) && mat.estado_renovacion !== 'Por renovar';
    const listaEmitir = listaParaEmitir(mat);
    const esRetirada = mat.estado === 'Inactiva' || mat.estado === 'Retirado' || mat.estado === 'Retirada';
    const enRenovacion = mat.estado_renovacion === 'Por renovar' || mat.estado_renovacion === 'Pendiente firma';
    const muestraMotivoTraslado = (mat.motivo_cambio_curso && !pendienteTraslado) ||
      (mat.observaciones && mat.observaciones.toLowerCase().includes('traslado formalizado'));
    const clasePrimaria = 'inline-flex items-center h-8 px-3 rounded-md text-xs font-semibold whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] transition-colors';

    let primaria: React.ReactNode = null;
    if (puedeEditar && mat.estado_renovacion === 'Por renovar' && esActiva) {
      primaria = (
        <Link
          to={`/matriculas/confirmar-renovacion/${mat.id_matricula}`}
          state={{ rut: mat.estudiante_rut, curso: mat.curso, anio: mat.anio_escolar, idEstablecimiento: colegioSeleccionado }}
          className={`${clasePrimaria} bg-[#006BB9] text-white hover:bg-[#25306B]`}
          title="Actualizar datos del apoderado y estudiante y enviar a firma"
        >
          Confirmar renovación
        </Link>
      );
    } else if (mat.estado === 'Pendiente Retiro') {
      primaria = (
        <a
          href={`/encuesta-retiro/${mat.id_matricula}`}
          target="_blank"
          rel="noopener noreferrer"
          className={`${clasePrimaria} bg-amber-500 text-white hover:bg-amber-600`}
          title="Abrir el cuestionario confidencial de retiro"
        >
          Completar encuesta
        </a>
      );
    } else if (listaEmitir && !enRenovacion) {
      primaria = (
        <button
          type="button"
          onClick={() => abrirModalEmision(mat.id_matricula, 'MATRICULA')}
          className={`${clasePrimaria} border border-emerald-600 text-emerald-700 hover:bg-emerald-50`}
        >
          Emitir documento
        </button>
      );
    } else if (esRetirada) {
      primaria = (
        <button
          type="button"
          onClick={() => abrirModalDetalleMotivo(mat.id_matricula, 'retiro')}
          className={`${clasePrimaria} border border-amber-600 text-amber-800 hover:bg-amber-50`}
          title="Ver causa y motivos detallados del retiro"
        >
          Ver motivo
        </button>
      );
    }

    const items: ItemMenuAcciones[] = [
      {
        clave: 'cert-retiro',
        texto: 'Certificado de retiro',
        onClick: () => abrirModalEmision(mat.id_matricula, 'RETIRO'),
        oculto: !esRetirada,
      },
      {
        clave: 'motivo-traslado',
        texto: 'Motivo de traslado',
        onClick: () => abrirModalDetalleMotivo(mat.id_matricula, 'cambio_curso'),
        oculto: !muestraMotivoTraslado,
      },
      {
        clave: 'justificar-traslado',
        texto: 'Justificar traslado',
        href: `/encuesta-cambio-curso/${mat.id_matricula}`,
        oculto: !(pendienteTraslado && esActiva),
      },
      {
        clave: 'mover',
        texto: 'Mover de curso',
        onClick: () => iniciarCambioCurso(mat.id_matricula, mat.curso, mat.cod_tipo_ensenanza),
        oculto: !puedeMoverCurso,
      },
      {
        clave: 'repitente',
        texto: 'Marcar repitente',
        onClick: () => setRepitenteMat({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        // Matricula ya renovada o firmada del anio: vuelve al grado del anio anterior conservando la firma. Las "Por renovar"
        // usan la casilla de Confirmar renovacion.
        oculto: !puedeMoverCurso,
      },
      {
        clave: 'resolucion',
        texto: 'Resolución de sobrecupo (PDF)',
        onClick: () => abrirAdjunto('resolucion', mat.id_matricula),
        oculto: !mat.ruta_documento_resolucion,
      },
      {
        clave: 'cert-traslado',
        texto: 'Certificado de traslado',
        onClick: () => abrirAdjunto('traslado', mat.id_matricula),
        oculto: !mat.ruta_documento_traslado,
      },
      {
        clave: 'qr-firma',
        texto: 'Ver QR / enlace de firma',
        onClick: () => setQrFirma({ nombre: `${mat.estudiante_nombre} · ${mat.curso}`, rut: mat.estudiante_rut, anio: mat.anio_escolar }),
        oculto: !firmaDigitalPendiente(mat),
      },
      {
        clave: 'firma-manual',
        texto: 'Firma manual (papel)',
        onClick: () => setFirmaManual({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        oculto: !(puedeFirmaManual && firmaManualDisponible(mat)),
      },
      {
        clave: 'escaneo-firma-manual',
        texto: 'Ver escaneo de firma manual',
        onClick: () => { verEscaneoFirmaManual(mat.id_matricula).catch((e: any) => window.alert(e.message || 'No se pudo abrir el escaneo.')); },
        oculto: !mat.tiene_escaneo_firma_manual,
      },
      {
        clave: 'reenviar-invitacion',
        texto: 'Reenviar invitación a firmar',
        onClick: () => reenviarInvitacion(mat.id_matricula, false),
        oculto: !(puedeEditar && mat.estado !== 'Anulada' && (mat.estado_renovacion === 'Pendiente firma' || firmaDigitalPendiente(mat))),
      },
      {
        clave: 'reenviar-invitacion-otro',
        texto: 'Enviar invitación a otro correo',
        onClick: () => reenviarInvitacion(mat.id_matricula, true),
        oculto: !(puedeEditar && mat.estado !== 'Anulada' && (mat.estado_renovacion === 'Pendiente firma' || firmaDigitalPendiente(mat))),
      },
      {
        clave: 'respaldos',
        texto: 'Respaldos',
        onClick: () => setRespaldos({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}`, observaciones: mat.observaciones,
          firmaPendiente: puedeFirmaManual && firmaManualDisponible(mat) }),
      },
      {
        clave: 'no-renueva-sae',
        texto: 'No renueva (SAE)',
        onClick: () => setNoRenueva({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        peligro: true,
        oculto: !(puedeAutorizarSae && enRenovacion && mat.estado !== 'Anulada' && seVaSae.has(claveRunSae(mat.estudiante_rut))),
      },
      {
        clave: 'no-renueva',
        texto: 'No renueva',
        onClick: () => setNoRenuevaGeneral({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        peligro: true,
        oculto: !(puedeNoRenueva && enRenovacion && mat.estado !== 'Anulada' && !(puedeAutorizarSae && seVaSae.has(claveRunSae(mat.estudiante_rut)))),
      },
      {
        clave: 'anular',
        texto: puedeAnular ? 'Anular matrícula' : 'Solicitar anulación',
        onClick: () => setAnulando({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        peligro: true,
        oculto: !((puedeAnular || puedeSolicitar) && ESTADOS_ANULABLES.includes(mat.estado) && !mat.anulacion_solicitada),
      },
      {
        clave: 'motivo-anulacion',
        texto: 'Ver motivo de anulación',
        onClick: () => window.alert(`Motivo de anulación${mat.anulada_en ? ` (${new Date(mat.anulada_en).toLocaleDateString('es-CL')})` : ''}:\n${mat.motivo_anulacion}`),
        oculto: !(mat.estado === 'Anulada' && mat.motivo_anulacion),
      },
      {
        clave: 'retiro-sin-encuesta',
        texto: 'Formalizar retiro sin encuesta',
        onClick: () => setRetiroSinEncuesta({ id: mat.id_matricula, nombre: `${mat.estudiante_nombre} · ${mat.curso}` }),
        peligro: true,
        // Retiro en espera de la encuesta del apoderado: el Director/a puede cerrarlo si el apoderado no responde.
        oculto: !(mat.estado === 'Pendiente Retiro' && puedeAnular),
      },
      {
        clave: 'retirar',
        texto: 'Retirar',
        onClick: () => iniciarRetiro(mat.id_matricula),
        peligro: true,
        oculto: !(esActiva && puedeEditar),
      },
    ];

    return (
      <div className="flex justify-end items-center gap-2">
        {primaria}
        <MenuAcciones etiqueta={`Más acciones de ${mat.estudiante_nombre}`} items={items} />
      </div>
    );
  };

  return (
    <div className="space-y-4 relative">

      <AlertasOtroColegio activo={!esSlep(rolUsuario)} puedeResolver={rolUsuario ? puedeAnularMatricula(rolUsuario) : false} />
      {rolUsuario && (!esSlep(rolUsuario) || colegioSeleccionado) && <ChecklistProceso colegio={colegioSeleccionado} rol={rolUsuario}
        nuevosSae={nuevosSaeColegio.datos && !nuevosSaeColegio.datos.lista_no_cargada ? nuevosSaeColegio.datos.total : 0}
        onVerNuevosSae={puedeVerListaNuevosSae ? () => setListaNuevosSae({ titulo: 'Nuevos SAE por matricular (todos los grados)', anio: ANIO_PROCESO, items: nuevosSaeColegio.datos?.items ?? [] }) : undefined} />}
      <div className="flex flex-col md:flex-row md:justify-between md:items-center gap-3">
        <h1 className="text-xl font-bold text-[#25306B] font-['gobCL',_sans-serif]">Admisión Escolar</h1>
        <div className="flex flex-wrap items-center gap-2">
          {/* Botón "Cargar SIGE / CSV" oculto a petición. Para reactivarlo,
              cambiar `false` por `puedeCargarSIGE`. */}
          {puedeEditar && false && puedeCargarSIGE && (
            <>
              <input
                type="file" accept=".csv, .xls, .xlsx"
                id="csv-upload-matriculas" className="hidden"
                onChange={manejarSubidaCSV} disabled={subiendoArchivo}
                multiple
              />
              <label
                htmlFor="csv-upload-matriculas"
                className={`flex items-center justify-center cursor-pointer px-4 py-2 rounded-lg font-medium transition-colors border ${
                  subiendoArchivo ? 'bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed' : 'bg-white text-emerald-600 border-emerald-600 hover:bg-emerald-50'
                }`}
              >
                {subiendoArchivo ? 'Procesando archivos...' : 'Cargar SIGE / CSV'}
              </label>
            </>
          )}
          <BotonFichaEnBlanco anio={Number(filtroAnio) || anioActual} colegioSeleccionado={colegioSeleccionado} />
          <MenuAcciones
            etiqueta="Exportar"
            textoBoton="Exportar"
            alineacion="derecha"
            className="!h-9 !px-3 !text-sm"
            items={[
              {
                clave: 'excel',
                texto: 'Descargar Excel',
                onClick: () => setModalExcelAbierto(true),
                deshabilitado: !colegioSeleccionado && !matriculasProcesadas.length,
              },
              ...(puedeDescargarPendientes(rolUsuario) ? [{
                clave: 'pendientes',
                texto: descargandoPendientes ? 'Generando...' : 'Descargar pendientes (Excel)',
                onClick: descargarPendientes,
                deshabilitado: !colegioSeleccionado || descargandoPendientes,
              }] : []),
              { clave: 'libro', texto: 'Libro de Matrícula', onClick: () => setModalLibroAbierto(true) },
            ]}
          />
          {puedeAnular && pendientesAnulacion > 0 && (
            <button
              type="button"
              onClick={() => setModalSolicitudesAbierto(true)}
              className="inline-flex items-center h-9 px-3 rounded-md border border-amber-500 text-amber-800 text-sm font-semibold hover:bg-amber-50"
            >
              Solicitudes de anulación ({pendientesAnulacion})
            </button>
          )}
          {puedeAutorizarSae && pendientesSae > 0 && colegioSeleccionado && (
            <button
              type="button"
              onClick={() => setModalSaeAbierto(true)}
              className="inline-flex items-center h-9 px-3 rounded-md border border-amber-500 text-amber-800 text-sm font-semibold hover:bg-amber-50"
            >
              Solicitudes de excepción SAE ({pendientesSae})
            </button>
          )}
          {puedeEditar && colegioSeleccionado && (
            <Link
              to="/matriculas/nueva"
              className="inline-flex items-center gap-1.5 h-9 px-4 rounded-md bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] focus-visible:ring-offset-2"
            >
              <UserPlus size={16} aria-hidden="true" /> Matricular estudiante
            </Link>
          )}
        </div>
      </div>

      {!cargando && !error && !colegioSeleccionado && (
        <div className="bg-white border border-blue-200 p-8 sm:p-12 rounded-2xl shadow-sm text-center flex flex-col items-center justify-center max-w-2xl mx-auto space-y-6 animate-in fade-in duration-200">
          <div className="w-16 h-16 bg-blue-50 text-blue-700 rounded-2xl flex items-center justify-center shadow-inner text-3xl">
            🏫
          </div>
          <div>
            <h2 className="text-xl sm:text-2xl font-black text-gray-900 mb-2">
              Seleccione un Establecimiento Educacional
            </h2>
            <p className="text-sm text-gray-600 max-w-xl leading-relaxed">
              Para consultar el registro oficial y hacer uso de las funcionalidades del sistema, debe seleccionar un colegio específico.
            </p>
          </div>

          <div className="w-full bg-gray-50 p-4 rounded-xl border border-gray-200 text-left space-y-2">
            <label className="block text-xs font-bold text-gray-700 uppercase tracking-wider">
              🏫 Establecimiento:
            </label>
            <select
              value={colegioSeleccionado}
              onChange={(e) => {
                if (setColegioSeleccionado) setColegioSeleccionado(e.target.value);
              }}
              className="w-full p-2.5 bg-white border border-gray-300 rounded-lg text-sm font-medium text-gray-800 outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
            >
              <option value="">-- Seleccione un establecimiento de la lista --</option>
              {establecimientos.map((col: any) => (
                <option key={col.id_establecimiento} value={col.id_establecimiento}>
                  {etiquetaColegio(col)}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {cargando && !colegioSeleccionado && <p className="text-gray-500 font-medium">Cargando base de datos...</p>}
      {error && <p className="text-red-500 font-medium">Error: {error}</p>}

      {!error && colegioSeleccionado && (
        <OcupacionPorCurso
          anio={anioOcupacion}
          idEstablecimiento={colegioSeleccionado}
          rol={rolUsuario}
          ocupacion={ocupacionCursos}
          abierta={tablaOcupacionAbierta}
          onAlternar={setTablaOcupacionAbierta}
          onVerPorConfirmar={(c) => { setFiltroEstado('por_confirmar'); setFiltroCurso(c); setPage(1); }}
        />
      )}
      {!error && colegioSeleccionado && (
        <div className="bg-white px-3 py-2.5 rounded-lg shadow-sm border border-gray-200 space-y-2">
          <div className="flex flex-wrap items-center gap-2" role="search">
            <div className="relative flex-1 min-w-[220px]">
              <Search size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" aria-hidden="true" />
              <label htmlFor="filtro-busqueda-mat" className="sr-only">Buscar por RUT o nombre</label>
              <input
                id="filtro-busqueda-mat"
                type="text"
                placeholder="Buscar por RUT o nombre"
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
                className={`${claseControl} w-full pl-8`}
              />
            </div>
            <div>
              <label htmlFor="filtro-anio-mat" className="sr-only">Año</label>
              <select id="filtro-anio-mat" value={filtroAnio} onChange={(e) => { setFiltroAnio(e.target.value); setPage(1); }} className={`${claseControl} cursor-pointer`}>
                <option value="">Todos los años</option>
                {aniosUnicos.map(anio => <option key={anio} value={anio}>{anio}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="filtro-estado-mat" className="sr-only">Estado</label>
              <select id="filtro-estado-mat" value={filtroEstado} onChange={(e) => { setFiltroEstado(e.target.value); setPage(1); }} className={`${claseControl} cursor-pointer`}>
                <option value="">Todos los estados</option>
                <option value="matriculados">{`Matriculados (firmados)${conteosEstado ? ` (${conteosEstado.matriculados})` : ''}`}</option>
                <option value="faltan_por_renovar">{`Faltan por renovar${conteosEstado ? ` (${conteosEstado.faltan_por_renovar})` : ''}`}</option>
                <option value="pendientes_firma">{`Pendientes de firma${conteosEstado ? ` (${conteosEstado.pendientes_firma})` : ''}`}</option>
                <option value="Activa">Solo Activas</option>
                <option value="traslados">Traslados Intercolegio</option>
                <option value="Inactiva">Inactivas / Retirados</option>
                <option value="Pendiente Retiro">Pendientes de Retiro</option>
                <option value="Pendiente_Traslado">Traslados Pendientes</option>
                <option value="Anulada">Anuladas</option>
                <option value="por_confirmar">Por confirmar (pre-matrículas)</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => setMasFiltros(v => !v)}
              aria-expanded={masFiltros}
              aria-controls="mas-filtros-mat"
              className="inline-flex items-center gap-1 h-9 px-3 rounded-md border border-gray-300 bg-white text-sm font-medium text-[#25306B] hover:bg-[#EDF0F5] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]"
            >
              Más filtros {masFiltros ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
            </button>
            {chips.length > 0 && (
              <button
                type="button"
                onClick={limpiarFiltros}
                className="inline-flex items-center gap-1 h-9 px-3 rounded-md text-sm font-medium text-[#FF1D3D] hover:bg-red-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]"
              >
                <X size={14} aria-hidden="true" /> Limpiar
              </button>
            )}
          </div>

          {masFiltros && (
            <div id="mas-filtros-mat" className="flex flex-wrap items-center gap-2 pt-1 border-t border-gray-100">
              <div>
                <label htmlFor="filtro-plan-mat" className="sr-only">Plan de estudio</label>
                <select id="filtro-plan-mat" value={filtroCodigo} onChange={(e) => { setFiltroCodigo(e.target.value); setPage(1); }} className={`${claseControl} cursor-pointer max-w-[320px]`}>
                  <option value="">Todos los planes</option>
                  {codigosUnicos.map(cod => <option key={cod} value={cod}>{etiquetaPlan(cod, estructuraColegio[String(cod)]?.nombrePlan)}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="filtro-curso-mat" className="sr-only">Curso</label>
                <select id="filtro-curso-mat" value={filtroCurso} onChange={(e) => { setFiltroCurso(e.target.value); setPage(1); }} disabled={cursosUnicos.length === 0} className={claseControl}>
                  <option value="">Todos los cursos</option>
                  {cursosUnicos.map(curso => <option key={curso} value={curso}>{curso}</option>)}
                </select>
              </div>
            </div>
          )}

          {chips.length > 0 && (
            <ul className="flex flex-wrap gap-1.5" aria-label="Filtros activos">
              {chips.map(c => (
                <li key={c.clave}>
                  <span className="inline-flex items-center gap-1 pl-2.5 pr-1 py-0.5 rounded-full bg-[#EDF0F5] border border-gray-300 text-xs font-medium text-[#25306B]">
                    {c.texto}
                    <button type="button" onClick={c.quitar} aria-label={`Quitar filtro ${c.texto}`} className="p-0.5 rounded-full hover:bg-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
                      <X size={12} aria-hidden="true" />
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* =======================================================================
          TABLA PRINCIPAL DE REGISTROS DE MATRÍCULA
          ======================================================================= */}
      {!error && colegioSeleccionado && filtroCurso !== '' && filtroAnio !== '' && (

        <BarraCursoFiltrado curso={filtroCurso} anio={anioOcupacion} ocupacion={ocupacionCursos}
          nuevosSae={nuevosSaeCurso.datos && !nuevosSaeCurso.datos.lista_no_cargada ? (nuevosSaeCurso.datos.total_grado ?? 0) : null}
          onVerNuevosSae={puedeVerListaNuevosSae ? () => setListaNuevosSae({ titulo: `Nuevos SAE por matricular: ${filtroCurso}`, anio: anioOcupacion, items: nuevosSaeCurso.datos?.items ?? [] }) : undefined} />
      )}

      {cargando && colegioSeleccionado && <p className="text-gray-500 font-medium" role="status">Consultando base de datos...</p>}
      {!cargando && !error && colegioSeleccionado && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          
          {/* 🌟 NUEVO: BARRA INFORMATIVA CON INDICADOR DE CUPOS */}
          <div className="bg-gray-50 px-4 py-3 border-b border-gray-200 flex flex-wrap gap-4 items-center justify-between">
            <span className="text-xs font-bold text-gray-700">
              {total > matriculasProcesadas.length 
                ? `Mostrando ${matriculasProcesadas.length} de ${total.toLocaleString()} resultados`
                : `Mostrando ${matriculasProcesadas.length} resultados`}
            </span>
            
            {/* Lógica Condicional: Se muestra solo cuando los 3 filtros están seleccionados */}
            {mostrarCupos && (
              <div className="flex flex-col items-end gap-1">
                <div className={`flex items-center gap-3 px-4 py-1.5 rounded-full text-xs font-bold border transition-colors ${
                  ocupacionSala.matriculados >= ocupacionSala.capacidad
                    ? 'bg-red-100 text-red-700 border-red-200'
                    : 'bg-blue-100 text-blue-700 border-blue-200'
                }`}>
                  <span>Ocupación en sala:</span>
                  <AyudaTermino termino="capacidad_autorizada" />
                  <span className="text-sm">{ocupacionSala.matriculados} / {ocupacionSala.capacidad}</span>
                  {ocupacionSala.matriculados >= ocupacionSala.capacidad && (
                    <span className="ml-2 uppercase bg-red-600 text-white px-2 py-0.5 rounded-full text-[10px] tracking-wider animate-pulse">
                      {ocupacionSala.capacidadRegistrada ? 'Capacidad autorizada alcanzada' : 'Límite referencial alcanzado'}
                    </span>
                  )}
                </div>
                <span className="text-[11px] font-normal text-gray-600">
                  Matriculados: {ocupacionSala.matriculados}
                  {ocupacionSala.enProceso !== null && <> · Por confirmar (pre-matrículas): {ocupacionSala.enProceso} <AyudaTermino termino="en_proceso" /></>}
                  {' · '}
                  {ocupacionSala.capacidadRegistrada
                    ? 'Capacidad autorizada según Oferta educativa del curso.'
                    : 'Capacidad no registrada en Oferta educativa: se muestra un valor referencial.'}
                </span>
              </div>
            )}
          </div>

          <div className="overflow-auto max-h-[calc(100vh-20rem)] min-h-[200px]">
          <table className="w-full text-left border-collapse">
            <thead className="sticky top-0 z-10">
              <tr className="bg-gray-50 border-b border-gray-200 text-[11px] text-gray-500 uppercase tracking-wider">
                <th scope="col" className="px-3 py-2 font-semibold w-16"><span className="inline-flex items-center gap-1">Folio <AyudaTermino termino="correlativo_folio" /></span></th>
                <th scope="col" className="px-3 py-2 font-semibold w-16 text-center"><span className="inline-flex items-center gap-1">RBD <AyudaTermino termino="rbd" /></span></th>
                <th scope="col" className="px-3 py-2 font-semibold">Estudiante</th>
                <th scope="col" className="px-3 py-2 font-semibold">Apoderado</th>
                <th scope="col" className="px-3 py-2 font-semibold">Curso y plan</th>
                <th scope="col" className="px-3 py-2 font-semibold w-14 text-center">Año</th>
                <th scope="col" className="px-3 py-2 font-semibold" aria-sort={ordenEstado === 'asc' ? 'ascending' : 'descending'}>
                  <button type="button" className="inline-flex items-center gap-1 uppercase font-semibold hover:text-[#25306B] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] rounded" onClick={() => setOrdenEstado(prev => prev === 'asc' ? 'desc' : 'asc')}>
                    Estado <span aria-hidden="true">{ordenEstado === 'asc' ? '▲' : '▼'}</span>
                  </button>
                  <AyudaTermino termino="pre_matricula" className="ml-1" />
                </th>
                <th scope="col" className="px-3 py-2 font-semibold text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 text-sm">
              {matriculasProcesadas.length === 0 ? (
                <tr><td colSpan={8} className="p-8 text-center text-gray-500">No se encontraron matrículas con esos filtros.</td></tr>
              ) : (
                matriculasProcesadas.map((mat) => {
                  const be = badgeEstadoMatricula(mat);
                  const br = badgeRenovacion(mat);
                  const bf = badgeFirmaPendiente(mat);
                  const pendienteTraslado = mat.motivo_cambio_curso?.startsWith('PENDIENTE_TRASLADO');
                  return (
                    <tr key={mat.id_matricula} className="hover:bg-gray-50 transition-colors h-14">
                      <td className="px-3 py-1.5 text-gray-900 font-medium tabular-nums">#{mat.numero_correlativo}</td>
                      <td className="px-3 py-1.5 text-center"><span className="px-1.5 py-0.5 bg-indigo-100 text-indigo-700 font-bold rounded text-xs tabular-nums">{mat.rbd}</span></td>
                      <td className="px-3 py-1.5 max-w-[240px]">
                        <div className="flex items-center gap-1.5">
                          <p className="font-bold text-gray-800 truncate" title={mat.estudiante_nombre}>{mat.estudiante_nombre}</p>
                          {tieneRestriccion(mat.estudiante_rut) && <IconoRestriccion />}
                          {mat.es_excedente && (
                            <span className="px-1.5 py-0.5 bg-orange-100 text-orange-800 rounded text-[10px] font-bold uppercase tracking-wider border border-orange-200 shrink-0" title={mat.numero_resolucion_excedente || 'Estudiante Excedente'}>
                              Excedente
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-gray-500 tabular-nums">{mat.estudiante_rut}</p>
                      </td>
                      <td
                        className="px-3 py-1.5 max-w-[200px]"
                        title={mat.suplente_nombre ? `Suplente: ${mat.suplente_nombre}${mat.suplente_rut ? ` · ${mat.suplente_rut}` : ''}` : undefined}
                      >
                        <p className="font-medium text-emerald-700 truncate">{formatearNombreCorto(mat.apoderado_nombre)}</p>
                        <p className="text-xs text-gray-500 tabular-nums truncate">
                          {mat.apoderado_rut}
                          {mat.suplente_nombre && <span className="text-gray-400"> · Supl: {formatearNombreCorto(mat.suplente_nombre)}</span>}
                        </p>
                      </td>
                      <td className="px-3 py-1.5 max-w-[260px]">
                        <div className="flex items-center gap-1.5">
                          <p className="font-bold text-blue-800">{mat.curso}</p>
                          {pendienteTraslado && (
                            <span className="px-1.5 py-0.5 bg-purple-100 text-purple-800 rounded text-[10px] font-bold border border-purple-200" title={`Traslado solicitado hacia ${(mat.motivo_cambio_curso || '').split('|')[2]}. En espera de justificación del apoderado.`}>
                              Solicitud de traslado
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-gray-600 truncate" title={`${mat.tipo_ensenanza || ''}${mat.cod_tipo_ensenanza ? ` · ${mat.cod_tipo_ensenanza}` : ''}`}>
                          {mat.tipo_ensenanza}
                          {mat.cod_tipo_ensenanza && <span className="font-mono text-gray-400 ml-1">· {mat.cod_tipo_ensenanza}</span>}
                        </p>
                      </td>
                      <td className="px-3 py-1.5 text-center font-semibold text-gray-700 tabular-nums">{mat.anio_escolar}</td>
                      <td className="px-3 py-1.5">
                        <div className="flex flex-col gap-1 items-start">
                          <Badge tono={be.tono} titulo={be.titulo}>{be.texto}</Badge>
                          {/* Firmada en papel: se muestra solo «Firmada (papel)»; el chip «Firmada» (SIMPLE) se omite para no duplicar. */}
                          {br && !(firmadaEnPapel(mat) && /^firmada$/i.test(br.texto)) && (
                            <span className="inline-flex items-center gap-1">
                              <Badge tono={br.tono} titulo={br.titulo}>{br.texto}</Badge>
                              {claveGlosarioRenovacion(br.texto) && <AyudaTermino termino={claveGlosarioRenovacion(br.texto)!} />}
                            </span>
                          )}
                          {bf && !(firmadaEnPapel(mat) && /^firmada$/i.test(bf.texto)) && <Badge tono={bf.tono} titulo={bf.titulo}>{bf.texto}</Badge>}
                          {esRepitenteRenovacion(mat) && <Badge tono="aviso" titulo={mat.observaciones || undefined}>Repitente</Badge>}
                          {firmadaEnPapel(mat) && mat.estado !== 'Anulada' && (
                            <Badge tono="exito" titulo={`Firmada en papel${mat.firma_manual_en ? ` el ${new Date(mat.firma_manual_en).toLocaleDateString('es-CL')}` : ''}`}>Firmada (papel)</Badge>
                          )}
                          {faltaFichaFirmadaPapel(mat) && <Badge tono="aviso" titulo="La matrícula quedó registrada con firma en papel, pero falta subir la ficha firmada por el apoderado. Use «Firma manual (papel)»."> Falta ficha firmada (papel)</Badge>}
                          {mat.resolucion_pendiente && mat.estado !== 'Anulada' && <Badge tono="aviso" titulo="Matrícula en sobrecupo sin la resolución adjunta. Súbala desde Documentos de la matrícula.">Resolución pendiente</Badge>}
                          {mat.correo_estado_enviado_en && mat.estado !== 'Anulada' && <Badge tono="exito" titulo={`Certificado enviado por correo al apoderado titular el ${new Date(mat.correo_estado_enviado_en).toLocaleDateString('es-CL')}`}>Correo enviado al apoderado</Badge>}
                          {excepcionPorMatricula.has(mat.id_matricula) && <Badge tono="aviso" titulo={`Matrícula autorizada por excepción del Director/a pese a la lista SAE. Motivo: ${excepcionPorMatricula.get(mat.id_matricula)}`}>Excepción SAE</Badge>}
                          {mat.anulacion_solicitada && <Badge tono="aviso" titulo="Un funcionario solicitó anular esta matrícula; el Director/a debe resolverla.">Anulación solicitada</Badge>}
                          {mat.estado === 'Anulada' && mat.motivo_anulacion && <p className="text-[11px] text-gray-500 max-w-[180px] truncate" title={mat.motivo_anulacion}>Motivo: {mat.motivo_anulacion}</p>}
                        </div>
                      </td>
                      <td className="px-3 py-1.5 text-right">{renderAcciones(mat)}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
          </div>

          {/* Controles de paginación */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between mt-4 px-2">
              <p className="text-sm text-gray-500">
                Mostrando <span className="font-semibold text-gray-700">{(page - 1) * 50 + 1}–{Math.min(page * 50, total)}</span> de <span className="font-semibold text-gray-700">{total.toLocaleString()}</span> matrículas
              </p>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setPage(p => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="px-3 py-1.5 text-sm font-medium rounded-lg border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  ← Anterior
                </button>
                <span className="text-sm text-gray-700 font-semibold px-2">
                  Pág. {page} / {totalPages}
                </span>
                <button
                  onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  className="px-3 py-1.5 text-sm font-medium rounded-lg border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  Siguiente →
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* =======================================================================
          MODAL A: CAMBIO DE CURSO (TRASLADO INTERNO)
          ======================================================================= */}
      {modalCursoAbierto && (
        <div className="fixed inset-0 bg-black bg-opacity-40 flex items-center justify-center z-50 p-4">
          <div className="bg-white p-6 rounded-xl shadow-lg w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <h3 className="text-xl font-bold text-gray-800 mb-2">Cambio de Curso</h3>
            
            <div className="bg-blue-50 border border-blue-200 p-3 rounded-lg mb-4 text-xs text-blue-800">
              <p><strong>El establecimiento es testigo de fe:</strong> el cambio de curso se aplica de inmediato al confirmar. Puede registrar un motivo (opcional) a modo de respaldo.</p>
            </div>

            {matriculaSeleccionada && (
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 mb-4 text-xs space-y-2">
                <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                  <span className="font-bold text-slate-700">Resumen de la Acción:</span>
                  <span className="px-2 py-0.5 bg-blue-100 text-blue-800 rounded font-semibold">Traslado de Sala</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-slate-600">
                  <div>
                    <span className="text-gray-400 block text-[11px]">Estudiante:</span>
                    <strong className="text-slate-800">{matriculaSeleccionada.estudiante_nombre}</strong>
                    <div className="text-slate-500 font-mono text-[11px]">{matriculaSeleccionada.estudiante_rut}</div>
                  </div>
                  <div>
                    <span className="text-gray-400 block text-[11px]">Curso Origen:</span>
                    <strong className="text-slate-800">{matriculaSeleccionada.curso}</strong>
                  </div>
                  <div>
                    <span className="text-gray-400 block text-[11px]">Curso Destino:</span>
                    <strong className="text-blue-700 font-bold">{cursoDestino || 'Por seleccionar...'}</strong>
                  </div>
                  <div>
                    <span className="text-gray-400 block text-[11px]">Disponibilidad Destino:</span>
                    {cursoDestino ? (
                      <span className={cursoDestinoLleno ? 'text-red-600 font-bold' : 'text-emerald-700 font-bold'}>
                        {matriculadosCursoDestino} / {capacidadCursoDestino} cupos
                      </span>
                    ) : (
                      <span className="text-slate-400">-</span>
                    )}
                  </div>
                </div>
              </div>
            )}

            <form onSubmit={confirmarCambioCurso} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">1. Plan de Destino</label>
                <select 
                  value={planDestino} 
                  onChange={(e) => { setPlanDestino(e.target.value); setCursoDestino(''); }}
                  className="w-full border border-gray-300 rounded-lg p-2 text-sm bg-white outline-none" required
                >
                  <option value="">Seleccione un plan...</option>
                  {Object.keys(estructuraColegio).map(cod => (
                    <option key={cod} value={cod}>{etiquetaPlan(cod, estructuraColegio[cod].nombrePlan)}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">2. Curso Específico</label>
                <select 
                  value={cursoDestino} onChange={(e) => {
                    setCursoDestino(e.target.value);
                    setMostrarListaDestino(false);
                  }} 
                  className="w-full border border-gray-300 rounded-lg p-2 text-sm bg-white disabled:bg-gray-100 outline-none"
                  disabled={!planDestino} required
                >
                  <option value="">Seleccione la sala...</option>
                  {planDestino && Array.from(estructuraColegio[planDestino].cursos).sort().map(curso => {
                    const cant = conteoCurso(curso);
                    const esActual = Boolean(cursoActual && curso.trim().toLowerCase() === cursoActual.trim().toLowerCase());
                    return (
                      <option key={curso} value={curso} disabled={esActual}>
                        {curso} ({cant} matriculados){esActual ? ' — [Curso actual del alumno]' : ''}
                      </option>
                    );
                  })}
                </select>

                {/* AVISO SI ELIGE EL MISMO CURSO */}
                {esMismoCurso && (
                  <div className="mt-2.5 p-3 bg-amber-50 border border-amber-300 text-amber-900 rounded-xl flex gap-2.5 items-center text-xs">
                    <AlertCircle className="text-amber-600 shrink-0" size={18} />
                    <span>El estudiante ya está matriculado en este curso (<strong>{cursoActual}</strong>). Por favor seleccione un curso de destino diferente.</span>
                  </div>
                )}

                {/* AVISO DE CAPACIDAD DE SALA / CURSO LLENO */}
                {cursoDestino && !esMismoCurso && (
                  <div>
                    {cargandoCapacidadDestino ? (
                      <p className="text-xs text-gray-500 italic mt-1.5 animate-pulse">
                        Consultando disponibilidad de vacantes en el curso...
                      </p>
                    ) : cursoDestinoLleno ? (
                      <div className="mt-2.5 p-3.5 bg-red-50 border-2 border-red-300 text-red-900 rounded-xl flex gap-3 items-start animate-in fade-in shadow-sm">
                        <AlertOctagon className="text-red-600 shrink-0 mt-0.5" size={20} />
                        <div>
                          <p className="text-xs font-black uppercase tracking-wide text-red-800">
                            Curso Lleno - Capacidad Máxima Alcanzada
                          </p>
                          <p className="text-xs text-red-700 mt-1 leading-relaxed">
                            El curso <strong>{cursoDestino}</strong> ya cuenta con sus <strong>{matriculadosCursoDestino} de {capacidadCursoDestino} cupos ocupados</strong>. No es posible solicitar el traslado hacia un curso que ya cuenta con sus vacantes completas.
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="mt-2 p-2.5 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg flex items-center justify-between text-xs animate-in fade-in">
                        <span className="font-semibold flex items-center gap-1.5">
                          <CheckCircle2 size={16} className="text-emerald-600" /> Disponibilidad en {cursoDestino}:
                        </span>
                        <span className="font-bold bg-white px-2 py-0.5 rounded border border-emerald-300 text-emerald-900">
                          {matriculadosCursoDestino} / {capacidadCursoDestino} cupos ({Math.max(0, capacidadCursoDestino - matriculadosCursoDestino)} vacantes)
                        </span>
                      </div>
                    )}

                    {/* COMPONENTE: Nómina de Estudiantes Matriculados en el Curso Destino */}
                    <div className="mt-2 border border-slate-200 rounded-lg overflow-hidden bg-slate-50">
                      <button
                        type="button"
                        onClick={() => setMostrarListaDestino(!mostrarListaDestino)}
                        className="w-full px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 flex items-center justify-between transition-colors"
                      >
                        <span className="flex items-center gap-1.5">
                          <Users size={15} className="text-blue-600" />
                          Estudiantes ya matriculados en esta sala ({estudiantesCursoDestino.length})
                        </span>
                        {mostrarListaDestino ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                      </button>

                      {mostrarListaDestino && (
                        <div className="p-2 border-t border-slate-200 max-h-48 overflow-y-auto bg-white text-xs">
                          {cargandoEstudiantesDestino ? (
                            <p className="text-center py-2 text-slate-400 italic">Cargando nómina del curso...</p>
                          ) : estudiantesCursoDestino.length === 0 ? (
                            <p className="text-center py-2 text-slate-400">No hay estudiantes activos en este curso aún.</p>
                          ) : (
                            <table className="w-full text-left">
                              <thead>
                                <tr className="border-b text-[11px] text-slate-500">
                                  <th className="py-1 px-1.5 w-10">N°</th>
                                  <th className="py-1 px-1.5">Estudiante</th>
                                  <th className="py-1 px-1.5 text-right">RUN</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-100">
                                {estudiantesCursoDestino.map((est, idx) => (
                                  <tr key={est.id_matricula || idx} className="hover:bg-slate-50">
                                    <td className="py-1 px-1.5 font-mono text-slate-400 text-[11px]">
                                      {est.numero_correlativo || idx + 1}
                                    </td>
                                    <td className="py-1 px-1.5 font-medium text-slate-800">
                                      {est.nombre_completo}
                                    </td>
                                    <td className="py-1 px-1.5 text-right font-mono text-slate-600 text-[11px]">
                                      {est.run}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                )}
                
                {advertenciaNivel && (
                  <div className="mt-2 p-2.5 bg-orange-50 border border-orange-200 text-orange-800 text-xs font-bold rounded-lg flex gap-2 items-start shadow-sm animate-pulse">
                    <span className="text-sm">⚠️</span>
                    <p className="whitespace-pre-line">ATENCIÓN:<br/>{advertenciaNivel}</p>
                  </div>
                )}
              </div>

              <div className="border-t pt-3 space-y-2">
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">
                  3. Motivo del cambio {corregirNivel ? <span className="text-red-600 font-medium normal-case">(obligatorio)</span> : <span className="text-gray-400 font-medium normal-case">(opcional)</span>}
                </label>
                <label className="flex items-start gap-2 text-xs text-gray-700 cursor-pointer">
                  <input type="checkbox" className="mt-0.5" checked={corregirNivel}
                    onChange={(e) => { setCorregirNivel(e.target.checked); setCursoDestino(''); }} />
                  <span><strong>Corregir error de registro (cambiar de nivel):</strong> muestra cursos de otros niveles, por ejemplo si se matriculó en 7° y corresponde 8°, o en 1° básico y corresponde Pre-kínder.</span>
                </label>
                <textarea
                  value={motivoCambio}
                  onChange={(e) => setMotivoCambio(e.target.value)}
                  rows={2}
                  placeholder="Ej: a petición del apoderado por cercanía de amistades / razones pedagógicas..."
                  className="w-full border border-gray-300 rounded-lg p-2 text-sm bg-white outline-none focus:ring-2 focus:ring-blue-500"
                />
                <p className="text-[11px] text-gray-400">Queda registrado como respaldo del cambio.{corregirNivel ? ' Es obligatorio al cambiar de nivel (mínimo 10 caracteres).' : ' No es obligatorio.'}</p>
              </div>

              <div className="flex justify-end gap-3 mt-6 pt-4 border-t">
                <button type="button" onClick={() => setModalCursoAbierto(false)} className="px-4 py-2 text-gray-600 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm font-medium">Cancelar</button>
                <button 
                  type="submit" 
                  disabled={procesandoCurso || !cursoDestino || cursoDestinoLleno || cargandoCapacidadDestino || esMismoCurso} 
                  className={`px-4 py-2 text-white rounded-lg text-sm font-bold transition-all shadow-sm ${
                    cursoDestinoLleno || esMismoCurso
                      ? 'bg-red-400 cursor-not-allowed opacity-80'
                      : 'bg-blue-600 hover:bg-blue-700 disabled:opacity-50'
                  }`}
                >
                  {procesandoCurso 
                    ? 'Aplicando...' 
                    : esMismoCurso
                      ? 'Estudiante ya está en este curso'
                      : cursoDestinoLleno 
                        ? 'Curso sin cupos disponibles (Lleno)' 
                        : 'Aplicar Cambio de Curso'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =======================================================================
          MODAL B: RETIRO DE ESTUDIANTE (SOLICITUD Y ENCUESTA)
          ======================================================================= */}
      {modalAbierto && (
        <div className="fixed inset-0 bg-black bg-opacity-40 flex items-center justify-center z-50 p-4">
          <div className="bg-white p-6 rounded-xl shadow-lg w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <h3 className="text-xl font-bold text-gray-800 mb-2">Solicitar Retiro de Estudiante</h3>
            <p className="text-xs text-gray-500 mb-4">La baja del estudiante requiere que el apoderado complete obligatoriamente el cuestionario confidencial de retiro. El alumno quedará en estado <strong>'Pendiente Retiro'</strong> hasta que el sistema reciba las respuestas.</p>

            {matriculaSeleccionada && (
              <div className="bg-rose-50 border border-rose-200 rounded-xl p-3.5 mb-4 text-xs space-y-2">
                <div className="flex justify-between items-center pb-2 border-b border-rose-200">
                  <span className="font-bold text-rose-900">Resumen de Baja:</span>
                  <span className="px-2 py-0.5 bg-rose-200 text-rose-900 rounded font-semibold">Solicitud Retiro</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-rose-800">
                  <div>
                    <span className="text-rose-500 block text-[11px]">Estudiante:</span>
                    <strong className="text-rose-950">{matriculaSeleccionada.estudiante_nombre}</strong>
                    <div className="text-rose-600 font-mono text-[11px]">{matriculaSeleccionada.estudiante_rut}</div>
                  </div>
                  <div>
                    <span className="text-rose-500 block text-[11px]">Curso Actual:</span>
                    <strong className="text-rose-950">{matriculaSeleccionada.curso}</strong>
                  </div>
                  <div>
                    <span className="text-rose-500 block text-[11px]">Apoderado Titular:</span>
                    <span className="text-rose-900 font-medium">{formatearNombreCorto(matriculaSeleccionada.apoderado_nombre)}</span>
                  </div>
                  <div>
                    <span className="text-rose-500 block text-[11px]">Fecha Prevista:</span>
                    <span className="font-bold text-rose-950">{fechaRetiro || 'Por seleccionar'}</span>
                  </div>
                </div>
              </div>
            )}

            {restriccionesRetiro.length > 0 && (
              <div className="mb-4 space-y-2">
                <BannerRestricciones restricciones={restriccionesRetiro} contexto="Antes de continuar, verifique que quien solicita el retiro no sea una de estas personas." rutsIngresados={[matriculaSeleccionada?.apoderado_rut, matriculaSeleccionada?.suplente_rut]} />
                {hayNoRetirar && (
                  <label className="flex items-start gap-2 rounded-lg border-2 border-red-600 bg-white p-3 text-sm font-bold text-red-900">
                    <input type="checkbox" checked={confirmaNoRetirar} onChange={(e) => setConfirmaNoRetirar(e.target.checked)} className="mt-0.5 h-4 w-4" />
                    Confirmo que revisé las restricciones y que la persona que solicita el retiro no está impedida de retirar al estudiante.
                  </label>
                )}
              </div>
            )}
            <form onSubmit={(e) => { if (bloqueaRetiro) { e.preventDefault(); return; } confirmarRetiro(e); }} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Fecha Prevista de Retiro</label>
                <input type="date" required value={fechaRetiro} onChange={(e) => setFechaRetiro(e.target.value)} className="w-full border border-gray-300 rounded-lg p-2 text-sm" />
              </div>

              <div className="border-t pt-3 space-y-3">
                <p className="text-xs font-bold text-gray-700 uppercase">Envío Obligatorio de Cuestionario al Apoderado</p>
                
                <div className="p-2.5 border rounded-lg bg-gray-50 space-y-2">
                  <label className="flex items-center gap-2 cursor-pointer text-xs font-bold text-gray-800">
                    <input type="checkbox" checked={enviarApoderadoRetiro} onChange={(e) => setEnviarApoderadoRetiro(e.target.checked)} className="w-4 h-4 text-red-600 rounded" />
                    Enviar cuestionario a correo del apoderado
                  </label>
                  {enviarApoderadoRetiro && (
                    <input type="email" placeholder="correo.apoderado@gmail.com" value={correoApoderadoRetiro} onChange={(e) => setCorreoApoderadoRetiro(e.target.value)} className="w-full border p-2 rounded text-xs bg-white" required />
                  )}
                </div>
              </div>

              <div className="flex justify-end gap-3 mt-6 pt-4 border-t">
                <button type="button" onClick={() => setModalAbierto(false)} className="px-4 py-2 text-gray-600 bg-gray-100 hover:bg-gray-200 rounded-lg text-sm font-medium">Cancelar</button>
                <button type="submit" disabled={procesandoRetiro || bloqueaRetiro} className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg text-sm font-medium disabled:opacity-50">
                  {procesandoRetiro ? 'Procesando...' : 'Enviar Solicitud y Cuestionario al Apoderado'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =======================================================================
          MODAL C: EMISIÓN GENÉRICA DE DOCUMENTOS
          ======================================================================= */}
      {modalEmisionAbierto && datosEmision && (
        <ModalEmisionDocumento
          isOpen={modalEmisionAbierto}
          onClose={() => setModalEmisionAbierto(false)}
          idMatricula={datosEmision.id}
          nombreAlumno={datosEmision.nombre}
          rutAlumno={datosEmision.rut}
          tipoDocumento={datosEmision.tipo}
        />
      )}

      <ModalLibroMatricula
        abierto={modalLibroAbierto}
        onCerrar={() => setModalLibroAbierto(false)}
        colegioSeleccionado={colegioSeleccionado || ''}
      />

      <ModalDescargaExcel
        abierto={modalExcelAbierto}
        onCerrar={() => setModalExcelAbierto(false)}
        colegioSeleccionado={colegioSeleccionado || ''}
      />

      <ModalRespaldos isOpen={!!respaldos} onClose={() => setRespaldos(null)} idMatricula={respaldos?.id ?? null}
        estudiante={respaldos?.nombre} puedeEditar={puedeEditar} onCambio={cargarMatriculas} observaciones={respaldos?.observaciones}
        firmaPendiente={!!respaldos?.firmaPendiente}
        onFirmaManual={() => { if (respaldos) { setFirmaManual({ id: respaldos.id, nombre: respaldos.nombre, paso: 2 }); setRespaldos(null); } }} />

      {firmaManual && (
        <ModalFirmaManual idMatricula={firmaManual.id} estudiante={firmaManual.nombre} pasoInicial={firmaManual.paso} onCerrar={() => setFirmaManual(null)} onListo={cargarMatriculas} />
      )}
      {retiroSinEncuesta && (
        <ModalFormalizarRetiro idMatricula={retiroSinEncuesta.id} estudiante={retiroSinEncuesta.nombre}
          onCerrar={() => setRetiroSinEncuesta(null)} onListo={cargarMatriculas} />
      )}
      {repitenteMat && (
        <ModalMarcarRepitente idMatricula={repitenteMat.id} estudiante={repitenteMat.nombre}
          onCerrar={() => setRepitenteMat(null)} onListo={cargarMatriculas} />
      )}
      <ModalQrFirma isOpen={!!qrFirma} onClose={() => setQrFirma(null)} estudiante={qrFirma?.nombre} rutAlumno={qrFirma?.rut} anioEscolar={qrFirma?.anio} />

      <ModalAnularMatricula
        abierto={!!anulando}
        onCerrar={() => setAnulando(null)}
        idMatricula={anulando?.id ?? null}
        estudiante={anulando?.nombre}
        directo={puedeAnular}
        onListo={() => { cargarMatriculas(); cargarPendientesAnulacion(); }}
      />
      {noRenuevaGeneral && (
        <ModalNoRenueva
          idMatricula={noRenuevaGeneral.id}
          estudiante={noRenuevaGeneral.nombre}
          onCerrar={() => setNoRenuevaGeneral(null)}
          onListo={() => { cargarMatriculas(); recargarSae(); }}
        />
      )}
      {noRenueva && (
        <ModalNoRenuevaSae
          idMatricula={noRenueva.id}
          estudiante={noRenueva.nombre}
          onCerrar={() => setNoRenueva(null)}
          onListo={() => { cargarMatriculas(); recargarSae(); }}
        />
      )}
      {listaNuevosSae && (
        <ModalNuevosSae titulo={listaNuevosSae.titulo} anio={listaNuevosSae.anio} items={listaNuevosSae.items}
          puedeMatricular={puedeEditar} onCerrar={() => setListaNuevosSae(null)} />
      )}
      {modalSaeAbierto && colegioSeleccionado && (
        <ModalSolicitudesSae
          anio={Number(filtroAnio) || anioActual}
          idEstablecimiento={colegioSeleccionado}
          onCerrar={() => setModalSaeAbierto(false)}
          onCambio={() => { cargarMatriculas(); recargarSae(); }}
        />
      )}
      <ModalSolicitudesAnulacion
        abierto={modalSolicitudesAbierto}
        onCerrar={() => setModalSolicitudesAbierto(false)}
        onCambio={() => { cargarMatriculas(); cargarPendientesAnulacion(); }}
      />
      <ModalDetalleMotivo
        isOpen={modalDetalleMotivoAbierto}
        onClose={() => setModalDetalleMotivoAbierto(false)}
        idMatricula={idMatriculaDetalleMotivo}
        modoInicial={modoDetalleMotivo}
        onAbrirCertificado={(id, tipo) => {
          setModalDetalleMotivoAbierto(false);
          abrirModalEmision(id, tipo);
        }}
      />
    </div>
  );
}
