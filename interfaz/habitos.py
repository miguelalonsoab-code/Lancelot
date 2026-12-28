"""
Editar un hábito en el Perfil (v3.29.1): nombre, días, hora del aviso y si también suena en tus días libres.

Solo junta los cambios y los avisa con señales; guardar es cosa de Asistente.editar_habito().
"""
from __future__ import annotations

from datetime import time

from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget

from interfaz.tema import ZAFIRO as Z
from interfaz.vision import Casilla
from nucleo.estadisticas import DIAS_LARGOS
from nucleo.habitos import LETRAS, Habito

ESTILO = f"""
#editor_habito {{ background: {Z['superficie']}; border: 1px solid {Z['acento']}; border-radius: 14px; }}
#editor_habito QLabel {{ background: transparent; color: {Z['tinta_suave']}; font-size: 12px; }}
#editor_habito QLabel#error_habito {{ color: {Z['peligro']}; font-weight: 600; }}
#editor_habito QPushButton#dia_sel {{ border: 1.5px solid {Z['linea_fuerte']}; border-radius: 16px; padding: 0; font-size: 12px;
    font-weight: 700; background: transparent;
    color: {Z['tinta_suave']}; }}
#editor_habito QPushButton#dia_sel:hover {{ border-color: {Z['acento_tinta']}; }}
#editor_habito QPushButton#dia_sel:checked {{ background: {Z['acento']}; border-color: {Z['acento']}; color: {Z['sobre_acento']}; }}
QCheckBox {{ background: transparent; color: {Z['tinta']}; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {Z['linea_fuerte']}; border-radius: 5px;
                        background: {Z['superficie_alta']}; }}
QCheckBox::indicator:checked {{ background: {Z['acento']}; border-color: {Z['acento']}; }}
QCheckBox::indicator:focus {{ border-color: {Z['acento']}; }}
"""


class EditorHabito(QWidget):
    guardar = Signal(int, dict)         # id, {nombre, dias, hora, en_libres}
    cancelar = Signal()

    def __init__(self, h: Habito):
        super().__init__(objectName="editor_habito")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(ESTILO)
        self.id = h.id
        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(10)
        self.nombre = QLineEdit(h.nombre, maxLength=60)
        self.nombre.setAccessibleName("Nombre del hábito")
        self.nombre.returnPressed.connect(self._al_guardar)
        capa.addWidget(self.nombre)

        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.dias: list[QPushButton] = []
        for i, letra in enumerate(LETRAS):
            b = QPushButton(letra, objectName="dia_sel", checkable=True, checked=i in h.dias, cursor=Qt.PointingHandCursor,
                            toolTip=DIAS_LARGOS[i].capitalize())
            b.setAccessibleName(DIAS_LARGOS[i])
            b.setFixedSize(32, 32)
            self.dias.append(b)
            fila.addWidget(b)
        fila.addStretch()
        capa.addLayout(fila)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.con_hora = Casilla("Recordármelo a las")
        self.con_hora.setChecked(h.hora is not None)
        hora = h.hora or time(8)
        self.hora = QTimeEdit(QTime(hora.hour, hora.minute), displayFormat="HH:mm")
        self.hora.setAccessibleName("Hora del aviso")
        fila.addWidget(self.con_hora)
        fila.addWidget(self.hora)
        fila.addStretch()
        capa.addLayout(fila)
        self.en_libres = Casilla("También en mis días libres")
        self.en_libres.setChecked(h.en_libres)
        capa.addWidget(self.en_libres)
        self.con_hora.toggled.connect(self._segun_hora)
        self._segun_hora(self.con_hora.isChecked())

        capa.addWidget(QLabel("Tu racha no se pierde al cambiarlo.", wordWrap=True))
        self.error = QLabel(objectName="error_habito", wordWrap=True)
        self.error.hide()
        capa.addWidget(self.error)
        fila = QHBoxLayout()
        fila.addStretch()
        b_cancelar = QPushButton("Cancelar", cursor=Qt.PointingHandCursor)
        b_cancelar.clicked.connect(self.cancelar.emit)
        self.b_guardar = QPushButton("Guardar", objectName="agregar", cursor=Qt.PointingHandCursor)
        self.b_guardar.clicked.connect(self._al_guardar)
        fila.addWidget(b_cancelar)
        fila.addWidget(self.b_guardar)
        capa.addLayout(fila)

    def _segun_hora(self, con: bool):
        self.hora.setEnabled(con)
        self.en_libres.setEnabled(con)

    def fallo(self, texto: str):
        self.error.setText(texto)
        self.error.show()

    def _al_guardar(self):
        nombre = " ".join(self.nombre.text().split())
        dias = tuple(i for i, b in enumerate(self.dias) if b.isChecked())
        if len(nombre) < 3:
            self.fallo("Escribe el nombre del hábito.")
        elif not dias:
            self.fallo("Elige al menos un día.")
        else:
            self.guardar.emit(self.id, {"nombre": nombre, "dias": dias, "en_libres": self.en_libres.isChecked(),
                                        "hora": self.hora.time().toPython() if self.con_hora.isChecked() else None})
