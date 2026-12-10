import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { rutParaEditar } from '../../../utils/rutPendiente';
import { coincideBusqueda } from '../../../utils/search';
import { puedeEscribir, esSlep } from '../../../config/roles';
import { cursosParaFiltro } from '../../../utils/cursosFiltro';
import { useToast } from '../../../components/Toast';
import { PARENTESCO_REQUIERE_DOCUMENTO, validarParentesco } from '../../../config/parentescos';
import { validarCorreoInstitucional, validarCorreoPersonal } from '../../../config/reglasEstudiante';
import { type FichaEde, fichaEdeDesdeApi, fichaEdeParaEnviar, validarFichaEde } from '../../../config/catalogosEde';

export const useEstudiantes = () => {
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
  const navigate = useNavigate();

  const usuarioString = localStorage.getItem('usuario');
  const usuario = usuarioString ? JSON.parse(usuarioString) : null;
  const esPerfilGlobal = context.esPerfilGlobal ?? esSlep(usuario?.rol);
  const puedeEditar = puedeEscribir(usuario?.rol);

  // Modo Búsqueda Global (Red SLEP sin filtro de colegio)
  const [busquedaGlobal, setBusquedaGlobal] = useState(false);

  const [listaEstudiantes, setListaEstudiantes] = useState<any[]>([]);
  const [cargandoLista, setCargandoLista] = useState(false);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const PAGE_SIZE = 50;

  // Filtros Directorio
  const [textoBusqueda, setTextoBusqueda] = useState('');
  const [busquedaDebounced, setBusquedaDebounced] = useState('');
  const busquedaDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [filtroAnio, setFiltroAnio] = useState<string>('');
  const anioInicializadoRef = useRef(false);
  const colegioPrevioRef = useRef<string | null>(null);

  // Reiniciar indicador cuando cambia el establecimiento seleccionado
  useEffect(() => {
    if (colegioSeleccionado !== colegioPrevioRef.current) {
      colegioPrevioRef.current = colegioSeleccionado;
      anioInicializadoRef.current = false;
      setFiltroAnio('');
    }
  }, [colegioSeleccionado]);

  // Debounce para búsqueda en servidor (350ms)
  useEffect(() => {
    if (busquedaDebounceRef.current) clearTimeout(busquedaDebounceRef.current);
    busquedaDebounceRef.current = setTimeout(() => {
      setBusquedaDebounced(textoBusqueda);
      setPage(1);
    }, 350);
    return () => {
      if (busquedaDebounceRef.current) clearTimeout(busquedaDebounceRef.current);
    };
  }, [textoBusqueda]);

  const [filtroCodigo, setFiltroCodigo] = useState<string>('');
  const [filtroCurso, setFiltroCurso] = useState<string>('');
  const [filtroEstado, setFiltroEstado] = useState<string>('');

  // Reset página al cambiar filtros
  useEffect(() => {
    setPage(1);
  }, [filtroAnio, filtroCodigo, filtroCurso, filtroEstado, colegioSeleccionado, busquedaGlobal]);

  useEffect(() => {
    setFiltroCurso('');
  }, [filtroCodigo, filtroAnio]);

  const [datosEstudiante, setDatosEstudiante] = useState<any>(null);
  const [cargandoFicha, setCargandoFicha] = useState(false);
  const [error, setError] = useState('');


  // Edición Completa
  const [modoEdicion, setModoEdicion] = useState(false);
  const [datosEdicion, setDatosEdicion] = useState<any>({});
  const [fichaEde, setFichaEde] = useState<FichaEde>(fichaEdeDesdeApi(null));
  const [guardandoEdicion, setGuardandoEdicion] = useState(false);
  

  const [buscandoApoderado, setBuscandoApoderado] = useState(false);
  const [avisoApoderado, setAvisoApoderado] = useState<string | null>(null);

  const buscarApoderadoPorRut = async () => {
    const rutAp = (datosEdicion.rut_apoderado || '').trim();
    if (!rutAp) {
      setAvisoApoderado('Ingrese un RUT para buscar.');
      return;
    }
    setBuscandoApoderado(true);
    setAvisoApoderado(null);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`${API_BASE_URL}/estudiante/apoderado/buscar/${encodeURIComponent(rutAp)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const d = await res.json();
        if (d.existe) {
          setDatosEdicion((prev: any) => ({
            ...prev,
            nombres_apoderado: d.nombres_apoderado || prev.nombres_apoderado,
            apellido_paterno_apoderado: d.apellido_paterno_apoderado || prev.apellido_paterno_apoderado,
            apellido_materno_apoderado: d.apellido_materno_apoderado || prev.apellido_materno_apoderado,
            domicilio_apoderado: d.domicilio_apoderado || prev.domicilio_apoderado,
            telefono_apoderado: d.telefono_apoderado || prev.telefono_apoderado,
            correo_apoderado: d.correo_apoderado || prev.correo_apoderado,
          }));
          setAvisoApoderado('Apoderado encontrado y datos precargados.');
        } else {
          setAvisoApoderado('Apoderado no encontrado en la base de datos.');
        }
      } else {
        setAvisoApoderado('No se pudo verificar el apoderado.');
      }
    } catch {
      setAvisoApoderado('Error al conectar con el servidor.');
    } finally {
      setBuscandoApoderado(false);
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
    cursos_por_anio_plan?: Record<string, string[]>;
  }>({
    anios: [],
    cursos: [],
    planes: [],
    cursos_por_plan: {},
  });

  const cargarOpcionesFiltro = useCallback(() => {
    const token = localStorage.getItem('token');
    const param = (!busquedaGlobal && colegioSeleccionado) ? `?establecimiento_id=${colegioSeleccionado}` : '';
    const url = `${API_BASE_URL}/matriculas/opciones-filtro${param}`;

    fetch(url, {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then((data) => {
        setOpcionesFiltro(data);
        if (data.anios && data.anios.length > 0) {
          if (!anioInicializadoRef.current) {
            // Por defecto, el AÑO EN CURSO (calendario). Si ese año aún no tiene
            // datos cargados, caemos al año más reciente disponible. Así hoy
            // muestra 2026 (los vigentes) y en enero 2027 cambia solo, sin tocar código.
            const anioActual = String(new Date().getFullYear());
            const aniosDisponibles = data.anios.map(String);
            const anioPorDefecto = aniosDisponibles.includes(anioActual)
              ? anioActual
              : String(data.anios_con_datos?.[0] ?? data.anios[0]);
            setFiltroAnio(anioPorDefecto);
            anioInicializadoRef.current = true;
          }
        }
      })
      .catch(() => {});
  }, [colegioSeleccionado, busquedaGlobal]);

  useEffect(() => {
    cargarOpcionesFiltro();
  }, [cargarOpcionesFiltro]);

  const aniosUnicos = useMemo(() => (opcionesFiltro.anios || []).map(String), [opcionesFiltro.anios]);
  const codigosUnicos = useMemo(() => {
    if (opcionesFiltro.planes && opcionesFiltro.planes.length > 0) {
      return opcionesFiltro.planes.map(p => String(p.codigo));
    }
    return [];
  }, [opcionesFiltro.planes]);
  // Nombre del plan por código, para mostrar «Nombre · código» en el filtro.
  const nombresPlan = useMemo(() => {
    const mapa: Record<string, string> = {};
    (opcionesFiltro.planes || []).forEach(p => { mapa[String(p.codigo)] = p.descripcion; });
    return mapa;
  }, [opcionesFiltro.planes]);
  // Solo cursos del año y tipo elegidos, sin duplicados por mayúsculas/tildes/espacios.
  const cursosUnicos = useMemo(
    () => cursosParaFiltro(opcionesFiltro, filtroAnio, filtroCodigo),
    [filtroAnio, filtroCodigo, opcionesFiltro],
  );
  const estadosUnicos = useMemo(() => ['Activa', 'Retirada', 'Pendiente_Traslado', 'Sin Matrícula'], []);

  // --- CARGA DEL DIRECTORIO PAGINADO DESDE EL SERVIDOR ---
  const cargarDirectorio = useCallback(() => {
    // Si es administrador global y no ha seleccionado colegio ni activado búsqueda general: no cargar lista
    if (esPerfilGlobal && !colegioSeleccionado && !busquedaGlobal) {
      setListaEstudiantes([]);
      setTotal(0);
      setTotalPages(1);
      setCargandoLista(false);
      return;
    }

    // Si está en búsqueda general pero no ha escrito al menos 2 caracteres: mantener lista limpia para rendimiento
    if (busquedaGlobal && (!busquedaDebounced || busquedaDebounced.trim().length < 2)) {
      setListaEstudiantes([]);
      setTotal(0);
      setTotalPages(1);
      setCargandoLista(false);
      return;
    }

    setCargandoLista(true);
    const token = localStorage.getItem('token'); 

    const params = new URLSearchParams();
    if (!busquedaGlobal && colegioSeleccionado) {
      params.set('establecimiento_id', colegioSeleccionado);
    }
    if (busquedaGlobal) {
      params.set('buscar_global', 'true');
    }
    params.set('page', String(page));
    params.set('page_size', String(PAGE_SIZE));
    if (filtroAnio) params.set('anio', filtroAnio);
    if (filtroCodigo) params.set('codigo', filtroCodigo);
    if (filtroCurso) params.set('curso', filtroCurso);
    if (filtroEstado) params.set('estado', filtroEstado);
    if (busquedaDebounced.trim()) params.set('q', busquedaDebounced.trim());

    const url = `${API_BASE_URL}/estudiante?${params.toString()}`;

    fetch(url, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}` 
      }
    })
      .then(res => {
        if (!res.ok) throw new Error('Error al conectar con la API');
        return res.json();
      })
      .then(datos => {
        if (datos && Array.isArray(datos.estudiantes)) {
          setListaEstudiantes(datos.estudiantes);
          setTotal(datos.total ?? 0);
          setTotalPages(datos.total_pages ?? 1);
        } else if (Array.isArray(datos)) {
          setListaEstudiantes(datos);
          setTotal(datos.length);
          setTotalPages(1);
        } else {
          setListaEstudiantes([]);
          setTotal(0);
          setTotalPages(1);
        }
        setCargandoLista(false);
      })
      .catch(err => {
        console.error(err);
        setListaEstudiantes([]);
        setTotal(0);
        setTotalPages(1);
        setCargandoLista(false);
      });
  }, [colegioSeleccionado, page, filtroAnio, filtroCodigo, filtroCurso, filtroEstado, busquedaDebounced, busquedaGlobal, esPerfilGlobal]);

  useEffect(() => {
    cargarDirectorio();
  }, [cargarDirectorio]);

  const estudiantesFiltrados = listaEstudiantes;

  const verFichaEstudiante = async (rut: string) => {
    setCargandoFicha(true);
    setError('');
    setModoEdicion(false); 
    const token = localStorage.getItem('token');
    
    try {
      const respuesta = await fetch(`${API_BASE_URL}/estudiante/${rut}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!respuesta.ok) throw new Error('Error al cargar la ficha');
      const datos = await respuesta.json();
      
      setDatosEstudiante({
        personal: datos.personal || {},
        apoderado: datos.apoderado || {},
        apoderado_suplente: datos.apoderado_suplente || null, 
        salud: datos.salud || null, 
        historial: datos.historial || []
      });
      setFichaEde(fichaEdeDesdeApi(datos.ficha_ede));

      // Desglosar nombres de titular si venían concatenados
      let nomAp = datos.apoderado?.nombres || '';
      let patAp = datos.apoderado?.apellido_paterno || '';
      let matAp = datos.apoderado?.apellido_materno || '';
      if (!nomAp && datos.apoderado?.nombre && datos.apoderado.nombre !== 'Pendiente') {
        const parts = datos.apoderado.nombre.trim().split(' ');
        if (parts.length >= 3) {
          nomAp = parts.slice(0, -2).join(' ');
          patAp = parts[parts.length - 2];
          matAp = parts[parts.length - 1];
        } else if (parts.length === 2) {
          nomAp = parts[0];
          patAp = parts[1];
        } else {
          nomAp = parts[0];
        }
      }

      // Desglosar nombres de suplente si venían concatenados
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

      // Precargar TODO el formulario de edición con los datos existentes
      setDatosEdicion({
        domicilio: datos.personal?.domicilio && datos.personal.domicilio !== 'Sin registrar' ? datos.personal.domicilio : '',
        // Dirección estructurada del estudiante (para que los inputs muestren lo existente
        // y el guardado envíe estos campos, no solo el domicilio compuesto).
        calle: datos.personal?.calle || '',
        numero: datos.personal?.numero || '',
        sector: datos.personal?.sector || '',
        comuna: datos.personal?.comuna || '',
        // Correo del estudiante (personal vs institucional)
        correo_personal: datos.personal?.correo_personal || '',
        correo_institucional: datos.personal?.correo_institucional || '',
        
        // Titular
        rut_apoderado: datos.apoderado?.rut && datos.apoderado.rut !== 'Sin registrar' ? rutParaEditar(datos.apoderado.rut) : '',
        nombres_apoderado: nomAp,
        apellido_paterno_apoderado: patAp,
        apellido_materno_apoderado: matAp,
        domicilio_apoderado: datos.apoderado?.domicilio || datos.personal?.domicilio || '',
        telefono_apoderado: datos.apoderado?.telefono && datos.apoderado.telefono !== '-' ? datos.apoderado.telefono : '',
        telefono_fijo_apoderado: datos.apoderado?.telefono_fijo || '',
        correo_apoderado: datos.apoderado?.correo && datos.apoderado.correo !== '-' ? datos.apoderado.correo : '',
        relacion_apoderado: datos.apoderado?.relacion || 'Madre',

        // Suplente
        tiene_suplente: Boolean(datos.apoderado_suplente?.rut),
        rut_suplente: datos.apoderado_suplente?.rut || '',
        nombres_suplente: nomSup,
        apellido_paterno_suplente: patSup,
        apellido_materno_suplente: matSup,
        domicilio_suplente: datos.apoderado_suplente?.domicilio || '',
        telefono_suplente: datos.apoderado_suplente?.telefono && datos.apoderado_suplente.telefono !== '-' ? datos.apoderado_suplente.telefono : '',
        correo_suplente: datos.apoderado_suplente?.correo && datos.apoderado_suplente.correo !== '-' ? datos.apoderado_suplente.correo : '',
        relacion_suplente: datos.apoderado_suplente?.relacion || '',

        // Salud
        sistema_salud: datos.salud?.sistema_salud || 'FONASA',
        letra_fonasa: datos.salud?.letra_fonasa || 'A',
        cesfam: datos.salud?.cesfam && datos.salud.cesfam !== 'No informado' ? datos.salud.cesfam : '',
        centro_emergencia: datos.salud?.centro_emergencia && datos.salud.centro_emergencia !== 'No informado' ? datos.salud.centro_emergencia : '',
        diagnostico_medico: datos.salud?.diagnostico_medico || 'No',
        medico_tratante: datos.salud?.medico_tratante && datos.salud.medico_tratante !== 'No informado' ? datos.salud.medico_tratante : '',
        medicamento: datos.salud?.medicamento || '',
        alergias: datos.salud?.alergias || '',
        nee: datos.salud?.nee || 'No',
        nee_tipo: datos.salud?.nee_tipo && datos.salud.nee_tipo !== 'No aplica' ? datos.salud.nee_tipo : ''
      });

    } catch (err: any) {
      setError(err.message);
    } finally {
      setCargandoFicha(false);
    }
  };

  const handleGuardarEdicion = async () => {
    // Validación: el domicilio del estudiante debe quedar desglosado en los campos
    // correctos. Calle, Número y Comuna son OBLIGATORIOS (Sector/Cerro es opcional).
    if (!((datosEdicion.calle || '').trim())) {
      toast.warning("La Calle del domicilio del estudiante es obligatoria.");
      return;
    }
    if (!((datosEdicion.numero || '').trim())) {
      toast.warning("El Número del domicilio del estudiante es obligatorio.");
      return;
    }
    if (!((datosEdicion.comuna || '').trim())) {
      toast.warning("La Comuna del domicilio del estudiante es obligatoria.");
      return;
    }

    // Parentesco: mismo catálogo y misma regla que el backend. Los valores históricos
    // (no incluidos en el catálogo) se aceptan solo si son idénticos al ya guardado.
    const errParentesco =
      validarParentesco(datosEdicion.relacion_apoderado, datosEstudiante?.apoderado?.relacion, 'El parentesco del apoderado titular') ||
      (datosEdicion.tiene_suplente
        ? validarParentesco(datosEdicion.relacion_suplente, datosEstudiante?.apoderado_suplente?.relacion, 'El parentesco del apoderado suplente')
        : null);
    if (errParentesco) {
      toast.warning(errParentesco);
      return;
    }

    // Correo del estudiante: formato siempre; obligatorio según el nivel (regla
    // parametrizada en config/reglasEstudiante.ts, la misma que el backend).
    const cursoReciente = (datosEstudiante?.historial || []).find((h: any) => h.estado !== 'Anulada')?.curso;
    const errCorreo =
      validarCorreoPersonal(datosEdicion.correo_personal, cursoReciente) ||
      validarCorreoInstitucional(datosEdicion.correo_institucional);
    if (errCorreo) {
      toast.warning(errCorreo);
      return;
    }
    const errEde = validarFichaEde(fichaEde);
    if (errEde) {
      toast.warning(errEde);
      return;
    }

    setGuardandoEdicion(true);
    const token = localStorage.getItem('token');
    try {
      const payloadEnvio = {
        ficha_ede: fichaEdeParaEnviar(fichaEde),
        // Dirección estructurada del estudiante: se envían los 4 campos para que el
        // backend los persista y los audite (antes solo se mandaba el texto compuesto,
        // por eso el domicilio del alumno no se actualizaba ni quedaba en auditoría).
        calle: (datosEdicion.calle || '').trim(),
        numero: (datosEdicion.numero || '').trim(),
        sector: (datosEdicion.sector || '').trim(),
        comuna: (datosEdicion.comuna || '').trim(),
        domicilio_estudiante: datosEdicion.domicilio || "Sin registrar",
        // Correo del estudiante
        correo_personal: (datosEdicion.correo_personal || '').trim(),
        correo_institucional: (datosEdicion.correo_institucional || '').trim(),
        
        // Titular
        rut_apoderado: datosEdicion.rut_apoderado,
        nombres_apoderado: datosEdicion.nombres_apoderado,
        apellido_paterno_apoderado: datosEdicion.apellido_paterno_apoderado,
        apellido_materno_apoderado: datosEdicion.apellido_materno_apoderado,
        domicilio_apoderado: datosEdicion.domicilio_apoderado || datosEdicion.domicilio || "Sin registrar",
        telefono_apoderado: datosEdicion.telefono_apoderado,
        telefono_fijo_apoderado: datosEdicion.telefono_fijo_apoderado ?? '',
        correo_apoderado: datosEdicion.correo_apoderado,
        relacion_apoderado: datosEdicion.relacion_apoderado,

        // Suplente
        modificar_suplente: true,
        tiene_suplente: datosEdicion.tiene_suplente,
        rut_suplente: datosEdicion.rut_suplente,
        nombres_suplente: datosEdicion.nombres_suplente,
        apellido_paterno_suplente: datosEdicion.apellido_paterno_suplente,
        apellido_materno_suplente: datosEdicion.apellido_materno_suplente,
        domicilio_suplente: datosEdicion.domicilio_suplente || datosEdicion.domicilio_apoderado || datosEdicion.domicilio,
        telefono_suplente: datosEdicion.telefono_suplente,
        correo_suplente: datosEdicion.correo_suplente,
        relacion_suplente: datosEdicion.relacion_suplente,

        // Salud
        actualizar_salud: true,
        sistema_salud: datosEdicion.sistema_salud,
        letra_fonasa: datosEdicion.letra_fonasa,
        cesfam: datosEdicion.cesfam || "No informado",
        centro_emergencia: datosEdicion.centro_emergencia || "No informado",
        diagnostico_medico: datosEdicion.diagnostico_medico,
        medico_tratante: datosEdicion.medico_tratante || "No informado",
        medicamento: datosEdicion.medicamento,
        alergias: datosEdicion.alergias,
        nee: datosEdicion.nee,
        nee_tipo: datosEdicion.nee_tipo || "No aplica"
      };

      const respuesta = await fetch(`${API_BASE_URL}/estudiante/${datosEstudiante.personal.run}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify(payloadEnvio),
      });

      if (!respuesta.ok) {
        const errorData = await respuesta.json();
        throw new Error(errorData.detail || "Error al actualizar la ficha");
      }

      await verFichaEstudiante(datosEstudiante.personal.run);
      setModoEdicion(false);
      toast.success("Todos los antecedentes y la ficha médica han sido actualizados exitosamente.");
    } catch (err: any) {
      toast.error("Error al actualizar la ficha: " + err.message);
    } finally {
      setGuardandoEdicion(false);
    }
  };
  
  return {
    fichaEde, setFichaEde,
    puedeEditar,
    datosEstudiante, setDatosEstudiante,
    modoEdicion, setModoEdicion,
    guardandoEdicion, handleGuardarEdicion,
    textoBusqueda, setTextoBusqueda,
    filtroAnio, setFiltroAnio,
    filtroEstado, setFiltroEstado,
    filtroCodigo, setFiltroCodigo,
    filtroCurso, setFiltroCurso,
    aniosUnicos, estadosUnicos, codigosUnicos, nombresPlan, cursosUnicos,
    cargandoLista, estudiantesFiltrados,
    verFichaEstudiante,
    datosEdicion, setDatosEdicion,
    // Contexto Institucional y Búsqueda Global
    colegioSeleccionado, setColegioSeleccionado, establecimientos, esPerfilGlobal,
    busquedaGlobal, setBusquedaGlobal,
    // Paginación
    page, setPage, totalPages, total,
    buscarApoderadoPorRut, buscandoApoderado, avisoApoderado
  };
};