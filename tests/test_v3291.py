"""
v3.29.1: hábitos — marcar un día pasado, editar sin perder la racha, avisos que respetan el estudio y los días libres,
y acciones del celular sobre un hábito que la laptop todavía no conocía.

    python -m unittest tests.test_v3291 -v
"""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo import contexto
from nucleo.almacen import Almacen
from nucleo.comandos import interpretar_comando
from nucleo.habitos import Habito, editado, racha
from nucleo.horario import Bloque, Excepcion

try:
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

TODOS = tuple(range(7))
LAV = (0, 1, 2, 3, 4)
HOY = date.today()
AYER = HOY - timedelta(days=1)


class TestLogica(unittest.TestCase):
    def test_cambiar_los_dias_no_rompe_la_racha(self):
        jueves = date(2026, 12, 17)
        h = Habito("Desayunar", LAV, None, date(2026, 11, 1), 1)
        hechos = {d for i in range(1, 35) if (d := jueves - timedelta(days=i)).weekday() < 5}
        antes = racha(h, hechos, jueves)
        nuevo = editado(h, {"dias": TODOS}, jueves)
        self.assertEqual(racha(nuevo, hechos, jueves), antes)
        self.assertLess(racha(Habito("Desayunar", TODOS, None, h.creado, 1), hechos, jueves), antes)   # lo que pasaba sin 'antes'
        self.assertEqual(contexto.habito_de_dict(contexto.habito_a_dict(nuevo)), nuevo)

    def test_comandos(self):
        for frase, accion, texto in (
                ("cambia el hábito de leer a las 9 de la noche", "habito_editar", "leer a las 9 de la noche"),
                ("ayer me lavé los dientes", "habito_ayer", "me lave los dientes"),
                ("ya desayuné ayer", "habito_ayer", "desayune"), ("ya desayuné", "habito_hecho", "desayune"),
                ("marca el hábito de leer ayer", "habito_ayer", "leer")):
            c = interpretar_comando(frase)
            self.assertEqual((c.accion, c.texto), (accion, texto), frase)


