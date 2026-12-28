"""
Hábitos (v3.28): lo que quieres hacer seguido, como lavarte los dientes, desayunar o dormir temprano.

Lógica pura (sin Qt ni SQLite), la misma que movil/publico/comun/habitos.js; tests/casos_interprete.json comprueba
que las dos den lo mismo.

    toca()              ¿ese hábito toca ese día? (días de la semana, y no antes de crearlo)
    racha()             días seguidos cumplidos, con UN comodín por semana: un día malo no borra la racha
    semana()            los 7 círculos L M X J V S D de la semana de 'hoy'
    avisos_pendientes() hábitos con hora que hay que recordar ahora
    interpretar_habito() «lavarme los dientes todos los días a las 6» -> Habito
    editado()           el hábito con sus cambios (v3.29.1), sin que cambiar los días rompa la racha
    se_puede_marcar()   ¿se puede marcar ese día? hoy y hasta una semana atrás (v3.29.1)
    inferir_escena()    qué animación hace la cara al marcarlo (dientes, desayuno, dormir…)

Por qué un comodín: una racha que se pierde por un solo día malo desmotiva y genera ansiedad (se habló al
diseñar la v3.26). El comodín se gasta solo, en el primer día sin marcar de cada semana (lunes a domingo).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta

from nucleo.horario import DIAS_CORTOS, _leer_dias, describir_dias
from nucleo.interprete import normalizar

LETRAS = ["L", "M", "X", "J", "V", "S", "D"]
COMODINES_POR_SEMANA = 1
VENTANA_AVISO = 60              # el aviso de un hábito vale hasta una hora después de su hora
MAXIMO_RACHA = 400              # no mira más atrás que esto
DIAS_ATRAS = 7                  # v3.29.1: hasta cuándo se puede marcar un día que se te pasó
MAXIMO_ANTES = 20               # cambios de días que se recuerdan por hábito

# raíz (sobre el texto normalizado) -> escena de la cara. La primera que aparece gana.
ESCENAS = (
    ("dientes", ("diente", "cepill")),
    ("cara", ("cara", "aseo", "asear", "duch")),
    ("desayuno", ("desayun", "almorz", "comer", "cena")),
    ("dormir", ("dorm", "acost", "acuest")),
    ("agua", ("agua", "tomar agua", "hidrat")),
    ("leer", ("leer", "lectur", "libro")),
    ("ejercicio", ("ejercic", "gimnas", "correr", "entren", "camin", "pesas")),
    ("meditar", ("medit", "respir")),
)
NOMBRE_ESCENA = {"dientes": "se lava los dientes", "cara": "se lava la cara", "desayuno": "desayuna",
                 "dormir": "se va a dormir", "agua": "toma agua", "leer": "lee", "ejercicio": "hace ejercicio",
                 "meditar": "medita", "otro": "festeja"}


@dataclass
class Habito:
    nombre: str
    dias: tuple[int, ...] = tuple(range(7))
    hora: time | None = None
    creado: date = field(default_factory=date.today)
    id: int | None = None
    # v3.29.1: los días que tenía antes de cada cambio: ((hasta qué fecha valieron, días), …), del más viejo al más
    # nuevo. Sin esto, pasar de «lunes a viernes» a «todos los días» llenaría de faltas los fines de semana pasados.
    antes: tuple[tuple[date, tuple[int, ...]], ...] = ()
    en_libres: bool = False                          # v3.29.1: ¿avisar también en tus días libres?

    def dias_en(self, dia: date) -> tuple[int, ...]:
        """Los días de la semana que valían en esa fecha."""
        return next((dias for hasta, dias in self.antes if dia <= hasta), self.dias)

    @property
    def escena(self) -> str:
        return inferir_escena(self.nombre)

    def describir(self) -> str:
        """'Lavarme los dientes · todos los días · 06:00'"""
        partes = [self.nombre, describir_dias(self.dias)]
        if self.hora:
            partes.append(f"{self.hora:%H:%M}")
        return " · ".join(partes)


def inferir_escena(nombre: str) -> str:
    texto = normalizar(nombre)
    for escena, raices in ESCENAS:
        if any(normalizar(r) in texto for r in raices):
            return escena
    return "otro"


def toca(h: Habito, dia: date) -> bool:
    return dia >= h.creado and dia.weekday() in h.dias_en(dia)


def se_puede_marcar(h: Habito, dia: date, hoy: date) -> bool:
    """Hoy o un día reciente que tocaba. No el futuro, ni antes de crear el hábito, ni hace más de una semana."""
    return hoy - timedelta(days=DIAS_ATRAS) <= dia <= hoy and toca(h, dia)


def editado(h: Habito, cambios: dict, hoy: date) -> Habito:
    """
    El hábito con sus cambios: {nombre?, dias?, hora?, en_libres?} (lo que no viene queda igual). Sus marcas no se
    tocan. Si cambian los días, los de antes siguen valiendo hasta ayer: la racha que llevabas no se mueve.
    """
    nuevo = replace(h, nombre=cambios.get("nombre", h.nombre), hora=cambios.get("hora", h.hora),
                    en_libres=cambios.get("en_libres", h.en_libres))
    dias = tuple(sorted(cambios.get("dias", h.dias)))
    if dias == tuple(sorted(h.dias)):
        return nuevo
    antes, ayer = h.antes, hoy - timedelta(days=1)
    if h.creado <= ayer and not (antes and antes[-1][0] >= ayer):       # dos cambios el mismo día: vale el primero
        antes = (*antes, (ayer, tuple(sorted(h.dias))))[-MAXIMO_ANTES:]
    return replace(nuevo, dias=dias, antes=antes)


# ------------------------------------------------------------------ rachas
def racha(h: Habito, hechos: set[date], hoy: date, comodines: int = COMODINES_POR_SEMANA) -> int:
    """
    Días seguidos cumplidos (solo cuentan los días que toca). Hoy, si todavía no lo marcas, no rompe nada: el día
    no terminó. Un día sin marcar por semana se perdona (no suma, no corta); el segundo corta la racha.
    """
    total, usados = 0, {}
    dia = hoy if hoy in hechos or not toca(h, hoy) else hoy - timedelta(days=1)
    for _ in range(MAXIMO_RACHA):
        if dia < h.creado:
            break
        if toca(h, dia):
            if dia in hechos:
                total += 1
            else:
                semana = dia - timedelta(days=dia.weekday())
                if usados.get(semana, 0) >= comodines:
                    break
                usados[semana] = usados.get(semana, 0) + 1
        dia -= timedelta(days=1)
    return total


def describir_racha(n: int) -> str:
    return "sin racha" if n == 0 else f"racha {n} día{'s' if n > 1 else ''}"


def semana(h: Habito, hechos: set[date], hoy: date) -> list[dict]:
    """[{dia, letra, estado}] de lunes a domingo; estado: hecho | hoy | falta | futuro | no_toca."""
    lunes = hoy - timedelta(days=hoy.weekday())
    salida = []
    for i in range(7):
        dia = lunes + timedelta(days=i)
        if dia in hechos:
            estado = "hecho"
        elif not toca(h, dia):
            estado = "no_toca"
        elif dia == hoy:
            estado = "hoy"
        elif dia > hoy:
            estado = "futuro"
        else:
            estado = "falta"
        salida.append({"dia": dia.isoformat(), "letra": LETRAS[i], "estado": estado})
    return salida


def de_hoy(habitos: list[Habito], hechos: dict[int, set[date]], dia: date) -> tuple[int, int]:
    """(cuántos marcaste, cuántos tocaban) ese día: '2 de 3'."""
    tocan = [h for h in habitos if toca(h, dia)]
    return sum(1 for h in tocan if dia in hechos.get(h.id, set())), len(tocan)


# ------------------------------------------------------------------ avisos
def avisos_pendientes(habitos: list[Habito], hechos: dict[int, set[date]], ahora: datetime,
                      avisados: set[str], ventana: int = VENTANA_AVISO, dia_libre: bool = False) -> list[Habito]:
    """
    Hábitos con hora que hay que recordar ahora: les toca hoy, su hora ya llegó (hace menos de 'ventana' minutos),
    no los marcaste y no se avisó todavía (avisados = {'<id>:<AAAA-MM-DD>'}).
    v3.29.1: en un día libre solo suenan los que lo piden (en_libres).
    """
    hoy = ahora.date()
    salida = []
    for h in habitos:
        if dia_libre and not h.en_libres:
            continue
        if not h.hora or not toca(h, hoy) or hoy in hechos.get(h.id, set()) or clave_aviso(h, hoy) in avisados:
            continue
        cuando = datetime.combine(hoy, h.hora)
        if cuando <= ahora < cuando + timedelta(minutes=ventana):
            salida.append(h)
    return salida


def clave_aviso(h: Habito, dia: date) -> str:
    return f"{h.id}:{dia.isoformat()}"


def texto_aviso(h: Habito) -> tuple[str, str]:
    """(título, cuerpo) del recordatorio."""
    preguntas = {"dientes": "¿Ya te lavaste los dientes?", "cara": "¿Ya te lavaste la cara?",
                 "desayuno": "¿Ya desayunaste?", "dormir": "Es hora de alistarte para dormir.",
                 "agua": "¿Tomaste agua?"}
    return h.nombre, preguntas.get(h.escena, f"Toca: {h.nombre.lower()}.")


# ------------------------------------------------------------------ texto
_PATRON_HORA = re.compile(r"\ba las? (\d{1,2})(?::(\d{2}))?(?:\s?(am|pm|a\.m\.|p\.m\.))?(?: de la (manana|tarde|noche))?\b")
_SOBRA = re.compile(r"\s*(?:,\s*)?\b(?:todos los dias|cada dia|diario|(?:los )?fines? de semana|(?:de )?(?:lunes|martes|miercoles|jueves"
                    r"|viernes|sabados?|domingos?)(?:(?: a |, ?| y | e )(?:los )?(?:lunes|martes|miercoles|jueves|viernes"
                    r"|sabados?|domingos?))*|(?:los|cada|el) (?=lunes|martes|miercoles|jueves|viernes|sabado|domingo))\b")


def leer_hora(texto: str) -> tuple[time, tuple[int, int]] | None:
    """'a las 6', 'a las 10:30 pm', 'a las 7 de la noche' -> (hora, tramo)."""
    m = _PATRON_HORA.search(texto)
    if not m:
        return None
    h, minuto = int(m.group(1)), int(m.group(2) or 0)
    ampm, parte = (m.group(3) or "").replace(".", ""), m.group(4)
    if ampm == "pm" and h < 12 or parte in ("tarde", "noche") and h < 12:
        h += 12
    if ampm == "am" and h == 12:
        h = 0
    if h > 23 or minuto > 59:
        return None
    return time(h, minuto), m.span()


def interpretar_habito(texto: str) -> Habito | str:
    """
    'lavarme los dientes todos los días a las 6' -> Habito('Lavarme los dientes', todos, 06:00).
    Sin días = todos los días; sin hora = sin aviso. Devuelve un texto de error si no queda nombre.
    """
    limpio = normalizar(texto)
    dias = _leer_dias(limpio) or tuple(range(7))
    hora = None
    if r := leer_hora(limpio):
        hora, (a, b) = r
        limpio = limpio[:a] + limpio[b:]
    limpio = _SOBRA.sub(" ", limpio)
    original = _nombre_original(texto, limpio)
    if len(original) < 3:
        return "Dime qué hábito: por ejemplo «nuevo hábito: lavarme los dientes a las 6»."
    return Habito(original[:1].upper() + original[1:], tuple(sorted(dias)), hora)


_SIN_AVISO = re.compile(r"\bsin (?:aviso|hora|recordatorio|avisarme)s?\b")


def interpretar_cambio(texto: str, habitos: list[Habito]) -> tuple[Habito, dict] | str:
    """
    v3.29.1. «desayunar a las 6:30», «leer a lunes y miércoles», «tomar agua sin aviso» -> (hábito, cambios).
    Los cambios quedan vacíos si solo nombró el hábito (la app abre el editor). Texto si no sabe cuál es.
    """
    limpio, cambios = normalizar(texto), {}
    if r := leer_hora(limpio):
        cambios["hora"], (a, b) = r
        limpio = limpio[:a] + limpio[b:]
    elif _SIN_AVISO.search(limpio):
        cambios["hora"] = None
        limpio = _SIN_AVISO.sub(" ", limpio)
    if dias := _leer_dias(limpio):
        cambios["dias"] = tuple(sorted(dias))
        limpio = _SOBRA.sub(" ", limpio)
    h = buscar_habito(limpio, habitos)
    return (h, cambios) if h else f"No encontré ese hábito: «{texto.strip()}»."


def _nombre_original(texto: str, limpio: str) -> str:
    """Recupera las tildes del texto original para las palabras que quedaron (normalizar las quita)."""
    palabras = {normalizar(p): p for p in re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+", texto)}
    quedan = [palabras.get(p, p) for p in re.findall(r"[a-z0-9ñ]+", limpio)]
    return " ".join(quedan).strip()


def buscar_habito(texto: str, habitos: list[Habito]) -> Habito | None:
    """
    «ya me lavé los dientes», «ya desayuné», «marca dormir temprano» -> el hábito que nombra.
    Primero por escena (lavé los dientes -> 'dientes'), después por palabras del nombre (4 letras o más).
    """
    escena = inferir_escena(texto)
    if escena != "otro":
        por_escena = [h for h in habitos if h.escena == escena]
        if len(por_escena) == 1:
            return por_escena[0]
    palabras = {p[:5] for p in normalizar(texto).split() if len(p) >= 4}
    mejores = sorted(((sum(1 for p in palabras if p in normalizar(h.nombre)), h) for h in habitos),
                     key=lambda x: -x[0])
    if mejores and mejores[0][0] > 0 and (len(mejores) == 1 or mejores[0][0] > mejores[1][0]):
        return mejores[0][1]
    return None


__all__ = ["Habito", "LETRAS", "DIAS_CORTOS", "avisos_pendientes", "buscar_habito", "clave_aviso", "de_hoy",
           "describir_racha", "editado", "inferir_escena", "interpretar_cambio", "interpretar_habito", "leer_hora",
           "racha", "se_puede_marcar", "semana", "texto_aviso", "toca"]
