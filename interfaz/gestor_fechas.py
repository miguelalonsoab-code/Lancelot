"""
Une las fechas importantes con el resto de Lancelot (v3.29.2): eventos anuales de la base de datos, personas (ajuste
'personas', que sube al celular en el contexto), comandos y avisos. Vive aparte para que app.py no siga creciendo.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time

from config import COLORES
from nucleo.importantes import (DIAS_CERCA, aplicar_cambio, buscar_fecha, buscar_persona, clase_de, describir_dias,
                                describir_numero, detalle_aviso, ideas_pendientes, limpiar_persona, lista_fechas, persona_de,
                                proxima_fecha, resolver_nombre, titulo_de)
from nucleo.interprete import avisos_previos, normalizar
from interfaz.fechas import dia_largo


class GestorFechas:
    def __init__(self, asistente):
        self.a = asistente

    # ------------------------------------------------------------------ datos
    @property
    def personas(self) -> list[dict]:
        try:
            return json.loads(self.a.almacen.leer_ajuste("personas") or "[]")
        except ValueError:
            return []

    def cambiar(self, cambio: dict):
        """Un cambio desde la laptop (o desde una acción del celular). Ver nucleo.importantes.aplicar_cambio()."""
        self.a.almacen.guardar_ajuste("personas", json.dumps(aplicar_cambio(self.personas, cambio), ensure_ascii=False))
        self.a._cambio_local()

    def lista(self, hoy: date | None = None) -> list[dict]:
        eventos = [(t.id, t.visible, t.fecha) for t in self.a.almacen.pendientes() if t.es_evento and t.repeticion == "anual"]
        return lista_fechas(eventos, self.personas, hoy or date.today())

    def _nombre(self, texto: str) -> str:
        return resolver_nombre(texto, [p["nombre"] for p in self.personas] + [f["persona"] for f in self.lista() if f["persona"]])

    def adelantar_avisos(self):
        """
        Una sola vez: los cumpleaños que ya tenías anotados avisaban 7 y 1 días antes; ahora también 30. Los que
        cambiaste a mano («avísame 3 días antes») se quedan como los dejaste.
        """
        if self.a.almacen.leer_ajuste("avisos_un_mes"):
            return
        for t in self.a.almacen.pendientes():
            nuevos = avisos_previos(t.tipo, t.repeticion, None, t.titulo)
            if t.es_evento and t.repeticion == "anual" and t.anticipacion == "7,1" and nuevos != "7,1":
                self.a.almacen.editar(t.id, t.titulo, t.fecha, t.repeticion, anticipacion=nuevos)
        self.a.almacen.guardar_ajuste("avisos_un_mes", "1")

    # --------------------------------------------------------------- pantalla
    def mostrar(self, ahora: datetime):
        fechas = self.lista(ahora.date())
        self.a.panel.pantalla_fechas.mostrar(fechas, self.personas)
        self.a.panel.pantalla_hoy.mostrar_fechas([f for f in fechas if f["dias"] <= DIAS_CERCA])

    def abrir(self, persona: str | None = None):
        self.mostrar(datetime.now())
        self.a.panel.ver_fechas(persona)

    def cambiar_y_mostrar(self, cambio: dict):
        self.cambiar(cambio)
        self.a.refrescar()

    def agregar(self, d: dict) -> bool:
        """El formulario: {clase, nombre, dia, mes, anio}. Si la fecha ya estaba, solo se guarda el año."""
        pantalla, hoy = self.a.panel.pantalla_fechas, date.today()
        clase, anio = d["clase"], d.get("anio")
        nombre = limpiar_persona(d["nombre"]) if clase == "otra" else self._nombre(d["nombre"])
        dia = proxima_fecha(d["dia"], d["mes"], hoy)
        error = ("Escribe qué fecha es." if clase == "otra" and not nombre else
                 "Escribe de quién es." if clase == "cumple" and not nombre else
                 "Ese día no existe. Revisa el día y el mes." if not dia else
                 "Revisa el año." if anio and not 1900 <= anio <= hoy.year else "")
        ya = next((f for f in self.lista() if f["clase"] == clase and
                   normalizar(f["titulo"] if clase == "otra" else f["persona"]) == normalizar(nombre)), None)
        if not error and ya and not (anio and nombre and clase != "otra"):
            error = f"«{ya['titulo']}» ya está en tu lista."
        if error:
            pantalla.fallo(error)
            return False
        if anio and nombre and clase != "otra":
            self.cambiar({"nombre": nombre, "op": "anio", "clase": clase, "anio": anio})
        if ya:
            self.a.refrescar()
        else:
            titulo = titulo_de(clase, nombre)
            self.a.agregar(titulo, datetime.combine(dia, time(9)), "anual", "evento", avisos_previos("evento", "anual", None, titulo))
        pantalla.agregada()
        return True

    # --------------------------------------------------------------- comandos
    def decir_fecha(self, texto: str, por_voz: bool = False):
        """«¿cuándo es el cumpleaños de mamá?»"""
        f = buscar_fecha(texto, self.lista())
        if not f:
            ejemplo = titulo_de(clase_de(texto), persona_de(texto) or "mamá")
            self.a._responder("Fechas", f"No tengo esa fecha. Anótala así: «{ejemplo} el 5 de marzo».", "No tengo esa fecha anotada.", por_voz)
            return
        dia, numero = date.fromisoformat(f["fecha"]), describir_numero(f["clase"], f["numero"])
        self.a._responder(f["titulo"], f"{describir_dias(f['dias'])[:1].upper()}{describir_dias(f['dias'])[1:]} · {dia_largo(dia)}"
                          + (f" · {numero}" if numero else ""),
                          f"{f['titulo']}: {dia_largo(dia)}, {describir_dias(f['dias'])}" + (f". {numero}." if numero else "."), por_voz, 10)

    def anotar_idea(self, quien: str, idea: str, por_voz: bool = False):
        """«idea de regalo para mamá: una cartera». No la repite en voz alta: puede estar al lado."""
        nombre = self._nombre(quien)
        self.cambiar({"nombre": nombre, "op": "idea", "texto": idea})
        n = len(ideas_pendientes(buscar_persona(nombre, self.personas)))
        cuantas = f"{n} idea{'s' if n != 1 else ''}"
        falta = "" if any(f["persona"] == nombre for f in self.lista()) else \
            f"\nTodavía no sé su cumpleaños: «cumpleaños de {nombre} el 5 de marzo»."
        self.a.avisos.mostrar_mensaje("Idea guardada", f"Para {nombre} tienes {cuantas}.{falta}", [], COLORES["feliz"], 8, False, dibujo="regalo")
        if por_voz:
            self.a.voz.decir(f"Guardada. Para {nombre} tienes {cuantas}.")
        self.a.refrescar()

    def ver_ideas(self, quien: str, por_voz: bool = False):
        nombre = self._nombre(quien)
        self.abrir(nombre)
        if por_voz:
            n = len(ideas_pendientes(buscar_persona(nombre, self.personas)))
            self.a.voz.decir(f"Tienes {n} idea{'s' if n != 1 else ''}. Te las muestro en la pantalla." if n else "Todavía no tienes ideas.")

    def detalle(self, tarea, ahora: datetime) -> str:
        """Lo que se suma al aviso anticipado de un cumpleaños: cuántos cumple y cuántas ideas tienes (no cuáles)."""
        if tarea.repeticion != "anual":
            return ""
        return detalle_aviso(tarea.titulo, self.personas, tarea.fecha.date(), (tarea.fecha.date() - ahora.date()).days)
