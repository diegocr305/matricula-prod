import AyudaTermino from '../../components/AyudaTermino';
import InputTelefono from '../../components/InputTelefono';
import { useEffect, useRef, useState } from 'react';
import { useParams, useLocation, useNavigate, Link } from 'react-router-dom';
import { UserCheck, Home, HeartPulse, Loader2, AlertTriangle, ChevronLeft, Copy, Users, Search } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { ModalExito } from './components/ModalExito';
import Stepper from '../../components/Stepper';
import SelectParentesco from '../../components/SelectParentesco';
import SelectComuna from '../../components/SelectComuna';
import { formatearRun, mensajeRun } from '../../utils/rut';
import AvisoRestriccionesEstudiante from '../restricciones/AvisoRestriccionesEstudiante';
import { normalizarTelefono, validarTelefono } from '../../utils/telefono';
import { correoPersonalEsObligatorio, validarCorreoPersonal } from '../../config/reglasEstudiante';
import SeccionFichaEde from '../../components/SeccionFichaEde';
import BannerSae from '../sae/BannerSae';
import { useEvaluacionSae, estaBloqueadoSae } from '../sae/hooks/useSae';
import { rolActual, puedeMatricularSobreCapacidad } from '../../config/roles';
import ContadorOcupacionCurso from '../../components/ContadorOcupacionCurso';
import { useOcupacionCurso } from '../../components/hooks/useOcupacionCurso';
import { sinVacantesHoy, TOLERANCIA_SOBRECUPO } from '../../utils/ocupacionCurso';
import { type FichaEde, fichaEdeDesdeApi, fichaEdeParaEnviar, validarFichaEde } from '../../config/catalogosEde';
import { useEstructuraCursos } from '../proceso-anual/hooks/useEstructuraCursos';
import { useAdultosSinApoderado, TEXTO_ESTUDIANTE_ADULTO, TEXTO_FIRMA_ESTUDIANTE_ADULTO } from '../../config/adultosSinApoderado';

// Pantalla de "Confirmar Renovación" (Opcion A del piloto):
// El apoderado viene presencialmente, el funcionario ACTUALIZA sus datos y los del
// estudiante (obligatorio, para georreferenciar), la ficha medica (opcional), y al
// confirmar la matricula 2027 pre-creada pasa a "Pendiente firma" y se muestra el QR
// para que el apoderado firme en SIMPLE con Clave Unica.

interface DomicilioForm {
  calle: string;
  numero: string;
  sector: string;
  comuna: string;
}

interface ApoderadoForm extends DomicilioForm {
  rut: string;
  nombres: string;
  apellido_paterno: string;
  apellido_materno: string;
  telefono: string;
  telefono_fijo?: string;
  correo: string;
  relacion: string;
}

interface SaludForm {
  sistema_salud: string;
  letra_fonasa: string;
  cesfam: string;
  centro_emergencia: string;
  alergias: string;
  diagnostico_medico: string;
  medico_tratante: string;
  medicamento: string;
  nee: string;
  nee_tipo: string;
}

const domicilioVacio: DomicilioForm = { calle: '', numero: '', sector: '', comuna: '' };
const apoderadoVacio: ApoderadoForm = {
  ...domicilioVacio, rut: '', nombres: '', apellido_paterno: '', apellido_materno: '',
  telefono: '', correo: '', relacion: 'Madre',
};
const saludVacia: SaludForm = {
  sistema_salud: 'FONASA', letra_fonasa: 'A', cesfam: '', centro_emergencia: '',
  alergias: '', diagnostico_medico: 'No', medico_tratante: '', medicamento: '',
  nee: 'No', nee_tipo: 'No aplica',
};

