// components/FormEstudianteNuevo.tsx
// Formulario de 3 sub-pasos (Estudiante, Apoderados, Ficha médica) para registrar un estudiante que no existe en el RGM.
// Se usa dentro del asistente "Matricular estudiante". Debe renderizarse FUERA de otro <form> (no se anidan formularios).
import { useEffect } from 'react';
import { ChevronLeft, ChevronRight, Check, Activity, Stethoscope, ShieldAlert } from 'lucide-react';
import SelectParentesco from '../../../components/SelectParentesco';
import SubirArchivo from '../../../components/SubirArchivo';
import { MAX_FILE_SIZE_BYTES } from '../../../utils/fileValidation';
import { PARENTESCO_REQUIERE_DOCUMENTO } from '../../../config/parentescos';
import { useCrearEstudiante, formatearRUT } from '../hooks/useCrearEstudiante';

interface Props {
  rutInicial?: string;
  onCreado: (res: { id_estudiante: number | null; run: string }) => void;
  onCancelar?: () => void;
  ocultarCabecera?: boolean;
}

export default function FormEstudianteNuevo({ rutInicial, onCreado, onCancelar, ocultarCabecera = false }: Props) {
  const {
    pasoCrear, irSiguientePasoCrear, irPasoAnteriorCrear,
    nuevoEstudiante, setNuevoEstudiante, handleCrearEstudiante, creando,
    buscarSugerencias, buscandoMapa, sugerenciasMapa, seleccionarDireccion,
    archivoTutor, setArchivoTutor,
  } = useCrearEstudiante();

  useEffect(() => {
    if (rutInicial) setNuevoEstudiante(prev => (prev.run ? prev : { ...prev, run: formatearRUT(rutInicial) }));
  }, [rutInicial]);

  const esIpeEstudiante = nuevoEstudiante.run.replace(/[^0-9kK]/g, '').length >= 10;
  const esIpaApoderado = nuevoEstudiante.run_apoderado.replace(/[^0-9kK]/g, '').length >= 10;

  const enviar = async (e: React.FormEvent) => {
    const res = await handleCrearEstudiante(e);
    if (res) onCreado(res);
  };

  return (
    <div className="space-y-4">
      {!ocultarCabecera && (
        <div className="flex items-center justify-between">
          <h3 className="text-xl font-bold text-gray-800">Registrar estudiante nuevo</h3>
          {onCancelar && <button type="button" onClick={onCancelar} className="text-sm font-semibold text-[#0F69C4] underline">Cancelar</button>}
        </div>
      )}
      <p className="text-xs text-gray-500">Subpaso {pasoCrear} de 3: {pasoCrear === 1 ? 'Estudiante' : pasoCrear === 2 ? 'Apoderados' : 'Ficha médica'}.</p>          <form onSubmit={enviar} className="space-y-6">
            
            {/* PASO 1: DATOS PERSONALES */}
            {pasoCrear === 1 && (
              <div className="bg-white p-6 sm:p-8 rounded-2xl shadow-sm border border-gray-200 space-y-6 animate-in fade-in slide-in-from-right-4 duration-200">
                <div className="border-b pb-4 flex items-center justify-between">
                  <div>
                    <h3 className="text-lg font-black text-gray-800">Paso 1: Identificación y Datos Personales del Estudiante</h3>
                    <p className="text-xs text-gray-500 mt-0.5">Ingrese los antecedentes de identidad y geolocalización de residencia del alumno.</p>
                  </div>
                  <span className="text-xs font-bold bg-blue-100 text-blue-800 px-3 py-1 rounded-full">Paso 1 de 3</span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">RUN o IPE <span className="text-red-500">*</span></label>
                    <input 
                      required type="text" placeholder="Ej: 21123456-7" 
                      value={nuevoEstudiante.run} 
                      onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, run: formatearRUT(e.target.value)})} 
                      className="w-full border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-blue-500 outline-none text-sm font-mono" 
                      maxLength={12} 
                    />
                  </div>

                  {esIpeEstudiante && (
                    <div className="col-span-full bg-blue-50 border border-blue-200 p-4 rounded-xl grid grid-cols-1 md:grid-cols-2 gap-4 animate-in fade-in duration-200">
                      <div>
                        <label className="block text-xs font-bold text-blue-900 mb-1">País de Origen del Estudiante <span className="text-red-500">*</span></label>
                        <input 
                          required 
                          type="text" 
                          placeholder="Ej: Venezuela, Colombia, Perú, etc." 
                          value={nuevoEstudiante.pais_origen_estudiante || ''} 
                          onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, pais_origen_estudiante: e.target.value})} 
                          className="w-full border border-blue-300 rounded-lg p-2 text-sm bg-white outline-none focus:ring-2 focus:ring-blue-500" 
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-blue-900 mb-1">Documento Nacional Extranjero <span className="text-red-500">*</span></label>
                        <input 
                          required type="text" placeholder="N° DNI o Pasaporte del Estudiante" 
                          value={nuevoEstudiante.doc_extranjero_estudiante || ''} 
                          onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, doc_extranjero_estudiante: e.target.value})} 
                          className="w-full border border-blue-300 rounded-lg p-2 text-sm bg-white" 
                        />
                      </div>
                    </div>
                  )}

                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Nombres <span className="text-red-500">*</span></label>
                    <input required type="text" value={nuevoEstudiante.nombres} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, nombres: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Paterno <span className="text-red-500">*</span></label>
                    <input required type="text" value={nuevoEstudiante.apellido_paterno} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_paterno: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Materno <span className="text-red-500">*</span></label>
                    <input required type="text" value={nuevoEstudiante.apellido_materno} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_materno: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Fecha de Nacimiento <span className="text-red-500">*</span></label>
                    <input required type="date" value={nuevoEstudiante.fecha_nacimiento} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, fecha_nacimiento: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Sexo <span className="text-red-500">*</span></label>
                    <select required value={nuevoEstudiante.sexo} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, sexo: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm bg-white">
                      <option value="Masculino">Masculino</option>
                      <option value="Femenino">Femenino</option>
                      <option value="No Informado">No Informado</option>
                    </select>
                  </div>
                </div>

                {/* Geolocalización */}
                <div className="relative pt-2 border-t">
                  <label className="block text-xs font-bold text-gray-700 mb-1">Domicilio Actual del Estudiante <span className="text-red-500">*</span></label>
                  <div className="flex gap-2">
                    <input 
                      required type="text" placeholder="Ej: Calle Prat 450, Valparaíso" 
                      value={nuevoEstudiante.domicilio} 
                      onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, domicilio: e.target.value, latitud: '', longitud: ''})} 
                      className="flex-1 border border-gray-300 rounded-lg p-2.5 text-sm" 
                    />
                    <button 
                      type="button" onClick={buscarSugerencias} disabled={buscandoMapa} 
                      className={`px-4 text-xs font-bold rounded-lg border transition-colors ${nuevoEstudiante.latitud ? 'bg-green-100 text-green-700 border-green-300' : 'bg-blue-600 text-white hover:bg-blue-700'}`}
                    >
                      {buscandoMapa ? 'Buscando...' : (nuevoEstudiante.latitud ? '✓ Validado' : '🔍 Validar Mapa')}
                    </button>
                  </div>
                  {sugerenciasMapa.length > 0 && (
                    <ul className="absolute z-20 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-xl max-h-48 overflow-y-auto">
                      {sugerenciasMapa.map((lugar: any, idx: number) => (
                        <li key={idx} onClick={() => seleccionarDireccion(lugar)} className="p-3 border-b hover:bg-blue-50 cursor-pointer text-sm">
                          {lugar.display_name}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="flex justify-end pt-4 border-t">
                  <button 
                    type="button" onClick={irSiguientePasoCrear} 
                    className="flex items-center gap-2 px-6 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-bold shadow-md transition-colors"
                  >
                    Siguiente: Apoderados <ChevronRight size={18} />
                  </button>
                </div>
              </div>
            )}

            {/* PASO 2: APODERADO TITULAR Y SUPLENTE */}
            {pasoCrear === 2 && (
              <div className="bg-white p-6 sm:p-8 rounded-2xl shadow-sm border border-gray-200 space-y-8 animate-in fade-in slide-in-from-right-4 duration-200">
                <div className="border-b pb-4 flex items-center justify-between">
                  <div>
                    <h3 className="text-lg font-black text-gray-800">Paso 2: Directorio de Apoderados</h3>
                    <p className="text-xs text-gray-500 mt-0.5">Defina al Apoderado Titular responsable y, de forma opcional pero recomendada, a su suplente de contacto.</p>
                  </div>
                  <span className="text-xs font-bold bg-blue-100 text-blue-800 px-3 py-1 rounded-full">Paso 2 de 3</span>
                </div>

                {/* Apoderado Titular */}
                <div className="space-y-4">
                  <h4 className="text-sm font-black text-emerald-800 uppercase tracking-wider flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-500"></span> 1. Apoderado Titular (Obligatorio)
                  </h4>
                  
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-emerald-50/50 p-5 rounded-xl border border-emerald-100">
                    <div className="md:col-span-2">
                      <label className="block text-xs font-bold text-gray-700 mb-1">Parentesco con el Estudiante <span className="text-red-500">*</span></label>
                      <SelectParentesco
                        required value={nuevoEstudiante.relacion_estudiante}
                        onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, relacion_estudiante: e.target.value})}
                        className="w-full border border-gray-300 rounded-lg p-2.5 text-sm bg-white"
                        placeholder="Seleccione parentesco..."
                      />
                    </div>

                    {nuevoEstudiante.relacion_estudiante === PARENTESCO_REQUIERE_DOCUMENTO && (
                      <div className="md:col-span-2 bg-orange-50 border border-orange-200 p-4 rounded-xl">
                        <label className="block text-xs font-bold text-orange-900 mb-2">Adjuntar Resolución Judicial / Notarial de Tutoría (PDF) <span className="text-red-500">*</span></label>
                        <SubirArchivo
                          etiqueta="Resolución de tutoría" accept=".pdf" maxBytes={MAX_FILE_SIZE_BYTES}
                          ayuda="Formato PDF. Máximo 5 MB."
                          archivos={archivoTutor ? [{ archivo: archivoTutor }] : []}
                          onAgregar={(a) => setArchivoTutor(a[0])}
                          onQuitar={() => setArchivoTutor(null)} />
                      </div>
                    )}

                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">RUT o Pasaporte <span className="text-red-500">*</span></label>
                      <input required type="text" placeholder="Ej: 12345678-9" value={nuevoEstudiante.run_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, run_apoderado: formatearRUT(e.target.value)})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm font-mono" maxLength={15} />
                    </div>

                    {esIpaApoderado && (
                      <div className="col-span-full bg-emerald-50 border border-emerald-200 p-4 rounded-xl grid grid-cols-1 md:grid-cols-2 gap-4 animate-in fade-in duration-200">
                        <div>
                          <label className="block text-xs font-bold text-emerald-900 mb-1">País de Origen del Apoderado Titular <span className="text-red-500">*</span></label>
                          <input 
                            required 
                            type="text" 
                            placeholder="Ej: Venezuela, Colombia, Perú, etc." 
                            value={nuevoEstudiante.pais_origen_apoderado || ''} 
                            onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, pais_origen_apoderado: e.target.value})} 
                            className="w-full border border-emerald-300 rounded-lg p-2 text-sm bg-white outline-none focus:ring-2 focus:ring-emerald-500" 
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-bold text-emerald-900 mb-1">Documento Nacional Extranjero (DNI o Pasaporte) <span className="text-red-500">*</span></label>
                          <input 
                            required type="text" placeholder="N° DNI o Pasaporte del Apoderado" 
                            value={nuevoEstudiante.doc_extranjero_apoderado || ''} 
                            onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, doc_extranjero_apoderado: e.target.value})} 
                            className="w-full border border-emerald-300 rounded-lg p-2 text-sm bg-white" 
                          />
                        </div>
                      </div>
                    )}
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Nombres <span className="text-red-500">*</span></label>
                      <input required type="text" value={nuevoEstudiante.nombres_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, nombres_apoderado: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Paterno <span className="text-red-500">*</span></label>
                      <input required type="text" value={nuevoEstudiante.apellido_paterno_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_paterno_apoderado: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Materno</label>
                      <input type="text" value={nuevoEstudiante.apellido_materno_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_materno_apoderado: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Teléfono Móvil <span className="text-red-500">*</span></label>
                      <input required type="text" placeholder="+569..." value={nuevoEstudiante.telefono_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, telefono_apoderado: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Correo Electrónico <span className="text-red-500">*</span></label>
                      <input required type="email" value={nuevoEstudiante.correo_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, correo_apoderado: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-xs font-bold text-gray-700 mb-1">Domicilio del Apoderado <span className="text-red-500">*</span></label>
                      <div className="flex gap-2">
                        <input required type="text" value={nuevoEstudiante.domicilio_apoderado} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, domicilio_apoderado: e.target.value})} className="flex-1 border border-gray-300 rounded-lg p-2.5 text-sm" />
                        <button type="button" onClick={() => setNuevoEstudiante({...nuevoEstudiante, domicilio_apoderado: nuevoEstudiante.domicilio})} className="px-3 bg-emerald-100 text-emerald-800 text-xs font-bold rounded-lg hover:bg-emerald-200 transition-colors">Copiar Estudiante</button>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Apoderado Suplente */}
                <div className="space-y-4 pt-4 border-t">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-black text-gray-700 uppercase tracking-wider flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-gray-400"></span> 2. Apoderado Suplente (Opcional)
                    </h4>
                    <label className="flex items-center gap-2 cursor-pointer text-xs font-bold text-blue-700 bg-blue-50 px-3 py-1.5 rounded-lg border border-blue-200">
                      <input 
                        type="checkbox" checked={nuevoEstudiante.tiene_suplente} 
                        onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, tiene_suplente: e.target.checked})} 
                        className="rounded text-blue-600 focus:ring-blue-500"
                      />
                      Habilitar registro de Suplente
                    </label>
                  </div>

                  {nuevoEstudiante.tiene_suplente ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-gray-50 p-5 rounded-xl border border-gray-200 animate-in fade-in duration-200">
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">RUT Suplente <span className="text-red-500">*</span></label>
                        <input required={nuevoEstudiante.tiene_suplente} type="text" placeholder="Ej: 15987654-3" value={nuevoEstudiante.run_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, run_suplente: formatearRUT(e.target.value)})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm font-mono" maxLength={12} />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Parentesco / Relación</label>
                        <SelectParentesco value={nuevoEstudiante.relacion_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, relacion_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm bg-white" placeholder="Seleccione parentesco..." />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Nombres <span className="text-red-500">*</span></label>
                        <input required={nuevoEstudiante.tiene_suplente} type="text" value={nuevoEstudiante.nombres_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, nombres_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Paterno <span className="text-red-500">*</span></label>
                        <input required={nuevoEstudiante.tiene_suplente} type="text" value={nuevoEstudiante.apellido_paterno_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_paterno_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Apellido Materno</label>
                        <input type="text" placeholder="Segundo apellido (opcional)" value={nuevoEstudiante.apellido_materno_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, apellido_materno_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Teléfono Móvil <span className="text-red-500">*</span></label>
                        <input required={nuevoEstudiante.tiene_suplente} type="text" placeholder="+569..." value={nuevoEstudiante.telefono_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, telefono_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Correo Electrónico</label>
                        <input type="email" value={nuevoEstudiante.correo_suplente} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, correo_suplente: e.target.value})} className="w-full border border-gray-300 rounded-lg p-2.5 text-sm" />
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-gray-400 italic">No se registrará un apoderado suplente para este alumno.</p>
                  )}
                </div>

                <div className="flex justify-between pt-4 border-t">
                  <button type="button" onClick={irPasoAnteriorCrear} className="flex items-center gap-2 px-6 py-2.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl font-bold transition-colors">
                    <ChevronLeft size={18} /> Volver
                  </button>
                  <button type="button" onClick={irSiguientePasoCrear} className="flex items-center gap-2 px-6 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-bold shadow-md transition-colors">
                    Siguiente: Ficha Médica <ChevronRight size={18} />
                  </button>
                </div>
              </div>
            )}

            {/* PASO 3: FICHA MÉDICA COMPLETA */}
            {pasoCrear === 3 && (
              <div className="bg-white p-6 sm:p-8 rounded-2xl shadow-sm border border-gray-200 space-y-6 animate-in fade-in slide-in-from-right-4 duration-200">
                <div className="border-b pb-4 flex items-center justify-between">
                  <div>
                    <h3 className="text-lg font-black text-gray-800">Paso 3: Ficha Médica y Antecedentes Clínicos</h3>
                    <p className="text-xs text-gray-500 mt-0.5">Toda la información de previsión, centros de atención y condiciones médicas declaradas.</p>
                  </div>
                  <span className="text-xs font-bold bg-blue-100 text-blue-800 px-3 py-1 rounded-full">Paso 3 de 3</span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  {/* Cobertura */}
                  <div className="p-5 bg-gray-50 rounded-xl border border-gray-200 space-y-4">
                    <h4 className="text-xs font-black text-gray-600 uppercase tracking-wider flex items-center gap-1.5 border-b pb-2">
                      <Activity size={16} className="text-blue-600" /> Cobertura Asistencial
                    </h4>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Previsión / Sistema <span className="text-red-500">*</span></label>
                      <select value={nuevoEstudiante.sistema_salud} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, sistema_salud: e.target.value})} className="w-full border rounded-lg p-2 text-sm bg-white">
                        <option value="FONASA">FONASA</option>
                        <option value="ISAPRE">ISAPRE</option>
                        <option value="DIPRECA">DIPRECA</option>
                        <option value="CAPREDENA">CAPREDENA</option>
                        <option value="Particular">Particular</option>
                        <option value="Sin Información">Sin Información</option>
                      </select>
                    </div>

                    {nuevoEstudiante.sistema_salud === 'FONASA' && (
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Tramo FONASA</label>
                        <select value={nuevoEstudiante.letra_fonasa} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, letra_fonasa: e.target.value})} className="w-full border rounded-lg p-2 text-sm bg-white">
                          <option value="A">Tramo A</option>
                          <option value="B">Tramo B</option>
                          <option value="C">Tramo C</option>
                          <option value="D">Tramo D</option>
                        </select>
                      </div>
                    )}

                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">CESFAM Asignado <span className="text-red-500">*</span></label>
                      <input required type="text" placeholder="Ej: CESFAM Jean y Marie Thierry" value={nuevoEstudiante.cesfam} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, cesfam: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Centro en Caso de Emergencia <span className="text-red-500">*</span></label>
                      <input required type="text" placeholder="Ej: Hospital Carlos Van Buren" value={nuevoEstudiante.centro_emergencia} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, centro_emergencia: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                    </div>
                  </div>

                  {/* Diagnóstico y Medicamentos */}
                  <div className="p-5 bg-gray-50 rounded-xl border border-gray-200 space-y-4">
                    <h4 className="text-xs font-black text-gray-600 uppercase tracking-wider flex items-center gap-1.5 border-b pb-2">
                      <Stethoscope size={16} className="text-emerald-600" /> Diagnóstico y Fármacos
                    </h4>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">¿Presenta Diagnóstico Médico? <span className="text-red-500">*</span></label>
                      <select value={nuevoEstudiante.diagnostico_medico} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, diagnostico_medico: e.target.value})} className="w-full border rounded-lg p-2 text-sm bg-white">
                        <option value="No">No</option>
                        <option value="Sí">Sí</option>
                      </select>
                    </div>

                    {nuevoEstudiante.diagnostico_medico === 'Sí' && (
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Nombre Médico Tratante</label>
                        <input type="text" placeholder="Dr/a..." value={nuevoEstudiante.medico_tratante} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, medico_tratante: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                      </div>
                    )}

                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Medicamentos Frecuentes / Permanentes</label>
                      <textarea rows={3} placeholder="Detalle medicamento y dosis, o deje vacío si no requiere..." value={nuevoEstudiante.medicamento} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, medicamento: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                    </div>
                  </div>

                  {/* Alergias e Inclusión */}
                  <div className="p-5 bg-gray-50 rounded-xl border border-gray-200 space-y-4">
                    <h4 className="text-xs font-black text-gray-600 uppercase tracking-wider flex items-center gap-1.5 border-b pb-2">
                      <ShieldAlert size={16} className="text-rose-600" /> Alergias e Inclusión (NEE)
                    </h4>
                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Alergias Alimentarias o Medicamentosas</label>
                      <textarea rows={2} placeholder="Ej: Alergia a la penicilina, maní, celiaquía..." value={nuevoEstudiante.alergias} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, alergias: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                    </div>

                    <div>
                      <label className="block text-xs font-bold text-gray-700 mb-1">Programa PIE / NEE <span className="text-red-500">*</span></label>
                      <select value={nuevoEstudiante.nee} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, nee: e.target.value})} className="w-full border rounded-lg p-2 text-sm bg-white">
                        <option value="No">No</option>
                        <option value="Sí">Sí</option>
                      </select>
                    </div>

                    {nuevoEstudiante.nee === 'Sí' && (
                      <div>
                        <label className="block text-xs font-bold text-gray-700 mb-1">Tipo de NEE Declarada</label>
                        <input type="text" placeholder="Ej: TEA, TDAH, DIL, etc." value={nuevoEstudiante.nee_tipo} onChange={(e) => setNuevoEstudiante({...nuevoEstudiante, nee_tipo: e.target.value})} className="w-full border rounded-lg p-2 text-sm" />
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex justify-between pt-6 border-t">
                  <button type="button" onClick={irPasoAnteriorCrear} className="flex items-center gap-2 px-6 py-2.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl font-bold transition-colors">
                    <ChevronLeft size={18} /> Volver
                  </button>
                  <button 
                    type="submit" disabled={creando} 
                    className="flex items-center gap-2 px-8 py-2.5 bg-blue-700 hover:bg-blue-800 text-white rounded-xl font-bold shadow-lg transition-all disabled:opacity-50"
                  >
                    {creando ? 'Guardando Registro Completo...' : <><Check size={20} /> Finalizar y Crear Estudiante</>}
                  </button>
                </div>
              </div>
            )}

          </form>
    </div>
  );
}