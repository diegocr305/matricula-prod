// hooks/useCrearEstudiante.ts
// Estado y validaciones del formulario "estudiante nuevo" (3 sub-pasos: estudiante, apoderados, ficha médica).
// Se reutiliza dentro del asistente "Matricular estudiante" (caso: el alumno no existe en el RGM).
import React, { useRef, useState } from 'react';
import { API_BASE_URL } from '../../../config/api';
import { useToast } from '../../../components/Toast';
import { PARENTESCO_REQUIERE_DOCUMENTO } from '../../../config/parentescos';
import { type ApoderadoRef, type FichaEde, fichaEdeParaEnviar, validarFichaEde } from '../../../config/catalogosEde';
import { esIpe, mensajeRun, validarRun } from '../../../utils/rut';
import { validarTelefono } from '../../../utils/telefono';
import { type Domicilio, componerDomicilio, domicilioValido } from '../../../utils/domicilio';
export interface NuevoEstudianteForm {
  run: string;
  nombres: string;
  apellido_paterno: string;
  apellido_materno: string;
  fecha_nacimiento: string;
  sexo: string;
  /** Texto compuesto a partir de calle/numero/sector/comuna (lo recalcula el hook). */
  domicilio: string;
  calle: string;
  numero: string;
  sector: string;
  comuna: string;
  latitud: string;
  longitud: string;
  pais_origen_estudiante?: string;
  doc_extranjero_estudiante?: string;

  run_apoderado: string;
  nombres_apoderado: string;
  apellido_paterno_apoderado: string;
  apellido_materno_apoderado: string;
  domicilio_apoderado: string;
  calle_apoderado: string;
  numero_apoderado: string;
  sector_apoderado: string;
  comuna_apoderado: string;
  /** 9 dígitos nacionales, sin prefijo. */
  telefono_apoderado: string;
  telefono_fijo_apoderado: string;
  correo_apoderado: string;
  relacion_estudiante: string;
  pais_origen_apoderado?: string;
  doc_extranjero_apoderado?: string;

  tiene_suplente: boolean;
  run_suplente: string;
  nombres_suplente: string;
  apellido_paterno_suplente: string;
  apellido_materno_suplente: string;
  domicilio_suplente: string;
  /** 9 dígitos nacionales, sin prefijo. Opcional. */
  telefono_suplente: string;
  correo_suplente: string;
  relacion_suplente: string;

  sistema_salud: string;
  letra_fonasa: string;
  cesfam: string;
  centro_emergencia: string;
  diagnostico_medico: string;
  medico_tratante: string;
  medicamento: string;
  alergias: string;
  nee: string;
  nee_tipo: string;
}

export const formatearRUT = (rut: string) => {
  const actual = rut.replace(/^0+/, "").replace(/[^0-9kK]/g, "").toUpperCase();
  if (actual.length <= 1) return actual;
  const cuerpo = actual.slice(0, -1);
  const dv = actual.slice(-1);
  return `${cuerpo}-${dv}`;
};

const FICHA_EDE_INICIAL: FichaEde = { sin_datos_padre: false, padre: {}, sin_datos_madre: false, madre: {} };

const ESTUDIANTE_INICIAL: NuevoEstudianteForm = {
  run: '', nombres: '', apellido_paterno: '', apellido_materno: '', fecha_nacimiento: '', sexo: 'Masculino',
  domicilio: '', calle: '', numero: '', sector: '', comuna: '', latitud: '', longitud: '',
  pais_origen_estudiante: '', doc_extranjero_estudiante: '',
  
  run_apoderado: '', nombres_apoderado: '', apellido_paterno_apoderado: '', apellido_materno_apoderado: '',
  domicilio_apoderado: '', calle_apoderado: '', numero_apoderado: '', sector_apoderado: '', comuna_apoderado: '',
  telefono_apoderado: '', telefono_fijo_apoderado: '', correo_apoderado: '', relacion_estudiante: 'Madre',
  pais_origen_apoderado: '', doc_extranjero_apoderado: '',

  tiene_suplente: false,
  run_suplente: '', nombres_suplente: '', apellido_paterno_suplente: '', apellido_materno_suplente: '',
  domicilio_suplente: '', telefono_suplente: '', correo_suplente: '', relacion_suplente: '',

  sistema_salud: 'FONASA', letra_fonasa: 'A', cesfam: '', centro_emergencia: '',
  diagnostico_medico: 'No', medico_tratante: '', medicamento: '', alergias: '', nee: 'No', nee_tipo: 'No aplica'
};

