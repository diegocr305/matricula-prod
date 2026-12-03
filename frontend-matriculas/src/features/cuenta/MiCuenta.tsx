import { useState } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound, ShieldCheck, PenLine } from 'lucide-react';
import CodigoOtp from '../../components/CodigoOtp';
import { llamarApi } from '../usuarios/api';
import { puedeTomarAsistencia, rolActual } from '../../config/roles';

/** Mi cuenta / Seguridad: cambio del PIN con el PIN actual y acceso a «Mi firma». */
export default function MiCuenta() {
  const puedeFirmar = puedeTomarAsistencia(rolActual());
  const [actual, setActual] = useState('');
  const [nuevo, setNuevo] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [mensaje, setMensaje] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null);

  const completo = actual.length === 6 && nuevo.length === 6 && confirmacion.length === 6;
  const cambiar = async () => {
    setMensaje(null);
    if (nuevo !== confirmacion) { setMensaje({ tipo: 'error', texto: 'Los PIN nuevos no coinciden.' }); return; }
    if (nuevo === actual) { setMensaje({ tipo: 'error', texto: 'El PIN nuevo debe ser distinto del actual.' }); return; }
    setEnviando(true);
    try {
      await llamarApi('/seguridad/pin/cambiar', { metodo: 'POST', cuerpo: { pin_actual: actual, pin_nuevo: nuevo, confirmacion } });
      setMensaje({ tipo: 'ok', texto: 'PIN actualizado. Úselo desde su próximo ingreso.' });
    } catch (e: any) {
      setMensaje({ tipo: 'error', texto: e.message });
    } finally {
      setActual(''); setNuevo(''); setConfirmacion(''); setEnviando(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <ShieldCheck className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Mi cuenta / Seguridad</h1>
          <p className="text-sm text-gray-500">Administre su PIN personal y su firma docente.</p>
        </div>
      </div>

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
        <div className="flex items-center gap-2">
          <KeyRound className="w-5 h-5 text-blue-900" />
          <h2 className="font-bold text-gray-800">Cambiar mi PIN</h2>
        </div>
        <p className="text-sm text-gray-500">
          Ingrese su PIN actual y elija uno nuevo de 6 dígitos que solo usted conozca. Si olvidó su PIN, cierre la sesión e ingrese de nuevo:
          en la pantalla del PIN use «¿Olvidó su PIN?» y le enviaremos un código a su correo institucional.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <p className="mb-2 text-sm font-semibold text-gray-700">PIN actual</p>
            <CodigoOtp valor={actual} onChange={setActual} etiqueta="PIN actual" oculto disabled={enviando} />
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold text-gray-700">PIN nuevo</p>
            <CodigoOtp valor={nuevo} onChange={setNuevo} etiqueta="PIN nuevo" oculto disabled={enviando} />
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold text-gray-700">Repita el PIN nuevo</p>
            <CodigoOtp valor={confirmacion} onChange={setConfirmacion} etiqueta="Repetir PIN nuevo" oculto disabled={enviando} />
          </div>
        </div>
        {mensaje && (
          <div role="alert" className={`rounded-lg border px-4 py-3 text-sm ${mensaje.tipo === 'ok' ? 'bg-green-50 border-green-200 text-green-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
            {mensaje.texto}
          </div>
        )}
        <button
          className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
          disabled={!completo || enviando} onClick={cambiar}
        >
          {enviando ? 'Guardando…' : 'Cambiar PIN'}
        </button>
      </section>

      {puedeFirmar && (
        <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-2">
          <div className="flex items-center gap-2">
            <PenLine className="w-5 h-5 text-blue-900" />
            <h2 className="font-bold text-gray-800">Mi firma</h2>
          </div>
          <p className="text-sm text-gray-500">Registre su RUN y active el código de respaldo para firmar la asistencia del día.</p>
          <Link to="/academico/mi-firma" className="inline-block text-sm font-semibold text-blue-900 underline">Ir a Mi firma</Link>
        </section>
      )}
    </div>
  );
}
