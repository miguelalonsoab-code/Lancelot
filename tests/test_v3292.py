"""
v3.29.2: fechas importantes — cumpleaños y aniversarios con un mes de aviso, años que cumple e ideas de regalo, en la
laptop y en las acciones del celular. La lógica compartida se prueba con tests/casos_importantes.py.

    python -m unittest tests.test_v3292 -v
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.comandos import interpretar_comando
from nucleo.interprete import avisos_previos, interpretar

try:
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

HOY = date.today()


class TestAvisos(unittest.TestCase):
    def test_un_mes_antes_solo_si_es_de_alguien_y_cada_anio(self):
        self.assertEqual(interpretar("cumpleaños de mamá el 5 de marzo").avisos, "30,7,1")
        self.assertEqual(interpretar("cumpleaños de mamá el 5 de marzo avísame 3 días antes").avisos, "3")   # lo tuyo manda
        self.assertEqual(avisos_previos("evento", "anual", None, "Renovar el DNI"), "7,1")
        self.assertEqual(avisos_previos("evento", None, None, "Cumpleaños de Ana"), "7,1")
        self.assertIsNone(avisos_previos("tarea", "anual", None, "Comprar regalo de cumpleaños"))


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV3292(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.abrir()

    def abrir(self):
        import interfaz.app as modulo
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.hablado, self.windows = [], []
        self.a.voz.decir = lambda texto, *_: self.hablado.append(texto)
        self.a.notificador_windows.mensaje = lambda *x: self.windows.append(x)
        self.a.burbuja.ocultar()
        self.g, self.v, self.al = self.a.fechas, self.a.panel.pantalla_fechas, self.a.almacen

    def cerrar(self):
        self.a.salir()
        self.al.con.close()

    def tearDown(self):
        self.cerrar()
        self.tmp.cleanup()

    def llenar(self, clase, nombre, en_dias, anio=""):
        dia = HOY + timedelta(days=en_dias)
        self.v.c_clase.setCurrentIndex(self.v.c_clase.findData(clase))
        self.v.c_nombre.setText(nombre)
        self.v.c_dia.setValue(dia.day)
        self.v.c_mes.setCurrentIndex(dia.month - 1)
        self.v.c_anio.setText(str(anio))
        self.v.b_agregar.click()

    def decir(self, frase, por_voz=False):
        self.a.ejecutar_comando(interpretar_comando(frase), por_voz)

    def test_formulario(self):
        self.llenar("cumple", "", 20)
        self.assertIn("de quién", self.v.error.text())
        self.llenar("cumple", "mi mamá", 20, 3000)
        self.assertIn("año", self.v.error.text())
        self.v.c_anio.clear()
        self.v.c_nombre.setText("mi mamá")
        self.v.c_dia.setValue(31)
        self.v.c_mes.setCurrentIndex(3)                                   # 31 de abril
        self.v.b_agregar.click()
        self.assertIn("no existe", self.v.error.text())
        self.assertEqual(self.al.pendientes(), [])
        self.llenar("cumple", "mi mamá", 20)
        t, = self.al.pendientes()
        self.assertEqual((t.titulo, t.fecha, t.repeticion, t.tipo, t.anticipacion),
                         ("Cumpleaños de Mamá", datetime.combine(HOY + timedelta(days=20), time(9)), "anual", "evento", "30,7,1"))
        self.assertTrue(self.v.error.isHidden())
        self.llenar("cumple", "Mamá", 20)                                 # repetida
        self.assertIn("ya está en tu lista", self.v.error.text())
        nace = (HOY + timedelta(days=20)).year - 57
        self.llenar("cumple", "mama", 20, nace)                           # repetida, pero trae el año: se guarda
        self.assertEqual((len(self.al.pendientes()), self.g.lista()[0]["numero"]), (1, 57))
        self.assertIn("cumple 57", self.v.textos[0])

    def test_ideas(self):
        self.llenar("cumple", "Lucía", 20)
        self.v.abrir_ideas("Lucía")
        self.v.entrada_idea.setText("cámara instantánea")
        self.v.entrada_idea.returnPressed.emit()
        self.v.entrada_idea.setText("a medio escribir")
        self.a.refrescar()                                                # el refresco de cada minuto no borra lo escrito
        self.assertEqual(self.v.entrada_idea.text(), "a medio escribir")
        self.g.cambiar_y_mostrar({"nombre": "Lucía", "op": "idea", "texto": "Libro"})     # ni un cambio del celular
        self.assertEqual(self.v.entrada_idea.text(), "a medio escribir")
        self.assertEqual(self.a.panel.pantalla_hoy.textos_fechas, ["Cumpleaños de Lucía · en 20 días · 2 ideas de regalo"])
        next(b for b in self.v.findChildren(QPushButton, "f_dada") if not b.isHidden() and "Libro" in b.accessibleName()).click()
        self.assertEqual(self.g.personas[0]["ideas"][1], {"texto": "Libro", "dada": HOY.year})
        self.v.abrir_ideas(None)
        self.assertIn("1 idea", self.v.textos[0])
        self.assertNotIn("Cámara", "".join(self.v.textos))                # escondidas hasta que las pides

    def test_comandos(self):
        self.decir("idea de regalo para mi mamá: una Cartera", True)
        self.assertEqual(self.g.personas, [{"nombre": "Mamá", "ideas": [{"texto": "Una Cartera", "dada": None}], "anios": {}}])
        self.assertNotIn("artera", " ".join(self.hablado))                # no la dice en voz alta
        self.assertIn("Todavía no sé su cumpleaños", self.a.burbuja.titulo.text())
        self.assertIn("todavía sin fecha", self.v.textos[0])
        self.llenar("cumple", "mamá", 1)
        self.decir("¿Cuándo es el cumple de mamá?")
        self.assertTrue(self.a.burbuja.titulo.text().startswith("Mañana · "))
        self.decir("cuánto falta para el cumpleaños de Pedro")
        self.assertIn("«Cumpleaños de Pedro el 5 de marzo»", self.a.burbuja.titulo.text())
        self.decir("ideas de regalo para mamá")
        self.assertEqual((self.v.abierta, self.a.panel.pestanas.currentWidget()), ("Mamá", self.v))

    def test_aviso_dice_cuantas_no_cuales(self):
        self.llenar("cumple", "Lucía", 30)
        self.g.cambiar({"nombre": "Lucía", "op": "idea", "texto": "Cámara"})
        self.al.con.execute("UPDATE tareas SET actualizada = 0")
        self.a.burbuja.ocultar()
        self.a._avisar_eventos_proximos(datetime.combine(HOY, time(9, 1)))
        self.assertEqual(self.a.burbuja.extra.text(), "Tienes 1 idea de regalo anotada.")
        self.assertNotIn("Cámara", repr(self.windows))
        self.a.avisos._al_pulsar_boton("ver_fechas")
        self.assertIs(self.a.panel.pestanas.currentWidget(), self.v)

    def test_borrar_pregunta_y_hoy_no_ofrece_hecho(self):
        self.llenar("aniversario", "", 10)
        self.assertEqual(self.a.panel.pantalla_hoy.textos_fechas, ["Aniversario · en 10 días"])
        self.assertFalse(any("Aniversario" in t for t in self.a.panel.pantalla_hoy.textos))
        x = next(b for b in self.v.findChildren(QPushButton, "f_mini") if b.accessibleName().startswith("Quitar") and not b.isHidden())
        x.click()
        self.assertEqual(len(self.al.pendientes()), 1)
        x.click()
        self.assertEqual(self.al.pendientes(), [])
        self.assertTrue(self.a.panel.pantalla_hoy.tarjeta_fechas.isHidden())

    def test_los_que_ya_tenias_avisan_con_un_mes(self):
        cuando = datetime.combine(HOY + timedelta(days=200), time(9))
        for titulo, avisos in (("Cumpleaños de Ana", "7,1"), ("Cumpleaños de Luis", "3"), ("Renovar el DNI", "7,1")):
            self.al.agregar(titulo, cuando, "anual", "evento", avisos)
        self.al.guardar_ajuste("avisos_un_mes", "")
        self.cerrar()
        self.abrir()
        self.assertEqual({t.titulo: t.anticipacion for t in self.al.pendientes()},
                         {"Cumpleaños de Ana": "30,7,1", "Cumpleaños de Luis": "3", "Renovar el DNI": "7,1"})

    def test_celular(self):
        self.a.aplicar_acciones([
            {"id": 1, "tipo": "persona", "datos": {"nombre": "Mamá", "op": "idea", "texto": "Perfume"}},
            {"id": 2, "tipo": "persona", "datos": {"nombre": "Mamá", "op": "anio", "clase": "cumple", "anio": 1970}},
            {"id": 3, "tipo": "persona", "datos": {"nombre": "Mamá", "op": "dada", "texto": "Perfume", "anio": 2026}}])
        esperado = [{"nombre": "Mamá", "ideas": [{"texto": "Perfume", "dada": 2026}], "anios": {"cumple": 1970}}]
        self.assertEqual(self.a.contexto_celular()["personas"], esperado)
        self.assertEqual(json.loads(self.al.leer_ajuste("personas")), esperado)


if __name__ == "__main__":
    unittest.main()