const nombreCompleto = (nombres: string, apPaterno: string) => `${nombres} ${apPaterno}`.trim();

export interface OpcionesCrearEstudiante {
  /** Colegio de adultos sin apoderado: el apoderado titular es opcional y firma el propio estudiante. */
  sinApoderado?: boolean;
  /** Colegio destino de la matrícula (el servidor lo usa para decidir si el apoderado es opcional). */
  idEstablecimiento?: string | number | null;
}

export const useCrearEstudiante = ({ sinApoderado = false, idEstablecimiento = null }: OpcionesCrearEstudiante = {}) => {
  const { toast } = useToast();
  const [pasoCrear, setPasoCrear] = useState(1);
  const [creando, setCreando] = useState(false);
  const [archivoTutor, setArchivoTutor] = useState<File | null>(null);
  const [nuevoEstudiante, setNuevoEstudiante] = useState<NuevoEstudianteForm>(ESTUDIANTE_INICIAL);
  const [fichaEde, setFichaEde] = useState<FichaEde>(FICHA_EDE_INICIAL);
  const [buscandoMapa, setBuscandoMapa] = useState(false);
  const [sugerenciasMapa, setSugerenciasMapa] = useState<any[]>([]);
  // Si el estudiante ya se creó y falla algo posterior, un reintento no lo vuelve a crear.
  const creadoRef = useRef<{ id_estudiante: number | null; run: string } | null>(null);

  // Domicilios desglosados: cada cambio recompone el texto 'domicilio' que espera el backend.
  const domEstudiante: Domicilio = {
    calle: nuevoEstudiante.calle, numero: nuevoEstudiante.numero, sector: nuevoEstudiante.sector, comuna: nuevoEstudiante.comuna,
  };
  const domApoderado: Domicilio = {
    calle: nuevoEstudiante.calle_apoderado, numero: nuevoEstudiante.numero_apoderado,
    sector: nuevoEstudiante.sector_apoderado, comuna: nuevoEstudiante.comuna_apoderado,
  };
  const setDomEstudiante = (d: Domicilio) => setNuevoEstudiante(prev => ({
    ...prev, ...d, domicilio: componerDomicilio(d), latitud: '', longitud: '',
  }));
  const setDomApoderado = (d: Domicilio) => setNuevoEstudiante(prev => ({
    ...prev,
    calle_apoderado: d.calle, numero_apoderado: d.numero, sector_apoderado: d.sector, comuna_apoderado: d.comuna,
    domicilio_apoderado: componerDomicilio(d),
  }));
  const copiarDomicilioAlumno = () => setDomApoderado(domEstudiante);

  // Referencias del titular y suplente para que SeccionFichaEde sugiera "es el apoderado titular/suplente".
  const titularRef: ApoderadoRef = {
    nombre: nombreCompleto(nuevoEstudiante.nombres_apoderado, nuevoEstudiante.apellido_paterno_apoderado),
    relacion: nuevoEstudiante.relacion_estudiante,
  };
  const suplenteRef: ApoderadoRef | null = nuevoEstudiante.tiene_suplente
    ? { nombre: nombreCompleto(nuevoEstudiante.nombres_suplente, nuevoEstudiante.apellido_paterno_suplente), relacion: nuevoEstudiante.relacion_suplente }
    : null;

  const buscarSugerencias = async () => {
    const texto = nuevoEstudiante.domicilio;
    if (!texto) {
      toast.warning("Primero complete la calle y la comuna para buscar en el mapa.");
      return;
    }
    setBuscandoMapa(true);
    setSugerenciasMapa([]); 
    try {
      const query = encodeURIComponent(texto);
      const respuesta = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${query}&countrycodes=cl&limit=5`);
      const datos = await respuesta.json();
      if (datos && datos.length > 0) {
        setSugerenciasMapa(datos);
      } else {
        toast.info("No se encontraron resultados en Chile. Revise la calle, el número y la comuna.");
      }
    } catch (error) {
      toast.error("Hubo un error al conectar con el servicio de mapas.");
    } finally {
      setBuscandoMapa(false);
    }
  };

  // Solo se toman las coordenadas: el domicilio sigue siendo el que el funcionario desglosó.
  const seleccionarDireccion = (lugar: any) => {
    setNuevoEstudiante(prev => ({ ...prev, latitud: lugar.lat, longitud: lugar.lon }));
    setSugerenciasMapa([]);
  };

  const irSiguientePasoCrear = () => {
    if (pasoCrear === 1) {
      if (!nuevoEstudiante.run.trim()) { toast.warning("Debe ingresar el RUN o IPE del estudiante."); return; }
      if (!validarRun(nuevoEstudiante.run)) { toast.warning(mensajeRun(nuevoEstudiante.run, 'RUN del estudiante')); return; }
      if (esIpe(nuevoEstudiante.run) && (!nuevoEstudiante.pais_origen_estudiante || !nuevoEstudiante.doc_extranjero_estudiante)) {
        toast.warning("Para estudiantes con IPE es obligatorio ingresar País de Origen y Documento Extranjero.");
        return;
      }
      if (!nuevoEstudiante.nombres.trim() || !nuevoEstudiante.apellido_paterno.trim() || !nuevoEstudiante.fecha_nacimiento) {
        toast.warning("Por favor complete los nombres, apellidos y fecha de nacimiento del estudiante.");
        return;
      }
      if (!domicilioValido(domEstudiante)) {
        toast.warning("Complete el domicilio del estudiante: calle, número y comuna son obligatorios.");
        return;
      }
      setPasoCrear(2);
    } else if (pasoCrear === 2) {
      // Estudiante adulto sin apoderado: si no se informa RUT de apoderado, el alumno firma por sí mismo.
      const omitirApoderado = sinApoderado && !nuevoEstudiante.run_apoderado.trim();
      if (!omitirApoderado) {
      if (!nuevoEstudiante.relacion_estudiante) { toast.warning("Seleccione el parentesco del Apoderado Titular."); return; }
      if (nuevoEstudiante.relacion_estudiante === PARENTESCO_REQUIERE_DOCUMENTO && !archivoTutor) {
        toast.warning("Debe adjuntar el documento que acredite la tutoría legal.");
        return;
      }
      if (!nuevoEstudiante.run_apoderado.trim()) { toast.warning("Debe ingresar el RUT del Apoderado Titular."); return; }
      if (!validarRun(nuevoEstudiante.run_apoderado)) { toast.warning(mensajeRun(nuevoEstudiante.run_apoderado, 'RUN del apoderado titular')); return; }
      if (esIpe(nuevoEstudiante.run_apoderado) && (!nuevoEstudiante.pais_origen_apoderado || !nuevoEstudiante.doc_extranjero_apoderado)) {
        toast.warning("Para apoderados con IPE es obligatorio ingresar País de Origen y Documento Extranjero.");
        return;
      }
      if (!nuevoEstudiante.nombres_apoderado.trim() || !nuevoEstudiante.apellido_paterno_apoderado.trim()) {
        toast.warning("Complete el nombre y apellido del apoderado titular.");
        return;
      }
      const errTel = validarTelefono(nuevoEstudiante.telefono_apoderado, 'movil');
      if (errTel) { toast.warning(`Teléfono del apoderado titular: ${errTel}`); return; }
      if (nuevoEstudiante.telefono_fijo_apoderado) {
        const errFijo = validarTelefono(nuevoEstudiante.telefono_fijo_apoderado, 'fijo');
        if (errFijo) { toast.warning(`Teléfono fijo del apoderado titular: ${errFijo}`); return; }
      }
      if (!nuevoEstudiante.correo_apoderado.trim()) {
        toast.warning("El correo del apoderado titular es obligatorio.");
        return;
      }
      if (!domicilioValido(domApoderado)) {
        toast.warning("Complete el domicilio del apoderado: calle, número y comuna son obligatorios.");
        return;
      }
      }
      if (nuevoEstudiante.tiene_suplente) {
        if (!nuevoEstudiante.run_suplente.trim()) { toast.warning("Debe ingresar el RUT del Apoderado Suplente."); return; }
        if (!validarRun(nuevoEstudiante.run_suplente)) { toast.warning(mensajeRun(nuevoEstudiante.run_suplente, 'RUN del apoderado suplente')); return; }
        if (!nuevoEstudiante.nombres_suplente.trim() || !nuevoEstudiante.apellido_paterno_suplente.trim()) {
          toast.warning("Complete el nombre y apellido del apoderado suplente.");
          return;
        }
        if (nuevoEstudiante.telefono_suplente) {
          const errTelSup = validarTelefono(nuevoEstudiante.telefono_suplente, 'cualquiera');
          if (errTelSup) { toast.warning(`Teléfono del apoderado suplente: ${errTelSup}`); return; }
        }
      }
      // Padre y madre (ficha EDE): se elige quién es cada uno; "otra persona" exige nombre y un dato de contacto.
      const errEde = validarFichaEde(fichaEde);
      if (errEde) { toast.warning(errEde); return; }
      for (const [rol, etiqueta] of [['padre', 'del padre'], ['madre', 'de la madre']] as const) {
        const p = fichaEde[rol] || {};
        if (fichaEde[`${rol}_es`] === 'otra' && !fichaEde[`sin_datos_${rol}`] && p.rut && p.rut.trim() && !validarRun(p.rut)) {
          toast.warning(mensajeRun(p.rut, `RUN ${etiqueta}`));
          return;
        }
      }
      setPasoCrear(3);
    }
  };

  const irPasoAnteriorCrear = () => {
    setPasoCrear(prev => Math.max(1, prev - 1));
  };

  const handleCrearEstudiante = async (e?: React.FormEvent): Promise<{ id_estudiante: number | null; run: string } | null> => {
    e?.preventDefault();
    if (creadoRef.current) return creadoRef.current;
    if (!nuevoEstudiante.cesfam.trim() || !nuevoEstudiante.centro_emergencia.trim()) {
      toast.warning("Por favor complete el CESFAM y Centro de Emergencias en la Ficha Médica.");
      return null;
    }

    setCreando(true);
    const token = localStorage.getItem('token');
    const cabeceras = { 'Authorization': `Bearer ${token}` };

    try {
      // Revalida que el RUN no exista: evita duplicados si alguien lo creó mientras se llenaba el formulario.
      const existe = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(nuevoEstudiante.run)}`, { headers: cabeceras });
      if (existe.ok) {
        throw new Error('Este estudiante ya existe en el RGM. Búsquelo por su RUN y use «Matricular».');
      }

      // El domicilio compuesto y los campos desglosados viajan juntos (el backend exige calle, número y comuna).
      const payload = {
        ...nuevoEstudiante,
        domicilio: componerDomicilio(domEstudiante),
        domicilio_apoderado: componerDomicilio(domApoderado),
        id_establecimiento: idEstablecimiento ? Number(idEstablecimiento) : null,
      };
      const respuesta = await fetch(`${API_BASE_URL}/estudiante`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...cabeceras },
        body: JSON.stringify(payload),
      });

      if (!respuesta.ok) {
        const errorData = await respuesta.json().catch(() => ({}));
        throw new Error(typeof errorData.detail === 'string' ? errorData.detail : 'Error al guardar el estudiante.');
      }
      const creado = await respuesta.json().catch(() => ({}));
      const resultado = { id_estudiante: (creado?.id_estudiante ?? creado?.id ?? null) as number | null, run: nuevoEstudiante.run };
      creadoRef.current = resultado;

      // Si el apoderado es tutor legal designado y se adjuntó archivo, subirlo
      if (nuevoEstudiante.relacion_estudiante === PARENTESCO_REQUIERE_DOCUMENTO && archivoTutor) {
        try {
          const formArchivo = new FormData();
          formArchivo.append('archivo', archivoTutor);
          await fetch(`${API_BASE_URL}/estudiante/${nuevoEstudiante.run}/documento-tutor`, {
            method: 'POST',
            headers: cabeceras,
            body: formArchivo
          });
        } catch (uploadErr) {
          console.warn("Advertencia al subir archivo de tutoría:", uploadErr);
        }
      }

      // Padre y madre (ficha EDE). Si falla no se deshace el estudiante: se avisa y se completa desde su ficha.
      try {
        const resEde = await fetch(`${API_BASE_URL}/estudiante/${encodeURIComponent(nuevoEstudiante.run)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json', ...cabeceras },
          body: JSON.stringify({ ficha_ede: fichaEdeParaEnviar(fichaEde) }),
        });
        if (!resEde.ok) throw new Error('respuesta no exitosa');
      } catch {
        toast.warning("El estudiante quedó registrado, pero no se pudieron guardar los datos del padre y la madre. Complételos después desde su ficha.");
      }

      toast.success("Estudiante ingresado exitosamente al registro.");
      return resultado;
    } catch (err: any) {
      toast.error(err.message || "Error al crear el estudiante.");
      return null;
    } finally {
      setCreando(false);
    }
  };

  return {
    pasoCrear, setPasoCrear, irSiguientePasoCrear, irPasoAnteriorCrear,
    nuevoEstudiante, setNuevoEstudiante, handleCrearEstudiante, creando,
    buscarSugerencias, buscandoMapa, sugerenciasMapa, seleccionarDireccion,
    archivoTutor, setArchivoTutor,
    domEstudiante, setDomEstudiante, domApoderado, setDomApoderado, copiarDomicilioAlumno,
    fichaEde, setFichaEde, titularRef, suplenteRef,
  };
};
