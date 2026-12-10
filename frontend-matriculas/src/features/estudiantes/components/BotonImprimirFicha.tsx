import { useState } from 'react';
import { Loader2, Printer } from 'lucide-react';
import { puedeImprimirFicha } from '../../../config/roles';
import { descargarPdf } from '../../../utils/descargarPdf';

interface Props {
  rut: string;
  anio?: number | string;
}

/** «Imprimir ficha»: PDF institucional del estudiante (sin datos de salud). Cada impresion queda auditada en el servidor. */
export default function BotonImprimirFicha({ rut, anio }: Props) {
  const rol = (() => { try { return JSON.parse(localStorage.getItem('usuario') || 'null')?.rol as string | undefined; } catch { return undefined; } })();
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');
  if (!puedeImprimirFicha(rol)) return null;
  const imprimir = async () => {
    setTrabajando(true);
    setError('');
    try {
      const a = Number(anio) || new Date().getFullYear();
      await descargarPdf(`/estudiante/${encodeURIComponent(rut)}/ficha-pdf?anio=${a}`, `Ficha_estudiante_${a}.pdf`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setTrabajando(false);
    }
  };
  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button" onClick={imprimir} disabled={trabajando}
        className="inline-flex items-center gap-2 h-9 px-3 rounded-md border border-blue-900 text-blue-900 text-sm font-semibold hover:bg-blue-50 disabled:opacity-50"
      >
        {trabajando ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />} Imprimir ficha
      </button>
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
    </div>
  );
}
