// hooks/useNuevaMatricula.ts
import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { rutParaEditar } from '../../../utils/rutPendiente';
import { useNavigate, useLocation, useOutletContext } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { coincideBusqueda } from '../../../utils/search';
import { useToast } from '../../../components/Toast';
import { obtenerRangoCurso, esRegresion } from '../../../utils/gradeHierarchy';
import { esCorreoValido } from '../../../config/reglasEstudiante';
import { enviarConProgreso } from '../../../utils/subirArchivo';
import { clasificarSituacion, type ProcedenciaMatricula } from '../utils/situacionMatricula';
import { aniosPermitidos } from '../../../utils/anioMatricula';
import { useAlcanceCursos, filtrarCursosPorAlcance } from '../../../utils/alcanceCursos';
import { componerDomicilio, domicilioValido } from '../../../utils/domicilio';
import { ocupacionDesdeApi, resolverOcupacion, sinVacantesHoy, TOLERANCIA_SOBRECUPO, type OcupacionOferta } from '../../../utils/ocupacionCurso';
import type { OpcionDeclaracion } from '../components/DeclaracionAdmision';
import { useEvaluacionSae, usePrecargaSae, estaBloqueadoSae } from '../../sae/hooks/useSae';
import { puedeMatricularSobreCapacidad } from '../../../config/roles';
import { useEstructuraCursos } from '../../proceso-anual/hooks/useEstructuraCursos';
import { useAdultosSinApoderado } from '../../../config/adultosSinApoderado';
import { resolverGradoLetra } from '../../../utils/gradoCurso';
import { elegirPlanOfrecido, planDeCurso } from '../../../utils/planCurso';
import {
  evaluarTransicion, gradoAbsolutoTransicion, textoReingreso, motivoSaltoValido, observacionesMatricula, MOTIVO_SALTO_MIN, MOTIVO_SALTO_MAX, esPropuestaPrematricula, esMatriculaAnulada,
  type TipoTransicion,
} from '../utils/reingreso';

export type TipoRespaldo = 'certificado_promocion' | 'certificado_traslado' | 'convalidacion_estudios';
export const ETIQUETAS_RESPALDO: Record<TipoRespaldo, string> = {
  certificado_promocion: 'Certificado de promoción',
  certificado_traslado: 'Certificado de traslado / alumno regular',
  convalidacion_estudios: 'Convalidación de estudios',
};
export const MOTIVO_PENDIENTE_MIN = 5;

export interface MatriculaBase {
  id_establecimiento: number;
  cod_tipo_ensenanza: number | null;
  tipo_ensenanza: string;
  nivel_ensenanza: string;
  curso: string;
  estudiante_rut: string;
  anio_escolar: number;
  estado?: string; 
}

export interface SubidaDoc {
  clave: 'resolucion' | 'traslado' | 'promocion';
  etiqueta: string;
  archivo: File;
  url: string;
  campos: Record<string, string>;
  estado: 'listo' | 'subiendo' | 'completado' | 'error';
  progreso: number;
  mensaje?: string;
}

