"""
v3.29.3: citas y sorpresas — planes según tus horas libres y tu presupuesto, y títulos privados que no se filtran por
los avisos, la voz ni las listas. La lógica compartida se prueba con tests/casos_citas.py.

    python -m unittest tests.test_v3293 -v
"""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.comandos import interpretar_comando
from nucleo.horario import Bloque
from nucleo.interprete import interpretar

try:
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
except ImportError:
    QApplication = None

SECRETO = "Comprar anillo"
PREFS = {"con": "Ana", "gustos": "museos, comer rico", "zonas": "Barranco", "minimo": "80", "maximo": "200", "ya": "Circuito del agua"}
PLAN = {"titulo": "Museo y café", "pasos": ["16:00 Museo", "18:00 Café"], "costo": 90, "antes": ["Comprar entradas"]}


class NubeFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir_planes(self, cuerpo):
        self.pedidos.append(cuerpo)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestCitas(unittest.TestCase):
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
        self.g, self.v, self.al = self.a.citas, self.a.panel.pantalla_citas, self.a.almacen

    def cerrar(self):
        self.a.salir()
        self.al.con.close()

    def tearDown(self):
        self.cerrar()
        self.tmp.cleanup()

    def textos(self, widget) -> str:
        return "\n".join([w.text() for w in widget.findChildren(QLabel) if not w.isHidden()]
                         + [f"{b.text()} {b.accessibleName()}" for b in widget.findChildren(QPushButton)])

    def abrir_citas(self):
        self.g.cambiar({"op": "prefs", "prefs": PREFS})
        self.a.ejecutar_comando(interpretar_comando("planea una cita"))
        self.assertTrue(self.v.isVisible())

    def pedir(self, planes):
        """Toca «Proponer», con un servidor que responde `planes`."""
        real, self.a.nube = self.a.nube, NubeFalsa()
        try:
            self.v.b_proponer.click()
            pedido = self.a.nube.pedidos[0]
        finally:
            self.a.nube = real
        self.assertFalse(self.v.b_proponer.isEnabled())
        self.g.al_llegar("2020-01-01 10:00", [PLAN])                 # la respuesta de otro pedido no cuenta
        self.assertEqual(self.v.planes, [])
        self.g.al_llegar(pedido["desde"], planes)
        self.assertTrue(self.v.b_proponer.isEnabled())
        return pedido

    # ---------------------------------------------------------- títulos privados
    def test_una_sorpresa_no_se_filtra(self):
        ahora = datetime.now().replace(second=0, microsecond=0)
        r = interpretar(f"sorpresa: {SECRETO.lower()} mañana a las 8")
        self.assertEqual(r.titulo, f"🔒 {SECRETO}")
        self.a.agregar(r.titulo, ahora - timedelta(minutes=30), None)
        self.a.agregar(f"🔒 Cita: {SECRETO}", ahora + timedelta(minutes=2), None, "evento", "1", 120)
        self.a.agregar(f"🔒 Viaje: {SECRETO}", ahora + timedelta(hours=20), None, "evento", "1")
        self.a.panel.abrir()
        for i in range(9):
            self.a.panel.pestanas.setCurrentIndex(i)
            self.a.refrescar()
        visto = [self.textos(self.a.panel), self.textos(self.a.burbuja)]
        for tarea in self.al.pendientes():
            self.a.notificador_windows.notificar(tarea)
        self.a.revisar()
        self.a._avisar_eventos_proximos(ahora)
        for frase in ("qué tengo para hoy", "qué tengo vencido", "resumen", "buenos días"):
            c = interpretar_comando(frase)
            self.a.ejecutar_comando(c, True)
            visto.append(self.textos(self.a.burbuja))
        visto += [*self.hablado, *(" ".join(map(str, x)) for x in self.windows), self.a.bandeja.toolTip()]
        todo = "\n".join(visto)
        self.assertNotIn("anillo", todo.lower())
        self.assertIn("Pendiente privado", todo)
        self.assertTrue(self.hablado and self.windows)
        vencida = next(t for t in self.al.pendientes() if t.titulo == f"🔒 {SECRETO}")
        self.a.panel.empezar_edicion(vencida)                        # tú sí lo ves, al editarla
        self.assertIn(SECRETO, self.a.panel.entrada.text())
        self.assertEqual(interpretar(self.a.panel.entrada.text() + " mañana 9am").titulo, f"🔒 {SECRETO}")   # y sigue privada

    # -------------------------------------------------------------------- planear
    def test_pide_segun_tus_ratos_y_sin_el_nombre(self):
        self.al.agregar_bloque(Bloque(tuple(range(7)), time(8), time(18), "Trabajo"))
        self.abrir_citas()
        self.assertTrue(all(r["desde"][11:] >= "18:00" for r in self.v.ratos))
        self.v.c_rato.setCurrentIndex(1)
        pedido = self.pedir([PLAN])
        self.assertEqual(pedido["hasta"], self.v.ratos[1]["hasta"])
        self.assertEqual(pedido["prefs"], {"gustos": ["museos", "comer rico"], "zonas": ["Barranco"], "minimo": 80, "maximo": 200})
        self.assertEqual(pedido["ya"], ["Circuito del agua"])
        self.assertNotIn("Ana", repr(pedido))
        self.assertIn("confírmalos", self.v.estado.text())

    def test_sin_ia_salen_planes_generales(self):
        self.abrir_citas()
        self.pedir(None)
        self.assertEqual(len(self.v.planes), 3)
        self.assertEqual(self.v.planes[0]["titulo"], "Museo y café")          # lo primero, lo que les gusta
        self.assertTrue(all(80 <= p["costo"] <= 200 for p in self.v.planes))
        self.assertIn("No pude preguntarle", self.v.estado.text())

    def test_elegir_anota_y_quitar_borra_todo(self):
        self.abrir_citas()
        self.a.agregar("Comprar entradas", datetime.now() + timedelta(days=2), None)       # una tarea tuya parecida
        dia = (date.today() + timedelta(days=9)).isoformat()
        for sorpresa in (True, False):
            with self.subTest(sorpresa=sorpresa):
                self.v.c_sorpresa.setChecked(sorpresa)
                self.v.mostrar_planes([PLAN], dia, True)
                next(b for b in self.v.findChildren(QPushButton) if b.text() == "Elegir este" and not b.isHidden()).click()
                marca = "🔒 " if sorpresa else ""
                nuevas = {t.titulo: t for t in self.al.pendientes()}
                evento = nuevas[f"{marca}Cita: Museo y café"]
                self.assertEqual((f"{evento.fecha:%Y-%m-%d %H:%M}", evento.duracion, evento.anticipacion), (f"{dia} 16:00", 210, "1"))
                self.assertEqual(nuevas[f"{marca}Comprar entradas (cita del {dia[8:]}/{dia[5:7]})"].fecha.date(), date.today() + timedelta(days=6))
                self.assertFalse(self.v.c_sorpresa.isChecked())
                self.assertEqual(self.v.textos[0].startswith("Cita sorpresa"), sorpresa)
                self.assertIn("Museo y café", self.g.estado["lista"][0]["titulo"])
                self.a.reprogramar(evento.id, evento.fecha + timedelta(days=1))              # la moviste: sigue siendo la misma
                self.assertEqual(self.g.proximas()[0]["cuando"][:10], (date.today() + timedelta(days=10)).isoformat())
                self.g.quitar(f"{dia} 16:00")
                self.assertEqual([t.titulo for t in self.al.pendientes()], ["Comprar entradas"])
                self.assertEqual(self.g.estado["lista"], [])

    def test_la_sorpresa_se_destapa_solo_mientras_miras(self):
        self.abrir_citas()
        self.g.elegir(PLAN, (date.today() + timedelta(days=9)).isoformat(), True)
        self.g.mostrar(datetime.now())
        self.assertNotIn("Museo y café", self.textos(self.v))
        next(b for b in self.v.findChildren(QPushButton) if b.text() == "Ver" and not b.isHidden()).click()
        self.assertIn("Museo y café", self.v.textos[0])
        self.a.panel.pestanas.setCurrentIndex(5)
        self.assertTrue(self.v.textos[0].startswith("Cita sorpresa"))

    def test_una_hora_que_ya_paso_no_se_anota(self):
        self.g.elegir(PLAN, (date.today() - timedelta(days=1)).isoformat(), False)
        self.assertEqual((self.al.pendientes(), self.g.estado["lista"]), ([], []))

    def test_escribiendo_los_gustos_el_refresco_no_borra(self):
        self.abrir_citas()
        self.v.b_cambiar.click()
        self.v.campos["gustos"].setText("bailar")
        self.v.c_rato.setCurrentIndex(2)
        elegido = self.v.c_rato.currentData()
        self.a.refrescar()
        self.assertEqual(self.v.campos["gustos"].text(), "bailar")
        self.assertEqual(self.v.c_rato.currentData(), elegido)
        self.v.b_guardar.click()
        self.assertEqual(self.g.estado["prefs"]["gustos"], ["bailar"])
        self.assertFalse(self.v.caja_prefs.isVisible())

    def test_del_celular_y_de_vuelta(self):
        cita = {**PLAN, "inicio": f"{date.today() + timedelta(days=5)} 16:00", "sorpresa": True}
        self.a.aplicar_acciones([{"id": 1, "tipo": "cita", "datos": {"op": "prefs", "prefs": PREFS}},
                                 {"id": 2, "tipo": "cita", "datos": {"op": "agregar", "cita": cita}}])
        subido = self.a.contexto_celular()["citas"]
        self.assertEqual((subido["prefs"]["con"], subido["lista"]), ("Ana", [cita]))
        self.assertEqual(self.al.pendientes(), [])                     # el evento llega por la sincronización, no dos veces


if __name__ == "__main__":
    unittest.main()
