import { AVISO_SECCIONES } from '../../config/avisoPrivacidad';

interface Props {
  /** Cuando cambia, fuerza abrir (true) o cerrar (false) todas las secciones. */
  expandirTodo?: boolean | null;
}

/** Secciones plegables (details/summary) con el texto de términos y privacidad. */
export default function SeccionesAviso({ expandirTodo = null }: Props) {
  return (
    <div className="space-y-2">
      {AVISO_SECCIONES.map(s => (
        <details
          key={`${s.id}-${expandirTodo === null ? 'x' : String(expandirTodo)}`}
          open={expandirTodo === null ? !!s.abierta : expandirTodo}
          className="group border border-gray-200 rounded-lg bg-white"
        >
          <summary className="cursor-pointer select-none px-4 py-3 font-bold text-blue-950 text-sm rounded-lg hover:bg-gray-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600">
            {s.titulo}
          </summary>
          <div className="px-4 pb-4 pt-1 space-y-3 text-sm text-gray-700 leading-relaxed">
            {s.parrafos.map((p, i) => <p key={i}>{p}</p>)}
            {s.lista && (
              <ul className="list-disc pl-5 space-y-2">
                {s.lista.map((l, i) => <li key={i}>{l}</li>)}
              </ul>
            )}
          </div>
        </details>
      ))}
    </div>
  );
}
