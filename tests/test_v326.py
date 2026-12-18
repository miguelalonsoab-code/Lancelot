"""
v3.26: insistencia. Una tarea que sigue pendiente vuelve a avisar a los +10 y +30 min (con «Mañana» en el último),
no se insiste en momentos tranquilos, y hay un repaso de pendientes por la tarde y antes de dormir.

    python -m unittest tests.test_v326 -v
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.almacen import Almacen
from nucleo.horario import Bloque
from nucleo.insistencia import (es_de_noche, leer_reaviso, momento_tranquilo, momentos_revision, reaviso_pendiente,
                                registro_reaviso)

try:
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

HOY = date.today()


def a_las(h: int, m: int = 0, dias: int = 0) -> datetime:
    return datetime.combine(HOY + timedelta(days=dias), time(h, m))


class TestReglas(unittest.TestCase):
    def test_registro(self):
        f = datetime(2026, 12, 7, 8, 0)
        self.assertEqual(registro_reaviso(f, 2), "2026-12-07 08:00#2")
        self.assertEqual(leer_reaviso("2026-12-07 08:00#2", f), 2)
        self.assertEqual(leer_reaviso("2026-12-06 08:00#2", f), 0)          # otra ocurrencia: empieza de nuevo
        self.assertEqual(leer_reaviso("x#y", f), 0)

    def test_nunca_dos_seguidos(self):
        f = datetime(2026, 12, 7, 8, 0)
        self.assertEqual(reaviso_pendiente(f, None, datetime(2026, 12, 7, 8, 40)), 2)   # salta directo al último
        self.assertIsNone(reaviso_pendiente(f, registro_reaviso(f, 2), datetime(2026, 12, 7, 8, 41)))

    def test_noche_y_bloques(self):
        self.assertTrue(es_de_noche(time(23, 30), time(5, 30), time(23)))
        self.assertFalse(es_de_noche(time(0, 30), time(7), time(1)))
        trabajo = Bloque((0, 1, 2, 3, 4), time(8, 30), time(17, 30), "Trabajo", 1, 45, "trabajo")
        lunes = datetime(2026, 12, 7, 9, 0)
        self.assertEqual(momento_tranquilo(lunes, [trabajo], [], [], time(5, 30), time(23)), "bloque")
        self.assertIsNone(momento_tranquilo(datetime(2026, 12, 12, 9), [trabajo], [], [], time(5, 30), time(23)))

    def test_momentos_con_la_vuelta_de_la_v325(self):
        trabajo = Bloque((0, 1, 2, 3, 4), time(8, 30), time(17, 30), "Trabajo", 1, 45, "trabajo", 65)
        m = dict(momentos_revision(date(2026, 12, 7), [trabajo], [], time(5, 30), time(23), 30, 30))
        self.assertEqual(m["tarde"], datetime(2026, 12, 7, 19, 5))          # 17:30 + 65 de vuelta + 30 de descanso


class TestAlmacen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "t.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_migra_una_base_vieja(self):
        con = sqlite3.connect(self.ruta)
        con.execute("CREATE TABLE tareas (id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, fecha TEXT NOT NULL, "
                    "repeticion TEXT, estado TEXT NOT NULL DEFAULT 'pendiente', avisada INTEGER NOT NULL DEFAULT 0, "
                    "creada TEXT NOT NULL, completada TEXT)")
        con.execute("INSERT INTO tareas (titulo, fecha, creada, avisada) VALUES ('Pagar la luz', '2026-12-07 08:00', "
                    "'2026-12-01 10:00', 1)")
        con.commit()
        con.close()
        a = Almacen(self.ruta)
        [(t, registro)] = a.por_reavisar(datetime(2026, 12, 7, 8, 15), 180)
        self.assertEqual((t.titulo, registro), ("Pagar la luz", None))
        a.marcar_reaviso(t.id, "2026-12-07 08:00#1")
        self.assertEqual(a.por_reavisar(datetime(2026, 12, 7, 8, 15), 180)[0][1], "2026-12-07 08:00#1")
        a.con.close()

    def test_solo_tareas_avisadas_y_recientes(self):
        a = Almacen(self.ruta)
        t = a.agregar("Pagar la luz", datetime(2026, 12, 7, 8, 0))
        e = a.agregar("Cumpleaños de Ana", datetime(2026, 12, 7, 8, 0), tipo="evento")
        ahora = datetime(2026, 12, 7, 8, 15)
        self.assertEqual(a.por_reavisar(ahora, 180), [])                    # todavía no se avisó
        a.marcar_avisada(t.id)
        a.marcar_avisada(e.id)
        self.assertEqual([x.titulo for x, _ in a.por_reavisar(ahora, 180)], ["Pagar la luz"])   # los eventos no insisten
        self.assertEqual(a.por_reavisar(datetime(2026, 12, 7, 11, 30), 180), [])                # pasadas 3 h
        a.completar(t.id)
        self.assertEqual(a.por_reavisar(ahora, 180), [])
        a.con.close()


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV326(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.dicho = []
        self.a.voz.habla.decir = lambda texto, *_: self.dicho.append(texto)
        self.windows = []
        self.a.notificador_windows.mensaje = lambda titulo, texto: self.windows.append((titulo, texto))
        self.a.guardar_perfil(time(5, 30), time(23, 0))

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def tarea_avisada(self, titulo="Pagar la luz", fecha=None):
        t = self.a.almacen.agregar(titulo, fecha or a_las(15, 0))
        self.a.almacen.marcar_avisada(t.id)
        self.a.avisos.encolar(t.id)
        return t

    def botones(self) -> list[str]:
        return [b.text() for b in self.a.burbuja.findChildren(QPushButton) if not b.isHidden() and b.parent()]

    def test_insiste_a_los_10_y_a_los_30(self):
        t = self.tarea_avisada()
        self.a._reavisar(a_las(15, 5))
        self.assertEqual(self.windows, [])                                   # a los 5 min, todavía no
        self.a._reavisar(a_las(15, 10))
        self.assertIn("Sigue pendiente", self.a.burbuja.cabecera.text())
        self.assertEqual(self.windows[-1][0], "Sigue pendiente")
        self.assertTrue(any("sigue pendiente: Pagar la luz" in d for d in self.dicho))
        self.a._reavisar(a_las(15, 12))
        self.assertEqual(len(self.windows), 1)                               # una vez por paso
        self.a._reavisar(a_las(15, 30))
        self.assertIn("Última vez", self.a.burbuja.cabecera.text())
        self.app.processEvents()
        self.assertIn("Mañana", self.botones())
        self.a.pasar_a_manana(t.id)
        self.assertEqual(self.a.almacen.obtener(t.id).fecha, a_las(15, 0, dias=1))
        self.assertNotIn(t.id, self.a.avisos.cola)

    def test_aviso_tardio_sin_reaviso_pegado(self):
        t = self.a.almacen.agregar("Pagar la luz", datetime.now() - timedelta(minutes=40))
        self.a.revisar()                                                     # prendiste la laptop tarde
        self.assertIn(t.id, self.a.avisos.cola)
        [(_, registro)] = self.a.almacen.por_reavisar(datetime.now(), 180)
        self.assertTrue(registro.endswith("#2"))
        self.windows.clear()
        self.a._reavisar(datetime.now())
        self.assertEqual(self.windows, [])

    def test_no_insiste_en_el_trabajo_ni_estudiando(self):
        self.a.agregar_bloque("de lunes a domingo de 3 pm a 4 pm trabajo")
        self.tarea_avisada()
        self.a._reavisar(a_las(15, 10))
        self.assertEqual(self.windows, [])
        self.assertEqual(self.a.momento_tranquilo(a_las(15, 10)), "bloque")
        self.a.almacen.borrar_bloque(self.a.almacen.horario()[0].id)
        self.a.estudio.pomodoro = object()                                   # modo estudio en curso
        try:
            self.assertEqual(self.a.momento_tranquilo(a_las(15, 10)), "estudio")
        finally:
            self.a.estudio.pomodoro = None
        self.a._reavisar(a_las(16, 5))                                       # ya libre: UN aviso, el último
        self.assertEqual([w[0] for w in self.windows], ["Última vez que te insisto"])

    def test_silencio(self):
        self.a.silencio = True
        self.tarea_avisada()
        self.a._reavisar(a_las(15, 10))
        self.assertIn("Sigue pendiente", self.a.burbuja.cabecera.text())     # la cara sí insiste
        self.assertEqual((self.windows, self.dicho), ([], []))

    def test_repaso_antes_de_dormir(self):
        self.a.almacen.agregar("Pagar la luz", a_las(9, 0, dias=-1))
        self.a._repasar_pendientes(a_las(21, 55))
        self.assertEqual(self.windows, [])                                   # a las 22:00 (una hora antes de dormir)
        self.a._repasar_pendientes(a_las(22, 1))
        self.assertEqual(self.a.burbuja.cabecera.text(), "Antes de dormir")
        # v3.27: la pregunta como título y las tareas en una lista para marcar
        self.assertEqual(self.a.burbuja.titulo.text(), "¿Cierras alguna antes de dormir o la pasamos a mañana?")
        self.assertEqual([e.text() for _, _, e in self.a.burbuja.filas_lista], ["Pagar la luz"])
        self.app.processEvents()
        self.assertIn("Vencidas a mañana", self.botones())
        guardado = json.loads(self.a.almacen.leer_ajuste("revision_avisada"))
        self.assertEqual(guardado, {"dia": HOY.isoformat(), "claves": ["noche"]})
        self.assertEqual(self.a.contexto_celular()["revision_avisada"]["claves"], ["noche"])   # el celular no lo repite
        self.a.burbuja.ocultar()
        self.a._repasar_pendientes(a_las(22, 30))
        self.assertEqual(len(self.windows), 1)                               # una vez por día

    def test_sin_pendientes_no_hay_repaso(self):
        self.a._repasar_pendientes(a_las(22, 1))
        self.assertEqual(self.windows, [])
        self.assertIn("noche", json.loads(self.a.almacen.leer_ajuste("revision_avisada"))["claves"])

    def test_el_saludo_es_el_repaso_de_la_manana(self):
        self.a.saludar(forzado=True)
        self.assertIsNone(self.a.almacen.leer_ajuste("revision_avisada"))   # pedido a mano: no cuenta
        self.a.almacen.guardar_ajuste("ultimo_saludo", "")
        import interfaz.app as modulo
        original = modulo.segundos_inactivo
        modulo.segundos_inactivo = lambda: 0
        try:
            self.a.avisos.cola.clear()
            self.a._avisos_en_pausa_hasta = None
            if datetime.now().time() >= time(6, 0):                         # pasada la rutina de la mañana
                self.assertTrue(self.a.saludar())
                self.assertIn("manana", json.loads(self.a.almacen.leer_ajuste("revision_avisada"))["claves"])
        finally:
            modulo.segundos_inactivo = original

    def test_contexto(self):
        c = self.a.contexto_celular()
        self.assertEqual((c["perfil"]["insistir"], c["perfil"]["avisar_revision"]), (True, True))
        self.assertEqual(c["revision_avisada"], {"dia": HOY.isoformat(), "claves": []})


if __name__ == "__main__":
    unittest.main()
