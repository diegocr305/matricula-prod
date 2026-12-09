import { useEffect, useState } from 'react';
import { FileDown, Loader2, X } from 'lucide-react';
import { MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_MB } from '../../../utils/fileValidation';
import {
  OPCIONES_RELIGION, EXTENSIONES_ESCANEO, descargarFichaFirmaManual, registrarFirmaManual, listarRespaldosMatricula,
  type RespaldoMatricula,
} from '../utils/firmaManual';

interface Props {
  idMatricula: number | null;
  estudiante?: string;
  onCerrar: () => void;
  /** Se llama tras registrar la firma (para recargar la grilla). */
  onListo: () => void;
  /** Abrir directo en «Registrar firma manual» (desde Respaldos: la ficha ya está firmada). */
  pasoInicial?: 1 | 2;
}

const CLASE_SELECT = 'w-full h-9 border border-gray-300 rounded-md px-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#006BB9]';

/** Firma manual (papel): descargar la ficha para firmar y registrar las respuestas con el escaneo. */
export default function ModalFirmaManual({ idMatricula, estudiante, onCerrar, onListo, pasoInicial = 1 }: Props) {
  const [paso, setPaso] = useState<1 | 2>(pasoInicial);
  const [respaldos, setRespaldos] = useState<RespaldoMatricula[]>([]);
  const [idDocumento, setIdDocumento] = useState('');
  const [religion, setReligion] = useState('');
  const [acepta, setAcepta] = useState('');
  const [entrevista, setEntrevista] = useState('');
  const [imagen, setImagen] = useState('');
  const [presente, setPresente] = useState(false);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [errorArchivo, setErrorArchivo] = useState('');
  const [descargando, setDescargando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [listo, setListo] = useState(false);
  useEffect(() => {
    if (idMatricula == null || paso !== 2) return;
    listarRespaldosMatricula(idMatricula).then(setRespaldos).catch(() => setRespaldos([]));
  }, [idMatricula, paso]);
  if (idMatricula == null) return null;

  const completo = !!religion && !!acepta && !!entrevista && !!imagen && presente && (!!idDocumento || (!!archivo && !errorArchivo));

  const elegirArchivo = (f: File | null) => {
    setArchivo(f);
    setErrorArchivo('');
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase();
    if (!EXTENSIONES_ESCANEO.includes(ext)) setErrorArchivo('El escaneo debe ser un archivo PDF, JPG o PNG.');
    else if (f.size > MAX_FILE_SIZE_BYTES) setErrorArchivo(`El archivo supera el máximo de ${MAX_FILE_SIZE_MB} MB.`);
  };

  const descargar = async () => {
    setDescargando(true);
    setError('');
    try { await descargarFichaFirmaManual(idMatricula); }
    catch (e: any) { setError(e.message || 'No se pudo descargar la ficha.'); }
    finally { setDescargando(false); }
  };

  const registrar = async () => {
    if (!completo) return;
    setEnviando(true);
    setError('');
    try {
      await registrarFirmaManual(idMatricula, {
        opcion_religion: religion, acepta_compromiso: acepta === 'SI', autoriza_entrevista: entrevista === 'SI',
        autoriza_imagen: imagen === 'SI', declaracion_presente: presente,
        ...(idDocumento ? { id_documento: Number(idDocumento) } : { archivo }),
      });
      setListo(true);
      onListo();
    } catch (e: any) {
      setError(e.message || 'Error de conexión.');
    } finally {
      setEnviando(false);
    }
  };

  const siNo = (valor: string, cambiar: (v: string) => void, etiquetas: [string, string], id: string) => (
    <select id={id} value={valor} onChange={(e) => cambiar(e.target.value)} className={CLASE_SELECT}>
      <option value="">Seleccione…</option>
      <option value="SI">{etiquetas[0]}</option>
      <option value="NO">{etiquetas[1]}</option>
    </select>
  );

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-labelledby="titulo-firma-manual">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4 my-8">
        <div className="flex items-start justify-between gap-3">
          <h2 id="titulo-firma-manual" className="text-lg font-bold text-[#25306B]">Firma manual (papel)</h2>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        {estudiante && <p className="text-sm text-gray-700 font-medium">{estudiante}</p>}

        {listo ? (
          <div className="space-y-4">
            <p role="status" className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">
              Firma manual registrada. La matrícula quedó firmada (papel) y el escaneo quedó guardado.
            </p>
            <div className="flex justify-end">
              <button type="button" onClick={onCerrar} className="h-9 px-4 rounded-md bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-semibold">Cerrar</button>
            </div>
          </div>
        ) : (
          <>
            <p className="text-xs text-gray-600">
              Úselo cuando el apoderado no pudo firmar con Clave Única en SIMPLE (Clave Única bloqueada, SIMPLE caído o sin Clave Única).
              El apoderado debe estar presente.
            </p>
            <ol className="flex gap-2 text-xs font-semibold" aria-label="Pasos">
              <li className={`px-2 py-1 rounded ${paso === 1 ? 'bg-[#25306B] text-white' : 'bg-gray-100 text-gray-600'}`}>1. Descargar ficha</li>
              <li className={`px-2 py-1 rounded ${paso === 2 ? 'bg-[#25306B] text-white' : 'bg-gray-100 text-gray-600'}`}>2. Registrar firma manual</li>
            </ol>

            {paso === 1 ? (
              <div className="space-y-3">
                <p className="text-sm text-gray-700">
                  Descargue e imprima la ficha. Contiene los datos de la matrícula, las cuatro autorizaciones con casillas para marcar a mano,
                  y las líneas de firma, RUN y fecha del apoderado.
                </p>
                <button type="button" onClick={descargar} disabled={descargando}
                  className="inline-flex items-center gap-2 h-9 px-4 rounded-md border border-[#006BB9] text-[#006BB9] hover:bg-blue-50 text-sm font-semibold disabled:opacity-50">
                  {descargando ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <FileDown size={16} aria-hidden="true" />}
                  Descargar ficha para firmar
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-gray-600">Transcriba lo que el apoderado marcó en el papel y suba el escaneo de la ficha firmada.</p>
                <div>
                  <label htmlFor="fm-religion" className="block text-xs font-bold text-gray-700 uppercase mb-1">Opción de religión</label>
                  <select id="fm-religion" value={religion} onChange={(e) => setReligion(e.target.value)} className={CLASE_SELECT}>
                    <option value="">Seleccione…</option>
                    {OPCIONES_RELIGION.map(o => <option key={o.valor} value={o.valor}>{o.etiqueta}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor="fm-acepta" className="block text-xs font-bold text-gray-700 uppercase mb-1">Reglamento Interno y acta de compromiso</label>
                  {siNo(acepta, setAcepta, ['Acepta', 'No acepta'], 'fm-acepta')}
                </div>
                <div>
                  <label htmlFor="fm-entrevista" className="block text-xs font-bold text-gray-700 uppercase mb-1">Autorización de entrevistas</label>
                  {siNo(entrevista, setEntrevista, ['Autoriza', 'No autoriza'], 'fm-entrevista')}
                </div>
                <div>
                  <label htmlFor="fm-imagen" className="block text-xs font-bold text-gray-700 uppercase mb-1">Autorización de uso de imagen</label>
                  {siNo(imagen, setImagen, ['Autoriza', 'No autoriza'], 'fm-imagen')}
                </div>
                {respaldos.length > 0 && (
                  <div>
                    <label htmlFor="fm-doc" className="block text-xs font-bold text-gray-700 uppercase mb-1">Usar un documento ya adjunto</label>
                    <select id="fm-doc" value={idDocumento} onChange={(e) => setIdDocumento(e.target.value)} className={CLASE_SELECT}>
                      <option value="">No, subir un archivo nuevo</option>
                      {respaldos.map(r => (
                        <option key={r.id_documento} value={r.id_documento}>
                          {r.tipo_texto} · {r.nombre_archivo} · {new Date(r.fecha_carga).toLocaleDateString('es-CL')}
                        </option>
                      ))}
                    </select>
                    <p className="text-[11px] text-gray-500 mt-1">Si el escaneo ya se subió en «Respaldos», elíjalo aquí y no lo suba otra vez.</p>
                  </div>
                )}
                {!idDocumento && (
                <div>
                  <label htmlFor="fm-archivo" className="block text-xs font-bold text-gray-700 uppercase mb-1">Escaneo de la ficha firmada (obligatorio)</label>
                  <input id="fm-archivo" type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => elegirArchivo(e.target.files?.[0] || null)}
                    className="block w-full text-sm" />
                  <p className="text-[11px] text-gray-500 mt-1">PDF, JPG o PNG, máximo {MAX_FILE_SIZE_MB} MB.</p>
                  {errorArchivo && <p className="text-xs text-red-600 mt-1" role="alert">{errorArchivo}</p>}
                </div>
                )}
                <label className="flex items-start gap-2 text-xs text-gray-700 cursor-pointer">
                  <input type="checkbox" checked={presente} onChange={(e) => setPresente(e.target.checked)} className="mt-0.5" />
                  Declaro que el apoderado estuvo presente y firmó esta ficha en mi presencia.
                </label>
              </div>
            )}

            {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
            <div className="flex justify-between gap-2">
              <button type="button" onClick={onCerrar} className="h-9 px-4 rounded-md border border-gray-300 text-sm text-gray-700 hover:bg-gray-50">Cancelar</button>
              {paso === 1 ? (
                <button type="button" onClick={() => setPaso(2)} className="h-9 px-4 rounded-md bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-semibold">
                  Ya tengo la ficha firmada
                </button>
              ) : (
                <div className="flex gap-2">
                  <button type="button" onClick={() => setPaso(1)} className="h-9 px-4 rounded-md border border-gray-300 text-sm text-gray-700 hover:bg-gray-50">Volver</button>
                  <button type="button" onClick={registrar} disabled={!completo || enviando}
                    className="inline-flex items-center gap-2 h-9 px-4 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed">
                    {enviando && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
                    Registrar firma manual
                  </button>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
