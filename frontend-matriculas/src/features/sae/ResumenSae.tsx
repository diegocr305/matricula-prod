import AyudaTermino from '../../components/AyudaTermino';
import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Download, ListChecks, Upload } from 'lucide-react';
import { useResumenSae } from './hooks/useResumenSae';
import ModalCargaSae from './ModalCargaSae';
import { rolActual, esSlep, puedeCargarListaSae } from '../../config/roles';
import { etiquetaEstadoSae } from './hooks/useSae';

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const fechaCorta = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString('es-CL') : '—');

const LISTAS: { clave: string; titulo: string; ayuda: string }[] = [
  { clave: 'se_va_con_prematricula_abierta', titulo: 'Se va del colegio y tiene pre-matrícula abierta', ayuda: 'El Director/a puede marcarlas «No renueva (SAE)» desde Admisión Escolar.' },
  { clave: 'nuevos_pendientes', titulo: 'Alumnos nuevos pendientes de matricular', ayuda: 'Figuran como nuevos en el SAE y aún no tienen matrícula.' },
  { clave: 'continua_sin_prematricula', titulo: 'Continúa en el SAE pero sin pre-matrícula', ayuda: 'Pueden matricularse desde el asistente de Admisión Escolar.' },
  { clave: 'prematriculas_fuera_de_lista', titulo: 'Pre-matrículas que no figuran en la lista SAE', ayuda: 'No se bloquean: conviene revisarlas.' },
  { clave: 'se_va', titulo: 'Alumnos que se van (según el SAE)', ayuda: 'No se pueden matricular en este colegio salvo excepción del Director/a.' },
  { clave: 'desconocido', titulo: 'Estado SAE no reconocido', ayuda: 'Se tratan como bloqueo hasta que el Director/a autorice una excepción.' },
];

function Tarjeta({ titulo, valor }: { titulo: string; valor: number }) {
  return (
    <div className="border border-gray-200 bg-white p-3 text-center rounded-lg">
      <p className="text-2xl font-bold text-[#25306B]">{valor}</p>
      <p className="text-xs text-gray-600">{titulo}</p>
    </div>
  );
}

