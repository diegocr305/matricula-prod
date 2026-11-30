// utils/anioMatricula.ts
// Años en que se puede matricular. Espejo de matricula_service.anios_matricula_permitidos:
// siempre el año actual; el siguiente solo si el período está abierto (ANIO_MATRICULA_SIGUIENTE_ABIERTO).
// La fuente de verdad es GET /matriculas/anios-permitidos; esta función sirve de respaldo local.

export function aniosPermitidos(siguienteAbierto = false, hoy: Date = new Date()): number[] {
  const actual = hoy.getFullYear();
  return siguienteAbierto ? [actual, actual + 1] : [actual];
}
