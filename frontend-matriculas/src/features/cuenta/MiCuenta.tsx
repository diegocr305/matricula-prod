import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound, ShieldCheck, PenLine, UserCircle2, Users, Download } from 'lucide-react';
import CodigoOtp from '../../components/CodigoOtp';
import { llamarApi } from '../usuarios/api';
import { useInstalarApp } from './hooks/useInstalarApp';
import { puedeSolicitarAccesoEquipo, puedeTomarAsistencia, rolActual } from '../../config/roles';

interface CursoAlcance { anio: number; curso: string }
interface MiPerfil {
  nombre: string | null;
  correo: string;
  rol: string;
  perfil: string;
  descripcion: string;
  alcance: string;
  establecimiento: { rbd: string; nombre: string } | null;
  cursos: CursoAlcance[] | null;
  escribe: boolean;
  pestanas: string[];
  pin_requerido: boolean;
}

/** Nombre visible de cada pestaña del sistema (claves de roles.py / roles.ts). */
const NOMBRE_PESTANA: Record<string, string> = {
  inicio: 'Inicio', matriculas: 'Admisión Escolar', estudiantes: 'Estudiantes', panel: 'Panel de Control',
  panel_reducido: 'Panel de Control (renovación y semáforo)', asistencia: 'Asistencia', auditoria: 'Auditoría',
  usuarios: 'Usuarios y perfiles', academico: 'Libro de clases', oferta: 'Oferta educativa',
  seguimiento: 'Seguimiento de suspensiones', carga_sige: 'Carga SIGE',
};

/** Mi cuenta / Seguridad: datos del perfil, cambio del PIN (si el ingreso lo exige) y acceso a «Mi firma». */
export default function MiCuenta() {
  const puedeFirmar = puedeTomarAsistencia(rolActual());
  const puedePedirEquipo = puedeSolicitarAccesoEquipo(rolActual());
  const { estado: instalacion, instalar } = useInstalarApp();
  const [perfil, setPerfil] = useState<MiPerfil | null>(null);
  const [errorPerfil, setErrorPerfil] = useState('');
  const [actual, setActual] = useState('');
  const [nuevo, setNuevo] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [mensaje, setMensaje] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null);

  useEffect(() => {
    llamarApi<MiPerfil>('/auth/mi-perfil').then(setPerfil).catch(e => setErrorPerfil(e.message));
  }, []);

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

  const fila = (etiqueta: string, valor: React.ReactNode) => (
    <div className="grid grid-cols-1 sm:grid-cols-[11rem_1fr] gap-1 py-2 border-b border-gray-100 last:border-0">
      <dt className="text-sm font-semibold text-gray-600">{etiqueta}</dt>
      <dd className="text-sm text-gray-800">{valor}</dd>
    </div>
  );

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <ShieldCheck className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Mi cuenta / Seguridad</h1>
          <p className="text-sm text-gray-500">Su perfil en el sistema, qué puede hacer y su firma docente.</p>
        </div>
      </div>

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-3">
        <div className="flex items-center gap-2">
          <UserCircle2 className="w-5 h-5 text-blue-900" />
          <h2 className="font-bold text-gray-800">Mi perfil</h2>
        </div>
        {errorPerfil && <p role="alert" className="text-sm text-red-700">{errorPerfil}</p>}
        {!perfil && !errorPerfil && <p className="text-sm text-gray-500" role="status">Cargando…</p>}
        {perfil && (
          <dl>
            {fila('Nombre', perfil.nombre || '—')}
            {fila('Correo', perfil.correo)}
            {fila('Perfil', <span className="font-semibold text-blue-900">{perfil.perfil}</span>)}
            {fila('Qué puede hacer', perfil.descripcion || '—')}
            {fila('Alcance', perfil.establecimiento
              ? `${perfil.establecimiento.rbd} · ${perfil.establecimiento.nombre} (${perfil.alcance.toLowerCase()})`
              : perfil.alcance)}
            {perfil.cursos && perfil.cursos.length > 0 &&
              fila('Cursos asignados', perfil.cursos.map(c => `${c.curso} (${c.anio})`).join(', '))}
            {fila('Modo', perfil.escribe ? 'Puede registrar y modificar datos' : 'Solo lectura')}
            {fila('Secciones que ve', perfil.pestanas.map(p => NOMBRE_PESTANA[p] ?? p).join(' · '))}
          </dl>
        )}
        <p className="text-xs text-gray-500">Si necesita otro perfil o más cursos, pídalo a su Director/a; el acceso lo otorga UATP.</p>
      </section>

      {perfil?.pin_requerido && (
        <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
          <div className="flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-blue-900" />
            <h2 className="font-bold text-gray-800">Cambiar mi PIN</h2>
          </div>
          <p className="text-sm text-gray-500">
            Ingrese su PIN actual y elija uno nuevo de 6 dígitos que solo usted conozca. Si olvidó su PIN, cierre la sesión e ingrese de nuevo:
            en la pantalla del PIN use «¿Olvidó su PIN?» y le enviaremos un código a su correo institucional.
          </p>
          <div className="space-y-4">
            {[
              { titulo: 'PIN actual', valor: actual, set: setActual },
              { titulo: 'PIN nuevo', valor: nuevo, set: setNuevo },
              { titulo: 'Repita el PIN nuevo', valor: confirmacion, set: setConfirmacion },
            ].map(c => (
              <div key={c.titulo} className="flex flex-col sm:flex-row sm:items-center gap-2">
                <p className="sm:w-44 text-sm font-semibold text-gray-700">{c.titulo}</p>
                <CodigoOtp valor={c.valor} onChange={c.set} etiqueta={c.titulo} oculto disabled={enviando} className="sm:[&>div]:justify-start" />
              </div>
            ))}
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
      )}

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-2">
        <div className="flex items-center gap-2">
          <Download className="w-5 h-5 text-blue-900" />
          <h2 className="font-bold text-gray-800">Instalar aplicación</h2>
        </div>
        {instalacion === 'instalada' && (
          <p className="text-sm text-gray-600">La aplicación ya está instalada en este equipo.</p>
        )}
        {instalacion === 'disponible' && (
          <>
            <p className="text-sm text-gray-500">Instale el RGM como aplicación para abrirlo desde el escritorio o la pantalla de inicio.</p>
            <button
              className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800"
              onClick={instalar}
            >
              Instalar aplicación
            </button>
          </>
        )}
        {instalacion === 'ios' && (
          <p className="text-sm text-gray-500">
            En Safari toque el botón Compartir y luego «Agregar a inicio» (Compartir → Agregar a inicio).
          </p>
        )}
        {instalacion === 'no_soportado' && (
          <p className="text-sm text-gray-500">
            Para instalar la aplicación abra el sistema en Google Chrome o Microsoft Edge y use la opción «Instalar» del navegador.
          </p>
        )}
      </section>
      {puedePedirEquipo && (
        <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-2">
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-blue-900" />
            <h2 className="font-bold text-gray-800">Mi equipo</h2>
          </div>
          <p className="text-sm text-gray-500">Pida a UATP que agregue a su equipo: Encargado/a SAE, encargado/a de matrÃ­cula, profesores jefe, inspectorÃ­a u otras funciones.</p>
          <Link to="/solicitar-acceso" className="inline-block text-sm font-semibold text-blue-900 underline">Solicitar acceso para mi equipo</Link>
        </section>
      )}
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
