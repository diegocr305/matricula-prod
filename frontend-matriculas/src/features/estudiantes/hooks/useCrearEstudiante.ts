// hooks/useCrearEstudiante.ts
// Estado y validaciones del formulario "estudiante nuevo" (3 sub-pasos: estudiante, apoderados, ficha médica).
// Se reutiliza dentro del asistente "Matricular estudiante" (caso: el alumno no existe en el RGM).
import React, { useRef, useState } from 'react';
import { API_BASE_URL } from '../../../config/api';
import { useToast } from '../../../components/Toast';
import { PARENTESCO_REQUIERE_DOCUMENTO } from '../../../config/parentescos';
export interface NuevoEstudianteForm {
  run: string;
  nombres: string;
  apellido_paterno: string;
  apellido_materno: string;
  fecha_nacimiento: string;
  sexo: string;
  domicilio: string;
  latitud: string;
  longitud: string;
  pais_origen_estudiante?: string;
  doc_extranjero_estudiante?: string;

  run_apoderado: string;
  nombres_apoderado: string;
  apellido_paterno_apoderado: string;
  apellido_materno_apoderado: string;
  domicilio_apoderado: string;
  telefono_apoderado: string;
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

export const validarRUT = (rutCompleto: string) => {
  if (!/^[0-9]+[-|‐]{1}[0-9kK]{1}$/.test(rutCompleto)) return false;
  const tmp = rutCompleto.split('-');
  const rut = tmp[0];
  let digv = tmp[1]; 
  if (digv === 'K') digv = 'k';
  
  let M = 0, S = 1;
  let rutNum = parseInt(rut, 10);
  for (; rutNum; rutNum = Math.floor(rutNum / 10)) {
    S = (S + rutNum % 10 * (9 - M++ % 6)) % 11;
  }
  const dvEsperado = S ? (S - 1).toString() : 'k';
  return digv === dvEsperado;
};

const ESTUDIANTE_INICIAL: NuevoEstudianteForm = {
  run: '', nombres: '', apellido_paterno: '', apellido_materno: '', fecha_nacimiento: '', sexo: 'Masculino',
  domicilio: '', latitud: '', longitud: '',
  pais_origen_estudiante: '', doc_extranjero_estudiante: '',
  
  run_apoderado: '', nombres_apoderado: '', apellido_paterno_apoderado: '', apellido_materno_apoderado: '',
  domicilio_apoderado: '', telefono_apoderado: '', correo_apoderado: '', relacion_estudiante: 'Madre',
  pais_origen_apoderado: '', doc_extranjero_apoderado: '',

  tiene_suplente: false,
  run_suplente: '', nombres_suplente: '', apellido_paterno_suplente: '', apellido_materno_suplente: '',
  domicilio_suplente: '', telefono_suplente: '', correo_suplente: '', relacion_suplente: '',

  sistema_salud: 'FONASA', letra_fonasa: 'A', cesfam: '', centro_emergencia: '',
  diagnostico_medico: 'No', medico_tratante: '', medicamento: '', alergias: '', nee: 'No', nee_tipo: 'No aplica'
};

export const useCrearEstudiante = () => {
  const { toast } = useToast();
  const [pasoCrear, setPasoCrear] = useState(1);
  const [creando, setCreando] = useState(false);
  const [archivoTutor, setArchivoTutor] = useState<File | null>(null);
  const [nuevoEstudiante, setNuevoEstudiante] = useState<NuevoEstudianteForm>(ESTUDIANTE_INICIAL);
  const [buscandoMapa, setBuscandoMapa] = useState(false);
  const [sugerenciasMapa, setSugerenciasMapa] = useState<any[]>([]);
  // Si el estudiante ya se creó y falla algo posterior, un reintento no lo vuelve a crear.
  const creadoRef = useRef<{ id_estudiante: number | null; run: string } | null>(null);
  const buscarSugerencias = async () => {
    if (!nuevoEstudiante.domicilio) {
      toast.warning("Primero escribe una calle o sector para buscar.");
      return;
    }
    setBuscandoMapa(true);
    setSugerenciasMapa([]); 
    try {
      const query = encodeURIComponent(nuevoEstudiante.domicilio);
      const respuesta = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${query}&countrycodes=cl&limit=5`);
      const datos = await respuesta.json();
      if (datos && datos.length > 0) {
        setSugerenciasMapa(datos);
      } else {
        toast.info("No se encontraron resultados en Chile. Intenta agregar la comuna, ej: 'Avenida Brasil, Valparaíso'.");
      }
    } catch (error) {
      toast.error("Hubo un error al conectar con el servicio de mapas.");
    } finally {
      setBuscandoMapa(false);
    }
  };

  const seleccionarDireccion = (lugar: any) => {
    setNuevoEstudiante({
      ...nuevoEstudiante,
      domicilio: lugar.display_name, 
      latitud: lugar.lat,
      longitud: lugar.lon
    });
    setSugerenciasMapa([]);
  };

  const irSiguientePasoCrear = () => {
    if (pasoCrear === 1) {
      const esIpe = nuevoEstudiante.run.replace(/[^0-9kK]/g, '').length >= 10;
      if (!nuevoEstudiante.run.trim()) { toast.warning("Debe ingresar el RUN o IPE del estudiante."); return; }
      if (!esIpe && !validarRUT(nuevoEstudiante.run)) { toast.warning("El RUT del estudiante no es válido."); return; }
      if (esIpe && (!nuevoEstudiante.pais_origen_estudiante || !nuevoEstudiante.doc_extranjero_estudiante)) {
        toast.warning("Para estudiantes con IPE es obligatorio ingresar País de Origen y Documento Extranjero.");
        return;
      }
      if (!nuevoEstudiante.nombres.trim() || !nuevoEstudiante.apellido_paterno.trim() || !nuevoEstudiante.fecha_nacimiento) {
        toast.warning("Por favor complete los nombres, apellidos y fecha de nacimiento del estudiante.");
        return;
      }
      if (!nuevoEstudiante.domicilio.trim()) {
        toast.warning("Debe ingresar el domicilio del estudiante.");
        return;
      }
      setPasoCrear(2);
    } else if (pasoCrear === 2) {
      const esIpa = nuevoEstudiante.run_apoderado.replace(/[^0-9kK]/g, '').length >= 10;
      if (!nuevoEstudiante.relacion_estudiante) { toast.warning("Seleccione el parentesco del Apoderado Titular."); return; }
      if (nuevoEstudiante.relacion_estudiante === PARENTESCO_REQUIERE_DOCUMENTO && !archivoTutor) {
        toast.warning("Debe adjuntar el documento que acredite la tutoría legal.");
        return;
      }
      if (!nuevoEstudiante.run_apoderado.trim()) { toast.warning("Debe ingresar el RUT del Apoderado Titular."); return; }
      if (!esIpa && !validarRUT(nuevoEstudiante.run_apoderado)) { toast.warning("El RUT del Apoderado Titular no es válido."); return; }
      if (!nuevoEstudiante.nombres_apoderado.trim() || !nuevoEstudiante.apellido_paterno_apoderado.trim()) {
        toast.warning("Complete el nombre y apellido del apoderado titular.");
        return;
      }
      if (!nuevoEstudiante.telefono_apoderado.trim() || !nuevoEstudiante.correo_apoderado.trim()) {
        toast.warning("El teléfono y correo del apoderado titular son obligatorios.");
        return;
      }
      if (nuevoEstudiante.tiene_suplente) {
        if (!nuevoEstudiante.run_suplente.trim()) { toast.warning("Debe ingresar el RUT del Apoderado Suplente."); return; }
        if (!validarRUT(nuevoEstudiante.run_suplente)) { toast.warning("El RUT del Apoderado Suplente no es válido."); return; }
        if (!nuevoEstudiante.nombres_suplente.trim() || !nuevoEstudiante.apellido_paterno_suplente.trim()) {
          toast.warning("Complete el nombre y apellido del apoderado suplente.");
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

      const respuesta = await fetch(`${API_BASE_URL}/estudiante`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...cabeceras },
        body: JSON.stringify(nuevoEstudiante),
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
  };
};