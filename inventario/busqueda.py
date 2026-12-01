"""Búsqueda tolerante a errores: un solo motor para todas las pantallas.

Qué perdona (todo a la vez):
- mayúsculas, tildes y signos:    "Batería"  =  "bateria"
- espacios y guiones:             "pova 5"  =  "pova5"  =  "POVA-5"  =  "pova_5"
- palabras a medio escribir:      "pant sam"  encuentra  "Pantalla Samsung"
- el orden de las palabras:       "samsung pantalla"  =  "pantalla samsung"
- faltas de ortografía:           "pantala", "vateria", "sansung", "tekno", "ifone"

Qué NO hace a propósito: los números nunca se aproximan ("a10" no encuentra "a01"),
y las palabras muy cortas (3 letras o menos) deben escribirse bien.

Cómo funciona (para quien mantenga esto):
1. Se leen de la base los textos de cada fila y se normalizan (ver `normalizar`).
2. Se arma un índice palabra -> filas. Cada palabra de la búsqueda se compara contra el
   vocabulario (no contra cada fila), así que aproximar es barato aunque haya miles de filas.
3. Primero se buscan coincidencias "buenas" (exactas, por prefijo o por pedazo de palabra).
   Solo si salen pocas, se agregan las aproximadas (ortografía), que quedan al final.
"""
import re
from functools import lru_cache

from django.db.models import Case, IntegerField, Value, When

_ACENTOS = str.maketrans("áàäâãéèëêíìïîóòöôõúùüûñç", "aaaaaeeeeiiiiooooouuuunc")
_NO_ALFANUM = re.compile(r"[^a-z0-9]+")
_LETRA_NUMERO = re.compile(r"(?<=[a-z])(?=[0-9])|(?<=[0-9])(?=[a-z])")

# Palabras de relleno que se ignoran ("pantalla de samsung" = "pantalla samsung")
_VACIAS = frozenset({"de", "del", "la", "el", "los", "las", "para", "con", "y", "en", "un", "una", "por"})

# Si salen menos coincidencias buenas que esto, se agregan las aproximadas
UMBRAL_APROXIMADAS = 5


# ------------------------------- normalizar -------------------------------
def normalizar(texto):
    """Minúsculas, sin tildes ni signos, y separando letras de números: 'Pova5' -> 'pova 5'."""
    t = str(texto if texto is not None else "").lower().translate(_ACENTOS)
    t = _NO_ALFANUM.sub(" ", t)
    t = _LETRA_NUMERO.sub(" ", t)
    return " ".join(t.split())


def palabras_de(texto):
    return normalizar(texto).split()


@lru_cache(maxsize=60000)
def _analizar(texto):
    """(palabras, texto pegado) de un texto. Se guarda en memoria: los nombres casi no cambian entre una
    tecla y la siguiente, así que normalizar miles de filas solo se paga la primera vez."""
    normal = normalizar(texto)
    return tuple(normal.split()), normal.replace(" ", "")


def _palabras_de_consulta(consulta):
    palabras = palabras_de(consulta)
    utiles = [p for p in palabras if p not in _VACIAS]
    return utiles or palabras


# ------------------------------- ortografía -------------------------------
@lru_cache(maxsize=100000)
def fonetica(palabra):
    """Clave que iguala las confusiones típicas del español: b/v, s/z/c, k/qu/c, g/j, h muda, ll/y."""
    p = palabra.replace("ch", "x").replace("ll", "y").replace("qu", "k")
    p = re.sub(r"g(?=[ei])", "j", p)
    p = re.sub(r"gu(?=[ei])", "g", p)
    p = re.sub(r"c(?=[ei])", "s", p).replace("c", "k")
    p = p.replace("z", "s").replace("v", "b").replace("h", "").replace("y", "i")
    return re.sub(r"(.)\1+", r"\1", p)        # letras repetidas: "pantalla" ~ "pantala"


