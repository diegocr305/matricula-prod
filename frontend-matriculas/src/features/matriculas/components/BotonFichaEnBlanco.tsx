import { useState } from 'react';
import { FileText, Loader2 } from 'lucide-react';
import { puedeImprimirFicha } from '../../../config/roles';
import { descargarPdf } from '../../../utils/descargarPdf';

interface Props {
  anio: number;
  /** Solo TI y Admision SLEP: el colegio elegido. Los perfiles de colegio usan el suyo. */
  colegioSeleccionado?: string;
}

/** «Ficha en blanco»: el mismo formulario vacio, con el colegio y el ano, para completar a mano sin conexion. */
export default function BotonFichaEnBlanco({ anio, colegioSeleccionado }: Props) {
  const rol = (() => { try { return JSON.parse(localStorage.getItem('usuario') || 'null')?.rol as string | undefined; } catch { return undefined; } })();
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');
  if (!puedeImprimirFicha(rol)) return null;
  const descargar = async () => {
    setTrabajando(true);
    setError('');
    try {
      const q = new URLSearchParams({ anio: String(anio) });
      if (colegioSeleccionado) q.set('establecimiento_id', colegioSeleccionado);
      await descargarPdf(`/matriculas/ficha-en-blanco?${q.toString()}`, `Ficha_en_blanco_${anio}.pdf`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setTrabajando(false);
    }
  };
  return (
    <>
      <button
        type="button" onClick={descargar} disabled={trabajando}
        className="inline-flex items-center gap-2 h-9 px-3 rounded-md border border-gray-300 text-gray-700 text-sm font-semibold hover:bg-gray-50 disabled:opacity-50"
      >
        {trabajando ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />} Ficha en blanco
      </button>
      {error && <span role="alert" className="text-xs text-red-700">{error}</span>}
    </>
  );
}
