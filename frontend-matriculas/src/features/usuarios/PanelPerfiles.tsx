import { etiquetaRol } from '../../config/roles';
import Badge from '../../components/Badge';
import type { Catalogo } from './api';

const ETIQUETA_PESTANA: Record<string, string> = {
  inicio: 'Inicio',
  matriculas: 'Admisión Escolar',
  estudiantes: 'Estudiantes',
  panel: 'Panel de Control',
  panel_reducido: 'Panel de Control (reducido: renovación y semáforo)',
  asistencia: 'Asistencia',
  auditoria: 'Auditoría',
  usuarios: 'Usuarios y perfiles',
};

const ETIQUETA_ALCANCE: Record<string, string> = {
  slep: 'Todo el SLEP',
  colegio: 'Su establecimiento',
};

/** "Qué puede hacer cada perfil", leído del catálogo del servidor. */
export default function PanelPerfiles({ catalogo }: { catalogo: Catalogo }) {
  return (
    <section aria-label="Perfiles del sistema" className="grid grid-cols-1 md:grid-cols-2 gap-3">
      {catalogo.perfiles.map(p => (
        <article key={p.rol} className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-[#25306B]">{etiquetaRol(p.rol)}</h3>
            <Badge tono={p.escribe ? 'exito' : 'neutro'}>{p.escribe ? 'Puede matricular y editar' : 'Solo lectura'}</Badge>
            <Badge tono="info">{ETIQUETA_ALCANCE[p.alcance] ?? p.alcance}</Badge>
          </div>
          <p className="text-sm text-gray-600">{p.descripcion}</p>
          <p className="text-xs text-gray-500">
            <span className="font-bold">Ve: </span>
            {p.pestanas.map(x => ETIQUETA_PESTANA[x] ?? x).join(' · ')}
          </p>
        </article>
      ))}
    </section>
  );
}
