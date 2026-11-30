// Espejo de backend/catalogos_ede.py (Circular 0030 / EDE). Mantener ambos iguales.
export const PUEBLOS_ORIGINARIOS = ['Mapuche', 'Aymara', 'Rapa Nui', 'Lickanantay (Atacameño)', 'Quechua', 'Colla',
  'Diaguita', 'Kawésqar', 'Yagán', 'Chango', "Selk'nam", 'Otro'];
export const SIN_PUEBLO = 'No pertenece a ningún pueblo originario';

export const NIVELES_EDUCACIONALES = ['Sin estudios', 'Básica incompleta', 'Básica completa', 'Media incompleta',
  'Media completa', 'Técnica superior incompleta', 'Técnica superior completa', 'Superior incompleta',
  'Superior completa', 'Postgrado'];

export const IDENTIDADES_GENERO = ['Cisgénero', 'Transgénero', 'No binario'];

export const VIVE_CON = ['Ambos padres', 'Madre', 'Padre', 'Abuelos', 'Otro familiar', 'Tutor legal', 'Institución', 'Otro'];

export const PAISES = ['Chile', 'Venezuela', 'Colombia', 'Perú', 'Haití', 'Argentina', 'Ecuador', 'Bolivia', 'Cuba',
  'Brasil', 'Paraguay', 'Uruguay', 'México', 'Panamá', 'República Dominicana', 'España', 'Italia', 'Alemania',
  'Suecia', 'China', 'Rusia', 'Jamaica', 'Estados Unidos', 'Francia', 'Otro'];

export const REGIONES_CHILE = ['Arica y Parinacota', 'Tarapacá', 'Antofagasta', 'Atacama', 'Coquimbo', 'Valparaíso',
  'Metropolitana de Santiago', "Libertador General Bernardo O'Higgins", 'Maule', 'Ñuble', 'Biobío', 'La Araucanía',
  'Los Ríos', 'Los Lagos', 'Aysén del General Carlos Ibáñez del Campo', 'Magallanes y de la Antártica Chilena',
  'Extranjero'];

export interface PersonaFamiliar {
  rut?: string | null; nombres?: string | null; apellido_paterno?: string | null; apellido_materno?: string | null;
  domicilio?: string | null; telefono?: string | null; correo?: string | null; nivel_educacional?: string | null;
}

export interface FichaEde {
  nombre_social?: string | null; identidad_genero?: string | null; nacionalidad?: string | null;
  pueblo_originario?: string | null; region_nacimiento?: string | null; ciudad_nacimiento?: string | null;
  vive_con?: string | null;
  sin_datos_padre: boolean; padre_es?: 'titular' | 'suplente' | 'otra' | null; padre: PersonaFamiliar;
  sin_datos_madre: boolean; madre_es?: 'titular' | 'suplente' | 'otra' | null; madre: PersonaFamiliar;
  nivel_educacional_apoderado?: string | null; nivel_educacional_suplente?: string | null;
}

// Si ya hay una persona guardada que no es el apoderado, el vínculo es 'otra'.
export const fichaEdeDesdeApi = (f: any): FichaEde => ({
  ...(f || {}),
  sin_datos_padre: !!f?.sin_datos_padre, padre: f?.padre_es ? {} : (f?.padre || {}),
  padre_es: f?.padre_es || (f?.padre ? 'otra' : null),
  sin_datos_madre: !!f?.sin_datos_madre, madre: f?.madre_es ? {} : (f?.madre || {}),
  madre_es: f?.madre_es || (f?.madre ? 'otra' : null),
});

export type VinculoFamiliar = 'titular' | 'suplente' | 'otra' | 'sin_datos';
export interface ApoderadoRef { nombre: string; relacion?: string | null }

export const vinculoActual = (f: FichaEde, rol: 'padre' | 'madre'): VinculoFamiliar | null =>
  f[`sin_datos_${rol}`] ? 'sin_datos' : (f[`${rol}_es`] || null);

// Propone 'es el apoderado titular/suplente' cuando su parentesco es Madre/Padre y aún no se eligió nada.
export function sugerirVinculos(f: FichaEde, titular?: ApoderadoRef | null, suplente?: ApoderadoRef | null): FichaEde {
  let r = f;
  for (const rol of ['madre', 'padre'] as const) {
    if (vinculoActual(r, rol)) continue;
    const parentesco = rol === 'madre' ? 'madre' : 'padre';
    const es = (a?: ApoderadoRef | null) => !!a?.nombre && (a.relacion || '').trim().toLowerCase() === parentesco;
    if (es(titular)) r = { ...r, [`${rol}_es`]: 'titular' };
    else if (es(suplente)) r = { ...r, [`${rol}_es`]: 'suplente' };
  }
  return r;
}

const vacio = (v?: string | null) => !v || !String(v).trim();

// Misma regla que backend/services/ficha_ede_service.py::validar
export function validarFichaEde(f: FichaEde): string | null {
  for (const [rol, etiqueta] of [['padre', 'del padre'], ['madre', 'de la madre']] as const) {
    const v = vinculoActual(f, rol);
    if (!v) return `Indique quién es ${rol === 'padre' ? 'el padre' : 'la madre'}: el apoderado, otra persona o "No se cuenta con datos".`;
    if (v !== 'otra') continue;
    const p = f[rol] || {};
    if (vacio(p.nombres) || vacio(p.apellido_paterno))
      return `Ingrese nombre y apellido ${etiqueta}, o elija "No se cuenta con datos".`;
    if (vacio(p.telefono) && vacio(p.correo) && vacio(p.domicilio))
      return `Ingrese al menos un dato de contacto ${etiqueta} (teléfono, correo o domicilio).`;
    if (!vacio(p.correo) && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(p.correo).trim()))
      return `El correo ${etiqueta} no tiene un formato válido.`;
  }
  return null;
}

// Payload para el backend: si la casilla está marcada no se envía la persona.
export const fichaEdeParaEnviar = (f: FichaEde) => ({
  ...f,
  padre: f.padre_es === 'otra' && !f.sin_datos_padre ? f.padre : null,
  madre: f.madre_es === 'otra' && !f.sin_datos_madre ? f.madre : null,
});
