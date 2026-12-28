"""
Insistencia (v3.26): Lancelot ya no avisa una sola vez. Lógica pura, sin Qt ni base de datos; es la misma que
movil/publico/comun/insistencia.js (el servidor la usa para el celular) y tests/casos_interprete.json lo comprueba.

    reaviso_pendiente()  ¿toca volver a avisar de una tarea que sigue pendiente? (+10 y +30 min)
    momento_tranquilo()  ¿conviene callarse ahora? (de noche, en el trabajo o en clase, en la rutina o el descanso)
    momentos_revision()  cuándo repasar los pendientes: al terminar la rutina, al terminar el descanso del
                         trabajo y una hora antes de dormir
    resumen_pendientes() el texto de ese repaso («2 vencidas: …», «3 para hoy: …»)

Cuántas veces se volvió a avisar se guarda como texto «AAAA-MM-DD HH:MM#n» (registro_reaviso): la fecha de la
ocurrencia y el número de re-avisos ya hechos. Si la tarea cambia de fecha (la pospusiste, era diaria y pasó al
día siguiente), el registro deja de coincidir y la cuenta vuelve a 0 sola, sin tener que acordarse de borrarla.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from nucleo.horario import Bloque, Excepcion, del_dia
from nucleo.interprete import titulo_visible

PASOS_REAVISO = (10, 30)      # minutos después de la hora de la tarea en que se vuelve a avisar
LIMITE_REAVISO = 180          # pasadas 3 h ya no se insiste por notificación: la cubre el repaso de pendientes
VENTANA_REVISION = 120        # si el repaso cae en un momento tranquilo, espera hasta 2 h a que termine
MINUTOS_ANTES_DE_DORMIR = 60
MAX_NOMBRES = 3               # cuántas tareas se nombran en el repaso; el resto va como «y 2 más»
FORMATO = "%Y-%m-%d %H:%M"

TITULO_REVISION = {"manana": "Tu día", "tarde": "Repaso de la tarde", "noche": "Antes de dormir"}


# ------------------------------------------------------------------ re-avisos
def registro_reaviso(fecha: datetime, n: int) -> str:
    """'2026-12-07 08:00#1'"""
    return f"{fecha:{FORMATO}}#{n}"


def leer_reaviso(registro: str | None, fecha: datetime) -> int:
    """Cuántas veces ya se volvió a avisar de ESTA ocurrencia (0 si el registro es de otra fecha o no hay)."""
    if not registro or "#" not in registro:
        return 0
    cuando, _, n = registro.rpartition("#")
    return int(n) if cuando == f"{fecha:{FORMATO}}" and n.isdigit() else 0


def reaviso_pendiente(fecha: datetime, registro: str | None, ahora: datetime,
                      pasos: tuple[int, ...] = PASOS_REAVISO, limite: int = LIMITE_REAVISO) -> int | None:
    """
    None si no toca; si toca, el nuevo número de re-avisos hechos (para guardar con registro_reaviso).
    Si estuviste en un momento tranquilo y pasaron los dos pasos, se avisa UNA vez y se salta al último:
    nunca llegan dos re-avisos seguidos de la misma tarea.
    """
    if ahora < fecha or ahora - fecha > timedelta(minutes=limite):
        return None
    pasados = sum(1 for p in pasos if fecha + timedelta(minutes=p) <= ahora)
    return pasados if pasados > leer_reaviso(registro, fecha) else None


def es_ultimo_reaviso(n: int, pasos: tuple[int, ...] = PASOS_REAVISO) -> bool:
    """En el último re-aviso el botón «+10 min» se cambia por «Mañana»: ya no tiene sentido seguir posponiendo."""
    return n >= len(pasos)


# ------------------------------------------------------------- momentos tranquilos
def _vuelta(b: Bloque) -> int:
    vuelta = getattr(b, "traslado_vuelta", None)          # v3.25: la vuelta puede ser distinta de la ida
    return b.traslado if vuelta is None else vuelta


def es_de_noche(t: time, despertar: time, dormir: time) -> bool:
    if dormir > despertar:                                # lo normal: duermes antes de medianoche
        return t >= dormir or t < despertar
    return dormir <= t < despertar                        # te duermes pasada la medianoche


def momento_tranquilo(ahora: datetime, bloques: list[Bloque], excepciones: list[Excepcion],
                      pausas: list[tuple[datetime, datetime, str]], despertar: time, dormir: time) -> str | None:
    """
    'noche' | 'bloque' | 'pausa' si ahora conviene callarse; None si se puede insistir.
    El viaje NO es tranquilo: en el bus sí puedes leer una notificación. 'pausas' = rutina y descansos (v3.25).
    """
    if es_de_noche(ahora.time(), despertar, dormir):
        return "noche"
    dia = ahora.date()
    for b in del_dia(dia, bloques, excepciones):
        if datetime.combine(dia, b.inicio) <= ahora < datetime.combine(dia, b.fin):
            return "bloque"
    if any(a <= ahora < z for a, z, _ in pausas):
        return "pausa"
    return None


# ------------------------------------------------------------------ repaso
def momentos_revision(dia: date, bloques: list[Bloque], excepciones: list[Excepcion], despertar: time,
                      dormir: time, rutina: int = 0, descanso_trabajo: int = 0) -> list[tuple[str, datetime]]:
    """
    [('manana', 06:00), ('tarde', 19:05), ('noche', 22:00)]: al terminar la rutina, al terminar el descanso
    después del ÚLTIMO bloque de trabajo de ese día (si ese día trabajas) y una hora antes de dormir.
    """
    salida = [("manana", datetime.combine(dia, despertar) + timedelta(minutes=rutina))]
    trabajo = [b for b in del_dia(dia, bloques, excepciones) if b.categoria == "trabajo"]
    if trabajo:
        ultimo = max(trabajo, key=lambda b: b.fin)
        salida.append(("tarde", datetime.combine(dia, ultimo.fin)
                       + timedelta(minutes=_vuelta(ultimo) + descanso_trabajo)))
    noche = datetime.combine(dia, dormir) - timedelta(minutes=MINUTOS_ANTES_DE_DORMIR)
    if dormir <= despertar:                               # te duermes pasada la medianoche
        noche += timedelta(days=1)
    salida.append(("noche", noche))
    return sorted(salida, key=lambda x: x[1])


def revision_pendiente(momentos: list[tuple[str, datetime]], hechas: set[str], ahora: datetime,
                       tranquilo: str | None, ventana: int = VENTANA_REVISION) -> str | None:
    """
    El repaso que toca ahora ('manana' | 'tarde' | 'noche') o None. 'hechas': los de hoy que ya salieron.
    Si cae en un momento tranquilo (estás en clase) espera; pasada la ventana, se salta.
    El de la mañana no espera a nadie: es justo cuando terminó tu rutina.
    """
    for clave, cuando in momentos:
        if clave in hechas or not (cuando <= ahora < cuando + timedelta(minutes=ventana)):
            continue
        if tranquilo and clave != "manana":
            return None
        return clave
    return None


def _nombres(titulos: list[str]) -> str:
    """'Pagar la luz, Llamar a mamá y 2 más'"""
    texto = ", ".join(titulos[:MAX_NOMBRES])
    return texto + (f" y {len(titulos) - MAX_NOMBRES} más" if len(titulos) > MAX_NOMBRES else "")


def resumen_pendientes(tareas: list, ahora: datetime, momento: str = "noche") -> tuple[str, str] | None:
    """
    (título, cuerpo) del repaso, o None si no hay nada pendiente (entonces no se avisa: nada de ruido).
    'tareas': las pendientes (objetos con .titulo, .fecha y .es_evento). Vencidas = tareas cuya hora ya pasó
    (los eventos pasados se cierran solos); para hoy = tareas y eventos de hoy que todavía no llegan.
    """
    vencidas = [t for t in tareas if not t.es_evento and t.fecha <= ahora]
    hoy = [t for t in tareas if t.fecha > ahora and t.fecha.date() == ahora.date()]
    if not vencidas and not hoy:
        return None
    partes = []
    if vencidas:
        partes.append(f"{len(vencidas)} vencida{'s' if len(vencidas) > 1 else ''}: "
                      f"{_nombres([titulo_visible(t.titulo) for t in sorted(vencidas, key=lambda t: t.fecha)])}")
    if hoy:
        partes.append(f"{len(hoy)} para hoy: "
                      f"{_nombres([f'{titulo_visible(t.titulo)} ({t.fecha:%H:%M})' for t in sorted(hoy, key=lambda t: t.fecha)])}")
    pregunta = {"manana": "¿Con cuál empiezas?", "tarde": "¿Cuál sacas ahora?",
                "noche": "¿Cierras alguna antes de dormir o la pasamos a mañana?"}[momento]
    return TITULO_REVISION[momento], " · ".join(partes) + f". {pregunta}"
