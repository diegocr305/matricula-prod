import { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { AVISO_CONTACTO, AVISO_FECHA, AVISO_TITULO, AVISO_VERSION } from '../../config/avisoPrivacidad';
import SeccionesAviso from './SeccionesAviso';

/** Página pública (sin sesión, fuera del Layout): términos de uso y política de privacidad. */
export default function TerminosPrivacidad() {
  const [expandir, setExpandir] = useState<boolean | null>(null);
  return (
    <div className="min-h-screen bg-gray-50">
      <div className="w-full h-1.5 flex"><div className="w-1/2 bg-[#006BB9]" /><div className="w-1/2 bg-[#FF1D3D]" /></div>
      <main className="max-w-3xl mx-auto px-5 py-8 leading-relaxed">
        <div className="flex items-center gap-3 mb-2">
          <ShieldCheck className="text-blue-700" size={30} />
          <h1 className="text-2xl font-extrabold text-blue-950">{AVISO_TITULO}</h1>
        </div>
        <p className="text-sm text-gray-600 mb-1">Sistema de Registro General de Matrícula · SLEP Valparaíso</p>
        <p className="text-xs text-gray-500 mb-5">{AVISO_FECHA} · Versión del texto: {AVISO_VERSION}</p>
        <div className="flex gap-3 mb-4">
          <button type="button" onClick={() => setExpandir(true)}
            className="text-sm font-bold text-blue-700 hover:underline">Expandir todo</button>
          <button type="button" onClick={() => setExpandir(false)}
            className="text-sm font-bold text-blue-700 hover:underline">Contraer todo</button>
        </div>
        <SeccionesAviso expandirTodo={expandir} />
        <p className="text-xs text-gray-500 mt-6">
          Consultas: <a className="text-blue-700 underline" href={`mailto:${AVISO_CONTACTO}`}>{AVISO_CONTACTO}</a>
        </p>
        <p className="mt-4"><a href="/login" className="text-sm text-blue-700 underline">Volver al ingreso</a></p>
      </main>
    </div>
  );
}
