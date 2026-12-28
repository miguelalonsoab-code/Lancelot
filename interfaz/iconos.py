"""
Iconos de línea (v3.23) para la laptop: los mismos que dibuja el celular (movil/publico/iconos.js).

El sistema de diseño de Lancelot pide iconos de línea de 1.5 px con esquinas redondeadas y nada de emoji.
La forma de cada icono viene de Lucide (https://lucide.dev, licencia ISC: «Copyright (c) for portions of
Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT). All other copyright (c) for Lucide are held
by Lucide Contributors 2022.» — se permite usar, copiar y modificar con este aviso).

Se dibujan con QtSvg a partir del texto SVG: así el color sale del tema (lo que en la web es currentColor).
Si QtSvg no está disponible, icono() devuelve un QIcon vacío y la interfaz sigue funcionando solo con texto.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

try:
    from PySide6.QtSvg import QSvgRenderer
except ImportError:                                    # PySide6 sin el módulo Svg: sin iconos
    QSvgRenderer = None

# Solo el interior del <svg> (viewBox 0 0 24 24): los mismos trazos que movil/publico/iconos.js
TRAZOS = {
    "maletin": '<path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect width="20" height="14" x="2" y="6" rx="2"/>',
    "birrete": '<path d="M21.42 10.922a1 1 0 0 0-.019-1.838L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 1.832'
               'l8.57 3.908a2 2 0 0 0 1.66 0z"/><path d="M22 10v6"/><path d="M6 12.5V16a6 3 0 0 0 12 0v-3.5"/>',
    "etiqueta": '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704'
                'a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/>'
                '<circle cx="7.5" cy="7.5" r=".5" fill="{color}"/>',
    # v3.24: los que reemplazan a los emoji de la interfaz
    "reloj": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "calendario": '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
    "bombilla": '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "lapiz": '<path d="M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z"/><path d="m15 5 4 4"/>',
    "libro": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "campana_off": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M17 17H4a1 1 0 0 1-.74-1.673C4.59 13.956 6 12.499 6 8a6 6 0 0 1 .258-1.742"/><path d="m2 2 20 20"/><path d="M8.668 3.01A6 6 0 0 1 18 8c0 2.687.77 4.653 1.707 6.05"/>',
    "oreja": '<path d="M6 8.5a6.5 6.5 0 1 1 13 0c0 6-6 6-6 10a3.5 3.5 0 1 1-7 0"/><path d="M15 8.5a2.5 2.5 0 0 0-5 0v1a2 2 0 1 1 0 4"/>',
    "microfono": '<path d="M12 19v3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><rect x="9" y="2" width="6" height="13" rx="3"/>',
    "pausa": '<rect x="14" y="4" width="4" height="16" rx="1"/><rect x="6" y="4" width="4" height="16" rx="1"/>',
    "play": '<polygon points="6 3 20 12 6 21 6 3"/>',
    "repetir": '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
    # v3.25: rutina de la mañana y descanso
    "amanecer": '<path d="M12 2v8"/><path d="m4.93 10.93 1.41 1.41"/><path d="M2 18h2"/><path d="M20 18h2"/>'
                '<path d="m19.07 10.93-1.41 1.41"/><path d="M22 22H2"/><path d="m8 6 4-4 4 4"/><path d="M16 18a4 4 0 0 0-8 0"/>',
    "taza": '<path d="M10 2v2"/><path d="M14 2v2"/><path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14'
            'a4 4 0 1 1 0 8h-1"/><path d="M6 2v2"/>',
    "alerta": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    # v3.27: barra lateral del panel y cabeceras de las burbujas
    "casa": '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 '
            '2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "lista": '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/><path d="M13 18h8"/>',
    "usuario": '<circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
    "luna": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "campana": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673'
               'C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>',
    # v3.29: visión board
    "montana": '<path d="m8 3 4 8 5-5 5 15H2L8 3z"/>',
    "corazon": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5'
               'c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
    "destello": '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/><path d="M19 17v4"/><path d="M17 19h4"/>',
    "imagen": '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/>'
              '<path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    "chincheta": '<path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 '
                 '1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>',
    "regalo": '<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13"/><path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7"/>'
              '<path d="M7.5 8a2.5 2.5 0 0 1 0-5A4.8 8 0 0 1 12 8a4.8 8 0 0 1 4.5-5 2.5 2.5 0 0 1 0 5"/>',
    "mas": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "volver": '<path d="m15 18-6-6 6-6"/>',
    "circulo_alerta": '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
}


def svg(nombre: str, color: str) -> str:
    """El SVG completo de un icono, con el trazo del color pedido."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'{TRAZOS[nombre].replace("{color}", color)}</svg>')


def pixmap(nombre: str, color: str, lado: int = 16, escala: float = 2.0) -> QPixmap:
    """El icono como imagen de lado×lado píxeles lógicos (dibujado al doble para pantallas con zoom)."""
    imagen = QPixmap(int(lado * escala), int(lado * escala))
    imagen.fill(Qt.transparent)
    if QSvgRenderer is not None and nombre in TRAZOS:
        render = QSvgRenderer(QByteArray(svg(nombre, color).encode("utf-8")))
        p = QPainter(imagen)
        p.setRenderHint(QPainter.Antialiasing)
        render.render(p, QRectF(0, 0, imagen.width(), imagen.height()))
        p.end()
    imagen.setDevicePixelRatio(escala)
    return imagen


def icono_dos_estados(nombre: str, apagado: str, encendido: str, lado: int = 16) -> QIcon:
    """Para un botón marcable: un color sin marcar y otro marcado (QIcon elige solo según el estado)."""
    if QSvgRenderer is None or nombre not in TRAZOS:
        return QIcon()
    i = QIcon()
    i.addPixmap(pixmap(nombre, apagado, lado), QIcon.Normal, QIcon.Off)
    i.addPixmap(pixmap(nombre, encendido, lado), QIcon.Normal, QIcon.On)
    return i


def icono(nombre: str, color: str, lado: int = 16) -> QIcon:
    """QIcon listo para un botón. Vacío si QtSvg no está o el nombre no existe."""
    if QSvgRenderer is None or nombre not in TRAZOS:
        return QIcon()
    return QIcon(pixmap(nombre, color, lado))
