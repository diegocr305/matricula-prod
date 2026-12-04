"""
Catálogo de comunas del territorio (Región de Valparaíso) para el selector de domicilio.

ESPEJO en el frontend: frontend-matriculas/src/config/comunas.ts (mismas comunas, mismo orden).
El servidor NO rechaza ninguna comuna: «Otra comuna» y los valores históricos se aceptan
tal cual (solo se exige que no vengan vacías donde ya se exigía). Nunca se infiere una
comuna por omisión.
"""
import unicodedata

COMUNAS_PRIORITARIAS = (
    "Valparaíso",
    "Viña del Mar",
    "Concón",
    "Quilpué",
    "Villa Alemana",
    "Casablanca",
    "Juan Fernández",
    "Quintero",
)

COMUNAS_REGION = (
    "Algarrobo", "Cabildo", "Calle Larga", "Cartagena", "Catemu", "El Quisco", "El Tabo",
    "Hijuelas", "Isla de Pascua", "La Calera", "La Cruz", "La Ligua", "Limache", "Llaillay",
    "Los Andes", "Nogales", "Olmué", "Panquehue", "Papudo", "Petorca", "Puchuncaví", "Putaendo",
    "Quillota", "Rinconada", "San Antonio", "San Esteban", "San Felipe", "Santa María",
    "Santo Domingo", "Zapallar",
)

COMUNAS = COMUNAS_PRIORITARIAS + COMUNAS_REGION


def _clave(valor) -> str:
    s = unicodedata.normalize("NFD", str(valor or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.lower().split())


_CLAVES = frozenset(_clave(c) for c in COMUNAS)


def es_comuna_del_catalogo(valor) -> bool:
    """True si la comuna está en el catálogo (sin distinguir tildes ni mayúsculas)."""
    return _clave(valor) in _CLAVES
