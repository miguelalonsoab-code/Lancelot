"""
Fechas importantes (v3.29.2): cumpleaños y aniversarios, con sus personas y tus ideas de regalo.

La fecha en sí es un evento anual de siempre («Cumpleaños de mamá», cada 5 de marzo): por eso ya se sincroniza, sale
en el calendario y avisa solo. Aquí se le suma lo que un evento no sabe: de quién es, cuántos años cumple y qué ideas
de regalo juntaste durante el año. Lógica pura, la misma que movil/publico/comun/importantes.js.

Una persona es un dict (igual en el celular):
    {"nombre": "Lucía", "ideas": [{"texto": "Cámara instantánea", "dada": None}], "anios": {"cumple": 2001}}
    dada = el año en que se la regalaste (para no repetir), o None.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime

from nucleo.interprete import normalizar

CLASES = {"cumple": "Cumpleaños", "aniversario": "Aniversario", "otra": "Otra fecha"}
DIAS_CERCA = 30                 # desde cuándo sale en Hoy
MAXIMO_IDEAS = 30               # por persona
MAXIMO_PERSONAS = 60

_PATRON = re.compile(r"\b(cumplea[ñn]os|cumple|aniversario)\b(?:\s+(?:de|del|con)\b)?\s*(.*)$", re.I)
_MIO = re.compile(r"^(?:mi|mis|la|el|nuestro|nuestra)\s+", re.I)


def clase_de(titulo: str) -> str:
    """'cumple' | 'aniversario' | 'otra'"""
    m = _PATRON.search(titulo)
    return "otra" if not m else "aniversario" if m.group(1).lower() == "aniversario" else "cumple"


def limpiar_persona(texto: str) -> str:
    """'mi mamá ' -> 'Mamá'"""
    t = _MIO.sub("", re.sub(r"\s+", " ", texto).strip(" .,:;"))[:40]
    return t[:1].upper() + t[1:]


def persona_de(titulo: str) -> str:
    """'Cumpleaños de mi mamá' -> 'Mamá'; 'Aniversario' -> '' (no dice con quién)."""
    m = _PATRON.search(titulo)
    return limpiar_persona(m.group(2)) if m else ""


def titulo_de(clase: str, nombre: str) -> str:
    """('cumple', 'Lucía') -> 'Cumpleaños de Lucía'"""
    nombre = limpiar_persona(nombre)
    if clase == "cumple":
        return f"Cumpleaños de {nombre}"
    if clase == "aniversario":
        return f"Aniversario con {nombre}" if nombre else "Aniversario"
    return nombre


def proxima_fecha(dia: int, mes: int, hoy: date) -> date | None:
    """El próximo día/mes (hoy cuenta). Un 29 de febrero cae el 28 si el año no es bisiesto. None si no existe (31/4)."""
    if not 1 <= mes <= 12 or not 1 <= dia <= calendar.monthrange(2000, mes)[1]:
        return None
    for anio in (hoy.year, hoy.year + 1):
        f = date(anio, mes, min(dia, calendar.monthrange(anio, mes)[1]))
        if f >= hoy:
            return f
    return None


def buscar_persona(nombre: str, personas: list[dict]) -> dict | None:
    """La persona con ese nombre exacto (sin mirar tildes ni «mi»). «Tía Carmen» no es «Tía Rosa»."""
    t = normalizar(limpiar_persona(nombre))
    return next((p for p in personas if t and normalizar(p["nombre"]) == t), None)


def resolver_nombre(texto: str, nombres: list[str]) -> str:
    """
    A quién te refieres: «rosa» -> «Tía Rosa» si es la única Rosa que conoce. Si no calza con nadie (o con varios),
    el nombre tal como lo dijiste.
    """
    dicho = limpiar_persona(texto)
    palabras = set(normalizar(dicho).split())
    exactos = [n for n in nombres if normalizar(n) == normalizar(dicho)]
    calzan = exactos or [n for n in dict.fromkeys(nombres) if palabras and palabras <= set(normalizar(n).split())]
    return calzan[0] if exactos or len(calzan) == 1 else dicho


def aplicar_cambio(personas: list[dict], c: dict) -> list[dict]:
    """
    Un cambio sobre las personas; devuelve la lista nueva (la de antes no se toca). c = {nombre, op, …}:
        idea   {texto}           anota una idea de regalo (repetida: nada)
        quitar {texto}           la borra
        dada   {texto, anio}     se la regalaste ese año (None = todavía no)
        anio   {clase, anio}     año de nacimiento, o en que empezó el aniversario (None = no lo sé)
    Si la persona no existía, se agrega. Una persona que queda vacía desaparece.
    """
    nombre = limpiar_persona(c["nombre"])
    igual = lambda a, b: normalizar(a) == normalizar(b)                                          # noqa: E731
    vieja = next((p for p in personas if igual(p["nombre"], nombre)), None)
    p = {"nombre": (vieja or {}).get("nombre", nombre), "ideas": [dict(i) for i in (vieja or {}).get("ideas", [])],
         "anios": dict((vieja or {}).get("anios", {}))}
    op, texto = c["op"], re.sub(r"\s+", " ", c.get("texto") or "").strip()[:120]
    if op == "idea" and texto and len(p["ideas"]) < MAXIMO_IDEAS and not any(igual(i["texto"], texto) for i in p["ideas"]):
        p["ideas"].append({"texto": texto[:1].upper() + texto[1:], "dada": None})
    elif op == "quitar":
        p["ideas"] = [i for i in p["ideas"] if not igual(i["texto"], texto)]
    elif op == "dada":
        for i in p["ideas"]:
            if igual(i["texto"], texto):
                i["dada"] = c.get("anio")
    elif op == "anio":
        p["anios"].pop(c["clase"], None)
        if c.get("anio"):
            p["anios"][c["clase"]] = c["anio"]
    otras = [x for x in personas if x is not vieja]
    if not nombre or not (p["ideas"] or p["anios"]) or (vieja is None and len(personas) >= MAXIMO_PERSONAS):
        return otras
    return [p if x is vieja else x for x in personas] if vieja else [*personas, p]


def ideas_pendientes(persona: dict | None) -> list[str]:
    """Las que todavía no le regalaste."""
    return [i["texto"] for i in (persona or {}).get("ideas", []) if not i.get("dada")]


def cumple_numero(clase: str, persona: dict | None, fecha: date) -> int | None:
    """Cuántos años cumple (o cumplen) en esa fecha, si anotaste el año."""
    anio = (persona or {}).get("anios", {}).get(clase)
    return fecha.year - anio if anio and fecha.year > anio else None


def describir_numero(clase: str, n: int | None) -> str:
    if n is None:
        return ""
    return f"cumple {n}" if clase == "cumple" else f"{n} año{'s' if n != 1 else ''}"


def describir_dias(dias: int) -> str:
    return "hoy" if dias <= 0 else "mañana" if dias == 1 else f"en {dias} días"


def lista_fechas(eventos: list[tuple], personas: list[dict], hoy: date) -> list[dict]:
    """
    Los eventos anuales [(id, título, fecha)], del más cercano al más lejano, con su persona:
    [{id, titulo, clase, persona, fecha: 'AAAA-MM-DD', dias, numero, ideas}] (ideas = cuántas te quedan).
    """
    salida = []
    for id_, titulo, fecha in eventos:
        dia = fecha.date() if isinstance(fecha, datetime) else fecha
        clase, nombre = clase_de(titulo), persona_de(titulo)
        p = buscar_persona(nombre, personas)
        salida.append({"id": id_, "titulo": titulo, "clase": clase, "persona": p["nombre"] if p else nombre,
                       "fecha": dia.isoformat(), "dias": (dia - hoy).days, "numero": cumple_numero(clase, p, dia),
                       "ideas": len(ideas_pendientes(p))})
    return sorted(salida, key=lambda f: (f["dias"], normalizar(f["titulo"])))


def detalle_aviso(titulo: str, personas: list[dict], fecha: date, dias: int) -> str:
    """
    Lo que se suma al aviso anticipado. Dice CUÁNTAS ideas tienes, nunca cuáles: el aviso puede salir con esa persona
    al lado. '' si es otra clase de evento.
    """
    clase, nombre = clase_de(titulo), persona_de(titulo)
    if clase == "otra" or not nombre:
        return ""
    p = buscar_persona(nombre, personas)
    n, numero = len(ideas_pendientes(p)), describir_numero(clase, cumple_numero(clase, p, fecha))
    partes = [numero[:1].upper() + numero[1:] + "."] if numero else []
    if n:
        partes.append(f"Tienes {n} idea{'s' if n > 1 else ''} de regalo anotada{'s' if n > 1 else ''}.")
    elif dias > 1:
        partes.append("Todavía no anotaste ideas de regalo.")
    return " ".join(partes)


def buscar_fecha(texto: str, fechas: list[dict]) -> dict | None:
    """«cumpleaños de mamá», «cumple de Lucía», «aniversario» -> la fecha más cercana que calza."""
    clase, palabras = clase_de(texto), set(normalizar(persona_de(texto)).split())
    return next((f for f in fechas if f["clase"] == clase and palabras <= set(normalizar(f["persona"]).split())), None)
