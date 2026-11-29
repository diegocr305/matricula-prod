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
  sin_datos_padre: boolean; padre: PersonaFamiliar;
  sin_datos_madre: boolean; madre: PersonaFamiliar;
  nivel_educacional_apoderado?: string | null; nivel_educacional_suplente?: string | null;
}

export const fichaEdeDesdeApi = (f: any): FichaEde => ({
  ...(f || {}),
  sin_datos_padre: !!f?.sin_datos_padre, padre: f?.padre || {},
  sin_datos_madre: !!f?.sin_datos_madre, madre: f?.madre || {},
});

const vacio = (v?: string | null) => !v || !String(v).trim();

// Misma regla que backend/services/ficha_ede_service.py::validar
export function validarFichaEde(f: FichaEde): string | null {
  for (const [rol, etiqueta] of [['padre', 'del padre'], ['madre', 'de la madre']] as const) {
    if (f[`sin_datos_${rol}`]) continue;
    const p = f[rol] || {};
    if (vacio(p.nombres) || vacio(p.apellido_paterno))
      return `Ingrese nombre y apellido ${etiqueta}, o marque "No se cuenta con datos ${etiqueta}".`;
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
  padre: f.sin_datos_padre ? null : f.padre,
  madre: f.sin_datos_madre ? null : f.madre,
});