export default function ConfirmarRenovacion() {
  const { idMatricula } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const stateNav = (location.state || {}) as { rut?: string; curso?: string; anio?: number | string; idEstablecimiento?: number | string };

  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [nombreEstudiante, setNombreEstudiante] = useState('');
  const [rutEstudiante, setRutEstudiante] = useState(stateNav.rut || '');
  const [curso] = useState(stateNav.curso || '');
  // Códigos reales de la matrícula (tipo, grado, letra): «Kinder A» y «2° nivel de Transición (Kinder) A» son el mismo curso.
  const [codigoCurso, setCodigoCurso] = useState<{ tipo: number | null; grado: number | null; letra: string | null } | null>(null);
  const [anio, setAnio] = useState<number | string>(stateNav.anio || '');
  const estructuraCursos = useEstructuraCursos(stateNav.idEstablecimiento, anio);
  // Educación de adultos (RBD configurados en el servidor): el apoderado es opcional y firma el propio estudiante.
  const { esSinApoderadoId } = useAdultosSinApoderado();
  const sinApoderado = esSinApoderadoId(stateNav.idEstablecimiento);

  const [domEstudiante, setDomEstudiante] = useState<DomicilioForm>(domicilioVacio);
  const [correoPersonal, setCorreoPersonal] = useState('');
  const [apoderado, setApoderado] = useState<ApoderadoForm>(apoderadoVacio);
  const [suplente, setSuplente] = useState<ApoderadoForm>({ ...apoderadoVacio, relacion: '' });
  const [tieneSuplente, setTieneSuplente] = useState(false);
  // Búsqueda de apoderado por RUT: 'bloqueado' = persona registrada (sus nombres no se modifican desde aquí).
  type RolApod = 'titular' | 'suplente';
  type EstadoBusqueda = { buscando: boolean; bloqueado: boolean; rutBuscado: string; aviso: string | null };
  const busquedaVacia: EstadoBusqueda = { buscando: false, bloqueado: false, rutBuscado: '', aviso: null };
  const [busqTitular, setBusqTitular] = useState<EstadoBusqueda>(busquedaVacia);
  const [busqSuplente, setBusqSuplente] = useState<EstadoBusqueda>(busquedaVacia);
  const [rutTocado, setRutTocado] = useState({ titular: false, suplente: false });
  const [intentoEnvio, setIntentoEnvio] = useState(false);
  // RUT tal como vino de la base: un valor histórico idéntico no se rechaza (el servidor tampoco).
  const rutOriginal = useRef({ titular: '', suplente: '' });
  const [salud, setSalud] = useState<SaludForm>(saludVacia);
  const [fichaEde, setFichaEde] = useState<FichaEde>(fichaEdeDesdeApi(null));
  const [actualizarSalud, setActualizarSalud] = useState(false);

  const [modalQR, setModalQR] = useState(false);
  const [invitacion, setInvitacion] = useState<{ estado: string; destinos?: string[] } | null>(null);
  const [datosQR, setDatosQR] = useState<{ rut: string; anio: string | number }>({ rut: '', anio: '' });

  // Alumno/a repitente: el curso del año se elige entre las letras del MISMO grado y tipo que cursó el año anterior.
  const [repitente, setRepitente] = useState(false);
  const [letraRepite, setLetraRepite] = useState('');
  const [opcionesRep, setOpcionesRep] = useState<{
    disponible: boolean; origen?: string; letra_origen?: string; mensaje?: string | null; cursos: { letra: string; curso_etiqueta: string }[];
  } | null>(null);
  const [cargandoRep, setCargandoRep] = useState(false);
  // Cambiar curso: otro curso del MISMO grado (en media, de cualquier tipo HC o TP; en básica, el mismo tipo). Excluyente con repitente.
  const [cambiarLetra, setCambiarLetra] = useState(false);
  const [letraCambio, setLetraCambio] = useState('');
  const [opcionesCL, setOpcionesCL] = useState<{
    disponible: boolean; mensaje?: string | null; tipo_actual_nombre?: string;
    cursos: { letra: string; curso_etiqueta: string; cod_tipo_ensenanza: number; tipo_nombre: string; cambia_tipo: boolean }[];
  } | null>(null);
  const [cargandoCL, setCargandoCL] = useState(false);
  // Modal al elegir un curso distinto del asignado por defecto (cambio de curso o repitente con otra letra).
  const [modalLetra, setModalLetra] = useState<{ tipo: 'cambio' | 'repitente'; letra: string; nuevo: string; asignado: string; planNuevo?: string; planActual?: string } | null>(null);
  // La opción elegida se identifica con tipo|letra (en media la misma letra puede existir en HC y en TP).
  const cursoCL = (clave: string) => opcionesCL?.cursos.find((c) => `${c.cod_tipo_ensenanza}|${c.letra}` === clave);
  // Contador del curso en que quedará la matrícula (steering 23). Bloquea solo si el destino es OTRO curso (cambio de curso o repitente)
  // y los matriculados reales ya llegaron a los cupos; confirmar la pre-matrícula en su mismo curso nunca se bloquea (ya está contada).
  const selCL = cambiarLetra && letraCambio ? cursoCL(letraCambio) : undefined;
  const selRep = repitente && letraRepite ? opcionesRep?.cursos.find((c) => c.letra === letraRepite) : undefined;
  const cursoDestino = selRep?.curso_etiqueta || selCL?.curso_etiqueta || curso;
  const destinoDistinto = Boolean(selRep || (selCL && (selCL.cod_tipo_ensenanza !== codigoCurso?.tipo || selCL.letra !== (codigoCurso?.letra || ''))));
  const usaCodigos = !selRep && Boolean(codigoCurso && codigoCurso.tipo != null && codigoCurso.grado != null);
  const { ocupacion: ocupacionDestino, avisos: avisosDestino } = useOcupacionCurso({
    anio, idEstablecimiento: stateNav.idEstablecimiento, curso: cursoDestino,
    tipo: usaCodigos ? (selCL ? selCL.cod_tipo_ensenanza : codigoCurso!.tipo) : null,
    grado: usaCodigos ? codigoCurso!.grado : null,
    letra: usaCodigos ? (selCL ? selCL.letra : codigoCurso!.letra) : null,
  });
  const bloqueoCupos = destinoDistinto && !puedeMatricularSobreCapacidad(rolActual()) && sinVacantesHoy(ocupacionDestino, TOLERANCIA_SOBRECUPO);

  // Evaluacion SAE al abrir: si el alumno se va o no figura, no se puede confirmar sin excepcion autorizada.
  const { evaluacion: evaluacionSae, cargando: cargandoSae, refrescar: refrescarSae } = useEvaluacionSae({
    rut: rutEstudiante || stateNav.rut || '', anio, idEstablecimiento: stateNav.idEstablecimiento,
    // Solo con cambio de curso: aviso de edad (nunca bloquea) segun el curso destino; sin validarNivel.
    codTipo: selCL && codigoCurso?.grado != null ? selCL.cod_tipo_ensenanza : undefined,
    codGrado: selCL && codigoCurso?.grado != null ? codigoCurso.grado : undefined,
  });
  const bloqueoSae = estaBloqueadoSae(evaluacionSae);

  const token = localStorage.getItem('token');
  const authHeaders = { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` };

  // Al marcar «Alumno/a repitente» se piden los cursos del grado de origen; por defecto, la misma letra de origen.
  useEffect(() => {
    if (!repitente || !idMatricula) return;
    let vivo = true;
    setCargandoRep(true);
    (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/matriculas/${idMatricula}/opciones-repitente`, { headers: authHeaders });
        const data = await res.json().catch(() => ({}));
        if (!vivo) return;
        if (!res.ok) { setOpcionesRep({ disponible: false, cursos: [], mensaje: data.detail || 'No se pudieron cargar los cursos.' }); return; }
        setOpcionesRep(data);
        const porDefecto = (data.cursos || []).find((c: any) => c.letra === data.letra_origen) || (data.cursos || [])[0];
        setLetraRepite(porDefecto ? porDefecto.letra : '');
      } catch {
        if (vivo) setOpcionesRep({ disponible: false, cursos: [], mensaje: 'Error al conectar con el servidor.' });
      } finally {
        if (vivo) setCargandoRep(false);
      }
    })();
    return () => { vivo = false; };
  }, [repitente, idMatricula]); // eslint-disable-line react-hooks/exhaustive-deps

  // Al marcar «Cambiar letra» se piden las otras letras del mismo tipo y grado de la pre-matrícula.
  useEffect(() => {
    if (!cambiarLetra || !idMatricula) return;
    let vivo = true;
    setCargandoCL(true);
    (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/matriculas/${idMatricula}/opciones-cambio-letra`, { headers: authHeaders });
        const data = await res.json().catch(() => ({}));
        if (!vivo) return;
        if (!res.ok) { setOpcionesCL({ disponible: false, cursos: [], mensaje: data.detail || 'No se pudieron cargar los cursos.' }); return; }
        setOpcionesCL(data);
      } catch {
        if (vivo) setOpcionesCL({ disponible: false, cursos: [], mensaje: 'Error al conectar con el servidor.' });
      } finally {
        if (vivo) setCargandoCL(false);
      }
    })();
    return () => { vivo = false; };
  }, [cambiarLetra, idMatricula]); // eslint-disable-line react-hooks/exhaustive-deps

  // Carga la ficha del estudiante para prellenar.
  useEffect(() => {
    const rut = stateNav.rut;
    if (!rut) {
      setError('No se recibió el RUT del estudiante. Vuelva a la grilla e intente de nuevo.');
      setCargando(false);
      return;
    }
    (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(rut)}`, { headers: authHeaders });
        if (!res.ok) throw new Error('No se pudo cargar la ficha del estudiante.');
        const data = await res.json();
        const p = data.personal || {};
        const a = data.apoderado || {};
        const s = data.salud;
        setFichaEde(fichaEdeDesdeApi(data.ficha_ede));
        const filaCurso = (Array.isArray(data.historial) ? data.historial : []).find((h: any) =>
          String(h.anio_escolar ?? h.anio ?? '') === String(stateNav.anio ?? '') && h.curso === stateNav.curso
          && (stateNav.idEstablecimiento == null || stateNav.idEstablecimiento === ''
            || String(h.id_establecimiento ?? '') === String(stateNav.idEstablecimiento)));
        if (filaCurso) setCodigoCurso({ tipo: filaCurso.cod_tipo_ensenanza ?? null, grado: filaCurso.cod_grado ?? null, letra: filaCurso.letra_curso ?? null });

        setNombreEstudiante(`${p.nombres || ''} ${p.apellidos || ''}`.trim());
        setRutEstudiante(p.run || rut);
        setDomEstudiante({
          calle: p.calle || '', numero: p.numero || '', sector: p.sector || '', comuna: p.comuna || '',
        });
        setCorreoPersonal(p.correo_personal || '');
        rutOriginal.current.titular = a.rut_raw || a.rut || '';
        setApoderado({
          rut: a.rut_raw || a.rut || '',
          nombres: a.nombres || '',
          apellido_paterno: a.apellido_paterno || '',
          apellido_materno: a.apellido_materno || '',
          telefono: normalizarTelefono(a.telefono_raw || (a.telefono !== '-' ? a.telefono : '') || ''),
          telefono_fijo: normalizarTelefono(a.telefono_fijo || ''),
          correo: a.correo_raw || (a.correo !== '-' ? a.correo : '') || '',
          relacion: a.relacion || 'Madre',
          calle: a.calle || '', numero: a.numero || '', sector: a.sector || '', comuna: a.comuna || '',
        });
        const sup = data.apoderado_suplente;
        if (sup && (sup.rut || sup.nombres)) {
          setTieneSuplente(true);
          rutOriginal.current.suplente = (sup.rut && sup.rut !== 'Sin registrar') ? sup.rut : '';
          setSuplente({
            rut: (sup.rut && sup.rut !== 'Sin registrar') ? sup.rut : '',
            nombres: sup.nombres || '',
            apellido_paterno: sup.apellido_paterno || '',
            apellido_materno: sup.apellido_materno || '',
            telefono: normalizarTelefono((sup.telefono && sup.telefono !== '-') ? sup.telefono : ''),
            correo: (sup.correo && sup.correo !== '-') ? sup.correo : '',
            relacion: sup.relacion || '',
            calle: sup.calle || '', numero: sup.numero || '', sector: sup.sector || '', comuna: sup.comuna || '',
          });
        }
        if (s) {
          setSalud({
            sistema_salud: s.sistema_salud || 'FONASA',
            letra_fonasa: s.letra_fonasa || 'A',
            cesfam: s.cesfam || '',
            centro_emergencia: s.centro_emergencia || '',
            alergias: s.alergias || '',
            diagnostico_medico: s.diagnostico_medico || 'No',
            medico_tratante: s.medico_tratante || '',
            medicamento: s.medicamento || '',
            nee: s.nee || 'No',
            nee_tipo: s.nee_tipo || 'No aplica',
          });
        }
      } catch (e: any) {
        setError(e.message || 'Error cargando la ficha.');
      } finally {
        setCargando(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const sinPuntuacion = (v: string) => v.replace(/[^0-9kK]/g, '').toUpperCase();
  /** Mensaje de error del RUT del apoderado ('' si es válido, vacío o idéntico al histórico ya guardado). */
  const errorRut = (rol: RolApod): string => {
    const valor = rol === 'titular' ? apoderado.rut : suplente.rut;
    if (valor.trim() && sinPuntuacion(valor) === sinPuntuacion(rutOriginal.current[rol])) return '';
    return mensajeRun(valor, rol === 'titular' ? 'RUT del apoderado titular' : 'RUT del apoderado suplente');
  };
  const mostrarErrorRut = (rol: RolApod) => (rutTocado[rol] || intentoEnvio) ? errorRut(rol) : '';

  const cambiarRut = (rol: RolApod, valor: string) => {
    const set = rol === 'titular' ? setApoderado : setSuplente;
    const busq = rol === 'titular' ? busqTitular : busqSuplente;
    const setBusq = rol === 'titular' ? setBusqTitular : setBusqSuplente;
    // Si el RUT cambia después de buscar, se desbloquea y se limpian los datos de esa persona.
    if (busq.bloqueado && sinPuntuacion(valor) !== sinPuntuacion(busq.rutBuscado)) {
      set((prev) => ({ ...prev, rut: valor, nombres: '', apellido_paterno: '', apellido_materno: '' }));
      setBusq(busquedaVacia);
      return;
    }
    set((prev) => ({ ...prev, rut: valor }));
    if (busq.aviso) setBusq({ ...busq, aviso: null });
  };

  const salirRut = (rol: RolApod) => {
    setRutTocado((t) => ({ ...t, [rol]: true }));
    const set = rol === 'titular' ? setApoderado : setSuplente;
    set((prev) => (prev.rut.trim() ? { ...prev, rut: formatearRun(prev.rut) } : prev));
  };

  const buscarApoderado = async (rol: RolApod) => {
    const rutBuscar = (rol === 'titular' ? apoderado.rut : suplente.rut).trim();
    const setBusq = rol === 'titular' ? setBusqTitular : setBusqSuplente;
    const set = rol === 'titular' ? setApoderado : setSuplente;
    if (!rutBuscar) { setBusq({ ...busquedaVacia, aviso: 'Ingrese un RUT para buscar.' }); return; }
    const err = mensajeRun(rutBuscar, 'RUT');
    if (err) { setRutTocado((t) => ({ ...t, [rol]: true })); setBusq({ ...busquedaVacia, aviso: err }); return; }
    setBusq({ ...busquedaVacia, buscando: true });
    try {
      const res = await fetch(`${API_BASE_URL}/estudiante/apoderado/buscar/${encodeURIComponent(rutBuscar)}`, { headers: authHeaders });
      if (!res.ok) { setBusq({ ...busquedaVacia, aviso: 'No se pudo verificar el apoderado.' }); return; }
      const d = await res.json();
      if (!d.existe) {
        setBusq({ ...busquedaVacia, aviso: 'No registrado, complete los datos.' });
        return;
      }
      set((prev) => ({
        ...prev,
        nombres: d.nombres_apoderado || '',
        apellido_paterno: d.apellido_paterno_apoderado || '',
        apellido_materno: d.apellido_materno_apoderado || '',
        telefono: normalizarTelefono(d.telefono_apoderado || '') || prev.telefono,
        ...(rol === 'titular' ? { telefono_fijo: normalizarTelefono(d.telefono_fijo || '') || prev.telefono_fijo } : {}),
        correo: d.correo_apoderado || d.correo || prev.correo,
      }));
      setBusq({ buscando: false, bloqueado: true, rutBuscado: rutBuscar, aviso: 'Apoderado encontrado y datos precargados.' });
    } catch {
      setBusq({ ...busquedaVacia, aviso: 'Error al conectar con el servidor.' });
    }
  };

  // Validacion: domicilio estudiante y apoderado (obligatorios para georreferenciar y firmar).
  const validar = (): string | null => {
    if (!domEstudiante.calle.trim() || !domEstudiante.numero.trim() || !domEstudiante.comuna.trim()) {
      return 'Complete el domicilio del estudiante: calle, número y comuna son obligatorios.';
    }
    if (repitente && (!opcionesRep?.disponible || !letraRepite)) {
      return opcionesRep?.mensaje || 'No hay un curso del mismo grado para que el alumno repita. Desmarque «Alumno/a repitente» o pida agregar el curso.';
    }
    if (cambiarLetra && !letraCambio) {
      return 'Elija la letra a la que pasa el estudiante o desmarque «Cambiar letra».';
    }
    const errCorreo = validarCorreoPersonal(correoPersonal, curso);
    if (errCorreo) return errCorreo;
    const exigeApoderado = !sinApoderado || !!apoderado.rut.trim();
    if (exigeApoderado) {
    if (!apoderado.rut.trim()) return 'Ingrese el RUT del apoderado.';
    const errRutTit = errorRut('titular');
    if (errRutTit) return errRutTit;
    if (!apoderado.nombres.trim() || !apoderado.apellido_paterno.trim()) {
      return 'Complete nombres y apellido paterno del apoderado.';
    }
    if (!apoderado.telefono.trim()) return 'Ingrese el teléfono del apoderado.';
    const errTelTit = validarTelefono(apoderado.telefono, 'movil');
    if (errTelTit) return `Teléfono del apoderado: ${errTelTit}`;
    if (apoderado.telefono_fijo && validarTelefono(apoderado.telefono_fijo, 'fijo')) {
      return `Teléfono fijo del apoderado: ${validarTelefono(apoderado.telefono_fijo, 'fijo')}`;
    }
    if (!apoderado.correo.trim()) return 'Ingrese el correo del apoderado.';
    if (!apoderado.calle.trim() || !apoderado.numero.trim() || !apoderado.comuna.trim()) {
      return 'Complete el domicilio del apoderado: calle, número y comuna son obligatorios.';
    }
    }
    const errEde = validarFichaEde(fichaEde);
    if (errEde) return errEde;
    if (tieneSuplente) {
      if (!suplente.rut.trim()) return 'Ingrese el RUT del apoderado suplente (o desmarque "Registrar suplente").';
      const errRutSup = errorRut('suplente');
      if (errRutSup) return errRutSup;
      if (suplente.telefono.trim()) {
        const errTelSup = validarTelefono(suplente.telefono, 'movil');
        if (errTelSup) return `Teléfono del suplente: ${errTelSup}`;
      }
      if (!suplente.nombres.trim() || !suplente.apellido_paterno.trim()) {
        return 'Complete nombres y apellido paterno del apoderado suplente.';
      }
    }
    return null;
  };

  const handleConfirmar = async () => {
    if (bloqueoCupos) {
      setError(`El curso '${cursoDestino}' no tiene vacantes (${ocupacionDestino?.matriculados} matriculados de ${ocupacionDestino?.cupos} cupos). Debe realizarlo el Director/a del establecimiento.`);
      return;
    }
    if (bloqueoSae) {
      setError(evaluacionSae?.mensaje || 'El SAE no permite confirmar esta renovación.');
      return;
    }
    setIntentoEnvio(true);
    const errValidacion = validar();
    if (errValidacion) { setError(errValidacion); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    setError(null);
    setGuardando(true);
    try {
      // 1) Guardar datos de estudiante + apoderado (+ ficha médica si se marcó).
      const body: Record<string, unknown> = {
        // Domicilio estudiante (desglosado)
        calle: domEstudiante.calle, numero: domEstudiante.numero,
        sector: domEstudiante.sector, comuna: domEstudiante.comuna,
        // Correo personal del estudiante
        correo_personal: correoPersonal.trim(),
        // Apoderado titular
        rut_apoderado: apoderado.rut,
        nombres_apoderado: apoderado.nombres,
        apellido_paterno_apoderado: apoderado.apellido_paterno,
        apellido_materno_apoderado: apoderado.apellido_materno,
        telefono_apoderado: apoderado.telefono,
        telefono_fijo_apoderado: apoderado.telefono_fijo ?? '',
        correo_apoderado: apoderado.correo,
        relacion_apoderado: apoderado.relacion,
        calle_apoderado: apoderado.calle, numero_apoderado: apoderado.numero,
        sector_apoderado: apoderado.sector, comuna_apoderado: apoderado.comuna,
        // Antecedentes Circular 0030 / EDE
        ficha_ede: fichaEdeParaEnviar(fichaEde),
      };
      if (tieneSuplente) {
        body.tiene_suplente = true;
        body.rut_suplente = suplente.rut;
        body.nombres_suplente = suplente.nombres;
        body.apellido_paterno_suplente = suplente.apellido_paterno;
        body.apellido_materno_suplente = suplente.apellido_materno;
        body.telefono_suplente = suplente.telefono;
        body.correo_suplente = suplente.correo;
        body.relacion_suplente = suplente.relacion;
        body.calle_suplente = suplente.calle;
        body.numero_suplente = suplente.numero;
        body.sector_suplente = suplente.sector;
        body.comuna_suplente = suplente.comuna;
      }
      if (actualizarSalud) {
        body.actualizar_salud = true;
        Object.assign(body, salud);
      }
      const resGuardar = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(rutEstudiante)}`, {
        method: 'PUT', headers: authHeaders, body: JSON.stringify(body),
      });
      if (!resGuardar.ok) {
        const err = await resGuardar.json().catch(() => ({}));
        throw new Error(err.detail || 'No se pudieron guardar los datos.');
      }

      // 2) Confirmar la renovación -> pasa a 'Pendiente firma'.
      const resConf = await fetch(`${API_BASE_URL}/matriculas/${idMatricula}/confirmar-renovacion`, {
        method: 'PUT', headers: authHeaders,
        body: JSON.stringify(repitente ? { repitente: true, letra: letraRepite } : cambiarLetra && letraCambio ? { repitente: false, cambio_letra: true, letra_nueva: cursoCL(letraCambio)?.letra, cod_tipo_ensenanza: cursoCL(letraCambio)?.cod_tipo_ensenanza } : { repitente: false }),
      });
      if (!resConf.ok) {
        const err = await resConf.json().catch(() => ({}));
        throw new Error(err.detail || 'No se pudo confirmar la renovación.');
      }
      const conf = await resConf.json();
      setInvitacion(conf.invitacion_firma || null);
      setDatosQR({ rut: conf.rut_alumno || rutEstudiante, anio: conf.anio_escolar || anio });
      setAnio(conf.anio_escolar || anio);
      setModalQR(true);
    } catch (e: any) {
      setError(e.message || 'Error al confirmar la renovación.');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } finally {
      setGuardando(false);
    }
  };

  const inputCls = 'w-full border border-gray-300 rounded-lg p-2 text-sm outline-none focus:ring-2 focus:ring-blue-500';
  const labelCls = 'block text-xs font-bold text-gray-600 mb-1';

  // Progreso visual del stepper: avanza según se completan las secciones obligatorias.
  const domicilioOk = !!(domEstudiante.calle.trim() && domEstudiante.numero.trim() && domEstudiante.comuna.trim());
  const apoderadoOk = sinApoderado || !!(
    apoderado.rut.trim() && apoderado.nombres.trim() && apoderado.apellido_paterno.trim() &&
    apoderado.telefono.trim() && apoderado.correo.trim() &&
    apoderado.calle.trim() && apoderado.numero.trim() && apoderado.comuna.trim()
  );
  // 1 = domicilio pendiente, 2 = apoderado pendiente, 3 = listo para firmar.
  const pasoRenovacion = !domicilioOk ? 1 : !apoderadoOk ? 2 : 3;

  if (cargando) {
    return (
      <div className="flex items-center justify-center py-20 text-gray-500">
        <Loader2 className="animate-spin mr-2" /> Cargando ficha del estudiante...
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-12">
      <button onClick={() => navigate('/matriculas')} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
        <ChevronLeft size={16} /> Volver a Admisión Escolar
      </button>

      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
        <h1 className="text-2xl font-black text-gray-900 inline-flex items-center gap-2">Confirmar Renovación de Matrícula <AyudaTermino termino="confirmar_renovacion" /> <AyudaTermino termino="pendiente_firma" /></h1>
        <p className="text-sm text-gray-500 mt-1">
          Actualice los datos con el apoderado presente. Al confirmar, se enviará a firma con Clave Única.
        </p>
        <div className="mt-4 flex flex-wrap gap-3 text-sm">
          <span className="px-3 py-1 bg-gray-100 rounded-lg"><strong>Estudiante:</strong> {nombreEstudiante || '—'}</span>
          <span className="px-3 py-1 bg-gray-100 rounded-lg"><strong>RUT:</strong> {rutEstudiante}</span>
          {curso && <span className="px-3 py-1 bg-blue-50 text-blue-800 rounded-lg"><strong>Curso {anio}:</strong> {(repitente && letraRepite && opcionesRep?.cursos.find((c) => c.letra === letraRepite)?.curso_etiqueta) || (cambiarLetra && letraCambio && cursoCL(letraCambio)?.curso_etiqueta) || curso}</span>}
        </div>

        {curso && (
          <div className="mt-3 flex flex-col gap-2">
            <ContadorOcupacionCurso ocupacion={ocupacionDestino} curso={cursoDestino} />
            {selCL && evaluacionSae?.aviso_edad && (
              <p className="border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900" data-testid="aviso-edad">{evaluacionSae.aviso_edad.mensaje}</p>
            )}
            {bloqueoCupos && (
              <p role="alert" className="border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-800" data-testid="aviso-sin-vacantes">
                Ese curso no tiene vacantes: el cambio o la repitencia hacia él debe realizarla el Director/a del establecimiento.
              </p>
            )}
            {!bloqueoCupos && avisosDestino.filter((a) => a.codigo === 'por_confirmar').map((a) => (
              <p key={a.codigo} className="border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900">{a.texto} Este aviso no impide confirmar.</p>
            ))}
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm" data-testid="bloque-repitente">
          <label className="flex items-center gap-2 cursor-pointer font-bold text-gray-700">
            <input type="checkbox" checked={repitente} data-testid="check-repitente"
              disabled={cambiarLetra}
              onChange={(e) => { setRepitente(e.target.checked); if (!e.target.checked) { setOpcionesRep(null); setLetraRepite(''); } }} />
            Alumno/a repitente
          </label>
          {repitente && cargandoRep && <span className="text-gray-500 inline-flex items-center gap-1"><Loader2 size={14} className="animate-spin" /> Buscando cursos…</span>}
          {repitente && !cargandoRep && opcionesRep?.disponible && (
            <label className="flex items-center gap-2">
              <span className="text-xs font-bold text-gray-600">Repite en ({opcionesRep.origen}):</span>
              <select value={letraRepite} onChange={(e) => {
                const nueva = e.target.value;
                if (nueva === opcionesRep.letra_origen) { setLetraRepite(nueva); return; }
                setModalLetra({ tipo: 'repitente', letra: nueva, nuevo: opcionesRep.cursos.find((c) => c.letra === nueva)?.curso_etiqueta || nueva, asignado: opcionesRep.origen || '' });
              }} className="border border-gray-300 rounded-lg p-2 text-sm" data-testid="select-curso-repitente">
                {opcionesRep.cursos.map((c) => <option key={c.letra} value={c.letra}>{c.curso_etiqueta}</option>)}
              </select>
            </label>
          )}
          <span className="text-gray-300">|</span>
          <label className="flex items-center gap-2 cursor-pointer font-bold text-gray-700">
            <input type="checkbox" checked={cambiarLetra} data-testid="check-cambiar-letra" disabled={repitente}
              onChange={(e) => { setCambiarLetra(e.target.checked); if (!e.target.checked) { setOpcionesCL(null); setLetraCambio(''); } }} />
            Cambiar curso (otra letra del mismo nivel)
          </label>
          {cambiarLetra && cargandoCL && <span className="text-gray-500 inline-flex items-center gap-1"><Loader2 size={14} className="animate-spin" /> Buscando cursos…</span>}
          {cambiarLetra && !cargandoCL && opcionesCL?.disponible && (
            <label className="flex items-center gap-2">
              <span className="text-xs font-bold text-gray-600">Pasa a (en lugar de {curso}):</span>
              <select value={letraCambio} data-testid="select-cambio-letra" className="border border-gray-300 rounded-lg p-2 text-sm"
                onChange={(e) => {
                  const nueva = e.target.value;
                  if (!nueva) { setLetraCambio(''); return; }
                  const sel = cursoCL(nueva);
                  setModalLetra({ tipo: 'cambio', letra: nueva, nuevo: sel?.curso_etiqueta || nueva, asignado: curso,
                    ...(sel?.cambia_tipo ? { planNuevo: sel.tipo_nombre, planActual: opcionesCL?.tipo_actual_nombre || '' } : {}) });
                }}>
                <option value="">Seleccione…</option>
                {opcionesCL.cursos.map((c) => (
                  <option key={c.cod_tipo_ensenanza + '|' + c.letra} value={c.cod_tipo_ensenanza + '|' + c.letra}>
                    {c.curso_etiqueta}{c.cambia_tipo ? ' (' + c.tipo_nombre + ')' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {cambiarLetra && !cargandoCL && opcionesCL && !opcionesCL.disponible && (
          <p role="alert" className="mt-2 border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900" data-testid="aviso-sin-otras-letras">
            {opcionesCL.mensaje || 'No hay otros cursos de este nivel en la estructura; el Director/a puede agregarlo en Proceso de matrícula > Cursos y cupos.'}{' '}
            <Link to="/proceso-anual?paso=cursos" className="underline font-bold">Ir a Cursos y cupos</Link>
          </p>
        )}
        {letraCambio && cursoCL(letraCambio) && (
          <p className="mt-2 text-xs text-gray-500">El estudiante quedará en {cursoCL(letraCambio)?.curso_etiqueta} (curso asignado por defecto: {curso}).</p>
        )}
        {repitente && !cargandoRep && opcionesRep && !opcionesRep.disponible && (
          <p role="alert" className="mt-2 border border-red-300 bg-red-50 p-3 text-sm font-medium text-red-800" data-testid="aviso-sin-curso-repitente">
            {opcionesRep.mensaje || 'No hay un curso del mismo grado disponible. No se puede confirmar como repitente.'}
          </p>
        )}
        {repitente && opcionesRep?.disponible && (
          <p className="mt-2 text-xs text-gray-500">El alumno repite el mismo grado que cursó el año anterior. Al desmarcar vuelve al curso propuesto ({curso}).</p>
        )}

        {!repitente && !letraCambio && estructuraCursos.noConfirmado(curso, codigoCurso) && (
          <p role="status" className="mt-4 border border-yellow-300 bg-yellow-50 p-3 text-sm font-medium text-yellow-900" data-testid="aviso-curso-no-confirmado">
            Este curso no está en la estructura de cursos confirmada por el Director/a para el año. Pida que lo confirme antes de continuar.
          </p>
        )}
        <div className="mt-4">
          <BannerSae
            evaluacion={evaluacionSae} cargando={cargandoSae} rut={rutEstudiante || stateNav.rut || ''} anio={anio}
            idEstablecimiento={stateNav.idEstablecimiento} nombreAlumno={nombreEstudiante || undefined}
            rol={rolActual()} onCambio={refrescarSae}
          />
        </div>

        <div className="mt-4">
          <AvisoRestriccionesEstudiante rut={rutEstudiante || stateNav.rut} contexto="Verifique que el apoderado titular o suplente que firma no sea una de estas personas." rutsIngresados={[apoderado.rut, suplente.rut]} />
        </div>
        <div className="mt-6 pt-5 border-t border-gray-100">
          <Stepper
            pasoActual={pasoRenovacion}
            pasos={[
              { titulo: 'Domicilio', descripcion: 'Datos del estudiante' },
              { titulo: 'Apoderado', descripcion: 'Titular y contacto' },
              { titulo: 'Firma', descripcion: 'Enviar a Clave Única' },
            ]}
            className="max-w-xl mx-auto"
          />
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-4 flex items-start gap-2 text-sm">
          <AlertTriangle size={18} className="shrink-0 mt-0.5" /> <p>{error}</p>
        </div>
      )}

      {/* Domicilio del estudiante */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-4">
        <div className="flex items-center gap-2 pb-2 border-b border-gray-100">
          <Home className="text-blue-600" size={20} />
          <h2 className="text-lg font-bold text-gray-800">Domicilio del Estudiante <span className="text-red-500">*</span></h2>
        </div>
        <p className="text-xs text-gray-500">Obligatorio para la georreferenciación del estudiante.</p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className={labelCls}>Calle <span className="text-red-500">*</span></label>
            <input className={inputCls} value={domEstudiante.calle} onChange={(e) => setDomEstudiante({ ...domEstudiante, calle: e.target.value })} placeholder="Ej: Av. Argentina" />
          </div>
          <div>
            <label className={labelCls}>Número <span className="text-red-500">*</span></label>
            <input className={inputCls} value={domEstudiante.numero} onChange={(e) => setDomEstudiante({ ...domEstudiante, numero: e.target.value })} placeholder="Ej: 1234, Depto 5" />
          </div>
          <div>
            <label className={labelCls}>Sector / Cerro</label>
            <input className={inputCls} value={domEstudiante.sector} onChange={(e) => setDomEstudiante({ ...domEstudiante, sector: e.target.value })} placeholder="Ej: Cerro Alegre" />
          </div>
          <div>
            <label className={labelCls}>Comuna <span className="text-red-500">*</span></label>
            <SelectComuna className={inputCls} required value={domEstudiante.comuna} onChange={(c) => setDomEstudiante({ ...domEstudiante, comuna: c })} />
          </div>
          <div className="md:col-span-2">
            <label className={labelCls} htmlFor="correo-personal-estudiante">
              Correo personal del estudiante{' '}
              {correoPersonalEsObligatorio(curso)
                ? <span className="text-red-500">*</span>
                : <span className="text-gray-400 font-normal">(opcional)</span>}
            </label>
            <input
              id="correo-personal-estudiante"
              type="email"
              className={inputCls}
              value={correoPersonal}
              onChange={(e) => setCorreoPersonal(e.target.value)}
              placeholder="correo.personal@ejemplo.com"
            />
            <p className="text-xs text-gray-500 mt-1">
              Correo propio del estudiante (no el del apoderado ni el institucional). Se usa para la trazabilidad de egresados.
            </p>
          </div>
        </div>
      </div>

      {/* Apoderado titular */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-4">
        <div className="flex items-center gap-2 pb-2 border-b border-gray-100">
          <UserCheck className="text-emerald-600" size={20} />
          <h2 className="text-lg font-bold text-gray-800">Apoderado Titular {!sinApoderado && <span className="text-red-500">*</span>}{sinApoderado && <span className="text-gray-400 text-sm font-normal">(opcional)</span>}</h2>
        </div>
        {sinApoderado && (
          <p className="text-xs bg-blue-50 border border-blue-200 text-blue-900 rounded-lg p-3" role="note">
            <strong>{TEXTO_ESTUDIANTE_ADULTO}.</strong> {TEXTO_FIRMA_ESTUDIANTE_ADULTO}
          </p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className={labelCls}>RUT {!sinApoderado && <span className="text-red-500">*</span>}</label>
            <div className="flex gap-2">
              <input id="rut-titular" className={`${inputCls} ${mostrarErrorRut('titular') ? 'border-red-400' : ''}`} value={apoderado.rut}
                onChange={(e) => cambiarRut('titular', e.target.value)} onBlur={() => salirRut('titular')}
                aria-invalid={!!mostrarErrorRut('titular')} aria-describedby="rut-titular-msg" placeholder="12.345.678-9 o 123456789" />
              <button type="button" onClick={() => buscarApoderado('titular')} disabled={busqTitular.buscando}
                className="shrink-0 flex items-center gap-1 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold disabled:opacity-50">
                {busqTitular.buscando ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />} Buscar apoderado por RUT
              </button>
            </div>
            <div id="rut-titular-msg" aria-live="polite">
              {mostrarErrorRut('titular') && <p className="text-xs text-red-600 mt-1">{mostrarErrorRut('titular')}</p>}
              {busqTitular.aviso && <p className="text-xs text-blue-700 mt-1">{busqTitular.aviso}</p>}
              {busqTitular.bloqueado && <p className="text-xs text-gray-600 mt-1">Persona registrada: los nombres no se modifican desde aquí.</p>}
            </div>
          </div>
          <div>
            <label className={labelCls}>Parentesco</label>
            <SelectParentesco className={inputCls} value={apoderado.relacion} onChange={(e) => setApoderado({ ...apoderado, relacion: e.target.value })} />
          </div>
          <div>
            <label className={labelCls}>Nombres {!sinApoderado && <span className="text-red-500">*</span>}</label>
            <input className={`${inputCls} ${busqTitular.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={apoderado.nombres} readOnly={busqTitular.bloqueado} onChange={(e) => setApoderado({ ...apoderado, nombres: e.target.value })} />
          </div>
          <div>
            <label className={labelCls}>Apellido Paterno {!sinApoderado && <span className="text-red-500">*</span>}</label>
            <input className={`${inputCls} ${busqTitular.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={apoderado.apellido_paterno} readOnly={busqTitular.bloqueado} onChange={(e) => setApoderado({ ...apoderado, apellido_paterno: e.target.value })} />
          </div>
          <div>
            <label className={labelCls}>Apellido Materno</label>
            <input className={`${inputCls} ${busqTitular.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={apoderado.apellido_materno} readOnly={busqTitular.bloqueado} onChange={(e) => setApoderado({ ...apoderado, apellido_materno: e.target.value })} />
          </div>
          <div>
            <label className={labelCls}>Teléfono {!sinApoderado && <span className="text-red-500">*</span>}</label>
            <InputTelefono id="tel-movil-renovacion" tipo="movil" required={!sinApoderado} mostrarErrores={intentoEnvio} value={apoderado.telefono} onChange={(v) => setApoderado({ ...apoderado, telefono: v })} />
          </div>
          <div>
            <label className={labelCls}>Teléfono fijo <span className="text-gray-400 font-normal">(opcional)</span></label>
            <InputTelefono id="tel-fijo-renovacion" tipo="fijo" value={apoderado.telefono_fijo || ''} onChange={(v) => setApoderado({ ...apoderado, telefono_fijo: v })} />
          </div>
          <div className="md:col-span-2">
            <label className={labelCls}>Correo Electrónico {!sinApoderado && <span className="text-red-500">*</span>}</label>
            <input className={inputCls} type="email" value={apoderado.correo} onChange={(e) => setApoderado({ ...apoderado, correo: e.target.value })} placeholder="correo@ejemplo.com" />
          </div>
        </div>

        {/* Domicilio del apoderado (desglosado, no una línea) */}
        <div className="pt-2">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-bold text-emerald-800">Domicilio del Apoderado {!sinApoderado && <span className="text-red-500">*</span>}</h3>
            <button
              type="button"
              onClick={() => setApoderado({ ...apoderado, calle: domEstudiante.calle, numero: domEstudiante.numero, sector: domEstudiante.sector, comuna: domEstudiante.comuna })}
              className="flex items-center gap-1 text-xs font-bold text-blue-600 hover:text-blue-800"
              title="Usar el mismo domicilio del estudiante"
            >
              <Copy size={14} /> Copiar domicilio del estudiante
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Calle {!sinApoderado && <span className="text-red-500">*</span>}</label>
              <input className={inputCls} value={apoderado.calle} onChange={(e) => setApoderado({ ...apoderado, calle: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Número {!sinApoderado && <span className="text-red-500">*</span>}</label>
              <input className={inputCls} value={apoderado.numero} onChange={(e) => setApoderado({ ...apoderado, numero: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Sector / Cerro</label>
              <input className={inputCls} value={apoderado.sector} onChange={(e) => setApoderado({ ...apoderado, sector: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Comuna {!sinApoderado && <span className="text-red-500">*</span>}</label>
              <SelectComuna className={inputCls} required={!sinApoderado} value={apoderado.comuna} onChange={(c) => setApoderado({ ...apoderado, comuna: c })} />
            </div>
          </div>
        </div>
      </div>

      {/* Apoderado suplente (opcional) */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
          <div className="flex items-center gap-2">
            <Users className="text-teal-600" size={20} />
            <h2 className="text-lg font-bold text-gray-800">Apoderado Suplente <span className="text-gray-400 text-sm font-normal">(opcional)</span></h2>
          </div>
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={tieneSuplente} onChange={(e) => setTieneSuplente(e.target.checked)} className="w-4 h-4" />
            Registrar suplente
          </label>
        </div>
        <p className="text-xs text-gray-500">
          Puede firmar la matrícula el apoderado titular <strong>o</strong> el suplente. Si el
          suplente será quien firme en SIMPLE, regístrelo aquí para que su Clave Única sea aceptada.
        </p>
        {tieneSuplente && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>RUT <span className="text-red-500">*</span></label>
                <div className="flex gap-2">
                  <input id="rut-suplente" className={`${inputCls} ${mostrarErrorRut('suplente') ? 'border-red-400' : ''}`} value={suplente.rut}
                    onChange={(e) => cambiarRut('suplente', e.target.value)} onBlur={() => salirRut('suplente')}
                    aria-invalid={!!mostrarErrorRut('suplente')} aria-describedby="rut-suplente-msg" placeholder="12.345.678-9 o 123456789" />
                  <button type="button" onClick={() => buscarApoderado('suplente')} disabled={busqSuplente.buscando}
                    className="shrink-0 flex items-center gap-1 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold disabled:opacity-50">
                    {busqSuplente.buscando ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />} Buscar apoderado por RUT
                  </button>
                </div>
                <div id="rut-suplente-msg" aria-live="polite">
                  {mostrarErrorRut('suplente') && <p className="text-xs text-red-600 mt-1">{mostrarErrorRut('suplente')}</p>}
                  {busqSuplente.aviso && <p className="text-xs text-blue-700 mt-1">{busqSuplente.aviso}</p>}
                  {busqSuplente.bloqueado && <p className="text-xs text-gray-600 mt-1">Persona registrada: los nombres no se modifican desde aquí.</p>}
                </div>
              </div>
              <div>
                <label className={labelCls}>Parentesco</label>
                <SelectParentesco className={inputCls} value={suplente.relacion} onChange={(e) => setSuplente({ ...suplente, relacion: e.target.value })} placeholder="Seleccione parentesco..." />
              </div>
              <div>
                <label className={labelCls}>Nombres <span className="text-red-500">*</span></label>
                <input className={`${inputCls} ${busqSuplente.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={suplente.nombres} readOnly={busqSuplente.bloqueado} onChange={(e) => setSuplente({ ...suplente, nombres: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Apellido Paterno <span className="text-red-500">*</span></label>
                <input className={`${inputCls} ${busqSuplente.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={suplente.apellido_paterno} readOnly={busqSuplente.bloqueado} onChange={(e) => setSuplente({ ...suplente, apellido_paterno: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Apellido Materno</label>
                <input className={`${inputCls} ${busqSuplente.bloqueado ? 'bg-gray-100 text-gray-600' : ''}`} value={suplente.apellido_materno} readOnly={busqSuplente.bloqueado} onChange={(e) => setSuplente({ ...suplente, apellido_materno: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Teléfono</label>
                <InputTelefono id="tel-movil-suplente" tipo="movil" mostrarErrores={intentoEnvio} value={suplente.telefono} onChange={(v) => setSuplente({ ...suplente, telefono: v })} />
              </div>
              <div className="md:col-span-2">
                <label className={labelCls}>Correo Electrónico</label>
                <input className={inputCls} type="email" value={suplente.correo} onChange={(e) => setSuplente({ ...suplente, correo: e.target.value })} placeholder="correo@ejemplo.com" />
              </div>
            </div>
            <div className="pt-2">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-sm font-bold text-teal-800">Domicilio del Suplente</h3>
                <button
                  type="button"
                  onClick={() => setSuplente({ ...suplente, calle: domEstudiante.calle, numero: domEstudiante.numero, sector: domEstudiante.sector, comuna: domEstudiante.comuna })}
                  className="flex items-center gap-1 text-xs font-bold text-blue-600 hover:text-blue-800"
                  title="Usar el mismo domicilio del estudiante"
                >
                  <Copy size={14} /> Copiar domicilio del estudiante
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className={labelCls}>Calle</label>
                  <input className={inputCls} value={suplente.calle} onChange={(e) => setSuplente({ ...suplente, calle: e.target.value })} />
                </div>
                <div>
                  <label className={labelCls}>Número</label>
                  <input className={inputCls} value={suplente.numero} onChange={(e) => setSuplente({ ...suplente, numero: e.target.value })} />
                </div>
                <div>
                  <label className={labelCls}>Sector / Cerro</label>
                  <input className={inputCls} value={suplente.sector} onChange={(e) => setSuplente({ ...suplente, sector: e.target.value })} />
                </div>
                <div>
                  <label className={labelCls}>Comuna</label>
                  <SelectComuna className={inputCls} value={suplente.comuna} onChange={(c) => setSuplente({ ...suplente, comuna: c })} />
                </div>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Antecedentes Circular 0030 / EDE: padre, madre, identidad, origen */}
      <SeccionFichaEde valor={fichaEde} onChange={setFichaEde} editable
        titular={{ nombre: [apoderado.nombres, apoderado.apellido_paterno].filter(Boolean).join(' '), relacion: apoderado.relacion }}
        suplente={tieneSuplente ? { nombre: [suplente.nombres, suplente.apellido_paterno].filter(Boolean).join(' '), relacion: suplente.relacion } : null} />

      {/* Ficha médica (opcional) */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-gray-100">
          <div className="flex items-center gap-2">
            <HeartPulse className="text-rose-600" size={20} />
            <h2 className="text-lg font-bold text-gray-800">Ficha Médica <span className="text-gray-400 text-sm font-normal">(opcional)</span></h2>
          </div>
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={actualizarSalud} onChange={(e) => setActualizarSalud(e.target.checked)} className="w-4 h-4" />
            Actualizar ficha médica
          </label>
        </div>
        {actualizarSalud && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Sistema de Salud</label>
              <select className={inputCls} value={salud.sistema_salud} onChange={(e) => setSalud({ ...salud, sistema_salud: e.target.value })}>
                <option>FONASA</option><option>ISAPRE</option><option>Ninguno</option><option>Otro</option>
              </select>
            </div>
            <div>
              <label className={labelCls}>Tramo FONASA</label>
              <input className={inputCls} value={salud.letra_fonasa} onChange={(e) => setSalud({ ...salud, letra_fonasa: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>CESFAM</label>
              <input className={inputCls} value={salud.cesfam} onChange={(e) => setSalud({ ...salud, cesfam: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Centro de Emergencia</label>
              <input className={inputCls} value={salud.centro_emergencia} onChange={(e) => setSalud({ ...salud, centro_emergencia: e.target.value })} />
            </div>
            <div className="md:col-span-2">
              <label className={labelCls}>Alergias</label>
              <input className={inputCls} value={salud.alergias} onChange={(e) => setSalud({ ...salud, alergias: e.target.value })} />
            </div>
            <div className="md:col-span-2">
              <label className={labelCls}>Diagnóstico / Medicamentos</label>
              <input className={inputCls} value={salud.medicamento} onChange={(e) => setSalud({ ...salud, medicamento: e.target.value })} />
            </div>
          </div>
        )}
      </div>

      {/* Acción final */}
      <div className="flex justify-end gap-3">
        <button onClick={() => navigate('/matriculas')} className="px-6 py-2.5 rounded-lg border border-gray-300 text-gray-600 font-bold hover:bg-gray-50">
          Cancelar
        </button>
        <button
          onClick={handleConfirmar}
          disabled={guardando || bloqueoSae || bloqueoCupos}
          className="flex items-center gap-2 px-8 py-2.5 bg-blue-700 hover:bg-blue-800 text-white rounded-lg font-black shadow-md disabled:opacity-50"
        >
          {guardando ? (<><Loader2 className="animate-spin" size={18} /> Guardando...</>) : 'Confirmar y Enviar a Firma'}
        </button>
      </div>

      <ModalExito
        isOpen={modalQR}
        metodoFirma="Digital"
        generarComprobantePDF={() => {}}
        onVolver={() => navigate('/matriculas')}
        rutAlumno={datosQR.rut}
        anioEscolar={datosQR.anio}
        invitacionFirma={invitacion}
      />
      {modalLetra && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" data-testid="modal-cambio-letra">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="flex items-center gap-2 text-lg font-black text-gray-800"><AlertTriangle size={20} className="text-yellow-600" /> Curso distinto al asignado</h3>
            <p className="mt-3 text-sm text-gray-700">
              El estudiante quedará en <strong>{modalLetra.nuevo}</strong>{modalLetra.planNuevo ? <> ({modalLetra.planNuevo})</> : null} y no en <strong>{modalLetra.asignado}</strong>{modalLetra.planNuevo ? <> ({modalLetra.planActual})</> : null}{modalLetra.planNuevo ? <>: <strong>cambia de plan de estudio</strong>. ¿Confirma?</> : <>. ¿Confirma el cambio?</>}
            </p>
            <div className="mt-5 flex justify-end gap-3">
              <button type="button" data-testid="cancelar-cambio-letra"
                onClick={() => {
                  // Cancelar vuelve a la letra por defecto (la asignada, o la de origen si es repitente).
                  if (modalLetra.tipo === 'cambio') setLetraCambio('');
                  else setLetraRepite(opcionesRep?.letra_origen || letraRepite);
                  setModalLetra(null);
                }}
                className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-bold text-gray-700 hover:bg-gray-50">Cancelar</button>
              <button type="button" data-testid="confirmar-cambio-letra"
                onClick={() => {
                  if (modalLetra.tipo === 'cambio') setLetraCambio(modalLetra.letra);
                  else setLetraRepite(modalLetra.letra);
                  setModalLetra(null);
                }}
                className="px-4 py-2 rounded-lg bg-blue-700 text-sm font-black text-white hover:bg-blue-800">Sí, cambiar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
