import ModalBase, { CLASE_SECUNDARIO } from './components/ModalBase';
import Badge from '../../components/Badge';
import { formatearFecha } from './api';
import type { EventoHistorial } from './api';

const ETIQUETA_TABLA: Record<string, string> = {
  acceso_establecimiento: 'Acceso de colegio',
  acceso_curso: 'Cursos',
  usuario: 'Usuario',
};

interface HistorialAccesoProps {
  correo: string;
  eventos: EventoHistorial[];
  cargando: boolean;
  onCerrar: () => void;
}

/** Últimos cambios de un acceso (quién, cuándo y qué campos). */
export default function HistorialAcceso({ correo, eventos, cargando, onCerrar }: HistorialAccesoProps) {
  return (
    <ModalBase
      titulo={`Historial de ${correo}`}
      onCerrar={onCerrar}
      ancho="max-w-2xl"
      pie={<button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>Cerrar</button>}
    >
      {cargando ? (
        <p className="text-sm text-gray-500" role="status">Cargando historial…</p>
      ) : eventos.length === 0 ? (
        <p className="text-sm text-gray-500">Aún no hay cambios registrados para este correo.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {eventos.map((e, i) => (
            <li key={`${e.fecha}-${i}`} className="py-2.5 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tono="info">{ETIQUETA_TABLA[e.tabla] ?? e.tabla}</Badge>
                <span className="text-sm font-semibold text-gray-800">{e.accion}</span>
                <span className="text-xs text-gray-500">{formatearFecha(e.fecha)}</span>
              </div>
              <p className="text-xs text-gray-600">
                Realizado por {e.actor || 'sistema'}
                {e.campos.length > 0 && <> · Campos: {e.campos.join(', ')}</>}
              </p>
            </li>
          ))}
        </ul>
      )}
    </ModalBase>
  );
}