/** Resumen de la lista de resultados SAE: por colegio (Director/a y otros perfiles de colegio) y por colegio para el nivel central. */
export default function ResumenSae() {
  const rol = rolActual();
  const central = esSlep(rol);
  const puedeCargar = puedeCargarListaSae(rol);
  // Enlaces desde el cuadro de proyeccion del Panel: /sae?anio=2027&colegio=17&lista=nuevos_pendientes (solo valores conocidos).
  const [params] = useSearchParams();
  const anioUrl = Number(params.get('anio'));
  const listaUrl = params.get('lista') ?? '';
  const h = useResumenSae(central, {
    anio: Number.isInteger(anioUrl) && anioUrl >= 2000 && anioUrl <= 2100 ? anioUrl : undefined,
    colegio: (params.get('colegio') ?? '').replace(/\D/g, ''),
  });
  const [filtroLista, setFiltroLista] = useState(LISTAS.some(l => l.clave === listaUrl) ? listaUrl : '');
  const [filtroCurso, setFiltroCurso] = useState('');
  const [cargaAbierta, setCargaAbierta] = useState(false);

  const vistaColegio = !!h.datos?.conteos;
  const listasVisibles = useMemo(
    () => LISTAS.filter(l => !filtroLista || l.clave === filtroLista),
    [filtroLista],
  );
  const curso = filtroCurso.trim().toLowerCase();
  const c = h.datos?.conteos;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <ListChecks className="h-7 w-7 text-blue-900" aria-hidden="true" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900 inline-flex items-center gap-2">Lista de resultados SAE <AyudaTermino termino="lista_sae" /></h1>
            <p className="text-sm text-gray-500">Resultados de la postulación por colegio y año, cruzados con las matrículas y pre-matrículas del RGM.</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {puedeCargar && (
            <button
              type="button" onClick={() => setCargaAbierta(true)} disabled={central && !h.colegio}
              title={central && !h.colegio ? 'Elija un colegio para cargar su lista' : undefined}
              className="inline-flex items-center gap-2 rounded-lg bg-[#006BB9] px-4 py-2 text-sm font-semibold text-white hover:bg-[#25306B] disabled:opacity-50"
            >
              <Upload className="h-4 w-4" aria-hidden="true" /> Cargar lista SAE
            </button>
          )}
          <button
            type="button" onClick={h.exportar} disabled={!vistaColegio}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-900 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
          >
            <Download className="h-4 w-4" aria-hidden="true" /> Exportar Excel
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm text-gray-600">
          Año
          <select className={entradaClase} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))}>
            {[2026, 2027, 2028].map(a => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        {central && (
          <label className="flex flex-col gap-1 text-sm text-gray-600">
            Colegio (ID del establecimiento)
            <input
              className={`${entradaClase} w-44`} inputMode="numeric" value={h.colegio} placeholder="Todos"
              onChange={(e) => h.setColegio(e.target.value.replace(/\D/g, ''))}
            />
          </label>
        )}
        {vistaColegio && (
          <>
            <label className="flex flex-col gap-1 text-sm text-gray-600">
              Estado
              <select className={entradaClase} value={filtroLista} onChange={(e) => setFiltroLista(e.target.value)}>
                <option value="">Todos</option>
                {LISTAS.map(l => <option key={l.clave} value={l.clave}>{l.titulo}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm text-gray-600">
              Curso
              <input className={`${entradaClase} w-40`} value={filtroCurso} placeholder="Ej: 1° Medio" onChange={(e) => setFiltroCurso(e.target.value)} />
            </label>
          </>
        )}
      </div>

      {h.error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{h.error}</p>}
      {h.errorDescarga && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{h.errorDescarga}</p>}
      {h.cargando && <p className="text-sm text-gray-500">Cargando…</p>}

      {!h.cargando && !h.error && h.datos?.lista_no_cargada && (
        <p role="status" className="rounded-lg border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700" data-testid="sae-resumen-sin-lista">
          La lista SAE de {h.anio} no está cargada{central && !h.colegio ? ' para ningún colegio' : ' para este colegio'}. Mientras tanto no se aplican las reglas de admisión.
        </p>
      )}

      {/* Nivel central sin colegio elegido: una fila por colegio con lista */}
      {central && !h.colegio && h.datos?.colegios && (
        h.datos.colegios.length === 0 ? (
          <p className="text-sm text-gray-500">Ningún colegio tiene lista cargada para {h.anio}.</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-[#EDF0F5] text-left text-xs uppercase text-gray-600">
                <tr>
                  {['RBD', 'Colegio', 'Total', etiquetaEstadoSae.continua, etiquetaEstadoSae.nuevo, etiquetaEstadoSae.se_va, 'No reconocido', 'Cargada'].map(t => <th key={t} className="px-3 py-2">{t}{t === "RBD" && <AyudaTermino termino="rbd" />}{t === etiquetaEstadoSae.continua && <AyudaTermino termino="sae_continua" />}{t === etiquetaEstadoSae.nuevo && <AyudaTermino termino="sae_nuevo" />}{t === etiquetaEstadoSae.se_va && <AyudaTermino termino="sae_se_va" />}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {h.datos.colegios.map(f => (
                  <tr key={f.id_establecimiento} className="cursor-pointer hover:bg-gray-50" onClick={() => h.setColegio(String(f.id_establecimiento))}>
                    <td className="px-3 py-2 font-mono">{f.rbd}</td>
                    <td className="px-3 py-2"><button type="button" className="text-left font-semibold text-[#006BB9] underline">{f.colegio}</button></td>
                    <td className="px-3 py-2">{f.total}</td><td className="px-3 py-2">{f.continua}</td><td className="px-3 py-2">{f.nuevo}</td>
                    <td className="px-3 py-2">{f.se_va}</td><td className="px-3 py-2">{f.desconocido}</td><td className="px-3 py-2">{fechaCorta(f.cargada_en)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {vistaColegio && c && (
        <>
          {h.datos?.carga && (
            <p className="text-xs text-gray-500">Archivo: {h.datos.carga.archivo} · cargado el {fechaCorta(h.datos.carga.cargada_en)} · {h.datos.carga.total} alumnos ({h.datos.carga.invalidas} filas inválidas).</p>
          )}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6" data-testid="sae-conteos">
            <Tarjeta titulo={etiquetaEstadoSae.continua} valor={c.continua} />
            <Tarjeta titulo={etiquetaEstadoSae.nuevo} valor={c.nuevo} />
            <Tarjeta titulo={etiquetaEstadoSae.se_va} valor={c.se_va} />
            <Tarjeta titulo="Estado no reconocido" valor={c.desconocido} />
            <Tarjeta titulo="Ya matriculados o renovados" valor={c.ya_matriculados_o_renovados} />
            <Tarjeta titulo="Nuevos pendientes" valor={c.nuevos_pendientes} />
            <Tarjeta titulo="Se va con pre-matrícula abierta" valor={c.se_va_con_prematricula_abierta} />
            <Tarjeta titulo="Continúa sin pre-matrícula" valor={c.continua_sin_prematricula} />
            <Tarjeta titulo="Pre-matrículas fuera de la lista" valor={c.prematriculas_fuera_de_lista} />
          </div>

          {listasVisibles.map(l => {
            const items = (h.datos?.listas?.[l.clave] ?? []).filter(i => !curso || (i.curso ?? '').toLowerCase().includes(curso));
            return (
              <section key={l.clave} className="space-y-2 rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
                <h2 className="font-bold text-blue-900">{l.titulo} ({items.length})</h2>
                <p className="text-xs text-gray-500">{l.ayuda}</p>
                {items.length === 0 ? (
                  <p className="text-xs text-gray-400">Sin casos con este filtro.</p>
                ) : (
                  <table className="w-full text-sm">
                    <thead className="border-b text-left text-gray-500"><tr><th className="py-1 pr-3 font-medium">RUN</th><th className="py-1 pr-3 font-medium">Alumno</th><th className="py-1 font-medium">Curso</th></tr></thead>
                    <tbody>
                      {items.map(i => (
                        <tr key={`${l.clave}-${i.run}`} className="border-b last:border-0">
                          <td className="py-1 pr-3 font-mono text-xs">{i.run}</td><td className="py-1 pr-3">{i.nombre}</td><td className="py-1">{i.curso ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            );
          })}
        </>
      )}

      {cargaAbierta && (
        <ModalCargaSae
          idEstablecimiento={central ? h.colegio : undefined}
          onCerrar={() => setCargaAbierta(false)}
          onAplicado={h.recargar}
        />
      )}
    </div>
  );
}
