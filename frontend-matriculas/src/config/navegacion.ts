import { Home, FolderOpen, Users, PieChart, CalendarCheck, Activity, UploadCloud, UserCog, BookOpen, CalendarDays, ClipboardCheck, Table2, CalendarX, School, Gauge, ShieldCheck, PenLine, FileText, FilePlus2, Mail, ListChecks, BadgeCheck, LifeBuoy, ClipboardList, UserPlus, LayoutDashboard } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { puedeVerPestana, puedeVerPanelDeControl, esSlep, puedeRegistrarOferta, puedeTomarAsistencia, puedeCrearDocumento, puedeVerResumenSae, puedeVerProcesoAnualColegio, puedeVerOfertaGlobal, puedeVerVistaEjecutiva, puedeSolicitarAccesoEquipo } from './roles';
import type { Pestana } from './roles';

export interface ItemNavegacion {
  ruta: string;
  texto: string;
  icono: LucideIcon;
  /** Pestaña del catálogo de roles que habilita el ítem (config/roles.ts). */
  pestana?: Pestana;
  /** Ítem habilitado por el permiso del servidor (Carga SIGE), no por rol. */
  requierePermisoSige?: boolean;
  /** Oferta educativa: 'colegio' = grilla del colegio (perfiles de colegio y TI); 'central' = monitoreo (nivel central). */
  vistaOferta?: 'colegio' | 'central';
  /** Proceso anual: 'colegio' = editor y proyeccion del colegio (Director/a, Visualizador_Colegio y TI); 'central' = monitoreo (nivel central). */
  vistaProceso?: 'colegio' | 'central';
  /** Solo perfiles que firman la asistencia (Mi firma). */
  soloFirmantes?: boolean;
  /** Solo perfiles que crean documentos (Nueva acta / Nuevo memorandum). */
  soloCreadores?: boolean;
  /** Solo perfiles que ven el resumen de la lista SAE (espejo de roles.puede_ver_resumen_sae). */
  soloResumenSae?: boolean;
  /** Solo el Director/a (espejo de roles.puede_solicitar_acceso_equipo). */
  soloDirector?: boolean;
  /** Vista ejecutiva (espejo de roles.puede_ver_vista_ejecutiva). */
  vistaEjecutiva?: boolean;
}

export interface GrupoNavegacion {
  titulo: string;
  items: ItemNavegacion[];
}

