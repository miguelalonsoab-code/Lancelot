"""
Sección «Fechas» del panel (v3.29.2): cumpleaños y aniversarios del más cercano al más lejano, y las ideas de regalo
de cada persona. Solo dibuja y avisa con señales; los datos los arma interfaz/gestor_fechas.py.

Las ideas están escondidas hasta que tocas «N ideas»: esa persona puede estar mirando tu pantalla.
"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSpinBox, QVBoxLayout, QWidget)

from interfaz.iconos import icono
from interfaz.tema import ZAFIRO as Z, familia
from nucleo.estadisticas import DIAS_LARGOS
from nucleo.importantes import CLASES, describir_dias, describir_numero

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]
EJEMPLO = {"cumple": "Mamá", "aniversario": "Con quién (opcional)", "otra": "Renovar el DNI"}

ANCHO_UNA_FILA = 480            # por debajo, los botones de cada fecha bajan a su propia fila

ESTILO = f"""
QScrollArea, #lienzo_fechas {{ background: transparent; border: none; }}
#lienzo_fechas QLabel {{ background: transparent; }}
#f_caja {{ background: {Z['superficie']}; border: 1px solid {Z['linea']}; border-radius: 16px; }}
#f_caja[cerca="true"] {{ border-color: {Z['acento']}; }}
#f_ideas {{ background: {Z['superficie_alta']}; border: none; border-radius: 12px; }}
#f_marco {{ background: transparent; }}
#f_sobre {{ font-size: 11px; font-weight: 700; letter-spacing: 1px; color: {Z['tinta_suave']}; }}
#f_titulo {{ font-size: 15px; font-weight: 700; }}
#f_dia {{ font-family: {familia(False)}; font-size: 20px; font-weight: 700; }}
#f_mono {{ font-family: {familia(False)}; font-size: 11px; color: {Z['tinta_suave']}; }}
#f_suave {{ color: {Z['tinta_suave']}; font-size: 12px; }}
#f_error {{ color: {Z['peligro']}; font-size: 12px; font-weight: 600; }}
#f_boton {{ border-radius: 16px; padding: 0 12px; font-size: 12px; min-height: 32px; max-height: 32px; }}
#f_mini {{ border: none; border-radius: 14px; padding: 0; }}
#f_dada {{ border: 1.5px solid {Z['linea_fuerte']}; border-radius: 11px; padding: 0; background: transparent; }}
#f_dada:hover {{ border-color: {Z['acento_tinta']}; }}
#f_dada:checked {{ background: {Z['acento']}; border-color: {Z['acento']}; }}
#f_ideas QLineEdit {{ background: {Z['superficie']}; }}
"""


def dia_largo(f: date) -> str:
    """'lunes 18 de enero'"""
    return f"{DIAS_LARGOS[f.weekday()]} {f.day} de {MESES[f.month - 1]}"


def _boton(dibujo: str, ayuda: str) -> QPushButton:
    b = QPushButton("", objectName="f_mini", cursor=Qt.PointingHandCursor, toolTip=ayuda)
    b.setIcon(icono(dibujo, Z["tinta_suave"], 16))
    b.setAccessibleName(ayuda)
    b.setFixedSize(28, 28)
    return b


class PantallaFechas(QScrollArea):
    agregar = Signal(dict)              # {clase, nombre, dia, mes, anio}
    persona = Signal(dict)              # un cambio de nucleo.importantes.aplicar_cambio()
    editar = Signal(int)                # id del evento
    borrar = Signal(int)
    ver_citas = Signal()                # v3.29.3

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(ESTILO)
        lienzo = QWidget(objectName="lienzo_fechas")
        self.setWidget(lienzo)
        capa = QVBoxLayout(lienzo)
        capa.setContentsMargins(0, 4, 0, 8)
        capa.setSpacing(10)
        self.b_citas = QPushButton("Planear una cita", objectName="f_boton", cursor=Qt.PointingHandCursor)      # v3.29.3
        self.b_citas.setIcon(icono("corazon", Z["acento_tinta"], 14))
        self.b_citas.clicked.connect(lambda: self.ver_citas.emit())
        capa.addWidget(self.b_citas, 0, Qt.AlignLeft)
        self.capa_lista = QVBoxLayout()
        self.capa_lista.setSpacing(10)
        capa.addLayout(self.capa_lista)

        caja = QFrame(objectName="f_caja")
        c = QVBoxLayout(caja)
        c.setContentsMargins(16, 14, 16, 14)
        c.setSpacing(8)
        c.addWidget(QLabel("AGREGAR UNA FECHA", objectName="f_sobre"))
        rejilla = QGridLayout()
        rejilla.setSpacing(8)
        self.c_clase = QComboBox()
        for clave, texto in CLASES.items():
            self.c_clase.addItem(texto, clave)
        self.c_nombre = QLineEdit(maxLength=40, placeholderText=EJEMPLO["cumple"])
        self.c_dia = QSpinBox(minimum=1, maximum=31, buttonSymbols=QSpinBox.NoButtons)
        self.c_mes = QComboBox()
        self.c_mes.addItems([m.capitalize() for m in MESES])
        self.c_anio = QLineEdit(placeholderText="Año (opcional)", maxLength=4)
        self.c_anio.setValidator(QIntValidator(1, 9999, self))
        for w, nombre in ((self.c_clase, "Qué fecha es"), (self.c_nombre, "De quién"), (self.c_dia, "Día"), (self.c_mes, "Mes"),
                          (self.c_anio, "Año, opcional")):
            w.setAccessibleName(nombre)
            w.setMinimumWidth(48)
        self.c_clase.currentIndexChanged.connect(self._segun_clase)
        rejilla.addWidget(self.c_clase, 0, 0, 1, 2)
        rejilla.addWidget(self.c_nombre, 0, 2, 1, 2)
        rejilla.addWidget(self.c_dia, 1, 0)
        rejilla.addWidget(self.c_mes, 1, 1)
        rejilla.addWidget(self.c_anio, 1, 2)
        self.b_agregar = QPushButton("Agregar", objectName="agregar", cursor=Qt.PointingHandCursor)
        self.b_agregar.clicked.connect(self._al_agregar)
        for campo in (self.c_nombre, self.c_anio):
            campo.returnPressed.connect(self._al_agregar)
        rejilla.addWidget(self.b_agregar, 1, 3)
        for columna, peso in enumerate((1, 2, 2, 2)):
            rejilla.setColumnStretch(columna, peso)
        c.addLayout(rejilla)
        self.error = QLabel(objectName="f_error", wordWrap=True)
        self.error.hide()
        c.addWidget(self.error)
        c.addWidget(QLabel("Los cumpleaños y aniversarios avisan 30, 7 y 1 días antes, y ese día.", objectName="f_suave", wordWrap=True))
        capa.addWidget(caja)
        capa.addStretch()
        hoy = date.today()
        self.c_dia.setValue(hoy.day)
        self.c_mes.setCurrentIndex(hoy.month - 1)
        self.fechas: list[dict] = []
        self.personas: list[dict] = []
        self.abierta: str | None = None                # la persona cuyas ideas se ven
        self.entrada_idea: QLineEdit | None = None
        self.textos: list[str] = []                    # lo que se lee en cada fila (para las pruebas)
        self._pintado = None
        self.angosta = False
        self._pintar()

    # ------------------------------------------------------------- formulario
    def _segun_clase(self):
        clase = self.c_clase.currentData()
        self.c_nombre.setPlaceholderText(EJEMPLO[clase])
        self.c_anio.setEnabled(clase != "otra")

    def _al_agregar(self):
        self.error.hide()
        self.agregar.emit({"clase": self.c_clase.currentData(), "nombre": self.c_nombre.text(), "dia": self.c_dia.value(),
                           "mes": self.c_mes.currentIndex() + 1,
                           "anio": int(self.c_anio.text() or 0) or None if self.c_anio.isEnabled() else None})

    def fallo(self, texto: str):
        self.error.setText(texto)
        self.error.show()

    def agregada(self):
        self.error.hide()
        self.c_nombre.clear()
        self.c_anio.clear()

    # ------------------------------------------------------------------ lista
    def mostrar(self, fechas: list[dict], personas: list[dict]):
        """Se llama en cada refresco: solo redibuja si algo cambió, para no borrar la idea que estás escribiendo."""
        self.fechas, self.personas = fechas, personas
        self._pintar()

    def abrir_ideas(self, nombre: str | None):
        self.abierta = nombre
        self._pintar()
        if self.entrada_idea:
            self.entrada_idea.setFocus()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if (self.viewport().width() < ANCHO_UNA_FILA) != self.angosta:
            self._pintar()

    def _pintar(self):
        self.angosta = self.viewport().width() < ANCHO_UNA_FILA
        foto = (repr(self.fechas), repr(self.personas), self.abierta, self.angosta)
        if foto == self._pintado:
            return
        self._pintado = foto
        escrito = self.entrada_idea.text() if self.entrada_idea else ""
        de_quien = self.entrada_idea.property("persona") if self.entrada_idea else None
        self.entrada_idea = None
        while self.capa_lista.count():
            w = self.capa_lista.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.textos = []
        for f in self.fechas:
            self._fila(f)
        con_fecha = {f["persona"] for f in self.fechas}
        sueltas = [p["nombre"] for p in self.personas if p["nombre"] not in con_fecha]
        if self.abierta and self.abierta not in con_fecha and self.abierta not in sueltas:
            sueltas.append(self.abierta)                  # «ideas para Sofía», que todavía no tiene nada anotado
        for nombre in sueltas:
            self._fila({"id": None, "titulo": nombre, "persona": nombre})
        if not self.textos:
            self.capa_lista.addWidget(QLabel(
                "Anota aquí los cumpleaños y aniversarios que no quieres olvidar. Durante el año, cuando alguien diga qué le "
                "gusta, escribe «idea de regalo para mamá: una cartera» y la guardo para cuando llegue su día.",
                objectName="f_suave", wordWrap=True))
        if self.entrada_idea and de_quien == self.entrada_idea.property("persona"):
            self.entrada_idea.setText(escrito)

    def _fila(self, f: dict):
        caja = QFrame(objectName="f_caja")
        caja.setProperty("cerca", f.get("dias", 999) <= 30)
        c = QVBoxLayout(caja)
        c.setContentsMargins(16, 12, 12, 12)
        c.setSpacing(10)
        fila = QHBoxLayout()
        fila.setSpacing(14)
        dia = date.fromisoformat(f["fecha"]) if f.get("fecha") else None
        cuando = QVBoxLayout()
        cuando.setSpacing(0)
        cuando.addWidget(QLabel(f"{dia.day}" if dia else "–", objectName="f_dia", alignment=Qt.AlignCenter))
        cuando.addWidget(QLabel(MESES[dia.month - 1][:3].upper() if dia else "", objectName="f_mono", alignment=Qt.AlignCenter))
        marco = QWidget(objectName="f_marco")
        marco.setLayout(cuando)
        cuando.setContentsMargins(0, 0, 0, 0)
        marco.setFixedWidth(36)
        fila.addWidget(marco, 0, Qt.AlignTop)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addWidget(QLabel(f["titulo"], objectName="f_titulo", wordWrap=True))
        detalle = " · ".join(x for x in (describir_dias(f["dias"]), dia_largo(dia), describir_numero(f["clase"], f["numero"])) if x) \
            if dia else "todavía sin fecha"
        textos.addWidget(QLabel(detalle, objectName="f_suave", wordWrap=True))
        fila.addLayout(textos, 1)
        c.addLayout(fila)
        if self.angosta:                                   # sin lugar al lado: los botones van debajo del nombre
            fila = QHBoxLayout()
            fila.setContentsMargins(50, 0, 0, 0)
            c.addLayout(fila)
        persona = next((p for p in self.personas if p["nombre"] == f["persona"]), None)
        n = sum(1 for i in persona["ideas"] if not i["dada"]) if persona else 0
        ver = bool(f["persona"]) and f["persona"] == self.abierta and self.entrada_idea is None     # una sola vez por persona
        texto = "Ocultar" if ver else f"{n} idea{'s' if n != 1 else ''}" if n else "Ideas"
        if f["persona"]:
            b = QPushButton(texto, objectName="f_boton", cursor=Qt.PointingHandCursor)
            b.setIcon(icono("regalo", Z["acento_tinta"], 14))
            b.setAccessibleName(f"Ideas de regalo para {f['persona']}: {texto.lower()}")
            b.clicked.connect(lambda _=False, p=None if ver else f["persona"]: self.abrir_ideas(p))
            fila.addWidget(b)
        if f["id"] is not None:
            for dibujo, ayuda, senal in (("lapiz", "Cambiar la fecha", self.editar), ("x", "Quitar", self.borrar)):
                b = _boton(dibujo, ayuda)
                b.setAccessibleName(f"{ayuda}: {f['titulo']}")
                if senal is self.borrar:
                    b.clicked.connect(lambda _=False, i=f["id"], b=b: self._confirmar(b, i))
                else:
                    b.clicked.connect(lambda _=False, i=f["id"]: self.editar.emit(i))
                fila.addWidget(b)
        if self.angosta:
            fila.addStretch()
        if ver:
            c.addWidget(self._ideas(f["persona"], persona))
        self.textos.append(f"{f['titulo']} · {detalle} · {texto}")
        self.capa_lista.addWidget(caja)

    def _confirmar(self, boton: QPushButton, id_: int):
        """El primer clic pregunta; el segundo borra."""
        if boton.property("seguro"):
            self.borrar.emit(id_)
            return
        boton.setProperty("seguro", True)
        boton.setIcon(icono("x", Z["peligro"], 16))
        boton.setText("¿Quitar?")
        boton.setStyleSheet(f"color: {Z['peligro']}; font-weight: 700;")
        boton.setFixedSize(92, 28)

    def _ideas(self, nombre: str, persona: dict | None) -> QFrame:
        caja = QFrame(objectName="f_ideas")
        c = QVBoxLayout(caja)
        c.setContentsMargins(12, 10, 12, 12)
        c.setSpacing(6)
        for i in (persona or {}).get("ideas", []):
            fila = QHBoxLayout()
            fila.setSpacing(10)
            b = QPushButton("", objectName="f_dada", checkable=True, checked=bool(i["dada"]), cursor=Qt.PointingHandCursor,
                            toolTip="Deshacer" if i["dada"] else "Ya se lo regalé")
            b.setAccessibleName(f"{i['texto']}: {'regalado, deshacer' if i['dada'] else 'marcar como regalado'}")
            b.setFixedSize(22, 22)
            if i["dada"]:
                b.setIcon(icono("check", Z["sobre_acento"], 12))
            anio = None if i["dada"] else date.today().year
            b.clicked.connect(lambda _=False, t=i["texto"], a=anio: self.persona.emit({"nombre": nombre, "op": "dada", "texto": t, "anio": a}))
            fila.addWidget(b)
            fila.addWidget(QLabel(i["texto"] + (f" · regalado en {i['dada']}" if i["dada"] else ""),
                                  objectName="f_suave" if i["dada"] else "", wordWrap=True), 1)
            quitar = _boton("x", f"Borrar la idea {i['texto']}")
            quitar.clicked.connect(lambda _=False, t=i["texto"]: self.persona.emit({"nombre": nombre, "op": "quitar", "texto": t}))
            fila.addWidget(quitar)
            c.addLayout(fila)
        self.entrada_idea = QLineEdit(maxLength=120, placeholderText=f"Una idea para {nombre} y Enter")
        self.entrada_idea.setProperty("persona", nombre)
        self.entrada_idea.setAccessibleName(f"Idea de regalo para {nombre}")
        self.entrada_idea.returnPressed.connect(self._al_anotar)
        c.addWidget(self.entrada_idea)
        return caja

    def _al_anotar(self):
        texto, nombre = self.entrada_idea.text().strip(), self.entrada_idea.property("persona")
        if texto:
            self.entrada_idea.clear()
            self.persona.emit({"nombre": nombre, "op": "idea", "texto": texto})
