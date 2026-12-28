"""
Escenarios de horario, días libres y sugerencias (v3.19) para el contrato Python ↔ JavaScript.

tests/generar_casos.py los calcula con la lógica de Python (la referencia) y los guarda en
tests/casos_interprete.json, clave "horario". movil/pruebas/horario.test.mjs comprueba que
movil/publico/comun/horario.js y recomendador.js dan exactamente lo mismo.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from nucleo.contexto import actividad_de_dict, bloque_de_dict, excepcion_de_dict
from nucleo.horario import (choque, describir_dias, describir_libre, duracion_minutos, hablar_duracion, huecos,
                            interpretar_excepcion)
from nucleo.horario import ICONO_CATEGORIA, Bloque, inferir_categoria, interpretar_bloque, pausas
from nucleo.saludo import aviso_despertar
from nucleo.perfil import interpretar_actividad, leer_hora
from nucleo.recomendador import describir_plan, recomendar

F = "%Y-%m-%d %H:%M"
TRABAJO = {"dias": [0, 1, 2, 3, 4], "inicio": "08:30", "fin": "17:30", "titulo": "Trabajo en Sanna", "traslado": 45}
CLASES = {"dias": [1, 3], "inicio": "19:00", "fin": "22:00", "titulo": "Clase de redes", "traslado": 0}
SABADOS = {"dias": [5], "inicio": "08:00", "fin": "12:00", "titulo": "Inglés", "traslado": 15}
GIM = {"id": 1, "nombre": "Gimnasio", "minutos": 60, "veces_semana": 3, "momento": "tarde"}
LEER = {"id": 2, "nombre": "Leer", "minutos": 30, "veces_semana": None, "momento": "noche"}
CORRER = {"id": 3, "nombre": "Correr", "minutos": 40, "veces_semana": 2, "momento": "manana"}
YOGA = {"id": 4, "nombre": "Yoga", "minutos": 45, "veces_semana": 7, "momento": None}

EXCEPCIONES = [
    ("2026-10-21", "el 1 de noviembre no trabajo"), ("2026-10-21", "Vacaciones del 20 al 30 de diciembre"),
    ("2026-10-21", "mañana no tengo clases"), ("2026-10-21", "el viernes es feriado"),
    ("2026-10-21", "el 15 tengo libre"), ("2026-10-21", "del 28 de diciembre al 3 de enero son mis vacaciones"),
    ("2026-10-21", "no voy al gimnasio el lunes"), ("2026-10-21", "El lunes 3 de noviembre no voy a la Universidad"),
    ("2026-10-21", "pasado mañana no trabajo"), ("2026-10-21", "no trabajo"), ("2026-10-21", "del 5 al 2 de mayo"),
    ("2026-10-21", "el 31 no trabajo"), ("2026-12-30", "el 2 no trabajo"), ("2026-10-21", "el 31 de febrero libre"),
    ("2026-10-21", "feriado el 8 de diciembre"), ("2026-10-21", "del 1 de enero al 30 de junio vacaciones"),
    ("2026-10-21", "hoy es mi día libre"), ("2026-10-21", "del 10 al 12 no hay clases"),
]

HUECOS = [   # (día, bloques, despertar, dormir, ahora, mínimo, excepciones, extras)
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", None, 30, [], []),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", "2026-10-22 18:40", 30, [], []),
    ("2026-10-22", [TRABAJO, CLASES], "06:30", "00:30", None, 30, [], []),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", None, 30,
     [{"desde": "2026-10-22", "hasta": "2026-10-22", "filtro": "clase", "titulo": "No tengo clases"}], []),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", None, 30,
     [{"desde": "2026-10-20", "hasta": "2026-10-25", "filtro": "", "titulo": "Vacaciones"}], []),
    ("2026-10-24", [TRABAJO, SABADOS], "07:00", "23:30", None, 30, [],
     [("2026-10-24 15:00", "2026-10-24 17:00", "Cine"), ("2026-10-25 08:00", "2026-10-25 10:00", "Otro día")]),
    ("2026-10-24", [SABADOS], "07:00", "23:30", "2026-10-24 23:10", 1, [], []),
    ("2026-10-26", [], "06:00", "22:00", None, 30, [], []),
]

CHOQUES = [   # (inicio, minutos, bloques, excepciones)
    ("2026-10-23 08:00", 120, [TRABAJO], []), ("2026-10-23 08:00", 30, [TRABAJO], []),
    ("2026-10-23 12:00", None, [TRABAJO], []), ("2026-10-24 09:00", 60, [TRABAJO], []),
    ("2026-10-23 12:00", None, [TRABAJO], [{"desde": "2026-10-23", "hasta": "2026-10-23", "filtro": "traba",
                                            "titulo": "No trabajo"}]),
    ("2026-10-22 21:30", 60, [TRABAJO, CLASES], []),
]

PLANES = [   # (día, bloques, despertar, dormir, actividades, hechas_semana, hechas_hoy, estudio, meta, evitar, ahora)
    ("2026-10-24", [TRABAJO, CLASES], "06:00", "23:00", [GIM, LEER, CORRER], {1: 1}, [], 20, 120, {}, None),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", [GIM, LEER, CORRER], {1: 1}, [], 20, 120, {}, None),
    ("2026-10-26", [TRABAJO, CLASES], "06:00", "23:00", [GIM, LEER, CORRER], {1: 1}, [], 20, 120, {}, None),
    ("2026-10-24", [TRABAJO, CLASES], "06:00", "23:00", [GIM, LEER, CORRER], {1: 3, 3: 1}, [3], 120, 120, {}, None),
    ("2026-10-24", [TRABAJO, CLASES], "06:00", "23:00", [GIM, CORRER], {1: 3, 3: 2}, [], 150, 120, {}, None),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", [GIM, YOGA], {}, [], 0, 100, {"gimnasio": ["tarde"]}, None),
    ("2026-10-25", [], "06:00", "23:00", [GIM, CORRER, YOGA, LEER], {1: 2, 4: 5}, [], 0, 0, {}, None),
    ("2026-10-22", [TRABAJO, CLASES], "06:00", "23:00", [GIM, LEER], {}, [], 0, 240, {}, "2026-10-22 18:20"),
    ("2026-10-22", [TRABAJO], "06:00", "06:00", [GIM], {}, [], 0, 60, {"gimnasio": ["tarde", "noche", "manana"]}, None),
    ("2026-10-21", [TRABAJO], "06:00", "23:00", [], {}, [], 0, 60, {}, "2026-10-21 23:40"),
]


ACTIVIDADES = [
    "gimnasio 1 hora 3 veces por semana en la tarde", "Leer 30 min todos los días en la noche",
    "correr 40 minutos 2 veces por semana por la mañana", "Ir al gimnasio hora y media tres veces por semana",
    "hacer yoga media hora diario", "practicar guitarra 2h 15min 5 veces por semana", "Natación una vez por semana",
    "las tardes salir a caminar 45 min", "1 hora 3 veces por semana", "dibujar 20 veces por semana",
    "Meditar 10 min cada día en las mañanas", "inglés 1 hora y media 2 veces a la semana de la noche",
]


BLOQUES = [
    "de lunes a viernes de 9am a 6pm trabajo", "martes y jueves de 7 a 10 de la noche clase de redes",
    "sábados de 8 a 12 inglés", "lunes, miércoles y viernes de 2 a 4 gimnasio", "todos los días de 13:00 a 14:00 almuerzo",
    "fines de semana de 10 a 1 fútbol", "de lunes a viernes 8:30-17:30 Trabajo en Sanna", "miércoles de 6 a 8 de la tarde taller",
    "lunes de 10pm a 12am turno", "los domingos de 9 a 11", "trabajo de 9 a 6", "lunes almuerzo", "lunes de 22 a 2 turno noche",
    "de lunes a viernes de 8:30 a 5:30 trabajo, traslado 45 min", "martes de 7 a 10 de la noche clases con 1 hora de viaje",
    "miércoles de 7:30 pm a 10:40 pm Computación Gráfica", "viernes de 9:10 pm a 10:40 pm Computación Gráfica",
    "sábados de 2:30 pm a 7:20 pm Interacción Humano Computador", "de viernes a lunes de 6 a 7 correr",
    "Tengo los jueves de 18:00 a 20:00 reunión de grupo", "de lunes a viernes de 9 a 6 trabajo con 30 minutos de traslado",
    # v3.22: la categoría (trabajo | clase | otro) sale del título
    "martes y jueves de 7 a 10 de la noche Curso de Python", "lunes de 8 a 12 Universidad", "Clase de trabajo social los lunes de 9 a 11",
    "los viernes de 3 a 5 Trabajo en la universidad", "sábados de 9 a 11 Taller de robótica", "de lunes a viernes de 8 a 5 chamba",
    "miércoles de 5 a 6 de la tarde Seminario de tesis", "lunes de 3 a 4 Clasificar fotos", "jueves de 7 a 9 oficina",
    "domingos de 10 a 12 Misa", "martes de 7 a 9 de la noche Laboratorio de física", "lunes a viernes de 6 a 2 turno de mañana",
]
CATEGORIAS = [   # títulos sueltos (v3.22): inferir_categoria / inferirCategoria
    "Trabajo en Sanna", "Clase de redes", "Inglés", "UPN", "Curso de Python", "Clasificar fotos", "Clase de trabajo social",
    "Trabajo en la universidad", "Ocupado", "TURNO NOCHE", "Reunión de grupo", "Universidad", "Taller de robótica",
    "Laboratorio", "Seminario de tesis", "Oficina", "Chamba", "Gimnasio", "", "trabajar desde casa", "Educación física",
    "Computación Gráfica", "Clases particulares",
]
# v3.25: rutina de la mañana, descansos y traslado de vuelta aparte
TRABAJO_VUELTA = {**TRABAJO, "id": 1, "categoria": "trabajo", "traslado_vuelta": 65}
CLASE_TARDE = {"id": 2, "dias": [1, 3], "inicio": "18:30", "fin": "21:00", "titulo": "Clase de redes", "traslado": 0,
               "categoria": "clase"}
INGLES = {"id": 3, "dias": [5], "inicio": "08:00", "fin": "12:00", "titulo": "Inglés", "traslado": 15, "categoria": "otro"}
NOCHE = {"id": 4, "dias": [4], "inicio": "22:00", "fin": "23:59", "titulo": "Turno noche", "traslado": 0}
PAUSAS = [   # (día, bloques, excepciones, despertar, rutina, descansos)
    ("2026-10-20", [TRABAJO_VUELTA, CLASE_TARDE], [], "05:30", 30, {"trabajo": 30, "clase": 15}),   # descanso recortado
    ("2026-10-21", [TRABAJO_VUELTA, CLASE_TARDE], [], "05:30", 30, {"trabajo": 30, "clase": 15}),
    ("2026-10-22", [TRABAJO, CLASE_TARDE], [], "06:00", 45, {"trabajo": 45, "clase": 15}),         # sin categoría: se deduce
    ("2026-10-24", [INGLES, TRABAJO], [], "07:00", 0, {"trabajo": 30, "clase": 15}),                # «otro»: sin descanso
    ("2026-10-23", [TRABAJO_VUELTA, NOCHE], [], "06:00", 30, {"trabajo": 30, "otro": 10}),         # hasta la medianoche
    ("2026-11-02", [TRABAJO_VUELTA], [{"desde": "2026-11-02", "hasta": "2026-11-02", "filtro": "traba", "titulo": "No trabajo"}],
     "05:30", 30, {"trabajo": 30}),
    ("2026-10-21", [TRABAJO_VUELTA], [], "05:30", 30, {}),
]
HUECOS_V325 = [   # huecos con pausas como extras y traslado de vuelta aparte
    ("2026-10-21", [TRABAJO_VUELTA, CLASE_TARDE], "05:30", "23:00", None, 30, [], "05:30", 30, {"trabajo": 30, "clase": 15}),
    ("2026-10-22", [TRABAJO_VUELTA, CLASE_TARDE], "05:30", "23:00", "2026-10-22 18:40", 30, [], "05:30", 30,
     {"trabajo": 30, "clase": 15}),
]
DESPERTAR = [("05:30", 30, "Miguel"), ("06:00", 0, "Miguel"), ("23:50", 30, "Ana"), ("07:15", 45, "")]
BLOQUES_TEXTO = [TRABAJO, TRABAJO_VUELTA, {**TRABAJO_VUELTA, "traslado": 0, "traslado_vuelta": 20}, CLASE_TARDE,
                 {**CLASE_TARDE, "traslado_vuelta": 0}]
HORAS = [("a las 6:30", "despertar"), ("las 11 de la noche", "dormir"), ("11pm", "dormir"), ("a las 11", "dormir"),
         ("a las 12", "dormir"), ("6", "despertar"), ("7am", "dormir"), ("a las 1 de la mañana", "dormir"),
         ("10:45 p.m.", "dormir"), ("temprano", "despertar"), ("25", "dormir")]


def _f(texto: str | None) -> datetime | None:
    return datetime.strptime(texto, F) if texto else None


def _t(texto: str) -> time:
    return time.fromisoformat(texto)


def _libres(dia, bloques, despertar, dormir, ahora, minimo, excepciones, extras):
    return huecos(date.fromisoformat(dia), [bloque_de_dict(b) for b in bloques], _t(despertar), _t(dormir), _f(ahora),
                  minimo, [excepcion_de_dict(e) for e in excepciones], [(_f(a), _f(b), t) for a, b, t in extras])


def _sugerencia(s) -> dict:
    return {"nombre": s.nombre, "inicio": s.inicio.strftime(F), "fin": s.fin.strftime(F), "motivo": s.motivo,
            "clase": s.clase, "actividad_id": s.actividad_id}


def calcular_horario() -> dict:
    excepciones = []
    for hoy, texto in EXCEPCIONES:
        r = interpretar_excepcion(texto, date.fromisoformat(hoy))
        excepciones.append({"hoy": hoy, "texto": texto, "resultado": r if isinstance(r, str) else {
            "desde": r.desde.isoformat(), "hasta": r.hasta.isoformat(), "filtro": r.filtro, "titulo": r.titulo}})
    salida_huecos = []
    for caso in HUECOS:
        libres = _libres(*caso)
        dia, bloques, despertar, dormir, ahora, minimo, excs, extras = caso
        salida_huecos.append({"dia": dia, "bloques": bloques, "despertar": despertar, "dormir": dormir, "ahora": ahora,
                              "minimo": minimo, "excepciones": excs, "extras": extras,
                              "libres": [[a.strftime(F), b.strftime(F)] for a, b in libres],
                              "texto": describir_libre(libres)})
    choques = []
    for inicio, minutos_, bloques, excs in CHOQUES:
        b = choque(_f(inicio), minutos_, [bloque_de_dict(x) for x in bloques], [excepcion_de_dict(e) for e in excs])
        choques.append({"inicio": inicio, "minutos": minutos_, "bloques": bloques, "excepciones": excs,
                        "choca": b.titulo if b else None})
    planes = []
    for dia, bloques, despertar, dormir, acts, semana, hoy, estudio, meta, evitar, ahora in PLANES:
        libres = _libres(dia, bloques, despertar, dormir, ahora, 30, [], [])
        p = recomendar(date.fromisoformat(dia), libres, [actividad_de_dict(a) for a in acts], semana, set(hoy),
                       estudio, meta, evitar={k: set(v) for k, v in evitar.items()})
        texto, hablado = describir_plan(p)
        planes.append({"dia": dia, "bloques": bloques, "despertar": despertar, "dormir": dormir, "actividades": acts,
                       "hechas_semana": {str(k): v for k, v in semana.items()}, "hechas_hoy": hoy, "estudio": estudio,
                       "meta": meta, "evitar": evitar, "ahora": ahora,
                       "sugerencias": [_sugerencia(s) for s in p.sugerencias], "sin_lugar": p.sin_lugar,
                       "texto": texto, "hablado": hablado})
    textos = {"dias": {",".join(map(str, d)): describir_dias(d) for d in [(0, 1, 2, 3, 4), (1, 3), (0, 2, 4),
                                                                          tuple(range(7)), (5,), (5, 6)]},
              "duracion": {str(m): duracion_minutos(m) for m in (5, 45, 60, 90, 135)},
              "hablar": {str(m): hablar_duracion(m) for m in (15, 30, 60, 90, 135, 120)}}
    actividades = []
    for texto in ACTIVIDADES:
        a = interpretar_actividad(texto)
        actividades.append({"texto": texto, "resultado": a if isinstance(a, str) else {
            "nombre": a.nombre, "minutos": a.minutos, "veces_semana": a.veces_semana, "momento": a.momento},
            "descripcion": None if isinstance(a, str) else a.describir()})
    bloques = []
    for texto in BLOQUES:
        b = interpretar_bloque(texto)
        bloques.append({"texto": texto, "resultado": b if not isinstance(b, Bloque) else {
            "dias": list(b.dias), "inicio": f"{b.inicio:%H:%M}", "fin": f"{b.fin:%H:%M}", "titulo": b.titulo,
            "traslado": b.traslado, "categoria": b.categoria}})
    categorias = [{"titulo": t, "categoria": inferir_categoria(t)} for t in CATEGORIAS]
    horas = [{"texto": t, "para": p, "hora": (lambda h: h and f"{h:%H:%M}")(leer_hora(t, p))} for t, p in HORAS]
    return {"excepciones": excepciones, "huecos": salida_huecos, "choques": choques, "planes": planes,
            "textos": textos, "actividades": actividades, "bloques": bloques, "horas": horas,
            "categorias": categorias, "iconos": ICONO_CATEGORIA, **calcular_v325(), **calcular_v326(), **calcular_v328(),
            **calcular_v3291()}


def _pausas(dia, bloques, excs, despertar, rutina, descansos):
    return pausas(date.fromisoformat(dia), [bloque_de_dict(b) for b in bloques], [excepcion_de_dict(e) for e in excs],
                  _t(despertar), rutina, descansos)


def calcular_v325() -> dict:
    """Rutina, descansos y traslado de vuelta (v3.25): mismos resultados en el celular."""
    salida_pausas = [{"dia": d, "bloques": bl, "excepciones": ex, "despertar": de, "rutina": ru, "descansos": desc,
                      "resultado": [[a.strftime(F), b.strftime(F), t] for a, b, t in _pausas(d, bl, ex, de, ru, desc)]}
                     for d, bl, ex, de, ru, desc in PAUSAS]
    salida_huecos = []
    for d, bl, de, dormir, ahora, minimo, ex, de2, ru, desc in HUECOS_V325:
        extras = _pausas(d, bl, ex, de2, ru, desc)
        libres = huecos(date.fromisoformat(d), [bloque_de_dict(b) for b in bl], _t(de), _t(dormir), _f(ahora), minimo,
                        [excepcion_de_dict(e) for e in ex], extras)
        salida_huecos.append({"dia": d, "bloques": bl, "despertar": de, "dormir": dormir, "ahora": ahora, "minimo": minimo,
                              "rutina": ru, "descansos": desc,
                              "resultado": [[a.strftime(F), b.strftime(F)] for a, b in libres]})
    despertar = [{"despertar": de, "rutina": ru, "nombre": n, "resultado": list(aviso_despertar(de, ru, n))}
                 for de, ru, n in DESPERTAR]
    textos = [{"bloque": b, "texto": bloque_de_dict(b).describir()} for b in BLOQUES_TEXTO]
    return {"pausas": salida_pausas, "huecos_v325": salida_huecos, "despertar": despertar, "textos_bloque": textos}


# --------------------------------------------------------------------------- v3.26: insistencia
REAVISOS = [   # (fecha de la tarea, registro de re-avisos, ahora)
    ("2026-12-07 08:00", None, "2026-12-07 08:05"), ("2026-12-07 08:00", None, "2026-12-07 08:10"),
    ("2026-12-07 08:00", "2026-12-07 08:00#1", "2026-12-07 08:25"), ("2026-12-07 08:00", "2026-12-07 08:00#1", "2026-12-07 08:30"),
    ("2026-12-07 08:00", None, "2026-12-07 08:45"),                       # estuvo ocupado: un solo aviso, salta al 2
    ("2026-12-07 08:00", "2026-12-07 08:00#2", "2026-12-07 09:00"),       # ya se insistió todo
    ("2026-12-07 08:00", "2026-12-06 08:00#2", "2026-12-07 08:12"),       # registro de ayer (tarea diaria): cuenta de 0
    ("2026-12-07 08:00", None, "2026-12-07 11:01"),                       # pasadas 3 h: lo cubre el repaso
    ("2026-12-07 08:00", None, "2026-12-07 07:59"), ("2026-12-07 08:00", "basura", "2026-12-07 08:11"),
]
TRANQUILO = [   # (ahora, bloques, excepciones, despertar, dormir, rutina, descansos)
    ("2026-12-07 09:00", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # en el trabajo
    ("2026-12-07 08:00", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # yendo: el viaje no cuenta
    ("2026-12-07 05:45", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # rutina
    ("2026-12-07 18:50", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # descanso (llega 18:35)
    ("2026-12-07 19:10", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # libre
    ("2026-12-07 23:30", [TRABAJO_VUELTA], [], "05:30", "23:00", 30, {"trabajo": 30}),          # noche
    ("2026-12-08 00:30", [], [], "07:00", "01:00", 0, {}),                                      # duerme pasada la medianoche
    ("2026-12-08 01:30", [], [], "07:00", "01:00", 0, {}),
    ("2026-12-07 09:00", [TRABAJO_VUELTA], [{"desde": "2026-12-07", "hasta": "2026-12-07", "filtro": "traba",
                                              "titulo": "No trabajo"}], "05:30", "23:00", 30, {"trabajo": 30}),
]
REVISIONES = [   # (día, bloques, excepciones, despertar, dormir, rutina, descanso del trabajo)
    ("2026-12-07", [TRABAJO_VUELTA, CLASE_TARDE], [], "05:30", "23:00", 30, 30),
    ("2026-12-07", [TRABAJO], [], "06:00", "22:30", 0, 0),                     # sin categoría: se deduce «trabajo»
    ("2026-12-12", [TRABAJO_VUELTA, INGLES], [], "07:00", "00:30", 15, 30),    # sábado sin trabajo; duerme a las 00:30
]
REVISION_PENDIENTE = [   # (índice de REVISIONES, hechas, ahora, tranquilo)
    (0, [], "2026-12-07 06:00", None), (0, ["manana"], "2026-12-07 06:30", None), (0, ["manana"], "2026-12-07 19:05", None),
    (0, ["manana"], "2026-12-07 19:05", "bloque"), (0, ["manana", "tarde"], "2026-12-07 22:10", None),
    (0, ["manana"], "2026-12-07 21:10", None), (0, [], "2026-12-07 06:10", "pausa"), (2, ["manana"], "2026-12-12 23:31", None),
]
_T = lambda titulo, fecha, tipo="tarea": {"titulo": titulo, "fecha": fecha, "tipo": tipo}   # noqa: E731
RESUMENES = [   # (tareas pendientes, ahora, momento)
    ([_T("Pagar la luz", "2026-12-06 20:00"), _T("Llamar al banco", "2026-12-07 19:00")], "2026-12-07 18:50", "tarde"),
    ([], "2026-12-07 22:00", "noche"),
    ([_T("Cumpleaños de Ana", "2026-12-07 08:00", "evento"), _T("Comprar pan", "2026-12-08 07:00")], "2026-12-07 22:00", "noche"),
    ([_T(f"Tarea {i}", f"2026-12-0{i} 10:00") for i in range(1, 7)] + [_T("Estudiar", "2026-12-07 06:30"),
      _T("Reunión", "2026-12-07 09:00", "evento")], "2026-12-07 06:00", "manana"),
]


class _Pendiente:
    def __init__(self, d: dict):
        self.titulo, self.fecha, self.es_evento = d["titulo"], _f(d["fecha"]), d["tipo"] == "evento"


def calcular_v326() -> dict:
    """Re-avisos, momentos tranquilos y repaso de pendientes (v3.26): el servidor debe decidir lo mismo."""
    from nucleo.insistencia import (momento_tranquilo, momentos_revision, reaviso_pendiente, resumen_pendientes,
                                    revision_pendiente)
    reavisos = [{"fecha": f, "registro": r, "ahora": a, "resultado": reaviso_pendiente(_f(f), r, _f(a))}
                for f, r, a in REAVISOS]
    tranquilo = []
    for ahora, bl, ex, de, dormir, ru, desc in TRANQUILO:
        dia = ahora[:10]
        tranquilo.append({"ahora": ahora, "bloques": bl, "excepciones": ex, "despertar": de, "dormir": dormir,
                          "rutina": ru, "descansos": desc,
                          "resultado": momento_tranquilo(_f(ahora), [bloque_de_dict(b) for b in bl],
                                                         [excepcion_de_dict(e) for e in ex],
                                                         _pausas(dia, bl, ex, de, ru, desc), _t(de), _t(dormir))})
    momentos = []
    for d, bl, ex, de, dormir, ru, dt in REVISIONES:
        m = momentos_revision(date.fromisoformat(d), [bloque_de_dict(b) for b in bl], [excepcion_de_dict(e) for e in ex],
                              _t(de), _t(dormir), ru, dt)
        momentos.append({"dia": d, "bloques": bl, "excepciones": ex, "despertar": de, "dormir": dormir, "rutina": ru,
                         "descanso_trabajo": dt, "resultado": [[c, x.strftime(F)] for c, x in m]})
    pendientes = [{"momentos": momentos[i]["resultado"], "hechas": h, "ahora": a, "tranquilo": tq,
                   "resultado": revision_pendiente([(c, _f(x)) for c, x in momentos[i]["resultado"]], set(h), _f(a), tq)}
                  for i, h, a, tq in REVISION_PENDIENTE]
    resumenes = []
    for tareas, ahora, momento in RESUMENES:
        r = resumen_pendientes([_Pendiente(t) for t in tareas], _f(ahora), momento)
        resumenes.append({"tareas": tareas, "ahora": ahora, "momento": momento, "resultado": list(r) if r else None})
    return {"reavisos": reavisos, "tranquilo": tranquilo, "momentos_revision": momentos,
            "revision_pendiente": pendientes, "resumenes": resumenes}


# --------------------------------------------------------------------------- v3.28: hábitos
HAB_TEXTOS = ["lavarme los dientes todos los días a las 6", "desayunar de lunes a viernes a las 6:15",
              "Dormir temprano a las 10:30 pm", "leer 20 minutos los lunes y miércoles", "tomar agua",
              "meditar los fines de semana a las 7 de la mañana", "a las 6", "Ir al gimnasio de lunes a viernes a las 7 de la noche"]
HAB_ESCENAS = ["Lavarme la cara y los dientes", "Desayunar", "Dormir temprano", "Tomar 2 litros de agua", "Leer",
               "Correr 5 km", "Meditar", "Llamar al banco", "Ducharme"]
DIENTES = {"id": 1, "nombre": "Lavarme los dientes", "dias": [0, 1, 2, 3, 4, 5, 6], "hora": "06:00", "creado": "2026-12-01"}
DESAYUNO = {"id": 2, "nombre": "Desayunar", "dias": [0, 1, 2, 3, 4], "hora": "06:15", "creado": "2026-12-01"}
DORMIR = {"id": 3, "nombre": "Dormir temprano", "dias": [0, 1, 2, 3, 4, 5, 6], "hora": "22:30", "creado": "2026-12-15"}
_d = lambda *ds: [f"2026-12-{x:02d}" for x in ds]                                                   # noqa: E731
HAB_RACHAS = [   # (hábito, días marcados, hoy)
    (DIENTES, _d(14, 15, 16), "2026-12-17"),                    # hoy todavía no: no corta
    (DIENTES, _d(14, 15, 16, 17), "2026-12-17"),
    (DIENTES, _d(10, 11, 13, 14, 16), "2026-12-17"),            # 12 y 15 sin marcar: un comodín en cada semana
    (DIENTES, _d(10, 13, 16), "2026-12-17"),                    # dos faltas en la misma semana: corta
    (DESAYUNO, _d(11, 14, 15, 16), "2026-12-17"),               # el fin de semana no toca
    (DORMIR, _d(15, 16), "2026-12-17"),                         # creado el 15: no mira antes
    (DIENTES, [], "2026-12-17"),
    (DESAYUNO, _d(15, 16, 17), "2026-12-19"),                   # sábado: no toca, no corta
]
HAB_AVISOS = [   # (marcas, ahora, avisados)
    ({}, "2026-12-17 06:00", []), ({}, "2026-12-17 06:20", ["1:2026-12-17"]), ({"1": _d(17)}, "2026-12-17 06:20", []),
    ({}, "2026-12-17 07:20", []), ({}, "2026-12-19 06:20", []), ({}, "2026-12-17 22:40", []), ({}, "2026-12-17 05:59", []),
]
HAB_BUSCAR = ["ya me lavé los dientes", "ya desayuné", "marca dormir temprano", "ya fui al gimnasio", "listo el desayuno",
              "ya me fui a dormir"]


# v3.29.1: editar sin romper la racha, avisos en días libres, qué días se pueden marcar
ANTES = {**DIENTES, "id": 4, "antes": [["2026-12-13", [0, 1, 2, 3, 4]]]}         # hasta el 13 era de lunes a viernes
HAB_RACHAS += [(ANTES, _d(7, 8, 9, 10, 11, 14, 15, 16), "2026-12-17"),
               ({**DIENTES, "id": 4}, _d(7, 8, 9, 10, 11, 14, 15, 16), "2026-12-17")]                     # sin 'antes': corta
HAB_EDITAR = [   # (hábito, cambios, hoy)
    (DESAYUNO, {"dias": [6, 0, 1, 2, 3, 4, 5]}, "2026-12-17"), (DESAYUNO, {"dias": [0, 1, 2, 3, 4], "hora": None}, "2026-12-17"),
    (DORMIR, {"nombre": "Acostarme", "hora": "23:00", "en_libres": True}, "2026-12-17"),
    (DORMIR, {"dias": [0]}, "2026-12-15"),                                       # creado hoy: no hay un antes
    (ANTES, {"dias": [5, 6]}, "2026-12-14"), (ANTES, {"dias": [5, 6]}, "2026-12-17")]
HAB_MARCABLES = [(DIENTES, "2026-12-17"), (DESAYUNO, "2026-12-17"), (DORMIR, "2026-12-17"), (ANTES, "2026-12-17")]
HAB_CAMBIOS = ["desayunar a las 6:30", "dormir temprano a las 11 de la noche", "Desayunar de lunes a sábado a las 7",
               "lavarme los dientes sin aviso", "desayunar", "correr a las 6", "dientes los fines de semana"]
_SANNA = {"dias": [0, 1, 2, 3, 4], "inicio": "08:00", "fin": "17:00", "titulo": "Trabajo en Sanna", "traslado": 0}
_CURSO = {"dias": [3], "inicio": "19:00", "fin": "22:00", "titulo": "Clase de Redes", "traslado": 0}
_exc = lambda filtro, titulo: {"desde": "2026-12-17", "hasta": "2026-12-20", "filtro": filtro, "titulo": titulo}      # noqa: E731
DIAS_LIBRES = [  # (día, bloques, excepciones)
    ("2026-12-17", [_SANNA, _CURSO], [_exc("", "Vacaciones")]), ("2026-12-17", [_SANNA, _CURSO], [_exc("traba", "No trabajo")]),
    ("2026-12-18", [_SANNA, _CURSO], [_exc("traba", "No trabajo")]), ("2026-12-19", [_SANNA], [_exc("traba", "No trabajo")]),
    ("2026-12-21", [_SANNA], [_exc("", "Vacaciones")]), ("2026-12-20", [], []), ("2026-12-19", [], [_exc("", "Feriado")])]


def calcular_v3291() -> dict:
    from nucleo.contexto import bloque_de_dict, cambios_de_habito, excepcion_de_dict, habito_a_dict, habito_de_dict
    from nucleo.habitos import avisos_pendientes, editado, interpretar_cambio, se_puede_marcar
    from nucleo.horario import es_dia_libre
    dia = date.fromisoformat
    texto_hora = lambda c: {**c, "hora": f"{c['hora']:%H:%M}" if c["hora"] else None} if "hora" in c else c    # noqa: E731
    cambios = []
    for t in HAB_CAMBIOS:
        r = interpretar_cambio(t, [habito_de_dict(x) for x in (DIENTES, DESAYUNO, DORMIR)])
        cambios.append({"texto": t, "resultado": r if isinstance(r, str) else {"id": r[0].id, "cambios": texto_hora(
            {k: list(v) if k == "dias" else v for k, v in r[1].items()})}})
    todos = [DIENTES, {**DESAYUNO, "hora": "06:00", "en_libres": True}]
    return {
        "habitos_editar": [{"habito": h, "cambios": c, "hoy": d, "resultado": habito_a_dict(
            editado(habito_de_dict(h), cambios_de_habito(c), dia(d)))} for h, c, d in HAB_EDITAR],
        "habitos_marcables": [{"habito": h, "hoy": d, "resultado": [
            x.isoformat() for x in (dia(d) + timedelta(days=i) for i in range(-9, 3)) if se_puede_marcar(habito_de_dict(h), x, dia(d))]}
            for h, d in HAB_MARCABLES],
        "habitos_cambios": cambios,
        "habitos_libres": {"habitos": todos, "ahora": "2026-12-17 06:10", "resultado": [h.id for h in avisos_pendientes(
            [habito_de_dict(x) for x in todos], {}, _f("2026-12-17 06:10"), set(), dia_libre=True)]},
        "dias_libres": [{"dia": d, "bloques": bl, "excepciones": ex, "resultado": es_dia_libre(
            dia(d), [bloque_de_dict(b) for b in bl], [excepcion_de_dict(e) for e in ex])} for d, bl, ex in DIAS_LIBRES]}


def calcular_v328() -> dict:
    """Hábitos (v3.28): interpretar, escena, racha con comodín, semana, avisos y buscar por texto."""
    from nucleo.contexto import habito_de_dict
    from nucleo.habitos import avisos_pendientes, buscar_habito, inferir_escena, interpretar_habito, racha, semana
    textos = []
    for t in HAB_TEXTOS:
        r = interpretar_habito(t)
        textos.append({"texto": t, "resultado": r if isinstance(r, str) else
                       {"nombre": r.nombre, "dias": list(r.dias), "hora": f"{r.hora:%H:%M}" if r.hora else None}})
    rachas = []
    for h, dias, hoy in HAB_RACHAS:
        hechos = {date.fromisoformat(x) for x in dias}
        hb, dia = habito_de_dict(h), date.fromisoformat(hoy)
        rachas.append({"habito": h, "hechos": dias, "hoy": hoy, "racha": racha(hb, hechos, dia),
                       "semana": [s["estado"] for s in semana(hb, hechos, dia)]})
    todos = [DIENTES, DESAYUNO, DORMIR]
    avisos = []
    for marcas, ahora, avisados in HAB_AVISOS:
        m = {int(k): {date.fromisoformat(x) for x in v} for k, v in marcas.items()}
        avisos.append({"habitos": todos, "marcas": marcas, "ahora": ahora, "avisados": avisados,
                       "resultado": [h.id for h in avisos_pendientes([habito_de_dict(x) for x in todos], m, _f(ahora),
                                                                       set(avisados))]})
    buscar = [{"texto": t, "resultado": (lambda h: h.nombre if h else None)(
        buscar_habito(t, [habito_de_dict(x) for x in todos]))} for t in HAB_BUSCAR]
    return {"habitos_textos": textos, "habitos_escenas": {n: inferir_escena(n) for n in HAB_ESCENAS},
            "habitos_rachas": rachas, "habitos_avisos": avisos, "habitos_buscar": buscar, "habitos_todos": todos}
