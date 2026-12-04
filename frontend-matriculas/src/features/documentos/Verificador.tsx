import { BadgeCheck, FileX, Lock, Search, ShieldAlert } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useVerificador, type ResultadoVerificacion } from './hooks/useVerificador';

const fechaCorta = (iso?: string | null) => {
  if (!iso) return '';
  const [a, m, d] = String(iso).slice(0, 10).split('-');
  return d && m && a ? `${d}-${m}-${a}` : String(iso);
};

function Fila({ etiqueta, valor, mono }: { etiqueta: string; valor?: string | null; mono?: boolean }) {
  if (!valor) return null;
  return (
    <div>
      <dt className="text-xs font-bold text-gray-500 uppercase">{etiqueta}</dt>
      <dd className={`text-sm text-gray-900 break-all ${mono ? 'font-mono text-xs' : ''}`}>{valor}</dd>
    </div>
  );
}

function Resultado({ r }: { r: ResultadoVerificacion }) {
  if (!r.valido) {
    return (
      <div role="alert" className="bg-red-50 border border-red-200 text-red-700 p-3 rounded-lg text-sm flex items-start gap-2">
        <FileX size={20} className="shrink-0 mt-0.5" />
        <p>{r.mensaje || 'No pudimos verificar este código. Revise que esté bien escrito.'}</p>
      </div>
    );
  }
  const anulado = r.estado === 'anulado';
  return (
    <div role="status" className={`rounded-lg border p-4 space-y-3 ${anulado ? 'bg-red-50 border-red-300' : 'bg-emerald-50 border-emerald-300'}`}>
      <div className={`flex items-center gap-2 font-bold ${anulado ? 'text-red-800' : 'text-emerald-800'}`}>
        {anulado ? <ShieldAlert size={22} /> : <BadgeCheck size={22} />}
        {anulado ? 'Documento auténtico, pero ANULADO' : 'Documento auténtico y vigente'}
      </div>
      {r.sensible ? (
        <p className="text-sm text-gray-700 flex items-start gap-2">
          <Lock size={16} className="shrink-0 mt-0.5" />
          Documento reservado. Solo se confirma que existe y su estado; el contenido solo lo ven las personas autorizadas.
        </p>
      ) : (
        <dl className="grid grid-cols-1 gap-2">
          <Fila etiqueta="Tipo de documento" valor={r.tipo} />
          <Fila etiqueta="Establecimiento" valor={r.colegio} />
          <Fila etiqueta="Fecha de emisión" valor={fechaCorta(r.fecha_emision)} />
          <Fila etiqueta="Iniciales del estudiante" valor={r.iniciales} />
        </dl>
      )}
      <dl>
        <Fila etiqueta="Estado" valor={anulado ? 'Anulado' : 'Vigente'} />
        <Fila etiqueta="Huella SHA-256" valor={r.huella} mono />
      </dl>
      {!anulado && <p className="text-xs text-gray-600">«Vigente» significa que el documento fue emitido por el sistema y no ha sido anulado. No informa la situación actual del estudiante.</p>}
      {r.legado && <p className="text-xs text-gray-600">Certificado emitido antes del nuevo sistema de verificación: se confirma su autenticidad, con menos datos.</p>}
    </div>
  );
}

/** Verificador publico y abierto: no requiere sesion ni envia credenciales. */
export default function Verificador() {
  const { codigo, setCodigo, cargando, resultado, error, manejarVerificacion } = useVerificador();

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center p-4">
      <div className="max-w-md w-full my-auto bg-white rounded-2xl shadow-xl overflow-hidden border border-gray-100">
        <div className="bg-[#25306B] p-6 text-center border-b-4 border-[#FF1D3D]">
          <img src="/images/logo_slep.png" alt="SLEP Valparaíso" className="h-14 mx-auto mb-3" />
          <h1 className="text-xl font-bold text-white">Verificación de documentos</h1>
          <p className="text-blue-200 text-sm mt-1">Servicio Local de Educación Pública Valparaíso</p>
        </div>

        <div className="p-6 space-y-5">
          <p className="text-gray-600 text-sm text-center">
            Ingrese el código impreso en el documento, o escanee su código QR, para comprobar que es auténtico. No necesita iniciar sesión.
          </p>
          <form onSubmit={manejarVerificacion} className="space-y-4">
            <div>
              <label htmlFor="codigo-verificacion" className="block text-xs font-bold text-gray-700 uppercase mb-1">Código de verificación</label>
              <input
                id="codigo-verificacion"
                type="text"
                placeholder="Ej: RGM-AB12-CD34-EF56"
                value={codigo}
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => setCodigo(e.target.value.toUpperCase())}
                className="w-full border border-gray-300 rounded-lg p-3 text-sm font-mono focus:ring-2 focus:ring-blue-900 outline-none uppercase tracking-widest"
                required
              />
            </div>
            <button
              type="submit"
              disabled={cargando}
              className="w-full bg-[#25306B] hover:bg-blue-900 text-white font-bold py-3 rounded-lg transition-colors flex justify-center items-center gap-2 disabled:opacity-70"
            >
              {cargando ? 'Consultando…' : <><Search size={18} /> Verificar documento</>}
            </button>
          </form>

          {error && (
            <div role="alert" className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-sm">{error}</div>
          )}
          {resultado && <Resultado r={resultado} />}

          <p className="text-xs text-gray-500 text-center">
            Los documentos llevan firma electrónica simple conforme a la Ley 19.799 y se gestionan en el marco de la Ley 21.180 de Transformación Digital del Estado.
          </p>
        </div>

        <div className="bg-gray-50 p-4 text-center text-xs text-gray-500 border-t border-gray-100 space-y-2">
          <img src="/images/logo-valparaiso-linea-negro.png" alt="Valparaíso" className="h-8 mx-auto" />
          <p>Sistema de Registro General de Matrícula (RGM)</p>
          <Link to="/login" className="text-blue-900 hover:underline">Ingresar al sistema</Link>
        </div>
      </div>
    </div>
  );
}