/** Modelo de navegación del riel lateral (grupos aprobados en decisiones.md). */
export const GRUPOS_NAVEGACION: GrupoNavegacion[] = [
  {
    titulo: 'Trabajo diario',
    items: [
      { ruta: '/', texto: 'Inicio', icono: Home },
      { ruta: '/matriculas', texto: 'Admisión Escolar', icono: FolderOpen },
      { ruta: '/estudiantes', texto: 'Estudiantes', icono: Users },
      { ruta: '/proceso-anual', texto: 'Proceso de matrícula 2027', icono: ClipboardList, pestana: 'matriculas', vistaProceso: 'colegio' },
      { ruta: '/sae', texto: 'Lista SAE', icono: ListChecks, pestana: 'matriculas', soloResumenSae: true },
      { ruta: '/presentacion', texto: 'Presentación del sistema', icono: BookOpen },
      { ruta: '/ayuda', texto: 'Ayuda y manuales', icono: LifeBuoy },
    ],
  },
  {
    titulo: 'Análisis',
    items: [
      { ruta: '/inicio', texto: 'Panel de Control', icono: PieChart, pestana: 'panel' },
      { ruta: '/asistencia', texto: 'Asistencia', icono: CalendarCheck, pestana: 'asistencia' },
      { ruta: '/seguimiento-suspensiones', texto: 'Seguimiento de suspensiones', icono: CalendarX, pestana: 'seguimiento' },
      { ruta: '/seguimiento-matriculas', texto: 'Seguimiento de matrículas', icono: Users, pestana: 'seguimiento' },
    { ruta: '/oferta', texto: 'Oferta educativa', icono: School, pestana: 'oferta', vistaOferta: 'colegio' },
      { ruta: '/oferta/monitoreo', texto: 'Monitoreo de oferta educativa', icono: Gauge, pestana: 'oferta', vistaOferta: 'central' },
      { ruta: '/proceso-anual/monitoreo', texto: 'Monitoreo del proceso de matrícula', icono: Gauge, pestana: 'oferta', vistaProceso: 'central' },
      { ruta: '/vista-ejecutiva', texto: 'Vista ejecutiva', icono: LayoutDashboard, pestana: 'oferta', vistaEjecutiva: true },
    ],
  },
  {
    titulo: 'Libro de clases',
    items: [
      { ruta: '/academico/asistencia', texto: 'Asistencia del día', icono: ClipboardCheck, pestana: 'academico' },
      { ruta: '/academico/grilla', texto: 'Grilla de asistencia', icono: Table2, pestana: 'academico' },
      { ruta: '/academico/calendario', texto: 'Calendario y cursos', icono: CalendarDays, pestana: 'academico' },
      { ruta: '/academico/mi-firma', texto: 'Mi firma', icono: PenLine, pestana: 'academico', soloFirmantes: true },
    ],
  },
  {
    titulo: 'Documentos',
    items: [
      { ruta: '/documentos', texto: 'Mis documentos', icono: FileText, pestana: 'documentos' },
      { ruta: '/documentos/nueva-acta', texto: 'Nueva acta', icono: FilePlus2, pestana: 'documentos', soloCreadores: true },
      { ruta: '/documentos/nuevo-memorandum', texto: 'Nuevo memorándum', icono: Mail, pestana: 'documentos', soloCreadores: true },
      { ruta: '/documentos/acuerdos', texto: 'Acuerdos pendientes', icono: ListChecks, pestana: 'documentos' },
      { ruta: '/verificar', texto: 'Verificar documento', icono: BadgeCheck, pestana: 'documentos' },
    ],
  },
  {
    titulo: 'Mi cuenta',
    items: [
      { ruta: '/mi-cuenta', texto: 'Mi cuenta / Seguridad', icono: ShieldCheck },
      { ruta: '/solicitar-acceso', texto: 'Solicitar acceso para mi equipo', icono: UserPlus, pestana: 'matriculas', soloDirector: true },
    ],
  },
  {
    titulo: 'Administración',
    items: [
      { ruta: '/auditoria', texto: 'Trazabilidad y Auditoría', icono: Activity, pestana: 'auditoria' },
      { ruta: '/usuarios', texto: 'Usuarios y perfiles', icono: UserCog, pestana: 'usuarios' },
      { ruta: '/carga-sige', texto: 'Carga SIGE', icono: UploadCloud, requierePermisoSige: true },
    ],
  },
];

/** Filtra los grupos por rol y permiso SIGE. Un grupo sin ítems visibles se omite. */
export function gruposVisibles(rol: string | null | undefined, puedeVerCargaSige: boolean): GrupoNavegacion[] {
  return GRUPOS_NAVEGACION
    .map(g => ({
      ...g,
      items: g.items.filter(i => {
        if (i.requierePermisoSige) return puedeVerCargaSige;
        if (i.soloCreadores && !puedeCrearDocumento(rol)) return false;
        if (i.soloFirmantes && !puedeTomarAsistencia(rol)) return false;
        if (i.soloResumenSae && !puedeVerResumenSae(rol)) return false;
        if (i.soloDirector && !puedeSolicitarAccesoEquipo(rol)) return false;
        if (i.vistaEjecutiva) return puedeVerVistaEjecutiva(rol);
        if (i.ruta === '/inicio') return puedeVerPanelDeControl(rol);
        if (i.vistaProceso === 'colegio') return puedeVerProcesoAnualColegio(rol);
        if (i.vistaProceso === 'central') return puedeVerOfertaGlobal(rol);
        if (i.vistaOferta === 'colegio') return puedeVerPestana(rol, 'oferta') && (!esSlep(rol) || puedeRegistrarOferta(rol));
        if (i.vistaOferta === 'central') return puedeVerPestana(rol, 'oferta') && esSlep(rol);
        if (i.pestana) return puedeVerPestana(rol, i.pestana);
        return true;
      }),
    }))
    .filter(g => g.items.length > 0);
}

/** ¿La ruta actual pertenece al ítem? Exacta para "/", por segmento para el resto. */
export function rutaActiva(rutaActual: string, rutaItem: string): boolean {
  if (rutaItem === '/') return rutaActual === '/';
  return rutaActual === rutaItem || rutaActual.startsWith(rutaItem + '/');
}
