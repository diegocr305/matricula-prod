import { useState } from 'react';
import { UserPlus, Pencil, History, Power, ChevronLeft, ChevronRight, AlertTriangle, FileSpreadsheet } from 'lucide-react';
import ModalCargaMasiva from './components/ModalCargaMasiva';
import Badge from '../../components/Badge';
import MenuAcciones from '../../components/MenuAcciones';
import { useUsuarios } from './hooks/useUsuarios';
import type { PestanaUsuarios } from './hooks/useUsuarios';
import ModalAcceso from './components/ModalAcceso';
import ModalUsuarioSlep from './components/ModalUsuarioSlep';
import ModalConfirmar from './components/ModalConfirmar';
import { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './components/ModalBase';
import PanelPerfiles from './PanelPerfiles';
import HistorialAcceso from './HistorialAcceso';
import EstadoCorreo from './EstadoCorreo';
import SigeIntegracion from './SigeIntegracion';
import SolicitudesAcceso from './SolicitudesAcceso';
import { formatearFecha } from './api';
import type { Acceso, UsuarioSlep } from './api';
import { aceptaAlcanceCurso, etiquetaRol } from '../../config/roles';
import { anioAdmisionVigente } from '../../config/anioAdmision';

type Confirmacion =
  | { tipo: 'acceso'; acceso: Acceso; activo: boolean }
  | { tipo: 'slep'; usuario: UsuarioSlep; activo: boolean };

const nombreRol = (rol: string) => etiquetaRol(rol);

export default function Usuarios() {
  const h = useUsuarios();
  const [modalAcceso, setModalAcceso] = useState<{ acceso: Acceso | null } | null>(null);
  const [modalSlep, setModalSlep] = useState<{ usuario: UsuarioSlep | null } | null>(null);
  const [confirmacion, setConfirmacion] = useState<Confirmacion | null>(null);
  const [modalCarga, setModalCarga] = useState(false);

  const anioActual = h.catalogo?.anios.anio_actual ?? new Date().getFullYear();
  const anioAdmision = anioAdmisionVigente(h.catalogo?.anios);
  /** Años con alcance vigente: el calendario y el de admisión (el alcance se guarda por año de la matrícula). */
  const aniosVigentes = [...new Set([anioActual, anioAdmision])];
  const textoAniosVigentes = aniosVigentes.join(' ni ');

  /** Aviso cuando el alcance por curso deja a la persona sin nada para el año en curso. */
  const sinCursosVigentes = (a: Acceso): boolean => {
    if (!aceptaAlcanceCurso(a.rol)) return false;
    const vigentes = a.cursos.filter(c => aniosVigentes.includes(c.anio)).length;
    return vigentes === 0 && (a.cursos.length > 0 || a.rol === 'Docente_Jefe');
  };

  const pestanas: { clave: PestanaUsuarios; texto: string; visible: boolean }[] = [
    { clave: 'accesos', texto: 'Accesos de colegio', visible: true },
    { clave: 'solicitudes', texto: 'Solicitudes de acceso', visible: true },
    { clave: 'slep', texto: 'Usuarios SLEP', visible: h.esTi },
    { clave: 'perfiles', texto: 'Perfiles', visible: true },
    { clave: 'correo', texto: 'Estado del correo', visible: h.esTi },
    { clave: 'sige', texto: 'Integración SIGE', visible: h.esTi },
  ];

  const confirmar = () => {
    if (!confirmacion) return;
    if (confirmacion.tipo === 'acceso') h.cambiarEstadoAcceso(confirmacion.acceso, confirmacion.activo);
    else h.cambiarEstadoUsuarioSlep(confirmacion.usuario, confirmacion.activo);
    setConfirmacion(null);
  };

  return (
    <div className="space-y-4 max-w-6xl mx-auto pb-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-800">Usuarios y perfiles</h1>
          <p className="text-sm text-gray-500">Administre quién accede a cada establecimiento, con qué perfil y a qué cursos.</p>
        </div>
        {h.pestana === 'accesos' && h.catalogo && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setModalCarga(true)} className={CLASE_SECUNDARIO}>
              <FileSpreadsheet size={16} aria-hidden="true" /> Carga masiva
            </button>
            <button type="button" onClick={() => setModalAcceso({ acceso: null })} className={CLASE_PRIMARIO}>
              <UserPlus size={16} aria-hidden="true" /> Nuevo acceso
            </button>
          </div>
        )}
        {h.pestana === 'slep' && h.catalogo && (
          <button type="button" onClick={() => setModalSlep({ usuario: null })} className={CLASE_PRIMARIO}>
            <UserPlus size={16} aria-hidden="true" /> Nuevo usuario SLEP
          </button>
        )}
      </div>

      {h.errorCatalogo && (
        <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{h.errorCatalogo}</p>
      )}

      <div role="tablist" aria-label="Secciones" className="flex flex-wrap gap-1 border-b border-gray-200">
        {pestanas.filter(p => p.visible).map(p => (
          <button
            key={p.clave} type="button" role="tab" aria-selected={h.pestana === p.clave} onClick={() => h.setPestana(p.clave)}
            className={`px-4 h-10 text-sm font-semibold border-b-2 -mb-px focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] ${
              h.pestana === p.clave ? 'border-[#FF1D3D] text-[#25306B]' : 'border-transparent text-gray-500 hover:text-[#25306B]'
            }`}
          >
            {p.texto}
          </button>
        ))}
      </div>

      {h.pestana === 'accesos' && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label htmlFor="f-q" className="block text-xs font-bold text-gray-600 mb-1">Buscar</label>
              <input id="f-q" type="search" value={h.filtros.q} onChange={e => h.cambiarFiltros({ q: e.target.value })} placeholder="Correo" className={CLASE_INPUT} />
            </div>
            <div>
              <label htmlFor="f-colegio" className="block text-xs font-bold text-gray-600 mb-1">Establecimiento</label>
              <select id="f-colegio" value={h.filtros.colegio} onChange={e => h.cambiarFiltros({ colegio: e.target.value })} className={CLASE_INPUT}>
                <option value="">Todos</option>
                {h.catalogo?.colegios.map(c => <option key={c.id_establecimiento} value={c.id_establecimiento}>{c.rbd} · {c.nombre}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="f-rol" className="block text-xs font-bold text-gray-600 mb-1">Perfil</label>
              <select id="f-rol" value={h.filtros.rol} onChange={e => h.cambiarFiltros({ rol: e.target.value })} className={CLASE_INPUT}>
                <option value="">Todos</option>
                {h.catalogo?.roles_colegio.map(r => <option key={r} value={r}>{nombreRol(r)}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="f-activo" className="block text-xs font-bold text-gray-600 mb-1">Estado</label>
              <select id="f-activo" value={h.filtros.activo} onChange={e => h.cambiarFiltros({ activo: e.target.value as '' | 'true' | 'false' })} className={CLASE_INPUT}>
                <option value="">Todos</option>
                <option value="true">Activos</option>
                <option value="false">Desactivados</option>
              </select>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-[#EDF0F5] text-left text-xs uppercase tracking-wide text-gray-600">
                <tr>
                  <th scope="col" className="px-4 py-2.5">Correo</th>
                  <th scope="col" className="px-4 py-2.5">Establecimiento</th>
                  <th scope="col" className="px-4 py-2.5">Perfil</th>
                  <th scope="col" className="px-4 py-2.5">Cursos</th>
                  <th scope="col" className="px-4 py-2.5">Estado</th>
                  <th scope="col" className="px-4 py-2.5">Último ingreso</th>
                  <th scope="col" className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {h.cargando && h.accesos.length === 0 && (
                  <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-500" role="status">Cargando…</td></tr>
                )}
                {!h.cargando && h.accesos.length === 0 && (
                  <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-500">No hay accesos con estos filtros.</td></tr>
                )}
                {h.accesos.map(a => (
                  <tr key={a.id} className={a.activo ? '' : 'bg-gray-50 text-gray-500'}>
                    <td className="px-4 py-2.5 font-medium">{a.correo}{a.es_principal && <span className="ml-2 text-[10px] font-bold text-[#006BB9]">PRINCIPAL</span>}</td>
                    <td className="px-4 py-2.5">{a.rbd} · {a.establecimiento}</td>
                    <td className="px-4 py-2.5"><Badge tono="info">{nombreRol(a.rol)}</Badge></td>
                    <td className="px-4 py-2.5">
                      {aceptaAlcanceCurso(a.rol) ? (
                        <div className="space-y-1">
                          {a.cursos.length === 0 && a.rol !== 'Docente_Jefe' && <span className="text-xs text-gray-500">Todo el establecimiento</span>}
                          {a.cursos.length > 0 && (
                            <span className="text-xs">
                              {a.cursos.filter(c => aniosVigentes.includes(c.anio)).map(c => (aniosVigentes.length > 1 ? `${c.curso} (${c.anio})` : c.curso)).join(', ') || '—'}
                              {a.cursos.some(c => !aniosVigentes.includes(c.anio)) && (
                                <span className="text-gray-500"> · otros años: {a.cursos.filter(c => !aniosVigentes.includes(c.anio)).map(c => `${c.curso} (${c.anio})`).join(', ')}</span>
                              )}
                            </span>
                          )}
                          {sinCursosVigentes(a) && (
                            <Badge tono="aviso" titulo={`No tiene cursos asignados para ${textoAniosVigentes}: no verá estudiantes hasta que se le asigne un curso`}>
                              <AlertTriangle size={11} aria-hidden="true" /> Sin cursos vigentes
                            </Badge>
                          )}
                        </div>
                      ) : <span className="text-xs text-gray-400">—</span>}
                    </td>
                    <td className="px-4 py-2.5"><Badge tono={a.activo ? 'exito' : 'neutro'}>{a.activo ? 'Activo' : 'Desactivado'}</Badge></td>
                    <td className="px-4 py-2.5 whitespace-nowrap">{formatearFecha(a.ultimo_ingreso)}</td>
                    <td className="px-4 py-2.5 text-right">
                      <MenuAcciones
                        etiqueta={`Acciones de ${a.correo}`}
                        items={[
                          { clave: 'editar', texto: 'Editar acceso', icono: <Pencil size={14} />, onClick: () => setModalAcceso({ acceso: a }) },
                          { clave: 'historial', texto: 'Ver historial', icono: <History size={14} />, onClick: () => h.verHistorial(a.correo) },
                          {
                            clave: 'estado', texto: a.activo ? 'Desactivar acceso' : 'Activar acceso', icono: <Power size={14} />,
                            peligro: a.activo, onClick: () => setConfirmacion({ tipo: 'acceso', acceso: a, activo: !a.activo }),
                          },
                        ]}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-sm text-gray-600">
            <span>{h.total.toLocaleString('es-CL')} accesos</span>
            <div className="flex items-center gap-2">
              <button type="button" aria-label="Página anterior" disabled={h.page <= 1} onClick={() => h.setPage(h.page - 1)} className={CLASE_SECUNDARIO}>
                <ChevronLeft size={16} aria-hidden="true" />
              </button>
              <span>Página {h.page} de {h.totalPaginas}</span>
              <button type="button" aria-label="Página siguiente" disabled={h.page >= h.totalPaginas} onClick={() => h.setPage(h.page + 1)} className={CLASE_SECUNDARIO}>
                <ChevronRight size={16} aria-hidden="true" />
              </button>
            </div>
          </div>
        </>
      )}

      {h.pestana === 'slep' && h.esTi && (
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-[#EDF0F5] text-left text-xs uppercase tracking-wide text-gray-600">
              <tr>
                <th scope="col" className="px-4 py-2.5">Nombre</th>
                <th scope="col" className="px-4 py-2.5">Correo</th>
                <th scope="col" className="px-4 py-2.5">Perfil</th>
                <th scope="col" className="px-4 py-2.5">Estado</th>
                <th scope="col" className="px-4 py-2.5">Último ingreso</th>
                <th scope="col" className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {h.cargandoSlep && h.usuariosSlep.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-500" role="status">Cargando…</td></tr>
              )}
              {!h.cargandoSlep && h.usuariosSlep.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-500">No hay usuarios de nivel central.</td></tr>
              )}
              {h.usuariosSlep.map(u => (
                <tr key={u.id_usuario} className={u.activo ? '' : 'bg-gray-50 text-gray-500'}>
                  <td className="px-4 py-2.5 font-medium">{u.nombre}</td>
                  <td className="px-4 py-2.5">{u.correo}</td>
                  <td className="px-4 py-2.5"><Badge tono="morado">{nombreRol(u.rol)}</Badge></td>
                  <td className="px-4 py-2.5"><Badge tono={u.activo ? 'exito' : 'neutro'}>{u.activo ? 'Activo' : 'Desactivado'}</Badge></td>
                  <td className="px-4 py-2.5 whitespace-nowrap">{formatearFecha(u.ultimo_ingreso)}</td>
                  <td className="px-4 py-2.5 text-right">
                    <MenuAcciones
                      etiqueta={`Acciones de ${u.correo}`}
                      items={[
                        { clave: 'editar', texto: 'Editar usuario', icono: <Pencil size={14} />, onClick: () => setModalSlep({ usuario: u }) },
                        { clave: 'historial', texto: 'Ver historial', icono: <History size={14} />, onClick: () => h.verHistorial(u.correo) },
                        {
                          clave: 'estado', texto: u.activo ? 'Desactivar usuario' : 'Activar usuario', icono: <Power size={14} />,
                          peligro: u.activo, onClick: () => setConfirmacion({ tipo: 'slep', usuario: u, activo: !u.activo }),
                        },
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {h.pestana === 'solicitudes' && <SolicitudesAcceso colegios={h.catalogo?.colegios ?? []} />}
      {h.pestana === 'perfiles' && h.catalogo && <PanelPerfiles catalogo={h.catalogo} />}

      {h.pestana === 'correo' && h.esTi && (
        <EstadoCorreo estado={h.estadoCorreo} enviando={h.enviandoPrueba} onRefrescar={h.cargarEstadoCorreo} onEnviarPrueba={h.enviarCorreoPrueba} />
      )}

      {h.pestana === 'sige' && h.esTi && <SigeIntegracion colegios={h.catalogo?.colegios ?? []} />}
      {modalAcceso && h.catalogo && (
        <ModalAcceso
          catalogo={h.catalogo}
          acceso={modalAcceso.acceso}
          cursosDisponibles={h.cursosDisponibles}
          onCrear={h.crearAcceso}
          onActualizar={h.actualizarAcceso}
          onCerrar={() => setModalAcceso(null)}
        />
      )}

      {modalCarga && <ModalCargaMasiva onCerrar={() => setModalCarga(false)} onAplicado={h.cargarAccesos} />}

      {modalSlep && h.catalogo && (
        <ModalUsuarioSlep
          catalogo={h.catalogo}
          usuario={modalSlep.usuario}
          onCrear={h.crearUsuarioSlep}
          onActualizar={h.actualizarUsuarioSlep}
          onCerrar={() => setModalSlep(null)}
        />
      )}

      {confirmacion && (
        <ModalConfirmar
          titulo={confirmacion.activo ? 'Activar acceso' : 'Desactivar acceso'}
          mensaje={
            confirmacion.activo
              ? `¿Activar el acceso de ${confirmacion.tipo === 'acceso' ? confirmacion.acceso.correo : confirmacion.usuario.correo}? Podrá volver a ingresar al sistema.`
              : `¿Desactivar el acceso de ${confirmacion.tipo === 'acceso' ? confirmacion.acceso.correo : confirmacion.usuario.correo}? No podrá ingresar al sistema hasta que se vuelva a activar.`
          }
          textoConfirmar={confirmacion.activo ? 'Activar' : 'Desactivar'}
          peligro={!confirmacion.activo}
          onConfirmar={confirmar}
          onCancelar={() => setConfirmacion(null)}
        />
      )}

      {h.correoHistorial && (
        <HistorialAcceso correo={h.correoHistorial} eventos={h.historial} cargando={h.cargandoHistorial} onCerrar={h.cerrarHistorial} />
      )}
    </div>
  );
}
