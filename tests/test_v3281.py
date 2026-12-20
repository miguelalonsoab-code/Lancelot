"""
v3.28.1: «te mira» (los ojos siguen al mouse a cualquier distancia, y dejan de mirarlo si se queda quieto)
y «mientras no estabas» (una sola burbuja al volver, en vez de una fila de avisos).

    python -m unittest tests.test_v3281 -v
"""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.almacen import Tarea
from nucleo.ausencia import describir_ausencia, hubo_ausencia, resumen_ausencia
from nucleo.habitos import Habito

try:
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

AHORA = datetime(2026, 12, 18, 18, 0)


def tarea(id_, titulo, fecha, tipo="tarea"):
    return Tarea(id=id_, titulo=titulo, fecha=fecha, repeticion=None, estado="pendiente", avisada=False, tipo=tipo)


class TestLogica(unittest.TestCase):
    def test_hubo_ausencia(self):
        self.assertFalse(hubo_ausencia(None, AHORA))
        self.assertFalse(hubo_ausencia(AHORA - timedelta(minutes=119), AHORA))
        self.assertTrue(hubo_ausencia(AHORA - timedelta(hours=2), AHORA))

    def test_describir(self):
        self.assertEqual(describir_ausencia(datetime(2026, 12, 18, 14, 5), AHORA), "desde las 14:05")
        self.assertEqual(describir_ausencia(datetime(2026, 12, 17, 22, 10), AHORA), "desde ayer 22:10")
        self.assertEqual(describir_ausencia(datetime(2026, 12, 15, 22, 10), AHORA), "desde el 15/12 22:10")

    def test_resumen(self):
        desde = datetime(2026, 12, 18, 13, 0)
        pendientes = [tarea(1, "Pagar la luz", datetime(2026, 12, 18, 10, 0)),          # vencida de antes
                      tarea(2, "Llamar al banco", datetime(2026, 12, 18, 15, 0)),
                      tarea(3, "Comprar pan", datetime(2026, 12, 18, 14, 0)),
                      tarea(4, "Cumple de Ana", datetime(2026, 12, 18, 16, 0), "evento"),  # los eventos no cuentan
                      tarea(5, "Estudiar", datetime(2026, 12, 18, 20, 0))]                 # todavía no
        habitos = [Habito("Desayunar", tuple(range(7)), time(7), date(2026, 12, 1), id=1),     # antes de irte
                   Habito("Tomar agua", tuple(range(7)), time(16), date(2026, 12, 1), id=2),
                   Habito("Leer", tuple(range(7)), time(17), date(2026, 12, 1), id=3),         # ya marcado
                   Habito("Meditar", tuple(range(7)), None, date(2026, 12, 1), id=4)]          # sin hora
        r = resumen_ausencia(pendientes, habitos, {3: {AHORA.date()}}, desde, AHORA)
        self.assertEqual([t.id for t in r.vencieron], [3, 2])
        self.assertEqual([h.nombre for h in r.habitos], ["Tomar agua"])
        self.assertEqual(r.vencidas_antes, 1)
        self.assertEqual(r.titulo, "Vencieron 2 tareas")
        self.assertEqual(r.detalle, "Sin marcar: Tomar agua\nY 1 que ya estaba vencida de antes.")
        self.assertEqual(r.hablado(AHORA), "Hola de nuevo. Mientras no estabas, vencieron 2 tareas y te falta 1 hábito.")

    def test_solo_habitos_y_nada(self):
        desde = datetime(2026, 12, 18, 15, 0)
        habitos = [Habito("Tomar agua", tuple(range(7)), time(16), date(2026, 12, 1), id=2)]
        r = resumen_ausencia([], habitos, {}, desde, AHORA)
        self.assertEqual((r.titulo, r.detalle), ("Te falta 1 hábito", "Tomar agua"))
        self.assertIsNone(resumen_ausencia([], [], {}, desde, AHORA))
        # un hábito que hoy no toca no cuenta
        finde = [Habito("Correr", (5, 6), time(16), date(2026, 12, 1), id=9)]      # 18/12/2026 es viernes
        self.assertIsNone(resumen_ausencia([], finde, {}, desde, AHORA))


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestCaraTeMira(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from interfaz.cara import Cara
        self.cara = Cara()
        self.cara._timer.stop()
        self.cara.move(0, 0)
        self.centro = self.cara.mapToGlobal(self.cara.rect().center())
        self.cursor = self.centro + QPoint(2000, 0)
        self.cara._pos_cursor = lambda: self.cursor

    def tearDown(self):
        self.cara.close()

    def paso(self, segundos=0.1):
        self.cara.t += segundos
        self.cara._actualizar_objetivo_mirada()
        return self.cara._objetivo_mirada

    def test_mira_lejos_y_deja_de_mirar(self):
        self.paso()                                  # primera lectura del cursor: aún no "se movió"
        self.cursor = self.centro + QPoint(1500, 0)  # lejos (antes, a más de 500 px no te miraba)
        m = self.paso()
        self.assertGreater(m.x(), 8)
        self.assertAlmostEqual(m.y(), 0, places=3)
        self.cara._proximo_vistazo = 0
        self.cara.t += 7                             # el mouse quieto más de 6 s: vuelve a mirar al azar
        import random
        random.seed(1)
        m2 = self.paso()
        self.assertNotEqual((round(m2.x(), 3), round(m2.y(), 3)), (round(m.x(), 3), round(m.y(), 3)))

    def test_te_vio_al_acercarte(self):
        self.paso()
        self.cursor = self.centro + QPoint(600, 0)
        self.paso()
        self.assertEqual(self.cara.asombro, 0)
        self.cursor = self.centro + QPoint(100, 0)   # se acerca
        self.paso()
        self.assertEqual(self.cara.asombro, 1.0)
        self.cara.asombro = 0
        self.cursor = self.centro + QPoint(600, 0)
        self.paso()
        self.cursor = self.centro + QPoint(100, 0)   # otra vez enseguida: no repite (pausa de 8 s)
        self.paso()
        self.assertEqual(self.cara.asombro, 0)

    def test_encima_te_mira_de_frente_y_se_puede_apagar(self):
        self.paso()
        self.cursor = self.centro + QPoint(10, 10)
        m = self.paso()
        self.assertEqual((m.x(), round(m.y(), 2)), (0, -1.5))
        self.cara.mirar_al_mouse = False
        self.cara._objetivo_mirada.setX(0)
        self.cursor = self.centro + QPoint(400, 0)
        self.cara._proximo_vistazo = 999
        self.assertEqual(self.paso().x(), 0)         # apagado: no lo sigue

    def test_mirar_a_ti(self):
        self.cara.mirar_a_ti()
        self.assertEqual(self.cara.asombro, 1.0)
        self.assertEqual(round(self.paso().y(), 2), -1.5)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAlVolver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.modulo = modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.a.notificador_windows.mensaje = lambda *_: None
        self.dicho = []
        self.a.voz.decir = lambda texto, *x, **y: self.dicho.append(texto)
        self.inactivo = 0.0
        self._original = modulo.segundos_inactivo
        modulo.segundos_inactivo = lambda: self.inactivo
        self.ahora = datetime.now().replace(second=0, microsecond=0)
        self.a.almacen.guardar_ajuste("ultimo_saludo", self.ahora.date().isoformat())

    def tearDown(self):
        self.modulo.segundos_inactivo = self._original
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def test_vuelves_y_ves_una_sola_burbuja(self):
        if self.ahora.hour < 4:
            self.skipTest("cerca de la medianoche las horas de la prueba caen ayer")
        self.a._ultima_presencia = self.ahora - timedelta(hours=3)
        for i in (1, 2):
            self.a.almacen.agregar(f"Tarea {i}", self.ahora - timedelta(hours=3 - i))
        self.a.almacen.agregar("Vieja", self.ahora - timedelta(hours=4))
        self.a.revisar()
        b = self.a.burbuja
        self.assertEqual(b.cabecera.text(), "Mientras no estabas")
        self.assertEqual(b.titulo.text(), "Vencieron 2 tareas")
        self.assertEqual(b.extra.text(), "Y 1 que ya estaba vencida de antes.")
        self.assertEqual([e.text() for _, _, e in b.filas_lista], ["Tarea 1", "Tarea 2"])
        self.assertIn("desde las", b.hora.text())
        self.assertEqual(self.a.avisos.cola, [])                       # sin una burbuja por tarea detrás
        self.assertEqual(self.a.almacen.por_avisar(self.ahora), [])     # ya cuentan como avisadas
        self.assertEqual(self.dicho[-1], "Hola de nuevo. Mientras no estabas, vencieron 2 tareas.")
        self.assertGreaterEqual(self.a._ultima_presencia, self.ahora)               # ya te vio
        n = len(self.dicho)
        self.a.revisar()                                               # no se repite
        self.assertEqual(len(self.dicho), n)

    def test_pausa_corta_o_sin_novedades(self):
        self.a._ultima_presencia = self.ahora - timedelta(minutes=30)
        self.a.almacen.agregar("Algo", self.ahora - timedelta(minutes=10))
        self.a.revisar()
        self.assertNotEqual(self.a.burbuja.cabecera.text(), "Mientras no estabas")
        self.a._ultima_presencia = self.ahora - timedelta(hours=5)
        self.a.burbuja.ocultar()
        self.a.avisos.cola.clear()
        self.a.almacen.completar(self.a.almacen.pendientes()[0].id)
        self.a.revisar()                                               # volviste, pero nada venció
        self.assertNotEqual(self.a.burbuja.cabecera.text(), "Mientras no estabas")

    def test_sigues_lejos_no_hay_resumen_y_si_el_saludo_falta_tampoco(self):
        self.a._ultima_presencia = self.ahora - timedelta(hours=3)
        self.inactivo = 3 * 3600                                       # todavía no volviste
        self.a.almacen.agregar("Algo", self.ahora - timedelta(hours=1))
        self.a._notar_presencia(self.ahora)
        self.assertIsNone(self.a._resumen_desde)
        self.inactivo = 0
        self.a.almacen.guardar_ajuste("ultimo_saludo", "2000-01-01")    # hoy aún no te saludó: el saludo lo cuenta
        self.a._notar_presencia(self.ahora)
        self.assertIsNotNone(self.a._resumen_desde)
        self.a._resumir_ausencia(self.ahora)
        self.assertIsNone(self.a._resumen_desde)
        self.assertNotEqual(self.a.burbuja.cabecera.text(), "Mientras no estabas")

    def test_la_presencia_se_guarda_al_cerrar(self):
        self.a._ultima_presencia = datetime(2026, 12, 18, 9, 30)
        self.a._guardar_presencia()
        self.assertEqual(self.a._leer_presencia(), datetime(2026, 12, 18, 9, 30))


if __name__ == "__main__":
    unittest.main()