export const useNuevaMatricula = () => {
  const { toast } = useToast();
  const navigate = useNavigate();
  const location = useLocation(); 
  
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  // Control de barrera de actualización
  const [fichaConfirmada, setFichaConfirmada] = useState(false);
  const [estadoActualizacion, setEstadoActualizacion] = useState<'vigente' | 'vencida' | 'incompleta'>('vencida');
  const [mensajeAntiguedad, setMensajeAntiguedad] = useState('');
  const [fechaUltimaActualizacion, setFechaUltimaActualizacion] = useState<string | null>(null);

  // Control del Wizard (5 pasos: Buscar, Situación, Datos y curso, Respaldos, Confirmar)
  const [pasoActual, setPasoActual] = useState(1);

  // Estudiante que no existe en el RGM (viene de fuera del SLEP): se registra dentro del mismo asistente.
  const [modoEstudianteNuevo, setModoEstudianteNuevo] = useState(false);
  const [esMigrante, setEsMigrante] = useState(false);
  const [idEstudianteCreado, setIdEstudianteCreado] = useState<number | null>(null);
  const [procedencia, setProcedencia] = useState<ProcedenciaMatricula | null>(null);
  const [archivoPromocion, setArchivoPromocion] = useState<File | null>(null);
  // Paso al que saltar cuando se llega desde la ficha del estudiante (state.pasoInicial).
  const [pasoInicialPendiente, setPasoInicialPendiente] = useState<number | null>(null);
  const [sinResultados, setSinResultados] = useState(false);
  // Matrícula ya creada y subidas de respaldos (un fallo de subida no deshace la matrícula).
  const [idMatriculaCreada, setIdMatriculaCreada] = useState<number | null>(null);
  const [invitacionFirma, setInvitacionFirma] = useState<{ estado: string; destinos?: string[] } | null>(null);
  const [subidas, setSubidas] = useState<SubidaDoc[]>([]);
  // Control del Wizard (5 pasos: Buscar, Situación, Datos y curso, Respaldos, Confirmar)
  const irSiguientePaso = () => {
    if (bloqueoSae) {
      toast.error('El SAE no permite matricular a este alumno en este colegio. Revise el aviso o pida una excepción.');
      return;
    }
    if (sobrecupoBloqueado && pasoActual >= 3) {
      toast.error('El curso no tiene vacantes: la matrícula debe realizarla el Director/a.');
      return;
    }
    if (pasoActual === 1 && !estudiante && !modoEstudianteNuevo) {
      toast.warning("Busque al estudiante por RUN o IPE, o regístrelo como nuevo.");
      return;
    }
    if (pasoActual === 2) {
      if (situacion.situacion === 'renovacion') {
        toast.warning("Este estudiante tiene una renovación pendiente: use «Ir a Confirmar renovación».");
        return;
      }
      if (estudiante && !fichaConfirmada) {
        toast.warning("Es obligatorio actualizar y confirmar los antecedentes del estudiante y su apoderado antes de continuar.");
        return;
      }
    }
    if (pasoActual === 3) {
      if (modoEstudianteNuevo && !idEstudianteCreado) {
        toast.warning("Complete el registro del estudiante antes de elegir el curso.");
        return;
      }
      const rankPrev = obtenerRangoCurso(cursoPrevio);
      const rankDest = obtenerRangoCurso(formulario.cursoSeleccionado);
      if (esRegresion(rankDest, rankPrev)) {
        toast.error(`No está permitido matricular al estudiante en un curso inferior al ya cursado (${cursoPrevio} ➜ ${formulario.cursoSeleccionado}).`);
        return;
      }
      if (tipoTransicion === 'salto' && !motivoSaltoValido(motivoSalto)) {
        toast.warning(`Indique el motivo del salto de curso (de ${MOTIVO_SALTO_MIN} a ${MOTIVO_SALTO_MAX} caracteres).`);
        return;
      }
    }
    if (pasoActual === 4) {
      if (formulario.es_excedente && !archivoResolucion) {
        toast.warning("Adjunte la resolución de sobrecupo (PDF) para matricular como estudiante excedente.");
        return;
      }
      if (!respaldoCompleto) {
        toast.warning(noPresento
          ? `Indique el motivo por el que no presentó el documento (mínimo ${MOTIVO_PENDIENTE_MIN} caracteres).`
          : "Adjunte el documento de respaldo o marque «No presentó documento» e indique el motivo.");
        return;
      }
    }
    setPasoActual(prev => Math.min(5, prev + 1));
  };
  const irPasoAnterior = () => setPasoActual(prev => prev - 1);

  const [rutBusqueda, setRutBusqueda] = useState('');
  const [estudiante, setEstudiante] = useState<any>(null);
  const [estudianteCompleto, setEstudianteCompleto] = useState<any>(null);
  const [estudiantesDb, setEstudiantesDb] = useState<any[]>([]);
  const [sugerencias, setSugerencias] = useState<any[]>([]);
  const [mostrarSugerencias, setMostrarSugerencias] = useState(false);
  
  // Control de Búsqueda Separada (Local Colegio vs Global Toda la Red)
  const [busquedaGlobal, setBusquedaGlobal] = useState(true);
  const [buscandoSugerencias, setBuscandoSugerencias] = useState(false);
  const [buscandoDirecto, setBuscandoDirecto] = useState(false);
  const debounceBusquedaRef = React.useRef<any>(null);

  const [huboPrecarga, setHuboPrecarga] = useState(false);
  const [cursoPrevio, setCursoPrevio] = useState(''); 
  const [codigoPrevio, setCodigoPrevio] = useState<number | null>(null); 
  const [anioPrevio, setAnioPrevio] = useState<number | null>(null);
  const [tipoTransicion, setTipoTransicion] = useState<TipoTransicion>('sin_regla');
  const [motivoSalto, setMotivoSalto] = useState('');
  const [alertasTransicion, setAlertasTransicion] = useState<{texto: string, tipo: 'info' | 'alerta' | 'peligro' | 'salto'}[]>([]);
  const [datosFaltantes, setDatosFaltantes] = useState<string[]>([]);
  const [modalFaltantes, setModalFaltantes] = useState(false);
  const { colegioSeleccionado } = useOutletContext<any>() || { colegioSeleccionado: '' };

  const usuarioString = localStorage.getItem('usuario');
  const usuario = usuarioString ? JSON.parse(usuarioString) : null;
  const rolUsuario = usuario?.rol?.toLowerCase() || '';
  const esPerfilColegio = Boolean(usuario?.id_establecimiento) || rolUsuario.includes('colegio') || rolUsuario.includes('director');

  const [matriculaExitosa, setMatriculaExitosa] = useState(false); 

  // Control de salida accidental
  const [modalSalidaAbierto, setModalSalidaAbierto] = useState(false);
  const [rutaDestinoPendiente, setRutaDestinoPendiente] = useState<string | null>(null);

  const tieneProgreso = useMemo(() => {
    return (estudiante !== null || pasoActual > 1) && !matriculaExitosa;
  }, [estudiante, pasoActual, matriculaExitosa]);

  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (tieneProgreso) {
        e.preventDefault();
        e.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [tieneProgreso]);

  useEffect(() => {
    const interceptarNavegacion = (e: MouseEvent) => {
      if (!tieneProgreso) return;

      const target = (e.target as HTMLElement).closest('a');
      if (!target) return;

      const href = target.getAttribute('href');
      if (href && !href.startsWith('http') && !href.startsWith('#') && href !== location.pathname && !target.target) {
        e.preventDefault();
        e.stopPropagation();
        setRutaDestinoPendiente(href);
        setModalSalidaAbierto(true);
      }
    };

    document.addEventListener('click', interceptarNavegacion, true);
    return () => document.removeEventListener('click', interceptarNavegacion, true);
  }, [tieneProgreso, location.pathname]);

  const confirmarSalida = () => {
    setModalSalidaAbierto(false);
    if (rutaDestinoPendiente) {
      navigate(rutaDestinoPendiente);
    }
  };

  const cancelarSalida = () => {
    setModalSalidaAbierto(false);
    setRutaDestinoPendiente(null);
  };

  const [formFaltantes, setFormFaltantes] = useState({
    domicilio_estudiante: '',
    // Domicilio desglosado del estudiante (georreferenciable): calle, número y comuna obligatorios.
    calle: '',
    numero: '',
    sector: '',
    comuna: '',
    // Correo personal del estudiante + si es obligatorio por nivel (lo informa el backend).
    correo_personal: '',
    correo_personal_obligatorio: false,
    rut_apoderado: '',
    nombres_apoderado: '',
    apellido_paterno_apoderado: '',
    apellido_materno_apoderado: '',
    domicilio_apoderado: '',
    telefono_apoderado: '',
    correo_apoderado: '',
    relacion_apoderado: 'Madre',
    modificar_suplente: true,
    tiene_suplente: false,
    rut_suplente: '',
    nombres_suplente: '',
    apellido_paterno_suplente: '',
    apellido_materno_suplente: '',
    domicilio_suplente: '',
    telefono_suplente: '',
    correo_suplente: '',
    relacion_suplente: ''
  });

  const handleFaltantesChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value, type } = e.target;
    const val = type === 'checkbox' ? (e.target as HTMLInputElement).checked : value;
    setFormFaltantes(prev => ({
      ...prev,
      [name]: val
    }));
  };

  const [colegioProcedencia, setColegioProcedencia] = useState('');
  const [esTraslado, setEsTraslado] = useState(false);
  const [guardandoFaltantes, setGuardandoFaltantes] = useState(false);
  
  const [establecimientosDb, setEstablecimientosDb] = useState<any[]>([]);
  const [todasLasMatriculas, setTodasLasMatriculas] = useState<MatriculaBase[]>([]);

  const [archivoResolucion, setArchivoResolucion] = useState<File | null>(null);
  const [archivoTraslado, setArchivoTraslado] = useState<File | null>(null);
  
  const [formulario, setFormulario] = useState({
    id_establecimiento: '',
    numero_correlativo: '',
    anio_escolar: String(new Date().getFullYear()),
    fecha_matricula: new Date().toISOString().split('T')[0],
    nivel_ensenanza: 'Educación Básica',
    cod_tipo_ensenanza: '',
    cursoSeleccionado: '',
    cod_grado: 1,
    letra_curso: 'A',
    es_excedente: false,
    es_alumno_practica: false,
    res_tipo: '',
    res_causa: '',
    res_numero: '',
    res_anio: new Date().getFullYear().toString(),
    res_tribunal: '',
    fecha_resolucion_excedente: '',
    metodo_firma: 'Digital',
    tipo_matricula: 'Definitiva'
  });

  const situacion = useMemo(() => clasificarSituacion({
    existe: !modoEstudianteNuevo && estudiante !== null,
    historial: estudianteCompleto?.historial,
    procedencia,
    idEstablecimientoDestino: formulario.id_establecimiento,
    anioDestino: formulario.anio_escolar,
    esMigrante,
  }), [modoEstudianteNuevo, estudiante, estudianteCompleto, procedencia, formulario.id_establecimiento, formulario.anio_escolar, esMigrante]);

  const [checkCertNotas, setCheckCertNotas] = useState(false);
  const [checkCertRetiro, setCheckCertRetiro] = useState(false);
  const [idEstablecimientoPrevio, setIdEstablecimientoPrevio] = useState<string | null>(null);

  // Años en que se puede matricular (lo define el servidor; hasta que responda se usa el año actual).
  const [aniosDisponibles, setAniosDisponibles] = useState<number[]>(() => aniosPermitidos(false));
  const [siguienteAbierto, setSiguienteAbierto] = useState(false);
  const [modalAnioAbierto, setModalAnioAbierto] = useState(false);
  useEffect(() => {
    let activo = true;
    (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/matriculas/anios-permitidos`, {
          headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` },
        });
        if (!res.ok) return;
        const d = await res.json();
        const lista: number[] = (d.anios_permitidos || []).map((a: any) => Number(a)).filter((a: number) => !isNaN(a));
        if (!activo || lista.length === 0) return;
        setAniosDisponibles(lista);
        setSiguienteAbierto(!!d.siguiente_abierto);
        // Con el período de admisión del año siguiente abierto, ese año es el que se propone por defecto
        // (matricular para el año en curso es la excepción: traslados). Antes quedaba el año actual y se
        // registraban matrículas 2027 como 2026 por no cambiar el selector.
        const anioDefecto = d.siguiente_abierto ? Math.max(...lista) : Number(d.anio_actual ?? lista[0]);
        setFormulario(prev => ({ ...prev, anio_escolar: String(lista.includes(anioDefecto) ? anioDefecto : lista[0]) }));
      } catch { /* se mantiene el año actual */ }
    })();
    return () => { activo = false; };
  }, []);

  // Paso 4: tipo de respaldo según el caso, y archivo o «No presentó documento» con motivo.
  const tipoRespaldoDefecto: TipoRespaldo =
    (tipoTransicion === 'reingreso' || tipoTransicion === 'salto') ? 'certificado_promocion'
    : situacion.situacion === 'traslado' || (!!estudiante && !modoEstudianteNuevo && idEstablecimientoPrevio !== null && idEstablecimientoPrevio !== String(formulario.id_establecimiento))
      ? 'certificado_traslado'
      : (modoEstudianteNuevo && esMigrante ? 'convalidacion_estudios' : 'certificado_promocion');
  const [tipoRespaldoElegido, setTipoRespaldoElegido] = useState<TipoRespaldo | ''>('');
  const tipoRespaldo: TipoRespaldo = tipoRespaldoElegido || tipoRespaldoDefecto;
  const [noPresento, setNoPresento] = useState(false);
  const [motivoPendiente, setMotivoPendiente] = useState('');
  const archivoRespaldo = tipoRespaldo === 'certificado_traslado' ? archivoTraslado : archivoPromocion;
  const setArchivoRespaldo = (f: File | null) => {
    if (tipoRespaldo === 'certificado_traslado') setArchivoTraslado(f); else setArchivoPromocion(f);
  };
  const cambiarTipoRespaldo = (t: TipoRespaldo) => {
    setTipoRespaldoElegido(t);
    setArchivoTraslado(null);
    setArchivoPromocion(null);
  };
  // Ingreso a parvularia (NT1/NT2) sin curso previo: no hay ultimo curso que acreditar, el respaldo no se exige.
  const respaldoNoAplica = String(formulario.cod_tipo_ensenanza) === '10' && !cursoPrevio && situacion.situacion !== 'traslado';
  const respaldoCompleto = respaldoNoAplica || (noPresento ? motivoPendiente.trim().length >= MOTIVO_PENDIENTE_MIN : !!archivoRespaldo);

  const [limiteReferencial, setLimiteCupos] = useState<number>(45);

  const formatearNivelExcel = (cursoStr: string) => {
    const texto = (cursoStr || '').toUpperCase();
    const numero = texto.match(/\d+/)?.[0] || "";
    
    if (texto.includes('MEDIO') || texto.includes('MEDIA')) return `${numero}MEDIO`;
    if (texto.includes('BÁSICO') || texto.includes('BASICO')) return `${numero}BASICO`;
    if (texto.includes('KINDER') || texto.includes('KÍNDER')) {
      return texto.includes('PRE') ? 'PREKINDER' : 'KINDER';
    }
    return texto.replace(/[^A-Z0-9]/g, ''); 
  };

  useEffect(() => {
    const obtenerCapacidadDinamica = async () => {
      if (!formulario.id_establecimiento || !formulario.cursoSeleccionado) {
        setLimiteCupos(45);
        return;
      }

      const colegio = establecimientosDb.find(e => String(e.id_establecimiento) === String(formulario.id_establecimiento));
      if (!colegio) return;

      const nivelExcel = formatearNivelExcel(formulario.cursoSeleccionado);
      const token = localStorage.getItem('token');

      try {
        const res = await fetch(`${API_BASE_URL}/establecimientos/capacidad-sala?rbd=${colegio.rbd}&anio_escolar=${formulario.anio_escolar}&nivel=${nivelExcel}`, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        
        if (res.ok) {
          const data = await res.json();
          setLimiteCupos(data.capacidad_maxima);
        } else {
          setLimiteCupos(45); 
        }
      } catch (e) {
        setLimiteCupos(45);
      }
    };

    obtenerCapacidadDinamica();
  }, [formulario.id_establecimiento, formulario.anio_escolar, formulario.cursoSeleccionado, establecimientosDb]);

  // Aviso NO bloqueante de oferta educativa (reconocimiento oficial y capacidad) del curso destino.
  const [alertasOfertaApi, setAlertasOferta] = useState<{ codigo: string; nivel: 'amarillo' | 'rojo'; texto: string }[]>([]);
  const [ocupacionOferta, setOcupacionOferta] = useState<OcupacionOferta | null>(null);
  useEffect(() => {
    if (!formulario.id_establecimiento || !formulario.cursoSeleccionado) {
      setAlertasOferta([]);
      setOcupacionOferta(null);
      return;
    }
    let vigente = true;
    const params = new URLSearchParams({
      anio: String(formulario.anio_escolar),
      curso: formulario.cursoSeleccionado,
      establecimiento_id: String(formulario.id_establecimiento),
      // El servidor identifica el curso por (tipo, grado, letra) y usa el texto solo como respaldo.
      cod_tipo_ensenanza: String(formulario.cod_tipo_ensenanza),
      cod_grado: String(formulario.cod_grado),
      letra: String(formulario.letra_curso || ''),
    });
    fetch(`${API_BASE_URL}/oferta/curso-destino?${params.toString()}`, {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` },
    })
      .then(res => (res.ok ? res.json() : { avisos: [] }))
      .then(data => {
        if (!vigente) return;
        setAlertasOferta(Array.isArray(data?.avisos) ? data.avisos : []);
        setOcupacionOferta(ocupacionDesdeApi(data));
      })
      .catch(() => { if (vigente) { setAlertasOferta([]); setOcupacionOferta(null); } });
    return () => { vigente = false; };
  }, [formulario.id_establecimiento, formulario.anio_escolar, formulario.cursoSeleccionado, formulario.cod_tipo_ensenanza, formulario.cod_grado, formulario.letra_curso]);

  // Sobrecupo (steering 23): Matriculador y Docente_Jefe no matriculan cuando los MATRICULADOS reales ya llegaron a los cupos
  // (capacidad registrada); lo hace el Director/a. Las pre-matrículas por confirmar solo avisan. El servidor es la autoridad (409).
  const sobrecupoBloqueado = Boolean(
    formulario.cursoSeleccionado && !puedeMatricularSobreCapacidad(usuario?.rol) && sinVacantesHoy(ocupacionOferta, TOLERANCIA_SOBRECUPO));
  const alertasOferta = useMemo(() => (sobrecupoBloqueado
    ? [{ codigo: 'sin_vacantes_rol', nivel: 'rojo' as const,
         texto: 'El curso no tiene vacantes: la matrícula sobre la capacidad autorizada debe realizarla el Director/a del establecimiento. Su perfil no puede avanzar con esta matrícula.' },
       ...alertasOfertaApi.filter(a => a.codigo !== 'sobre_capacidad' && a.codigo !== 'en_capacidad')]
    : alertasOfertaApi), [sobrecupoBloqueado, alertasOfertaApi]);

  // Evaluacion SAE (lista de resultados de admision): al buscar el RUN (antes de registrar como nuevo) y al elegir curso.
  const rutSae = (estudiante?.run || estudiante?.run_ipe || rutBusqueda || '').trim();
  const { evaluacion: evaluacionSae, cargando: cargandoSae, refrescar: refrescarSae } = useEvaluacionSae({
    rut: rutSae,
    anio: formulario.anio_escolar,
    idEstablecimiento: formulario.id_establecimiento || undefined,
    // Hotfix: el nivel solo se valida desde el paso del curso (3). Antes el wizard autoselecciona el primer plan/curso y bloqueaba en el paso 1.
    codGrado: pasoActual >= 3 && formulario.cursoSeleccionado ? formulario.cod_grado : undefined,
    codTipo: pasoActual >= 3 && formulario.cursoSeleccionado ? formulario.cod_tipo_ensenanza : undefined,
    validarNivel: pasoActual >= 3 && !!formulario.cursoSeleccionado,
    activo: !matriculaExitosa,
  });
  const bloqueoSae = estaBloqueadoSae(evaluacionSae);
  // Declaracion de admision (steering 27): el servidor indica si aplica y entrega el texto y la version.
  const textosDeclaracion = evaluacionSae?.requiere_declaracion_admision ? evaluacionSae.declaracion_admision ?? null : null;
  const requiereDeclaracion = !!textosDeclaracion;
  const [declaracionOpcion, setDeclaracionOpcion] = useState<OpcionDeclaracion>('anotate_lista');
  const [declaracionMotivo, setDeclaracionMotivo] = useState('');
  const [declaracionAceptada, setDeclaracionAceptada] = useState(false);
  const motivoDeclaracionLimpio = declaracionMotivo.trim().replace(/\s+/g, ' ');
  const declaracionCompleta = !requiereDeclaracion || (declaracionAceptada && (declaracionOpcion === 'anotate_lista'
    || (motivoDeclaracionLimpio.length >= (textosDeclaracion?.motivo_min ?? 10) && motivoDeclaracionLimpio.length <= (textosDeclaracion?.motivo_max ?? 500))));
  // Precarga del alumno nuevo desde el SAE (datos sugeridos, siempre editables).
  const precargaSae = usePrecargaSae(rutBusqueda, formulario.anio_escolar, formulario.id_establecimiento || undefined, modoEstudianteNuevo && !idEstudianteCreado);

  const [cuposReferenciales, setCuposOcupados] = useState<number>(0);

  useEffect(() => {
    const consultarCuposOcupados = async () => {
      if (!formulario.id_establecimiento || !formulario.cursoSeleccionado) {
        setCuposOcupados(0);
        return;
      }

      const token = localStorage.getItem('token');
      try {
        const params = new URLSearchParams({
          establecimiento_id: String(formulario.id_establecimiento),
          anio: String(formulario.anio_escolar),
          curso: formulario.cursoSeleccionado,
          page_size: '1'
        });
        const res = await fetch(`${API_BASE_URL}/matriculas?${params.toString()}`, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (res.ok) {
          const data = await res.json();
          setCuposOcupados(Number(data.total) || 0);
        } else {
          setCuposOcupados(0);
        }
      } catch (e) {
        setCuposOcupados(0);
      }
    };

    consultarCuposOcupados();
  }, [formulario.id_establecimiento, formulario.anio_escolar, formulario.cursoSeleccionado]);

  // Misma fuente que el aviso y que la grilla de Admisión Escolar: capacidad autorizada de la Oferta educativa del curso
  // (si existe) y ocupación = matriculados reales (steering 23); las pre-matrículas por confirmar se muestran aparte. Sin dato, el valor referencial heredado.
  const ocupacionCurso = resolverOcupacion(ocupacionOferta, limiteReferencial, cuposReferenciales);
  const limiteCupos = ocupacionCurso.capacidad;
  const cuposOcupados = ocupacionCurso.matriculados;
  const capacidadDeOferta = ocupacionCurso.capacidadRegistrada;
  useEffect(() => {
    if (cuposOcupados >= limiteCupos) {
      setFormulario(prev => ({ ...prev, es_excedente: true }));
    } else {
      setFormulario(prev => ({ ...prev, es_excedente: false }));
    }
  }, [cuposOcupados, limiteCupos]);

  useEffect(() => {
    if (esPerfilColegio && usuario?.id_establecimiento) {
      setFormulario(prev => ({ ...prev, id_establecimiento: String(usuario.id_establecimiento) }));
    } else if (colegioSeleccionado) {
      setFormulario(prev => ({ ...prev, id_establecimiento: String(colegioSeleccionado) }));
    }
  }, [colegioSeleccionado, esPerfilColegio, usuario?.id_establecimiento]);

  const idEstablecimientoActual = useMemo(() => {
    return formulario.id_establecimiento || usuario?.id_establecimiento || colegioSeleccionado || null;
  }, [formulario.id_establecimiento, usuario?.id_establecimiento, colegioSeleccionado]);

  // Educación de adultos (RBD configurados en el servidor): el apoderado es opcional y firma el propio estudiante.
  const { esSinApoderado, esSinApoderadoId } = useAdultosSinApoderado();
  const sinApoderado = esSinApoderadoId(idEstablecimientoActual)
    || esSinApoderado(establecimientosDb.find(e => String(e.id_establecimiento) === String(idEstablecimientoActual))?.rbd);
  // Indica si llegamos con rutPreseleccionado desde el wizard y aún estamos buscando al alumno
  const [cargandoPreseleccion, setCargandoPreseleccion] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem('token');
    const headers = { 'Authorization': `Bearer ${token}` };

    // Activar indicador de carga si venimos con RUT preseleccionado
    if (location.state?.rutPreseleccionado) {
      setCargandoPreseleccion(true);
    }

    fetch(`${API_BASE_URL}/establecimientos`, { headers })
      .then(res => res.json())
      .then(data => {
        setEstablecimientosDb(data);
        if (data.length > 0 && !formulario.id_establecimiento) {
          const colegioFiltro = data.find((est: any) => String(est.id_establecimiento) === String(colegioSeleccionado));
          if (colegioFiltro) {
            setFormulario(prev => ({ ...prev, id_establecimiento: String(colegioFiltro.id_establecimiento) }));
          } else {
            setFormulario(prev => ({ ...prev, id_establecimiento: String(data[0].id_establecimiento) }));
          }
        }
      })
      .catch(err => console.error("Error establecimientos:", err));

    fetch(`${API_BASE_URL}/matriculas`, { headers })
      .then(res => res.json())
      .then(data => {
        const lista = Array.isArray(data) ? data : (data?.items || []);
        setTodasLasMatriculas(lista);
      })
      .catch(err => {
        console.error("Error matrículas:", err);
        setTodasLasMatriculas([]);
      });

    const rutPre = location.state?.rutPreseleccionado;
    if (rutPre) {
      setCargandoPreseleccion(true);
      setPasoInicialPendiente(Number(location.state?.pasoInicial) || 2);
      fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(rutPre)}`, { headers })
        .then(res => {
          if (!res.ok) throw new Error("Estudiante preseleccionado no encontrado");
          return res.json();
        })
        .then(datos => {
          procesarEstudiante(datos, rutPre);
          setRutBusqueda(datos.personal?.run || rutPre);
          setCargandoPreseleccion(false);
        })
        .catch(err => {
          console.error("Error preseleccionando estudiante:", err);
          setError("No se pudo cargar la información del estudiante recién registrado: " + err.message);
          setCargandoPreseleccion(false);
        });
    }
  }, [location.state]);

  // Al llegar con un estudiante preseleccionado (desde su ficha o tras registrarlo) se salta a su paso:
  // 3 (Datos y curso) si la ficha ya está vigente y no hay renovación pendiente; si no, 2 (Situación).
  useEffect(() => {
    if (pasoInicialPendiente === null || !estudiante || cargandoPreseleccion) return;
    const destino = fichaConfirmada && situacion.situacion !== 'renovacion' ? pasoInicialPendiente : 2;
    setPasoActual(Math.max(2, destino));
    setPasoInicialPendiente(null);
  }, [pasoInicialPendiente, estudiante, cargandoPreseleccion, fichaConfirmada, situacion.situacion]);

  // Carga de catálogo oficial de planes y cursos del establecimiento seleccionado
  const [opcionesColegio, setOpcionesColegio] = useState<{
    planes: { codigo: number; descripcion: string }[];
    cursos: string[];
    cursos_por_plan: Record<string, string[]>;
  }>({ planes: [], cursos: [], cursos_por_plan: {} });

  useEffect(() => {
    if (!formulario.id_establecimiento) return;
    const token = localStorage.getItem('token');
    fetch(`${API_BASE_URL}/matriculas/opciones-filtro?establecimiento_id=${formulario.id_establecimiento}`, {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => res.ok ? res.json() : null)
      .then(data => {
        if (data) {
          setOpcionesColegio({
            planes: data.planes || [],
            cursos: data.cursos || [],
            cursos_por_plan: data.cursos_por_plan || {}
          });
        }
      })
      .catch(e => console.error("Error al cargar opciones de establecimiento:", e));
  }, [formulario.id_establecimiento]);

  useEffect(() => {
    return () => {
      if (debounceBusquedaRef.current) {
        clearTimeout(debounceBusquedaRef.current);
      }
    };
  }, []);

  const determinarNivelInteligente = (cursoStr: string, codigoPlan: number) => {
    const texto = (cursoStr || '').toLowerCase();
    if (texto.includes('básico') || texto.includes('basico')) return 'Educación Básica';
    if (texto.includes('medio') || texto.includes('media')) return 'Educación Media';
    if (texto.includes('parvularia') || texto.includes('kínder') || texto.includes('kinder') || texto.includes('pre-kínder') || texto.includes('sala cuna')) return 'Educación Parvularia';
    if (codigoPlan === 10) return 'Educación Parvularia';
    if (codigoPlan >= 110 && codigoPlan <= 119) return 'Educación Básica';
    if (codigoPlan >= 300) return 'Educación Media';
    return 'Educación Básica'; 
  };

  const codigosDisponibles = useMemo(() => {
    if (opcionesColegio.planes && opcionesColegio.planes.length > 0) {
      return opcionesColegio.planes.map(p => ({
        codigo: p.codigo,
        nombre: p.descripcion && p.descripcion !== 'Importado desde SIGE' && p.descripcion !== 'Sin descripción'
          ? p.descripcion
          : `Plan de Estudio (Cod. ${p.codigo})`
      }));
    }
    if (!formulario.id_establecimiento || !Array.isArray(todasLasMatriculas)) return [];
    const idEst = Number(formulario.id_establecimiento);
    const filtradas = todasLasMatriculas.filter(m => Number(m.id_establecimiento) === idEst);
    const mapaCodigos = new Map();
    filtradas.forEach(m => {
      if (m.cod_tipo_ensenanza !== null && m.cod_tipo_ensenanza !== undefined) {
        mapaCodigos.set(Number(m.cod_tipo_ensenanza), m.tipo_ensenanza || 'Plan de Estudio');
      }
    });
    return Array.from(mapaCodigos.entries()).map(([codigo, nombre]) => ({ codigo, nombre }));
  }, [opcionesColegio.planes, formulario.id_establecimiento, todasLasMatriculas]);

  const cursosBase = useMemo(() => {
    const codStr = String(formulario.cod_tipo_ensenanza || '');
    const porPlan = opcionesColegio.cursos_por_plan || {};
    // Con el mapa por plan cargado, solo se ofrecen los cursos del plan elegido (nunca la lista completa del colegio):
    // un plan y un curso de planes distintos producían avisos y bloqueos falsos.
    if (codStr && Object.keys(porPlan).length > 0) {
      return porPlan[codStr] || [];
    }
    if (opcionesColegio.cursos && opcionesColegio.cursos.length > 0) {
      return opcionesColegio.cursos;
    }
    if (!formulario.id_establecimiento || !formulario.cod_tipo_ensenanza || !Array.isArray(todasLasMatriculas)) return [];
    const idEst = Number(formulario.id_establecimiento);
    const codEns = Number(formulario.cod_tipo_ensenanza);
    const filtradas = todasLasMatriculas.filter(
      m => Number(m.id_establecimiento) === idEst && Number(m.cod_tipo_ensenanza) === codEns
    );
    const cursosSet = new Set<string>();
    filtradas.forEach(m => {
      if (m.curso) cursosSet.add(m.curso);
    });
    return Array.from(cursosSet).sort();
  }, [opcionesColegio, formulario.id_establecimiento, formulario.cod_tipo_ensenanza, todasLasMatriculas]);

  // Alcance por curso (profesor jefe / encargado de matrícula): solo se ofrecen los cursos concedidos para el año elegido.
  const alcanceCursos = useAlcanceCursos();
  // Estructura de cursos confirmada por el Director/a (steering 28): con el proceso activo y la bandera del servidor, solo se ofrecen los confirmados.
  const estructuraCursos = useEstructuraCursos(formulario.id_establecimiento, formulario.anio_escolar);
  // Un curso se identifica por (tipo, grado, letra), no solo por su texto: «Kinder A» y «2° nivel de Transición (Kinder) A» son el mismo.
  const codigoDeCurso = useCallback((curso: string) => {
    const tipo = Number(formulario.cod_tipo_ensenanza);
    if (!tipo) return null;
    const { cod_grado, letra } = resolverGradoLetra(curso, tipo);
    return { tipo, grado: cod_grado, letra };
  }, [formulario.cod_tipo_ensenanza]);
  const cursosDisponibles = useMemo(() => {
    const lista = estructuraCursos.filtrar(filtrarCursosPorAlcance(cursosBase, alcanceCursos, formulario.anio_escolar), codigoDeCurso);
    // El selector muestra el nombre que el colegio dio al curso en su estructura confirmada (sin repetidos).
    return Array.from(new Set(lista.map(c => estructuraCursos.etiquetar(c, codigoDeCurso(c)))));
  }, [cursosBase, alcanceCursos, formulario.anio_escolar, estructuraCursos.filtrar, estructuraCursos.etiquetar, codigoDeCurso]);
  const cursoNoConfirmado = estructuraCursos.noConfirmado(
    formulario.cursoSeleccionado,
    { tipo: formulario.cod_tipo_ensenanza, grado: formulario.cod_grado, letra: formulario.letra_curso },
  );

  // Nivel/grado que el SAE asignó al alumno (si figura en la lista): preselecciona plan y curso del paso 3.
  // SAE 310 equivale a los planes TP 410/510/610/810 si el colegio no imparte 310.
  const planSae = useMemo(() => {
    const tipoSae = Number(evaluacionSae?.grado_sugerido?.cod_tipo_ensenanza);
    if (!tipoSae) return null;
    const ofrecidos = codigosDisponibles.map(c => Number(c.codigo));
    if (ofrecidos.includes(tipoSae)) return tipoSae;
    if (tipoSae === 310) return [410, 510, 610, 810].find(c => ofrecidos.includes(c)) ?? null;
    return null;
  }, [evaluacionSae, codigosDisponibles]);
  const planSaeAplicadoRef = useRef('');
  const cursoSaeAplicadoRef = useRef('');

  // Plan elegido a mano por el usuario: ningún ajuste automático lo pisa. Se reinicia al cambiar de alumno.
  const planManualRef = useRef(false);
  // El plan actual es un respaldo automático (el que traía no lo ofrece el colegio): el SAE puede corregirlo aunque llegue tarde.
  const planAutomaticoRef = useRef(false);
  useEffect(() => { planManualRef.current = false; planAutomaticoRef.current = false; }, [rutSae]);

  useEffect(() => {
    if (codigosDisponibles.length > 0) {
      const existe = codigosDisponibles.find(c => String(c.codigo) === formulario.cod_tipo_ensenanza);
      if (!existe) {
        // El plan de la última matrícula (p. ej. 212 de educación especial) puede no existir en el colegio destino:
        // se elige SAE, luego el plan del curso ya elegido, luego el primero. Nunca queda un plan distinto al del curso.
        const inicial = elegirPlanOfrecido({
          ofrecidos: codigosDisponibles.map(c => c.codigo), planSae,
          cursoSeleccionado: formulario.cursoSeleccionado, cursosPorPlan: opcionesColegio.cursos_por_plan || {},
        }) ?? String(codigosDisponibles[0].codigo);
        planAutomaticoRef.current = true;
        setFormulario(prev => ({ ...prev, cod_tipo_ensenanza: String(inicial), cursoSeleccionado: '' }));
      }
    }
  }, [formulario.id_establecimiento, codigosDisponibles, planSae, formulario.cod_tipo_ensenanza]);

  // El plan se autoselecciona al cargar; cuando llega el SAE y el usuario aún no llegó al paso del curso, se corrige una sola vez por alumno.
  useEffect(() => {
    if (!planSae) return;
    // Antes del paso 3 siempre; desde el paso 3 solo si el plan fue un respaldo automático y el usuario no lo eligió a mano.
    if (pasoActual >= 3 && (planManualRef.current || !planAutomaticoRef.current)) return;
    const clave = `${rutSae}|${planSae}`;
    if (planSaeAplicadoRef.current === clave) return;
    planSaeAplicadoRef.current = clave;
    if (String(planSae) !== formulario.cod_tipo_ensenanza) {
      planAutomaticoRef.current = false;
      setFormulario(prev => ({ ...prev, cod_tipo_ensenanza: String(planSae), cursoSeleccionado: '' }));
    }
  }, [planSae, pasoActual, rutSae, formulario.cod_tipo_ensenanza]);

  useEffect(() => {
    if (cursosDisponibles.length > 0) {
      const gradoSae = Number(evaluacionSae?.grado_sugerido?.cod_grado);
      const tipoActual = Number(formulario.cod_tipo_ensenanza);
      const preferido = gradoSae && planSae && planSae === tipoActual
        ? cursosDisponibles.find(c => resolverGradoLetra(c, tipoActual).cod_grado === gradoSae)
        : undefined;
      if (!cursosDisponibles.includes(formulario.cursoSeleccionado)) {
        seleccionarCurso(preferido ?? cursosDisponibles[0]);
      } else if (preferido && pasoActual < 3 && cursoSaeAplicadoRef.current !== `${rutSae}|${tipoActual}|${gradoSae}`
        && resolverGradoLetra(formulario.cursoSeleccionado, tipoActual).cod_grado !== gradoSae) {
        cursoSaeAplicadoRef.current = `${rutSae}|${tipoActual}|${gradoSae}`;
        seleccionarCurso(preferido);
      } else {
        seleccionarCurso(formulario.cursoSeleccionado);
      }
    }
  // formulario.cursoSeleccionado en las dependencias: un texto que no está en la lista (precarga, cambio de año)
  // se reemplaza por un curso real, así lo que se ve en el selector es lo que se guarda.
  }, [formulario.cod_tipo_ensenanza, cursosDisponibles, formulario.cursoSeleccionado, planSae, evaluacionSae, pasoActual]);
  const seleccionarCurso = (cursoStr: string) => {
    // Si el curso no pertenece al plan actual pero sí a otro plan del colegio, el plan pasa a ser el del curso.
    const planCurso = planDeCurso(cursoStr, opcionesColegio.cursos_por_plan || {}, String(formulario.cod_tipo_ensenanza || ''));
    const planActualOk = planCurso !== null && planCurso === String(formulario.cod_tipo_ensenanza || '');
    const codigoActual = (planCurso && !planActualOk ? Number(planCurso) : Number(formulario.cod_tipo_ensenanza)) || 110;
    // Grado y letra del curso real (tipo + etiqueta), no el primer número del texto: «Nivel de Transición 1 A» (214) es el grado 24.
    const { cod_grado: gradoNum, letra: letraFinal } = resolverGradoLetra(cursoStr, codigoActual);
    const nivelCalculado = determinarNivelInteligente(cursoStr, codigoActual);

    setFormulario(prev => ({
      ...prev,
      ...(planCurso && !planActualOk ? { cod_tipo_ensenanza: planCurso } : {}),
      cursoSeleccionado: cursoStr,
      nivel_ensenanza: nivelCalculado,
      cod_grado: gradoNum,
      letra_curso: letraFinal
    }));
  };

  const normalizarTexto = (str: any) => {
    if (!str) return '';
    return String(str)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  };

  const limpiarRUT = (str: any) => {
    if (!str) return '';
    return String(str).replace(/[^0-9kK]/g, '').toLowerCase();
  };

  const handleEscribirBuscador = (texto: string, forzarGlobal?: boolean) => {
    setRutBusqueda(texto);
    setSinResultados(false);

    if (!texto || texto.trim().length < 2) {
      setSugerencias([]);
      setMostrarSugerencias(false);
      setBuscandoSugerencias(false);
      if (debounceBusquedaRef.current) clearTimeout(debounceBusquedaRef.current);
      return;
    }

    setMostrarSugerencias(true);
    setBuscandoSugerencias(true);

    if (debounceBusquedaRef.current) {
      clearTimeout(debounceBusquedaRef.current);
    }

    const esGlobal = forzarGlobal !== undefined ? forzarGlobal : busquedaGlobal;

    debounceBusquedaRef.current = setTimeout(async () => {
      try {
        const token = localStorage.getItem('token');
        let url = `${API_BASE_URL}/estudiante/buscar?q=${encodeURIComponent(texto.trim())}`;
        if (esGlobal) {
          url += `&buscar_global=true`;
        } else if (idEstablecimientoActual) {
          url += `&establecimiento_id=${idEstablecimientoActual}`;
        }

        const res = await fetch(url, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (res.ok) {
          const data = await res.json();
          setSugerencias(Array.isArray(data) ? data : []);
        } else {
          setSugerencias([]);
        }
      } catch (err) {
        console.error("Error buscando sugerencias:", err);
        setSugerencias([]);
      } finally {
        setBuscandoSugerencias(false);
      }
    }, 200);
  };

  const toggleBusquedaGlobal = (activo: boolean) => {
    setBusquedaGlobal(activo);
    if (rutBusqueda.trim().length >= 2 && !estudiante) {
      handleEscribirBuscador(rutBusqueda, activo);
    }
  };

  const buscarEstudianteDirecto = async (rutManual?: string, forzarGlobal?: boolean) => {
    const query = (rutManual !== undefined ? rutManual : rutBusqueda).trim();
    if (!query) return;

    if (debounceBusquedaRef.current) clearTimeout(debounceBusquedaRef.current);
    setBuscandoDirecto(true);
    setError('');
    setSinResultados(false);

    try {
      const token = localStorage.getItem('token');
      // 1. Intentar obtener directamente ficha del estudiante por RUT/identificador
      const respuesta = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(query)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });

      if (respuesta.ok) {
        const datos = await respuesta.json();
        setModoEstudianteNuevo(false);
        await procesarEstudiante(datos, query);
        setRutBusqueda(datos.personal?.run || query);
        setMostrarSugerencias(false);
        setError('');
        return;
      }

      // 2. Si no es un RUT directo o falló, buscar coincidencias mediante el buscador
      const esGlobal = forzarGlobal !== undefined ? forzarGlobal : busquedaGlobal;
      let url = `${API_BASE_URL}/estudiante/buscar?q=${encodeURIComponent(query)}`;
      if (esGlobal) {
        url += `&buscar_global=true`;
      } else if (idEstablecimientoActual) {
        url += `&establecimiento_id=${idEstablecimientoActual}`;
      }

      const resBuscar = await fetch(url, {
        headers: { 'Authorization': `Bearer ${token}` }
      });

      if (resBuscar.ok) {
        const coincidencias = await resBuscar.json();
        if (Array.isArray(coincidencias) && coincidencias.length === 1) {
          await seleccionarEstudiante(coincidencias[0]);
          return;
        } else if (Array.isArray(coincidencias) && coincidencias.length > 1) {
          setSugerencias(coincidencias);
          setMostrarSugerencias(true);
          setError('');
          return;
        }
      }

      if (!esGlobal) {
        setError(`No se encontró el estudiante en este establecimiento. Active la opción '¿Alumno de otro establecimiento?' para buscar en toda la base de datos.`);
      } else {
        // No existe en toda la base: se ofrece registrarlo como estudiante nuevo (viene de fuera del SLEP).
        setSinResultados(true);
        setError(`No se encontró ningún estudiante con '${query}' en el RGM. Verifique el RUN o registre al estudiante si viene de fuera del SLEP Valparaíso.`);
      }
    } catch (err: any) {
      console.error("Error en búsqueda directa:", err);
      setError(err.message || "Error al buscar estudiante en el servidor.");
    } finally {
      setBuscandoDirecto(false);
    }
  };

  const procesarEstudiante = async (datos: any, estRun: string) => {
    const personal = datos.personal || datos || {};
    const apoderado = datos.apoderado || {};
    setProcedencia(null);

    const rawFechaAct = personal.fecha_actualizacion || datos.fecha_actualizacion || null;
    setFechaUltimaActualizacion(rawFechaAct);

    setEstudiante({
      id: personal.id || personal.id_estudiante,
      nombres: personal.nombres || '',
      apellidos: personal.apellidos || `${personal.apellido_paterno || ''} ${personal.apellido_materno || ''}`.trim(),
      run: personal.run || personal.run_ipe || estRun,
      domicilio: personal.domicilio || '',
      fecha_actualizacion: rawFechaAct
    });
    setEstudianteCompleto(datos);

    // Precargar formFaltantes
    let nombresApVal = apoderado.nombres || apoderado.nombre || '';
    let patApVal = apoderado.apellido_paterno || '';
    let matApVal = apoderado.apellido_materno || '';

    if (nombresApVal && !patApVal && nombresApVal !== 'Pendiente') {
      const partes = nombresApVal.trim().split(' ');
      if (partes.length >= 3) {
        nombresApVal = partes.slice(0, -2).join(' ');
        patApVal = partes[partes.length - 2];
        matApVal = partes[partes.length - 1];
      } else if (partes.length === 2) {
        nombresApVal = partes[0];
        patApVal = partes[1];
      }
    }

    const domEst = personal.domicilio && personal.domicilio !== 'Sin registrar' && personal.domicilio !== 'Sin registro' ? personal.domicilio : '';
    const rutAp = rutParaEditar(apoderado.rut || apoderado.rut_pasaporte || '');
    const telAp = apoderado.telefono && apoderado.telefono !== '-' ? apoderado.telefono : '';
    const corAp = apoderado.correo || apoderado.correo_electronico || '';
    const domAp = apoderado.domicilio && apoderado.domicilio !== 'Sin registrar' && apoderado.domicilio !== 'Sin registro' ? apoderado.domicilio : '';
    const relAp = apoderado.relacion || apoderado.relacion_estudiante || 'Madre';

    // Desglosar suplente si existe
    let nomSup = datos.apoderado_suplente?.nombres || '';
    let patSup = datos.apoderado_suplente?.apellido_paterno || '';
    let matSup = datos.apoderado_suplente?.apellido_materno || '';
    if (!nomSup && datos.apoderado_suplente?.nombre) {
      const parts = datos.apoderado_suplente.nombre.trim().split(' ');
      if (parts.length >= 3) {
        nomSup = parts.slice(0, -2).join(' ');
        patSup = parts[parts.length - 2];
        matSup = parts[parts.length - 1];
      } else if (parts.length === 2) {
        nomSup = parts[0];
        patSup = parts[1];
      } else {
        nomSup = parts[0];
      }
    }

    const tieneSup = Boolean(datos.apoderado_suplente && (datos.apoderado_suplente.rut || datos.apoderado_suplente.rut_pasaporte));
    const rutSup = rutParaEditar(datos.apoderado_suplente?.rut || datos.apoderado_suplente?.rut_pasaporte || '');
    const telSup = datos.apoderado_suplente?.telefono && datos.apoderado_suplente.telefono !== '-' ? datos.apoderado_suplente.telefono : '';
    const corSup = datos.apoderado_suplente?.correo && datos.apoderado_suplente.correo !== '-' ? datos.apoderado_suplente.correo : '';
    const domSup = datos.apoderado_suplente?.domicilio || '';
    const relSup = datos.apoderado_suplente?.relacion || datos.apoderado_suplente?.relacion_estudiante || '';

    setFormFaltantes({
      domicilio_estudiante: domEst,
      calle: personal.calle || '',
      numero: personal.numero || '',
      sector: personal.sector || '',
      comuna: personal.comuna || '',
      correo_personal: personal.correo_personal || '',
      correo_personal_obligatorio: Boolean(personal.correo_personal_obligatorio),
      rut_apoderado: rutAp !== 'Sin registrar' ? rutAp : '',
      nombres_apoderado: nombresApVal !== 'Pendiente' ? nombresApVal : '',
      apellido_paterno_apoderado: patApVal,
      apellido_materno_apoderado: matApVal,
      domicilio_apoderado: domAp,
      telefono_apoderado: telAp,
      correo_apoderado: corAp !== '-' ? corAp : '',
      relacion_apoderado: relAp,

      modificar_suplente: true,
      tiene_suplente: tieneSup,
      rut_suplente: rutSup,
      nombres_suplente: nomSup,
      apellido_paterno_suplente: patSup,
      apellido_materno_suplente: matSup,
      domicilio_suplente: domSup,
      telefono_suplente: telSup,
      correo_suplente: corSup,
      relacion_suplente: relSup
    });

    const faltan: string[] = [];
    if (!domEst) faltan.push("Domicilio del Estudiante");
    // Estudiante adulto sin apoderado (colegios configurados): el apoderado no se exige.
    if (!sinApoderado) {
      if (!rutAp || rutAp === "Sin registrar") faltan.push("RUT del Apoderado");
      if (!nombresApVal || nombresApVal === "Pendiente") faltan.push("Nombres del Apoderado");
      if (!patApVal) faltan.push("Apellido Paterno del Apoderado");
      if (!telAp) faltan.push("Teléfono del Apoderado");
      if (!corAp || corAp === "-") faltan.push("Correo del Apoderado");
      if (!domAp) faltan.push("Domicilio del Apoderado");
      if (!relAp) faltan.push("Parentesco del Apoderado");
    }
    if (personal.correo_personal_obligatorio && !personal.correo_personal) faltan.push("Correo personal del Estudiante (4° medio)");

    setDatosFaltantes(faltan);

    // EVALUACIÓN DE ANTIGÜEDAD (1 AÑO)
    if (faltan.length > 0) {
      setEstadoActualizacion('incompleta');
      setFichaConfirmada(false);
      setMensajeAntiguedad(`Faltan ${faltan.length} dato(s) obligatorio(s) en la ficha.`);
    } else if (!rawFechaAct) {
      setEstadoActualizacion('vencida');
      setFichaConfirmada(false);
      setMensajeAntiguedad("La información nunca ha sido actualizada desde su registro inicial.");
    } else {
      const fechaAct = new Date(rawFechaAct);
      const hoy = new Date();
      const diffMs = hoy.getTime() - fechaAct.getTime();
      const diasTranscurridos = Math.floor(diffMs / (1000 * 60 * 60 * 24));

      if (diasTranscurridos > 365) {
        // MÁS DE 1 AÑO -> OBLIGATORIO ACTUALIZAR
        setEstadoActualizacion('vencida');
        setFichaConfirmada(false);
        setMensajeAntiguedad(`Información desactualizada (última actualización hace ${diasTranscurridos} días, superando el límite de 1 año).`);
      } else {
        // MENOS DE 1 AÑO Y COMPLETA -> VIGENTE (PASA DIRECTO)
        setEstadoActualizacion('vigente');
        setFichaConfirmada(true);
        setMensajeAntiguedad(`Información vigente (actualizada hace ${diasTranscurridos} días).`);
      }
    }

    try {
      const token = localStorage.getItem('token');
      const resProcedencia = await fetch(`${API_BASE_URL}/matriculas/procedencia/${estRun}`, {
          headers: { 'Authorization': `Bearer ${token}` }
      });
      if (resProcedencia.ok) {
          const procedencia = await resProcedencia.json();
          setProcedencia(procedencia);
          if (procedencia.encontrado) {
              setIdEstablecimientoPrevio(String(procedencia.id_establecimiento_previo)); 
              setColegioProcedencia(`${procedencia.colegio_procedencia} (RBD: ${procedencia.rbd_procedencia})`);
              setEsTraslado(String(procedencia.id_establecimiento_previo) !== String(formulario.id_establecimiento));
          } else {
              setIdEstablecimientoPrevio(null); 
              setColegioProcedencia('Estudiante Nuevo (Sin registros previos)');
              setEsTraslado(false);
          }
      }
    } catch (e) {
        console.error("Error buscando procedencia", e);
    }
  }; 

  useEffect(() => {
    if (!estudiante) return;

    const rutEst = estudiante.run || estudiante.run_ipe;
    let ultimaMatricula: any = null;

    if (estudianteCompleto?.historial && estudianteCompleto.historial.length > 0) {
      const hist = estudianteCompleto.historial.filter((m: any) => !esPropuestaPrematricula(m) && !esMatriculaAnulada(m)).sort((a: any, b: any) => (Number(b.anio) || 0) - (Number(a.anio) || 0));
      ultimaMatricula = hist[0] ?? null;
    } else if (Array.isArray(todasLasMatriculas) && todasLasMatriculas.length > 0) {
      const historicas = todasLasMatriculas.filter(m => m.estudiante_rut === rutEst && !esPropuestaPrematricula(m) && !esMatriculaAnulada(m));
      if (historicas.length > 0) {
        historicas.sort((a, b) => b.anio_escolar - a.anio_escolar);
        ultimaMatricula = historicas[0];
      }
    }

    if (ultimaMatricula) {
      setCursoPrevio(ultimaMatricula.curso || '');
      const anioUlt = Number(ultimaMatricula.anio ?? ultimaMatricula.anio_escolar);
      setAnioPrevio(Number.isFinite(anioUlt) && anioUlt > 0 ? anioUlt : null);
      setCodigoPrevio(ultimaMatricula.cod_tipo_ensenanza ? Number(ultimaMatricula.cod_tipo_ensenanza) : null);

      if (!huboPrecarga && ultimaMatricula.curso) {
        // Solo se precarga el tipo de enseñanza. El curso NO se copia del año anterior: ese texto (p. ej. «6° basico a»)
        // no existe en la lista del año destino, el selector mostraba otro curso y se guardaba el texto viejo.
        setFormulario(prev => ({
          ...prev,
          cod_tipo_ensenanza: ultimaMatricula.cod_tipo_ensenanza ? String(ultimaMatricula.cod_tipo_ensenanza) : prev.cod_tipo_ensenanza,
        }));
        setHuboPrecarga(true);
      }
    } else {
      setCursoPrevio('');
      setAnioPrevio(null);
      setCodigoPrevio(null);
      setHuboPrecarga(false);
    }
  }, [estudiante, estudianteCompleto, todasLasMatriculas, huboPrecarga]);

  const seleccionarEstudiante = async (est: any) => {
    const rutVal = est.run || est.run_ipe || est.rut;
    setRutBusqueda(rutVal || '');
    setMostrarSugerencias(false);
    setCargando(true);
    setError('');
    setHuboPrecarga(false);
    setFichaConfirmada(false);
    setModoEstudianteNuevo(false);
    
    try {
      const token = localStorage.getItem('token');
      const respuesta = await fetch(`${API_BASE_URL}/estudiante/${rutVal}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!respuesta.ok) throw new Error('Estudiante no encontrado en el sistema.');
      
      const datos = await respuesta.json();
      await procesarEstudiante(datos, rutVal);
    } catch (err: any) {
      setError(err.message);
      setEstudiante(null);
    } finally {
      setCargando(false);
    }
  };

  const guardarDatosFaltantes = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!estudiante) return;

    // Correo personal: misma regla parametrizada que el backend (config/reglasEstudiante.ts).
    const correoPersonal = (formFaltantes.correo_personal || '').trim();
    if (formFaltantes.correo_personal_obligatorio && !correoPersonal) {
      toast.warning('El correo personal del estudiante es obligatorio en 4° medio.');
      return;
    }
    if (correoPersonal && !esCorreoValido(correoPersonal)) {
      toast.warning(`El correo personal del estudiante no tiene un formato válido: "${correoPersonal}".`);
      return;
    }

    if (!domicilioValido(formFaltantes)) {
      toast.warning('Complete el domicilio del estudiante: calle, número y comuna son obligatorios.');
      return;
    }
    setGuardandoFaltantes(true);

    try {
      const token = localStorage.getItem('token');
      const rutVal = estudiante.run || estudiante.run_ipe;
      // El indicador de obligatoriedad es solo de pantalla: no se envía al backend.
      const { correo_personal_obligatorio: _omitir, ...payload } = formFaltantes;
      
      const respuesta = await fetch(`${API_BASE_URL}/estudiante/${rutVal}`, {
        method: 'PUT',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}` 
        },
        body: JSON.stringify({ ...payload, domicilio_estudiante: componerDomicilio(formFaltantes), correo_personal: correoPersonal })
      });

      if (!respuesta.ok) {
        const err = await respuesta.json().catch(() => ({}));
        throw new Error(typeof err.detail === 'string' ? err.detail : 'Error al guardar la información');
      }
      
      const timestamp = new Date().getTime();
      const refreshRes = await fetch(`${API_BASE_URL}/estudiante/${rutVal}?t=${timestamp}`, {
        method: 'GET',
        headers: { 'Authorization': `Bearer ${token}` },
        cache: 'no-store' 
      });
      
      const datosNuevos = await refreshRes.json();
      await procesarEstudiante(datosNuevos, rutVal); 
      setFichaConfirmada(true);
      setEstadoActualizacion('vigente');
      setMensajeAntiguedad("Información recién actualizada y confirmada con éxito.");
      setModalFaltantes(false);
      
      toast.success("Ficha del estudiante actualizada y confirmada exitosamente.");
    } catch (err: any) {
      toast.error("Error al actualizar la ficha: " + err.message);
    } finally {
      setGuardandoFaltantes(false);
    }
  };

  const copiarDomicilio = () => {
    setFormFaltantes(prev => ({ ...prev, domicilio_apoderado: componerDomicilio(prev) || prev.domicilio_estudiante }));
  };

  const colegioSeleccionadoObj = establecimientosDb.find(e => String(e.id_establecimiento) === String(formulario.id_establecimiento));
  const esColegioEMTP = colegioSeleccionadoObj && ['1518', '1519', '1525'].includes(String(colegioSeleccionadoObj.rbd));

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value, type } = e.target;
    if (name === 'cod_tipo_ensenanza') planManualRef.current = true;
    const val = type === 'checkbox' ? (e.target as HTMLInputElement).checked : value;

    setFormulario((prev) => ({
      ...prev,
      [name]: val,
    }));
  };

  const generarComprobantePDF = async () => {
    try {
      const token = localStorage.getItem('token');
      const rutVal = estudiante?.run || estudiante?.run_ipe;
      const respuesta = await fetch(`${API_BASE_URL}/documentos/comprobante/${rutVal}`, {
        method: 'GET',
        headers: { 'Authorization': `Bearer ${token}` }
      });

      if (!respuesta.ok) throw new Error('Error al generar el documento en el servidor');

      const blob = await respuesta.blob();
      const url = window.URL.createObjectURL(blob);
      
      const linkDescarga = document.createElement('a');
      linkDescarga.href = url;
      linkDescarga.download = `Documentos_Matricula_${rutVal}.pdf`;
      document.body.appendChild(linkDescarga);
      linkDescarga.click();
      
      linkDescarga.remove();
      window.URL.revokeObjectURL(url);
      toast.success("Documentos descargados exitosamente.");
      
    } catch (err: any) {
      toast.error("Hubo un error al descargar los documentos: " + err.message);
      console.error(err);
    }
  };

  const actualizarSubida = (clave: SubidaDoc['clave'], cambios: Partial<SubidaDoc>) =>
    setSubidas(prev => prev.map(s => (s.clave === clave ? { ...s, ...cambios } : s)));

  const subirDocumento = async (item: SubidaDoc) => {
    const formArchivo = new FormData();
    Object.entries(item.campos).forEach(([k, v]) => formArchivo.append(k, v));
    formArchivo.append('archivo', item.archivo);
    actualizarSubida(item.clave, { estado: 'subiendo', progreso: 0, mensaje: undefined });
    try {
      await enviarConProgreso(item.url, formArchivo, {
        token: localStorage.getItem('token'),
        onProgreso: (p) => actualizarSubida(item.clave, { progreso: p }),
      });
      actualizarSubida(item.clave, { estado: 'completado', progreso: 100 });
    } catch (err: any) {
      actualizarSubida(item.clave, { estado: 'error', progreso: 100, mensaje: err?.message || 'Error al subir el archivo' });
    }
  };

  const reintentarSubida = async (clave: SubidaDoc['clave']) => {
    const item = subidas.find(s => s.clave === clave);
    if (item) await subirDocumento(item);
  };

  // Caso (c): el estudiante no existe en el RGM, se registra dentro del mismo asistente.
  const registrarComoNuevo = () => {
    if (bloqueoSae) {
      toast.error('El SAE no permite matricular a este alumno en este colegio: no se puede registrar como estudiante nuevo.');
      return;
    }
    setModoEstudianteNuevo(true);
    setEstudiante(null);
    setEstudianteCompleto(null);
    setProcedencia(null);
    setError('');
    setMostrarSugerencias(false);
    setPasoActual(2);
  };

  // Llegada desde «Nuevos SAE por matricular» (Admisión Escolar): fija el año, busca el RUN y, si el alumno no existe en el RGM,
  // abre directo el registro como estudiante nuevo (la precarga SAE rellena nombre y apoderado sugeridos). Una sola vez por RUN.
  const rutNuevoSae: string | undefined = location.state?.rutNuevoSae;
  const anioNuevoSae: string | undefined = location.state?.anioNuevoSae ? String(location.state.anioNuevoSae) : undefined;
  const nuevoSaeBuscado = useRef<string | null>(null);
  const nuevoSaeRegistrado = useRef<string | null>(null);
  useEffect(() => {
    if (!rutNuevoSae || !anioNuevoSae) return;
    if (String(formulario.anio_escolar) !== anioNuevoSae) {
      setFormulario(prev => ({ ...prev, anio_escolar: anioNuevoSae }));
      return;
    }
    if (!formulario.id_establecimiento || nuevoSaeBuscado.current === rutNuevoSae) return;
    nuevoSaeBuscado.current = rutNuevoSae;
    setRutBusqueda(rutNuevoSae);
    buscarEstudianteDirecto(rutNuevoSae, true);
  }, [rutNuevoSae, anioNuevoSae, formulario.anio_escolar, formulario.id_establecimiento]);
  useEffect(() => {
    if (!rutNuevoSae || nuevoSaeBuscado.current !== rutNuevoSae || nuevoSaeRegistrado.current === rutNuevoSae) return;
    if (sinResultados && !estudiante && !modoEstudianteNuevo && !buscandoDirecto) {
      nuevoSaeRegistrado.current = rutNuevoSae;
      registrarComoNuevo();
    }
  }, [sinResultados, estudiante, modoEstudianteNuevo, buscandoDirecto, rutNuevoSae]);

  // Se ejecuta cuando el formulario de estudiante nuevo guardó con éxito: se carga su ficha y se continúa al curso.
  const alCrearseEstudiante = async (res: { id_estudiante: number | null; run: string }) => {
    setIdEstudianteCreado(res.id_estudiante ?? -1);
    setCargando(true);
    try {
      const token = localStorage.getItem('token');
      const r = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(res.run)}`, { headers: { 'Authorization': `Bearer ${token}` } });
      if (!r.ok) throw new Error('No se pudo cargar la ficha del estudiante recién registrado.');
      await procesarEstudiante(await r.json(), res.run);
      // Recién registrado con todos sus antecedentes: la ficha queda vigente.
      setFichaConfirmada(true);
      setEstadoActualizacion('vigente');
      setMensajeAntiguedad('Información recién registrada.');
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      setCargando(false);
    }
  };

  // Vuelve al paso de búsqueda descartando lo elegido (no borra nada en el servidor).
  const reiniciarBusqueda = () => {
    setEstudiante(null); setEstudianteCompleto(null); setProcedencia(null);
    handleEscribirBuscador(''); setHuboPrecarga(false);
    setCursoPrevio(''); setAnioPrevio(null); setMotivoSalto(''); setCodigoPrevio(null); setAlertasTransicion([]);
    setCheckCertNotas(false); setCheckCertRetiro(false); setIdEstablecimientoPrevio(null);
    setFichaConfirmada(false);
    setModoEstudianteNuevo(false); setEsMigrante(false); setIdEstudianteCreado(null);
    setArchivoPromocion(null); setArchivoTraslado(null);
    setTipoRespaldoElegido(''); setNoPresento(false); setMotivoPendiente('');
    setError(''); setPasoActual(1);
  };

  const anioSiguiente = aniosDisponibles.length > 0 ? Math.max(...aniosDisponibles) : null;
  const anioActualForm = aniosDisponibles.length > 0 ? Math.min(...aniosDisponibles) : null;

  const cambiarAAnioSiguiente = () => {
    if (anioSiguiente !== null) setFormulario(prev => ({ ...prev, anio_escolar: String(anioSiguiente) }));
    setModalAnioAbierto(false);
  };

  const handleSubmit = async (e: React.FormEvent, anioConfirmado = false) => {
    e.preventDefault();
    if (!estudiante || !fichaConfirmada) return;
    // Reintento tras una matrícula ya creada: solo se vuelven a intentar las subidas pendientes.
    if (idMatriculaCreada) {
      setCargando(true);
      for (const s of subidas.filter(x => x.estado !== 'completado')) await subirDocumento(s);
      setCargando(false);
      setMatriculaExitosa(true);
      return;
    }

    if (bloqueoSae) {
      setError(evaluacionSae?.mensaje || 'El SAE no permite matricular a este alumno en este colegio.');
      return;
    }

    if (sobrecupoBloqueado) {
      setError('El curso no tiene vacantes: la matrícula debe realizarla el Director/a del establecimiento.');
      return;
    }
    if (!declaracionCompleta) {
      setError('Debe completar y aceptar la declaración de admisión del establecimiento para matricular.');
      return;
    }

    const rankPrev = obtenerRangoCurso(cursoPrevio);
    const rankDest = obtenerRangoCurso(formulario.cursoSeleccionado);
    if (esRegresion(rankDest, rankPrev)) {
      toast.error(`No está permitido matricular al estudiante en un curso inferior al ya cursado (${cursoPrevio} ➜ ${formulario.cursoSeleccionado}).`);
      return;
    }

    if (tipoTransicion === 'salto' && !motivoSaltoValido(motivoSalto)) {
      toast.error(`Indique el motivo del salto de curso (de ${MOTIVO_SALTO_MIN} a ${MOTIVO_SALTO_MAX} caracteres).`);
      return;
    }

    // Período de admisión del año siguiente abierto y se intenta guardar en el año en curso: pedir confirmación.
    if (!anioConfirmado && siguienteAbierto && anioSiguiente !== null && anioActualForm !== null
        && anioSiguiente !== anioActualForm && parseInt(formulario.anio_escolar) === anioActualForm) {
      setModalAnioAbierto(true);
      return;
    }

    setCargando(true);
    setError('');

    let stringResolucion = null;
    if (formulario.es_excedente) {
      stringResolucion = `[${formulario.res_tipo.toUpperCase()}] Causa: ${formulario.res_causa}, N° ${formulario.res_numero}/${formulario.res_anio} - Tribunal: ${formulario.res_tribunal}`;
    }

    const payload = {
      numero_correlativo: 0,
      anio_escolar: parseInt(formulario.anio_escolar),
      id_estudiante: estudiante.id,
      id_establecimiento: parseInt(formulario.id_establecimiento),
      fecha_matricula: formulario.fecha_matricula,
      nivel_ensenanza: formulario.nivel_ensenanza,
      curso: formulario.cursoSeleccionado,
      estado: formulario.metodo_firma === 'Digital' ? 'Pendiente Firma' : 'Activa',
      fecha_retiro: null,
      motivo_retiro: null,
      observaciones: observacionesMatricula('Matrícula ingresada desde portal transaccional.', tipoTransicion === 'salto', motivoSalto),
      id_usuario_ejecutor: 1,
      cod_tipo_ensenanza: formulario.cod_tipo_ensenanza ? parseInt(formulario.cod_tipo_ensenanza) : null,
      cod_grado: formulario.cod_grado,
      letra_curso: formulario.letra_curso,
      es_excedente: formulario.es_excedente,
      numero_resolucion_excedente: stringResolucion,
      fecha_resolucion_excedente: formulario.fecha_resolucion_excedente || null,
      es_alumno_practica: formulario.es_alumno_practica,
      metodo_firma: formulario.metodo_firma,
      tipo_matricula: formulario.tipo_matricula || 'Definitiva',
      opcion_religion: 'Pendiente',
      acepta_compromiso: false,
      autoriza_entrevista: false,
      autoriza_imagen: false,
      // «No presentó documento»: queda registrado como pendiente en la matrícula (sin archivo).
      ...(noPresento ? { documento_pendiente_tipo: tipoRespaldo, documento_pendiente_motivo: motivoPendiente.trim() } : {}),
      // Declaracion de admision: solo si el servidor la exige; quien acepta lo toma el servidor del token.
      ...(requiereDeclaracion && textosDeclaracion ? { declaracion_admision: {
        opcion: declaracionOpcion, version: textosDeclaracion.version,
        ...(declaracionOpcion !== 'anotate_lista' ? { motivo: motivoDeclaracionLimpio } : {}),
      } } : {}),
    };

    const token = localStorage.getItem('token');

    try {
      const respuesta = await fetch(`${API_BASE_URL}/matriculas`, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}` 
        },
        body: JSON.stringify(payload)
      });

      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.detail || 'Error al guardar la matrícula.');
      
      // La matrícula ya existe: desde aquí un fallo de subida NO la deshace, queda "pendiente" con opción de reintentar.
      setIdMatriculaCreada(datos.id_matricula);
      setInvitacionFirma(datos.invitacion_firma || null);

      const lista: SubidaDoc[] = [];
      if (formulario.es_excedente && archivoResolucion) {
        lista.push({ clave: 'resolucion', etiqueta: 'Resolución de sobrecupo', archivo: archivoResolucion,
          url: `${API_BASE_URL}/matriculas/${datos.id_matricula}/documento-resolucion`, campos: {}, estado: 'listo', progreso: 0 });
      }
      if (!noPresento && tipoRespaldo === 'certificado_traslado' && archivoTraslado) {
        lista.push({ clave: 'traslado', etiqueta: ETIQUETAS_RESPALDO.certificado_traslado, archivo: archivoTraslado,
          url: `${API_BASE_URL}/matriculas/${datos.id_matricula}/documento-traslado`, campos: {}, estado: 'listo', progreso: 0 });
      }
      if (!noPresento && tipoRespaldo !== 'certificado_traslado' && archivoPromocion) {
        lista.push({ clave: 'promocion', etiqueta: ETIQUETAS_RESPALDO[tipoRespaldo], archivo: archivoPromocion,
          url: `${API_BASE_URL}/respaldos/matriculas/${datos.id_matricula}/documentos`, campos: { tipo: tipoRespaldo }, estado: 'listo', progreso: 0 });
      }
      setSubidas(lista);
      for (const item of lista) {
        await subirDocumento(item);
      }
      setMatriculaExitosa(true);

    } catch (err: any) {
      setError(err.message);
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    if (!estudiante || !cursoPrevio || !formulario.cursoSeleccionado) {
      setAlertasTransicion([]);
      setTipoTransicion('sin_regla');
      return;
    }

    const alertas: {texto: string, tipo: 'info' | 'alerta' | 'peligro' | 'salto'}[] = [];
    let tipo: TipoTransicion = 'sin_regla';

    if (codigoPrevio && formulario.cod_tipo_ensenanza && String(codigoPrevio) !== String(formulario.cod_tipo_ensenanza)) {
      alertas.push({texto: `Cambio de Plan de Estudio (de Cod. ${codigoPrevio} a Cod. ${formulario.cod_tipo_ensenanza}).`, tipo: 'alerta'});
    }

    // Numeros de grado extraidos del texto del curso (ej. "8° básico" -> 8).
    const numPrevioMatch = cursoPrevio.match(/\d+/);
    const numDestinoMatch = formulario.cursoSeleccionado.match(/\d+/);

    // Calcula un "grado absoluto" continuo para toda la trayectoria escolar chilena,
    // de modo que 8° básico (8) -> 1° medio (9) sea una promocion de +1 y no un
    // falso retroceso/repitencia. En Media el numero se reinicia (1°..4°), por eso
    // NO basta comparar el numero suelto: hay que sumar el offset de basica.
    // Es media si el texto dice "medio/media" o el cod_tipo de ensenanza es >= 300.
    const OFFSET_MEDIA = 8; // 8 grados de basica antes de 1° medio
    const esMedia = (curso: string, codTipo: number | string | null | undefined) => {
      const t = (curso || '').toLowerCase();
      if (t.includes('medio') || t.includes('media')) return true;
      const cod = Number(codTipo);
      return Number.isFinite(cod) && cod >= 300;
    };
    const gradoAbsoluto = (numMatch: RegExpMatchArray, curso: string, codTipo: number | string | null | undefined) => {
      const n = parseInt(numMatch[0]);
      return esMedia(curso, codTipo) ? OFFSET_MEDIA + n : n;
    };

    // Parvularia (sala cuna, nivel medio, heterogeneo, transicion, kinder): el numero del texto no es un grado
    // (p. ej. «Nivel Medio Heterogéneo 3» es el grupo 3, no 3° básico). No se evalua retroceso ni salto: el servidor
    // compara por nivel real y un grupo heterogeneo no se compara.
    const esParvularia = (curso: string) => /sala cuna|nivel medio|heterog|transici|kinder|k[ií]nder|parvul/i.test(curso || '');
    if (esParvularia(cursoPrevio) || esParvularia(formulario.cursoSeleccionado)) {
      alertas.push({texto: `Ingreso desde o hacia educación parvularia (de ${cursoPrevio} a ${formulario.cursoSeleccionado}). Verifique que el nivel corresponda a la edad del estudiante.`, tipo: 'info'});
    } else if (numPrevioMatch && numDestinoMatch) {
      const numPrevio = parseInt(numPrevioMatch[0]);
      const numDestino = parseInt(numDestinoMatch[0]);
      const gradoPrevio = gradoAbsolutoTransicion(cursoPrevio, codigoPrevio, formulario.cursoSeleccionado);
      const gradoDestino = gradoAbsolutoTransicion(formulario.cursoSeleccionado, formulario.cod_tipo_ensenanza, cursoPrevio);

      // Grado que asigna la lista SAE vigente (si hay) para este alumno y colegio.
      const gSae = evaluacionSae?.grado_sugerido;
      const coincideSae = !!gSae && gSae.cod_grado != null && Number(gSae.cod_grado) === Number(formulario.cod_grado)
        && (gSae.cod_tipo_ensenanza == null || !formulario.cod_tipo_ensenanza
          || Number(gSae.cod_tipo_ensenanza) === Number(formulario.cod_tipo_ensenanza));
      const anioDestino = parseInt(formulario.anio_escolar);
      const ev = evaluarTransicion(gradoPrevio, anioPrevio, gradoDestino, Number.isFinite(anioDestino) ? anioDestino : null, coincideSae);
      tipo = ev.tipo;

      if (ev.tipo === 'promocion') {
        alertas.push({texto: `Promoción: El estudiante avanza al curso siguiente (de ${cursoPrevio} a ${formulario.cursoSeleccionado}).`, tipo: 'info'});
      } else if (ev.tipo === 'repitencia') {
        alertas.push({texto: `Repitencia: El estudiante mantiene el mismo nivel cursado (${numPrevio}).`, tipo: 'alerta'});
      } else if (ev.tipo === 'retroceso') {
        alertas.push({texto: `Retroceso abrupto: Está matriculando al estudiante en un grado INFERIOR al que ya cursó (de ${cursoPrevio} a ${formulario.cursoSeleccionado}).`, tipo: 'peligro'});
      } else if (ev.tipo === 'reingreso') {
        alertas.push({texto: textoReingreso(ev.anios ?? 2, cursoPrevio, anioPrevio), tipo: 'alerta'});
      } else if (ev.tipo === 'salto') {
        alertas.push({texto: `Salto de curso: el estudiante avanza más grados que los años transcurridos desde su último registro (${cursoPrevio}${anioPrevio ? ` ${anioPrevio}` : ''} a ${formulario.cursoSeleccionado}). No se bloquea, pero debe indicar el motivo y solicitar el certificado de promoción.`, tipo: 'salto'});
      }
    } else {
      const basePrevio = cursoPrevio.replace(/\s*[A-Z]\s*$/i, '').trim().toLowerCase();
      const baseDestino = formulario.cursoSeleccionado.replace(/\s*[A-Z]\s*$/i, '').trim().toLowerCase();
      
      if (basePrevio === baseDestino) {
        alertas.push({texto: `🔄 Repitencia: El estudiante se mantiene en el nivel '${cursoPrevio}'.`, tipo: 'alerta'});
      } else {
        alertas.push({texto: `Transición de nivel: de '${cursoPrevio}' a '${formulario.cursoSeleccionado}'.`, tipo: 'info'});
      }
    }

    setTipoTransicion(tipo);
    setAlertasTransicion(alertas);
  }, [formulario.cursoSeleccionado, formulario.cod_tipo_ensenanza, formulario.cod_grado, formulario.anio_escolar, cursoPrevio, anioPrevio, codigoPrevio, estudiante, evaluacionSae]);

  return {
    navigate, cargando, error, rutBusqueda, setRutBusqueda, estudiante, setEstudiante,
    sugerencias, mostrarSugerencias, setMostrarSugerencias, huboPrecarga, setHuboPrecarga,
    tipoTransicion, motivoSalto, setMotivoSalto, alertasTransicion, setAlertasTransicion, alertasOferta, sobrecupoBloqueado, ocupacionOferta, cursoNoConfirmado, datosFaltantes, setDatosFaltantes,
    modalFaltantes, setModalFaltantes, esPerfilColegio, matriculaExitosa, setMatriculaExitosa,
    formFaltantes, setFormFaltantes, handleFaltantesChange, colegioProcedencia, esTraslado, guardandoFaltantes,
    establecimientosDb, formulario, checkCertNotas, setCheckCertNotas, checkCertRetiro, setCheckCertRetiro,
    idEstablecimientoPrevio, codigosDisponibles, cursosDisponibles, 
    archivoResolucion, setArchivoResolucion, 
    archivoTraslado, setArchivoTraslado,
    pasoActual, irSiguientePaso, irPasoAnterior,
    seleccionarCurso, handleEscribirBuscador, seleccionarEstudiante, guardarDatosFaltantes, copiarDomicilio, handleChange, generarComprobantePDF, handleSubmit, setCursoPrevio, setCodigoPrevio, setIdEstablecimientoPrevio,
    esColegioEMTP, cuposOcupados, limiteCupos, capacidadDeOferta, estudianteCompleto,
    modalSalidaAbierto, confirmarSalida, cancelarSalida,
    // Estados de antigüedad y barrera
    fichaConfirmada, setFichaConfirmada, estadoActualizacion, mensajeAntiguedad, fechaUltimaActualizacion,
    cargandoPreseleccion, sinApoderado, idEstablecimientoActual,
    // Búsqueda ágil y directa (Separación Local vs Global)
    busquedaGlobal, setBusquedaGlobal, toggleBusquedaGlobal,
    buscarEstudianteDirecto, buscandoSugerencias, buscandoDirecto,
    // Asistente unificado: situación, estudiante nuevo y respaldos
    situacion, sinResultados, modoEstudianteNuevo, registrarComoNuevo, alCrearseEstudiante, reiniciarBusqueda,
    esMigrante, setEsMigrante, idEstudianteCreado, archivoPromocion, setArchivoPromocion,
    subidas, reintentarSubida, idMatriculaCreada, invitacionFirma, setPasoActual,
    aniosDisponibles,
    modalAnioAbierto, setModalAnioAbierto, anioSiguiente, anioActualForm, cambiarAAnioSiguiente,
    // SAE (lista de resultados de admision)
    rutSae, evaluacionSae, cargandoSae, refrescarSae, bloqueoSae, precargaSae,
    textosDeclaracion, requiereDeclaracion, declaracionOpcion, setDeclaracionOpcion, declaracionMotivo, setDeclaracionMotivo,
    declaracionAceptada, setDeclaracionAceptada, declaracionCompleta,
    tipoRespaldo, cambiarTipoRespaldo, archivoRespaldo, setArchivoRespaldo, respaldoNoAplica,
    noPresento, setNoPresento, motivoPendiente, setMotivoPendiente, respaldoCompleto,
  };
};
