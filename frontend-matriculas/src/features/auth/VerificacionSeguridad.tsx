import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, KeyRound, Loader2, LogOut } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import CodigoOtp from '../../components/CodigoOtp';
import { AVISO_TITULO, AVISO_VERSION } from '../../config/avisoPrivacidad';
import SeccionesAviso from '../legal/SeccionesAviso';

type Paso = 'cargando' | 'aviso' | 'crear' | 'verificar' | 'recuperar';

// Paso obligatorio tras el login: aceptar el aviso de protección de datos y crear/ingresar el PIN.
export default function VerificacionSeguridad() {
  const navigate = useNavigate();
  const [paso, setPaso] = useState<Paso>('cargando');
  const [acepto, setAcepto] = useState(false);
  const [pin, setPin] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [tienePin, setTienePin] = useState(false);
  const [pinRequerido, setPinRequerido] = useState(true);
  // Recuperación del PIN con código de un solo uso enviado al correo institucional
  const [codigoEnviado, setCodigoEnviado] = useState<{ correo: string; vigencia: number } | null>(null);
  const [codigo, setCodigo] = useState('');
  const [aviso, setAviso] = useState('');

  const token = localStorage.getItem('token');
  const llamar = async (ruta: string, metodo = 'GET', cuerpo?: object) => {
    const res = await fetch(`${API_BASE_URL}/seguridad${ruta}`, {
      method: metodo,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: cuerpo ? JSON.stringify(cuerpo) : undefined,
    });
    const datos = await res.json().catch(() => ({}));
    if (res.status === 401 && ruta === '/estado') { salir(); return null; }
    if (!res.ok) throw new Error(datos.detail || 'Error de seguridad');
    return datos;
  };

  const salir = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('usuario');
    navigate('/login', { replace: true });
  };

  useEffect(() => {
    if (!token) { navigate('/login', { replace: true }); return; }
    llamar('/estado').then(e => {
      if (!e) return;
      setTienePin(e.tiene_pin);
      setPinRequerido(e.pin_requerido !== false);
      if (!e.aviso_aceptado || e.aviso_version !== AVISO_VERSION) setPaso('aviso');
      else if (e.pin_requerido === false) llamar('/continuar', 'POST').then(d => d && terminar(d)).catch(err => setError(err.message));
      else setPaso(e.tiene_pin ? 'verificar' : 'crear');
    }).catch(err => { setError(err.message); setPaso('aviso'); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const terminar = (datos: any) => {
    localStorage.setItem('token', datos.access_token);
    navigate('/', { replace: true });
  };

  const aceptarAviso = async () => {
    setError(''); setEnviando(true);
    try {
      const r = await llamar('/aviso/aceptar', 'POST', { version: AVISO_VERSION });
      if (r?.access_token) { terminar(r); return; }  // PIN no exigido en el ingreso
      if (!pinRequerido) { const d = await llamar('/continuar', 'POST'); if (d) { terminar(d); return; } }
      setPaso(tienePin ? 'verificar' : 'crear');
    } catch (e: any) { setError(e.message); } finally { setEnviando(false); }
  };

  const enviarPin = async () => {
    setError(''); setEnviando(true);
    try {
      const datos = paso === 'crear'
        ? await llamar('/pin/crear', 'POST', { pin, confirmacion })
        : await llamar('/pin/verificar', 'POST', { pin });
      terminar(datos);
    } catch (e: any) { setError(e.message); setPin(''); setConfirmacion(''); } finally { setEnviando(false); }
  };

  const pedirCodigo = async () => {
    setError(''); setAviso(''); setEnviando(true);
    try {
      const r = await llamar('/pin/recuperar/solicitar', 'POST', {});
      setCodigoEnviado({ correo: r.correo, vigencia: r.vigencia_minutos });
      setAviso(r.mensaje);
    } catch (e: any) { setError(e.message); } finally { setEnviando(false); }
  };
  const confirmarRecuperacion = async () => {
    setError(''); setEnviando(true);
    try {
      terminar(await llamar('/pin/recuperar/confirmar', 'POST', { codigo, pin, confirmacion }));
    } catch (e: any) { setError(e.message); setPin(''); setConfirmacion(''); } finally { setEnviando(false); }
  };
  const volverAPin = () => {
    setPaso('verificar'); setError(''); setAviso(''); setCodigoEnviado(null); setCodigo(''); setPin(''); setConfirmacion('');
  };
  const pinCompleto = pin.length === 6 && (paso === 'verificar' || confirmacion.length === 6);

  return (
    <div className="min-h-screen bg-[#25306B] flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl overflow-hidden">
        <div className="h-1.5 flex"><div className="flex-1 bg-[#006BB9]" /><div className="flex-1 bg-[#FF1D3D]" /></div>
        <div className="p-8">
          {paso === 'cargando' && <div className="flex justify-center py-10"><Loader2 className="animate-spin text-blue-700" /></div>}

          {paso === 'aviso' && (
            <>
              <div className="flex items-center gap-3 mb-4">
                <ShieldCheck className="text-blue-700" size={28} />
                <h1 className="text-xl font-extrabold text-blue-950">{AVISO_TITULO}</h1>
              </div>
              <div className="max-h-96 overflow-y-auto pr-1">
                <SeccionesAviso />
              </div>
              <p className="text-xs mt-2"><a href="/terminos" target="_blank" rel="noreferrer" className="text-blue-700 underline">Abrir en una página aparte</a></p>
              <label className="flex items-start gap-3 mt-5 text-sm text-gray-800 cursor-pointer">
                <input type="checkbox" checked={acepto} onChange={e => setAcepto(e.target.checked)} className="mt-1 w-4 h-4" />
                <span>Al continuar declara haber leído y aceptado los términos de uso y la política de privacidad.</span>
              </label>
              <p className="text-xs text-gray-400 mt-1">Versión del aviso: {AVISO_VERSION}</p>
              <button onClick={aceptarAviso} disabled={!acepto || enviando}
                className="mt-5 w-full bg-blue-700 hover:bg-blue-800 disabled:bg-gray-300 text-white font-bold py-3 rounded-lg">
                {enviando ? 'Registrando…' : 'Aceptar y continuar'}
              </button>
            </>
          )}

          {(paso === 'crear' || paso === 'verificar') && (
            <div className="max-w-sm mx-auto">
              <div className="flex flex-col items-center text-center mb-6">
                <KeyRound className="text-blue-700 mb-2" size={32} />
                <h1 className="text-xl font-extrabold text-blue-950">
                  {paso === 'crear' ? 'Cree su PIN personal' : 'Ingrese su PIN'}
                </h1>
                <p className="text-sm text-gray-500 mt-1">
                  {paso === 'crear'
                    ? 'Elija 6 dígitos que solo usted conozca. Se le pedirá en cada ingreso y sirve como su firma.'
                    : 'Segundo factor de seguridad: los 6 dígitos que creó.'}
                </p>
              </div>
              <CodigoOtp
                valor={pin} onChange={setPin} etiqueta={paso === 'crear' ? 'PIN nuevo' : 'PIN'} oculto autoFocus
                onCancelar={paso === 'verificar' ? salir : undefined}
                onContinuar={paso === 'verificar' ? enviarPin : undefined}
                textoContinuar="Continuar" continuarDeshabilitado={!pinCompleto || enviando} />
              {paso === 'crear' && (
                <div className="mt-4">
                  <p className="mb-2 text-center text-sm font-semibold text-gray-700">Repita el PIN</p>
                  <CodigoOtp
                    valor={confirmacion} onChange={setConfirmacion} etiqueta="Repetir PIN" oculto
                    onCancelar={salir} onContinuar={enviarPin}
                    textoContinuar="Crear PIN e ingresar" continuarDeshabilitado={!pinCompleto || enviando} />
                </div>
              )}
              {paso === 'verificar' && (
                <div className="text-center mt-3">
                  <button type="button" onClick={() => { setPaso('recuperar'); setError(''); setPin(''); }}
                    className="text-sm font-semibold text-blue-700 hover:text-blue-900 underline">
                    ¿Olvidó su PIN?
                  </button>
                  <p className="text-xs text-gray-500 mt-1">Le enviaremos un código a su correo institucional. También puede pedir a TI (tecnologia@slepvalparaiso.cl) que lo reinicie.</p>
                </div>
              )}
            </div>
          )}
          {paso === 'recuperar' && (
            <div className="max-w-sm mx-auto">
              <div className="flex flex-col items-center text-center mb-4">
                <KeyRound className="text-blue-700 mb-2" size={32} />
                <h1 className="text-xl font-extrabold text-blue-950">Recuperar su PIN</h1>
                <p className="text-sm text-gray-500 mt-1">
                  {codigoEnviado
                    ? `Escriba el código de 6 dígitos enviado a ${codigoEnviado.correo} (vence en ${codigoEnviado.vigencia} minutos y sirve una sola vez) y elija un PIN nuevo.`
                    : 'Le enviaremos un código de un solo uso a su correo institucional para que cree un PIN nuevo.'}
                </p>
              </div>
              {!codigoEnviado ? (
                <div className="flex flex-col gap-3">
                  <button onClick={pedirCodigo} disabled={enviando}
                    className="w-full bg-blue-700 hover:bg-blue-800 disabled:bg-gray-300 text-white font-bold py-3 rounded-lg">
                    {enviando ? 'Enviando…' : 'Enviar código a mi correo'}
                  </button>
                  <button onClick={volverAPin} className="text-sm text-gray-500 hover:text-gray-800">Volver</button>
                </div>
              ) : (
                <>
                  <CodigoOtp valor={codigo} onChange={setCodigo} etiqueta="Código recibido por correo" autoFocus />
                  <div className="mt-4">
                    <p className="mb-2 text-center text-sm font-semibold text-gray-700">PIN nuevo</p>
                    <CodigoOtp valor={pin} onChange={setPin} etiqueta="PIN nuevo" oculto />
                  </div>
                  <div className="mt-4">
                    <p className="mb-2 text-center text-sm font-semibold text-gray-700">Repita el PIN nuevo</p>
                    <CodigoOtp
                      valor={confirmacion} onChange={setConfirmacion} etiqueta="Repetir PIN nuevo" oculto
                      onCancelar={volverAPin} onContinuar={confirmarRecuperacion}
                      textoContinuar="Guardar PIN e ingresar"
                      continuarDeshabilitado={codigo.length !== 6 || pin.length !== 6 || confirmacion.length !== 6 || enviando}
                      onReenviar={pedirCodigo} textoReenviar="Pedir otro código" reenviarDeshabilitado={enviando} />
                  </div>
                </>
              )}
            </div>
          )}
          {aviso && <div className="mt-4 p-3 bg-blue-50 border border-blue-200 text-blue-900 text-sm rounded-lg">{aviso}</div>}

          {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 text-red-800 text-sm rounded-lg">{error}</div>}
          {paso === 'aviso' && (
            <button onClick={salir} className="mt-6 mx-auto flex items-center gap-2 text-sm text-gray-500 hover:text-gray-800">
              <LogOut size={14} /> Salir
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
