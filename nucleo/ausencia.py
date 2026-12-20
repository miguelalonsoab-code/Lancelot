"""
v3.28.1: «mientras no estabas».

Si te alejas de la laptop un buen rato (o la apagas) y vuelves, Lancelot te dice de una vez qué pasó en ese
tiempo, en lugar de una fila de burbujas una detrás de otra: qué tareas vencieron y qué hábitos con hora se
quedaron sin marcar. Lo de antes de irte no se repite (para eso están el repaso y «Ver pendientes»).

Aquí solo está la lógica, sin Qt: decidir si hubo ausencia y armar el texto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from nucleo.habitos import Habito, toca
from nucleo.almacen import Tarea

AUSENCIA_MINIMA = timedelta(hours=2)   # menos que esto es una pausa corta: no hace falta resumen


@dataclass
class ResumenAusencia:
    desde: datetime
    vencieron: list[Tarea] = field(default_factory=list)        # tareas que vencieron mientras no estabas
    habitos: list[Habito] = field(default_factory=list)         # hábitos cuya hora pasó, sin marcar
    vencidas_antes: int = 0                                     # las que ya estaban vencidas cuando te fuiste

    @property
    def titulo(self) -> str:
        n = len(self.vencieron)
        if n:
            return "Venció 1 tarea" if n == 1 else f"Vencieron {n} tareas"
        h = len(self.habitos)
        return "Te falta 1 hábito" if h == 1 else f"Te faltan {h} hábitos"

    @property
    def detalle(self) -> str:
        """Lo que va debajo del título (la lista de tareas la dibuja la burbuja aparte)."""
        lineas = []
        if self.vencieron and self.habitos:
            lineas.append("Sin marcar: " + ", ".join(h.nombre for h in self.habitos))
        elif self.habitos:
            lineas.append(", ".join(h.nombre for h in self.habitos))
        if self.vencidas_antes == 1:
            lineas.append("Y 1 que ya estaba vencida de antes.")
        elif self.vencidas_antes > 1:
            lineas.append(f"Y {self.vencidas_antes} que ya estaban vencidas de antes.")
        return "\n".join(lineas)

    def hablado(self, ahora: datetime) -> str:
        partes = [f"Hola de nuevo. Mientras no estabas, {self.titulo[0].lower()}{self.titulo[1:]}"]
        if self.vencieron and self.habitos:
            partes.append(f"y te falta{'n' if len(self.habitos) > 1 else ''} "
                          f"{len(self.habitos)} hábito{'s' if len(self.habitos) > 1 else ''}")
        return " ".join(partes) + "."


def hubo_ausencia(ultima_presencia: datetime | None, ahora: datetime, minima: timedelta = AUSENCIA_MINIMA) -> bool:
    return ultima_presencia is not None and ahora - ultima_presencia >= minima


def describir_ausencia(desde: datetime, ahora: datetime) -> str:
    """'desde las 14:05' (hoy) o 'desde ayer 22:10' o 'desde el 15/12 22:10'."""
    if desde.date() == ahora.date():
        return f"desde las {desde:%H:%M}"
    if desde.date() == ahora.date() - timedelta(days=1):
        return f"desde ayer {desde:%H:%M}"
    return f"desde el {desde:%d/%m} {desde:%H:%M}"


def resumen_ausencia(pendientes: list[Tarea], habitos: list[Habito], marcas: dict[int, set[date]],
                     desde: datetime, ahora: datetime) -> ResumenAusencia | None:
    """
    None si no pasó nada que contar. Los eventos no cuentan (ya pasaron, no hay nada que hacer);
    los hábitos sí, si su hora cayó dentro de la ausencia y hoy les tocaba.
    """
    vencieron = sorted((t for t in pendientes if not t.es_evento and desde <= t.fecha <= ahora),
                       key=lambda t: t.fecha)
    antes = sum(1 for t in pendientes if not t.es_evento and t.fecha < desde)
    sin_marcar = []
    dia = ahora.date()
    for h in habitos:
        if h.hora is None or not toca(h, dia) or dia in marcas.get(h.id, set()):
            continue
        if desde <= datetime.combine(dia, h.hora) <= ahora:
            sin_marcar.append(h)
    if not vencieron and not sin_marcar:
        return None
    return ResumenAusencia(desde, vencieron, sorted(sin_marcar, key=lambda h: h.hora), antes)
