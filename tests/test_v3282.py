"""
v3.28.2: IA de respaldo. Si escribes una tarea sin fecha o una pregunta que no es comando, la laptop le pide a la
IA del servidor que reescriba la frase; la frase queda en el campo (con su vista previa) y tú confirmas con Enter.

    python -m unittest tests.test_v3282 -v
"""
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.comandos import interpretar_comando, parece_pregunta
from nucleo.interprete import interpretar

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


def lista_de_ia_js(nombre: str) -> list[str]:
    """Las frases de ejemplo que el servidor le enseña a la IA (movil/src/ia.js)."""
    codigo = (RAIZ / "movil" / "src" / "ia.js").read_text(encoding="utf-8")
    bloque = re.search(rf"export const {nombre} = \[(.*?)\];", codigo, re.S).group(1)
    return re.findall(r'"([^"]+)"', bloque)


class TestReglas(unittest.TestCase):
    def test_parece_pregunta_igual_que_en_js(self):
        for f in ["qué tengo mañana", "¿tengo algo el jueves", "cuándo es el examen?", "Cuántas tareas me quedan",
                  "tengo algo hoy", "hay algo pendiente"]:
            self.assertTrue(parece_pregunta(f), f)
        for f in ["pagar la luz mañana", "queso para la cena", "comprar pan a las 5", "llamar a quique"]:
            self.assertFalse(parece_pregunta(f), f)

    def test_los_ejemplos_de_la_ia_los_entiende_python(self):
        comandos = lista_de_ia_js("FORMAS_COMANDO")
        tareas = lista_de_ia_js("FORMAS_TAREA")
        self.assertGreater(len(comandos), 20)
        self.assertGreater(len(tareas), 5)
        for f in comandos:
            self.assertIsNotNone(interpretar_comando(f), f)
        ahora = datetime(2026, 12, 19, 12, 10)
        for f in tareas:
            r = interpretar(f, ahora)
            self.assertTrue(r.fecha and r.titulo and not interpretar_comando(f), f)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestSincronizadorIa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from interfaz.sincronizador import Sincronizador
        self.s = Sincronizador("https://lancelot.ejemplo", "AAAAA-BBBBB-CCCCC-DDDDD", "3.28.2")
        self.recibido = []
        self.s.ia_respondio.connect(lambda t, r: self.recibido.append((t, r)))

    def test_respuesta_y_errores(self):
        self.s.pedir_ia = lambda texto: {"frase": "mis hábitos", "restantes": 149}
        self.s._entender("como voy con mis habitos")
        self.assertEqual(self.recibido[-1], ("como voy con mis habitos", {"frase": "mis hábitos", "restantes": 149}))

        def falla_503(texto):
            raise urllib.error.HTTPError("u", 503, "x", {}, io.BytesIO(
                json.dumps({"error": "La IA no está activada en tu servidor: corre «npm run configurar»."}).encode()))
        self.s.pedir_ia = falla_503
        self.s._entender("x")
        self.assertEqual(self.recibido[-1][1], {"error": "La IA no está activada en tu servidor: corre «npm run configurar»."})

        def sin_red(texto):
            raise OSError("sin red")
        self.s.pedir_ia = sin_red
        self.s._entender("x")
        self.assertEqual(self.recibido[-1][1], {"error": "Sin conexión con el servidor."})


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestPanelConIa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.p = self.a.panel
        self.p.ia_disponible = True
        self.pedidas = []
        self.p.ia_pedida.connect(self.pedidas.append)

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def escribir(self, texto):
        self.p.entrada.setText(texto)
        self.p._al_enviar()

    def titulos(self):
        return [t.titulo for t in self.a.almacen.pendientes()]

    def test_sin_fecha_la_ia_reescribe_y_tu_confirmas(self):
        self.escribir("pagar el cable a fin de mes")
        self.assertEqual(self.pedidas, ["pagar el cable a fin de mes"])
        self.assertEqual(self.p.vista.text(), "Preguntándole a la IA…")
        self.p._al_enviar()                                        # Enter otra vez mientras espera: nada
        self.assertEqual((len(self.pedidas), self.titulos()), (1, []))
        self.p.mostrar_ia("pagar el cable a fin de mes", {"frase": "pagar el cable el 31 de diciembre a las 9"})
        self.assertEqual(self.p.entrada.text(), "pagar el cable el 31 de diciembre a las 9")
        self.assertTrue(self.p.vista.text().startswith("IA: Entendí: «Pagar el cable»"), self.p.vista.text())
        self.p._al_enviar()                                        # confirmas
        t = self.a.almacen.pendientes()[0]
        self.assertEqual((t.titulo, t.fecha.month, t.fecha.day, t.fecha.hour), ("Pagar el cable", 12, 31, 9))
        self.assertEqual(len(self.pedidas), 1)

    def test_si_elegiste_la_fecha_a_mano_no_pregunta(self):
        self.p.entrada.setText("comprar pan")
        manana = (datetime.now() + timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
        from PySide6.QtCore import QDateTime
        self.p.selector_fecha.setDateTime(QDateTime(manana))
        self.p._al_enviar()
        self.assertEqual(self.pedidas, [])
        self.assertEqual(self.titulos(), ["Comprar pan"])

    def test_pregunta_que_la_ia_no_sabe_no_se_anota(self):
        self.escribir("¿qué tengo mañana?")
        self.assertEqual(self.pedidas, ["¿qué tengo mañana?"])
        self.p.mostrar_ia("¿qué tengo mañana?", {"frase": None})
        self.assertIn("Todavía no sé responder eso", self.p.vista.text())
        self.p._al_enviar()
        self.assertEqual((len(self.pedidas), self.titulos()), (1, []))   # ni otra pregunta ni una tarea rara

    def test_pregunta_que_si_es_comando(self):
        self.escribir("qué hábitos me faltan hoy")
        self.p.mostrar_ia("qué hábitos me faltan hoy", {"frase": "mis hábitos"})
        self.assertTrue(self.p.vista.text().startswith("IA: Comando:"), self.p.vista.text())

    def test_error_de_la_ia_y_luego_como_antes(self):
        self.escribir("comprar pan")
        self.p.mostrar_ia("comprar pan", {"error": "Sin conexión con el servidor."})
        self.assertIn("Sin conexión con el servidor. Enter otra vez", self.p.vista.text())
        self.p._al_enviar()                                        # sigue como siempre: fecha del selector
        self.assertEqual(self.titulos(), ["Comprar pan"])

    def test_respuesta_vieja_se_ignora(self):
        self.escribir("comprar pan")
        self.p.entrada.setText("otra cosa")
        self.p.mostrar_ia("algo distinto", {"frase": "mis hábitos"})
        self.assertEqual(self.p.entrada.text(), "otra cosa")

    def test_sin_ia_como_antes_pero_sin_preguntas_como_tareas(self):
        self.p.ia_disponible = False
        self.escribir("comprar pan")
        self.assertEqual(self.titulos(), ["Comprar pan"])
        self.escribir("¿qué tengo mañana?")
        self.assertEqual(self.titulos(), ["Comprar pan"])
        self.assertIn("Todavía no sé responder eso", self.p.vista.text())
        self.assertEqual(self.pedidas, [])

    def test_vista_previa_avisa_que_puede_usar_la_ia(self):
        self.p.entrada.setText("comprar pan")
        self.assertIn("Enter y la IA busca la fecha", self.p.vista.text())
        self.p.entrada.setText("qué tengo el jueves")
        self.assertEqual(self.p.vista.text(), "Parece una pregunta: Enter y se la paso a la IA para entenderla.")


if __name__ == "__main__":
    unittest.main()
