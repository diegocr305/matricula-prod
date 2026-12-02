import { esPanelReducido, rolActual } from '../../config/roles';
import Inicio from './Inicio';
import PanelReducido from './PanelReducido';

/** /inicio: Panel completo, o la vista reducida (renovación + semáforo por curso) para Matriculador / Profesor jefe. */
export default function PanelSegunRol() {
  return esPanelReducido(rolActual()) ? <PanelReducido /> : <Inicio />;
}
