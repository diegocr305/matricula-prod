import { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { puedeVerPestana, puedeVerPanelDeControl, puedeEscribir, esSlep, puedeRegistrarOferta } from '../../../config/roles';

export interface Indicador {
  clave: string;
  titulo: string;
  /** null = cargando; undefined = error (se muestra "—") */
  valor: number | null | undefined;
}

const ESTADOS_INDICADOR: { clave: string; titulo: string; estado: string }[] = [
  { clave: 'activas', titulo: 'Matrículas activas', estado: 'Activa' },
  { clave: 'pendientes_firma', titulo: 'Pendientes de firma', estado: 'Pendiente Firma' },
  { clave: 'pendientes_retiro', titulo: 'Pendientes de retiro', estado: 'Pendiente Retiro' },
];

export const useInicio = () => {
  const [usuario, setUsuario] = useState<any>(null);
  const context = useOutletContext<{ colegioSeleccionado?: string; colegioActual?: { rbd: string; nombre: string } }>() || {};
  const colegioSeleccionado = context.colegioSeleccionado || '';
  const colegioActual = context.colegioActual;

  const [anio, setAnio] = useState<string>('');
  const [indicadores, setIndicadores] = useState<Indicador[]>([]);

  useEffect(() => {
    const usuarioString = localStorage.getItem('usuario');
    if (usuarioString) {
      setUsuario(JSON.parse(usuarioString));
    }
  }, []);

  // Visibilidad de accesos según el catálogo central de roles (config/roles.ts).
  const puedeVerPanel = puedeVerPanelDeControl(usuario?.rol);
  const puedeVerAsistencia = puedeVerPestana(usuario?.rol, 'asistencia');
  const puedeVerAuditoria = puedeVerPestana(usuario?.rol, 'auditoria');
  const puedeVerUsuarios = puedeVerPestana(usuario?.rol, 'usuarios');
  const puedeVerSeguimiento = puedeVerPestana(usuario?.rol, 'seguimiento');
  const puedeVerOfertaColegio = puedeVerPestana(usuario?.rol, 'oferta') && (!esSlep(usuario?.rol) || puedeRegistrarOferta(usuario?.rol));
  const puedeVerOfertaCentral = puedeVerPestana(usuario?.rol, 'oferta') && esSlep(usuario?.rol);
  const puedeMatricular = puedeEscribir(usuario?.rol);

  // Indicadores: /matriculas con page_size=1 devuelve `total` y lo puede consultar cualquier rol.
  // Sin establecimiento seleccionado (nivel central) no se muestran.
  useEffect(() => {
    if (!colegioSeleccionado) return;
    const token = localStorage.getItem('token');
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    let cancelado = false;

    setIndicadores(ESTADOS_INDICADOR.map(i => ({ clave: i.clave, titulo: i.titulo, valor: null })));

    const cargar = async () => {
      // Mismo criterio que Admisión Escolar: el año más reciente con registros del colegio
      let anioConsulta = String(new Date().getFullYear());
      try {
        const r = await fetch(`${API_BASE_URL}/matriculas/opciones-filtro?establecimiento_id=${colegioSeleccionado}`, { headers });
        if (r.ok) {
          const j = await r.json();
          if (Array.isArray(j?.anios) && j.anios.length > 0) anioConsulta = String(j.anios[0]);
        }
      } catch { /* se usa el año actual */ }
      if (cancelado) return;
      setAnio(anioConsulta);

      await Promise.all(ESTADOS_INDICADOR.map(async (ind) => {
        let valor: number | undefined;
        try {
          const params = new URLSearchParams({
            establecimiento_id: colegioSeleccionado,
            anio: anioConsulta,
            estado: ind.estado,
            page: '1',
            page_size: '1',
          });
          const r = await fetch(`${API_BASE_URL}/matriculas?${params.toString()}`, { headers });
          if (r.ok) {
            const j = await r.json();
            if (typeof j?.total === 'number') valor = j.total;
          }
        } catch { valor = undefined; }
        if (cancelado) return;
        setIndicadores(prev => prev.map(p => (p.clave === ind.clave ? { ...p, valor } : p)));
      }));
    };
    cargar();
    return () => { cancelado = true; };
  }, [colegioSeleccionado]);

  return {
    usuario,
    colegioSeleccionado,
    colegioActual,
    anio: colegioSeleccionado ? anio : '',
    // Sin establecimiento seleccionado (nivel central) no hay indicadores
    indicadores: colegioSeleccionado ? indicadores : [],
    puedeMatricular,
    puedeVerPanel,
    puedeVerAsistencia,
    puedeVerAuditoria,
    puedeVerUsuarios,
    puedeVerSeguimiento,
    puedeVerOfertaColegio,
    puedeVerOfertaCentral,
  };
};
