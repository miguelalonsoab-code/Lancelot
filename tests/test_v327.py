"""
v3.27: rediseño del panel (barra lateral con texto, campo de comando arriba, pantalla Hoy) y de las burbujas
(icono + etiqueta, rayitas de insistencia, repaso como lista que se marca).

    python -m unittest tests.test_v327 -v
"""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QBoxLayout, QPushButton
except ImportError:
    QApplication = None

HOY = date.today()


def a_las(h: int, m: int = 0, dias: int = 0) -> datetime:
    return datetime.combine(HOY + timedelta(days=dias), time(h, m))


class TestTextos(unittest.TestCase):
    def test_cuenta_regresiva(self):
        from interfaz.hoy import describir_cuenta
        ahora = datetime(2026, 12, 17, 14, 47)
        self.assertEqual(describir_cuenta(datetime(2026, 12, 17, 19, 30), ahora), "en 4 h 43 min")
        self.assertEqual(describir_cuenta(datetime(2026, 12, 17, 15, 0), ahora), "en 13 min")
        self.assertEqual(describir_cuenta(datetime(2026, 12, 17, 16, 47), ahora), "en 2 h")
        self.assertEqual(describir_cuenta(datetime(2026, 12, 17, 14, 47), ahora), "ahora")
        self.assertEqual(describir_cuenta(datetime(2026, 12, 17, 14, 27), ahora), "hace 20 min")
        self.assertEqual(describir_cuenta(datetime(2026, 12, 20, 9, 0), ahora), "en 2 días")


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestPanelV327(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.a.notificador_windows.mensaje = lambda *_: None
        self.a.guardar_perfil(time(5, 30), time(23, 0))
        self.p = self.a.panel

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------ barra lateral
    def test_barra_lateral_con_texto_y_hoy_primero(self):
        from interfaz.panel import INDICE
        textos = [self.p.botones_seccion[INDICE[n]].text() for n in ("Hoy", "Tareas", "Calendario", "Horario",
                                                                    "Estudio", "Perfil")]
        self.assertEqual(textos, ["Hoy", "Tareas", "Calendario", "Horario", "Estudio", "Perfil"])
        self.assertEqual(self.p.pestanas.currentIndex(), INDICE["Hoy"])
        self.assertTrue(self.p.pestanas.tabBar().isHidden())
        self.p.botones_seccion[INDICE["Horario"]].click()
        self.assertEqual(self.p.pestanas.currentIndex(), 2)                   # los índices de siempre
        self.p.ver_perfil()
        self.assertTrue(self.p.botones_seccion[INDICE["Perfil"]].isChecked())
        self.assertFalse(self.p.botones_seccion[INDICE["Horario"]].isChecked())

    def test_opciones_solo_mientras_escribes_una_tarea(self):
        self.p.show()
        self.assertTrue(self.p.opciones.isHidden())
        self.p.entrada.setText("mañana 8pm pagar el internet")
        self.assertFalse(self.p.opciones.isHidden())
        self.assertIn("Entendí", self.p.vista.text())
        self.p.entrada.setText("modo estudio")
        self.assertTrue(self.p.opciones.isHidden())                          # un comando no tiene fecha
        self.p.entrada.clear()
        self.assertTrue(self.p.vista.isHidden())
        t = self.a.almacen.agregar("Pagar la luz", a_las(20))
        self.p.empezar_edicion(t)
        self.assertFalse(self.p.opciones.isHidden())
        self.assertEqual(self.p.pestanas.currentIndex(), 0)

    def test_fecha_en_espanol(self):
        self.p.selector_fecha.setDateTime(datetime(2026, 12, 18, 20, 0))
        self.assertTrue(self.p.selector_fecha.text().startswith("vie 18/12/2026"))

    def test_ayuda_de_voz_en_el_microfono(self):
        self.p.show()
        self.p.mostrar_voz("Pulsa Ctrl+Alt+Espacio y habla, o activa la escucha para llamarme por mi nombre.")
        self.assertTrue(self.p.voz.isHidden())
        self.assertTrue(self.p.b_hablar.toolTip().startswith("Pulsa"))
        self.p.mostrar_voz("Cargando el modelo de voz…")
        self.assertFalse(self.p.voz.isHidden())

    def test_ventana_angosta(self):
        self.p.show()
        self.p.resize(480, 700)
        self.app.processEvents()
        self.assertEqual(self.p.cabecera.direction(), QBoxLayout.TopToBottom)
        self.assertTrue(self.p.pantalla_hoy.una_columna)
        self.p.resize(800, 700)
        self.app.processEvents()
        self.assertEqual(self.p.cabecera.direction(), QBoxLayout.LeftToRight)
        self.assertFalse(self.p.pantalla_hoy.una_columna)

    # ------------------------------------------------------------ pantalla Hoy
    def test_saludo_y_subtitulo(self):
        import interfaz.app as modulo
        nombre = modulo.NOMBRE_USUARIO
        self.assertEqual(self.a.saludo_de(a_las(8)), f"Buenos días, {nombre}" if nombre else "Buenos días")
        self.assertTrue(self.a.saludo_de(a_las(14)).startswith("Buenas tardes"))
        self.assertTrue(self.a.saludo_de(a_las(21)).startswith("Buenas noches"))
        self.assertNotIn("libre", self.a.subtitulo_de(a_las(14)))              # sin horario no se sabe
        self.a.agregar_bloque("de lunes a domingo de 8:30 a 5:30 trabajo en Sanna, traslado 45 min")
        self.assertIn("libre desde", self.a.subtitulo_de(a_las(10)))
        self.assertIn("libre hasta 23:00", self.a.subtitulo_de(a_las(21)))

    def test_hoy_muestra_lo_siguiente_y_pendientes(self):
        al = self.a.almacen
        vieja = al.agregar("Pagar la luz", a_las(9, 0, -1))
        cerca = al.agregar("Comprar pan", datetime.now() + timedelta(hours=2))
        al.agregar("Repasar OpenGL", datetime.now() + timedelta(days=1))
        self.a.refrescar()
        h = self.p.pantalla_hoy
        self.assertEqual(h.sig_titulo.text(), "Comprar pan")
        self.assertTrue(h.cuenta.text().startswith("en "))
        self.assertTrue(any(x.startswith("Pagar la luz") and x.endswith("Vencida") for x in h.textos))
        self.assertTrue(any(x.startswith("Repasar OpenGL") for x in h.textos))
        self.assertEqual(h.titulo_pendientes.text(), "PENDIENTES · 3")
        h.b_hecho.click()                                                     # completa «lo siguiente»
        self.assertEqual(al.obtener(cerca.id).estado, "hecha")
        marcar = next(b for b in h.findChildren(QPushButton) if b.accessibleName() == "Marcar Pagar la luz como hecha")
        marcar.click()
        self.assertEqual(al.obtener(vieja.id).estado, "hecha")

    def test_posponer_abre_el_menu_de_reprogramar(self):
        self.a.almacen.agregar("Comprar pan", datetime.now() + timedelta(hours=2))
        self.a.refrescar()
        abierto = []
        self.p._abrir_menu_reprogramar = lambda t, b: abierto.append(t.titulo)
        self.p.pantalla_hoy.reprogramar.disconnect()
        self.p.pantalla_hoy.reprogramar.connect(self.p._abrir_menu_reprogramar)
        self.p.pantalla_hoy.b_posponer.click()
        self.assertEqual(abierto, ["Comprar pan"])

    def test_ver_todo_va_a_tareas(self):
        self.p.pestanas.setCurrentIndex(5)
        next(b for b in self.p.pantalla_hoy.findChildren(QPushButton) if b.text() == "Ver todo").click()
        self.assertEqual(self.p.pestanas.currentIndex(), 0)

    def test_estudio_y_tu_dia(self):
        self.a.agregar_bloque("de lunes a domingo de 8:30 a 5:30 trabajo en Sanna, traslado 45 min")
        self.a._mostrar_inicio(a_las(7, 0))
        h = self.p.pantalla_hoy
        self.assertEqual(h.estudio_cifra.text(), f"0 / {self.a.perfil.meta_estudio} min")
        self.assertTrue(h.estudio_texto.text().startswith("Te faltan"))
        self.assertIn("Trabajo en Sanna 08:30–17:30", h.textos)
        self.a._mostrar_inicio(a_las(20, 0))                                 # lo que ya terminó, no sale
        self.assertNotIn("Trabajo en Sanna 08:30–17:30", h.textos)
        self.assertIn("Libre 20:00–23:00", h.textos)

    def test_nada_pendiente(self):
        self.a.refrescar()
        h = self.p.pantalla_hoy
        self.assertEqual(h.sig_titulo.text(), "Nada pendiente")
        self.assertTrue(h.b_hecho.isHidden())
        self.assertIn("Escribe arriba para agregar una tarea.", h.textos)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestBurbujasV327(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.a.notificador_windows.mensaje = lambda *_: None
        self.a.guardar_perfil(time(5, 30), time(23, 0))
        self.b = self.a.burbuja

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def botones(self):
        return [x.text() for x in self.b.findChildren(QPushButton) if not x.isHidden() and x.text()]

    def test_aviso_y_reavisos(self):
        t = self.a.almacen.agregar("Llamar al banco", a_las(15))
        self.a.almacen.marcar_avisada(t.id)
        self.a.avisos.encolar(t.id)
        self.app.processEvents()
        self.assertEqual((self.b.cabecera.text(), self.b.hora.text()), ("Es la hora", "15:00"))
        self.assertTrue(self.b.medidor.isHidden())
        self.assertEqual(self.botones(), ["Hecho", "+10 min", "+1 h"])
        self.a._reavisar(a_las(15, 10))
        self.app.processEvents()
        self.assertEqual((self.b.cabecera.text(), self.b.hora.text()), ("Sigue pendiente", "era 15:00"))
        self.assertEqual(self.b.medidor_texto.text(), "aviso 2 de 3")
        self.assertEqual([r.property("llena") for r in self.b.rayas], [True, True, False])
        self.a._reavisar(a_las(15, 30))
        self.app.processEvents()
        self.assertEqual(self.b.cabecera.text(), "Última vez que te insisto")
        self.assertEqual(self.b.medidor_texto.text(), "aviso 3 de 3")
        self.assertEqual(self.botones(), ["Hecho", "+10 min", "Mañana"])

    def test_repaso_como_lista_que_se_marca(self):
        al = self.a.almacen
        luz = al.agregar("Pagar la luz", a_las(9, 0, -1))
        al.agregar("Comprar pan", a_las(22, 30))
        self.a._repasar_pendientes(a_las(22, 1))
        self.app.processEvents()
        self.assertEqual(self.b.cabecera.text(), "Antes de dormir")
        self.assertFalse(self.b.chip.isHidden())
        self.assertEqual([e.text() for _, _, e in self.b.filas_lista], ["Pagar la luz", "Comprar pan"])
        id_, marcar, etiqueta = self.b.filas_lista[0]
        marcar.click()
        self.assertEqual(al.obtener(luz.id).estado, "hecha")
        self.assertTrue(etiqueta.property("hecha"))
        self.assertEqual(self.b.tipo, "mensaje")                              # la burbuja sigue para las demás
        self.assertFalse(marcar.isEnabled())
        self.assertEqual(self.botones()[:2], ["Vencidas a mañana", "Ver pendientes"])

    def test_mensaje_simple_sin_chip(self):
        self.a.avisos.mostrar_mensaje("Buenos días, Miguel", "Levántate y toma agua.", [("Gracias", "cerrar")],
                                      "#8fc0ff", 0, False)
        self.app.processEvents()
        self.assertTrue(self.b.chip.isHidden())
        self.assertTrue(self.b.medidor.isHidden())
        self.assertEqual(self.b.filas_lista, [])
        self.assertEqual(self.botones(), ["Gracias"])


if __name__ == "__main__":
    unittest.main()
