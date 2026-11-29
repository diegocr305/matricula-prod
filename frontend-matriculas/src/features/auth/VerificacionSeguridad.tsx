import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, KeyRound, Loader2, LogOut } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { AVISO_PARRAFOS, AVISO_TITULO, AVISO_VERSION } from '../../config/avisoPrivacidad';

type Paso = 'cargando' | 'aviso' | 'crear' | 'verificar';

const entradaPin = 'w-full text-center tracking-[0.6em] text-2xl font-bold border border-gray-300 rounded-lg py-3 outline-none focus:ring-2 focus:ring-blue-600';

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
      if (!e.aviso_aceptado || e.aviso_version !== AVISO_VERSION) setPaso('aviso');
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
      await llamar('/aviso/aceptar', 'POST', { version: AVISO_VERSION });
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

  const soloDigitos = (v: string) => v.replace(/\D/g, '').slice(0, 6);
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
              <div className="max-h-80 overflow-y-auto pr-2 space-y-3 text-sm text-gray-700 leading-relaxed border border-gray-100 rounded-lg p-4 bg-gray-50">
                {AVISO_PARRAFOS.map((p, i) => <p key={i}>{p}</p>)}
              </div>
              <label className="flex items-start gap-3 mt-5 text-sm text-gray-800 cursor-pointer">
                <input type="checkbox" checked={acepto} onChange={e => setAcepto(e.target.checked)} className="mt-1 w-4 h-4" />
                <span>He leído y acepto las condiciones de uso y confidencialidad de la información.</span>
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
              <input type="password" inputMode="numeric" autoComplete="off" autoFocus placeholder="••••••"
                value={pin} onChange={e => setPin(soloDigitos(e.target.value))}
                onKeyDown={e => e.key === 'Enter' && pinCompleto && enviarPin()} className={entradaPin} />
              {paso === 'crear' && (
                <input type="password" inputMode="numeric" autoComplete="off" placeholder="Repita el PIN"
                  value={confirmacion} onChange={e => setConfirmacion(soloDigitos(e.target.value))}
                  onKeyDown={e => e.key === 'Enter' && pinCompleto && enviarPin()} className={`${entradaPin} mt-3`} />
              )}
              <button onClick={enviarPin} disabled={!pinCompleto || enviando}
                className="mt-5 w-full bg-blue-700 hover:bg-blue-800 disabled:bg-gray-300 text-white font-bold py-3 rounded-lg">
                {enviando ? 'Verificando…' : paso === 'crear' ? 'Crear PIN e ingresar' : 'Ingresar'}
              </button>
              {paso === 'verificar' && (
                <p className="text-xs text-gray-500 text-center mt-3">¿Olvidó su PIN? Pida a TI (tecnologia@slepvalparaiso.cl) que lo reinicie.</p>
              )}
            </div>
          )}

          {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 text-red-800 text-sm rounded-lg">{error}</div>}
          {paso !== 'cargando' && (
            <button onClick={salir} className="mt-6 mx-auto flex items-center gap-2 text-sm text-gray-500 hover:text-gray-800">
              <LogOut size={14} /> Salir
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
