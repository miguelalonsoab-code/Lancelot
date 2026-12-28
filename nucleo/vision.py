"""
Visión board (v3.29): tus metas del año, enlazadas a los hábitos y tareas que las mueven.

Cada meta lleva las cuatro partes del método WOOP (Gabriele Oettingen): deseo, resultado, obstáculo y un plan
«si pasa X, entonces hago Y». Imaginar solo el resultado se siente bien pero baja el esfuerzo; por eso la app
también pregunta qué te frena y qué harás.

Lógica pura (sin Qt ni SQLite):

    inferir_area()          «Aprobar el ciclo» -> estudios
    avance()                0–100 según lo que hiciste, o None si la meta no tiene nada enlazado
    proximo_paso()          la tarea o el hábito que toca primero
    avanzo_esta_semana()    ¿marcaste algo de esa meta desde el lunes?
    elegir_meta_del_dia()   rota cada mañana, salvo que hayas fijado una
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from nucleo.almacen import Tarea
from nucleo.habitos import Habito, toca
from nucleo.interprete import normalizar, titulo_visible

AREAS = ("estudios", "salud", "trabajo", "personal")
NOMBRE_AREA = {"estudios": "Estudios", "salud": "Salud", "trabajo": "Trabajo", "personal": "Personal"}
MAXIMO_METAS = 8                # activas a la vez: si todo es prioridad, nada lo es
DIAS_CONSTANCIA = 30            # el avance de un hábito mira los últimos 30 días

# Raíces sobre el texto normalizado; la primera área que aparece gana. Lo demás es «personal».
_RAICES = (
    ("trabajo", ("practicas", "trabajo", "empleo", "sueldo", "ascen", "curriculum", "cv", "entrevista", "negocio")),
    ("estudios", ("ciclo", "curso", "examen", "tesis", "universidad", "upn", "estudi", "aprob", "ingles", "titul",
                  "carrera", "certific")),
    ("salud", ("dorm", "peso", "gimnas", "ejercic", "salud", "correr", "comida", "dieta", "medit", "fumar",
               "entren")),
)


@dataclass
class Meta:
    titulo: str
    area: str = "personal"
    deseo: str = ""
    resultado: str = ""
    obstaculo: str = ""
    plan_si: str = ""                # «a las 22:30 sigo en la laptop»
    plan_entonces: str = ""          # «guardo y la cierro»
    fecha: date | None = None        # para cuándo
    imagen: str | None = None        # nombre del archivo dentro de la carpeta vision/
    cumplida: date | None = None
    creada: date = field(default_factory=date.today)
    id: int | None = None

    @property
    def activa(self) -> bool:
        return self.cumplida is None

    @property
    def plan(self) -> str:
        """'Si a las 22:30 sigo en la laptop, entonces guardo y la cierro.' ('' si falta el entonces)."""
        entonces = self.plan_entonces.strip().rstrip(".")
        if not entonces:
            return ""
        si = self.plan_si.strip().rstrip(".,")
        return f"Si {_minuscula(si)}, entonces {_minuscula(entonces)}." if si else f"{entonces[0].upper()}{entonces[1:]}."


@dataclass
class Paso:
    """Lo próximo que mueve la meta."""
    titulo: str
    cuando: datetime
    tipo: str                        # 'habito' | 'tarea'
    con_hora: bool = True


def _minuscula(texto: str) -> str:
    """'Sigo en la laptop' -> 'sigo en la laptop', sin estropear siglas ('UPN…')."""
    return texto[0].lower() + texto[1:] if len(texto) > 1 and not texto[1].isupper() else texto


def limpiar_plan(si: str, entonces: str) -> tuple[str, str]:
    """Quita el «si» y el «entonces» si los escribiste tú también (el formulario ya los pone)."""
    si = re.sub(r"^\s*si\s+", "", si.strip(), flags=re.I)
    entonces = re.sub(r"^\s*entonces,?\s+", "", entonces.strip(), flags=re.I)
    return si.rstrip(" ,."), entonces.rstrip(" .")


def anio_vision(hoy: date) -> int:
    """El año del tablero: en diciembre ya se piensa en el que viene."""
    return hoy.year + (1 if hoy.month == 12 else 0)


def inferir_area(titulo: str) -> str:
    palabras = normalizar(titulo).split()
    for area, raices in _RAICES:
        if any(p.startswith(r) for p in palabras for r in raices):
            return area
    return "personal"


def leer_metas(texto: str) -> list[str]:
    """Una meta por línea, sin viñetas, líneas vacías ni repetidas."""
    salida, vistas = [], set()
    for linea in texto.splitlines():
        t = re.sub(r"\s+", " ", re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", linea)).strip()
        if t and normalizar(t) not in vistas:
            vistas.add(normalizar(t))
            salida.append(t[0].upper() + t[1:])
    return salida


def constancia(h: Habito, hechos: set[date], hoy: date) -> float:
    """
    0..1: días cumplidos de los que tocaban en los últimos 30. Se compara contra el mes entero aunque el hábito
    sea nuevo: así el anillo se llena de a poco y no marca 100 % por un solo día.
    """
    dias = [hoy - timedelta(days=i) for i in range(DIAS_CONSTANCIA)]
    tocan = [d for d in dias if d.weekday() in h.dias]
    return min(1.0, sum(1 for d in tocan if d in hechos) / len(tocan)) if tocan else 0.0


def avance(meta: Meta, habitos: list[Habito], tareas: list[Tarea], marcas: dict[int, set[date]], hoy: date) -> int | None:
    """
    Promedio de lo enlazado: cada hábito aporta su constancia del mes y cada tarea, todo o nada.
    None = no hay nada enlazado (no se inventa un número). Una meta cumplida vale 100.
    """
    if not meta.activa:
        return 100
    partes = [constancia(h, marcas.get(h.id, set()), hoy) for h in habitos]
    partes += [1.0 if t.estado == "hecha" else 0.0 for t in tareas]
    return int(100 * sum(partes) / len(partes) + 0.5) if partes else None


def proximo_paso(habitos: list[Habito], tareas: list[Tarea], marcas: dict[int, set[date]], ahora: datetime) -> Paso | None:
    """Lo más cercano: una tarea vencida va primero; un hábito ya marcado hoy cuenta para su próximo día."""
    pasos = [Paso(titulo_visible(t.titulo), t.fecha, "tarea") for t in tareas if t.estado == "pendiente"]
    for h in habitos:
        hechos = marcas.get(h.id, set())
        for i in range(8):
            dia = ahora.date() + timedelta(days=i)
            if toca(h, dia) and dia not in hechos:
                pasos.append(Paso(h.nombre, datetime.combine(dia, h.hora or time(23, 59)), "habito", h.hora is not None))
                break
    return min(pasos, key=lambda p: p.cuando, default=None)


def avanzo_esta_semana(habitos: list[Habito], completadas: list[date], marcas: dict[int, set[date]], hoy: date) -> bool:
    """completadas: los días en que cerraste las tareas de esa meta."""
    lunes = hoy - timedelta(days=hoy.weekday())
    return (any(lunes <= d <= hoy for h in habitos for d in marcas.get(h.id, ()))
            or any(lunes <= d <= hoy for d in completadas))


def elegir_meta_del_dia(metas: list[Meta], hoy: date, guardada: tuple[date, int] | None = None,
                        fijada: int | None = None, saltar: bool = False) -> Meta | None:
    """
    guardada: (día, id) de la última que se mostró. El mismo día se mantiene; al día siguiente pasa a la que sigue
    en orden, así ninguna queda olvidada. fijada: la que elegiste tú, gana siempre. saltar: «Otra meta».
    """
    activas = sorted((m for m in metas if m.activa), key=lambda m: m.id or 0)
    if not activas:
        return None
    if fijada is not None and not saltar:
        elegida = next((m for m in activas if m.id == fijada), None)
        if elegida:
            return elegida
    if guardada is None:
        return activas[0]
    dia, id_ = guardada
    if dia == hoy and not saltar:
        misma = next((m for m in activas if m.id == id_), None)
        if misma:
            return misma
    return next((m for m in activas if m.id > id_), activas[0])
