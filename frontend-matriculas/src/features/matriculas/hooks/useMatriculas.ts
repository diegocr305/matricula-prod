import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useOutletContext } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { validarListaArchivos } from '../../../utils/fileValidation';
import { useToast } from '../../../components/Toast';
import { obtenerRangoCurso, esRegresion } from '../../../utils/gradeHierarchy';
import { puedeEscribir, esSlep, puedeGestionarUsuariosSlep } from '../../../config/roles';
import { cursosParaFiltro, sinDuplicados, claveCurso } from '../../../utils/cursosFiltro';
import { ocupacionDesdeApi, resolverOcupacion, type OcupacionOferta } from '../../../utils/ocupacionCurso';

export interface Matricula {
  id_matricula: number;
  numero_correlativo: number;
  estudiante_nombre: string;
  estudiante_rut: string;
  apoderado_nombre: string;
  apoderado_rut: string;
  nivel_ensenanza: string;
  curso: string;
  fecha_matricula: string;
  estado: string;
  anio_escolar: number;
  tipo_ensenanza: string;
  rbd: string;
  cod_tipo_ensenanza: number | null; 
  es_excedente?: boolean;
  numero_resolucion_excedente?: string | null;
  fecha_resolucion_excedente?: string | null;
  ruta_documento_resolucion?: string | null;
  motivo_cambio_curso?: string | null;
  estado_renovacion?: string | null;
  estado_firma?: string | null;
  metodo_firma?: string | null;
  motivo_anulacion?: string | null;
  anulada_en?: string | null;
  anulacion_solicitada?: boolean;
  tiene_escaneo_firma_manual?: boolean;
  firma_manual_en?: string | null;
  correo_estado_enviado_en?: string | null;
  invitacion_firma_enviada_en?: string | null;
  resolucion_pendiente?: boolean;
  suplente_rut?: string | null;
  suplente_nombre?: string | null;
  ruta_documento_traslado?: string | null;
  motivo_retiro?: string | null;
  fecha_retiro?: string | null;
  observaciones?: string | null;
  detalle_retiro_encuesta?: string | null;
}

