import { limpiarHtml } from '../textoRico';
import './textoRico.css';

/** Muestra un campo de texto largo. `html` indica documento con formato_texto=html; si no, es texto plano antiguo. */
export default function TextoEnriquecido({ valor, html, className = '' }: { valor?: string | null; html: boolean; className?: string }) {
  if (!valor) return null;
  if (!html) return <p className={`whitespace-pre-wrap ${className}`}>{valor}</p>;
  return <div className={`texto-rico ${className}`} dangerouslySetInnerHTML={{ __html: limpiarHtml(valor) }} />;
}