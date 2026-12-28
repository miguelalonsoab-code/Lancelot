"""
Burbuja que aparece al lado de la cara. Tiene dos usos:

1. Aviso de TAREA: se queda hasta que respondes (Hecho / +10 min / +1 h, o Mañana en el último re-aviso).
2. MENSAJE (aliento, pomodoro, distracción, repaso): botones opcionales y puede desaparecer sola.

v3.27 (rediseño, lienzo «Lancelot — rediseño 2027»):
    ┌──────────────────────────────────────────┐
    │ (!) Última vez que te insisto   era 15:00│  icono + etiqueta (qué pasa) + hora
    │ Llamar al banco                          │  título grande
    │ ▬ ▬ ▬  aviso 3 de 3                      │  rayitas: cuánto insistió (solo en re-avisos)
    │ [Hecho] (+10 min) (Mañana)               │  un solo botón relleno
    └──────────────────────────────────────────┘
    El repaso de pendientes trae una LISTA que se marca ahí mismo (cada círculo completa esa tarea).
Los nombres de siempre (cabecera, titulo, extra) se mantienen: el resto del programa y las pruebas los usan.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from config import COLORES, MINUTOS_POSPONER
from interfaz.iconos import icono, pixmap
from interfaz.tema import ZAFIRO, familia
from nucleo.almacen import Tarea
from nucleo.insistencia import PASOS_REAVISO

AVISOS_TOTALES = len(PASOS_REAVISO) + 1          # el aviso a la hora + los re-avisos (3)
MARGEN_SOMBRA = 14                                # espacio transparente alrededor de la tarjeta para su sombra
CALIDO = "#ffb27f"                                # tinta naranja clara (sobre el fondo del chip de alerta)
FONDO_CALIDO = "#3a1c0c"

ESTILO_BASE = """
#tarjeta {{ background: {superficie}; border: 1px solid {borde}; border-radius: 18px; }}
QLabel {{ color: {tinta}; font-family: {familia}; background: transparent; }}
#cabecera {{ color: {color}; font-size: 12px; font-weight: 700; }}
#hora, #medidor_texto, #r_cuando {{ color: {tinta_suave}; font-family: {familia_mono}; font-size: 11px; }}
#r_cuando[vencida="true"] {{ color: {peligro}; }}
#titulo {{ font-size: 16px; font-weight: 700; }}
#extra {{ color: {tinta_suave}; font-size: 12px; }}
#chip {{ background: {fondo_chip}; border-radius: 14px; }}
#raya {{ background: {linea}; border-radius: 2px; }}
#raya[llena="true"] {{ background: {color}; }}
#fila_repaso {{ border-top: 1px solid {linea}; }}
#r_titulo {{ font-size: 13px; font-weight: 600; }}
#r_titulo[hecha="true"] {{ color: {tinta_suave}; text-decoration: line-through; }}
QPushButton {{
    background: transparent; color: {tinta}; border: 1px solid {linea_fuerte}; border-radius: 15px;
    padding: 0 13px; min-height: 30px; font-family: {familia}; font-size: 12px; font-weight: 600;
}}
QPushButton:hover {{ background: {superficie_alta}; }}
#principal {{ background: {acento}; color: {sobre_acento}; border: 1px solid {acento}; font-weight: 700; }}
#principal:hover {{ background: {acento_tinta}; }}
#marcar {{ border: 1.5px solid {linea_fuerte}; border-radius: 9px; padding: 0; min-height: 0; }}
#marcar:checked {{ background: {exito}; border-color: {exito}; }}
"""


class Burbuja(QWidget):
    hecho = Signal(int)              # id de la tarea
    posponer = Signal(int, int)      # id, minutos
    a_manana = Signal(int)           # v3.26: id (el botón «Mañana» del último re-aviso)
    accion = Signal(str)             # clave del botón de un mensaje
    marcar_hecha = Signal(int)       # v3.27: un círculo de la lista del repaso (completa esa tarea)

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.tarea_id: int | None = None
        self.tipo: str | None = None          # "tarea" | "mensaje" | None

        self._auto_ocultar = QTimer(self, singleShot=True)
        self._auto_ocultar.timeout.connect(self.ocultar)

        self.tarjeta = QFrame(objectName="tarjeta")
        sombra = QGraphicsDropShadowEffect(self.tarjeta, blurRadius=32, xOffset=0, yOffset=10)
        sombra.setColor(QColor(1, 4, 11, 170))
        self.tarjeta.setGraphicsEffect(sombra)
        externo = QVBoxLayout(self)
        externo.setContentsMargins(MARGEN_SOMBRA, MARGEN_SOMBRA - 6, MARGEN_SOMBRA, MARGEN_SOMBRA + 6)
        externo.addWidget(self.tarjeta)

        # Cabecera: chip con icono · etiqueta · hora
        self.chip = QLabel(objectName="chip", alignment=Qt.AlignCenter)
        self.chip.setFixedSize(28, 28)
        self.cabecera = QLabel(objectName="cabecera")
        self.hora = QLabel(objectName="hora")
        fila_cabecera = QHBoxLayout()
        fila_cabecera.setSpacing(8)
        fila_cabecera.addWidget(self.chip)
        fila_cabecera.addWidget(self.cabecera, 1)
        fila_cabecera.addWidget(self.hora)

        self.titulo = QLabel(objectName="titulo", wordWrap=True)
        self.titulo.setMaximumWidth(280)
        self.extra = QLabel(objectName="extra", wordWrap=True)
        self.extra.setMaximumWidth(280)

        # Rayitas de insistencia (1, 2 o 3 de 3)
        self.medidor = QWidget()
        capa_medidor = QHBoxLayout(self.medidor)
        capa_medidor.setContentsMargins(0, 0, 0, 0)
        capa_medidor.setSpacing(4)
        self.rayas = []
        for _ in range(AVISOS_TOTALES):
            raya = QFrame(objectName="raya")
            raya.setFixedSize(20, 4)
            self.rayas.append(raya)
            capa_medidor.addWidget(raya)
        self.medidor_texto = QLabel(objectName="medidor_texto")
        capa_medidor.addSpacing(4)
        capa_medidor.addWidget(self.medidor_texto)
        capa_medidor.addStretch()

        self.capa_lista = QVBoxLayout()               # filas del repaso
        self.capa_lista.setSpacing(0)
        self.filas_lista: list[tuple[int, QPushButton, QLabel]] = []

        self.fila_botones = QHBoxLayout()
        self.fila_botones.setSpacing(6)

        capa = QVBoxLayout(self.tarjeta)
        capa.setContentsMargins(16, 14, 16, 14)
        capa.setSpacing(8)
        capa.addLayout(fila_cabecera)
        capa.addWidget(self.titulo)
        capa.addWidget(self.extra)
        capa.addWidget(self.medidor)
        capa.addLayout(self.capa_lista)
        capa.addLayout(self.fila_botones)

    # ------------------------------------------------------------ tareas
    def mostrar_tarea(self, tarea: Tarea, junto_a: QRect, en_cola: int, insistencia: int = 0, ultimo: bool = False):
        """
        insistencia: cuántas veces se volvió a avisar (v3.26). La cabecera sube de tono y, en el último re-aviso,
        «+1 h» se cambia por «Mañana»: ya no tiene sentido seguir posponiendo de a poco.
        """
        self.tipo, self.tarea_id = "tarea", tarea.id
        self._auto_ocultar.stop()
        if tarea.es_evento:
            cabecera, hora, dibujo, color = "Hoy", f"{tarea.fecha:%H:%M}", "calendario", COLORES["evento"]
        elif ultimo:
            cabecera, hora, dibujo, color = "Última vez que te insisto", f"era {tarea.fecha:%H:%M}", "circulo_alerta", CALIDO
        elif insistencia:
            cabecera, hora, dibujo, color = "Sigue pendiente", f"era {tarea.fecha:%H:%M}", "circulo_alerta", CALIDO
        else:
            cabecera, hora, dibujo, color = "Es la hora", f"{tarea.fecha:%H:%M}", "campana", ZAFIRO["acento_tinta"]
        insiste = bool(insistencia) and not tarea.es_evento
        self._pintar(color, cabecera, tarea.visible, f"+{en_cola} aviso(s) más esperando" if en_cola else "",
                     hora=hora, dibujo=dibujo, calido=insiste)
        self._medir(insistencia + 1 if insiste else 0, color)
        self._poner_lista([])
        self._poner_botones([
            ("Hecho", lambda: self.hecho.emit(tarea.id), True),
            (f"+{MINUTOS_POSPONER} min", lambda: self.posponer.emit(tarea.id, MINUTOS_POSPONER), False),
            ("Mañana", lambda: self.a_manana.emit(tarea.id), False) if ultimo
            else ("+1 h", lambda: self.posponer.emit(tarea.id, 60), False),
        ])
        self._mostrar_junto_a(junto_a)

    # ----------------------------------------------------------- mensajes
    def mostrar_mensaje(self, cabecera: str, texto: str, botones: list[tuple[str, str]],
                        color: str, segundos: int, junto_a: QRect, dibujo: str | None = None,
                        hora: str = "", lista: list[tuple[int, str, str, bool]] | None = None, detalle: str = ""):
        """
        botones: [(texto, clave)]. segundos=0 -> se queda hasta que respondas.
        v3.27: dibujo = icono del chip (sin él, no hay chip); lista = [(id, título, cuándo, vencida)] para el repaso.
        v3.28.1: detalle = texto más suave debajo del título (como el de una tarea).
        """
        self.tipo, self.tarea_id = "mensaje", None
        self._pintar(color, cabecera, texto, detalle, hora=hora, dibujo=dibujo)
        self._medir(0, color)
        self._poner_lista(lista or [])
        self._poner_botones([(t, (lambda c=clave: self.accion.emit(c)), i == 0)
                             for i, (t, clave) in enumerate(botones)])
        self._mostrar_junto_a(junto_a)
        if segundos:
            self._auto_ocultar.start(segundos * 1000)
        else:
            self._auto_ocultar.stop()

    def ocultar(self):
        self._auto_ocultar.stop()
        self.hide()
        self.tipo = None
        self.tarea_id = None

    # ------------------------------------------------------------ privados
    def _pintar(self, color: str, cabecera: str, titulo: str, extra: str, hora: str = "",
                dibujo: str | None = None, calido: bool = False):
        # v3.27: la tarjeta lleva borde fino; solo cuando insiste se pone cálido (naranja), como en el lienzo
        self.setStyleSheet(ESTILO_BASE.format(color=color, familia=familia(), familia_mono=familia(False),
                                              borde="#5a3a28" if calido else ZAFIRO["linea"],
                                              fondo_chip=FONDO_CALIDO if calido or color == CALIDO
                                              else ZAFIRO["acento_suave"], **ZAFIRO))
        self.cabecera.setText(cabecera)
        self.hora.setText(hora)
        self.hora.setVisible(bool(hora))
        self.chip.setVisible(bool(dibujo))
        if dibujo:
            self.chip.setPixmap(pixmap(dibujo, color, 15))
        # Textos largos o de varias líneas (saludo, agenda): más ancha, para que no quede una columna flaca
        self.titulo.setMinimumWidth(260 if len(titulo) > 60 or "\n" in titulo else 0)
        self.titulo.setText(titulo)
        self.extra.setText(extra)
        self.extra.setVisible(bool(extra))

    def _medir(self, avisos: int, color: str):
        """avisos = 0: sin rayitas; 2 = «aviso 2 de 3»."""
        self.medidor.setVisible(avisos > 0)
        for i, raya in enumerate(self.rayas):
            raya.setProperty("llena", i < avisos)
            raya.style().unpolish(raya)
            raya.style().polish(raya)
        self.medidor_texto.setText(f"aviso {avisos} de {AVISOS_TOTALES}" if avisos else "")
        self.medidor.setAccessibleName(f"Aviso {avisos} de {AVISOS_TOTALES}")

    def _poner_lista(self, lista: list[tuple[int, str, str, bool]]):
        while self.capa_lista.count():
            w = self.capa_lista.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.filas_lista = []
        for id_, titulo, cuando, vencida in lista:
            fila = QWidget(objectName="fila_repaso")
            capa = QHBoxLayout(fila)
            capa.setContentsMargins(0, 7, 0, 7)
            capa.setSpacing(8)
            marcar = QPushButton("", objectName="marcar", checkable=True, cursor=Qt.PointingHandCursor,
                                 toolTip="Marcar como hecha")
            marcar.setAccessibleName(f"Marcar {titulo} como hecha")
            marcar.setFixedSize(18, 18)
            etiqueta = QLabel(titulo, objectName="r_titulo")
            etiqueta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            etiqueta.setMinimumWidth(150)
            hora = QLabel(cuando, objectName="r_cuando")
            hora.setProperty("vencida", vencida)
            marcar.clicked.connect(lambda _=False, i=id_, b=marcar, e=etiqueta: self._marcar(i, b, e))
            capa.addWidget(marcar)
            capa.addWidget(etiqueta, 1)
            capa.addWidget(hora)
            self.capa_lista.addWidget(fila)
            fila.show()
            self.filas_lista.append((id_, marcar, etiqueta))

    def _marcar(self, id_: int, boton: QPushButton, etiqueta: QLabel):
        """Se completa una sola vez; la fila queda tachada y la burbuja sigue abierta para las demás."""
        boton.setChecked(True)
        boton.setEnabled(False)
        boton.setIcon(icono("check", ZAFIRO["sobre_acento"], 12))
        etiqueta.setProperty("hecha", True)
        etiqueta.style().unpolish(etiqueta)
        etiqueta.style().polish(etiqueta)
        self.marcar_hecha.emit(id_)

    def _poner_botones(self, botones):
        while self.fila_botones.count():
            item = self.fila_botones.takeAt(0)
            w = item.widget()
            if w:
                w.hide()                 # v3.26: deleteLater espera al bucle de eventos; mientras, se pintaba encima
                w.deleteLater()
        for texto, funcion, principal in botones:
            b = QPushButton(texto, cursor=Qt.PointingHandCursor)
            if principal:
                b.setObjectName("principal")
                if texto == "Hecho":
                    b.setIcon(icono("check", ZAFIRO["sobre_acento"], 13))
            b.clicked.connect(funcion)
            self.fila_botones.addWidget(b)
            b.show()                                   # v3.29: si la burbuja ya se veía, Qt los mostraba después de medir
        self.fila_botones.addStretch()                 # v3.27: botones a la izquierda, a su tamaño

    def _mostrar_junto_a(self, junto_a: QRect):
        # v3.26: Qt calcula el alto de un texto partido en líneas para el ancho de la burbuja, no para los 280 px
        # que de verdad tiene la etiqueta: con 3 botones (más anchos que el texto) quedaba cortado arriba y abajo
        # v3.27: en dos pasadas: primero el tamaño de la burbuja, luego el alto de cada texto para el ancho que le tocó
        for etiqueta in (self.titulo, self.extra):
            etiqueta.setMinimumHeight(0)
            etiqueta.ensurePolished()               # v3.29: con su letra ya puesta; si no, se mide con la de por defecto
        # v3.29: el ancho se toma del que Qt propone (sizeHint), no del que tiene ahora: si la burbuja ya se veía,
        # todavía es el del mensaje anterior. Fijar los altos puede angostarla, así que se repite hasta que se quede quieta
        antes = None
        for _ in range(4):
            self.layout().activate()
            ancho = self.sizeHint().width() - 2 * MARGEN_SOMBRA - 34               # márgenes 16+16 y borde 1+1
            if ancho == antes:
                break
            antes = ancho
            for etiqueta in (self.titulo, self.extra):
                alto = etiqueta.heightForWidth(min(etiqueta.maximumWidth(), ancho)) if etiqueta.text() else 0
                etiqueta.setMinimumHeight(alto)
        self.adjustSize()
        self.reposicionar(junto_a)
        self.show()
        self.raise_()

    def reposicionar(self, junto_a: QRect):
        """A la izquierda de la cara; si no hay espacio, a la derecha (la sombra no cuenta como distancia)."""
        pantalla = QGuiApplication.screenAt(junto_a.center()) or QGuiApplication.primaryScreen()
        area = pantalla.availableGeometry()
        x = junto_a.left() - self.width() + MARGEN_SOMBRA - 4
        if x + MARGEN_SOMBRA < area.left():
            x = junto_a.right() - MARGEN_SOMBRA + 4
        y = junto_a.center().y() - self.height() // 2
        y = max(area.top(), min(y, area.bottom() - self.height()))
        self.move(QPoint(x, y))
