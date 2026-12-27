"""
Sección «Visión» del panel (v3.29): el tablero de metas, una meta por dentro, el formulario y la primera vez.

    lista    tarjetas con foto, área, anillo de avance y próximo paso; filtro por área
    detalle  las cuatro partes WOOP y «lo que la mueve» (hábitos y tareas enlazados)
    editor   crear o cambiar una meta
    guia     la primera vez: qué quieres, qué te frena, tu plan (en vez de un tablero vacío)

Solo dibuja y pide: los datos los arma Asistente._fichas_vision y cada acción sale como señal. El refresco de cada
minuto cambia la lista y el detalle, nunca el editor ni la guía: no se pierde lo que estás escribiendo.
Diseño: lienzo «Lancelot — rediseño 2027», fila «Visión board».
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout,
                               QWidget)

from interfaz.iconos import icono, pixmap
from interfaz.tema import MONO, ZAFIRO as Z, familia
from nucleo.vision import AREAS, MAXIMO_METAS, NOMBRE_AREA, Meta, inferir_area, leer_metas, limpiar_plan

COLOR_AREA = {"estudios": "#c9bbff", "salud": "#47d9ae", "trabajo": "#8fb3ff", "personal": "#ffb27f"}
ICONO_AREA = {"estudios": "libro", "salud": "corazon", "trabajo": "maletin", "personal": "destello"}
EXTENSIONES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
LADO_FOTO = 1200
ANCHO_DOS_COLUMNAS = 520
LISTA, DETALLE, EDITOR, GUIA = range(4)

ESTILO = f"""
QScrollArea, #lienzo_vision {{ background: transparent; border: none; }}
#lienzo_vision QLabel {{ background: transparent; }}
#v_titulo {{ font-size: 20px; font-weight: 700; }}
#v_sub {{ font-family: {familia(False)}; font-size: 12px; color: {Z['tinta_suave']}; }}
#v_suave {{ color: {Z['tinta_suave']}; font-size: 12px; }}
#v_error {{ color: {Z['peligro']}; font-size: 12px; }}
#v_tarjeta, #v_caja {{ background: {Z['superficie']}; border: 1px solid {Z['linea']}; border-radius: 16px; }}
#v_tarjeta:hover, #v_tarjeta:focus {{ border-color: {Z['acento']}; }}
#v_plan {{ background: {Z['acento_suave']}; border: none; border-radius: 16px; }}
#v_meta {{ font-size: 15px; font-weight: 700; }}
#v_sobre {{ font-size: 11px; font-weight: 700; letter-spacing: 1px; color: {Z['tinta_suave']}; }}
#v_paso {{ font-size: 13px; font-weight: 600; }}
#v_mono {{ font-family: {familia(False)}; font-size: 11px; color: {Z['tinta_suave']}; }}
#v_fila {{ background: transparent; border: none; border-top: 1px solid {Z['linea']}; }}
#v_primario {{ background: {Z['acento']}; color: {Z['sobre_acento']}; border: 1px solid {Z['acento']}; border-radius: 17px;
               padding: 7px 16px; font-weight: 700; }}
#v_primario:hover {{ background: {Z['acento_tinta']}; }}
#v_boton {{ border-radius: 17px; padding: 7px 14px; }}
#v_peligro {{ border-radius: 17px; padding: 7px 14px; color: {Z['peligro']}; border-color: {Z['peligro']}; }}
#v_enlace {{ background: transparent; border: none; color: {Z['acento_tinta']}; font-size: 12px; padding: 4px 2px; }}
#v_enlace:hover {{ color: {Z['tinta']}; }}
#v_filtro {{ background: transparent; border: 1px solid {Z['linea']}; border-radius: 14px; padding: 0 12px; font-size: 12px; min-height: 28px;
             max-height: 28px; }}
#v_filtro:checked {{ background: {Z['acento_suave']}; border-color: {Z['acento']}; color: {Z['tinta']}; }}
#v_filtro:focus {{ border-color: {Z['acento']}; }}
QPlainTextEdit {{ background: {Z['superficie_alta']}; border: 1px solid {Z['linea_fuerte']}; border-radius: 12px;
                  padding: 8px 10px; font-size: 14px; }}
QPlainTextEdit:focus {{ border-color: {Z['acento']}; }}
QDateEdit {{ background: {Z['superficie_alta']}; border: 1px solid {Z['linea_fuerte']}; border-radius: 12px; padding: 8px 12px;
             font-family: {familia(False)}; }}
QDateEdit:disabled {{ color: {Z['linea_fuerte']}; border-color: {Z['linea']}; }}
QCheckBox {{ background: transparent; font-weight: 600; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {Z['linea_fuerte']}; border-radius: 5px;
                        background: {Z['superficie_alta']}; }}
