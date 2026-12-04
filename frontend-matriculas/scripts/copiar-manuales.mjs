// Copia los manuales PDF desde docs/ a public/manuales/ para que Vite los publique en dist/manuales/.
// Se ejecuta solo antes de cada build (script npm "prebuild"). No editar los PDF en public/manuales/:
// la fuente es docs/ (se regeneran con docs/*/generar_*.py).
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const raiz = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const destino = join(raiz, 'frontend-matriculas', 'public', 'manuales');
const MANUALES = [
  'docs/manual_directores/Manual_Directores_Libro_de_Clases_RGM.pdf',
  'docs/manual_uatp/Manual_UATP_Accesos_RGM.pdf',
  'docs/guia_marcha_blanca/Guia_Rapida_Renovacion_2027_RGM.pdf',
];

mkdirSync(destino, { recursive: true });
const faltantes = [];
for (const rel of MANUALES) {
  const origen = join(raiz, rel);
  if (!existsSync(origen)) { faltantes.push(rel); continue; }
  copyFileSync(origen, join(destino, rel.split('/').pop()));
  console.log('[manuales] copiado ' + rel);
}
if (faltantes.length) {
  console.error('[manuales] FALTAN PDF en docs/ (genérelos con su generar_*.py):\n  ' + faltantes.join('\n  '));
  process.exit(1);
}