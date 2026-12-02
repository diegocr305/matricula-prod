import ModalBase, { CLASE_PELIGRO, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './ModalBase';

interface ModalConfirmarProps {
  titulo: string;
  mensaje: string;
  textoConfirmar: string;
  peligro?: boolean;
  onConfirmar: () => void;
  onCancelar: () => void;
}

/** Confirmación previa a activar o desactivar un acceso. */
export default function ModalConfirmar({ titulo, mensaje, textoConfirmar, peligro, onConfirmar, onCancelar }: ModalConfirmarProps) {
  return (
    <ModalBase
      titulo={titulo}
      onCerrar={onCancelar}
      ancho="max-w-md"
      pie={
        <>
          <button type="button" onClick={onCancelar} className={CLASE_SECUNDARIO}>Cancelar</button>
          <button type="button" onClick={onConfirmar} className={peligro ? CLASE_PELIGRO : CLASE_PRIMARIO}>{textoConfirmar}</button>
        </>
      }
    >
      <p className="text-sm text-gray-700">{mensaje}</p>
    </ModalBase>
  );
}
