import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import ModalBase, { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './ModalBase';
import { aceptaAlcanceCurso, etiquetaRol } from '../../../config/roles';
import { claveCurso } from '../../../utils/alcanceCursos';
import { anioAdmisionVigente } from '../../../config/anioAdmision';
import type { Acceso, Catalogo, CursoAnio, CursoDisponible } from '../api';
import type { DatosAcceso } from '../hooks/useUsuarios';

interface ModalAccesoProps {
  catalogo: Catalogo;
  /** Acceso a editar; sin valor = alta nueva. */
  acceso: Acceso | null;
  cursosDisponibles: (idEstablecimiento: number, anio: number) => Promise<CursoDisponible[]>;
  onCrear: (datos: DatosAcceso) => Promise<boolean>;
  onActualizar: (id: number, cambios: { rol?: string; es_principal?: boolean; cursos?: CursoAnio[]; anios_vaciar?: number[] }) => Promise<boolean>;
  onCerrar: () => void;
}

/** Alta y edición de un acceso de colegio, con selección de cursos por año. */
export default function ModalAcceso({ catalogo, acceso, cursosDisponibles, onCrear, onActualizar, onCerrar }: ModalAccesoProps) {
  const editando = acceso !== null;
  const dominio = catalogo.dominio_correo || '@slepvalparaiso.cl';
  const anios = catalogo.anios.anios_permitidos;

  const [correo, setCorreo] = useState(acceso?.correo ?? '');
  const [colegio, setColegio] = useState<string>(acceso ? String(acceso.id_establecimiento) : '');
  const [rol, setRol] = useState(acceso?.rol ?? '');
  const [principal, setPrincipal] = useState(acceso?.es_principal ?? false);
  // Pestaña inicial: el año actual, salvo que la persona solo tenga cursos en otro año (p. ej. el de admisión).
  const [anioSel, setAnioSel] = useState<number>(() => {
    const conCursosAnios = [...new Set((acceso?.cursos ?? []).map(c => c.anio))];
    return conCursosAnios.includes(catalogo.anios.anio_actual) || conCursosAnios.length === 0
      ? catalogo.anios.anio_actual
      : conCursosAnios.sort((x, y) => y - x)[0];
  });
  // Cursos elegidos por año (etiquetas canónicas)
  const [elegidos, setElegidos] = useState<Record<number, string[]>>(() => {
    const base: Record<number, string[]> = {};
    for (const c of acceso?.cursos ?? []) (base[c.anio] ??= []).push(c.curso);
    return base;
  });
  const [disponibles, setDisponibles] = useState<CursoDisponible[]>([]);
  const [cargandoCursos, setCargandoCursos] = useState(false);
  const [errorCursos, setErrorCursos] = useState('');
  const [guardando, setGuardando] = useState(false);

  const definicionRol = catalogo.roles_asignables.find(r => r.rol === rol);
  const conCursos = !!definicionRol?.acepta_cursos || aceptaAlcanceCurso(rol);
  const exigeCursos = !!definicionRol?.exige_cursos;

  useEffect(() => {
    if (!conCursos || !colegio) { setDisponibles([]); return; }
    let cancelado = false;
    setCargandoCursos(true);
    setErrorCursos('');
    cursosDisponibles(Number(colegio), anioSel)
      .then(c => { if (!cancelado) setDisponibles(c); })
      .catch(e => { if (!cancelado) { setDisponibles([]); setErrorCursos(e.message); } })
      .finally(() => { if (!cancelado) setCargandoCursos(false); });
    return () => { cancelado = true; };
  }, [conCursos, colegio, anioSel, cursosDisponibles]);

  // Cursos ya concedidos que ya no aparecen en el catálogo del año: se muestran igual para poder quitarlos
  const listaCursos = useMemo(() => {
    const vistos = new Set(disponibles.map(d => claveCurso(d.etiqueta)));
    const extra = (elegidos[anioSel] ?? []).filter(c => !vistos.has(claveCurso(c)));
    return [...disponibles.map(d => d.etiqueta), ...extra];
  }, [disponibles, elegidos, anioSel]);

  const alternarCurso = (etiqueta: string) => {
    setElegidos(prev => {
      const actual = prev[anioSel] ?? [];
      const existe = actual.some(c => claveCurso(c) === claveCurso(etiqueta));
      return {
        ...prev,
        [anioSel]: existe ? actual.filter(c => claveCurso(c) !== claveCurso(etiqueta)) : [...actual, etiqueta],
      };
    });
  };

  const anioAdmision = anioAdmisionVigente(catalogo.anios);
  const aniosVigentes = [...new Set([catalogo.anios.anio_actual, anioAdmision])];
  const cantidadAnioActual = aniosVigentes.reduce((s, a) => s + (elegidos[a] ?? []).length, 0);
  const totalElegidos = Object.values(elegidos).reduce((s, l) => s + l.length, 0);
  const sinCursosVigentes = conCursos && (exigeCursos || totalElegidos > 0) && cantidadAnioActual === 0;
  const correoValido = editando || correo.trim().toLowerCase().endsWith(dominio.toLowerCase());
  const formularioValido = correoValido && !!colegio && !!rol && (!exigeCursos || totalElegidos > 0) && (editando || correo.trim().length > dominio.length);

  const guardar = async () => {
    setGuardando(true);
    const cursosPlano: CursoAnio[] = Object.entries(elegidos).flatMap(([a, lista]) => lista.map(curso => ({ anio: Number(a), curso })));
    let ok: boolean;
    if (editando && acceso) {
      const aniosOriginales = Array.from(new Set(acceso.cursos.map(c => c.anio)));
      const vaciar = aniosOriginales.filter(a => (elegidos[a] ?? []).length === 0);
      const cambios: { rol?: string; es_principal?: boolean; cursos?: CursoAnio[]; anios_vaciar?: number[] } = {};
      if (rol !== acceso.rol) cambios.rol = rol;
      if (principal !== acceso.es_principal) cambios.es_principal = principal;
      if (conCursos) {
        cambios.cursos = cursosPlano;
        if (vaciar.length > 0) cambios.anios_vaciar = vaciar;
      }
      ok = await onActualizar(acceso.id, cambios);
    } else {
      ok = await onCrear({
        correo: correo.trim().toLowerCase(),
        id_establecimiento: Number(colegio),
        rol,
        es_principal: principal,
        cursos: conCursos ? cursosPlano : [],
      });
    }
    setGuardando(false);
    if (ok) onCerrar();
  };

  return (
    <ModalBase
      titulo={editando ? 'Editar acceso de colegio' : 'Nuevo acceso de colegio'}
      onCerrar={onCerrar}
      ancho="max-w-2xl"
      pie={
        <>
          <button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>Cancelar</button>
          <button type="button" onClick={guardar} disabled={!formularioValido || guardando} className={CLASE_PRIMARIO}>
            {guardando ? 'Guardando…' : 'Guardar'}
          </button>
        </>
      }
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="sm:col-span-2">
          <label htmlFor="ac-correo" className="block text-xs font-bold text-gray-600 mb-1">Correo institucional</label>
          <input
            id="ac-correo" type="email" value={correo} disabled={editando}
            onChange={e => setCorreo(e.target.value)}
            placeholder={`nombre.apellido${dominio}`} className={CLASE_INPUT}
          />
          {!editando && correo.trim() !== '' && !correoValido && (
            <p className="text-xs text-red-600 mt-1">El correo debe terminar en {dominio}.</p>
          )}
        </div>
        <div>
          <label htmlFor="ac-colegio" className="block text-xs font-bold text-gray-600 mb-1">Establecimiento</label>
          <select id="ac-colegio" value={colegio} disabled={editando} onChange={e => setColegio(e.target.value)} className={CLASE_INPUT}>
            <option value="">Seleccione…</option>
            {catalogo.colegios.map(c => (
              <option key={c.id_establecimiento} value={c.id_establecimiento}>{c.rbd} · {c.nombre}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="ac-rol" className="block text-xs font-bold text-gray-600 mb-1">Perfil</label>
          <select id="ac-rol" value={rol} onChange={e => setRol(e.target.value)} className={CLASE_INPUT}>
            <option value="">Seleccione…</option>
            {catalogo.roles_asignables
              .filter(r => catalogo.roles_colegio.includes(r.rol))
              .map(r => <option key={r.rol} value={r.rol}>{etiquetaRol(r.rol)}</option>)}
          </select>
          {definicionRol && <p className="text-xs text-gray-500 mt-1">{definicionRol.descripcion}</p>}
        </div>
        <label className="sm:col-span-2 flex items-center gap-2 text-sm text-gray-700">
          <input type="checkbox" checked={principal} onChange={e => setPrincipal(e.target.checked)} className="h-4 w-4" />
          Acceso principal de esta persona
        </label>
      </div>

      {conCursos && (
        <section aria-label="Cursos permitidos" className="border border-gray-200 rounded-lg p-3 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-bold text-[#25306B]">Cursos permitidos por año</p>
            <div role="tablist" aria-label="Año escolar" className="flex gap-1">
              {anios.map(a => (
                <button
                  key={a} type="button" role="tab" aria-selected={anioSel === a} onClick={() => setAnioSel(a)}
                  className={`h-8 px-3 rounded-md text-sm font-semibold border ${anioSel === a ? 'bg-[#25306B] text-white border-[#25306B]' : 'bg-white text-[#25306B] border-gray-300 hover:bg-gray-50'}`}
                >
                  {a} <span className="text-xs font-normal">({(elegidos[a] ?? []).length})</span>
                </button>
              ))}
            </div>
          </div>
          <p className="text-xs text-gray-500">
            {exigeCursos
              ? 'El profesor jefe necesita al menos un curso. Sin cursos vigentes no verá ningún estudiante.'
              : 'Si no marca ningún curso, la persona ve todo el establecimiento. Si marca alguno, solo verá esos cursos y solo en los años donde tenga cursos.'}
          </p>
          {sinCursosVigentes && (
            <p role="alert" className="flex items-start gap-2 text-xs text-amber-800 bg-amber-50 border border-amber-300 rounded-md px-3 py-2">
              <AlertTriangle size={14} className="shrink-0 mt-0.5" aria-hidden="true" />
              Sin cursos para {aniosVigentes.join(' ni ')}: no verá estudiantes hasta que se le asigne un curso.
            </p>
          )}
          {!colegio ? (
            <p className="text-sm text-gray-500">Seleccione un establecimiento para ver sus cursos.</p>
          ) : cargandoCursos ? (
            <p className="text-sm text-gray-500" role="status">Cargando cursos…</p>
          ) : errorCursos ? (
            <p className="text-sm text-red-600">{errorCursos}</p>
          ) : listaCursos.length === 0 ? (
            <p className="text-sm text-gray-500">No hay cursos registrados en {anioSel} para este establecimiento.</p>
          ) : (
            <ul className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-56 overflow-auto">
              {listaCursos.map(etiqueta => {
                const marcado = (elegidos[anioSel] ?? []).some(c => claveCurso(c) === claveCurso(etiqueta));
                return (
                  <li key={etiqueta}>
                    <label className={`flex items-center gap-2 px-2 py-1.5 rounded-md border text-sm cursor-pointer ${marcado ? 'border-[#006BB9] bg-blue-50 text-[#25306B]' : 'border-gray-200 text-gray-700 hover:bg-gray-50'}`}>
                      <input type="checkbox" checked={marcado} onChange={() => alternarCurso(etiqueta)} className="h-4 w-4" />
                      {etiqueta}
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </ModalBase>
  );
}
