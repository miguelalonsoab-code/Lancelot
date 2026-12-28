"""
Citas y sorpresas (v3.29.3): cuándo pueden salir, y qué se anota cuando eliges un plan. Lógica pura, la misma que
movil/publico/comun/citas.js. Los planes los propone la IA del servidor (movil/src/citas.js).

Lo que se guarda (ajuste 'citas', que sube al celular en el contexto):
    {"prefs": {con, gustos: [], zonas: [], ya: [], minimo, maximo},
     "lista": [{titulo, inicio: 'AAAA-MM-DD HH:MM', pasos: ['16:00 …'], costo, antes: [], sorpresa}]}
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta

from nucleo.interprete import MARCA_PRIVADA, normalizar

DESDE, HASTA = time(11), time(22, 30)       # una cita no empieza a las 6 de la mañana
TARDE = time(16)                            # la hora que se sugiere si el hueco lo permite
MINIMO = 180                                # minutos que hacen falta
COLA = 90                                   # el último paso del plan dura más o menos esto
MAXIMO_MOMENTOS = 8
MAXIMO_LISTA = 20
_FORMATO = "%Y-%m-%d %H:%M"


def _lista(valor) -> list[str]:
    """'museos, comer rico; caminar' -> ['museos', 'comer rico', 'caminar'] (sin repetir, hasta 12)"""
    partes = re.split(r"[,;\n]", valor) if isinstance(valor, str) else [str(x) for x in valor or []]
    salida, vistas = [], set()
    for p in (re.sub(r"\s+", " ", x).strip(" .")[:40] for x in partes):
        if p and normalizar(p) not in vistas:
            vistas.add(normalizar(p))
            salida.append(p)
    return salida[:12]


def _soles(valor) -> int | None:
    m = re.search(r"\d+", str(valor)) if valor is not None else None
    return min(int(m.group()), 5000) if m else None


def limpiar_prefs(d: dict | None) -> dict:
    d = d or {}
    minimo, maximo = _soles(d.get("minimo")), _soles(d.get("maximo"))
    if minimo is not None and maximo is not None and minimo > maximo:
        minimo, maximo = maximo, minimo
    return {"con": re.sub(r"\s+", " ", str(d.get("con") or "")).strip()[:40], "gustos": _lista(d.get("gustos")),
            "zonas": _lista(d.get("zonas")), "ya": _lista(d.get("ya")), "minimo": minimo, "maximo": maximo}


def describir_presupuesto(prefs: dict) -> str:
    a, b = prefs["minimo"], prefs["maximo"]
    if a is not None and b is not None:
        return f"S/ {a}–{b}"
    return f"hasta S/ {b}" if b is not None else f"desde S/ {a}" if a is not None else ""


def momentos(libres: list[tuple[datetime, datetime]]) -> list[dict]:
    """
    De tus horas libres, los ratos en que cabe una cita: entre las 11:00 y las 22:30, con 3 horas al menos.
    [{desde, hasta, inicio}] (inicio = la hora que se sugiere: las 16:00 si se puede).
    """
    salida = []
    for ini, fin in libres:
        a, b = max(ini, datetime.combine(ini.date(), DESDE)), min(fin, datetime.combine(ini.date(), HASTA))
        a += timedelta(minutes=-a.minute % 15)
        if b - a < timedelta(minutes=MINIMO):
            continue
        tarde = datetime.combine(ini.date(), TARDE)
        inicio = tarde if a <= tarde and b - tarde >= timedelta(minutes=MINIMO) else a
        salida.append({"desde": a.strftime(_FORMATO), "hasta": b.strftime(_FORMATO), "inicio": inicio.strftime(_FORMATO)})
    return salida[:MAXIMO_MOMENTOS]


def cuando_preparar(inicio: datetime, ahora: datetime) -> datetime:
    """Reservar o comprar entradas: 3 días antes a las 19:00; si ya pasó, dentro de una hora (de noche, mañana a las 9)."""
    f = datetime.combine(inicio.date() - timedelta(days=3), time(19))
    if f <= ahora:
        f = (ahora + timedelta(minutes=60)).replace(second=0, microsecond=0)
        f += timedelta(minutes=-f.minute % 15)
        if f.hour >= 22 or f.hour < 7:
            f = datetime.combine(f.date() + timedelta(days=1 if f.hour >= 22 else 0), time(9))
    return f if f < inicio else max(ahora + timedelta(minutes=5), inicio - timedelta(minutes=60)).replace(second=0, microsecond=0)


def horas_de_inicio(momento: dict) -> list[str]:
    """Las horas a las que puede empezar en ese rato, dejando 3 horas: ['11:15', '12:00', … '19:00']"""
    a, b = (datetime.strptime(momento[x], _FORMATO) for x in ("desde", "hasta"))
    salida, f = [a], a.replace(minute=0) + timedelta(hours=1)
    while b - f >= timedelta(minutes=MINIMO):
        salida.append(f)
        f += timedelta(hours=1)
    return [x.strftime("%H:%M") for x in salida]


def motivo(fechas: list[dict], con: str, dia: str) -> str:
    """'cumpleaños' o 'aniversario' si cae a 3 días o menos de la cita (fechas: nucleo.importantes.lista_fechas())."""
    for f in fechas:
        suya = normalizar(f["persona"] or "") == normalizar(con)
        cerca = abs((datetime.fromisoformat(f["fecha"]) - datetime.fromisoformat(dia)).days) <= 3
        if cerca and con and f["clase"] in ("cumple", "aniversario") and (suya or f["clase"] == "aniversario" and not f["persona"]):
            return "cumpleaños" if f["clase"] == "cumple" else "aniversario"
    return ""


# [gustos que calzan, título, [(minutos desde el inicio, qué)], qué % del presupuesto, antes]
_BASE = [
    (r"muse|arte|histori|cultur", "Museo y café", [(0, "Un museo o galería en {zona}"), (120, "Café y postre cerca")], 20, ["Revisar el horario del museo"]),
    (r"restaurant|comer|comida|cena|cevich", "Cena en un lugar nuevo", [(0, "Caminata corta por {zona}"), (90, "Cena en un restaurante que no conozcan")], 80, ["Reservar mesa"]),
    (r"activid|taller|juego|deporte|bail", "Algo para hacer juntos", [(0, "Un taller para dos (cerámica, cocina o pintura) o una sala de escape"), (150, "Algo rico para comer cerca")], 90, ["Reservar el taller"]),
    (r"parque|pase|camin|naturale|playa|malec", "Paseo y picnic", [(0, "Picnic en un parque de {zona}"), (120, "Un helado y una caminata")], 10, ["Comprar cosas para el picnic"]),
    (r"cine|peli|teatro|music|concierto", "Función y cena", [(0, "Cine o teatro en {zona}"), (150, "Cena corta para conversar de la función")], 50, ["Comprar las entradas"]),
]


def planes_de_base(prefs: dict, inicio: datetime, hasta: datetime) -> list[dict]:
    """Tres planes sin IA (sin internet, o si no respondió): primero los que calzan con sus gustos."""
    gustos, zonas = normalizar(" ".join(prefs["gustos"])), prefs["zonas"] or ["su zona"]
    a = prefs["minimo"] or 0
    b = prefs["maximo"] if prefs["maximo"] is not None else max(a, 200)
    orden = sorted(_BASE, key=lambda x: not re.search(x[0], gustos))[:3]
    return [{"titulo": titulo, "costo": min(b, (a * 100 + (b - a) * parte + 500) // 1000 * 10), "antes": list(antes),
             "pasos": [f"{f:%H:%M} {que.replace('{zona}', zonas[i % len(zonas)])}"
                       for f, que in ((inicio + timedelta(minutes=m), q) for m, q in pasos) if f < hasta]}
            for i, (_, titulo, pasos, parte, antes) in enumerate(orden)]


def titulos_de(cita: dict) -> list[str]:
    """Los títulos de lo que se anotó con esa cita: primero el evento y después los preparativos."""
    marca, (_, mes, dia) = MARCA_PRIVADA if cita.get("sorpresa") else "", cita["inicio"][:10].split("-")
    return [f"{marca}Cita: {cita['titulo']}", *(f"{marca}{t} (cita del {dia}/{mes})" for t in cita.get("antes", []))]


def cita_de(plan: dict, dia: str, sorpresa: bool) -> dict:
    """Lo que se guarda al elegir un plan: empieza a la hora de su primer paso."""
    return {"titulo": plan["titulo"], "inicio": f"{dia} {plan['pasos'][0][:5]}", "pasos": plan["pasos"], "costo": plan["costo"],
            "antes": plan["antes"], "sorpresa": bool(sorpresa)}


def tareas_de(cita: dict, ahora: datetime) -> list[dict]:
    """Lo que se anota: el evento (hasta 1 h 30 después del último paso) y lo que hay que dejar listo antes."""
    inicio = datetime.strptime(cita["inicio"], _FORMATO)
    ultimo = datetime.strptime(f"{cita['inicio'][:10]} {max(p[:5] for p in cita['pasos'])}", _FORMATO)
    antes = cuando_preparar(inicio, ahora).strftime(_FORMATO)
    evento, *previas = titulos_de(cita)
    return [{"titulo": evento, "fecha": cita["inicio"], "tipo": "evento", "anticipacion": "1",
             "duracion": int((ultimo - inicio).total_seconds() // 60) + COLA},
            *({"titulo": t, "fecha": antes, "tipo": "tarea", "duracion": None, "anticipacion": None} for t in previas)]


def aplicar_citas(estado: dict | None, c: dict) -> dict:
    """Un cambio {op: 'prefs', prefs} | {op: 'agregar', cita} | {op: 'quitar', inicio}. Devuelve el estado nuevo."""
    e = {"prefs": limpiar_prefs((estado or {}).get("prefs")), "lista": list((estado or {}).get("lista", []))}
    if c["op"] == "prefs":
        e["prefs"] = limpiar_prefs(c["prefs"])
    elif c["op"] == "quitar":
        e["lista"] = [x for x in e["lista"] if x["inicio"] != c["inicio"]]
    elif c["op"] == "agregar":
        otras = [x for x in e["lista"] if x["inicio"] != c["cita"]["inicio"]]
        e["lista"] = sorted([*otras, c["cita"]], key=lambda x: x["inicio"])[-MAXIMO_LISTA:]
    return e


def ya_hicieron(estado: dict) -> list[str]:
    """Para que la IA no repita: lo que anotaste a mano y las citas que ya planeaste."""
    return _lista([*estado["prefs"]["ya"], *(x["titulo"] for x in reversed(estado["lista"]))])
