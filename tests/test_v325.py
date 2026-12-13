"""
v3.25: rutina de la mañana (con aviso para despertar), descanso después del trabajo o de clase, y traslado de
ida y de vuelta por separado (editable).

    python -m unittest tests.test_v325 -v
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

from nucleo.agenda import agenda_del_dia
from nucleo.almacen import Almacen
from nucleo.comandos import interpretar_comando
from nucleo.horario import (TITULO_DESCANSO, TITULO_RUTINA, Bloque, describir_libre, huecos, interpretar_bloque,
                            pausas)
from nucleo.saludo import aviso_despertar, debe_saludar, mensaje_despertar

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

MARTES = date(2026, 10, 20)
F = "%H:%M"


def trabajo(vuelta=None) -> Bloque:
    return Bloque((0, 1, 2, 3, 4), time(8, 30), time(17, 30), "Trabajo en Sanna", 1, 45, "trabajo", vuelta)


def texto(lista) -> list[str]:
    return [f"{a:%H:%M}-{b:%H:%M} {t}" for a, b, t in lista]


class TestPausas(unittest.TestCase):
    def test_rutina_y_descanso_tras_el_trabajo(self):
        p = pausas(MARTES, [trabajo(65)], [], time(5, 30), 30, {"trabajo": 30, "clase": 15})
        self.assertEqual(texto(p), [f"05:30-06:00 {TITULO_RUTINA}", f"18:35-19:05 {TITULO_DESCANSO}"])

    def test_el_descanso_no_se_mete_en_el_bloque_siguiente(self):
        clase = Bloque((1,), time(19), time(21), "Clase de redes", 2, 15, "clase")
        p = pausas(MARTES, [trabajo(65), clase], [], time(5, 30), 30, {"trabajo": 30, "clase": 15})
        # llega 18:35; la clase empieza 19:00 con 15 min de ida -> descanso solo hasta 18:45
        self.assertEqual(texto(p), [f"05:30-06:00 {TITULO_RUTINA}", f"18:35-18:45 {TITULO_DESCANSO}",
                                    f"21:15-21:30 {TITULO_DESCANSO}"])

    def test_sin_descanso_para_otro_ni_si_ese_dia_no_va(self):
        from nucleo.horario import Excepcion
        ingles = Bloque((1,), time(8), time(10), "Inglés", 3, 0, "otro")
        self.assertEqual(texto(pausas(MARTES, [ingles], [], time(6), 0, {"trabajo": 30})), [])
        libre = Excepcion(MARTES, MARTES, "traba", "No trabajo")
        self.assertEqual(texto(pausas(MARTES, [trabajo()], [libre], time(6), 30, {"trabajo": 30})),
                         [f"06:00-06:30 {TITULO_RUTINA}"])

    def test_huecos_respetan_rutina_descanso_y_vuelta(self):
        bloques = [trabajo(65)]
        extras = pausas(MARTES, bloques, [], time(5, 30), 30, {"trabajo": 30})
        libres = huecos(MARTES, bloques, time(5, 30), time(23), None, 30, [], extras)
        self.assertEqual(describir_libre(libres), "06:00–07:45 (1 h 45 min) · 19:05–23:00 (3 h 55 min)")

    def test_vuelta_y_texto_del_bloque(self):
        self.assertEqual(trabajo().vuelta, 45)                                   # sin anotar: igual que la ida
        self.assertEqual(trabajo(65).vuelta, 65)
        self.assertTrue(trabajo().describir().endswith("· traslado 45 min"))
        self.assertTrue(trabajo(65).describir().endswith("· ida 45 min, vuelta 1 h 5 min"))
        self.assertIsNone(interpretar_bloque("lunes de 8 a 5 trabajo, traslado 45 min").traslado_vuelta)

    def test_la_agenda_muestra_rutina_y_descanso(self):
        b = trabajo(65)
        extras = pausas(MARTES, [b], [], time(5, 30), 30, {"trabajo": 30})
        items = agenda_del_dia(MARTES, [b], [], [], [], pausas=extras)
        self.assertEqual([(i.tipo, i.titulo) for i in items],
                         [("pausa", TITULO_RUTINA), ("bloque", "Trabajo en Sanna"), ("pausa", TITULO_DESCANSO)])
        self.assertEqual(items[1].detalle, "Traslado: 45 min antes y 1 h 5 min después")


class TestDespertar(unittest.TestCase):
    def test_mensaje(self):
        titulo, cuerpo = aviso_despertar("05:30", 30, "Miguel")
        self.assertEqual(titulo, "Buenos días, Miguel")
        self.assertIn("aséate", cuerpo)
        self.assertTrue(cuerpo.endswith("A las 06:00 te cuento cómo viene tu día."))
        m = mensaje_despertar(datetime(2026, 10, 20, 5, 30), time(5, 30), 30, "Miguel")
        self.assertIn("• Aséate y vístete", m.texto)
        self.assertIn("A las 6 de la mañana te cuento", m.hablado)
        self.assertEqual(aviso_despertar("06:00", 30, "")[0], "Buenos días")

    def test_el_saludo_espera_a_que_termine_la_rutina(self):
        self.assertFalse(debe_saludar(datetime(2026, 10, 20, 5, 45), None, time(6, 0)))
        self.assertTrue(debe_saludar(datetime(2026, 10, 20, 6, 0), None, time(6, 0)))
        self.assertTrue(debe_saludar(datetime(2026, 10, 20, 7, 0), None, 6))      # la hora entera de antes sigue valiendo


class TestComandosTraslado(unittest.TestCase):
    def test_vuelta_por_texto(self):
        c = interpretar_comando("para volver del trabajo tardo 1 hora y 5 minutos")
        self.assertEqual((c.accion, c.texto, c.destino), ("traslado_vuelta", "trabajo", "1 hora y 5 minutos"))
        c = interpretar_comando("del trabajo a casa me demoro 70 minutos")
        self.assertEqual((c.accion, c.texto), ("traslado_vuelta", "trabajo"))
        self.assertEqual(interpretar_comando("del 28 de diciembre al 3 de enero son mis vacaciones").accion, "excepcion")


class TestAlmacen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.a = Almacen(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.a.con.close()
        self.tmp.cleanup()

    def test_traslado_de_vuelta(self):
        b = self.a.agregar_bloque(trabajo())
        self.assertIsNone(self.a.horario()[0].traslado_vuelta)
        self.a.cambiar_traslado_vuelta(b.id, 65)
        self.assertEqual((self.a.horario()[0].traslado, self.a.horario()[0].vuelta), (45, 65))
        self.a.cambiar_traslado_vuelta(b.id, None)
        self.assertEqual(self.a.horario()[0].vuelta, 45)
        self.a.cambiar_traslado_vuelta(b.id, 999)
        self.assertEqual(self.a.horario()[0].vuelta, 240)                         # tope de 4 horas

    def test_perfil_con_rutina_y_descansos(self):
        self.assertEqual((self.a.perfil().rutina, self.a.perfil().descanso_trabajo, self.a.perfil().descanso_clase),
                         (30, 30, 15))
        self.a.guardar_perfil(rutina=45, descanso_trabajo=20, descanso_clase=0)
        p = self.a.perfil()
        self.assertEqual((p.rutina, p.descanso_trabajo, p.descanso_clase), (45, 20, 0))
        self.assertEqual(p.descansos, {"trabajo": 20, "clase": 0})


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV325(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        from tests.test_v319 import ServidorConAcciones
        self.tmp = tempfile.TemporaryDirectory()
        carpeta = Path(self.tmp.name)
        (carpeta / "nube.json").write_text(json.dumps({"url": "https://lancelot.prueba.workers.dev", "clave": "x"}))
        self.a = modulo.Asistente(self.app, ruta_bd=carpeta / "t.db")
        self.dicho = []
        self.a.voz.habla.decir = lambda texto, *_: self.dicho.append(texto)
        self.servidor = ServidorConAcciones()
        self.a.nube.pedir = self.servidor.sync
        self.a.agregar_bloque("de lunes a viernes de 8:30 a 5:30 trabajo en Sanna, traslado 45 min")
        self.a.guardar_perfil(time(5, 30))
        self.trabajo = self.a.almacen.horario()[0]

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def sincronizar(self):
        desde = int(self.a.almacen.leer_ajuste("nube_cursor", "0"))
        self.a.nube._trabajar(desde, self.a.almacen.cambios_por_subir(), self.a._preferencias_para_subir(),
                              self.a._extra_para_subir())
        self.app.processEvents()

    def test_horas_libres_y_sugerencias_despues_de_rutina_y_descanso(self):
        libres = self.a.horas_libres(MARTES, datetime(2026, 10, 20, 0, 0))
        self.assertEqual(describir_libre(libres), "06:00–07:45 (1 h 45 min) · 18:45–23:00 (4 h 15 min)")
        plan = self.a.plan_del_dia(MARTES, datetime(2026, 10, 20, 5, 0))
        self.assertTrue(all(s.inicio >= datetime(2026, 10, 20, 6, 0) for s in plan.sugerencias))
        self.assertFalse(any(datetime(2026, 10, 20, 18, 15) <= s.inicio < datetime(2026, 10, 20, 18, 45)
                             for s in plan.sugerencias))

    def test_editar_ida_y_vuelta_en_la_pestana_horario(self):
        from PySide6.QtWidgets import QSpinBox
        p = self.a.panel
        self.a.refrescar()
        fila = p.lista_horario.itemWidget(p.lista_horario.item(0))
        ida = fila.findChild(QSpinBox, "traslado_ida")
        vuelta = fila.findChild(QSpinBox, "traslado_vuelta")
        self.assertEqual((ida.value(), vuelta.value()), (45, 45))
        vuelta.setValue(65)
        vuelta.editingFinished.emit()
        b = self.a.almacen.horario()[0]
        self.assertEqual((b.traslado, b.traslado_vuelta), (45, 65))
        libres = self.a.horas_libres(MARTES, datetime(2026, 10, 20, 0, 0))
        self.assertTrue(describir_libre(libres).endswith("· 19:05–23:00 (3 h 55 min)"))   # 17:30 + 65 + 30 de descanso

    def test_perfil_en_la_pestana(self):
        p = self.a.panel
        self.a.refrescar()
        self.assertEqual((p.campo_rutina.value(), p.campo_descanso_trabajo.value(), p.campo_descanso_clase.value()),
                         (30, 30, 15))
        p.campo_rutina.setValue(45)
        p.campo_descanso_trabajo.setValue(20)
        boton = next(b for b in p.findChildren(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)
                     if b.text() == "Guardar" and b.objectName() == "agregar" and b.parent() is p.campo_rutina.parent())
        boton.click()
        self.assertEqual((self.a.perfil.rutina, self.a.perfil.descanso_trabajo), (45, 20))
        self.assertIn("rutina 45 min", self.a.burbuja.extra.text() + self.a.burbuja.titulo.text())

    def test_vuelta_por_comando(self):
        self.a.ejecutar_comando(interpretar_comando("para volver del trabajo tardo 1 hora y 5 minutos"))
        b = self.a.almacen.horario()[0]
        self.assertEqual((b.traslado, b.vuelta), (45, 65))
        self.a.ejecutar_comando(interpretar_comando("al trabajo tardo 50 minutos"))   # la ida no pisa la vuelta
        b = self.a.almacen.horario()[0]
        self.assertEqual((b.traslado, b.vuelta), (50, 65))

    def test_desde_el_celular(self):
        self.sincronizar()
        c = self.servidor.contexto
        self.assertEqual((c["perfil"]["minutos_para_arrancar"], c["perfil"]["descanso_trabajo"], c["perfil"]["nombre"]),
                         (30, 30, "Miguel"))
        self.assertIn("traslado_vuelta", c["horario"][0])
        self.servidor.del_celular("traslado_bloque", {"id": self.trabajo.id, "ida": 50, "vuelta": 70})
        self.servidor.del_celular("perfil", {"rutina": 40, "descanso_clase": 10})
        self.sincronizar()
        b = self.a.almacen.horario()[0]
        self.assertEqual((b.traslado, b.vuelta), (50, 70))
        self.assertEqual((self.a.perfil.rutina, self.a.perfil.descanso_clase), (40, 10))
        self.sincronizar()
        self.assertEqual(self.servidor.contexto["horario"][0]["traslado_vuelta"], 70)

    def test_despertar_una_vez_y_saludo_despues_de_la_rutina(self):
        hoy = date.today()
        a_las = lambda h, m: datetime.combine(hoy, time(h, m))          # noqa: E731
        self.assertFalse(self.a.despertar(a_las(5, 20)))                 # todavía no
        self.assertTrue(self.a.despertar(a_las(5, 31)))
        self.assertTrue(self.a.burbuja.titulo.text().startswith("Buenos días") or
                        "Buenos días" in self.a.burbuja.cabecera.text())
        self.assertTrue(any("aséate" in d for d in self.dicho))
        self.assertFalse(self.a.despertar(a_las(5, 40)))                 # una vez por día
        self.a.almacen.guardar_ajuste("ultimo_despertar", "")
        self.assertFalse(self.a.despertar(a_las(9, 0)))                  # si prendes la laptop tarde, no

    def test_semana_dibuja_rutina_y_descanso(self):
        p = self.a.panel
        hoy = date.today()
        lunes = hoy - timedelta(days=hoy.weekday())
        p.ver_calendario(lunes)
        p.b_semana.click()
        self.a.refrescar()
        p.semana_cal.resize(460, 600)
        p.semana_cal.grab()
        self.assertIn("Rutina", p.semana_cal.nombres_escritos)
        self.assertIn("Descanso", p.semana_cal.nombres_escritos)


if __name__ == "__main__":
    unittest.main()
