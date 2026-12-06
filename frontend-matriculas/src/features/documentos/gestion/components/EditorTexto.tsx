import { useEffect } from 'react';
import { EditorContent, useEditor, useEditorState } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Placeholder from '@tiptap/extension-placeholder';
import { Table, TableCell, TableHeader, TableRow } from '@tiptap/extension-table';
import { Bold, Heading2, Heading3, Italic, List, ListOrdered, Redo2, Table2, Underline as IconoSubrayado, Undo2 } from 'lucide-react';
import { htmlParaGuardar } from '../textoRico';
import './textoRico.css';

interface Props {
  /** HTML inicial. El editor no se re-sincroniza: para cargar otro contenido cambie la `key`. */
  valor: string;
  onChange: (html: string) => void;
  etiqueta: string;
  placeholder?: string;
  minAlto?: string;
}

const boton = (activo: boolean) =>
  `p-1.5 rounded-md border text-gray-700 disabled:opacity-40 ${activo ? 'bg-blue-100 border-blue-300 text-blue-900' : 'bg-white border-transparent hover:bg-gray-100'}`;

/**
 * Editor de texto enriquecido (Tiptap, licencia MIT, 100% en el navegador: sin nube, sin cuentas ni claves, sin IA).
 * Entrega HTML; el servidor lo vuelve a sanitizar con lista blanca antes de guardar (steering 25).
 */
export default function EditorTexto({ valor, onChange, etiqueta, placeholder = 'Escriba aquí…', minAlto = '9rem' }: Props) {
  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [2, 3] }, link: false, code: false, codeBlock: false, strike: false, horizontalRule: false }),
      Table.configure({ resizable: false }),
      TableRow, TableHeader, TableCell,
      Placeholder.configure({ placeholder }),
    ],
    content: valor,
    immediatelyRender: false,
    editorProps: { attributes: { 'aria-label': etiqueta, role: 'textbox', 'aria-multiline': 'true' } },
    onUpdate: ({ editor: e }) => onChange(htmlParaGuardar(e.getHTML())),
  });
  const estado = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      negrita: !!e?.isActive('bold'), cursiva: !!e?.isActive('italic'), subrayado: !!e?.isActive('underline'),
      h2: !!e?.isActive('heading', { level: 2 }), h3: !!e?.isActive('heading', { level: 3 }),
      lista: !!e?.isActive('bulletList'), numerada: !!e?.isActive('orderedList'), tabla: !!e?.isActive('table'),
      deshacer: !!e?.can().undo(), rehacer: !!e?.can().redo(),
    }),
  });
  useEffect(() => () => { editor?.destroy(); }, [editor]);
  if (!editor || !estado) return <div className="border border-gray-300 rounded-lg h-24 bg-gray-50" aria-busy="true" />;
  const c = () => editor.chain().focus();
  const B = ({ t, activo, onClick, deshab, children }: { t: string; activo?: boolean; onClick: () => void; deshab?: boolean; children: React.ReactNode }) => (
    <button type="button" title={t} aria-label={t} aria-pressed={!!activo} disabled={deshab} onClick={onClick} className={boton(!!activo)}>{children}</button>
  );
  return (
    <div className="border border-gray-300 rounded-lg bg-white focus-within:ring-2 focus-within:ring-blue-200">
      <div role="toolbar" aria-label={`Formato de ${etiqueta}`} className="flex flex-wrap items-center gap-0.5 border-b border-gray-200 px-1.5 py-1 bg-gray-50 rounded-t-lg">
        <B t="Negrita" activo={estado.negrita} onClick={() => c().toggleBold().run()}><Bold className="w-4 h-4" /></B>
        <B t="Cursiva" activo={estado.cursiva} onClick={() => c().toggleItalic().run()}><Italic className="w-4 h-4" /></B>
        <B t="Subrayado" activo={estado.subrayado} onClick={() => c().toggleUnderline().run()}><IconoSubrayado className="w-4 h-4" /></B>
        <span className="w-px h-5 bg-gray-300 mx-1" aria-hidden />
        <B t="Título" activo={estado.h2} onClick={() => c().toggleHeading({ level: 2 }).run()}><Heading2 className="w-4 h-4" /></B>
        <B t="Subtítulo" activo={estado.h3} onClick={() => c().toggleHeading({ level: 3 }).run()}><Heading3 className="w-4 h-4" /></B>
        <span className="w-px h-5 bg-gray-300 mx-1" aria-hidden />
        <B t="Lista con viñetas" activo={estado.lista} onClick={() => c().toggleBulletList().run()}><List className="w-4 h-4" /></B>
        <B t="Lista numerada" activo={estado.numerada} onClick={() => c().toggleOrderedList().run()}><ListOrdered className="w-4 h-4" /></B>
        <B t="Insertar tabla de 3 columnas" activo={estado.tabla} deshab={estado.tabla} onClick={() => c().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}><Table2 className="w-4 h-4" /></B>
        <span className="w-px h-5 bg-gray-300 mx-1" aria-hidden />
        <B t="Deshacer" deshab={!estado.deshacer} onClick={() => c().undo().run()}><Undo2 className="w-4 h-4" /></B>
        <B t="Rehacer" deshab={!estado.rehacer} onClick={() => c().redo().run()}><Redo2 className="w-4 h-4" /></B>
        {estado.tabla && (
          <span className="flex items-center gap-1 ml-2 text-xs">
            <button type="button" onClick={() => c().addRowAfter().run()} className="px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-100">+ Fila</button>
            <button type="button" onClick={() => c().addColumnAfter().run()} className="px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-100">+ Columna</button>
            <button type="button" onClick={() => c().deleteRow().run()} className="px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-100">− Fila</button>
            <button type="button" onClick={() => c().deleteColumn().run()} className="px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-100">− Columna</button>
            <button type="button" onClick={() => c().deleteTable().run()} className="px-2 py-1 rounded border border-red-200 text-red-700 bg-white hover:bg-red-50">Quitar tabla</button>
          </span>
        )}
      </div>
      <EditorContent editor={editor} className="texto-rico px-3 py-2 text-sm" style={{ minHeight: minAlto }} />
    </div>
  );
}