import { useEffect, useState } from 'react';
import { API_BASE_URL } from '../config/api';

/**
 * Clave normalizada de un curso (espejo de backend/alcance_cursos.clave_curso):
 * sin tildes, minúsculas, sin "°"/"º" y con espacios colapsados.
 */
export const claveCurso = (texto: string | null | undefined): string =>
  String(texto ?? '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[°º]/g, '')
    .replace(/\s+/g, ' ')
    .trim();

export interface CursoPermitido { anio: number; curso: string }

/**
 * Cursos que el servidor le permite al usuario (GET /auth/alcance).
 * `null` = sin restricción por curso (todo su establecimiento) o aún cargando.
 * El servidor valida igualmente: esto solo evita ofrecer opciones que serían rechazadas.
 */
export const useAlcanceCursos = (): CursoPermitido[] | null => {
  const [cursos, setCursos] = useState<CursoPermitido[] | null>(null);
  useEffect(() => {
    const token = localStorage.getItem('token');
    if (!token) return;
    fetch(`${API_BASE_URL}/auth/alcance`, { headers: { Authorization: `Bearer ${token}` } })
      .then(r => (r.ok ? r.json() : { cursos: null }))
      .then(j => setCursos(Array.isArray(j?.cursos) ? j.cursos : null))
      .catch(() => setCursos(null));
  }, []);
  return cursos;
};

/** Filtra una lista de cursos según el alcance y el año de matrícula. Sin alcance devuelve la lista intacta. */
export const filtrarCursosPorAlcance = (
  cursos: string[],
  alcance: CursoPermitido[] | null,
  anio: number | string,
): string[] => {
  if (alcance === null) return cursos;
  const permitidas = new Set(alcance.filter(c => Number(c.anio) === Number(anio)).map(c => claveCurso(c.curso)));
  return cursos.filter(c => permitidas.has(claveCurso(c)));
};
