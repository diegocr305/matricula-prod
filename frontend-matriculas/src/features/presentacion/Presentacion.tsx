import { Mail } from 'lucide-react';
import Badge from '../../components/Badge';
import { rolActual, rolCanonico } from '../../config/roles';
import { CONTENIDO_PRESENTACION as C } from './contenidoPresentacion';

/** Presentación del sistema: el texto vive en contenidoPresentacion.ts. */
export default function Presentacion() {
  const miRol = rolCanonico(rolActual());

  return (
    <div className="space-y-6 max-w-4xl mx-auto pb-10">
      <h1 className="text-2xl font-bold text-gray-800">{C.titulo}</h1>

      <section className="bg-white px-5 py-4 rounded-lg shadow-sm border border-gray-200 border-l-4 border-l-[#FF1D3D] space-y-2">
        <h2 className="text-lg font-bold text-[#25306B]">{C.bienvenida.titulo}</h2>
        {C.bienvenida.parrafos.map(p => <p key={p} className="text-sm text-gray-700">{p}</p>)}
      </section>

      <section aria-label={C.pasosTitulo} className="space-y-3">
        <h2 className="text-base font-bold text-[#25306B]">{C.pasosTitulo}</h2>
        <ol className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {C.pasos.map((paso, i) => (
            <li key={paso.titulo} className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 flex gap-3">
              <span className="shrink-0 w-8 h-8 rounded-full bg-[#006BB9] text-white flex items-center justify-center text-sm font-bold" aria-hidden="true">{i + 1}</span>
              <div>
                <h3 className="text-sm font-bold text-[#25306B]">{paso.titulo}</h3>
                <p className="text-sm text-gray-600">{paso.descripcion}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-label={C.perfilesTitulo} className="space-y-3">
        <h2 className="text-base font-bold text-[#25306B]">{C.perfilesTitulo}</h2>
        <ul className="space-y-2">
          {C.perfiles.map(p => {
            const esMio = miRol === p.rol;
            return (
              <li key={p.rol} className={`rounded-lg border p-4 ${esMio ? 'border-[#006BB9] bg-blue-50' : 'border-gray-200 bg-white'}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-bold text-[#25306B]">{p.titulo}</h3>
                  {esMio && <Badge tono="info">{C.perfilActual}</Badge>}
                </div>
                <p className="text-sm text-gray-600 mt-1">{p.descripcion}</p>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-label={C.soporteTitulo} className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 space-y-2">
        <h2 className="text-base font-bold text-[#25306B]">{C.soporteTitulo}</h2>
        <p className="text-sm text-gray-600">{C.soporteTexto}</p>
        <ul className="space-y-1">
          {C.contactos.map(c => (
            <li key={c.correo} className="flex items-center gap-2 text-sm">
              <Mail size={14} className="text-[#006BB9]" aria-hidden="true" />
              <span className="text-gray-600">{c.etiqueta}:</span>
              <a href={`mailto:${c.correo}`} className="text-[#006BB9] font-semibold hover:underline">{c.correo}</a>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
