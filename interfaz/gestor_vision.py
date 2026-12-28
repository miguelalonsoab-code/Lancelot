"""
La visión board por dentro (v3.29): une la base de datos (Almacen), la lógica (nucleo/vision.py) y la pantalla
(interfaz/vision.py). Vive aparte de app.py, como avisos.py o asistente_voz.py.
"""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from config import COLORES
from interfaz.tema import ZAFIRO
from interfaz.vision import EXTENSIONES, Ficha, guardar_foto
from nucleo.habitos import describir_racha, racha
from nucleo.interprete import describir_atraso, describir_fecha, normalizar
from nucleo.vision import (MAXIMO_METAS, Meta, Paso, anio_vision, avance, avanzo_esta_semana, elegir_meta_del_dia,
                           inferir_area, proximo_paso)

log = logging.getLogger("lancelot")
MAX_TAREAS_MENU = 15


class GestorVision:
    def __init__(self, asistente):
        self.a = asistente
        self.carpeta: Path = asistente.ruta_bd.parent / "vision"
        p = asistente.panel.pantalla_vision
        p.guardar.connect(self.guardar)
        p.guardar_varias.connect(self.guardar_varias)
        p.borrar.connect(self.borrar)
        p.cumplir.connect(self.cumplir)
        p.fijar.connect(self.fijar)
        p.enlazar.connect(self.enlazar)
        p.foto_pedida.connect(self.elegir_foto)
        p.foto_soltada.connect(self.poner_foto)
        p.foto_quitada.connect(lambda id_: self.poner_foto(id_, None))
        asistente.panel.pantalla_hoy.fijar_meta.connect(self.fijar)
        asistente.panel.pantalla_hoy.otra_meta.connect(lambda: self.meta_del_dia(saltar=True) and self.a.refrescar())

    # ------------------------------------------------------------------ meta del día
    @property
    def fijada(self) -> int | None:
        valor = self.a.almacen.leer_ajuste("vision_fijada")
        return int(valor) if valor and valor.isdigit() else None

    def _guardada(self) -> tuple[date, int] | None:
        try:
            d = json.loads(self.a.almacen.leer_ajuste("vision_dia") or "null")
            return (date.fromisoformat(d["dia"]), int(d["id"])) if d else None
        except (ValueError, KeyError, TypeError):
            return None

    def meta_del_dia(self, hoy: date | None = None, saltar: bool = False) -> Meta | None:
        """La fijada, o la que toca hoy. Lo elegido se guarda: todo el día es la misma y mañana sigue la próxima."""
        hoy = hoy or date.today()
        guardada, fijada = self._guardada(), self.fijada
        m = elegir_meta_del_dia(self.a.almacen.metas(), hoy, guardada, fijada, saltar)
        if m and m.id != fijada and (hoy, m.id) != guardada:
            self.a.almacen.guardar_ajuste("vision_dia", json.dumps({"dia": hoy.isoformat(), "id": m.id}))
        return m

    def fijar(self, id_: int, si: bool):
        self.a.almacen.guardar_ajuste("vision_fijada", str(id_) if si else "")
        self.a.refrescar()

    # ------------------------------------------------------------------ pantalla
    def mostrar(self, ahora: datetime):
        """Se llama en cada refresco: arma las fichas y las manda al tablero y a la tarjeta de Hoy."""
        al, hoy = self.a.almacen, ahora.date()
        del_dia, fijada = self.meta_del_dia(hoy), self.fijada
        habitos = {h.id: h for h in al.habitos()}
        tareas, enlaces, marcas = al.tareas_enlazadas(), al.enlaces(), self.a.marcas_recientes(hoy)
        fichas, avanzaron = [], 0
        for m in al.metas():
            e = enlaces.get(m.id, {"habito": [], "tarea": []})
            hs = [habitos[i] for i in e["habito"] if i in habitos]
            ts = [tareas[i] for i in e["tarea"] if i in tareas]
            paso = proximo_paso(hs, [t for t, _ in ts], marcas, ahora)
            if m.activa and avanzo_esta_semana(hs, [d for _, d in ts if d], marcas, hoy):
                avanzaron += 1
            fichas.append(Ficha(
                m, avance(m, hs, [t for t, _ in ts], marcas, hoy), paso.titulo if paso else "",
                self._cuando(paso, ahora) if paso else "", str(self.carpeta / m.imagen) if m.imagen else "",
                [(h.id, h.nombre, describir_racha(racha(h, marcas.get(h.id, set()), hoy))) for h in hs],
                [(t.id, t.visible, "" if t.estado == "hecha" else describir_fecha(t.fecha, ahora), t.estado == "hecha")
                 for t, _ in ts],
                bool(del_dia) and m.id == del_dia.id, m.activa and m.id == fijada))
        sugeridas = al.ids_sugeridas()
        libres = [(t.id, t.visible) for t in al.pendientes()             # las que se repiten nunca quedan «hechas»
                  if not t.es_evento and not t.repeticion and t.id not in sugeridas][:MAX_TAREAS_MENU]
        self.a.panel.pantalla_vision.mostrar(fichas, [(h.id, h.nombre) for h in habitos.values()], libres,
                                             anio_vision(hoy), avanzaron)
        self.a.panel.pantalla_hoy.mostrar_meta(next((f for f in fichas if f.del_dia), None),
                                               sum(1 for f in fichas if f.meta.activa) > 1)

    @staticmethod
    def _cuando(paso: Paso, ahora: datetime) -> str:
        if paso.tipo == "tarea" and paso.cuando <= ahora:
            return describir_atraso(paso.cuando, ahora)
        if not paso.con_hora:
            return {0: "hoy", 1: "mañana"}.get((paso.cuando.date() - ahora.date()).days, f"el {paso.cuando:%d/%m}")
        return describir_fecha(paso.cuando, ahora)

    # ------------------------------------------------------------------ cambios
    def _buscar(self, id_: int) -> Meta | None:
        return next((m for m in self.a.almacen.metas() if m.id == id_), None)

    def _lleno(self, nuevas: int = 1) -> bool:
        activas = sum(1 for m in self.a.almacen.metas() if m.activa)
        if activas + nuevas <= MAXIMO_METAS:
            return False
        self._decir("Ya son muchas metas", f"Tienes {activas} activas y el máximo es {MAXIMO_METAS}. Cumple o borra una "
                    "para agregar otra: con pocas se avanza más.")
        return True

    def _decir(self, cabecera: str, texto: str, dibujo: str = "montana", color: str | None = None, segundos: int = 8):
        self.a.avisos.mostrar_mensaje(cabecera, texto, [], color or COLORES["tranquilo"], segundos, False, dibujo=dibujo)

    def guardar(self, m: Meta):
        if m.id is None and self._lleno():
            return                                       # el formulario queda abierto con lo que escribiste
        m = self.a.almacen.guardar_meta(m)
        self.a.refrescar()
        self.a.panel.pantalla_vision.ver_meta(m.id)

    def guardar_varias(self, metas: list[Meta]):
        if self._lleno(len(metas)):
            return
        for m in metas:
            self.a.almacen.guardar_meta(m)
        self.a.refrescar()
        self.a.cara.celebrar()
        self._decir("Tu visión está lista", f"{len(metas)} meta{'s' if len(metas) != 1 else ''}. Ábrelas para enlazar los hábitos "
                    "y tareas que las mueven, y ponerles su foto.")

    def nueva_por_texto(self, titulo: str, por_voz: bool = False) -> Meta | None:
        """«nueva meta: aprobar el ciclo»: la anota con su área y abre el formulario para completar el WOOP."""
        titulo = " ".join(titulo.split())[:80]
        if not titulo:
            return None
        titulo = titulo[0].upper() + titulo[1:]
        if any(normalizar(m.titulo) == normalizar(titulo) for m in self.a.almacen.metas() if m.activa):
            self.a._responder("Ya la tenías", f"«{titulo}» ya está en tu visión.", None, por_voz)
            return None
        if self._lleno():
            return None
        m = self.a.almacen.guardar_meta(Meta(titulo, inferir_area(titulo)))
        self.a.refrescar()
        if por_voz:
            self.a.voz.decir(f"Anoté tu meta: {titulo}. Cuando puedas, dime en el panel qué te frena.")
        self.a.panel.ver_vision(m.id)
        self.a.panel.pantalla_vision.editar(m)
        return m

    def borrar(self, id_: int):
        m = self._buscar(id_)
        if not m:
            return
        self.a.almacen.borrar_meta(id_)
        self._borrar_archivo(m.imagen)
        if self.fijada == id_:
            self.a.almacen.guardar_ajuste("vision_fijada", "")
        self.a.panel.pantalla_vision.ver_lista()
        self.a.refrescar()

    def cumplir(self, id_: int, cumplida: bool):
        m = self._buscar(id_)
        if not m or (not cumplida and self._lleno()):
            return
        self.a.almacen.guardar_meta(replace(m, cumplida=date.today() if cumplida else None))
        if cumplida and self.fijada == id_:
            self.a.almacen.guardar_ajuste("vision_fijada", "")
        self.a.refrescar()
        if cumplida:
            self.a.cara.celebrar()
            self._decir("Meta cumplida", f"{m.titulo}\nQueda en tu visión, para que veas hasta dónde llegaste.", "check",
                        ZAFIRO["exito"])
            log.info("meta %s cumplida", id_)

    def enlazar(self, meta: int, tipo: str, ref: int, si: bool):
        self.a.almacen.enlazar(meta, tipo, ref, si)
        self.a.refrescar()

    # ------------------------------------------------------------------ fotos
    def elegir_foto(self, id_: int):
        ruta, _ = QFileDialog.getOpenFileName(self.a.panel, "Foto de la meta", str(Path.home()),
                                              f"Imágenes ({' '.join('*' + e for e in EXTENSIONES)})")
        if ruta:
            self.poner_foto(id_, ruta)

    def poner_foto(self, id_: int, origen: str | None):
        m = self._buscar(id_)
        if not m:
            return
        nombre = None
        if origen:
            try:
                nombre = guardar_foto(origen, self.carpeta, id_)
            except OSError:
                log.exception("no se pudo guardar la foto de la meta")
            if not nombre:
                self._decir("No pude abrir esa foto", "Prueba con un archivo JPG, PNG o WEBP.", "imagen", COLORES["pendiente"])
                return
        self.a.almacen.guardar_meta(replace(m, imagen=nombre))
        self._borrar_archivo(m.imagen)
        self.a.refrescar()

    def _borrar_archivo(self, nombre: str | None):
        if nombre:
            try:
                (self.carpeta / nombre).unlink(missing_ok=True)
            except OSError:                              # Windows: el archivo está abierto en otro programa
                log.info("no se pudo borrar %s", nombre)

    # ------------------------------------------------------------------ comandos
    def abrir(self, por_voz: bool = False):
        """«mis metas»: el tablero; si todavía no hay ninguna, las tres preguntas."""
        self.a.refrescar()
        self.a.panel.ver_vision()
        metas = [m for m in self.a.almacen.metas() if m.activa]
        if not self.a.almacen.metas():
            self.a.panel.pantalla_vision.empezar_guia()
        if por_voz:
            hoy = self.meta_del_dia()
            self.a.voz.decir(f"Tienes {len(metas)} meta{'s' if len(metas) != 1 else ''}. La de hoy es: {hoy.titulo}." if hoy
                             else "Todavía no tienes metas. Escribe qué quieres lograr y armamos tu visión.")

    def decir_del_dia(self, por_voz: bool = False, saltar: bool = False):
        """«mi meta de hoy», y «Otra meta» del saludo."""
        m = self.meta_del_dia(saltar=saltar)
        if not m:
            self.a._responder("Tu meta de hoy", "Todavía no tienes metas. Escribe «mis metas» para empezar.", None, por_voz)
            return
        self.a.avisos.mostrar_mensaje("Tu meta de hoy", m.titulo, self.botones(), COLORES["tranquilo"], 12, False,
                                      dibujo="montana", detalle=m.plan or m.resultado)
        if por_voz:
            self.a.voz.decir(f"Tu meta de hoy es: {m.titulo}. {m.plan}".strip())
        self.a.refrescar()

    def botones(self) -> list[tuple[str, str]]:
        """Para el saludo y «mi meta de hoy»: «Otra meta» solo si hay otra y no fijaste una."""
        activas = sum(1 for m in self.a.almacen.metas() if m.activa)
        return [("Entendido", "cerrar")] + ([("Otra meta", "otra_meta")] if activas > 1 and self.fijada is None else [])