export interface PaginatedResponse {
  items: Matricula[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export const useMatriculas = () => {
  const { toast } = useToast();
  const context = useOutletContext<{ 
    colegioSeleccionado: string; 
    setColegioSeleccionado?: (col: string) => void;
    establecimientos?: any[];
    esPerfilGlobal?: boolean;
  }>() || { colegioSeleccionado: '' };

  const colegioSeleccionado = context.colegioSeleccionado || '';
  const setColegioSeleccionado = context.setColegioSeleccionado;
  const establecimientos = context.establecimientos || [];

  // --- LÓGICA DE ROLES ---
  const usuarioString = localStorage.getItem('usuario');
  const usuario = usuarioString ? JSON.parse(usuarioString) : null;
  const puedeEditar = puedeEscribir(usuario?.rol);
  const esAdminOSlep = esSlep(usuario?.rol);
  const esPerfilGlobal = context.esPerfilGlobal ?? esAdminOSlep;
  const puedeCargarSIGE = puedeGestionarUsuariosSlep(usuario?.rol); // solo TI: Admisión SLEP no carga el histórico SIGE

  const [motivoCambio, setMotivoCambio] = useState('');
  // Corregir error de registro: lista cursos de OTROS niveles y permite subir o bajar de nivel, con advertencia y motivo obligatorio.
  const [corregirNivel, setCorregirNivel] = useState(false);

  // --- ESTADO DE PAGINACIÓN Y DATOS ---
  const [matriculas, setMatriculas] = useState<Matricula[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const PAGE_SIZE = 50;

  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  // --- FILTROS (se envían al servidor) ---
  const [busqueda, setBusqueda] = useState('');
  const anioActual = new Date().getFullYear();
  const [filtroAnio, setFiltroAnio] = useState(String(anioActual));
  const anioInicializadoRef = useRef(false);
  const colegioPrevioRef = useRef<string | null>(null);

  // Reiniciar indicador cuando cambia el establecimiento seleccionado
  useEffect(() => {
    if (colegioSeleccionado !== colegioPrevioRef.current) {
      colegioPrevioRef.current = colegioSeleccionado;
      anioInicializadoRef.current = false;
    }
  }, [colegioSeleccionado]);

  const [filtroCodigo, setFiltroCodigo] = useState('');
  const [filtroCurso, setFiltroCurso] = useState('');
  const [filtroEstado, setFiltroEstado] = useState('');
  const [ordenFolio, setOrdenFolio] = useState<'asc' | 'desc' | null>('asc');
  const [ordenEstado, setOrdenEstado] = useState<'asc' | 'desc' | null>(null);

  // Debounce ref para búsqueda
  const busquedaDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [busquedaDebounced, setBusquedaDebounced] = useState('');

  useEffect(() => {
    if (busquedaDebounceRef.current) clearTimeout(busquedaDebounceRef.current);
    busquedaDebounceRef.current = setTimeout(() => {
      setBusquedaDebounced(busqueda);
      setPage(1); // Reset a página 1 al buscar
    }, 400);
    return () => {
      if (busquedaDebounceRef.current) clearTimeout(busquedaDebounceRef.current);
    };
  }, [busqueda]);

  // Reset página cuando cambian filtros
  useEffect(() => { setPage(1); }, [filtroAnio, filtroCodigo, filtroCurso, filtroEstado, colegioSeleccionado]);
  useEffect(() => { setFiltroCurso(''); }, [filtroCodigo, filtroAnio]);

  // --- CARGA PRINCIPAL CON PAGINACIÓN ---
  const cargarMatriculas = useCallback(() => {
    if (!colegioSeleccionado) {
      setMatriculas([]);
      setTotal(0);
      setTotalPages(1);
      setCargando(false);
      return;
    }

    setCargando(true);
    const token = localStorage.getItem('token');

    const params = new URLSearchParams();
    params.set('establecimiento_id', colegioSeleccionado);
    params.set('page', String(page));
    params.set('page_size', String(PAGE_SIZE));
    if (filtroAnio) params.set('anio', filtroAnio);
    if (filtroCodigo) params.set('codigo', filtroCodigo);
    if (filtroCurso) params.set('curso', filtroCurso);
    if (filtroEstado) params.set('estado', filtroEstado);
    if (busquedaDebounced) params.set('busqueda', busquedaDebounced);

    const url = `${API_BASE_URL}/matriculas?${params.toString()}`;

    fetch(url, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      }
    })
      .then((res) => {
        if (!res.ok) throw new Error('Error al conectar con la API');
        return res.json();
      })
      .then((datos: PaginatedResponse) => {
        setMatriculas(datos.items);
        setTotal(datos.total);
        setTotalPages(datos.total_pages);
        setCargando(false);
      })
      .catch((err) => {
        setError(err.message);
        setCargando(false);
      });
  }, [colegioSeleccionado, page, filtroAnio, filtroCodigo, filtroCurso, filtroEstado, busquedaDebounced]);

  useEffect(() => {
    cargarMatriculas();
  }, [cargarMatriculas]);

  // --- DATOS REALES DE CUPOS POR CURSO (desde endpoint especializado) ---
  const [cuposPorCurso, setCuposPorCurso] = useState<Record<string, number>>({});
  const [rbdEstablecimiento, setRbdEstablecimiento] = useState<string>('');

  const anioObjetivo = useMemo(() => {
    if (filtroAnio) return parseInt(filtroAnio);
    return anioActual;
  }, [filtroAnio, anioActual]);

  const cargarConteoCursos = useCallback(() => {
    if (!colegioSeleccionado) {
      setCuposPorCurso({});
      return;
    }
    const token = localStorage.getItem('token');
    const anio = anioObjetivo;
    const url = `${API_BASE_URL}/matriculas/conteo-cursos?establecimiento_id=${colegioSeleccionado}&anio=${anio}`;

    fetch(url, {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then((data) => {
        setCuposPorCurso(data.conteo || {});
        if (data.rbd) setRbdEstablecimiento(String(data.rbd));
      })
      .catch(() => setCuposPorCurso({}));
  }, [colegioSeleccionado, anioObjetivo]);

  useEffect(() => {
    cargarConteoCursos();
  }, [cargarConteoCursos]);
  // --- Filtros Matriculados / Faltan por renovar / Pendientes de firma (steering 30) ---
  const [conteosEstado, setConteosEstado] = useState<{ matriculados: number; faltan_por_renovar: number; pendientes_firma: number } | null>(null);
  useEffect(() => {
    if (!colegioSeleccionado) { setConteosEstado(null); return; }
    const token = localStorage.getItem('token');
    const params = new URLSearchParams({ establecimiento_id: String(colegioSeleccionado), anio: String(anioObjetivo) });
    if (filtroCurso) params.set('curso', filtroCurso);
    fetch(`${API_BASE_URL}/matriculas/conteo-estados?${params.toString()}`, { headers: { 'Authorization': `Bearer ${token}` } })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then(setConteosEstado)
      .catch(() => setConteosEstado(null));
  }, [colegioSeleccionado, anioObjetivo, filtroCurso, matriculas]);
  const [descargandoPendientes, setDescargandoPendientes] = useState(false);
  const descargarPendientes = async () => {
    if (!colegioSeleccionado) return;
    setDescargandoPendientes(true);
    try {
      const token = localStorage.getItem('token');
      const params = new URLSearchParams({ establecimiento_id: String(colegioSeleccionado), anio: String(anioObjetivo) });
      if (filtroCurso) params.set('curso', filtroCurso);
      const respuesta = await fetch(`${API_BASE_URL}/matriculas/pendientes-excel?${params.toString()}`, { headers: { 'Authorization': `Bearer ${token}` } });
      if (!respuesta.ok) {
        const detalle = await respuesta.json().catch(() => null);
        throw new Error(typeof detalle?.detail === 'string' ? detalle.detail : 'No se pudo generar el listado.');
      }
      const urlBlob = window.URL.createObjectURL(await respuesta.blob());
      const link = document.createElement('a');
      link.href = urlBlob;
      link.download = `Pendientes_matricula_${anioObjetivo}.xlsx`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(urlBlob);
    } catch (err: any) {
      toast.error('No se pudo descargar el listado de pendientes: ' + err.message);
    } finally {
      setDescargandoPendientes(false);
    }
  };
  // --- OPCIONES DE FILTRO DESDE EL SERVIDOR (Años, Planes de Estudio, Cursos) ---
  const [opcionesFiltro, setOpcionesFiltro] = useState<{
    anios: number[];
    cursos: string[];
    planes: { codigo: number; descripcion: string }[];
    cursos_por_plan: Record<string, string[]>;
    cursos_por_anio?: Record<string, string[]>;
    anios_con_datos?: number[];
    anio_defecto?: number | null;
    cursos_por_anio_plan?: Record<string, string[]>;
  }>({
    anios: [],
    cursos: [],
    planes: [],
    cursos_por_plan: {},
  });

  const cargarOpcionesFiltro = useCallback(() => {
    if (!colegioSeleccionado) {
      setOpcionesFiltro({ anios: [], cursos: [], planes: [], cursos_por_plan: {} });
      return;
    }
    const token = localStorage.getItem('token');
    const url = `${API_BASE_URL}/matriculas/opciones-filtro?establecimiento_id=${colegioSeleccionado}`;

    fetch(url, {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then((data) => {
        // Normalizar: garantizar que los campos usados con .map sean siempre arrays,
        // aunque el backend devuelva null/objeto/campo ausente.
        const normalizado = {
          anios: Array.isArray(data?.anios) ? data.anios : [],
          anios_con_datos: Array.isArray(data?.anios_con_datos) ? data.anios_con_datos : undefined,
          anio_defecto: typeof data?.anio_defecto === 'number' ? data.anio_defecto : null,
          cursos: Array.isArray(data?.cursos) ? data.cursos : [],
          planes: Array.isArray(data?.planes) ? data.planes : [],
          cursos_por_plan: (data?.cursos_por_plan && typeof data.cursos_por_plan === 'object')
            ? data.cursos_por_plan
            : {},
          cursos_por_anio: (data?.cursos_por_anio && typeof data.cursos_por_anio === 'object') ? data.cursos_por_anio : undefined,
          cursos_por_anio_plan: (data?.cursos_por_anio_plan && typeof data.cursos_por_anio_plan === 'object') ? data.cursos_por_anio_plan : undefined,
        };
        setOpcionesFiltro(normalizado);
        if (normalizado.anios.length > 0) {
          // Período siguiente abierto: arranca en ese año (2027) aunque no tenga matrículas aún;
          // si no, el último año con datos. Solo una vez: no pisa la elección del usuario.
          const ultimoAnioRegistrado = String(normalizado.anio_defecto ?? normalizado.anios_con_datos?.[0] ?? normalizado.anios[0]);
          if (!anioInicializadoRef.current) {
            setFiltroAnio(ultimoAnioRegistrado);
            anioInicializadoRef.current = true;
          }
        }
      })
      .catch((err) => {
        console.error("Error al cargar opciones de filtro:", err);
      });
  }, [colegioSeleccionado]);

  useEffect(() => {
    cargarOpcionesFiltro();
  }, [cargarOpcionesFiltro]);

  // Lista completa de todos los años disponibles para el colegio seleccionado
  const aniosUnicos = useMemo(() => {
    if (Array.isArray(opcionesFiltro.anios) && opcionesFiltro.anios.length > 0) {
      return opcionesFiltro.anios;
    }
    const base = Array.isArray(matriculas) ? matriculas : [];
    const anios = base.map(m => m.anio_escolar).filter(Boolean);
    return Array.from(new Set(anios)).sort((a, b) => b - a);
  }, [opcionesFiltro.anios, matriculas]);

  // Códigos de planes de estudio disponibles para el colegio
  const codigosUnicos = useMemo(() => {
    if (Array.isArray(opcionesFiltro.planes) && opcionesFiltro.planes.length > 0) {
      return opcionesFiltro.planes.map(p => p.codigo);
    }
    const base = Array.isArray(matriculas) ? matriculas : [];
    const codigos = base.map(m => m.cod_tipo_ensenanza).filter(cod => cod !== null);
    return Array.from(new Set(codigos)).sort();
  }, [opcionesFiltro.planes, matriculas]);

  // Cursos del año y del tipo de enseñanza elegidos, sin duplicados por mayúsculas/tildes/espacios
  const cursosUnicos = useMemo(() => {
    const lista = cursosParaFiltro(opcionesFiltro, filtroAnio, filtroCodigo);
    if (lista.length > 0 || filtroAnio || filtroCodigo) return lista;
    const base = Array.isArray(matriculas) ? matriculas : [];
    return sinDuplicados(base.map(m => m.curso).filter(Boolean) as string[]);
  }, [opcionesFiltro, filtroAnio, filtroCodigo, matriculas]);

  const [cursoActual, setCursoActual] = useState('');
  // --- ESTRUCTURA COLEGIO (para modal cambio de curso) ---
  const estructuraColegio = useMemo(() => {
    const estructura: Record<string, { nombrePlan: string, cursos: Set<string> }> = {};
    if (opcionesFiltro.planes && opcionesFiltro.planes.length > 0) {
      // Destinos: cursos de la estructura confirmada (incluye los vacios) y los que ya tienen matriculas,
      // del MISMO grado que el curso actual del alumno (otras letras; en media, cualquier plan HC/TP del grado).
      // Sin curso actual (modal cerrado) o con grado no comparable (rango 0) no se acota por grado.
      const rangoActual = cursoActual && !corregirNivel ? obtenerRangoCurso(cursoActual) : 0;
      const claveActual = claveCurso(cursoActual);
      opcionesFiltro.planes.forEach(p => {
        const codStr = String(p.codigo);
        let cursosList = cursosParaFiltro(opcionesFiltro, anioObjetivo, codStr);
        if (cursoActual) {
          cursosList = cursosList.filter(c => claveCurso(c) !== claveActual
            && (rangoActual === 0 || obtenerRangoCurso(c) === rangoActual));
          if (cursosList.length === 0) return;
        }
        estructura[codStr] = {
          nombrePlan: p.descripcion,
          cursos: new Set(cursosList)
        };
      });
      return estructura;
    }
    matriculas.forEach(mat => {
      if (mat.estado === 'Activa' && mat.cod_tipo_ensenanza) {
        const codStr = mat.cod_tipo_ensenanza.toString();
        if (!estructura[codStr]) {
          estructura[codStr] = { nombrePlan: mat.tipo_ensenanza, cursos: new Set() };
        }
        if (mat.curso) {
          estructura[codStr].cursos.add(mat.curso);
        }
      }
    });
    return estructura;
  }, [opcionesFiltro, matriculas, anioObjetivo, cursoActual]);

  // --- MATRICULADOS EN CURSO DESTINO Y MODALES ---
  const [modalCursoAbierto, setModalCursoAbierto] = useState(false);
  const [procesandoCurso, setProcesandoCurso] = useState(false);
  const [planDestino, setPlanDestino] = useState<string>('');
  const [cursoDestino, setCursoDestino] = useState<string>('');
  const [capacidadCursoDestino, setCapacidadCursoDestino] = useState<number>(45);
  const [cargandoCapacidadDestino, setCargandoCapacidadDestino] = useState<boolean>(false);
  const [estudiantesCursoDestino, setEstudiantesCursoDestino] = useState<Array<{ id_matricula: number; numero_correlativo: number; nombre_completo: string; run: string }>>([]);
  const [cargandoEstudiantesDestino, setCargandoEstudiantesDestino] = useState<boolean>(false);

  // Matriculados por curso, unidos por clave (las variantes de texto de un mismo curso suman; un curso vacio da 0).
  const conteoCurso = useCallback((curso: string): number => {
    const k = claveCurso(curso);
    return Object.entries(cuposPorCurso).reduce((s, [c, n]) => (claveCurso(c) === k ? s + Number(n || 0) : s), 0);
  }, [cuposPorCurso]);

  const matriculadosCursoDestino = useMemo(() => {
    if (!cursoDestino) return 0;
    return conteoCurso(cursoDestino);
  }, [conteoCurso, cursoDestino]);

  // --- ESTADO DE MODALES Y ACCIONES ---
  const [modalAbierto, setModalAbierto] = useState(false);
  const [idSeleccionado, setIdSeleccionado] = useState<number | null>(null);
  const matriculaSeleccionada = useMemo(() => {
    return matriculas.find(m => m.id_matricula === idSeleccionado) || null;
  }, [matriculas, idSeleccionado]);
  const [fechaRetiro, setFechaRetiro] = useState('');
  const [procesandoRetiro, setProcesandoRetiro] = useState(false);
  const [subiendoArchivo, setSubiendoArchivo] = useState(false);

  const [enviarDirectorRetiro, setEnviarDirectorRetiro] = useState(false);
  const [correoDirectorRetiro, setCorreoDirectorRetiro] = useState('');
  const [enviarApoderadoRetiro, setEnviarApoderadoRetiro] = useState(true); 
  const [correoApoderadoRetiro, setCorreoApoderadoRetiro] = useState('');
  const [descargarLocalRetiro, setDescargarLocalRetiro] = useState(false);

  const [enviarDirectorCurso, setEnviarDirectorCurso] = useState(false);
  const [correoDirectorCurso, setCorreoDirectorCurso] = useState('');
  const [enviarApoderadoCurso, setEnviarApoderadoCurso] = useState(true);
  const [correoApoderadoCurso, setCorreoApoderadoCurso] = useState('');
  const [descargarLocalCurso, setDescargarLocalCurso] = useState(false);
  const [descargandoExcel, setDescargandoExcel] = useState(false);

  const [advertenciaNivel, setAdvertenciaNivel] = useState<string | null>(null);
  const [codigoActual, setCodigoActual] = useState<number | null>(null);

  const [modalEmisionAbierto, setModalEmisionAbierto] = useState(false);
  const [datosEmision, setDatosEmision] = useState<{
    id: number;
    nombre: string;
    rut?: string;
    tipo: 'MATRICULA' | 'RETIRO' | 'CAMBIO_CURSO';
  } | null>(null);

  // --- HELPERS ---
  const formatearNivelExcel = (cursoStr: string) => {
    if (!cursoStr) return "";
    const texto = cursoStr.toUpperCase();
    const numero = texto.match(/\d+/)?.[0] || "";
    if (texto.includes('MEDIO') || texto.includes('MEDIA')) return `${numero}MEDIO`;
    if (texto.includes('BÁSICO') || texto.includes('BASICO')) return `${numero}BASICO`;
    if (texto.includes('KINDER') || texto.includes('KÍNDER')) {
      return texto.includes('PRE') ? 'PREKINDER' : 'KINDER';
    }
    return texto.replace(/[^A-Z0-9]/g, '');
  };

  // --- CAPACIDAD DE SALA ---
  const [capacidadSala, setCapacidadSala] = useState<number>(45);

  useEffect(() => {
    const obtenerCapacidad = async () => {
      if (!colegioSeleccionado || !filtroAnio || !filtroCurso || matriculas.length === 0) {
        setCapacidadSala(45);
        return;
      }
      const rbdReal = matriculas[0].rbd;
      const nivelExcel = formatearNivelExcel(filtroCurso);
      const token = localStorage.getItem('token');
      try {
        const url = `${API_BASE_URL}/establecimientos/capacidad-sala?rbd=${rbdReal}&anio_escolar=${filtroAnio}&nivel=${nivelExcel}`;
        const res = await fetch(url, { headers: { 'Authorization': `Bearer ${token}` } });
        if (res.ok) {
          const data = await res.json();
          setCapacidadSala(data.capacidad_maxima);
        } else {
          setCapacidadSala(45);
        }
      } catch (e) {
        setCapacidadSala(45);
      }
    };
    obtenerCapacidad();
  }, [colegioSeleccionado, filtroAnio, filtroCurso, matriculas]);

  // Ocupación según la Oferta educativa registrada por el Director/a (fuente de la capacidad del curso/año).
  // Cuenta con la misma definición de steering 23: matriculados (activos) y en proceso (pre-matrículas).
  const [ocupacionOferta, setOcupacionOferta] = useState<OcupacionOferta | null>(null);
  useEffect(() => {
    if (!colegioSeleccionado || !filtroAnio || !filtroCurso) {
      setOcupacionOferta(null);
      return;
    }
    let vigente = true;
    const params = new URLSearchParams({ anio: filtroAnio, curso: filtroCurso, establecimiento_id: String(colegioSeleccionado) });
    fetch(`${API_BASE_URL}/oferta/curso-destino?${params.toString()}`, {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
      .then(res => (res.ok ? res.json() : null))
      .then(data => { if (vigente) setOcupacionOferta(data ? ocupacionDesdeApi(data) : null); })
      .catch(() => { if (vigente) setOcupacionOferta(null); });
    return () => { vigente = false; };
  }, [colegioSeleccionado, filtroAnio, filtroCurso]);
  useEffect(() => {
    const obtenerCapacidadDestino = async () => {
      if (!modalCursoAbierto || !cursoDestino) {
        setCapacidadCursoDestino(45);
        return;
      }
      const rbdReal = rbdEstablecimiento || matriculaSeleccionada?.rbd || matriculas[0]?.rbd;
      if (!rbdReal) return;
      const nivelExcel = formatearNivelExcel(cursoDestino);
      const token = localStorage.getItem('token');
      setCargandoCapacidadDestino(true);
      try {
        const url = `${API_BASE_URL}/establecimientos/capacidad-sala?rbd=${rbdReal}&anio_escolar=${anioObjetivo}&nivel=${nivelExcel}`;
        const res = await fetch(url, { headers: { 'Authorization': `Bearer ${token}` } });
        if (res.ok) {
          const data = await res.json();
          setCapacidadCursoDestino(data.capacidad_maxima || 45);
        } else {
          setCapacidadCursoDestino(45);
        }
      } catch (e) {
        setCapacidadCursoDestino(45);
      } finally {
        setCargandoCapacidadDestino(false);
      }
    };
    obtenerCapacidadDestino();
  }, [modalCursoAbierto, cursoDestino, rbdEstablecimiento, matriculaSeleccionada, matriculas, anioObjetivo]);

  // Cargar estudiantes actualmente matriculados en la sala de destino
  useEffect(() => {
    if (!modalCursoAbierto || !cursoDestino || !colegioSeleccionado) {
      setEstudiantesCursoDestino([]);
      return;
    }
    const token = localStorage.getItem('token');
    setCargandoEstudiantesDestino(true);
    const url = `${API_BASE_URL}/matriculas/estudiantes-curso?establecimiento_id=${colegioSeleccionado}&anio=${anioObjetivo}&curso=${encodeURIComponent(cursoDestino)}`;
    fetch(url, { headers: { 'Authorization': `Bearer ${token}` } })
      .then(res => res.ok ? res.json() : [])
      .then((data) => {
        setEstudiantesCursoDestino(Array.isArray(data) ? data : []);
      })
      .catch(() => setEstudiantesCursoDestino([]))
      .finally(() => setCargandoEstudiantesDestino(false));
  }, [modalCursoAbierto, cursoDestino, colegioSeleccionado, anioObjetivo]);

  const esMismoCurso = Boolean(
    cursoDestino && cursoActual && cursoDestino.trim().toLowerCase() === cursoActual.trim().toLowerCase()
  );

  const cursoDestinoLleno = Boolean(cursoDestino && !esMismoCurso && matriculadosCursoDestino >= capacidadCursoDestino);

  // --- CUPOS VISIBLES (conteo real desde la base de datos) ---
  const mostrarCupos = filtroAnio !== '' && filtroCodigo !== '' && filtroCurso !== '';
  const cuposOcupados = useMemo(() => {
    if (!mostrarCupos) return 0;
    if (filtroCurso && typeof cuposPorCurso[filtroCurso] === 'number') {
      return cuposPorCurso[filtroCurso];
    }
    return matriculas.filter(m => m.estado === 'Activa').length;
  }, [cuposPorCurso, filtroCurso, matriculas, mostrarCupos]);

  // Ocupación mostrada en la grilla: capacidad de la Oferta educativa (si el Director/a la registró) o valor referencial.
  const ocupacionSala = useMemo(
    () => resolverOcupacion(ocupacionOferta, capacidadSala, cuposOcupados),
    [ocupacionOferta, capacidadSala, cuposOcupados],
  );
  // --- matriculasProcesadas: ordenar los resultados de la página actual ---
  const matriculasProcesadas = useMemo(() => {
    const resultado = [...matriculas];
    resultado.sort((a, b) => {
      if (ordenFolio) {
        if (a.curso !== b.curso) {
          return (a.curso || '').localeCompare(b.curso || '');
        }
        return ordenFolio === 'asc'
          ? a.numero_correlativo - b.numero_correlativo
          : b.numero_correlativo - a.numero_correlativo;
      }
      if (ordenEstado) {
        return ordenEstado === 'asc'
          ? a.estado.localeCompare(b.estado)
          : b.estado.localeCompare(a.estado);
      }
      return 0;
    });
    return resultado;
  }, [matriculas, ordenFolio, ordenEstado]);

  // --- CARGA MASIVA SIGE ---
  const manejarSubidaCSV = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const archivos = e.target.files;
    if (!archivos || archivos.length === 0) return;

    // Validar límite máximo de 5 MB por archivo
    const validacion = validarListaArchivos(archivos);
    if (!validacion.valido) {
      toast.warning(validacion.mensaje || 'Uno o más archivos seleccionados superan el tamaño máximo permitido (5 MB).');
      e.target.value = '';
      return;
    }

    setSubiendoArchivo(true);
    const formData = new FormData();
    Array.from(archivos).forEach((archivo) => {
      formData.append("archivos", archivo);
    });

    const token = localStorage.getItem('token');

    try {
      const respuesta = await fetch(`${API_BASE_URL}/matriculas/carga-masiva`, {
        method: "POST",
        headers: { 'Authorization': `Bearer ${token}` },
        body: formData,
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.detail || "Error al subir los archivos");
      toast.success(datos.mensaje || 'Carga masiva procesada exitosamente.');
      cargarMatriculas();
      cargarConteoCursos();
      cargarOpcionesFiltro();
    } catch (error: any) {
      toast.error("Error: " + error.message);
    } finally {
      setSubiendoArchivo(false);
      e.target.value = '';
    }
  };

  // --- MODAL EMISIÓN ---
  const abrirModalEmision = (idMatricula: number, tipo: 'MATRICULA' | 'RETIRO' | 'CAMBIO_CURSO') => {
    const matricula = matriculas.find(m => m.id_matricula === idMatricula);
    if (matricula) {
      setDatosEmision({
        id: matricula.id_matricula,
        nombre: matricula.estudiante_nombre,
        rut: matricula.estudiante_rut,
        tipo: tipo
      });
      setModalEmisionAbierto(true);
    }
  };

  // --- RETIRO ---
  const iniciarRetiro = (id: number) => {
    setIdSeleccionado(id);
    setFechaRetiro('');
    setModalAbierto(true);
  };

  const confirmarRetiro = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!idSeleccionado) return;

    const destinatarios: string[] = [];
    if (enviarDirectorRetiro && correoDirectorRetiro.trim()) destinatarios.push(correoDirectorRetiro.trim());
    if (enviarApoderadoRetiro && correoApoderadoRetiro.trim()) destinatarios.push(correoApoderadoRetiro.trim());

    if (destinatarios.length === 0) {
      toast.warning('Por cumplimiento normativo, debe indicar al menos un correo de destino (Director o Apoderado) para enviar el comprobante de retiro.');
      return;
    }

    setProcesandoRetiro(true);
    const token = localStorage.getItem('token');

    try {
      const respuesta = await fetch(`${API_BASE_URL}/matriculas/${idSeleccionado}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({
          estado: 'Retirado',
          fecha_retiro: fechaRetiro,
          motivo_retiro: '',
          observaciones: '',
          id_usuario_ejecutor: 1,
          correo_destino: enviarApoderadoRetiro ? correoApoderadoRetiro.trim() : null
        }),
      });

      if (!respuesta.ok) throw new Error('Error al procesar la baja en el sistema');

      if (descargarLocalRetiro) {
        window.open(`${API_BASE_URL}/matriculas/${idSeleccionado}/certificado?tipo=RETIRO&token=${token || ''}`, '_blank');
      }

      setModalAbierto(false);
      cargarMatriculas();
      cargarConteoCursos();
      toast.success('Retiro procesado y comprobante enviado con éxito.');

    } catch (err: any) {
      toast.error('Error al procesar retiro: ' + err.message);
    } finally {
      setProcesandoRetiro(false);
    }
  };

  // --- CAMBIO DE CURSO ---
  const iniciarCambioCurso = (id: number, curso_actual: string, codigo_actual: number | null) => {
    setIdSeleccionado(id);
    setCursoActual(curso_actual);
    setCodigoActual(codigo_actual);
    setPlanDestino('');
    setCursoDestino('');
    setCapacidadCursoDestino(45);
    setMotivoCambio('');
    setCorregirNivel(false);
    setAdvertenciaNivel(null);
    setModalCursoAbierto(true);
  };

  const confirmarCambioCurso = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!idSeleccionado || !planDestino || !cursoDestino) return;

    if (esMismoCurso) {
      toast.warning(`El estudiante ya pertenece al curso '${cursoDestino}'. Por favor seleccione un curso de destino diferente.`);
      return;
    }

    const rankActual = obtenerRangoCurso(cursoActual);
    const rankDest = obtenerRangoCurso(cursoDestino);
    if (corregirNivel && rankDest !== rankActual && (motivoCambio || '').trim().length < 10) {
      toast.warning('Para corregir el nivel indique el motivo (mínimo 10 caracteres).');
      return;
    }
    if (!corregirNivel && esRegresion(rankDest, rankActual)) {
      toast.error(`NO ESTÁ PERMITIDO: No se puede trasladar al estudiante a un curso inferior (${cursoDestino}) al que ya cursa actualmente (${cursoActual}).`);
      return;
    }

    if (cursoDestinoLleno) {
      toast.error(`NO ES POSIBLE EL TRASLADO: El curso '${cursoDestino}' ha alcanzado su capacidad máxima permitida (${matriculadosCursoDestino}/${capacidadCursoDestino} cupos ocupados). Seleccione una sala con vacantes disponibles.`);
      return;
    }

    if (advertenciaNivel) {
      const seguro = window.confirm(`⚠️ ADVERTENCIA DE SEGURIDAD:\n\n${advertenciaNivel}\n\n¿Está completamente seguro de que desea confirmar este cambio de nivel?`);
      if (!seguro) return;
    }

    setProcesandoCurso(true);
    const token = localStorage.getItem('token');

    try {
      // Cambio de curso DIRECTO: el establecimiento es testigo de fe. Se aplica al
      // instante; el motivo es opcional (respaldo). No se envía correo al apoderado.
      const respuesta = await fetch(`${API_BASE_URL}/matriculas/${idSeleccionado}/curso`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({
          cod_tipo_ensenanza: parseInt(planDestino),
          nuevo_curso: cursoDestino,
          motivo_cambio_curso: (motivoCambio || '').trim() || null,
          corregir_nivel: corregirNivel
        }),
      });

      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.detail || 'Error al cambiar de curso');

      setModalCursoAbierto(false);
      cargarMatriculas();
      cargarConteoCursos();
      toast.success(datos.mensaje || 'Cambio de curso aplicado con éxito.');

    } catch (err: any) {
      toast.error('Error al cambiar de curso: ' + err.message);
    } finally {
      setProcesandoCurso(false);
    }
  };

  // --- ADVERTENCIA DE NIVEL ---
  useEffect(() => {
    const advertencias: string[] = [];

    if (planDestino && codigoActual && planDestino !== codigoActual.toString()) {
      advertencias.push(`• Cambio de CÓDIGO DE ENSEÑANZA (de Cod. ${codigoActual} a Cod. ${planDestino}).`);
    }

    if (cursoDestino && cursoActual) {
      const rankActual = obtenerRangoCurso(cursoActual);
      const rankDestino = obtenerRangoCurso(cursoDestino);

      if (corregirNivel && rankDestino !== rankActual) {
        advertencias.push(`• CORRECCIÓN DE NIVEL: el estudiante pasará de '${cursoActual}' a '${cursoDestino}'. Úselo solo para corregir un error de registro; el folio cambia y se conserva la firma.`);
      } else if (esRegresion(rankDestino, rankActual)) {
        advertencias.push(`• BLOQUEO NORMATIVO: No está permitido trasladar al estudiante a un curso inferior (de '${cursoActual}' a '${cursoDestino}').`);
      } else {
        const numActualMatch = cursoActual.match(/\d+/);
        const numDestinoMatch = cursoDestino.match(/\d+/);

        if (numActualMatch && numDestinoMatch) {
          const numActual = parseInt(numActualMatch[0]);
          const numDestino = parseInt(numDestinoMatch[0]);

          if (numDestino > numActual + 1) {
            advertencias.push(`• Está saltando múltiples grados hacia ADELANTE (de ${numActual} a ${numDestino}).`);
          } else if (numDestino === numActual + 1) {
            advertencias.push(`• Está adelantando al alumno al grado SIGUIENTE (de ${numActual} a ${numDestino}). Normalmente los traslados a mitad de año son en el mismo grado.`);
          }
        } else {
          const baseActual = cursoActual.replace(/\s*[A-Z]\s*$/i, '').trim().toLowerCase();
          const baseDestino = cursoDestino.replace(/\s*[A-Z]\s*$/i, '').trim().toLowerCase();
          if (baseActual !== baseDestino) {
            advertencias.push(`• Está cambiando el nivel del curso de '${cursoActual}' a '${cursoDestino}'.`);
          }
        }
      }
    }

    if (advertencias.length > 0) {
      setAdvertenciaNivel(advertencias.join('\n'));
    } else {
      setAdvertenciaNivel(null);
    }
  }, [cursoDestino, cursoActual, planDestino, codigoActual, corregirNivel]);

  // --- EXPORTAR EXCEL ---
  const exportarAExcel = async () => {
    if (!colegioSeleccionado) return;
    setDescargandoExcel(true);

    try {
      const token = localStorage.getItem('token');
      let url = `${API_BASE_URL}/matriculas/exportar-excel?establecimiento_id=${colegioSeleccionado}`;
      if (filtroAnio) url += `&anio=${filtroAnio}`;
      if (filtroCodigo) url += `&codigo_plan=${filtroCodigo}`;
      if (filtroCurso) url += `&curso=${encodeURIComponent(filtroCurso)}`;

      const respuesta = await fetch(url, {
        method: 'GET',
        headers: { 'Authorization': `Bearer ${token}` }
      });

      if (!respuesta.ok) throw new Error('Error al generar el archivo Excel.');

      const blob = await respuesta.blob();
      const urlBlob = window.URL.createObjectURL(blob);
      const linkDescarga = document.createElement('a');
      linkDescarga.href = urlBlob;
      linkDescarga.download = `Registro_Matriculas_${colegioSeleccionado}.xlsx`;
      document.body.appendChild(linkDescarga);
      linkDescarga.click();
      linkDescarga.remove();
      window.URL.revokeObjectURL(urlBlob);

    } catch (err: any) {
      toast.error("Hubo un error al descargar el Excel: " + err.message);
    } finally {
      setDescargandoExcel(false);
    }
  };

  const [modalExcelAbierto, setModalExcelAbierto] = useState(false);

  return {
    colegioSeleccionado, setColegioSeleccionado, establecimientos, esPerfilGlobal,
    puedeEditar, puedeCargarSIGE, esAdminOSlep, anioActual,
    cargando, error, subiendoArchivo,
    busqueda, setBusqueda,
    filtroAnio, setFiltroAnio,
    filtroCodigo, setFiltroCodigo,
    filtroCurso, setFiltroCurso,
    filtroEstado, setFiltroEstado,
    conteosEstado, descargandoPendientes, descargarPendientes,
    ordenEstado, setOrdenEstado,
    modalCursoAbierto, setModalCursoAbierto,
    procesandoCurso,
    planDestino, setPlanDestino,
    cursoDestino, setCursoDestino,
    modalAbierto, setModalAbierto,
    fechaRetiro, setFechaRetiro,
    procesandoRetiro,
    enviarApoderadoRetiro, setEnviarApoderadoRetiro,
    correoApoderadoRetiro, setCorreoApoderadoRetiro,
    descargarLocalRetiro, setDescargarLocalRetiro,
    enviarApoderadoCurso, setEnviarApoderadoCurso,
    correoApoderadoCurso, setCorreoApoderadoCurso,
    descargarLocalCurso, setDescargarLocalCurso,
    motivoCambio, setMotivoCambio, corregirNivel, setCorregirNivel,
    advertenciaNivel,
    modalEmisionAbierto, setModalEmisionAbierto,
    datosEmision,
    matriculaSeleccionada,
    cargarMatriculas, aniosUnicos, codigosUnicos, cursosUnicos, estructuraColegio, matriculasProcesadas,
    manejarSubidaCSV, abrirModalEmision, iniciarRetiro, confirmarRetiro, iniciarCambioCurso, confirmarCambioCurso,
    mostrarCupos, cuposOcupados, descargandoExcel, exportarAExcel, capacidadSala, ocupacionSala,
    capacidadCursoDestino, cargandoCapacidadDestino, matriculadosCursoDestino, cursoDestinoLleno, cuposPorCurso, conteoCurso,
    cursoActual, estudiantesCursoDestino, cargandoEstudiantesDestino, esMismoCurso, rbdEstablecimiento,
    modalExcelAbierto, setModalExcelAbierto,
    // Paginación
    page, setPage, totalPages, total,
  };
};
