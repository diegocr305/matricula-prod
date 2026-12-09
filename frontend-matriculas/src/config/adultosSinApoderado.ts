/**
 * Educación de adultos sin apoderado (steering 20): en estos colegios el apoderado titular es
 * OPCIONAL y firma el propio estudiante.
 *
 * La lista vive en el servidor (backend/adultos_sin_apoderado.py, variable RBD_ADULTOS_SIN_APODERADO)
 * y se lee de GET /config/adultos-sin-apoderado, así agregar un RBD no requiere cambiar código.
 * RBD_ADULTOS_SIN_APODERADO_DEFECTO es solo el respaldo mientras responde el servidor (espejo del defecto del backend).
 */
import { useEffect, useState } from 'react';
import { API_BASE_URL } from './api';

export const RBD_ADULTOS_SIN_APODERADO_DEFECTO: readonly string[] = ['12146', '1507'];
export const PARENTESCO_ESTUDIANTE_DEFECTO = 'Otro'; // valor del catalogo (config/parentescos.ts)
export const TEXTO_ESTUDIANTE_ADULTO = 'Estudiante adulto: no requiere apoderado';
export const TEXTO_FIRMA_ESTUDIANTE_ADULTO =
  'Firma el propio estudiante. Si no se registra apoderado, el sistema lo deja como su propio apoderado titular para firmar en SIMPLE.';

/** Misma regla que el backend (es_rbd_sin_apoderado): coincidencia exacta del RBD como texto. */
export function esRbdSinApoderado(rbd: string | number | null | undefined, lista: readonly string[] = RBD_ADULTOS_SIN_APODERADO_DEFECTO): boolean {
  if (rbd === null || rbd === undefined) return false;
  const texto = String(rbd).trim();
  return texto !== '' && lista.includes(texto);
}

interface ListaAdultos { rbds: readonly string[]; ids: readonly number[] }
const LISTA_DEFECTO: ListaAdultos = { rbds: RBD_ADULTOS_SIN_APODERADO_DEFECTO, ids: [] };
let cache: ListaAdultos | null = null;
let pendiente: Promise<ListaAdultos> | null = null;

function cargarLista(): Promise<ListaAdultos> {
  if (cache) return Promise.resolve(cache);
  if (!pendiente) {
    const token = localStorage.getItem('token');
    pendiente = fetch(`${API_BASE_URL}/config/adultos-sin-apoderado`, { headers: { Authorization: `Bearer ${token}` } })
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (!Array.isArray(d?.rbds)) return LISTA_DEFECTO;
        cache = {
          rbds: (d.rbds as unknown[]).map(String),
          ids: Array.isArray(d.ids_establecimiento) ? (d.ids_establecimiento as unknown[]).map(Number) : [],
        };
        return cache;
      })
      .catch(() => LISTA_DEFECTO)
      .finally(() => { pendiente = null; });
  }
  return pendiente;
}

/**
 * `esSinApoderado(rbd)` y `esSinApoderadoId(id_establecimiento)` con la lista del servidor
 * (o el respaldo mientras carga). Un RBD o id desconocido o vacío nunca califica.
 */
export function useAdultosSinApoderado() {
  const [lista, setLista] = useState<ListaAdultos>(cache ?? LISTA_DEFECTO);
  useEffect(() => {
    let vivo = true;
    cargarLista().then(l => { if (vivo) setLista(l); });
    return () => { vivo = false; };
  }, []);
  return {
    esSinApoderado: (rbd: string | number | null | undefined) => esRbdSinApoderado(rbd, lista.rbds),
    esSinApoderadoId: (id: string | number | null | undefined) =>
      id !== null && id !== undefined && id !== '' && lista.ids.includes(Number(id)),
  };
}
