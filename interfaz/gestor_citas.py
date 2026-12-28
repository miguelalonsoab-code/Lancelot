"""
Une las citas (v3.29.3) con el resto de Lancelot: tus horas libres, la IA del servidor, los eventos que se anotan y el
ajuste 'citas', que sube al celular en el contexto. La lógica está en nucleo/citas.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from config import COLORES
from nucleo.citas import MINIMO, aplicar_citas, cita_de, momentos, motivo, planes_de_base, tareas_de, titulos_de, ya_hicieron

DIAS_POR_DELANTE = 14


class GestorCitas:
    def __init__(self, asistente):
        self.a = asistente
        self.pedido: tuple[str, str] | None = None       # (desde, hasta) de los planes que se esperan

    def conectar(self):
        p = self.a.panel.pantalla_citas
        p.guardar_prefs.connect(lambda d: self.cambiar_y_mostrar({"op": "prefs", "prefs": d}))
        p.proponer.connect(self.proponer)
        p.elegir.connect(self.elegir)
        p.quitar.connect(self.quitar)
        self.a.panel.citas_pedidas.connect(lambda: self.mostrar(datetime.now()))
        if self.a.nube:
            self.a.nube.planes_listos.connect(self.al_llegar)

    # ------------------------------------------------------------------ datos
    @property
    def estado(self) -> dict:
        try:
            guardado = json.loads(self.a.almacen.leer_ajuste("citas") or "null")
        except ValueError:
            guardado = None
        return aplicar_citas(guardado, {"op": ""})        # completa lo que falte

    def cambiar(self, cambio: dict):
        """Un cambio desde la laptop (o desde una acción del celular). Ver nucleo.citas.aplicar_citas()."""
        self.a.almacen.guardar_ajuste("citas", json.dumps(aplicar_citas(self.estado, cambio), ensure_ascii=False))
        self.a._cambio_local()

    def cambiar_y_mostrar(self, cambio: dict):
        self.cambiar(cambio)
        self.a.refrescar()

    def ratos(self, ahora: datetime) -> list[dict]:
        """Los próximos ratos libres en que cabe una cita, según tu horario y lo que ya tienes anotado."""
        libres = []
        for i in range(DIAS_POR_DELANTE):
            libres += self.a.horas_libres(ahora.date() + timedelta(days=i), ahora, MINIMO)
        return momentos(libres)

    def _evento(self, cita: dict):
        """El evento pendiente de esa cita (aunque lo hayas movido de día), o None si ya no está."""
        suyos = [t for t in self.a.almacen.pendientes() if t.es_evento and t.titulo == titulos_de(cita)[0]]
        return next((t for t in suyos if f"{t.fecha:%Y-%m-%d %H:%M}" == cita["inicio"]), suyos[0] if suyos else None)

    def proximas(self) -> list[dict]:
        con_evento = [(c, self._evento(c)) for c in self.estado["lista"]]
        return sorted(({**c, "cuando": f"{t.fecha:%Y-%m-%d %H:%M}"} for c, t in con_evento if t), key=lambda c: c["cuando"])

    # --------------------------------------------------------------- pantalla
    def mostrar(self, ahora: datetime):
        """En cada refresco. Buscar los ratos libres de 14 días solo hace falta si la página está a la vista."""
        if self.a.panel.pantalla_citas.isVisible():
            self.a.panel.pantalla_citas.mostrar(self.estado["prefs"], self.ratos(ahora), self.proximas())

    def abrir(self):
        self.a.panel.ver_citas()

    # ----------------------------------------------------------------- planes
    def proponer(self, desde: str, hasta: str):
        estado = self.estado
        self.pedido = (desde, hasta)
        self.a.panel.pantalla_citas.pensando(desde[:10])
        if not self.a.nube:
            self.al_llegar(desde, None)
            return
        prefs = {k: v for k, v in estado["prefs"].items() if k not in ("con", "ya")}      # el nombre no sale de aquí
        self.a.nube.pedir_planes({"desde": desde, "hasta": hasta, "prefs": prefs, "ya": ya_hicieron(estado),
                                  "motivo": motivo(self.a.fechas.lista(), estado["prefs"]["con"], desde[:10])})

    def al_llegar(self, desde: str, planes: list[dict] | None):
        if not self.pedido or self.pedido[0] != desde:
            return                                       # la respuesta de un pedido anterior
        inicio, hasta = (datetime.strptime(x, "%Y-%m-%d %H:%M") for x in self.pedido)
        self.pedido = None
        self.a.panel.pantalla_citas.mostrar_planes(planes or planes_de_base(self.estado["prefs"], inicio, hasta), desde[:10], bool(planes))

    def elegir(self, plan: dict, dia: str, sorpresa: bool):
        """Anota el evento y los preparativos, y recuerda la cita para no proponerla otra vez."""
        ahora, cita = datetime.now(), cita_de(plan, dia, sorpresa)
        if datetime.strptime(cita["inicio"], "%Y-%m-%d %H:%M") <= ahora:
            self.a.avisos.mostrar_mensaje("Citas", "Esa hora ya pasó. Pide planes para otro rato.", [], COLORES["alerta"], 8, False)
            return
        self.cambiar({"op": "agregar", "cita": cita})
        tareas = tareas_de(cita, ahora)
        for t in tareas:
            self.a.agregar(t["titulo"], datetime.strptime(t["fecha"], "%Y-%m-%d %H:%M"), None, t["tipo"], t["anticipacion"], t["duracion"])
        self.a.panel.pantalla_citas.anotada()
        n = len(tareas) - 1
        texto = "Ya está en tu calendario" + (f", con {n} preparativo{'s' if n > 1 else ''} antes." if n else ".")
        if sorpresa:
            texto += "\nEn tus listas y avisos sale «Pendiente privado». Para ver qué es, tócala con el lápiz."
        self.a.avisos.mostrar_mensaje("Sorpresa anotada" if sorpresa else "Cita anotada", texto, [], COLORES["feliz"], 10, False, dibujo="corazon")

    def quitar(self, inicio: str):
        """Quita la cita de la lista, su evento y los preparativos que sigan pendientes."""
        cita = next((c for c in self.estado["lista"] if c["inicio"] == inicio), None)
        if not cita:
            return
        evento, previas = self._evento(cita), titulos_de(cita)[1:]
        for t in [*([evento] if evento else []), *(t for t in self.a.almacen.pendientes() if t.titulo in previas)]:
            self.a.eliminar(t.id)
        self.cambiar_y_mostrar({"op": "quitar", "inicio": inicio})
