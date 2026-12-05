import { useCallback, useEffect, useState } from 'react';
import { Check, X, ChevronLeft, ChevronRight } from 'lucide-react';
import Badge from '../../components/Badge';
import ModalBase, { CLASE_INPUT, CLASE_PELIGRO, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './components/ModalBase';
import { formatearFecha, llamarApi } from './api';
import {
  ETIQUETA_ESTADO, MOTIVO_MAX, MOTIVO_MIN, ROLES_SOLICITABLES, funcionPorClave,
} from '../../config/solicitudAcceso';
import type { SolicitudAcceso as Solicitud } from '../solicitudes-acceso/hooks/useSolicitudesAcceso';

interface SolicitudBandeja extends Solicitud {
  id_establecimiento: number;
  establecimiento: string | null;
  rbd: string | null;
  solicitante: string | null;
}

interface Props {
  colegios: { id_establecimiento: number; rbd: string; nombre: string }[];
}

const TONO_ESTADO = { pendiente: 'aviso', aprobada: 'exito', rechazada: 'peligro', cancelada: 'neutro' } as const;
const PAGE_SIZE = 20;
const etiquetaPerfil = (rol: string) => ROLES_SOLICITABLES.find(r => r.rol === rol)?.etiqueta ?? rol;

/** Bandeja de UATP y TI: solicitudes de acceso que envian los Directores/as. Aprobar crea el acceso. */
export default function SolicitudesAcceso({ colegios }: Props) {
  const [estado, setEstado] = useState('pendiente');
  const [colegio, setColegio] = useState('');
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<SolicitudBandeja[]>([]);
  const [total, setTotal] = useState(0);
  const [noDisponible, setNoDisponible] = useState(false);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [aprobando, setAprobando] = useState<SolicitudBandeja | null>(null);
  const [rechazando, setRechazando] = useState<SolicitudBandeja | null>(null);
  const [rol, setRol] = useState('');
  const [motivo, setMotivo] = useState('');
  const [errorModal, setErrorModal] = useState('');
  const [procesando, setProcesando] = useState(false);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (estado) params.set('estado', estado);
      if (colegio) params.set('establecimiento_id', colegio);
      const r = await llamarApi<{ items: SolicitudBandeja[]; total: number; no_disponible: boolean }>(`/solicitudes-acceso?${params.toString()}`);
      setItems(r.items);
      setTotal(r.total);
      setNoDisponible(r.no_disponible);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, [estado, colegio, page]);

  useEffect(() => { cargar(); }, [cargar]);

  const abrirAprobar = (s: SolicitudBandeja) => { setAprobando(s); setRol(s.rol_solicitado); setErrorModal(''); };
  const abrirRechazar = (s: SolicitudBandeja) => { setRechazando(s); setMotivo(''); setErrorModal(''); };
  const cerrar = () => { setAprobando(null); setRechazando(null); setErrorModal(''); };

  const aprobar = async () => {
    if (!aprobando) return;
    setProcesando(true);
    setErrorModal('');
    try {
      await llamarApi(`/solicitudes-acceso/${aprobando.id}/aprobar`, { metodo: 'POST', cuerpo: { rol } });
      cerrar();
      await cargar();
    } catch (e: any) {
      // La solicitud sigue pendiente: el mensaje del servidor (por ejemplo "ya tiene acceso") queda visible en el modal.
      setErrorModal(e.message);
    } finally {
      setProcesando(false);
    }
  };

  const rechazar = async () => {
    if (!rechazando) return;
    setProcesando(true);
    setErrorModal('');
    try {
      await llamarApi(`/solicitudes-acceso/${rechazando.id}/rechazar`, { metodo: 'POST', cuerpo: { motivo } });
      cerrar();
      await cargar();
    } catch (e: any) {
      setErrorModal(e.message);
    } finally {
      setProcesando(false);
    }
  };

  const totalPaginas = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const motivoValido = motivo.trim().length >= MOTIVO_MIN && motivo.trim().length <= MOTIVO_MAX;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div>
          <label htmlFor="sol-estado" className="block text-xs font-bold text-gray-600 mb-1">Estado</label>
          <select id="sol-estado" className={CLASE_INPUT} value={estado} onChange={e => { setEstado(e.target.value); setPage(1); }}>
            <option value="">Todos</option>
            {Object.entries(ETIQUETA_ESTADO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="sol-colegio" className="block text-xs font-bold text-gray-600 mb-1">Establecimiento</label>
          <select id="sol-colegio" className={CLASE_INPUT} value={colegio} onChange={e => { setColegio(e.target.value); setPage(1); }}>
            <option value="">Todos</option>
            {colegios.map(c => <option key={c.id_establecimiento} value={c.id_establecimiento}>{c.rbd} · {c.nombre}</option>)}
          </select>
        </div>
      </div>

      {noDisponible && (
        <p role="alert" className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
          Las solicitudes de acceso aún no están habilitadas: falta aplicar la migración apply_solicitud_acceso_migration.py.
        </p>
      )}
      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{error}</p>}

      <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-[#EDF0F5] text-left text-xs uppercase tracking-wide text-gray-600">
            <tr>
              <th scope="col" className="px-4 py-2.5">Persona</th>
              <th scope="col" className="px-4 py-2.5">Establecimiento</th>
              <th scope="col" className="px-4 py-2.5">Función y perfil</th>
              <th scope="col" className="px-4 py-2.5">Estado</th>
              <th scope="col" className="px-4 py-2.5">Fecha</th>
              <th scope="col" className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {cargando && items.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-500" role="status">Cargando…</td></tr>}
            {!cargando && items.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-500">No hay solicitudes con estos filtros.</td></tr>}
            {items.map(s => (
              <tr key={s.id}>
                <td className="px-4 py-2.5">
                  <p className="font-medium">{s.nombre}</p>
                  <p className="text-xs text-gray-500">{s.correo}</p>
                  {s.observacion && <p className="text-xs text-gray-600 mt-1">Obs.: {s.observacion}</p>}
                </td>
                <td className="px-4 py-2.5">
                  {s.rbd} · {s.establecimiento}
                  {s.solicitante && <p className="text-xs text-gray-500">Pide: {s.solicitante}</p>}
                </td>
                <td className="px-4 py-2.5">
                  <p>{funcionPorClave(s.funcion)?.etiqueta ?? s.funcion}</p>
                  <p className="text-xs text-gray-500">{etiquetaPerfil(s.rol_aprobado ?? s.rol_solicitado)}{s.cursos.length > 0 ? ` · ${s.cursos.map(c => c.curso).join(', ')}` : ''}</p>
                </td>
                <td className="px-4 py-2.5">
                  <Badge tono={TONO_ESTADO[s.estado]}>{ETIQUETA_ESTADO[s.estado]}</Badge>
                  {s.estado === 'rechazada' && s.motivo_resolucion && <p className="mt-1 text-xs text-red-700">Motivo: {s.motivo_resolucion}</p>}
                </td>
                <td className="px-4 py-2.5 whitespace-nowrap">{formatearFecha(s.creado_en)}</td>
                <td className="px-4 py-2.5 text-right whitespace-nowrap">
                  {s.estado === 'pendiente' && (
                    <div className="flex gap-2 justify-end">
                      <button type="button" className={CLASE_PRIMARIO} onClick={() => abrirAprobar(s)}><Check size={14} aria-hidden="true" /> Aprobar</button>
                      <button type="button" className={CLASE_SECUNDARIO} onClick={() => abrirRechazar(s)}><X size={14} aria-hidden="true" /> Rechazar</button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm text-gray-600">
        <span>{total.toLocaleString('es-CL')} solicitudes</span>
        <div className="flex items-center gap-2">
          <button type="button" aria-label="Página anterior" disabled={page <= 1} onClick={() => setPage(page - 1)} className={CLASE_SECUNDARIO}><ChevronLeft size={16} aria-hidden="true" /></button>
          <span>Página {page} de {totalPaginas}</span>
          <button type="button" aria-label="Página siguiente" disabled={page >= totalPaginas} onClick={() => setPage(page + 1)} className={CLASE_SECUNDARIO}><ChevronRight size={16} aria-hidden="true" /></button>
        </div>
      </div>

      {aprobando && (
        <ModalBase
          titulo="Aprobar solicitud de acceso" onCerrar={cerrar} ancho="max-w-md"
          pie={<>
            <button type="button" className={CLASE_SECUNDARIO} onClick={cerrar}>Cancelar</button>
            <button type="button" className={CLASE_PRIMARIO} disabled={procesando} onClick={aprobar}>{procesando ? 'Aprobando…' : 'Aprobar y crear acceso'}</button>
          </>}
        >
          <p className="text-sm text-gray-700">Se creará el acceso de <strong>{aprobando.nombre}</strong> ({aprobando.correo}) en {aprobando.rbd} · {aprobando.establecimiento}.</p>
          <label htmlFor="sol-rol" className="block text-xs font-bold text-gray-600 mt-3 mb-1">Perfil</label>
          <select id="sol-rol" className={CLASE_INPUT} value={rol} onChange={e => setRol(e.target.value)}>
            {ROLES_SOLICITABLES.map(r => <option key={r.rol} value={r.rol}>{r.etiqueta}</option>)}
          </select>
          {aprobando.cursos.length > 0 && <p className="mt-2 text-xs text-gray-600">Cursos pedidos: {aprobando.cursos.map(c => c.curso).join(', ')}</p>}
          {errorModal && <p role="alert" className="mt-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{errorModal} La solicitud sigue pendiente: puede corregir el perfil o rechazarla con un motivo.</p>}
        </ModalBase>
      )}

      {rechazando && (
        <ModalBase
          titulo="Rechazar solicitud de acceso" onCerrar={cerrar} ancho="max-w-md"
          pie={<>
            <button type="button" className={CLASE_SECUNDARIO} onClick={cerrar}>Cancelar</button>
            <button type="button" className={CLASE_PELIGRO} disabled={!motivoValido || procesando} onClick={rechazar}>{procesando ? 'Rechazando…' : 'Rechazar solicitud'}</button>
          </>}
        >
          <p className="text-sm text-gray-700">Rechazar el acceso de <strong>{rechazando.nombre}</strong>. El Director/a recibirá el motivo en la campana y por correo.</p>
          <label htmlFor="sol-motivo" className="block text-xs font-bold text-gray-600 mt-3 mb-1">Motivo ({MOTIVO_MIN} a {MOTIVO_MAX} caracteres)</label>
          <textarea id="sol-motivo" className="w-full min-h-24 px-3 py-2 rounded-md border border-gray-300 text-sm" value={motivo} maxLength={MOTIVO_MAX} onChange={e => setMotivo(e.target.value)} />
          {errorModal && <p role="alert" className="mt-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{errorModal}</p>}
        </ModalBase>
      )}
    </div>
  );
}
