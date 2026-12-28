"""
Saludo del día: lo primero que te dice Lancelot cada día.

    Buenos días, Miguel
    Hoy tienes 3 pendientes:
    • 09:00 Clase de redes
    • 14:30 Llamar al banco
    • 20:00 Pagar la luz
    1 vencida sin resolver
    Se acerca: Aniversario (faltan 3 días)
    Libre hoy: 18:00–19:00 (1 h) · 22:00–23:00 (1 h)
    Racha de estudio: 4 días. ¡Que no se corte!

Lógica pura: no sabe de SQLite ni de ventanas, solo arma los textos.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from nucleo.almacen import Tarea
from nucleo.hablado import hora_hablada
from nucleo.horario import describir_libre, hablar_duracion, minutos
from nucleo.interprete import describir_faltan


@dataclass
class Saludo:
    titulo: str      # cabecera de la burbuja
    texto: str       # cuerpo de la burbuja
    hablado: str     # lo que dice en voz alta (sin emojis ni listas)


def momento_del_dia(hora: int) -> str:
    """El saludo según la hora (v3.24: sin emoji, como pide el sistema de diseño)."""
    if 5 <= hora < 12:
        return "Buenos días"
    if 12 <= hora < 19:
        return "Buenas tardes"
    return "Buenas noches"


def debe_saludar(ahora: datetime, ultimo_saludo: str | None, desde_hora: int | time) -> bool:
    """
    Una vez por día, y no antes de 'desde_hora' (si dejaste la laptop prendida de noche).
    v3.25: 'desde_hora' puede ser una hora exacta: el final de tu rutina de la mañana.
    """
    desde = desde_hora if isinstance(desde_hora, time) else time(desde_hora)
    return ahora.time() >= desde and ultimo_saludo != ahora.date().isoformat()


# --------------------------------------------------------------------------- despertar (v3.25)
PASOS_RUTINA = ["Levántate y toma un vaso de agua", "Aséate y vístete", "Desayuna con calma"]


def aviso_despertar(despertar: str, rutina: int, nombre: str) -> tuple[str, str]:
    """
    (título, cuerpo) de la notificación de la mañana: lo mismo que avisoDespertar() del celular
    (movil/publico/comun/frases.js), que es la que manda el servidor. despertar: 'HH:MM'.
    """
    h, m = map(int, despertar.split(":"))
    titulo = f"Buenos días, {nombre}" if nombre else "Buenos días"
    if rutina <= 0:
        return titulo, f"Son las {h:02d}:{m:02d}. ¡Arriba! Hoy va a ser un buen día."
    fin = (h * 60 + m + rutina) % (24 * 60)
    return titulo, (f"Son las {h:02d}:{m:02d}. Levántate, toma agua, aséate y desayuna con calma. "
                    f"A las {fin // 60:02d}:{fin % 60:02d} te cuento cómo viene tu día.")


def mensaje_despertar(ahora: datetime, despertar: time, rutina: int, nombre: str) -> Saludo:
    """La burbuja (con los pasos en lista) y lo que dice en voz alta, a la hora de despertar."""
    titulo, _ = aviso_despertar(f"{despertar:%H:%M}", rutina, nombre)
    if rutina <= 0:
        return Saludo(titulo, f"Son las {ahora:%H:%M}. ¡Arriba! Hoy va a ser un buen día.",
                      f"{titulo}. Es hora de levantarte.")
    listo = datetime.combine(ahora.date(), despertar) + timedelta(minutes=rutina)
    texto = (f"Son las {ahora:%H:%M}. Arranca con calma:\n" + "\n".join(f"• {p}" for p in PASOS_RUTINA)
             + f"\nA las {listo:%H:%M} te cuento cómo viene tu día.")
    hablado = (f"{titulo}. Es hora de levantarte. Toma un vaso de agua, aséate y desayuna con calma. "
               f"{hora_hablada(listo)[0].upper()}{hora_hablada(listo)[1:]} te cuento cómo viene tu día.")
    return Saludo(titulo, texto, hablado)


def armar_saludo(ahora: datetime, pendientes: list[Tarea], racha: int, nombre: str,
                 max_lista: int = 4, libres: list | None = None, sugerencia=None, meta=None) -> Saludo:
    """
    libres: tus horas libres de hoy [(inicio, fin)] si anotaste tu horario (None = no se menciona).
    sugerencia: la primera Sugerencia del plan de hoy (nucleo/recomendador.py), o None.
    meta: tu meta del día (nucleo/vision.py, v3.29), o None. Una sola, con su plan: no un discurso.
    """
    saludo = momento_del_dia(ahora.hour)
    vencidas = [t for t in pendientes if t.fecha <= ahora and not t.es_evento]
    hoy = [t for t in pendientes if t.fecha > ahora and t.fecha.date() == ahora.date()]

    lineas, frases = [], [f"{saludo}, {nombre}."]
    if hoy:
        n = len(hoy)
        lineas.append(f"Hoy tienes {n} pendiente{'s' if n > 1 else ''}:")
        lineas += [f"• {t.fecha:%H:%M} {t.visible}{' (evento)' if t.es_evento else ''}" for t in hoy[:max_lista]]
        if n > max_lista:
            lineas.append(f"  … y {n - max_lista} más")
        primera = hoy[0]
        frases.append(f"Hoy tienes {_cantidad(n, 'pendiente')}. "
                      f"{'La primera es' if n > 1 else 'Es'} {primera.visible}, {hora_hablada(primera.fecha)}.")
    else:
        lineas.append("Hoy no tienes nada agendado.")
        frases.append("Hoy no tienes nada agendado.")
    if vencidas:
        n = len(vencidas)
        lineas.append(f"{n} vencida{'s' if n > 1 else ''} sin resolver")
        frases.append(f"Además tienes {_cantidad(n, 'tarea vencida', 'tareas vencidas')}.")
    # Eventos de los próximos 7 días (los de hoy ya están en la lista de arriba)
    pronto = [t for t in pendientes if t.es_evento and 1 <= (t.fecha.date() - ahora.date()).days <= 7]
    if pronto:
        lineas.append("Se acerca: " + ", ".join(f"{t.visible} ({describir_faltan(t.fecha, ahora)})"
                                                  for t in pronto[:3]))
        frases.append("Se acerca " + " y ".join(f"{t.visible}, {describir_faltan(t.fecha, ahora)}"
                                                for t in pronto[:2]) + ".")
    if libres is not None:
        lineas.append(f"Libre hoy: {describir_libre(libres)}")
        frases.append(f"Hoy tienes {hablar_duracion(minutos(libres))} libre." if libres
                      else "Hoy no te queda tiempo libre en tu horario.")
    if sugerencia is not None:
        lineas.append(f"Te sugiero: {sugerencia.nombre} {sugerencia.inicio:%H:%M}–{sugerencia.fin:%H:%M}")
        frases.append(f"Te sugiero {sugerencia.nombre.lower()} {hora_hablada(sugerencia.inicio)}.")
    if racha >= 2:
        lineas.append(f"Racha de estudio: {racha} días. ¡Que no se corte!")
        frases.append(f"Llevas {racha} días seguidos estudiando. ¡Que no se corte!")
    if meta is not None:
        lineas.append(f"Tu meta de hoy: {meta.titulo}" + (f"\n{meta.plan}" if meta.plan else ""))
        frases.append(f"Tu meta de hoy es: {meta.titulo}.")
    return Saludo(f"{saludo}, {nombre}", "\n".join(lineas), " ".join(frases))


def _cantidad(n: int, singular: str, plural: str | None = None) -> str:
    if n == 1:
        return f"una {singular}" if singular.startswith("tarea") else f"un {singular}"
    return f"{n} {plural or singular + 's'}"
