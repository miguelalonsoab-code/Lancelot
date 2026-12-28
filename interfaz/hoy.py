"""
Pantalla «Hoy» del panel (v3.27, rediseño): lo primero que ves al abrir Lancelot.

    ┌ LO SIGUIENTE ─────────────┐  ┌ HÁBITOS DE HOY ──────────┐
    │ Comprar pan   en 4 h 43   │  │ (llegan en la v3.28)     │
    │ [Hecho] [Posponer]        │  ├ ESTUDIO HOY ─────────────┤
    ├ PENDIENTES · 4 ─ Ver todo ┤  │ ▓▓▓▓░░░░  45 / 90 min    │
    │ ○ Pagar la luz  [Vencida] │  ├ TU DÍA ──────────────────┤
    │ ○ Comprar pan   hoy 19:30 │  │ ▌Trabajo   08:30–17:30   │
    └───────────────────────────┘  └──────────────────────────┘

Solo dibuja: los datos los calcula el asistente (Asistente._mostrar_inicio). Con la ventana angosta (< 600 px) las
dos columnas se apilan en una. Diseño: lienzo «Lancelot — rediseño 2027», tema Zafiro (interfaz/tema.py).
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QBoxLayout, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QStyle, QStyleOptionButton, QStylePainter, QVBoxLayout, QWidget)

from config import COLORES
from interfaz.iconos import icono
from interfaz.tema import ZAFIRO as Z, familia
from interfaz.vision import COLOR_AREA, Anillo, _chip
from nucleo.almacen import Tarea
from nucleo.estadisticas import DIAS_LARGOS
from nucleo.importantes import describir_dias
from nucleo.interprete import describir_atraso, describir_fecha

MAX_PENDIENTES = 5                  # el resto, en «Ver todo» (sección Tareas)
ANCHO_DOS_COLUMNAS = 600            # por debajo, una sola columna

ESTILO = f"""
#tarjeta {{ background: {Z['superficie']}; border: 1px solid {Z['linea']}; border-radius: 18px; }}
#siguiente {{ background: {Z['acento_suave']}; border: none; border-radius: 18px; }}
#tarjeta QLabel, #siguiente QLabel {{ background: transparent; }}
#sobre {{ color: {Z['tinta_suave']}; font-size: 11px; font-weight: 700; letter-spacing: 1.2px; }}
#siguiente #sobre {{ color: {Z['acento_tinta']}; }}
#sig_titulo {{ font-size: 19px; font-weight: 700; }}
#sig_cuando, #cuenta {{ font-family: {familia(False)}; font-size: 12px; color: #cfe0ff; }}
#h_titulo {{ font-size: 14px; font-weight: 600; }}
#h_cuando {{ font-family: {familia(False)}; font-size: 12px; color: {Z['tinta_suave']}; }}
#h_cuando[vencida="true"] {{ color: {Z['peligro']}; }}
#tarjeta QLabel#chip_vencida {{ background: #3a1c0c; color: #ffb27f; border-radius: 10px; padding: 2px 8px; font-size: 11px;
                 font-weight: 700; }}
#fila_pend {{ border-top: 1px solid {Z['linea']}; background: transparent; }}
#marcar {{ border: 1.5px solid {Z['linea_fuerte']}; border-radius: 11px; background: transparent; padding: 0; }}
#marcar:hover {{ border-color: {Z['exito']}; background: {Z['superficie_alta']}; }}
#ver_todo {{ border: none; background: transparent; color: {Z['acento_tinta']}; font-size: 12px; padding: 2px 4px; }}
#ver_todo:hover {{ color: {Z['tinta']}; }}
#nombre_habito {{ border: none; background: transparent; padding: 0; text-align: left; font-size: 14px; font-weight: 600;
                 color: {Z['tinta']}; }}
#nombre_habito:hover {{ color: {Z['acento_tinta']}; }}
#dia_habito {{ border-radius: 14px; font-size: 11px; font-weight: 700; padding: 0; border: 1.5px solid {Z['linea_fuerte']}; color: {Z['tinta_suave']};
               background: transparent; }}