QCheckBox::indicator:checked {{ background: {Z['acento']}; border-color: {Z['acento']}; }}
QCheckBox::indicator:focus {{ border-color: {Z['acento']}; }}
"""


@dataclass
class Ficha:
    """Una meta con todo lo que la pantalla necesita, ya calculado y en texto."""
    meta: Meta
    avance: int | None = None
    paso: str = ""                              # «Repasar OpenGL»
    cuando: str = ""                            # «mañana 20:00»
    imagen: str = ""                            # ruta completa, o ''
    habitos: list[tuple[int, str, str]] = field(default_factory=list)          # (id, nombre, racha)
    tareas: list[tuple[int, str, str, bool]] = field(default_factory=list)     # (id, título, cuándo, hecha)
    del_dia: bool = False
    fijada: bool = False

    @property
    def enlaces(self) -> int:
        return len(self.habitos) + len(self.tareas)

    @property
    def detalle_paso(self) -> str:
        n = f"{self.enlaces} enlace{'s' if self.enlaces != 1 else ''}"
        return f"{self.cuando} · {n}" if self.cuando else n


# ------------------------------------------------------------------------------------------ piezas
class Anillo(QWidget):
    """Avance en círculo. Sin nada enlazado muestra «–»: no hay de dónde sacar un número."""

    def __init__(self, avance: int | None, color: str, lado: int = 42):
        super().__init__()
        self.avance, self.color = avance, color
        self.setFixedSize(lado, lado)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self.setAccessibleName("Sin avance que medir" if avance is None else f"{avance} % de avance")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        caja = QRectF(3, 3, self.width() - 6, self.height() - 6)
        p.setPen(QPen(QColor(Z["linea"]), 4))
        p.drawEllipse(caja)
        if self.avance:
            p.setPen(QPen(QColor(self.color), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(caja, 90 * 16, -int(360 * 16 * self.avance / 100))
        fuente = QFont(MONO)
        fuente.setPixelSize(10)
        fuente.setBold(True)
        p.setFont(fuente)
        p.setPen(QColor(Z["tinta"]))
        p.drawText(self.rect(), Qt.AlignCenter, "–" if self.avance is None else f"{self.avance}%")
        p.end()


@lru_cache(maxsize=32)
def _cargar(ruta: str, modificada: float) -> QPixmap:
    """La foto, girada como la tomó el celular. 'modificada' hace que se vuelva a leer si cambia el archivo."""
    lector = QImageReader(ruta)
    lector.setAutoTransform(True)
    return QPixmap.fromImage(lector.read())


class Foto(QWidget):
    """La imagen de la meta, recortada para llenar el espacio. Si 'editable', se cambia con clic o soltando un archivo."""
    pedida = Signal()
    soltada = Signal(str)

    def __init__(self, ruta: str, color: str, alto: int, editable: bool = False, solo_arriba: bool = False):
        super().__init__()
        self.color, self.editable, self.solo_arriba = color, editable, solo_arriba
        self.imagen = QPixmap()
        if ruta and Path(ruta).is_file():
            self.imagen = _cargar(ruta, Path(ruta).stat().st_mtime)
        self.setFixedHeight(alto)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        if editable:
            self.setAcceptDrops(True)
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setToolTip("Clic para elegir una foto, o suelta una aquí")
            self.setAccessibleName("Cambiar la foto de la meta")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        caja = QRectF(self.rect())
        forma = QPainterPath()
        if self.solo_arriba:                         # la mitad de abajo sale de la caja: solo se redondea arriba
            forma.addRoundedRect(caja.adjusted(1, 1, -1, 20), 15, 15)
        else:
            forma.addRoundedRect(caja, 14, 14)
        p.setClipPath(forma)
        if self.imagen.isNull():
            p.fillRect(caja, QColor(Z["superficie_alta"]))
            tinte = QColor(self.color)
            tinte.setAlpha(26)
            p.fillRect(caja, tinte)
            dibujo = pixmap("imagen", Z["tinta_suave"], 20)
            x, y = self.width() / 2, self.height() / 2
            p.drawPixmap(int(x - 10), int(y - (20 if self.editable else 10)), dibujo)
            if self.editable:
                p.setPen(QColor(Z["tinta_suave"]))
                p.drawText(QRectF(0, y + 4, self.width(), 20), Qt.AlignCenter, "Tu foto")
        else:
            escala = max(self.width() / self.imagen.width(), self.height() / self.imagen.height())
            ancho, alto = self.width() / escala, self.height() / escala
            p.drawPixmap(caja, self.imagen, QRectF((self.imagen.width() - ancho) / 2, (self.imagen.height() - alto) / 2,
                                                   ancho, alto))
        if self.hasFocus():
            p.setPen(QPen(QColor(Z["acento"]), 2))
            p.drawPath(forma)
        p.end()

    def mousePressEvent(self, e):
        if self.editable:
            self.pedida.emit()
        else:
            super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if self.editable and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.pedida.emit()
        else:
            super().keyPressEvent(e)

    @staticmethod
    def _archivo(e) -> str | None:
        return next((u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(EXTENSIONES)), None)

    def dragEnterEvent(self, e):
        if self._archivo(e):
            e.acceptProposedAction()

    def dropEvent(self, e):
        ruta = self._archivo(e)
        if ruta:
            e.acceptProposedAction()
            self.soltada.emit(ruta)


class Tarjeta(QFrame):
    """Una meta en el tablero: toda la tarjeta se abre con clic o con Enter."""
    abierta = Signal(int)

    def __init__(self, f: Ficha):
        super().__init__(objectName="v_tarjeta")
        self.id = f.meta.id
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        color = COLOR_AREA[f.meta.area]
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        foto = Foto(f.imagen, color, 88, solo_arriba=True)
        sobre_foto = QHBoxLayout(foto)
        sobre_foto.setContentsMargins(10, 10, 10, 0)
        sobre_foto.addWidget(_chip(f.meta.area), 0, Qt.AlignTop)
        sobre_foto.addStretch()
        marca = "Cumplida" if not f.meta.activa else "Fijada" if f.fijada else "Meta de hoy" if f.del_dia else ""
        if marca:
            sobre_foto.addWidget(_etiqueta_chip(marca, Z["tinta"]), 0, Qt.AlignTop)
        capa.addWidget(foto)
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(14, 10, 14, 12)
        cuerpo.setSpacing(2)
        cuerpo.addWidget(_corta(f.meta.titulo, "v_meta"))
        cuerpo.addWidget(_corta(f.meta.resultado or "Escribe cómo se vería lograda", "v_suave"))
        cuerpo.addSpacing(6)
        abajo = QHBoxLayout()
        abajo.setSpacing(10)
        abajo.addWidget(Anillo(f.avance, color))
        textos = QVBoxLayout()
        textos.setSpacing(0)
        if not f.meta.activa:
            filas = ("CUMPLIDA", f"el {f.meta.cumplida:%d/%m/%Y}", "")
        elif f.paso:
            filas = ("PRÓXIMO PASO", f.paso, f.detalle_paso)
        elif f.enlaces:
            filas = ("PRÓXIMO PASO", "Ya hiciste lo que enlazaste", "enlaza otro paso o márcala cumplida")
        else:
            filas = ("PRÓXIMO PASO", "Enlaza un hábito o una tarea", "")
        textos.addWidget(QLabel(filas[0], objectName="v_sobre"))
        textos.addWidget(_corta(filas[1], "v_paso"))
        textos.addWidget(_corta(filas[2], "v_mono"))
        abajo.addLayout(textos, 1)
        cuerpo.addLayout(abajo)
        capa.addLayout(cuerpo)
        self.texto = " · ".join(x for x in (f.meta.titulo, marca, "–" if f.avance is None else f"{f.avance}%", *filas[1:]) if x)
        self.setAccessibleName(self.texto)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.abierta.emit(self.id)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.abierta.emit(self.id)
        else:
            super().keyPressEvent(e)


class Casilla(QCheckBox):
    """La casilla con su ✓ dibujado: en la hoja de estilos de Qt haría falta un archivo de imagen aparte."""

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(Z["sobre_acento"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            y = self.height() / 2
            p.drawPolyline([QPointF(5.5, y + 0.5), QPointF(8.5, y + 3.5), QPointF(14, y - 3)])
            p.end()


def guardar_foto(origen: str, carpeta: Path, id_: int) -> str | None:
    """
    Copia la foto a la carpeta de datos, reducida a 1200 px: así el tablero no depende de que el original siga ahí ni
    carga fotos de 10 MB. Devuelve el nombre del archivo, o None si no se pudo leer como imagen.
    """
    lector = QImageReader(origen)
    lector.setAutoTransform(True)
    lector.setDecideFormatFromContent(True)             # hay .jpg que en realidad son .webp
    imagen = lector.read()
    if imagen.isNull():
        return None
    if max(imagen.width(), imagen.height()) > LADO_FOTO:
        imagen = imagen.scaled(LADO_FOTO, LADO_FOTO, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    lienzo = QImage(imagen.size(), QImage.Format_RGB32)  # lo transparente queda del color del panel, no negro
    lienzo.fill(QColor(Z["superficie_alta"]))
    p = QPainter(lienzo)
    p.drawImage(0, 0, imagen)
    p.end()
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"meta-{id_}-{time.time_ns() // 1_000_000}.jpg"
    return nombre if lienzo.save(str(carpeta / nombre), "JPG", 88) else None


def _corta(texto: str, nombre: str) -> QLabel:
    """Una línea que se corta si no entra (no ensancha la tarjeta); el texto completo queda en la ayuda."""
    e = QLabel(texto, objectName=nombre, textFormat=Qt.PlainText)
    e.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    e.setToolTip(texto)
    return e


def _etiqueta_chip(texto: str, color: str) -> QLabel:
    e = QLabel(texto)
    e.setStyleSheet(f"background: {Z['fondo']}; color: {color}; border-radius: 11px; padding: 3px 9px; font-size: 11px; "
                    "font-weight: 700;")
    return e


def _chip(area: str) -> QWidget:
    """Área con icono, nombre y color (el color nunca va solo)."""
    w = QFrame(objectName="chip_area")
    w.setStyleSheet(f"#chip_area {{ background: {Z['fondo']}; border-radius: 11px; }}"
                    f"QLabel {{ background: transparent; color: {COLOR_AREA[area]}; font-size: 11px; font-weight: 700; }}")
    capa = QHBoxLayout(w)
    capa.setContentsMargins(9, 3, 9, 3)
    capa.setSpacing(5)
    dibujo = QLabel()
    dibujo.setPixmap(pixmap(ICONO_AREA[area], COLOR_AREA[area], 12))
    capa.addWidget(dibujo)
    capa.addWidget(QLabel(NOMBRE_AREA[area]))
    return w


def _boton(texto: str, nombre: str = "v_boton", dibujo: str | None = None, al_pulsar=None) -> QPushButton:
    b = QPushButton(texto, objectName=nombre, cursor=Qt.PointingHandCursor)
    if dibujo:
        b.setIcon(icono(dibujo, Z["sobre_acento"] if nombre == "v_primario" else Z["tinta"], 14))
    if al_pulsar:
        b.clicked.connect(lambda _=False: al_pulsar())
    return b


def _limpiar(capa):
    while capa.count():
        item = capa.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _limpiar(item.layout())


def _pagina() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    lienzo = QWidget(objectName="lienzo_vision")
    area.setWidget(lienzo)
    capa = QVBoxLayout(lienzo)
    capa.setContentsMargins(0, 4, 6, 8)
    capa.setSpacing(12)
    return area, capa


def _campo(capa, titulo: str, ayuda: str, limite: int = 200) -> QLineEdit:
    etiqueta = QLabel(titulo, objectName="v_paso")
    campo = QLineEdit(placeholderText=ayuda, maxLength=limite)
    campo.setAccessibleName(titulo)
    etiqueta.setBuddy(campo)
    grupo = QVBoxLayout()
    grupo.setSpacing(4)
    grupo.addWidget(etiqueta)
    grupo.addWidget(campo)
    capa.addLayout(grupo)
    return campo


# ------------------------------------------------------------------------------------------ la sección
class PantallaVision(QStackedWidget):
    guardar = Signal(object)                 # Meta nueva (sin id) o cambiada
    guardar_varias = Signal(object)          # [Meta] de la primera vez
    borrar = Signal(int)
    cumplir = Signal(int, bool)              # id, cumplida o reabrir
    fijar = Signal(int, bool)                # id, fijar o soltar
    enlazar = Signal(int, str, int, bool)    # meta, 'habito'|'tarea', id, enlazar o soltar
    foto_pedida = Signal(int)                # abrir el selector de archivos
    foto_soltada = Signal(int, str)
    foto_quitada = Signal(int)

    def __init__(self):
        super().__init__()
        self.setStyleSheet(ESTILO)
        self.fichas: list[Ficha] = []
        self.enlazables: tuple[list, list] = ([], [])       # hábitos y tareas: [(id, nombre)]
        self.area = "todas"
        self.abierta: int | None = None                     # id de la meta en el detalle
        self._borrando = False
        self._pintado = None                                # lo último dibujado: si nada cambió, no se redibuja
        self.anio, self.avanzaron = date.today().year, 0
        self._crear_lista()
        self.pagina_detalle, self.capa_detalle = _pagina()
        self.addWidget(self.pagina_detalle)
        self._crear_editor()
        self._crear_guia()

    # ------------------------------------------------------------------ datos
    def mostrar(self, fichas: list[Ficha], habitos: list[tuple[int, str]], tareas: list[tuple[int, str]], anio: int,
                avanzaron: int = 0):
        """avanzaron: cuántas metas activas se movieron desde el lunes."""
        foto = (repr(fichas), repr(habitos), repr(tareas), anio, avanzaron)
        if foto == self._pintado:
            return
        self._pintado = foto
        self.fichas, self.enlazables, self.anio, self.avanzaron = fichas, (habitos, tareas), anio, avanzaron
        self._pintar_lista()
        if self.currentIndex() == DETALLE:
            self._pintar_detalle()

    def ver_lista(self):
        self.abierta = None
        self.setCurrentIndex(LISTA)

    def ver_meta(self, id_: int):
        self.abierta, self._borrando = id_, False
        self._pintar_detalle()
        if self.abierta is not None:
            self.setCurrentIndex(DETALLE)
            self.pagina_detalle.verticalScrollBar().setValue(0)

    # ------------------------------------------------------------------ tablero
    def _crear_lista(self):
        self.pagina_lista, capa = _pagina()
        self.addWidget(self.pagina_lista)
        cabecera = QHBoxLayout()
        textos = QVBoxLayout()
        textos.setSpacing(0)
        self.titulo = QLabel(objectName="v_titulo")
        self.subtitulo = QLabel(objectName="v_sub")
        self.subtitulo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # angosta: se corta, no empuja
        textos.addWidget(self.titulo)
        textos.addWidget(self.subtitulo)
        cabecera.addLayout(textos, 1)
        self.b_nueva = _boton("Nueva meta", "v_primario", "mas", self.nueva)
        cabecera.addWidget(self.b_nueva, 0, Qt.AlignVCenter)
        capa.addLayout(cabecera)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.filtros: dict[str, QPushButton] = {}
        for clave in ("todas", *AREAS):
            b = QPushButton(NOMBRE_AREA.get(clave, "Todas"), objectName="v_filtro", checkable=True, cursor=Qt.PointingHandCursor)
            if clave in ICONO_AREA:
                b.setIcon(icono(ICONO_AREA[clave], COLOR_AREA[clave], 12))
                b.setIconSize(QSize(12, 12))
            b.clicked.connect(lambda _=False, c=clave: self._filtrar(c))
            self.filtros[clave] = b
            fila.addWidget(b)
        fila.addStretch()
        self.fila_filtros = QWidget()
        self.fila_filtros.setStyleSheet("background: transparent;")
        fila.setContentsMargins(0, 0, 0, 0)
        self.fila_filtros.setLayout(fila)
        capa.addWidget(self.fila_filtros)
        self.rejilla = QGridLayout()
        self.rejilla.setSpacing(12)
        capa.addLayout(self.rejilla)
        self.pie = QLabel(objectName="v_suave", wordWrap=True)
        capa.addWidget(self.pie)
        self.b_empezar = _boton("Empezar con 3 preguntas", "v_primario", None, self.empezar_guia)
        capa.addWidget(self.b_empezar, 0, Qt.AlignLeft)
        capa.addStretch()
        self.tarjetas: list[Tarjeta] = []

    def _filtrar(self, area: str):
        self.area = area
        self._pintar_lista()

    def _pintar_lista(self):
        activas = [f for f in self.fichas if f.meta.activa]
        self.titulo.setText(f"Tu visión {self.anio}")
        cumplidas = len(self.fichas) - len(activas)
        self.subtitulo.setText(f"{len(activas)} meta{'s' if len(activas) != 1 else ''}"
                               + (f" · {cumplidas} cumplida{'s' if cumplidas != 1 else ''}" if cumplidas else "")
                               + (f" · {self.avanzaron} avanz{'aron' if self.avanzaron != 1 else 'ó'} esta semana"
                                  if self.avanzaron else "")
                               if self.fichas else "lo que quieres lograr, y qué hacer hoy para llegar")
        if self.area != "todas" and not any(f.meta.area == self.area for f in self.fichas):
            self.area = "todas"
        for clave, b in self.filtros.items():
            b.setChecked(clave == self.area)
            b.setVisible(clave == "todas" or any(f.meta.area == clave for f in self.fichas))
        self.fila_filtros.setVisible(len({f.meta.area for f in self.fichas}) > 1)
        self.b_nueva.setVisible(bool(self.fichas))
        self.b_nueva.setEnabled(len(activas) < MAXIMO_METAS)
        self.b_nueva.setToolTip("" if len(activas) < MAXIMO_METAS
                                else f"Ya tienes {MAXIMO_METAS} metas activas: cumple o borra una para agregar otra")
        _limpiar(self.rejilla)
        self.tarjetas = []
        for f in sorted(self.fichas, key=lambda f: not f.meta.activa):
            if self.area in ("todas", f.meta.area):
                t = Tarjeta(f)
                t.abierta.connect(self.ver_meta)
                self.tarjetas.append(t)
        self._acomodar()
        del_dia = next((f for f in self.fichas if f.del_dia), None)
        self.b_empezar.setVisible(not self.fichas)
        if not self.fichas:
            self.pie.setText("Todavía no tienes metas. Te hago tres preguntas (qué quieres, qué te frena y qué harás si "
                             "pasa) y armo tu tablero.")
        elif del_dia:
            self.pie.setText(f"Meta de hoy: {del_dia.meta.titulo}. " + (
                "La fijaste: se queda hasta que la sueltes." if del_dia.fijada
                else "Cambia sola cada mañana; ábrela y pulsa «Fijar» para que se quede."))
        else:
            self.pie.setText("")
        self.pie.setVisible(bool(self.pie.text()))

    def _acomodar(self):
        """Dos columnas, o una si la ventana es angosta."""
        columnas = 2 if self.width() >= ANCHO_DOS_COLUMNAS else 1
        for clave, b in self.filtros.items():           # angosta: solo el icono; el nombre va en la ayuda
            nombre = NOMBRE_AREA.get(clave, "Todas")
            corto = columnas == 1 and clave != "todas" and clave != self.area
            b.setText("" if corto else nombre)
            b.setToolTip(nombre if corto else "")
            b.setAccessibleName(nombre)
        for i, t in enumerate(self.tarjetas):
            self.rejilla.addWidget(t, i // columnas, i % columnas)
        for c in range(2):
            self.rejilla.setColumnStretch(c, 1 if c < columnas else 0)
        self._columnas = columnas

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.tarjetas and (2 if self.width() >= ANCHO_DOS_COLUMNAS else 1) != self._columnas:
            self._acomodar()

    # ------------------------------------------------------------------ una meta
    def _pintar_detalle(self):
        f = next((x for x in self.fichas if x.meta.id == self.abierta), None)
        if f is None:                                    # la borraron
            self.ver_lista()
            return
        capa, m = self.capa_detalle, f.meta
        _limpiar(capa)
        volver = _boton("Visión", "v_enlace", None, self.ver_lista)
        volver.setIcon(icono("volver", Z["acento_tinta"], 14))
        volver.setAccessibleName("Volver al tablero de visión")
        capa.addWidget(volver, 0, Qt.AlignLeft)

        arriba = QHBoxLayout()
        arriba.setSpacing(16)
        foto = Foto(f.imagen, COLOR_AREA[m.area], 112, editable=True)
        foto.setFixedWidth(150)
        foto.pedida.connect(lambda: self.foto_pedida.emit(m.id))
        foto.soltada.connect(lambda ruta: self.foto_soltada.emit(m.id, ruta))
        self.foto = foto
        columna_foto = QVBoxLayout()
        columna_foto.setSpacing(2)
        columna_foto.addWidget(foto)
        if f.imagen:
            columna_foto.addWidget(_boton("Quitar foto", "v_enlace", None, lambda: self.foto_quitada.emit(m.id)), 0, Qt.AlignHCenter)
        columna_foto.addStretch()
        arriba.addLayout(columna_foto)
        textos = QVBoxLayout()
        textos.setSpacing(6)
        textos.addWidget(_chip(m.area), 0, Qt.AlignLeft)
        textos.addWidget(QLabel(m.titulo, objectName="v_titulo", wordWrap=True, textFormat=Qt.PlainText))
        partes = [f"cumplida el {m.cumplida:%d/%m/%Y}" if m.cumplida else f"para el {m.fecha:%d/%m/%Y}" if m.fecha else "sin fecha",
                  "sin avance que medir" if f.avance is None else f"{f.avance} %"]
        self.datos_detalle = QLabel(" · ".join(partes), objectName="v_sub")
        textos.addWidget(self.datos_detalle)
        botones = QHBoxLayout()
        botones.setSpacing(6)
        botones.addWidget(_boton("Editar", al_pulsar=lambda: self.editar(m)))
        self.b_cumplir = _boton("La cumplí" if m.activa else "Reabrir", dibujo="check" if m.activa else "repetir",
                                al_pulsar=lambda: self.cumplir.emit(m.id, m.activa))
        botones.addWidget(self.b_cumplir)
        self.b_fijar = _boton("Soltar" if f.fijada else "Fijar", dibujo="chincheta",
                              al_pulsar=lambda: self.fijar.emit(m.id, not f.fijada))
        self.b_fijar.setToolTip("Vuelve a rotar cada mañana" if f.fijada else "Que sea tu meta del día hasta que la sueltes")
        self.b_fijar.setVisible(m.activa)
        botones.addWidget(self.b_fijar)
        botones.addStretch()
        textos.addLayout(botones)
        textos.addStretch()
        arriba.addLayout(textos, 1)
        capa.addLayout(arriba)

        rejilla = QGridLayout()
        rejilla.setSpacing(12)
        for i, (titulo, texto, vacio) in enumerate((
                ("DESEO", m.deseo or m.titulo, ""), ("RESULTADO", m.resultado, "¿Cómo se vería lograda?"),
                ("OBSTÁCULO", m.obstaculo, "¿Qué de ti te frena?"), ("PLAN · SI… ENTONCES…", m.plan, "¿Qué harás si pasa?"))):
            caja = QFrame(objectName="v_plan" if titulo.startswith("PLAN") and texto else "v_caja")
            c = QVBoxLayout(caja)
            c.setContentsMargins(14, 11, 14, 12)
            c.setSpacing(4)
            sobre = QLabel(titulo, objectName="v_sobre")
            if titulo == "OBSTÁCULO":
                sobre.setStyleSheet("color: #ffb27f;")
            c.addWidget(sobre)
            c.addWidget(QLabel(texto or vacio, objectName="" if texto else "v_suave", wordWrap=True, textFormat=Qt.PlainText))
            c.addStretch()
            rejilla.addWidget(caja, i // 2, i % 2)
        rejilla.setColumnStretch(0, 1)
        rejilla.setColumnStretch(1, 1)
        capa.addLayout(rejilla)

        caja = QFrame(objectName="v_caja")
        c = QVBoxLayout(caja)
        c.setContentsMargins(14, 10, 14, 8)
        c.setSpacing(0)
        titulo = QHBoxLayout()
        titulo.addWidget(QLabel("LO QUE LA MUEVE", objectName="v_sobre"))
        titulo.addStretch()
        self.b_enlazar = _boton("+ Enlazar hábito o tarea", "v_enlace", None, lambda: self._menu_enlazar(f))
        titulo.addWidget(self.b_enlazar)
        c.addLayout(titulo)
        self.textos_enlaces = []
        for tipo, id_, nombre, dato in ([("habito", i, n, r) for i, n, r in f.habitos]
                                        + [("tarea", i, n, "hecha" if hecha else cuando) for i, n, cuando, hecha in f.tareas]):
            fila = QFrame(objectName="v_fila")
            fila.setMinimumHeight(40)
            r = QHBoxLayout(fila)
            r.setContentsMargins(0, 4, 0, 4)
            r.setSpacing(10)
            clase = QLabel("HÁBITO" if tipo == "habito" else "TAREA", alignment=Qt.AlignCenter)
            fondo, tinta = (Z["superficie_alta"], Z["acento_tinta"]) if tipo == "habito" else ("#2a1f45", "#d8ceff")
            clase.setStyleSheet(f"background: {fondo}; color: {tinta}; border-radius: 9px; padding: 2px 8px; font-size: 10px; "
                                "font-weight: 700;")
            clase.setFixedSize(62, 20)
            r.addWidget(clase, 0, Qt.AlignVCenter)
            r.addWidget(_corta(nombre, "v_paso"), 1)
            r.addWidget(QLabel(dato, objectName="v_mono"))
            quitar = QPushButton("", objectName="mini", cursor=Qt.PointingHandCursor, toolTip="Desenlazar (no se borra)")
            quitar.setIcon(icono("x", Z["tinta_suave"], 14))
            quitar.setFixedSize(28, 28)
            quitar.setAccessibleName(f"Desenlazar {nombre}")
            quitar.clicked.connect(lambda _=False, t=tipo, i=id_: self.enlazar.emit(m.id, t, i, False))
            r.addWidget(quitar)
            c.addWidget(fila)
            self.textos_enlaces.append(f"{clase.text()} {nombre} {dato}".strip())
        if not f.enlaces:
            c.addWidget(QLabel("Una meta avanza con lo que haces: enlaza al menos un hábito o una tarea.",
                               objectName="v_suave", wordWrap=True))
        capa.addWidget(caja)

        pie = QHBoxLayout()
        if self._borrando:
            pie.addWidget(QLabel("¿Borrar esta meta? Tus hábitos y tareas quedan.", objectName="v_error"), 1)
            pie.addWidget(_boton("No", al_pulsar=lambda: self._preguntar_borrar(False)))
            self.b_borrar = _boton("Sí, borrar", "v_peligro", None, lambda: self.borrar.emit(m.id))
        else:
            pie.addStretch()
            self.b_borrar = _boton("Borrar meta", "v_enlace", None, lambda: self._preguntar_borrar(True))
        pie.addWidget(self.b_borrar)
        capa.addLayout(pie)
        capa.addStretch()

    def _preguntar_borrar(self, si: bool):
        self._borrando = si
        self._pintar_detalle()

    def menu_enlazar(self, f: Ficha) -> QMenu:
        """Lo que todavía no está enlazado a esta meta, por tipo."""
        menu = QMenu(self)
        ya = {("habito", i) for i, *_ in f.habitos} | {("tarea", i) for i, *_ in f.tareas}
        for titulo, tipo, cosas in (("Hábitos", "habito", self.enlazables[0]), ("Tareas", "tarea", self.enlazables[1])):
            libres = [(i, n) for i, n in cosas if (tipo, i) not in ya]
            if libres:
                menu.addSection(titulo)
                for i, nombre in libres:
                    accion = menu.addAction(nombre.replace("&", "&&"))
                    accion.triggered.connect(lambda _=False, t=tipo, x=i: self.enlazar.emit(f.meta.id, t, x, True))
        if menu.isEmpty():
            menu.addAction("Primero anota un hábito o una tarea arriba").setEnabled(False)
        return menu

    def _menu_enlazar(self, f: Ficha):
        self._menu = self.menu_enlazar(f)                 # se guarda: si no, Python lo borra al salir
        self._menu.popup(self.b_enlazar.mapToGlobal(self.b_enlazar.rect().bottomLeft()))

    # ------------------------------------------------------------------ crear y editar
    def _crear_editor(self):
        self.pagina_editor, capa = _pagina()
        self.addWidget(self.pagina_editor)
        self.editor_titulo = QLabel(objectName="v_titulo")
        capa.addWidget(self.editor_titulo)
        self.c_titulo = _campo(capa, "Meta", "Dormir antes de las 23:00", 80)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        self.c_area = QComboBox()
        self.c_area.setAccessibleName("Área")
        for a in AREAS:
            self.c_area.addItem(icono(ICONO_AREA[a], COLOR_AREA[a], 14), NOMBRE_AREA[a], a)
        self.c_area.activated.connect(lambda _: setattr(self, "_area_elegida", True))
        self.c_titulo.textChanged.connect(self._proponer_area)
        fila.addWidget(QLabel("Área", objectName="v_paso"))
        fila.addWidget(self.c_area)
        fila.addSpacing(8)
        self.c_con_fecha = Casilla("Para el")
        self.c_fecha = QDateEdit(calendarPopup=True)
        self.c_fecha.setDisplayFormat("dd/MM/yyyy")
        self.c_fecha.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
        self.c_fecha.setAccessibleName("Para cuándo")
        self.c_con_fecha.toggled.connect(self.c_fecha.setEnabled)
        fila.addWidget(self.c_con_fecha)
        fila.addWidget(self.c_fecha)
        fila.addStretch()
        capa.addLayout(fila)
        self.c_deseo = _campo(capa, "Deseo · qué quieres, con más detalle", "Dormir antes de las 23:00 de lunes a viernes")
        self.c_resultado = _campo(capa, "Resultado · cómo se vería lograda", "Me despierto sin pelear con la alarma")
        self.c_obstaculo = _campo(capa, "Obstáculo · qué de ti te frena", "Me quedo programando hasta tarde")
        self.c_si = _campo(capa, "Plan · si pasa esto…", "a las 22:30 sigo en la laptop")
        self.c_entonces = _campo(capa, "…entonces hago esto", "guardo, la cierro y dejo el celular lejos")
        self.editor_error = QLabel(objectName="v_error")
        self.editor_error.hide()
        capa.addWidget(self.editor_error)
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(_boton("Cancelar", al_pulsar=self._cerrar_editor))
        self.b_guardar = _boton("Guardar", "v_primario", None, self._al_guardar)
        botones.addWidget(self.b_guardar)
        capa.addLayout(botones)
        capa.addStretch()
        self._editando: Meta | None = None
        self._area_elegida = False
        for campo in (self.c_titulo, self.c_deseo, self.c_resultado, self.c_obstaculo, self.c_si, self.c_entonces):
            campo.returnPressed.connect(self._al_guardar)

    def nueva(self, titulo: str = ""):
        self._abrir_editor(Meta(titulo), "Nueva meta")

    def editar(self, m: Meta):
        self._abrir_editor(m, "Editar meta")

    def _abrir_editor(self, m: Meta, titulo: str):
        self._editando = m
        self._area_elegida = m.id is not None               # al editar no se cambia sola
        self.editor_titulo.setText(titulo)
        self.c_titulo.setText(m.titulo)
        self.c_area.setCurrentIndex(self.c_area.findData(m.area if m.id is not None else inferir_area(m.titulo)))
        fin = m.fecha or date(self.anio, 12, 31)
        self.c_fecha.setDate(QDate(fin.year, fin.month, fin.day))
        self.c_con_fecha.setChecked(m.fecha is not None)
        self.c_fecha.setEnabled(m.fecha is not None)
        for campo, valor in ((self.c_deseo, m.deseo), (self.c_resultado, m.resultado), (self.c_obstaculo, m.obstaculo),
                             (self.c_si, m.plan_si), (self.c_entonces, m.plan_entonces)):
            campo.setText(valor)
        self.editor_error.hide()
        self.setCurrentIndex(EDITOR)
        self.pagina_editor.verticalScrollBar().setValue(0)
        self.c_titulo.setFocus()

    def _proponer_area(self, texto: str):
        if not self._area_elegida:
            self.c_area.setCurrentIndex(self.c_area.findData(inferir_area(texto)))

    def _cerrar_editor(self):
        if self._editando and self._editando.id is not None:
            self.ver_meta(self._editando.id)
        else:
            self.ver_lista()

    def _al_guardar(self):
        titulo = " ".join(self.c_titulo.text().split())
        if not titulo:
            self.editor_error.setText("Escribe la meta: es lo único obligatorio.")
            self.editor_error.show()
            self.c_titulo.setFocus()
            return
        si, entonces = limpiar_plan(self.c_si.text(), self.c_entonces.text())
        self.guardar.emit(replace(
            self._editando, titulo=titulo[0].upper() + titulo[1:], area=self.c_area.currentData(), deseo=self.c_deseo.text().strip(),
            resultado=self.c_resultado.text().strip(), obstaculo=self.c_obstaculo.text().strip(), plan_si=si,
            plan_entonces=entonces, fecha=self.c_fecha.date().toPython() if self.c_con_fecha.isChecked() else None))

    # ------------------------------------------------------------------ primera vez
    def _crear_guia(self):
        self.pagina_guia, capa = _pagina()
        self.addWidget(self.pagina_guia)
        pasos = QHBoxLayout()
        pasos.setSpacing(8)
        self.rayas = []
        for nombre in ("1 · Qué quieres", "2 · Qué te frena", "3 · Tu plan"):
            columna = QVBoxLayout()
            columna.setSpacing(6)
            raya = QFrame()
            raya.setFixedHeight(5)
            columna.addWidget(raya)
            etiqueta = QLabel(nombre, objectName="v_suave")
            columna.addWidget(etiqueta)
            pasos.addLayout(columna, 1)
            self.rayas.append((raya, etiqueta))
        capa.addLayout(pasos)
        self.guia_titulo = QLabel(objectName="v_titulo", wordWrap=True)
        self.guia_ayuda = QLabel(objectName="v_suave", wordWrap=True)
        capa.addWidget(self.guia_titulo)
        capa.addWidget(self.guia_ayuda)
        self.guia_metas = QPlainTextEdit(placeholderText="Aprobar todo el ciclo\nDormir antes de las 23:00")
        self.guia_metas.setAccessibleName("Tus metas, una por línea")
        self.guia_metas.setTabChangesFocus(True)
        self.guia_metas.setFixedHeight(150)
        capa.addWidget(self.guia_metas)
        self.capa_preguntas = QVBoxLayout()
        self.capa_preguntas.setSpacing(12)
        capa.addLayout(self.capa_preguntas)
        self.guia_error = QLabel(objectName="v_error", wordWrap=True)
        capa.addWidget(self.guia_error)
        fila = QHBoxLayout()
        self.b_despues = _boton("Lo hago después", "v_enlace", None, self.ver_lista)
        self.b_atras = _boton("Atrás", al_pulsar=lambda: self._paso_guia(self._paso - 1))
        self.b_siguiente = _boton("Siguiente", "v_primario", None, self._avanzar_guia)
        fila.addWidget(self.b_despues)
        fila.addStretch()
        fila.addWidget(self.b_atras)
        fila.addWidget(self.b_siguiente)
        capa.addLayout(fila)
        capa.addStretch()
        self._paso = 0
        self._borrador: list[Meta] = []
        self._campos_guia: list = []

    def empezar_guia(self):
        self._borrador = []
        self.guia_metas.clear()
        self.setCurrentIndex(GUIA)
        self._paso_guia(0)

    def _guardar_paso(self):
        """Pasa lo escrito en la pantalla actual al borrador (también al ir hacia atrás)."""
        if self._paso == 0:
            antes = {m.titulo: m for m in self._borrador}
            self._borrador = [antes.get(t) or Meta(t[:80], inferir_area(t)) for t in leer_metas(self.guia_metas.toPlainText())]
        elif self._paso == 1:
            for m, (area, obstaculo) in zip(self._borrador, self._campos_guia):
                m.area, m.obstaculo = area.currentData(), obstaculo.text().strip()
        else:
            for m, (si, entonces) in zip(self._borrador, self._campos_guia):
                m.plan_si, m.plan_entonces = limpiar_plan(si.text(), entonces.text())

    def _avanzar_guia(self):
        self._guardar_paso()
        if self._paso == 0 and not self._borrador:
            self.guia_error.setText("Escribe al menos una meta.")
            self.guia_error.show()
            return
        if self._paso == 0 and len(self._borrador) > MAXIMO_METAS:
            self.guia_error.setText(f"Son {len(self._borrador)}. Deja las {MAXIMO_METAS} que más te importan: con más, ninguna avanza.")
            self.guia_error.show()
            return
        if self._paso < 2:
            self._paso_guia(self._paso + 1, guardar=False)
            return
        self.guardar_varias.emit(self._borrador)
        self.ver_lista()

    def _paso_guia(self, paso: int, guardar: bool = True):
        if guardar and paso < self._paso:
            self._guardar_paso()
        self._paso = paso
        titulos = (f"¿Qué quieres lograr en {self.anio}?", "¿Qué te frena en cada una?", "Si eso pasa, ¿qué harás?")
        ayudas = (f"Una meta por línea, con tus palabras. La foto y los detalles van después. Mejor pocas: hasta {MAXIMO_METAS}.",
                  "Algo tuyo, no de los demás: es lo que sí puedes cambiar. Revisa también el área que propuse. Puedes dejar vacíos.",
                  "Un plan concreto para el momento en que aparezca el obstáculo. Puedes completarlo después.")
        self.guia_titulo.setText(titulos[paso])
        self.guia_ayuda.setText(ayudas[paso])
        for i, (raya, etiqueta) in enumerate(self.rayas):
            raya.setStyleSheet(f"background: {Z['acento'] if i <= paso else Z['linea']}; border-radius: 2px;")
            etiqueta.setStyleSheet(f"color: {Z['tinta'] if i == paso else Z['tinta_suave']}; font-weight: {700 if i == paso else 600};")
        self.guia_metas.setVisible(paso == 0)
        self.guia_error.hide()
        self.b_atras.setVisible(paso > 0)
        self.b_siguiente.setText("Crear mi visión" if paso == 2 else "Siguiente")
        _limpiar(self.capa_preguntas)
        self._campos_guia = []
        for m in self._borrador if paso else ():
            caja = QFrame(objectName="v_caja")
            c = QVBoxLayout(caja)
            c.setContentsMargins(14, 11, 14, 12)
            c.setSpacing(8)
            cabecera = QHBoxLayout()
            cabecera.addWidget(_corta(m.titulo, "v_meta"), 1)
            c.addLayout(cabecera)
            if paso == 1:
                area = QComboBox()
                area.setAccessibleName(f"Área de {m.titulo}")
                for a in AREAS:
                    area.addItem(icono(ICONO_AREA[a], COLOR_AREA[a], 14), NOMBRE_AREA[a], a)
                area.setCurrentIndex(area.findData(m.area))
                cabecera.addWidget(area)
                obstaculo = QLineEdit(m.obstaculo, placeholderText="Me quedo con el celular hasta tarde", maxLength=200)
                obstaculo.setAccessibleName(f"Qué te frena en {m.titulo}")
                c.addWidget(obstaculo)
                self._campos_guia.append((area, obstaculo))
            else:
                if m.obstaculo:
                    c.addWidget(QLabel(f"Te frena: {m.obstaculo}", objectName="v_suave", wordWrap=True, textFormat=Qt.PlainText))
                si = QLineEdit(m.plan_si, placeholderText="Si… a las 22:30 sigo en la laptop", maxLength=200)
                si.setAccessibleName(f"Si pasa esto, en {m.titulo}")
                entonces = QLineEdit(m.plan_entonces, placeholderText="entonces… guardo y la cierro", maxLength=200)
                entonces.setAccessibleName(f"Entonces hago esto, en {m.titulo}")
                c.addWidget(si)
                c.addWidget(entonces)
                self._campos_guia.append((si, entonces))
            self.capa_preguntas.addWidget(caja)
        self.pagina_guia.verticalScrollBar().setValue(0)
        if paso == 0:
            self.guia_metas.setFocus()
        elif self._campos_guia:
            self._campos_guia[0][-1 if paso == 1 else 0].setFocus()
