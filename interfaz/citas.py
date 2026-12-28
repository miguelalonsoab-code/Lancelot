"""
Página «Citas» del panel (v3.29.3), a la que se entra desde «Fechas»: eliges el rato, salen 3 planes y con un clic se
anotan el evento y los preparativos. Solo dibuja y avisa con señales; los datos los arma interfaz/gestor_citas.py.

Una cita sorpresa no dice cuál es hasta que tocas «Ver»: la otra persona puede estar mirando tu pantalla.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from interfaz.fechas import ESTILO as ESTILO_FECHAS, dia_largo
from interfaz.iconos import icono
from interfaz.tema import ZAFIRO as Z
from nucleo.citas import describir_presupuesto, horas_de_inicio
from nucleo.estadisticas import DIAS_LARGOS

ESTILO = ESTILO_FECHAS + f"""
#c_volver {{ background: transparent; border: none; color: {Z['acento_tinta']}; font-weight: 600; padding: 2px 4px; }}
#c_costo {{ color: {Z['acento_tinta']}; font-weight: 700; font-size: 13px; }}
QCheckBox {{ background: transparent; font-weight: 600; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {Z['linea_fuerte']}; border-radius: 5px; background: {Z['superficie_alta']}; }}
QCheckBox::indicator:checked {{ background: {Z['acento']}; border-color: {Z['acento']}; }}
QCheckBox::indicator:focus {{ border-color: {Z['acento']}; }}
"""
CAMPOS = (("con", "Con quién", "Ana"), ("gustos", "Qué les gusta", "museos, comer rico, caminar"),
          ("zonas", "Por dónde salen", "Barranco, San Isidro"), ("ya", "Última salida", "para no repetirlo"))


def _vaciar(capa):
    while capa.count():
        w = capa.takeAt(0).widget()
        if w:
            w.hide()
            w.deleteLater()


def _caja(titulo: str = "") -> tuple[QFrame, QVBoxLayout]:
    caja = QFrame(objectName="f_caja")
    c = QVBoxLayout(caja)
    c.setContentsMargins(16, 14, 16, 14)
    c.setSpacing(8)
    if titulo:
        c.addWidget(QLabel(titulo, objectName="f_sobre"))
    return caja, c


class PantallaCitas(QScrollArea):
    volver = Signal()
    guardar_prefs = Signal(dict)
    proponer = Signal(str, str)          # desde, hasta ('AAAA-MM-DD HH:MM')
    elegir = Signal(dict, str, bool)     # plan, día, sorpresa
    quitar = Signal(str)                 # inicio de la cita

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
        b_volver = QPushButton("Fechas", objectName="c_volver", cursor=Qt.PointingHandCursor)
        b_volver.setIcon(icono("volver", Z["acento_tinta"], 14))
        b_volver.setAccessibleName("Volver a Fechas")
        b_volver.clicked.connect(lambda: self.volver.emit())
        capa.addWidget(b_volver, 0, Qt.AlignLeft)

        # --- lo que les gusta
        self.caja_prefs, c = _caja("LO QUE LES GUSTA")
        rejilla = QGridLayout()
        rejilla.setSpacing(8)
        self.campos: dict[str, QLineEdit] = {}
        for i, (clave, nombre, ejemplo) in enumerate(CAMPOS):
            self.campos[clave] = QLineEdit(maxLength=40 if clave == "con" else 300, placeholderText=ejemplo)
            self.campos[clave].setAccessibleName(nombre)
            rejilla.addWidget(QLabel(nombre, objectName="f_suave"), i, 0)
            self.campos[clave].setMinimumWidth(60)
            rejilla.addWidget(self.campos[clave], i, 1, 1, 2)
        for columna, (clave, nombre) in enumerate((("minimo", "Mínimo"), ("maximo", "Máximo"))):
            self.campos[clave] = QLineEdit(maxLength=4, placeholderText=nombre)
            self.campos[clave].setValidator(QIntValidator(0, 9999, self))
            self.campos[clave].setAccessibleName(f"Presupuesto: {nombre.lower()} en soles, para los dos")
            self.campos[clave].setMinimumWidth(60)
            rejilla.addWidget(self.campos[clave], len(CAMPOS), 1 + columna)
        rejilla.addWidget(QLabel("Soles, para los dos", objectName="f_suave"), len(CAMPOS), 0)
        self.b_guardar = QPushButton("Guardar", objectName="agregar", cursor=Qt.PointingHandCursor)
        self.b_guardar.clicked.connect(self._al_guardar)
        rejilla.addWidget(self.b_guardar, len(CAMPOS) + 1, 1, 1, 2, Qt.AlignRight)
        for columna in (1, 2):
            rejilla.setColumnStretch(columna, 1)
        c.addLayout(rejilla)
        c.addWidget(QLabel("Separa con comas. Para proponer planes, la IA recibe todo menos el nombre.", objectName="f_suave", wordWrap=True))
        capa.addWidget(self.caja_prefs)

        # --- cuándo
        self.caja_plan, c = _caja("PLANEAR UNA CITA")
        fila = QHBoxLayout()
        self.resumen = QLabel(objectName="f_suave", wordWrap=True)
        self.b_cambiar = QPushButton("Cambiar", objectName="f_boton", cursor=Qt.PointingHandCursor)
        self.b_cambiar.setAccessibleName("Cambiar gustos y presupuesto")
        self.b_cambiar.clicked.connect(lambda: self._editar_prefs(True))
        fila.addWidget(self.resumen, 1)
        fila.addWidget(self.b_cambiar, 0, Qt.AlignTop)
        c.addLayout(fila)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.c_rato = QComboBox()
        self.c_rato.setAccessibleName("Qué día, según tus horas libres")
        self.c_rato.currentIndexChanged.connect(self._segun_rato)
        self.c_hora = QComboBox()
        self.c_hora.setAccessibleName("Desde qué hora")
        self.b_proponer = QPushButton("Proponer 3 planes", objectName="agregar", cursor=Qt.PointingHandCursor)
        self.b_proponer.clicked.connect(self._al_proponer)
        for w in (self.c_rato, self.c_hora):
            w.setMinimumWidth(60)                      # sin esto, el texto más largo ensancha la página
        fila.addWidget(self.c_rato, 3)
        fila.addWidget(self.c_hora, 2)
        c.addLayout(fila)
        fila = QHBoxLayout()
        self.c_sorpresa = QCheckBox("Es sorpresa", cursor=Qt.PointingHandCursor)
        fila.addWidget(self.c_sorpresa, 1)
        fila.addWidget(self.b_proponer)
        c.addLayout(fila)
        c.addWidget(QLabel("Una sorpresa sale como «Pendiente privado» en tus listas y avisos.", objectName="f_suave", wordWrap=True))
        self.estado = QLabel(objectName="f_suave", wordWrap=True)
        self.estado.hide()
        c.addWidget(self.estado)
        capa.addWidget(self.caja_plan)
        self.capa_planes = QVBoxLayout()
        self.capa_planes.setSpacing(10)
        capa.addLayout(self.capa_planes)
        self.capa_proximas = QVBoxLayout()
        self.capa_proximas.setSpacing(10)
        capa.addLayout(self.capa_proximas)
        capa.addStretch()
        self.prefs: dict = {}
        self.ratos: list[dict] = []
        self.proximas: list[dict] = []
        self.planes: list[dict] = []
        self.dia = ""                                  # el día para el que son los planes que se ven
        self.reveladas: set[str] = set()               # citas sorpresa que tocaste «Ver»
        self.editando = False
        self.esperando = False
        self._pintado = None

    # ----------------------------------------------------------------- datos
    def mostrar(self, prefs: dict, ratos: list[dict], proximas: list[dict]):
        """Se llama en cada refresco: solo toca lo que cambió, para no borrar lo que estás escribiendo ni lo elegido."""
        if prefs != self.prefs:
            self.prefs = prefs
            if not self.editando:
                self._llenar_prefs()
        self._segun_prefs()
        if ratos != self.ratos:
            antes, hora = self.c_rato.currentData(), self.c_hora.currentText()
            self.ratos = ratos
            self.c_rato.blockSignals(True)
            self.c_rato.clear()
            for r in ratos:
                f = datetime.fromisoformat(r["desde"])
                self.c_rato.addItem(f"{DIAS_LARGOS[f.weekday()][:3].capitalize()} {f:%d/%m} · {r['desde'][11:]}–{r['hasta'][11:]}", r["hasta"])
            self.c_rato.blockSignals(False)
            self.c_rato.setCurrentIndex(max(0, self.c_rato.findData(antes)))
            self._segun_rato()
            if self.c_rato.currentData() == antes and self.c_hora.findText(hora) >= 0:
                self.c_hora.setCurrentText(hora)
        self.b_proponer.setEnabled(bool(ratos) and not self.esperando)
        if not ratos:
            self._decir("En los próximos días no te queda un rato de 3 horas libre. Revisa tu horario o tus eventos.")
        elif not self.esperando and self.estado.text().startswith("En los próximos días"):
            self._decir("")
        self.proximas = proximas
        self._pintar_proximas()

    def _segun_prefs(self):
        vacio = not (self.prefs["gustos"] or self.prefs["zonas"] or self.prefs["maximo"])
        self.caja_prefs.setVisible(self.editando or vacio)
        self.b_cambiar.setVisible(not self.editando and not vacio)
        partes = [f"Con {self.prefs['con']}" if self.prefs["con"] else "", ", ".join(self.prefs["gustos"]),
                  ", ".join(self.prefs["zonas"]), describir_presupuesto(self.prefs)]
        self.resumen.setText(" · ".join(p for p in partes if p) or "Cuéntame arriba qué les gusta y cuánto suelen gastar, y los planes salen a su medida.")

    def _llenar_prefs(self):
        for clave, campo in self.campos.items():
            valor = self.prefs[clave]
            campo.setText(", ".join(valor) if isinstance(valor, list) else "" if valor is None else str(valor))

    def _editar_prefs(self, si: bool):
        self.editando = si
        if si:
            self._llenar_prefs()
        self._segun_prefs()
        if si:
            self.campos["gustos"].setFocus()

    def _al_guardar(self):
        self.editando = False
        self.guardar_prefs.emit({clave: campo.text() for clave, campo in self.campos.items()})

    def _segun_rato(self):
        r = next((x for x in self.ratos if x["hasta"] == self.c_rato.currentData()), None)
        self.c_hora.clear()
        if r:
            self.c_hora.addItems([f"Desde {h}" for h in horas_de_inicio(r)])
            self.c_hora.setCurrentText(f"Desde {r['inicio'][11:]}")

    # ---------------------------------------------------------------- planes
    def _decir(self, texto: str):
        self.estado.setText(texto)
        self.estado.setVisible(bool(texto))

    def _al_proponer(self):
        hasta = self.c_rato.currentData()
        if hasta:
            self.proponer.emit(f"{hasta[:10]} {self.c_hora.currentText()[-5:]}", hasta)

    def pensando(self, dia: str):
        self.esperando, self.dia = True, dia
        self.b_proponer.setEnabled(False)
        self.b_proponer.setText("Pensando…")
        self._decir("Buscando planes para ese rato. Puede tardar unos segundos.")
        self._pintar_planes([])

    def mostrar_planes(self, planes: list[dict], dia: str, de_ia: bool):
        self.esperando, self.dia = False, dia
        self.b_proponer.setEnabled(bool(self.ratos))
        self.b_proponer.setText("Proponer otros 3")
        self._decir("La IA no conoce los precios ni los horarios de hoy: confírmalos antes de ir." if de_ia else
                    "No pude preguntarle a la IA, así que estos son planes generales. Confirma precios y horarios antes de ir.")
        self._pintar_planes(planes)

    def anotada(self):
        self._pintar_planes([])
        self.b_proponer.setText("Proponer 3 planes")
        self.c_sorpresa.setChecked(False)
        self._decir("")

    def _pintar_planes(self, planes: list[dict]):
        self.planes = planes
        _vaciar(self.capa_planes)
        for plan in planes:
            caja, c = _caja()
            self._detalle(c, plan["titulo"], plan)
            b = QPushButton("Elegir este", objectName="f_boton", cursor=Qt.PointingHandCursor)
            b.setAccessibleName(f"Elegir {plan['titulo']}")
            b.clicked.connect(lambda _=False, p=plan: self.elegir.emit(p, self.dia, self.c_sorpresa.isChecked()))
            c.addWidget(b, 0, Qt.AlignLeft)
            self.capa_planes.addWidget(caja)

    @staticmethod
    def _detalle(c: QVBoxLayout, titulo: str, plan: dict):
        fila = QHBoxLayout()
        fila.addWidget(QLabel(titulo, objectName="f_titulo", wordWrap=True), 1)
        fila.addWidget(QLabel(f"≈ S/ {plan['costo']}", objectName="c_costo"), 0, Qt.AlignTop)
        c.addLayout(fila)
        for paso in plan["pasos"]:
            fila = QHBoxLayout()
            fila.setSpacing(10)
            hora = QLabel(paso[:5], objectName="f_mono")
            hora.setFixedWidth(40)
            fila.addWidget(hora, 0, Qt.AlignTop)
            fila.addWidget(QLabel(paso[6:], wordWrap=True), 1)
            c.addLayout(fila)
        if plan["antes"]:
            c.addWidget(QLabel("Antes: " + " · ".join(plan["antes"]), objectName="f_suave", wordWrap=True))

    # --------------------------------------------------------- citas anotadas
    def _pintar_proximas(self):
        foto = (repr(self.proximas), frozenset(self.reveladas))
        if foto == self._pintado:
            return
        self._pintado = foto
        _vaciar(self.capa_proximas)
        self.textos = []                                # lo que se lee en cada una (para las pruebas)
        if self.proximas:
            self.capa_proximas.addWidget(QLabel("CITAS ANOTADAS", objectName="f_sobre"))
        for cita in self.proximas:
            caja, c = _caja()
            tapada = cita["sorpresa"] and cita["inicio"] not in self.reveladas
            f = datetime.fromisoformat(cita["cuando"])
            cuando = f"{dia_largo(f.date()).capitalize()} · {f:%H:%M}"
            if tapada:
                c.addWidget(QLabel("Cita sorpresa", objectName="f_titulo"))
            else:
                self._detalle(c, cita["titulo"], cita)
            c.addWidget(QLabel(cuando, objectName="f_suave"))
            self.textos.append(f"{'Cita sorpresa' if tapada else cita['titulo']} · {cuando}")
            fila = QHBoxLayout()
            if cita["sorpresa"]:
                b = QPushButton("Ver" if tapada else "Ocultar", objectName="f_boton", cursor=Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, i=cita["inicio"]: self._revelar(i))
                fila.addWidget(b)
            b = QPushButton("Quitar", objectName="f_boton", cursor=Qt.PointingHandCursor)
            b.setAccessibleName(f"Quitar la cita del {cuando}")
            b.clicked.connect(lambda _=False, b=b, i=cita["inicio"]: self._confirmar(b, i))
            fila.addWidget(b)
            fila.addStretch()
            c.addLayout(fila)
            self.capa_proximas.addWidget(caja)

    def _revelar(self, inicio: str):
        self.reveladas ^= {inicio}
        self._pintar_proximas()

    def hideEvent(self, e):
        """Al salir de la página, las sorpresas se vuelven a tapar."""
        super().hideEvent(e)
        if self.reveladas:
            self.reveladas = set()
            self._pintar_proximas()

    def _confirmar(self, boton: QPushButton, inicio: str):
        """El primer clic pregunta; el segundo quita la cita y sus preparativos."""
        if boton.property("seguro"):
            self.quitar.emit(inicio)
            return
        boton.setProperty("seguro", True)
        boton.setText("¿Quitar con sus preparativos?")
        boton.setStyleSheet(f"color: {Z['peligro']}; font-weight: 700;")
