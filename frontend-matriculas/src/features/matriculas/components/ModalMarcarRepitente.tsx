import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { API_BASE_URL } from '../../../config/api';

interface Opciones {
  disponible: boolean;
  mensaje?: string | null;
  origen?: string;
  letra_origen?: string;
  curso_actual?: string;
  cursos: { letra: string; curso_etiqueta: string }[];
}

interface Props {
  idMatricula: number;
  estudiante: string;
  onCerrar: () => void;
  onListo: () => void;
}

const leerDetalle = (d: any, def: string) => (typeof d?.detail === 'string' ? d.detail : d?.detail?.mensaje) || def;

/** «Marcar repitente» sobre una matricula ya renovada: vuelve al grado que cursó el año anterior y conserva la firma. */
export default function ModalMarcarRepitente({ idMatricula, estudiante, onCerrar, onListo }: Props) {
  const [ops, setOps] = useState<Opciones | null>(null);
  const [letra, setLetra] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [exito, setExito] = useState('');
  const headers = { Authorization: `Bearer ${localStorage.getItem('token')}` };

  useEffect(() => {
    fetch(`${API_BASE_URL}/matriculas/${idMatricula}/opciones-marcar-repitente`, { headers })
      .then(async (r) => {
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(leerDetalle(d, 'No se pudieron cargar los cursos.'));
        setOps(d);
        const porDefecto = d.cursos?.find((c: any) => c.letra === d.letra_origen) ?? d.cursos?.[0];
        setLetra(porDefecto?.letra ?? '');
      })
      .catch((e) => setError(e.message));
  }, [idMatricula]); // eslint-disable-line react-hooks/exhaustive-deps

  const confirmar = async () => {
    setEnviando(true);
    setError('');
    try {
      const r = await fetch(`${API_BASE_URL}/matriculas/${idMatricula}/marcar-repitente`, {
        method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify({ letra }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(leerDetalle(d, 'No se pudo marcar como repitente.'));
      setExito(d.mensaje || 'Quedó como repitente.');
      onListo();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Marcar repitente">
      <div className="bg-white shadow-2xl w-full max-w-md">
        <div className="flex items-start justify-between bg-[#25306B] p-5 text-white">
          <div>
            <h3 className="text-lg font-bold">Marcar repitente</h3>
            <p className="mt-0.5 text-sm text-blue-200">{estudiante}</p>
          </div>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-blue-200 hover:text-white"><X size={20} /></button>
        </div>
        <div className="space-y-4 p-6 text-sm text-gray-800">
          {!ops && !error && <p>Cargando…</p>}
          {exito ? (
            <p className="border border-emerald-200 bg-emerald-50 p-3 font-medium text-emerald-800">{exito}</p>
          ) : ops && !ops.disponible ? (
            <p className="border border-amber-200 bg-amber-50 p-3 text-amber-800">{ops.mensaje}</p>
          ) : ops ? (
            <>
              <p>
                El estudiante no fue promovido: su matrícula pasa de <strong>{ops.curso_actual}</strong> al mismo grado que cursó
                el año anterior (<strong>{ops.origen}</strong>). <strong>La firma del apoderado se mantiene.</strong>
              </p>
              <label className="block">
                <span className="mb-1 block font-semibold">Curso en que repite</span>
                <select value={letra} onChange={(e) => setLetra(e.target.value)} className="h-10 w-full border border-gray-300 px-2">
                  {ops.cursos.map((c) => <option key={c.letra} value={c.letra}>{c.curso_etiqueta}</option>)}
                </select>
              </label>
            </>
          ) : null}
          {error && <p role="alert" className="border border-red-200 bg-red-50 p-3 text-red-800">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onCerrar} className="h-10 border border-gray-300 px-4 font-semibold">{exito ? 'Cerrar' : 'Cancelar'}</button>
            {!exito && ops?.disponible && (
              <button type="button" onClick={confirmar} disabled={enviando || !letra}
                className="h-10 bg-[#006BB9] px-4 font-semibold text-white hover:bg-[#25306B] disabled:opacity-50">
                {enviando ? 'Guardando…' : 'Confirmar repitente'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
