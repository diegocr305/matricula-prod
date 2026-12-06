import { Link } from 'react-router-dom';
import { BookOpen, BookText, Download, ExternalLink, FileText, LifeBuoy, Mail } from 'lucide-react';
import { rolActual, rolCanonico } from '../../config/roles';

export const CORREO_SOPORTE = 'tecnologia@slepvalparaiso.cl';

export interface Manual {
  id: 'guia' | 'directores' | 'uatp';
  titulo: string;
  descripcion: string;
  archivo: string;
}

export const MANUALES: Record<Manual['id'], Manual> = {
  guia: {
    id: 'guia',
    titulo: 'Guía rápida: renovación de matrícula 2027',
    descripcion: 'Paso a paso para funcionarios del colegio: confirmar la renovación con el apoderado, firma en SIMPLE con Clave Única, estados y certificados.',
    archivo: 'Guia_Rapida_Renovacion_2027_RGM.pdf',
  },
  directores: {
    id: 'directores',
    titulo: 'Manual de Directores: libro de clases',
    descripcion: 'Calendario, cursos, asistencia diaria, firma con código OTP, oferta educativa, suspensiones y documentos.',
    archivo: 'Manual_Directores_Libro_de_Clases_RGM.pdf',
  },
  uatp: {
    id: 'uatp',
    titulo: 'Manual UATP: accesos de colegio',
    descripcion: 'Cómo dar, cambiar y desactivar accesos de funcionarios de colegio, con cursos para profesores jefes y carga masiva.',
    archivo: 'Manual_UATP_Accesos_RGM.pdf',
  },
};

const ROLES_COLEGIO = ['Colegio', 'Matriculador', 'Docente_Jefe', 'Visualizador_Colegio'];

/** Orden de los manuales según el perfil: primero los que le corresponden. */
export function manualesParaRol(rol?: string | null): { principales: Manual[]; otros: Manual[] } {
  const canonico = rolCanonico(rol) ?? '';
  const { guia, directores, uatp } = MANUALES;
  if (canonico === 'UATP') return { principales: [uatp], otros: [guia, directores] };
  if (ROLES_COLEGIO.includes(canonico)) return { principales: [directores, guia], otros: [] };
  return { principales: [guia, directores, uatp], otros: [] };
}

export const urlManual = (archivo: string): string => `${import.meta.env.BASE_URL}manuales/${archivo}`;

function TarjetaManual({ manual }: { manual: Manual }) {
  const url = urlManual(manual.archivo);
  return (
    <li className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 flex flex-col sm:flex-row sm:items-center gap-3">
      <FileText size={28} className="shrink-0 text-[#006BB9]" aria-hidden="true" />
      <div className="flex-1">
        <h3 className="text-sm font-bold text-[#25306B]">{manual.titulo}</h3>
        <p className="text-sm text-gray-600">{manual.descripcion}</p>
      </div>
      <div className="flex gap-2 shrink-0">
        <a href={url} target="_blank" rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 h-9 px-3 rounded-md bg-[#006BB9] text-white text-sm font-semibold hover:bg-[#25306B] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
          <ExternalLink size={16} aria-hidden="true" /> Abrir
        </a>
        <a href={url} download={manual.archivo}
          className="inline-flex items-center gap-1.5 h-9 px-3 rounded-md border border-gray-300 text-[#25306B] text-sm font-semibold hover:bg-[#EDF0F5] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
          <Download size={16} aria-hidden="true" /> Descargar
        </a>
      </div>
    </li>
  );
}

/** Centro de ayuda: manuales PDF servidos como estáticos (public/manuales, copiados por el prebuild). */
export default function Ayuda() {
  const { principales, otros } = manualesParaRol(rolActual());
  return (
    <div className="space-y-6 max-w-4xl mx-auto pb-10">
      <div className="bg-white px-5 py-4 rounded-lg shadow-sm border border-gray-200 border-l-4 border-l-[#FF1D3D]">
        <h1 className="text-2xl font-bold text-[#25306B] flex items-center gap-2"><LifeBuoy size={24} aria-hidden="true" /> Ayuda y manuales</h1>
        <p className="text-sm text-gray-600 mt-1">Guías en PDF para usar el Registro General de Matrícula. Se abren en una pestaña nueva o se descargan.</p>
      </div>

      <section aria-label="Manuales para su perfil" className="space-y-3">
        <h2 className="text-base font-bold text-[#25306B]">Para su perfil</h2>
        <ul className="space-y-3">{principales.map(m => <TarjetaManual key={m.id} manual={m} />)}</ul>
      </section>

      {otros.length > 0 && (
        <section aria-label="Otros manuales" className="space-y-3">
          <h2 className="text-base font-bold text-[#25306B]">Otros manuales</h2>
          <ul className="space-y-3">{otros.map(m => <TarjetaManual key={m.id} manual={m} />)}</ul>
        </section>
      )}

      <section aria-label="Más ayuda" className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Link to="/ayuda/glosario" className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 flex gap-3 hover:border-[#006BB9]">
          <BookText size={24} className="shrink-0 text-[#006BB9]" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-[#25306B]">Glosario</h3>
            <p className="text-sm text-gray-600">Qué significa cada término del sistema: estados, SAE, cupos, firma y más. Con búsqueda.</p>
          </div>
        </Link>
        <Link to="/presentacion" className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 flex gap-3 hover:border-[#006BB9]">
          <BookOpen size={24} className="shrink-0 text-[#006BB9]" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-[#25306B]">Presentación del sistema</h3>
            <p className="text-sm text-gray-600">Qué hace el sistema, sus pasos principales y qué puede hacer cada perfil.</p>
          </div>
        </Link>
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 flex gap-3">
          <Mail size={24} className="shrink-0 text-[#006BB9]" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-[#25306B]">Soporte técnico</h3>
            <p className="text-sm text-gray-600">Área de Tecnología e Informática, SLEP Valparaíso.</p>
            <a href={`mailto:${CORREO_SOPORTE}`} className="text-sm font-semibold text-[#006BB9] underline">{CORREO_SOPORTE}</a>
          </div>
        </div>
      </section>
    </div>
  );
}