#dia_habito[estado="hecho"] {{ background: {Z['acento']}; border-color: {Z['acento']}; color: {Z['sobre_acento']}; }}
#dia_habito[estado="hoy"] {{ border: 2px dashed {Z['acento']}; color: {Z['tinta']}; }}
#dia_habito[estado="futuro"], #dia_habito[estado="no_toca"] {{ border: 1px solid {Z['linea']}; color: {Z['tinta_suave']}; }}
#dia_habito[estado="no_toca"] {{ color: {Z['linea_fuerte']}; }}
QPushButton#dia_habito:hover {{ border-color: {Z['acento_tinta']}; }}
#mono {{ font-family: {familia(False)}; font-size: 12px; color: {Z['tinta_suave']}; }}
#mono_claro {{ font-family: {familia(False)}; font-size: 12px; color: {Z['tinta']}; }}
#exito {{ font-family: {familia(False)}; font-size: 12px; color: {Z['exito']}; }}
#texto_suave {{ color: {Z['tinta_suave']}; font-size: 12px; }}
#d_nombre {{ font-size: 13px; font-weight: 600; }}
QProgressBar {{ background: {Z['superficie_alta']}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {Z['acento']}; border-radius: 4px; }}
QProgressBar[cumplida="true"]::chunk {{ background: {Z['exito']}; }}
#primario {{ background: {Z['acento']}; color: {Z['sobre_acento']}; border: 1px solid {Z['acento']}; border-radius: 17px;
             padding: 7px 14px; font-weight: 700; }}
#primario:hover {{ background: {Z['acento_tinta']}; }}
#secundario {{ background: transparent; color: {Z['tinta']}; border: 1px solid {Z['acento_tinta']}; border-radius: 17px;
               padding: 7px 14px; font-weight: 600; }}
