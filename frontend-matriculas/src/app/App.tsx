import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Login from '../features/auth/Login';
import HomeMenu from '../features/home/NuevoInicio';
import Estadisticas from '../features/dashboard/PanelSegunRol';
import Estudiantes from '../features/estudiantes/Estudiantes';
import Matriculas from '../features/matriculas/Matriculas';
import NuevaMatricula from '../features/matriculas/NuevaMatricula';
import ConfirmarRenovacion from '../features/matriculas/ConfirmarRenovacion';
import CuestionarioRetiro from '../features/matriculas/CuestionarioRetiro';
import Verificador from '../features/documentos/Verificador';
import TerminosPrivacidad from '../features/legal/TerminosPrivacidad';
import ListaDocumentos from '../features/documentos/gestion/ListaDocumentos';
import DetalleDocumento from '../features/documentos/gestion/DetalleDocumento';
import EditorDocumento, { EditarDocumento } from '../features/documentos/gestion/EditorDocumento';
import AcuerdosPendientes from '../features/documentos/gestion/AcuerdosPendientes';
import Auditoria from '../features/auditoria/Auditoria';
import PanelAsistencia from '../features/asistencia/PanelAsistencia';
import CargaSige from '../features/cargaSige/CargaSige';
import Usuarios from '../features/usuarios/Usuarios';
import ConfiguracionCalendario from '../features/academico/ConfiguracionCalendario';
import AsistenciaDia from '../features/academico/AsistenciaDia';
import GrillaAsistencia from '../features/academico/GrillaAsistencia';
import MiFirma from '../features/academico/MiFirma';
import MiCuenta from '../features/cuenta/MiCuenta';
import SolicitarAccesoEquipo from '../features/solicitudes-acceso/SolicitarAccesoEquipo';
import SeguimientoSuspensiones from '../features/seguimiento/SeguimientoSuspensiones';
import SeguimientoMatriculas from '../features/seguimiento/SeguimientoMatriculas';
import OfertaColegio from '../features/oferta/OfertaColegio';
import MonitoreoOferta from '../features/oferta/MonitoreoOferta';
import ProcesoAnual from '../features/proceso-anual/ProcesoAnual';
import MonitoreoProcesoAnual from '../features/proceso-anual/MonitoreoProcesoAnual';
import VistaEjecutiva from '../features/ejecutiva/VistaEjecutiva';
import ResumenSae from '../features/sae/ResumenSae';
import Presentacion from '../features/presentacion/Presentacion';
import Ayuda from '../features/ayuda/Ayuda';
import Glosario from '../features/ayuda/Glosario';
import VerificacionSeguridad from '../features/auth/VerificacionSeguridad';
import Layout from '../components/Layout';
import EncuestaCambioCurso from '../features/matriculas/CuestionarioCambio';
import PortalFirmaApoderado from '../features/matriculas/PortalFirmaAPoderado';
import { ToastProvider } from '../components/Toast';
import { esTokenExpirado, obtenerTiempoRestanteMs, cerrarSesionPorExpiracion, descodificarToken } from '../utils/auth';
import { puedeVerPestana, puedeVerPanelDeControl, puedeVerVistaEjecutiva, rutaInicioPorRol, rolActual, type Pestana } from '../config/roles';

// ============================================================================
// GUARDIÁN POR ROL: bloquea el acceso por URL directa a una pestaña que el
// rol no tiene habilitada (p. ej. un Matriculador escribiendo /inicio a mano).
// La protección real de datos la hace el backend; esto evita la pantalla vacía.
// ============================================================================
const RutaPorRol = ({ pestana, requiere, children }: { pestana: Pestana; requiere?: (rol?: string | null) => boolean; children: React.ReactNode }) => {
  const permitido = pestana === 'panel' ? puedeVerPanelDeControl(rolActual()) : puedeVerPestana(rolActual(), pestana);
  if (!permitido || (requiere && !requiere(rolActual()))) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
};

// Raíz '/': el Visualizador_SLEP aterriza en la Vista ejecutiva; el resto ve el Home. /inicio no se redirige.
const InicioPorRol = () => {
  const destino = rutaInicioPorRol(rolActual());
  return destino === '/' ? <HomeMenu /> : <Navigate to={destino} replace />;
};

