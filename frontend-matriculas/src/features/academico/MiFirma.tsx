import { useState } from 'react';
import { Link } from 'react-router-dom';
import { QRCodeSVG } from 'qrcode.react';
import { ShieldCheck, ShieldAlert, KeyRound, Smartphone } from 'lucide-react';
import { puedeTomarAsistencia, puedeGestionarUsuariosSlep, rolActual } from '../../config/roles';
import { formatearFecha } from '../usuarios/api';
import { useFirmaDocente, validarRunCliente } from './hooks/useFirmaDocente';
import type { InicioTotp } from './hooks/useFirmaDocente';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-100';
const boton = 'px-4 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 disabled:opacity-50';

/** Mi firma: RUN (una vez) y código de respaldo (TOTP) para firmar la asistencia. Ningún código se guarda en el navegador. */
export default function MiFirma() {
  const rol = rolActual();
  const puedeFirmar = puedeTomarAsistencia(rol);
  const esTi = puedeGestionarUsuariosSlep(rol);
  const f = useFirmaDocente();
  const e = f.estado;

  const [run, setRun] = useState('');
  const [inicio, setInicio] = useState<InicioTotp | null>(null);
  const [codigo, setCodigo] = useState('');
  const [idRatif, setIdRatif] = useState<number | null>(null);
  const [codigoRatif, setCodigoRatif] = useState('');
  const [idCorregir, setIdCorregir] = useState('');
  const [runCorregir, setRunCorregir] = useState('');

  const runValido = validarRunCliente(run);
  const bloqueadoHasta = e?.bloqueado_hasta && new Date(e.bloqueado_hasta).getTime() > Date.now() ? e.bloqueado_hasta : null;

  const guardarRun = async () => {
    if (!runValido) return;
    if (await f.registrarRun(run)) setRun('');
  };
  const iniciar = async () => {
    const r = await f.iniciarTotp();
    if (r) setInicio(r);
  };
  const confirmar = async () => {
    const c = codigo;
    setCodigo('');
    if (await f.confirmarTotp(c)) setInicio(null);
  };
  const ratificar = async (id: number) => {
    const c = codigoRatif;
    setCodigoRatif('');
    setIdRatif(null);
    await f.ratificar(id, c);
  };
  const revocar = async () => {
    if (!window.confirm('¿Desactivar el código de respaldo? Tendrá que volver a enrolarlo para usarlo.')) return;
    await f.revocarTotp();
    setInicio(null);
  };
  const corregir = async () => {
    const id = Number(idCorregir);
    if (!id || !validarRunCliente(runCorregir)) return;
    if (await f.corregirRun(id, runCorregir)) { setIdCorregir(''); setRunCorregir(''); }
  };

  return (
    <div className="space-y-5 max-w-2xl">
      <div className="flex items-center gap-3">
        <ShieldCheck className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Mi firma</h1>
          <p className="text-sm text-gray-500">Para firmar la asistencia necesita su RUN y el código de 6 dígitos del verificador OTP del Mineduc.</p>
        </div>
      </div>

      {f.error && !(esTi && !puedeFirmar) && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-4 py-3">{f.error}</div>}
      {f.aviso && <div className="rounded-lg border border-green-200 bg-green-50 text-green-800 text-sm px-4 py-3">{f.aviso}</div>}

      {puedeFirmar && (
        <>
          {f.cargando && !e && <p className="text-sm text-gray-500">Cargando…</p>}
          {e && !e.migracion_aplicada && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-4 py-3">
              La firma docente aún no está habilitada en el sistema. Avise al área de Tecnología.
            </div>
          )}
          {bloqueadoHasta && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-sm px-4 py-3">
              Firma bloqueada por intentos fallidos hasta {formatearFecha(bloqueadoHasta)}.
            </div>
          )}

          {e && e.migracion_aplicada && (
            <>
              <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
                <h2 className="font-semibold text-gray-800 flex items-center gap-2"><KeyRound className="w-5 h-5" /> 1. Su RUN</h2>
                {e.tiene_run ? (
                  <p className="text-sm text-gray-700">RUN registrado: <strong>{e.run}</strong>. Si necesita corregirlo, solicítelo al área de Tecnología (TI).</p>
                ) : (
                  <>
                    <p className="text-sm text-gray-600">Debe ser el mismo RUN con el que se inscribió en el verificador OTP del Mineduc. Se registra una sola vez.</p>
                    <div className="flex flex-wrap items-end gap-3">
                      <label className="text-sm text-gray-600 flex flex-col gap-1">
                        RUN (con dígito verificador)
                        <input className={entrada} value={run} placeholder="12.345.678-9" autoComplete="off"
                          onChange={(ev) => setRun(ev.target.value)} />
                      </label>
                      <button type="button" className={boton} disabled={!runValido || f.trabajando} onClick={guardarRun}>Registrar RUN</button>
                    </div>
                    {run && !runValido && <p className="text-xs text-red-600">El RUN no es válido. Revise el dígito verificador.</p>}
                  </>
                )}
              </section>

              <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
                <h2 className="font-semibold text-gray-800 flex items-center gap-2"><Smartphone className="w-5 h-5" /> 2. Código de respaldo (opcional)</h2>
                <p className="text-sm text-gray-600">
                  El código de Mineduc es la vía obligatoria para firmar. Quien no tenga celular puede importar el QR de Mineduc en un autenticador de escritorio o extensión.
                  El respaldo solo se usa si el verificador de Mineduc no responde, y esa firma queda <strong>provisoria</strong> hasta que la ratifique con un código de Mineduc.
                  Para activarlo debe haber firmado antes al menos una vez con Mineduc. Escanee el QR con Google Authenticator. En un computador institucional no compartido
                  puede usar la extensión Authenticator-Extension; no la instale en equipos de uso común.
                </p>
                {!e.respaldo_configurado && (
                  <p className="text-sm text-amber-700">El respaldo no está habilitado en el servidor. Avise al área de Tecnología.</p>
                )}
                {e.totp_enrolado && !inicio && (
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="text-sm text-green-700 font-medium">Respaldo activo.</span>
                    <button type="button" className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50" disabled={f.trabajando} onClick={revocar}>Desactivar</button>
                  </div>
                )}
                {!e.totp_enrolado && !inicio && (
                  <button type="button" className={boton} disabled={!e.tiene_run || !e.mineduc_verificado || !e.respaldo_configurado || f.trabajando} onClick={iniciar}>
                    {e.totp_pendiente ? 'Reiniciar enrolamiento' : 'Activar respaldo'}
                  </button>
                )}
                {!e.tiene_run && !e.totp_enrolado && <p className="text-xs text-gray-500">Registre primero su RUN.</p>}
                {e.tiene_run && !e.mineduc_verificado && !e.totp_enrolado && (
                  <p className="text-xs text-amber-700">Firme al menos una asistencia con el código de Mineduc para poder activar el respaldo.</p>
                )}
                {inicio && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-5">
                      <QRCodeSVG value={inicio.uri_otpauth} size={170} level="M" />
                      <div className="text-sm text-gray-600 space-y-1">
                        <p>Si no puede escanear, ingrese esta clave a mano (se muestra una sola vez):</p>
                        <code className="block bg-gray-100 rounded px-2 py-1 text-xs break-all select-all">{inicio.secreto}</code>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-end gap-3">
                      <label className="text-sm text-gray-600 flex flex-col gap-1">
                        Primer código de 6 dígitos
                        <input className={entrada} inputMode="numeric" autoComplete="off" maxLength={6} value={codigo}
                          onChange={(ev) => setCodigo(ev.target.value.replace(/\D/g, '').slice(0, 6))} />
                      </label>
                      <button type="button" className={boton} disabled={codigo.length !== 6 || f.trabajando} onClick={confirmar}>Confirmar</button>
                    </div>
                  </div>
                )}
              </section>
            </>
          )}
          {e && e.migracion_aplicada && f.provisorias.length > 0 && (
            <section className="bg-white rounded-xl border border-amber-300 p-5 space-y-3">
              <h2 className="font-semibold text-gray-800 flex items-center gap-2"><ShieldAlert className="w-5 h-5 text-amber-600" /> Firmas provisorias pendientes de ratificar</h2>
              <p className="text-sm text-gray-600">Fueron firmadas con el código de respaldo. Quien firmó debe ratificarlas con un código de Mineduc.</p>
              <ul className="divide-y divide-gray-100">
                {f.provisorias.map((p) => (
                  <li key={p.id} className="py-2 flex flex-wrap items-end justify-between gap-3 text-sm">
                    <span>{p.curso} · {p.fecha} · {p.firmante ?? 'docente'}{p.es_propia ? ' (usted)' : ''}</span>
                    {p.es_propia && (
                      <span className="flex items-end gap-2">
                        <input className={`${entrada} w-28`} inputMode="numeric" autoComplete="off" maxLength={6} placeholder="Código Mineduc"
                          value={idRatif === p.id ? codigoRatif : ''}
                          onChange={(ev) => { setIdRatif(p.id); setCodigoRatif(ev.target.value.replace(/\D/g, '').slice(0, 6)); }} />
                        <button type="button" className={boton} disabled={idRatif !== p.id || codigoRatif.length !== 6 || f.trabajando} onClick={() => ratificar(p.id)}>Ratificar</button>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <p className="text-sm"><Link to="/academico/asistencia" className="text-blue-900 underline">Volver a Asistencia del día</Link></p>
        </>
      )}

      {!puedeFirmar && !esTi && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 text-blue-800 text-sm px-4 py-3">
          Su perfil no firma la asistencia. Firman el Profesor jefe, el Director/a y el Matriculador de respaldo.
        </div>
      )}

      {esTi && (
        <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
          <h2 className="font-semibold text-gray-800">Corregir el RUN de otro usuario (TI)</h2>
          <p className="text-xs text-gray-500">Reinicia los intentos y el bloqueo del usuario.</p>
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-sm text-gray-600 flex flex-col gap-1">
              ID de usuario
              <input className={`${entrada} w-32`} inputMode="numeric" value={idCorregir}
                onChange={(ev) => setIdCorregir(ev.target.value.replace(/\D/g, ''))} />
            </label>
            <label className="text-sm text-gray-600 flex flex-col gap-1">
              RUN
              <input className={entrada} value={runCorregir} placeholder="12.345.678-9" onChange={(ev) => setRunCorregir(ev.target.value)} />
            </label>
            <button type="button" className={boton} disabled={!idCorregir || !validarRunCliente(runCorregir) || f.trabajando} onClick={corregir}>Actualizar RUN</button>
          </div>
        </section>
      )}
    </div>
  );
}
