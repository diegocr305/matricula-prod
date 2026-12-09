import { useToast } from '../../components/Toast';
import BannerRestricciones from './BannerRestricciones';
import { useRestriccionesEstudiante } from './hooks/useRestricciones';

interface Props {
  rut?: string | null;
  contexto?: string;
  rutsIngresados?: (string | null | undefined)[];
}

/** Aviso no bloqueante: trae las restricciones vigentes del estudiante y las muestra. Sin permiso o sin restricciones no pinta nada. */
export default function AvisoRestriccionesEstudiante({ rut, contexto, rutsIngresados }: Props) {
  const { restricciones } = useRestriccionesEstudiante(rut);
  const { toast } = useToast();
  return <BannerRestricciones restricciones={restricciones} contexto={contexto} rutsIngresados={rutsIngresados} onError={(m) => toast.error(m)} />;
}