class TestAlmacen(unittest.TestCase):
    def test_base_de_la_v329_se_actualiza(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "t.db"
            con = sqlite3.connect(ruta)
            con.execute("CREATE TABLE habitos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, dias TEXT NOT NULL,"
                        " hora TEXT, creado TEXT NOT NULL)")
            con.execute("INSERT INTO habitos (nombre, dias, hora, creado) VALUES ('Desayunar', '01234', '06:15', '2026-12-01')")
            con.commit()
            con.close()
            al = Almacen(ruta)
            h, = al.habitos()
            self.assertEqual(h, Habito("Desayunar", LAV, time(6, 15), date(2026, 12, 1), 1))
            nuevo = editado(h, {"dias": TODOS, "hora": None, "en_libres": True}, date(2026, 12, 27))
            al.guardar_habito(nuevo)
            self.assertEqual(al.habitos(), [nuevo])
            self.assertEqual(nuevo.antes, ((date(2026, 12, 26), LAV),))
            al.con.close()


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV3291(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.windows = []
        self.a.notificador_windows.mensaje = lambda *x: self.windows.append(x)
        self.a.burbuja.ocultar()
        self.al, self.p = self.a.almacen, self.a.panel

    def tearDown(self):
        if self.a.estudio.activo:
            self.a.estudio.terminar()
        self.a.salir()
        self.al.con.close()
        self.tmp.cleanup()

    def habito(self, nombre="Lavarme los dientes", dias=TODOS, hora=None, creado=HOY - timedelta(days=20)):
        h = self.al.agregar_habito(Habito(nombre, dias, hora, creado))
        self.a.refrescar()
        return h

    def marcados(self, h):
        return self.al.marcas_habitos(HOY - timedelta(days=30), HOY).get(h.id, set())

    def test_marcar_dias_pasados(self):
        h = self.habito()
        fila, = self.a.filas_habitos()
        self.assertEqual(fila["marcables"], [i <= HOY.weekday() for i in range(7)])       # esta semana, hasta hoy
        botones = [b for b in self.p.pantalla_hoy.findChildren(QPushButton, "dia_habito") if not b.isHidden()]
        self.assertGreaterEqual(len(botones), HOY.weekday() + 1)
        self.p.pantalla_hoy.marcar_habito.emit(h.id, AYER.isoformat())
        self.assertEqual(self.marcados(h), {AYER})
        self.assertEqual(self.a.burbuja.titulo.text(), "Lavarme los dientes, ayer\nracha 1 día")
        self.p.pantalla_hoy.marcar_habito.emit(h.id, AYER.isoformat())                    # otro clic: desmarca
        self.assertEqual(self.marcados(h), set())
        self.a.ejecutar_comando(interpretar_comando("ayer me lavé los dientes"), False)
        self.assertEqual(self.marcados(h), {AYER})

    def test_ayer_no_tocaba(self):
        h = self.habito("Leer", creado=HOY)
        self.a.ejecutar_comando(interpretar_comando("ayer sí leí un libro"), False)
        self.assertEqual(self.marcados(h), set())
        self.assertIn("Ayer no te tocaba", self.a.burbuja.titulo.text())

    def test_editor(self):
        h, otro = self.habito(hora=time(6)), self.habito("Desayunar")
        self.al.marcar_habito(h.id, AYER)
        self.p.pantalla_hoy.editar_habito.emit(h.id)
        e = self.p.editor_habito
        e.nombre.setText("Desayunar")
        e.b_guardar.click()
        self.assertFalse(e.error.isHidden())                          # ya hay otro con ese nombre
        e.nombre.setText("Cepillarme")
        self.a.refrescar()                                            # el refresco de cada minuto no borra lo escrito
        self.assertIs(self.p.editor_habito, e)
        self.assertEqual(e.nombre.text(), "Cepillarme")
        for b in e.dias:
            b.setChecked(False)
        e.b_guardar.click()
        self.assertIn("al menos un día", e.error.text())
        e.dias[5].setChecked(True)
        e.con_hora.setChecked(False)
        self.assertFalse(e.hora.isEnabled())
        e.b_guardar.click()
        self.assertIsNone(self.p.editor_habito)
        nuevo = next(x for x in self.al.habitos() if x.id == h.id)
        self.assertEqual((nuevo.nombre, nuevo.dias, nuevo.hora, nuevo.creado), ("Cepillarme", (5,), None, h.creado))
        self.assertEqual(self.marcados(h), {AYER})
        self.p.editar_habito(otro.id)
        self.a.borrar_habito(otro.id)                                 # lo borraron mientras lo editabas
        self.assertIsNone(self.p.editor_habito)

    def test_editar_por_texto(self):
        h = self.habito(hora=time(6))
        self.a.ejecutar_comando(interpretar_comando("cambia el hábito de los dientes a las 10 de la noche"), False)
        self.assertEqual(self.al.habitos()[0].hora, time(22))
        self.a.ejecutar_comando(interpretar_comando("edita el hábito de los dientes"), False)
        self.assertEqual(self.p.editor_habito.id, h.id)

    def test_estudiando_espera(self):
        h = self.habito(hora=time(10))
        a_las = lambda hh, mm: datetime.combine(HOY, time(hh, mm))                       # noqa: E731
        self.a.estudio.iniciar(25)
        self.a.avisos.cola.clear()
        self.windows.clear()
        self.a._avisar_habitos(a_las(10, 1))
        self.assertEqual(self.windows, [])
        self.assertIn(f"{h.id}:{HOY}", self.a.contexto_celular()["habitos_avisados"])     # y el celular tampoco suena
        self.a.estudio.terminar()
        self.a.avisos.cola.clear()
        self.windows.clear()
        self.a._avisar_habitos(a_las(11, 30))                                             # pasó la hora: igual te lo dice
        self.assertEqual(self.windows, [("Lavarme los dientes", "¿Ya te lavaste los dientes?")])
        self.a._avisar_habitos(a_las(11, 31))
        self.assertEqual(len(self.windows), 1)

    def test_dia_libre(self):
        self.habito(hora=time(6))
        libre = self.habito("Tomar agua", hora=time(6))
        self.al.guardar_habito(editado(libre, {"en_libres": True}, HOY))
        self.al.agregar_bloque(Bloque(TODOS, time(8), time(17), "Trabajo"))
        self.al.agregar_excepcion(Excepcion(HOY, HOY, "traba", "No trabajo"))
        self.windows.clear()
        for m in range(1, 5):
            self.a._avisar_habitos(datetime.combine(HOY, time(6, m)))
        self.assertEqual([t for t, _ in self.windows], ["Tomar agua"])

    def test_acciones_del_celular_por_nombre(self):
        d = HOY.isoformat()
        self.a.aplicar_acciones([
            {"id": 1, "tipo": "habito", "datos": {"nombre": "Leer", "dias": list(TODOS), "hora": None, "creado": AYER.isoformat()}},
            {"id": 2, "tipo": "marca_habito", "datos": {"habito": "Leer", "dia": d, "hecho": True}},
            {"id": 3, "tipo": "editar_habito", "datos": {"habito": "Leer", "cambios": {"nombre": "Leer 20 minutos", "hora": "21:00"}, "dia": d}},
            {"id": 4, "tipo": "marca_habito", "datos": {"habito": "Leer 20 minutos", "dia": AYER.isoformat(), "hecho": True}},
            {"id": 5, "tipo": "marca_habito", "datos": {"habito": "No existe", "dia": d, "hecho": True}},
            {"id": 6, "tipo": "habito", "datos": {"nombre": "Correr", "dias": [0], "hora": None}},
            {"id": 7, "tipo": "quitar_habito", "datos": {"habito": "correr"}}])
        h, = self.al.habitos()
        self.assertEqual((h.nombre, h.hora, h.creado), ("Leer 20 minutos", time(21), AYER))
        self.assertEqual(self.marcados(h), {AYER, HOY})


if __name__ == "__main__":
    unittest.main()
