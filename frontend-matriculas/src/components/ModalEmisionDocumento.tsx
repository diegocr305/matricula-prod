import React from 'react';
import { FileText, Mail, X, CheckCircle, Send, Download, Eye } from 'lucide-react';
import { useModalEmisionDocumento } from './hooks/useModalEmisionDocumento';
import { API_BASE_URL } from '../config/api';
import AvisoRestriccionesEstudiante from '../features/restricciones/AvisoRestriccionesEstudiante';

interface ModalEmisionProps {
  isOpen: boolean;
  onClose: () => void;
  idMatricula: number;
  nombreAlumno: string;
  emailApoderado?: string; 
  tipoDocumento: 'MATRICULA' | 'RETIRO' | 'CAMBIO_CURSO';
  /** RUN del estudiante: si tiene restricciones vigentes (orden judicial) se muestra un aviso antes de emitir o enviar. */
  rutAlumno?: string;
}

export default function ModalEmisionDocumento({
  isOpen, onClose, idMatricula, nombreAlumno, emailApoderado, tipoDocumento, rutAlumno
}: ModalEmisionProps) {
  
  const {
    enviarApoderado, setEnviarApoderado,
    correoApoderado,
    enviarOtro, setEnviarOtro,
    correoOtro, setCorreoOtro,
    cargando,
    mensajeExito,
    mostrarVisor, setMostrarVisor,
    estadoCert, bloqueado, automatico, puedeEnviar,
    sinCorreoTitular, correoDelSistema, unicoDestino,
    getTitulo,
    handleEnviarCorreos,
    handleDescargarLocal
  } = useModalEmisionDocumento(idMatricula, tipoDocumento, emailApoderado, onClose);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden">
        
        <div className="bg-blue-600 p-4 flex justify-between items-center text-white">
          <div className="flex items-center gap-2">
            <FileText size={20} />
            <h2 className="font-bold">{getTitulo()}</h2>
          </div>
          <button onClick={onClose} className="hover:bg-blue-700 p-1 rounded-full transition-colors"><X size={20}/></button>
        </div>

        <div className="p-6 space-y-5">
          {mensajeExito ? (
            <div className="text-center py-6 space-y-3">
              <CheckCircle size={48} className="text-green-500 mx-auto" />
              <p className="font-bold text-gray-800 text-lg">{mensajeExito}</p>
            </div>
          ) : (
            <>
              <AvisoRestriccionesEstudiante rut={rutAlumno} contexto="Antes de entregar o enviar el documento, verifique a quién se le entrega." />
              <div className="bg-blue-50 text-blue-800 p-3 rounded-lg text-sm font-medium flex justify-between items-center">
                <div>
                  <p className="text-xs text-blue-600 uppercase font-bold">Estudiante</p>
                  <p className="font-bold">{nombreAlumno}</p>
                </div>
                <button 
                  onClick={() => setMostrarVisor(true)}
                  className="bg-white text-blue-700 border border-blue-300 hover:bg-blue-100 px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-sm transition-colors"
                >
                  <Eye size={14} /> Ver PDF
                </button>
              </div>

              <div className="space-y-3">
                <h3 className="font-bold text-gray-700 text-sm flex items-center gap-2">
                  <Mail size={16} /> Enviar Comprobante por Correo
                </h3>
        
                {estadoCert && (
                  <div className={`p-3 rounded-lg border text-xs ${bloqueado ? 'bg-red-50 border-red-200 text-red-700' : estadoCert.variante === 'matricula_anticipada' ? 'bg-amber-50 border-amber-200 text-amber-800' : 'bg-green-50 border-green-200 text-green-800'}`}>
                    <p className="font-bold">
                      {bloqueado ? 'Emisión bloqueada' : estadoCert.variante === 'matricula_anticipada' ? 'Se emitirá Certificado de matrícula (sin «Alumno Regular»)' : 'Se emitirá como Alumno Regular'}
                    </p>
                    <p>{estadoCert.mensaje}</p>
                    {estadoCert.aviso && <p className="mt-1">{estadoCert.aviso}</p>}
                  </div>
                )}
                {automatico && (
                  <p className="text-xs text-blue-700 bg-blue-50 border border-blue-200 rounded-lg p-2">
                    El envío automático está activo: el certificado también se enviará al apoderado titular al emitirlo.
                  </p>
                )}
                {/* BLOQUE APODERADO TITULAR */}
                <div className={`p-3 border rounded-lg transition-colors ${enviarApoderado ? 'bg-gray-50 border-blue-300' : 'hover:bg-gray-50'}`}>
                  <label className="flex items-center gap-3 cursor-pointer">
                    <input type="checkbox" checked={enviarApoderado} disabled={!correoApoderado} onChange={(e) => setEnviarApoderado(e.target.checked)} className="w-5 h-5 text-blue-600 rounded" />
                    <div>
                      <p className="text-sm font-bold text-gray-800">Enviar al apoderado titular</p>
                      {correoApoderado ? (
                        <>
                          <p className="text-xs text-gray-700">{correoApoderado}</p>
                          {correoDelSistema && <p className="text-[11px] text-gray-500">Correo registrado en el sistema</p>}
                        </>
                      ) : sinCorreoTitular ? (
                        <p className="text-xs text-amber-700">El titular no tiene correo registrado. Puede escribir uno en «Enviar a otro correo» o descargar el PDF.</p>
                      ) : (
                        <p className="text-xs text-gray-500">Buscando el correo del titular…</p>
                      )}
                    </div>
                  </label>
                </div>
                {/* BLOQUE OTRO CORREO */}
                <div className={`p-3 border rounded-lg transition-colors ${enviarOtro ? 'bg-gray-50 border-blue-300' : 'hover:bg-gray-50'}`}>
                  <label className="flex items-center gap-3 cursor-pointer mb-2">
                    <input type="checkbox" checked={enviarOtro} onChange={(e) => setEnviarOtro(e.target.checked)} className="w-5 h-5 text-blue-600 rounded" />
                    <p className="text-sm font-bold text-gray-800">Enviar a otro correo</p>
                  </label>
                  {enviarOtro && (
                    <input
                      type="email"
                      placeholder="Ingrese el correo de destino..."
                      value={correoOtro}
                      onChange={(e) => setCorreoOtro(e.target.value)}
                      autoFocus={sinCorreoTitular}
                      className="w-full border border-gray-300 p-2.5 rounded-lg text-sm outline-none focus:ring-2 focus:ring-blue-500"
                    />
                  )}
                </div>
              </div>
              <div className="flex gap-3 pt-4 border-t mt-4">
                <button 
                  className="flex-1 bg-gray-100 hover:bg-gray-200 text-gray-700 font-bold py-2 rounded-lg flex justify-center items-center gap-2 transition-colors text-sm"
                  onClick={handleDescargarLocal}
                  disabled={bloqueado}
                >
                  <Download size={16} /> Descargar PDF
                </button>
                <button 
                  onClick={handleEnviarCorreos}
                  disabled={cargando || !puedeEnviar}
                  className="flex-1 bg-blue-600 hover:bg-blue-700 text-white font-bold py-2 rounded-lg flex justify-center items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed transition-colors text-sm"
                >
                  {cargando ? 'Enviando...' : <><Send size={16} /> {unicoDestino ? `Enviar a ${unicoDestino}` : 'Enviar Correos'}</>}
                </button>
              </div>
            </>
          )}
        </div>
      </div>

      {mostrarVisor && (
        <div className="fixed inset-0 bg-black bg-opacity-70 z-60 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl w-full max-w-4xl h-[85vh] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-gray-200 flex justify-between items-center bg-gray-50">
              <h3 className="text-sm font-bold text-gray-800">Vista Previa del Certificado Oficial</h3>
              <button onClick={() => setMostrarVisor(false)} className="px-4 py-1.5 text-gray-700 bg-gray-200 hover:bg-gray-300 rounded-lg text-xs font-bold transition-colors">
                Cerrar Visor
              </button>
            </div>
            <div className="flex-1 bg-gray-200 p-2">
              <iframe src={`${API_BASE_URL}/matriculas/${idMatricula}/certificado?tipo=${tipoDocumento}&token=${localStorage.getItem('token') || ''}`} 
                className="w-full h-full rounded shadow-sm bg-white" 
                title="Visor PDF Oficial"/>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}