#secundario:hover {{ background: {Z['superficie_alta']}; }}
QScrollArea, #lienzo_hoy {{ background: transparent; border: none; }}
"""


class Avatar(QWidget):
    """La cara de Lancelot en chiquito para la barra lateral: círculo oscuro, anillo del color del estado, dos ojos."""

    def __init__(self, lado: int = 40, estado: str = "tranquilo"):
        super().__init__()
        self.estado = estado
        self.setFixedSize(lado, lado)
        self.setAccessibleName("Lancelot")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lado = self.width()
        p.setPen(QPen(QColor(COLORES.get(self.estado, Z["acento"])), 2))
        p.setBrush(QColor("#050a14"))
        p.drawEllipse(QRectF(2, 2, lado - 4, lado - 4))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(Z["tinta"]))
        ancho, alto = lado * 0.2, lado * 0.28
        for x in (lado * 0.5 - ancho * 1.25, lado * 0.5 + ancho * 0.25):
            p.drawRoundedRect(QRectF(x, lado * 0.5 - alto / 2, ancho, alto), ancho / 2, ancho / 2)
        p.end()


def _sobre(texto: str) -> QLabel:
    """Título de sección en mayúsculas pequeñas («LO SIGUIENTE»): el estilo overline del sistema de diseño."""
    return QLabel(texto.upper(), objectName="sobre")


def _tarjeta(nombre: str = "tarjeta") -> tuple[QFrame, QVBoxLayout]:
    marco = QFrame(objectName=nombre)
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(16, 14, 16, 14)
    capa.setSpacing(8)
    return marco, capa


def _limpiar(capa):
    while capa.count():
        item = capa.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _limpiar(item.layout())


def describir_cuenta(fecha: datetime, ahora: datetime) -> str:
    """'en 4 h 43 min', 'en 12 min', 'ahora' o 'hace 20 min'."""
    minutos = round((fecha - ahora).total_seconds() / 60)
    if abs(minutos) < 1:
        return "ahora"
    h, m = divmod(abs(minutos), 60)
    texto = (f"{h} h {m} min" if m else f"{h} h") if h else f"{m} min"
    if h >= 24:
        texto = f"{h // 24} día{'s' if h >= 48 else ''}"
    return f"en {texto}" if minutos > 0 else f"hace {texto}"


class NombreHabito(QPushButton):
    """El nombre, que al tocarlo abre el editor. Si no entra, termina en «…» (Qt lo cortaría a media letra)."""

    def paintEvent(self, e):
        opcion = QStyleOptionButton()
        self.initStyleOption(opcion)
        opcion.text = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width())
        QStylePainter(self).drawControl(QStyle.CE_PushButton, opcion)


class PantallaHoy(QScrollArea):
    completar = Signal(int)
    marcar_habito = Signal(int, str)       # v3.28: el círculo de un día, "AAAA-MM-DD" (marca o desmarca)
    editar_habito = Signal(int)            # v3.29.1: clic en el nombre
    nuevo_habito = Signal()                # «+ Nuevo hábito»
    ver_meta = Signal(int)                 # v3.29: tarjeta «Meta del día»
    ver_fechas = Signal()                  # v3.29.2: tarjeta «Se acerca»
    fijar_meta = Signal(int, bool)         # fijarla (se queda) o soltarla (vuelve a rotar)
    otra_meta = Signal()
    reprogramar = Signal(object, object)   # tarea, botón: abre el mismo menú de la sección Tareas («En 1 hora»…)
    ver_tareas = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        lienzo = QWidget(objectName="lienzo_hoy")
        lienzo.setStyleSheet(ESTILO)
        self.setWidget(lienzo)
        self.columnas = QBoxLayout(QBoxLayout.LeftToRight, lienzo)
        self.columnas.setContentsMargins(0, 4, 0, 4)
        self.columnas.setSpacing(14)
        izquierda, derecha = QVBoxLayout(), QVBoxLayout()
        izquierda.setSpacing(14)
        derecha.setSpacing(14)
        self.columnas.addLayout(izquierda, 1)
        self.columnas.addLayout(derecha, 1)

        # --- Lo siguiente
        self.tarjeta_siguiente, c = _tarjeta("siguiente")
        cabecera = QHBoxLayout()
        cabecera.addWidget(_sobre("Lo siguiente"))
        cabecera.addStretch()
        self.cuenta = QLabel(objectName="cuenta")
        cabecera.addWidget(self.cuenta)
        c.addLayout(cabecera)
        self.sig_titulo = QLabel(objectName="sig_titulo", wordWrap=True)
        self.sig_cuando = QLabel(objectName="sig_cuando")
        c.addWidget(self.sig_titulo)
        c.addWidget(self.sig_cuando)
        botones = QHBoxLayout()
        botones.setSpacing(8)
        self.b_hecho = QPushButton("Hecho", objectName="primario", cursor=Qt.PointingHandCursor)
        self.b_hecho.setIcon(icono("check", Z["sobre_acento"], 14))
        self.b_posponer = QPushButton("Posponer", objectName="secundario", cursor=Qt.PointingHandCursor,
                                      toolTip="En 1 hora, esta noche o mañana")
        self.b_hecho.clicked.connect(lambda: self._siguiente and self.completar.emit(self._siguiente.id))
        self.b_posponer.clicked.connect(lambda: self._siguiente and self.reprogramar.emit(self._siguiente, self.b_posponer))
        botones.addWidget(self.b_hecho)
        botones.addWidget(self.b_posponer)
        botones.addStretch()
        c.addLayout(botones)
        izquierda.addWidget(self.tarjeta_siguiente)

        # --- Pendientes
        tarjeta, c = _tarjeta()
        cabecera = QHBoxLayout()
        self.titulo_pendientes = _sobre("Pendientes")
        cabecera.addWidget(self.titulo_pendientes)
        cabecera.addStretch()
        ver = QPushButton("Ver todo", objectName="ver_todo", cursor=Qt.PointingHandCursor)
        ver.clicked.connect(self.ver_tareas.emit)
        cabecera.addWidget(ver)
        c.addLayout(cabecera)
        self.capa_pendientes = QVBoxLayout()
        self.capa_pendientes.setSpacing(0)
        c.addLayout(self.capa_pendientes)
        c.addStretch()
        izquierda.addWidget(tarjeta, 1)

        # --- Meta del día (v3.29): una sola, con su próximo paso. Sin metas anotadas, la tarjeta no aparece
        self.tarjeta_meta, c = _tarjeta()
        cabecera = QHBoxLayout()
        cabecera.addWidget(_sobre("Meta del día"))
        cabecera.addStretch()
        self.capa_area_meta = QHBoxLayout()
        cabecera.addLayout(self.capa_area_meta)
        c.addLayout(cabecera)
        self.capa_meta = QVBoxLayout()
        self.capa_meta.setSpacing(6)
        c.addLayout(self.capa_meta)
        self.tarjeta_meta.hide()
        derecha.addWidget(self.tarjeta_meta)

        # --- Se acerca (v3.29.2): cumpleaños y aniversarios de los próximos 30 días; si no hay, no aparece
        self.tarjeta_fechas, c = _tarjeta()
        cabecera = QHBoxLayout()
        cabecera.addWidget(_sobre("Se acerca"))
        cabecera.addStretch()
        ver = QPushButton("Ver fechas", objectName="ver_todo", cursor=Qt.PointingHandCursor)
        ver.clicked.connect(lambda: self.ver_fechas.emit())
        cabecera.addWidget(ver)
        c.addLayout(cabecera)
        self.capa_fechas = QVBoxLayout()
        self.capa_fechas.setSpacing(6)
        c.addLayout(self.capa_fechas)
        self.textos_fechas: list[str] = []
        self.tarjeta_fechas.hide()
        derecha.addWidget(self.tarjeta_fechas)

        # --- Hábitos de hoy (v3.28): una fila por hábito con los 7 días de la semana; el de hoy se marca con clic
        tarjeta, c = _tarjeta()
        cabecera = QHBoxLayout()
        cabecera.addWidget(_sobre("Hábitos de hoy"))
        cabecera.addStretch()
        self.cuenta_habitos = QLabel(objectName="exito")
        cabecera.addWidget(self.cuenta_habitos)
        c.addLayout(cabecera)
        self.capa_habitos = QVBoxLayout()
        self.capa_habitos.setSpacing(10)
        c.addLayout(self.capa_habitos)
        nuevo = QPushButton("+ Nuevo hábito", objectName="ver_todo", cursor=Qt.PointingHandCursor)
        nuevo.clicked.connect(self.nuevo_habito.emit)
        c.addWidget(nuevo, 0, Qt.AlignLeft)
        derecha.addWidget(tarjeta)

        # --- Estudio hoy
        tarjeta, c = _tarjeta()
        cabecera = QHBoxLayout()
        cabecera.addWidget(_sobre("Estudio hoy"))
        cabecera.addStretch()
        self.estudio_cifra = QLabel(objectName="mono_claro")
        cabecera.addWidget(self.estudio_cifra)
        c.addLayout(cabecera)
        self.barra_estudio = QProgressBar(textVisible=False)
        self.barra_estudio.setFixedHeight(8)
        self.barra_estudio.setAccessibleName("Avance de la meta de estudio de hoy")
        c.addWidget(self.barra_estudio)
        self.estudio_texto = QLabel(objectName="texto_suave", wordWrap=True)
        c.addWidget(self.estudio_texto)
        derecha.addWidget(tarjeta)

        # --- Tu día
        tarjeta, c = _tarjeta()
        c.addWidget(_sobre("Tu día"))
        self.capa_dia = QVBoxLayout()
        self.capa_dia.setSpacing(8)
        c.addLayout(self.capa_dia)
        c.addStretch()
        derecha.addWidget(tarjeta, 1)

        self._siguiente: Tarea | None = None
        self.textos_habitos: list[str] = []
        self._meta_pintada = None
        self.texto_meta = ""
        self.textos: list[str] = []          # lo último que se escribió en las filas (para las pruebas)

    # ------------------------------------------------------------------ disposición
    def resizeEvent(self, e):
        super().resizeEvent(e)
        una = self.viewport().width() < ANCHO_DOS_COLUMNAS
        self.columnas.setDirection(QBoxLayout.TopToBottom if una else QBoxLayout.LeftToRight)

    @property
    def una_columna(self) -> bool:
        return self.columnas.direction() == QBoxLayout.TopToBottom

    # ------------------------------------------------------------------ datos
    def mostrar(self, pendientes: list[Tarea], ahora: datetime, minutos_estudio: int, meta: int, texto_estudio: str,
                dia: list[tuple[str, str, str]], sugeridas: set[int] = frozenset()):
        """
        pendientes: todas las pendientes (como en la sección Tareas); dia: [(nombre, '08:30–17:30', color)].
        Lo siguiente = la próxima tarea o evento que todavía no llega; si no hay, la vencida más vieja.
        """
        self.textos = []
        vencidas = [t for t in pendientes if not t.es_evento and t.fecha <= ahora and t.id not in sugeridas]
        proximas = [t for t in pendientes if t not in vencidas and (t.fecha > ahora or t.es_evento or t.id in sugeridas)]
        self._siguiente = next((t for t in proximas if t.fecha > ahora), None) or (vencidas[0] if vencidas else None)
        self._mostrar_siguiente(ahora)

        _limpiar(self.capa_pendientes)
        lista = [t for t in vencidas + proximas if t is not self._siguiente][:MAX_PENDIENTES]
        self.titulo_pendientes.setText(f"PENDIENTES · {len(pendientes)}")
        for t in lista:
            self.capa_pendientes.addWidget(self._fila(t, ahora, t in vencidas))
        if not lista:
            vacio = QLabel("Nada más por ahora. Vas al día." if pendientes or self._siguiente
                           else "Escribe arriba para agregar una tarea.", objectName="texto_suave")
            self.capa_pendientes.addWidget(vacio)
            self.textos.append(vacio.text())

        meta = max(1, meta)
        self.estudio_cifra.setText(f"{minutos_estudio} / {meta} min")
        self.barra_estudio.setRange(0, meta)
        self.barra_estudio.setValue(min(minutos_estudio, meta))
        self.barra_estudio.setProperty("cumplida", minutos_estudio >= meta)
        self.barra_estudio.style().unpolish(self.barra_estudio)
        self.barra_estudio.style().polish(self.barra_estudio)
        falta = meta - minutos_estudio
        self.estudio_texto.setText(texto_estudio if falta > 0 else "Meta cumplida. Buen trabajo.")

        _limpiar(self.capa_dia)
        if dia is None:
            dia = [("Sin horario anotado", "", Z["linea_fuerte"])]
        elif not dia:
            dia = [("Nada más por hoy", "", Z["linea_fuerte"])]
        for nombre, horas, color in dia:
            fila = QHBoxLayout()
            fila.setSpacing(10)
            barra = QFrame()
            barra.setFixedSize(4, 26)
            barra.setStyleSheet(f"background: {color}; border-radius: 2px;")
            fila.addWidget(barra)
            etiqueta = QLabel(nombre, objectName="d_nombre")
            fila.addWidget(etiqueta, 1)
            fila.addWidget(QLabel(horas, objectName="mono"))
            self.capa_dia.addLayout(fila)
            self.textos.append(f"{nombre} {horas}".strip())

    def mostrar_habitos(self, filas: list[dict]):
        """
        v3.28. filas: [{id, nombre, racha: 'racha 4 días', semana: [7 estados], hoy: bool (lo marcaste),
        toca: bool, dias: ['AAAA-MM-DD' × 7], marcables: [7 bool]}]. v3.29.1: hoy y los días pasados de la semana son
        botones; el futuro y lo que no toca solo se mira.
        """
        _limpiar(self.capa_habitos)
        self.textos_habitos = []
        tocan = [f for f in filas if f["toca"]]
        self.cuenta_habitos.setText(f"{sum(1 for f in tocan if f['hoy'])} de {len(tocan)}" if tocan else "")
        if not filas:
            vacio = QLabel("Anota uno: «nuevo hábito: lavarme los dientes a las 6». Te lo recuerdo a esa hora y "
                           "llevo tu racha de la semana.", objectName="texto_suave", wordWrap=True)
            self.capa_habitos.addWidget(vacio)
            return
        for f in filas:
            fila = QVBoxLayout()
            fila.setSpacing(5)
            arriba = QHBoxLayout()
            nombre = NombreHabito(f["nombre"], objectName="nombre_habito", cursor=Qt.PointingHandCursor,
                                 toolTip=f"{f['nombre']} · clic para editar")
            nombre.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            nombre.setAccessibleName(f"Editar {f['nombre']}")
            nombre.clicked.connect(lambda _=False, i=f["id"]: self.editar_habito.emit(i))
            arriba.addWidget(nombre, 1)
            arriba.addWidget(QLabel(f["racha"], objectName="mono"))
            fila.addLayout(arriba)
            dias = QHBoxLayout()
            dias.setSpacing(5)
            for i, (letra, estado) in enumerate(zip("LMXJVSD", f["semana"])):
                if f["marcables"][i]:
                    cuando = "hoy" if i == f["indice_hoy"] else DIAS_LARGOS[i]
                    que = f"Desmarcar {cuando}" if estado == "hecho" else f"Marcar {cuando} como hecho"
                    celda = QPushButton(letra, objectName="dia_habito", cursor=Qt.PointingHandCursor, toolTip=que)
                    celda.setAccessibleName(f"{f['nombre']}: {que.lower()}")
                    celda.clicked.connect(lambda _=False, h=f["id"], d=f["dias"][i]: self.marcar_habito.emit(h, d))
                else:
                    celda = QLabel(letra, objectName="dia_habito", alignment=Qt.AlignCenter)
                celda.setProperty("estado", estado)
                celda.setFixedSize(28, 28)
                dias.addWidget(celda)
            dias.addStretch()
            fila.addLayout(dias)
            self.capa_habitos.addLayout(fila)
            self.textos_habitos.append(f"{f['nombre']} · {f['racha']} · " + "".join(
                {"hecho": "●", "hoy": "◌", "falta": "○", "futuro": "·", "no_toca": "-"}[e] for e in f["semana"]))

    def mostrar_fechas(self, fechas: list[dict]):
        """v3.29.2. Las de los próximos 30 días (hasta 3). Dice cuántas ideas de regalo hay, no cuáles."""
        _limpiar(self.capa_fechas)
        self.textos_fechas = []
        for f in fechas[:3]:
            fila = QHBoxLayout()
            nombre = QLabel(f["titulo"], objectName="h_titulo", wordWrap=True)
            fila.addWidget(nombre, 1)
            fila.addWidget(QLabel(describir_dias(f["dias"]), objectName="mono_claro"))
            self.capa_fechas.addLayout(fila)
            detalle = "" if f["clase"] == "otra" or not f["persona"] else (
                f"{f['ideas']} idea{'s' if f['ideas'] != 1 else ''} de regalo" if f["ideas"] else "sin ideas de regalo todavía")
            if detalle:
                self.capa_fechas.addWidget(QLabel(detalle, objectName="texto_suave"))
            self.textos_fechas.append(" · ".join(x for x in (f["titulo"], describir_dias(f["dias"]), detalle) if x))
        self.tarjeta_fechas.setVisible(bool(fechas))

    def mostrar_meta(self, f, varias: bool):
        """v3.29. f: la Ficha de la meta del día (interfaz/vision.py) o None; varias: hay más de una para rotar."""
        clave = (repr(f), varias)
        if clave == self._meta_pintada:
            return
        self._meta_pintada = clave
        self.tarjeta_meta.setVisible(f is not None)
        _limpiar(self.capa_meta)
        _limpiar(self.capa_area_meta)
        if f is None:
            return
        m = f.meta
        self.capa_area_meta.addWidget(_chip(m.area))
        fila = QHBoxLayout()
        fila.setSpacing(12)
        fila.addWidget(Anillo(f.avance, COLOR_AREA[m.area], 44), 0, Qt.AlignTop)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addWidget(QLabel(m.titulo, objectName="h_titulo", wordWrap=True, textFormat=Qt.PlainText))
        if m.resultado:
            textos.addWidget(QLabel(f"Por qué: {m.resultado}", objectName="texto_suave", wordWrap=True, textFormat=Qt.PlainText))
        paso = f"{f.paso} · {f.cuando}" if f.paso else "Enlaza un hábito o una tarea para que avance"
        textos.addWidget(QLabel(paso, objectName="d_nombre", wordWrap=True, textFormat=Qt.PlainText))
        fila.addLayout(textos, 1)
        self.capa_meta.addLayout(fila)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        self.b_fijar_meta = QPushButton("Soltar" if f.fijada else "Fijar esta", objectName="ver_todo", cursor=Qt.PointingHandCursor,
                                        toolTip="Vuelve a rotar cada mañana" if f.fijada else "Que se quede hasta que la sueltes")
        self.b_fijar_meta.setIcon(icono("chincheta", Z["acento_tinta"], 12))
        self.b_fijar_meta.clicked.connect(lambda: self.fijar_meta.emit(m.id, not f.fijada))
        self.b_otra_meta = QPushButton("Otra meta", objectName="ver_todo", cursor=Qt.PointingHandCursor)
        self.b_otra_meta.clicked.connect(self.otra_meta.emit)
        ver = QPushButton("Ver", objectName="ver_todo", cursor=Qt.PointingHandCursor)
        ver.setAccessibleName(f"Ver la meta {m.titulo}")
        ver.clicked.connect(lambda: self.ver_meta.emit(m.id))
        if varias:                                       # con una sola no hay nada que rotar
            botones.addWidget(self.b_fijar_meta)
            if not f.fijada:
                botones.addWidget(self.b_otra_meta)
        botones.addStretch()
        botones.addWidget(ver)
        self.capa_meta.addLayout(botones)
        self.texto_meta = f"{m.titulo} · {paso}"

    def _mostrar_siguiente(self, ahora: datetime):
        t = self._siguiente
        if not t:
            self.sig_titulo.setText("Nada pendiente")
            self.sig_cuando.setText("Escribe o di «Lancelot» para anotar algo.")
            self.cuenta.setText("")
        else:
            self.sig_titulo.setText(t.visible)
            self.sig_cuando.setText(describir_atraso(t.fecha, ahora) if t.fecha <= ahora and not t.es_evento
                                    else describir_fecha(t.fecha, ahora))
            self.cuenta.setText(describir_cuenta(t.fecha, ahora))
        for b in (self.b_hecho, self.b_posponer):
            b.setVisible(bool(t))
        self.b_posponer.setVisible(bool(t) and not t.es_evento)

    def _fila(self, t: Tarea, ahora: datetime, vencida: bool) -> QWidget:
        fila = QWidget(objectName="fila_pend")
        fila.setMinimumHeight(46)
        capa = QHBoxLayout(fila)
        capa.setContentsMargins(0, 6, 0, 6)
        capa.setSpacing(10)
        marcar = QPushButton("", objectName="marcar", cursor=Qt.PointingHandCursor, toolTip="Marcar como hecha")
        marcar.setAccessibleName(f"Marcar {t.visible} como hecha")
        marcar.setFixedSize(22, 22)
        marcar.clicked.connect(lambda _=False, i=t.id: self.completar.emit(i))
        capa.addWidget(marcar)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        titulo = QLabel(t.visible, objectName="h_titulo")
        titulo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)        # largo: se corta, no ensancha
        cuando = QLabel(describir_atraso(t.fecha, ahora) if vencida else describir_fecha(t.fecha, ahora),
                        objectName="h_cuando")
        cuando.setProperty("vencida", vencida)
        textos.addWidget(titulo)
        textos.addWidget(cuando)
        capa.addLayout(textos, 1)
        if vencida:
            capa.addWidget(QLabel("Vencida", objectName="chip_vencida"), 0, Qt.AlignVCenter)
        self.textos.append(f"{t.visible} · {cuando.text()}" + (" · Vencida" if vencida else ""))
        return fila


def color_de(item) -> str:
    """El color de la barrita de «Tu día» (el mismo del calendario)."""
    if item.tipo == "bloque":
        return COLORES.get(f"bloque_{item.categoria}", COLORES["bloque_otro"])
    if item.tipo == "libre":
        return Z["exito"]
    return Z["linea_fuerte"]                                   # rutina y descanso


def resumen_del_dia(items, ahora: datetime, maximo: int = 5) -> list[tuple[str, str, str]]:
    """De la agenda de hoy (nucleo/agenda.py), lo que importa en «Tu día»: bloques, rutina, descansos y libres
    que todavía no terminaron. [(nombre, '08:30–17:30', color)]"""
    salida = []
    for it in items:
        if it.tipo not in ("bloque", "pausa", "libre") or it.liberado:
            continue
        if it.fin and it.fin <= ahora:
            continue
        nombre = {"libre": "Libre"}.get(it.tipo, it.titulo)
        horas = f"{it.inicio:%H:%M}–{it.fin:%H:%M}" if it.fin else f"{it.inicio:%H:%M}"
        salida.append((nombre, horas, color_de(it)))
    return salida[:maximo]
