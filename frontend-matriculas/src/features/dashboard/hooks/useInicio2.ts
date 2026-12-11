import { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { obtenerAnioAdmision } from '../../../config/anioAdmision';

export const useInicio2 = () => {
  const [estadisticas, setEstadisticas] = useState({
    ultima_actualizacion: null as string | null,
    anios_disponibles: [] as number[],
    total_activos: 0,
    matriculados: 0,                  // matriculados reales (sin pre-matrículas por confirmar)
    prematriculas_por_confirmar: 0,   // pre-matrículas que el apoderado aún no confirma
    total_inactivos: 0,    // 🌟 El total general de retiros
    por_nivel: [],
    por_curso: [],         // 🌟 Desglose de alumnos activos
    por_curso_retiros: [], // 🌟 NUEVO: Desglose de alumnos retirados/inactivos
    historico: [] as any[],
    // KPIs del proceso de renovación (piloto)
    renovacion: {
      activa: false,
      por_renovar: 0,
      por_confirmar: 0,
      pendiente_renovacion: 0,
      pendiente_nuevas: 0,
      pendiente_firma: 0,
      firmada: 0,
      firmada_clave_unica: 0,
      firmada_papel: 0,
      no_renueva: 0,
      egresado: 0,
      egresa_no_renueva: 0,
      total_a_renovar: 0,
      avance_pct: 0,
    },
    calidad_dato: {
      total: 0,
      con_apoderado: 0,
      sin_apoderado: 0,
      pct_con_apoderado: 0,
    },
  });
  
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [anioSeleccionado, setAnioSeleccionado] = useState('');
  // El Panel abre en el anio de admision vigente; hasta saberlo no se carga nada (evita una carga con '' y otra despues).
  // El Panel abre en el anio de admision vigente; hasta saberlo no se carga nada (evita una carga con '' y otra despues).
  const [anioAdmision, setAnioAdmision] = useState<number | null>(null);
  const [anioListo, setAnioListo] = useState(false);
  const [nivelesSeleccionados, setNivelesSeleccionados] = useState<string[]>(['parvularia', 'basica', 'media', 'adultos', 'especial']);
  const { colegioSeleccionado } = useOutletContext<{ colegioSeleccionado: string }>();

  useEffect(() => {
    let vigente = true;
    obtenerAnioAdmision().then((a) => {
      if (!vigente) return;
      setAnioAdmision(a);
      setAnioSeleccionado(String(a));
      setAnioListo(true);
    });
    return () => { vigente = false; };
  }, []);

  useEffect(() => {
    if (!anioListo) return;
    const token = localStorage.getItem('token');
    setCargando(true); 

    let url = `${API_BASE_URL}/dashboard/estadisticas?`;
    const params = new URLSearchParams();
    if (colegioSeleccionado) params.append('establecimiento_id', colegioSeleccionado);
    if (anioSeleccionado) params.append('anio', anioSeleccionado);
    if (nivelesSeleccionados.length < 5) params.append('nivel', nivelesSeleccionados.join(','));
    
    url += params.toString();

    fetch(url, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}` 
      }
    })
      .then(res => {
        if (res.status === 401) throw new Error('Sesión expirada. Por favor, inicia sesión nuevamente.');
        if (!res.ok) throw new Error('Error al cargar métricas');
        return res.json();
      })
      .then(data => {
        // 🌟 La data que viene del backend ahora llenará automáticamente 
        // total_inactivos y por_curso_retiros si tu backend los envía.
        setEstadisticas(data); 
        setCargando(false);
      })
      .catch(err => {
        setError(err.message);
        setCargando(false);
      });
  }, [anioListo, colegioSeleccionado, anioSeleccionado, nivelesSeleccionados]);

  return {
    estadisticas,
    cargando,
    error,
    anioSeleccionado,
    setAnioSeleccionado,
    anioAdmision,
    nivelesSeleccionados,
    setNivelesSeleccionados
  };
};