// ============================================================================
// COMPONENTE GUARDIÁN (Protección de Rutas y Expiración de Token)
// ============================================================================
const RutaProtegida = ({ children }: { children: React.ReactNode }) => {
  const token = localStorage.getItem('token');
  
  if (!token) {
    return <Navigate to="/login" replace />;
  }

  // Si el token ya venció, limpiar almacenamiento y expulsar con aviso
  if (esTokenExpirado(token)) {
    localStorage.removeItem('token');
    localStorage.removeItem('usuario');
    return <Navigate to="/login?motivo=expirado" replace />;
  }
  // Segundo factor: sin aviso aceptado y PIN verificado no se entra a la plataforma
  if (descodificarToken(token)?.mfa !== true) {
    return <Navigate to="/seguridad" replace />;
  }

  // Temporizador proactivo: Si el usuario permanece inactivo en la vista,
  // se cierra la sesión en el instante exacto en que expira el token
  useEffect(() => {
    const tiempoRestante = obtenerTiempoRestanteMs(token);
    if (tiempoRestante <= 0) {
      cerrarSesionPorExpiracion();
      return;
    }

    const timer = setTimeout(() => {
      cerrarSesionPorExpiracion();
    }, tiempoRestante);

    return () => clearTimeout(timer);
  }, [token]);
  
  return <>{children}</>;
};

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
        
        {/* 1. RUTA PÚBLICA (La única que se puede ver sin iniciar sesión) */}
        <Route path="/login" element={<Login />} />
        <Route path="/verificar" element={<Verificador />} />
        <Route path="/terminos" element={<TerminosPrivacidad />} />
        <Route path="/seguridad" element={<VerificacionSeguridad />} />
        <Route path="/encuesta-retiro/:id" element={<CuestionarioRetiro />} />
        <Route path="/encuesta-cambio-curso/:id" element={<EncuestaCambioCurso />} />
        <Route path="/firma-prueba" element={<PortalFirmaApoderado />} /> 
        <Route path="/autorizacion/:token" element={<PortalFirmaApoderado />} />

        {/* 2. RUTAS PRIVADAS (Protegidas por el Guardián) */}
        <Route 
          path="/" 
          element={
            <RutaProtegida>
              <Layout />
            </RutaProtegida>
          }
        >
          {/* Todas estas rutas hijas heredan la protección del Layout */}
          
          <Route index element={<InicioPorRol />} />
          <Route path="inicio" element={<RutaPorRol pestana="panel"><Estadisticas/></RutaPorRol>} />
          <Route path="matriculas" element={<Matriculas />} />
          <Route path="matriculas/nueva" element={<NuevaMatricula />} />
          <Route path="matriculas/confirmar-renovacion/:idMatricula" element={<ConfirmarRenovacion />} />
          <Route path="estudiantes" element={<Estudiantes />} />
          <Route path="sae" element={<RutaPorRol pestana="matriculas"><ResumenSae /></RutaPorRol>} />
          <Route path="asistencia" element={<RutaPorRol pestana="asistencia"><PanelAsistencia /></RutaPorRol>} />
          <Route path="seguimiento-suspensiones" element={<RutaPorRol pestana="seguimiento"><SeguimientoSuspensiones /></RutaPorRol>} />
          <Route path="seguimiento-matriculas" element={<RutaPorRol pestana="seguimiento"><SeguimientoMatriculas /></RutaPorRol>} />
          <Route path="oferta" element={<RutaPorRol pestana="oferta"><OfertaColegio /></RutaPorRol>} />
          <Route path="oferta/monitoreo" element={<RutaPorRol pestana="oferta"><MonitoreoOferta /></RutaPorRol>} />
          <Route path="proceso-anual" element={<RutaPorRol pestana="matriculas"><ProcesoAnual /></RutaPorRol>} />
          <Route path="proceso-anual/monitoreo" element={<RutaPorRol pestana="oferta"><MonitoreoProcesoAnual /></RutaPorRol>} />
          <Route path="vista-ejecutiva" element={<RutaPorRol pestana="oferta" requiere={puedeVerVistaEjecutiva}><VistaEjecutiva /></RutaPorRol>} />
          <Route path="usuarios" element={<RutaPorRol pestana="usuarios"><Usuarios /></RutaPorRol>} />
          <Route path="academico/asistencia" element={<RutaPorRol pestana="academico"><AsistenciaDia /></RutaPorRol>} />
          <Route path="academico/mi-firma" element={<RutaPorRol pestana="academico"><MiFirma /></RutaPorRol>} />
          <Route path="academico/grilla" element={<RutaPorRol pestana="academico"><GrillaAsistencia /></RutaPorRol>} />
          <Route path="academico/calendario" element={<RutaPorRol pestana="academico"><ConfiguracionCalendario /></RutaPorRol>} />
          <Route path="documentos" element={<RutaPorRol pestana="documentos"><ListaDocumentos /></RutaPorRol>} />
          <Route path="documentos/nueva-acta" element={<RutaPorRol pestana="documentos"><EditorDocumento familia="acta" /></RutaPorRol>} />
          <Route path="documentos/nuevo-memorandum" element={<RutaPorRol pestana="documentos"><EditorDocumento familia="memorandum" /></RutaPorRol>} />
          <Route path="documentos/acuerdos" element={<RutaPorRol pestana="documentos"><AcuerdosPendientes /></RutaPorRol>} />
          <Route path="documentos/:id/editar" element={<RutaPorRol pestana="documentos"><EditarDocumento /></RutaPorRol>} />
          <Route path="documentos/:id" element={<RutaPorRol pestana="documentos"><DetalleDocumento /></RutaPorRol>} />
          <Route path="presentacion" element={<Presentacion />} />
          <Route path="ayuda" element={<Ayuda />} />
          <Route path="ayuda/glosario" element={<Glosario />} />
            <Route path="mi-cuenta" element={<MiCuenta />} />
          <Route path="solicitar-acceso" element={<RutaPorRol pestana="matriculas"><SolicitarAccesoEquipo /></RutaPorRol>} />
          <Route path="auditoria" element={<RutaPorRol pestana="auditoria"><Auditoria /></RutaPorRol>} />
          {/* Módulo exclusivo de TI: el servidor valida el permiso (lista de correos autorizados) */}
          <Route path="carga-sige" element={<CargaSige />} />
          
        </Route>

      </Routes>
    </BrowserRouter>
  </ToastProvider>
);
}