def distancia(a, b, maximo):
    """Distancia de edición (inserciones, borrados, cambios y letras cambiadas de lugar).

    Devuelve None en cuanto se sabe que supera `maximo`, para no gastar tiempo de más.
    """
    if abs(len(a) - len(b)) > maximo:
        return None
    anterior2, anterior = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        actual = [i] + [0] * len(b)
        menor = i
        for j in range(1, len(b) + 1):
            v = min(anterior[j] + 1, actual[j - 1] + 1, anterior[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, anterior2[j - 2] + 1)
            actual[j] = v
            menor = min(menor, v)
        if menor > maximo:
            return None
        anterior2, anterior = anterior, actual
    return anterior[-1] if anterior[-1] <= maximo else None


def _permitido(largo):
    """Cuántos errores se toleran según el largo de la palabra buscada."""
    if largo <= 3:
        return 0
    return 1 if largo <= 8 else 2


# ------------------------------- comparar una palabra -------------------------------
def _coincidencia(t, w, es_ultima):
    """Coincidencia "buena" de la palabra buscada `t` con la palabra `w`. None si no hay."""
    if t == w:
        return 0
    if t.isdigit():
        # Un número solo se completa si es el último que se está escribiendo ("pova 5" no trae "pova 50")
        return 1 if es_ultima and w.isdigit() and w.startswith(t) else None
    if w.startswith(t) and (len(t) >= 2 or es_ultima):
        return 1
    if len(t) >= 3 and t in w:
        return 2
    return None


def _aproximada(t, w, es_ultima, fon_t):
    """Coincidencia con errores de ortografía. None si no hay."""
    n = len(t)
    if n < 4 or t.isdigit() or w.isdigit():
        return None
    fon_w = fonetica(w)
    if n < 6 and fon_t[:1] != fon_w[:1]:
        return None                              # "pova" no es "nova": en palabras cortas, la 1.ª letra debe coincidir
    candidatas = [(t, w), (fon_t, fon_w)]
    if es_ultima:                                # palabra a medio escribir: se compara con el comienzo de la otra
        candidatas += [(t, w[:n]), (fon_t, fon_w[:len(fon_t)])]
    for a, b in candidatas:
        # Claves cortas (p. ej. "zzzz" -> "s") toleran "un error" contra casi cualquier cosa: no se comparan
        if len(a) >= 4 and b and distancia(a, b, _permitido(len(a))) is not None:
            return 3
    return None


# ------------------------------- motor -------------------------------
def buscar_en_filas(consulta, filas, umbral=UMBRAL_APROXIMADAS):
    """Busca en `filas` ({id: [textos]}) y devuelve (buenas, aproximadas) como conjuntos de id."""
    tokens = _palabras_de_consulta(consulta)
    if not tokens:
        return set(filas), set()

    # Filas con exactamente los mismos textos (p. ej. miles de movimientos del mismo producto) cuentan una vez
    grupos = {}
    for id_, textos in filas.items():
        grupos.setdefault(tuple(textos), []).append(id_)
    claves = list(grupos)

    indice, compacto = {}, {}
    for k, textos in enumerate(claves):
        palabras, pegados = set(), []
        for texto in textos:
            ps, pegado = _analizar(texto)
            palabras.update(ps)
            pegados.append(pegado)
        for w in palabras:
            indice.setdefault(w, set()).add(k)
        compacto[k] = "|".join(pegados)

    def filas_con(token, es_ultima, aproximar):
        encontradas, fon = set(), fonetica(token)
        for w, ids in indice.items():
            if _coincidencia(token, w, es_ultima) is not None or (aproximar and _aproximada(token, w, es_ultima, fon) is not None):
                encontradas |= ids
        return encontradas

    def todas_las_palabras(aproximar):
        resultado = None
        for i, token in enumerate(tokens):
            ids = filas_con(token, i == len(tokens) - 1, aproximar)
            resultado = ids if resultado is None else resultado & ids
            if not resultado:
                return set()
        return resultado

    buenas = todas_las_palabras(aproximar=False)
    # "tecnopova5" (sin espacios) o "pova 5" contra "Pova5": se compara también todo junto
    junto = "".join(tokens)
    if len(junto) >= 3:
        buenas |= {k for k, c in compacto.items() if junto in c}

    def ids(conjunto_de_claves):
        return {id_ for k in conjunto_de_claves for id_ in grupos[claves[k]]}

    buenas_ids = ids(buenas)
    aproximadas_ids = set()
    if len(buenas_ids) < umbral:
        aproximadas_ids = ids(todas_las_palabras(aproximar=True)) - buenas_ids
    return buenas_ids, aproximadas_ids


def buscar(queryset, consulta, campos, ids_extra=()):
    """Filtra `queryset` con la búsqueda tolerante sobre `campos` (pueden ser 'categoria__nombre', etc.).

    Devuelve el queryset anotado con `_aprox` (0 = coincidencia buena, 1 = aproximada): al ordenar,
    pon "_aprox" primero para que las aproximadas queden al final. Sin consulta devuelve todo, con _aprox=0.
    `ids_extra`: ids que cuentan como coincidencia buena aunque su texto no coincida (p. ej. el código R-0012).
    """
    consulta = (consulta or "").strip()
    cero = Value(0, output_field=IntegerField())
    if not palabras_de(consulta) and not ids_extra:
        return queryset.annotate(_aprox=cero)

    filas = {}
    for id_, *textos in queryset.order_by().values_list("pk", *campos):
        filas.setdefault(id_, []).extend("" if t is None else str(t) for t in textos)

    buenas, aproximadas = buscar_en_filas(consulta, filas) if palabras_de(consulta) else (set(), set())
    buenas |= set(ids_extra) & set(filas)
    aproximadas -= buenas

    resultado = queryset.filter(pk__in=buenas | aproximadas)
    if aproximadas:
        return resultado.annotate(_aprox=Case(
            When(pk__in=aproximadas, then=Value(1)), default=Value(0), output_field=IntegerField()))
    return resultado.annotate(_aprox=cero)
