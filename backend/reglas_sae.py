"""Reglas puras de la lista SAE (Sistema de Admision Escolar). Sin BD ni red (steering 27, plan sae-admision).
Normalizacion de estado y RUN, lectura del grado, nombre sugerido y mensajes."""
import re
import unicodedata
import reglas_nivel_edad as rne
import reglas_declaracion_admision as rda

from services.utils import calcular_dv, es_ipe, es_ipe_libre, normalizar_rut, validar_rut

ESTADO_CONTINUA = "continua"
ESTADO_NUEVO = "nuevo"
ESTADO_SE_VA = "se_va"
ESTADO_DESCONOCIDO = "desconocido"
ESTADOS_SAE = (ESTADO_CONTINUA, ESTADO_NUEVO, ESTADO_SE_VA, ESTADO_DESCONOCIDO)

MOTIVO_MIN = 10
MOTIVO_MAX = 500

MSG_LISTA_NO_CARGADA = "La lista de resultados SAE de este colegio aun no se ha cargado."
MSG_SE_VA = ("El sistema de admision indica que este estudiante no continua en este establecimiento "
             "(asignado a otro colegio). No corresponde matricularlo aqui.")
MSG_NO_POSTULO = ("Este estudiante no figura en la lista de resultados del sistema de admision para este "
                  "establecimiento. No corresponde matricularlo aqui.")
MSG_DESCONOCIDO = "Estado SAE no reconocido: {estado}. Debe revisarse antes de matricular."


def _sin_tildes(texto) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def normalizar_texto(texto) -> str:
    """Sin tildes, minusculas y espacios colapsados."""
    return re.sub(r"\s+", " ", _sin_tildes(texto).lower()).strip()


def normalizar_estado_sae(texto) -> str:
    """continua | nuevo | se_va | desconocido (decision 1). 'se va' gana sobre las demas por seguridad."""
    t = normalizar_texto(texto)
    if "se va" in t:
        return ESTADO_SE_VA
    if "nuevo" in t:
        return ESTADO_NUEVO
    if "continua" in t:
        return ESTADO_CONTINUA
    return ESTADO_DESCONOCIDO


def normalizar_run(valor):
    """RUN normalizado ('12345678-9') o None si no es un RUN/IPE valido.
    El SAE a veces trae 'RUN\\n(IPE-DV)': se usa el RUN (primer valor). Un IPE con guion y DV ('100587549-4')
    se guarda como el sistema guarda los IPE: solo digitos, sin DV."""
    partes = re.split(r"[\s(]+", str(valor or "").strip())
    primero = partes[0] if partes else ""
    if not primero:
        return None
    if validar_rut(primero):
        limpio = re.sub(r"[.\s]", "", primero)
        if "-" in limpio:
            cuerpo = limpio.rpartition("-")[0]
            if es_ipe_libre(cuerpo):  # IPE con guion (100... o los nuevos 200...): se guarda sin DV, como siempre
                return cuerpo
            return normalizar_rut(primero)
        return limpio if es_ipe(limpio) else normalizar_rut(primero)
    m = re.match(r"^(100\d{6,})-?([0-9kK])$", primero.replace(".", ""))
    if m and calcular_dv(m.group(1)) == m.group(2).upper():
        return m.group(1)
    return None


def parsear_grado(texto):
    """'7° básico - mañana tarde - no definido' -> (7, 'mañana tarde', texto original).
    El grado es el numero del curso dentro de su nivel (7, 8 basica; 1 a 4 media). None si no se lee."""
    original = str(texto or "").strip()
    partes = [p.strip() for p in original.split(" - ")]
    m = re.match(r"^\s*(\d{1,2})\s*[°ºo]?", partes[0]) if partes and partes[0] else None
    grado = int(m.group(1)) if m else None
    jornada = partes[1] if len(partes) > 1 and partes[1] else None
    return grado, jornada, original


def dividir_nombre_sugerido(nombre_completo) -> dict:
    """El SAE entrega 'NOMBRES APELLIDO_P APELLIDO_M' en una cadena (decision 8). Con 3 o mas palabras los dos
    ultimos son apellidos; con 2, nombre y apellido paterno; con 1, solo nombres. Es una sugerencia editable."""
    tokens = str(nombre_completo or "").split()
    if len(tokens) >= 3:
        return {"nombres": " ".join(tokens[:-2]), "apellido_paterno": tokens[-2], "apellido_materno": tokens[-1]}
    if len(tokens) == 2:
        return {"nombres": tokens[0], "apellido_paterno": tokens[1], "apellido_materno": ""}
    return {"nombres": " ".join(tokens), "apellido_paterno": "", "apellido_materno": ""}


MSG_NO_FIGURA_DEL_COLEGIO = ("Este estudiante pertenece al establecimiento pero no figura en la lista de resultados SAE cargada. "
                             "Puede matricularse; revise la lista.")
