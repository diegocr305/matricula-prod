// Verificacion de resolverGradoLetra (sin runner de tests en el frontend): node --experimental-strip-types scripts/verificar-grado-curso.mjs
import assert from 'node:assert/strict';
const { resolverGradoLetra } = await import('../src/utils/gradoCurso.ts');
const casos = [
  ['Nivel de Transición 1 A', 214, 24, 'A'], ['nivel de transicion 1 a', 214, 24, 'A'], ['Nivel Medio Mayor C', 214, 23, 'C'],
  ['Nivel de Transición 2 B', 214, 25, 'B'], ['8° Básico B', 110, 8, 'B'], ['3° Básico A', 214, 3, 'A'], ['1° Medio A', 310, 1, 'A'],
  ['1er nivel de Transición (Pre-kinder) A', 10, 4, 'A'], ['2° nivel de Transición (Kinder) B', 10, 5, 'B'], ['Nivel Medio Mayor A', 10, 3, 'A'],
];
for (const [curso, tipo, grado, letra] of casos) assert.deepEqual(resolverGradoLetra(curso, tipo), { cod_grado: grado, letra }, `${curso} (${tipo})`);
console.log(`OK ${casos.length} casos`);