MSG_GRADO_DISTINTO = "El curso elegido no coincide con el que indica la lista SAE ({sae}). Verifique antes de continuar."
MSG_CONTINUA_SIN_PRE = "Figura como continúa en la lista SAE pero no tiene pre-matrícula del año. Puede matricularse."
MSG_EXCEPCION = "Excepción SAE autorizada por la Dirección. Bloqueo original: {bloqueo}"
ACCION_PERMITIR = "permitir"
ACCION_ADVERTIR = "advertir"
ACCION_BLOQUEAR = "bloquear"
# Permite matricular solo con la declaracion de admision del colegio (etapa «Anotate en la lista», steering 27).
ACCION_DECLARAR = "declarar"
MSG_SAE_CERRADO = ("El período del Sistema de Admisión Escolar terminó. Desde ahora los ingresos nuevos son por "
                   "«Anótate en la lista»: matricule solo si el/la estudiante figura en la lista final del establecimiento "
                   "(o si su matrícula ya estaba registrada en papel antes del cierre) y declárelo.")


def evaluar(estado_sae, es_del_colegio, lista_cargada, grado_sae=None, grado_elegido=None, tiene_excepcion=False,
            tiene_prematricula=None, estado_original=None, tipo_sae=None, grado_sae_num=None, tipo_elegido=None,
            validar_nivel=False, anotate_activo=False, sae_cerrado=False) -> dict:
    """Decision de las reglas SAE (plan sae-admision, decisiones 1 a 4). Pura.
    estado_sae: continua|nuevo|se_va|desconocido, o None si el alumno no figura en la lista.
    tiene_prematricula: None = no aplica; False con 'continua' agrega un aviso (no bloquea).
    Devuelve {accion: permitir|advertir|bloquear, codigo, mensaje, avisos[], bloqueo_original?}."""
    def res(accion, codigo, mensaje="", avisos=None, **extra):
        return {"accion": accion, "codigo": codigo, "mensaje": mensaje, "avisos": list(avisos or []), **extra}

    if not lista_cargada:
        return res(ACCION_PERMITIR, "lista_no_cargada", "", [MSG_LISTA_NO_CARGADA])
    if sae_cerrado and rda.tipo_regular(tipo_elegido) and not tiene_excepcion:
        # Cierre del SAE: la continuidad del colegio sigue igual; todo ingreso nuevo (y el 'se va' que se queda) es por
        # «Anótate en la lista» con la declaracion del colegio. La asignacion SAE ya no habilita por si sola.
        if estado_sae == ESTADO_SE_VA or (not es_del_colegio and estado_sae != ESTADO_CONTINUA):
            return res(ACCION_DECLARAR, "sae_cerrado", MSG_SAE_CERRADO, [MSG_SAE_CERRADO],
                       bloqueo_original=estado_sae or "no_postulo")
    if estado_sae is None:
        if es_del_colegio:
            return res(ACCION_ADVERTIR, "no_figura_del_colegio", MSG_NO_FIGURA_DEL_COLEGIO, [MSG_NO_FIGURA_DEL_COLEGIO])
        if anotate_activo and rda.tipo_regular(tipo_elegido):
            # Etapa «Anotate en la lista»: no figurar en el SAE no bloquea; el colegio declara que lo verifico en su
            # propia lista (testigo de fe). Reemplaza al bloqueo y a la excepcion del Director/a para este caso.
            return res(ACCION_DECLARAR, "no_postulo", rda.MSG_AVISO_NO_FIGURA, [rda.MSG_AVISO_NO_FIGURA],
                       bloqueo_original="no_postulo")
        bloqueo = (MSG_NO_POSTULO, "no_postulo")
    elif estado_sae == ESTADO_SE_VA:
        bloqueo = (MSG_SE_VA, "se_va")
    elif estado_sae not in (ESTADO_NUEVO, ESTADO_CONTINUA):
        bloqueo = (MSG_DESCONOCIDO.format(estado=estado_original or "sin dato"), "desconocido")
    elif validar_nivel and rne.niveles_distintos(tipo_sae, tipo_elegido):
        # Solo matricula nueva: el nivel elegido no es el que asigno el SAE (media HC y TP son el mismo nivel).
        bloqueo = (rne.mensaje_nivel_distinto(rne.nivel_de_tipo(tipo_sae), grado_sae_num, rne.nivel_de_tipo(tipo_elegido)),
                   "nivel_distinto")
    else:
        bloqueo = None
    if bloqueo:
        if tiene_excepcion:
            msg = MSG_EXCEPCION.format(bloqueo=bloqueo[0])
            return res(ACCION_PERMITIR, "excepcion_autorizada", msg, [msg], bloqueo_original=bloqueo[1])
        return res(ACCION_BLOQUEAR, bloqueo[1], bloqueo[0], [bloqueo[0]])
    avisos = []
    codigo = "ok"
    if grado_sae is not None and grado_elegido is not None and grado_sae != grado_elegido:
        codigo = "grado_distinto"
        avisos.append(MSG_GRADO_DISTINTO.format(sae=grado_sae if not isinstance(grado_sae, tuple) else grado_sae[-1]))
    if estado_sae == ESTADO_CONTINUA and tiene_prematricula is False:
        codigo = codigo if codigo != "ok" else "continua_sin_prematricula"
        avisos.append(MSG_CONTINUA_SIN_PRE)
    return res(ACCION_ADVERTIR if avisos else ACCION_PERMITIR, codigo, avisos[0] if avisos else "", avisos)
