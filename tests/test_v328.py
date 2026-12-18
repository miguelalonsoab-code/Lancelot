"""
v3.28: hábitos — lista con racha semanal (un comodín por semana), aviso a su hora, escena de la cara al marcarlo,
tarjeta en Hoy, sección en Perfil y sincronía con el celular (contexto + acciones).

    python -m unittest tests.test_v328 -v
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

from nucleo import contexto
from nucleo.almacen import Almacen
from nucleo.comandos import interpretar_comando
from nucleo.habitos import (Habito, avisos_pendientes, buscar_habito, describir_racha, interpretar_habito, racha,
                            semana, texto_aviso)

try:
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
except ImportError:
    QApplication = None

HOY = date.today()
LUNES = date(2026, 12, 14)


class TestLogica(unittest.TestCase):
    def test_interpretar(self):
        h = interpretar_habito("lavarme los dientes todos los días a las 6")
        self.assertEqual((h.nombre, h.dias, h.hora, h.escena), ("Lavarme los dientes", tuple(range(7)), time(6), "dientes"))
        h = interpretar_habito("desayunar de lunes a viernes a las 6:15")
        self.assertEqual((h.dias, h.hora, h.escena), ((0, 1, 2, 3, 4), time(6, 15), "desayuno"))
        h = interpretar_habito("dormir temprano a las 10:30 pm")
        self.assertEqual((h.nombre, h.hora, h.escena), ("Dormir temprano", time(22, 30), "dormir"))
        self.assertIsNone(interpretar_habito("leer los fines de semana").hora)
        self.assertIsInstance(interpretar_habito("   "), str)

    def test_racha_con_comodin(self):
        h = Habito("Desayunar", tuple(range(7)), None, LUNES - timedelta(days=30))
        jueves = LUNES + timedelta(days=3)
        # lun, mar, (falta mié), y hoy jueves sin marcar todavía: el comodín perdona el miércoles
        hechos = {LUNES - timedelta(days=1), LUNES, LUNES + timedelta(days=1)}
        self.assertEqual(racha(h, hechos, jueves), 3)
        # dos faltas en la misma semana: se corta
        hechos = {LUNES - timedelta(days=1), LUNES}
        self.assertEqual(racha(h, hechos, jueves), 0)
        self.assertEqual(describir_racha(0), "sin racha")
        self.assertEqual(describir_racha(1), "racha 1 día")

    def test_semana(self):
        h = Habito("Desayunar", (0, 1, 2, 3, 4), None, LUNES - timedelta(days=5))
        estados = [d["estado"] for d in semana(h, {LUNES}, LUNES + timedelta(days=2))]
        self.assertEqual(estados, ["hecho", "falta", "hoy", "futuro", "futuro", "no_toca", "no_toca"])

    def test_avisos(self):
        h = Habito("Lavarme los dientes", tuple(range(7)), time(6), LUNES, id=1)
        ahora = datetime.combine(LUNES, time(6, 5))
        self.assertEqual(avisos_pendientes([h], {}, ahora, set()), [h])
        self.assertEqual(avisos_pendientes([h], {1: {LUNES}}, ahora, set()), [])           # ya lo hiciste
        self.assertEqual(avisos_pendientes([h], {}, ahora, {f"1:{LUNES.isoformat()}"}), [])  # ya avisado
        self.assertEqual(avisos_pendientes([h], {}, datetime.combine(LUNES, time(5, 59)), set()), [])
        self.assertEqual(texto_aviso(h), ("Lavarme los dientes", "¿Ya te lavaste los dientes?"))

    def test_buscar(self):
        hs = [Habito("Lavarme los dientes", tuple(range(7)), None, LUNES, id=1),
              Habito("Desayunar", tuple(range(7)), None, LUNES, id=2)]
        self.assertEqual(buscar_habito("me lave los dientes", hs).id, 1)
        self.assertEqual(buscar_habito("desayuné", hs).id, 2)
        self.assertIsNone(buscar_habito("fui al banco", hs))


class TestComandos(unittest.TestCase):
    def test_frases(self):
        casos = {
            "nuevo hábito: desayunar a las 6": ("habito_nuevo", "desayunar a las 6"),
            "mis hábitos": ("habitos", None),
            "ya me lavé los dientes": ("habito_hecho", "me lave los dientes"),
            "borra el hábito desayunar": ("habito_borrar", None),
        }
        for frase, (accion, texto) in casos.items():
            c = interpretar_comando(frase)
            self.assertEqual(c.accion, accion, frase)
            if texto:
                self.assertEqual(c.texto, texto, frase)
        self.assertEqual(interpretar_comando("ya terminé").accion, "terminar")
        self.assertEqual(interpretar_comando("ya fui al gimnasio").accion, "actividad_hecha")


class TestAlmacenYContexto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.al = Almacen(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.al.con.close()
        self.tmp.cleanup()

    def test_guardar_marcar_borrar(self):
        h = self.al.agregar_habito(Habito("Desayunar", (0, 1, 2, 3, 4), time(6, 15), LUNES))
        self.assertIsNotNone(h.id)
        self.assertEqual(self.al.habitos()[0], h)
        self.al.marcar_habito(h.id, LUNES)
        self.al.marcar_habito(h.id, LUNES)                       # dos veces no duplica
        self.al.marcar_habito(999, LUNES)                        # uno que no existe: nada
        self.assertEqual(self.al.marcas_habitos(LUNES, LUNES), {h.id: {LUNES}})
        self.al.marcar_habito(h.id, LUNES, False)
        self.assertEqual(self.al.marcas_habitos(LUNES, LUNES), {})
        self.al.marcar_habito(h.id, LUNES)
        self.al.borrar_habito(h.id)
        self.assertEqual((self.al.habitos(), self.al.marcas_habitos(LUNES, LUNES)), ([], {}))

    def test_contexto_ida_y_vuelta(self):
        h = Habito("Dormir temprano", tuple(range(7)), time(22, 30), LUNES, id=3)
        d = contexto.habito_a_dict(h)
        self.assertEqual(d, {"id": 3, "nombre": "Dormir temprano", "dias": [0, 1, 2, 3, 4, 5, 6], "hora": "22:30",
                             "creado": LUNES.isoformat()})
        self.assertEqual(contexto.habito_de_dict(d), h)
        sin_hora = contexto.habito_de_dict({**d, "hora": None})
        self.assertIsNone(sin_hora.hora)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV328(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.a.voz.habla.decir = lambda *_: None
        self.notificados = []
        self.a.notificador_windows.mensaje = lambda *x: self.notificados.append(x)
        self.a.guardar_perfil(time(5, 30), time(23, 0))

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def test_agregar_por_comando_y_duplicado(self):
        self.a.ejecutar_comando(interpretar_comando("nuevo hábito: lavarme los dientes a las 6"))
        self.assertEqual([h.nombre for h in self.a.almacen.habitos()], ["Lavarme los dientes"])
        self.assertIn("06:00", self.a.burbuja.titulo.text() + self.a.burbuja.extra.text())
        self.assertIsNone(self.a.agregar_habito("lavarme los dientes"))           # ya lo tenías
        self.assertEqual(len(self.a.almacen.habitos()), 1)

    def test_marcar_alterna_y_hace_escena(self):
        h = self.a.agregar_habito("lavarme los dientes")
        self.a.marcar_habito(h.id)
        self.assertEqual(self.a.marcas_recientes(), {h.id: {HOY}})
        self.assertEqual(self.a.cara.escena, "dientes")
        self.assertIn("racha 1 día", self.a.burbuja.titulo.text() + self.a.burbuja.extra.text())
        self.a.marcar_habito(h.id)                                                 # otro clic: desmarca
        self.assertEqual(self.a.marcas_recientes(), {})

    def test_dia_completo(self):
        h1 = self.a.agregar_habito("desayunar")
        h2 = self.a.agregar_habito("lavarme los dientes")
        self.a.marcar_habito(h1.id)
        self.a.marcar_habito(h2.id)
        self.assertEqual(self.a.burbuja.cabecera.text(), "Día completo")

    def test_marcar_por_texto(self):
        h = self.a.agregar_habito("desayunar")
        self.a.ejecutar_comando(interpretar_comando("ya desayuné"))
        self.assertEqual(self.a.marcas_recientes(), {h.id: {HOY}})
        self.a.ejecutar_comando(interpretar_comando("ya fui al banco"))                                   # no es hábito ni actividad
        self.assertEqual(len(self.a.marcas_recientes()[h.id]), 1)

    def test_aviso_a_su_hora_una_vez(self):
        h = self.a.agregar_habito("lavarme los dientes a las 6")
        self.a.burbuja.ocultar()
        self.a._avisar_habitos(datetime.combine(HOY, time(6, 2)))
        self.assertEqual(self.a.burbuja.titulo.text(), "¿Ya te lavaste los dientes?")
        self.assertEqual(self.notificados[-1], ("Lavarme los dientes", "¿Ya te lavaste los dientes?"))
        guardado = json.loads(self.a.almacen.leer_ajuste("habitos_avisados"))
        self.assertEqual(guardado, {"dia": HOY.isoformat(), "claves": [f"{h.id}:{HOY.isoformat()}"]})
        n = len(self.notificados)
        self.a.burbuja.ocultar()
        self.a._avisar_habitos(datetime.combine(HOY, time(6, 3)))
        self.assertEqual(len(self.notificados), n)                                 # no repite
        self.a.avisos._al_pulsar_boton(f"habito:{h.id}")                           # «Hecho» del aviso
        self.assertEqual(self.a.marcas_recientes(), {h.id: {HOY}})

    def test_contexto_lleva_habitos(self):
        h = self.a.agregar_habito("dormir temprano a las 10:30 pm")
        self.a.marcar_habito(h.id)
        ctx = self.a.contexto_celular()
        self.assertEqual([x["nombre"] for x in ctx["habitos"]], ["Dormir temprano"])
        self.assertEqual(ctx["marcas"], {str(h.id): [HOY.isoformat()]})
        self.assertEqual(ctx["habitos_avisados"], [])

    def test_acciones_del_celular(self):
        n = self.a.aplicar_acciones([
            {"id": 1, "tipo": "habito", "datos": {"nombre": "Desayunar", "dias": [0, 1, 2, 3, 4], "hora": "06:15"}},
            {"id": 2, "tipo": "habito", "datos": {"nombre": "desayunar", "dias": [0], "hora": None}},  # duplicado
        ])
        self.assertEqual(n, 2)
        hs = self.a.almacen.habitos()
        self.assertEqual([(h.nombre, h.hora) for h in hs], [("Desayunar", time(6, 15))])
        self.a.aplicar_acciones([{"id": 3, "tipo": "marca_habito", "datos": {"id": hs[0].id, "dia": HOY.isoformat(),
                                                                            "hecho": True}}])
        self.assertEqual(self.a.marcas_recientes(), {hs[0].id: {HOY}})
        self.a.aplicar_acciones([{"id": 4, "tipo": "quitar_habito", "datos": {"id": hs[0].id}}])
        self.assertEqual(self.a.almacen.habitos(), [])

    def test_tarjeta_hoy_y_perfil(self):
        h = self.a.agregar_habito("lavarme los dientes")
        self.a.refrescar()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)                # las filas viejas se van
        hoy = self.a.panel.pantalla_hoy
        self.assertEqual(hoy.cuenta_habitos.text(), "0 de 1")
        boton = [b for b in hoy.findChildren(QPushButton) if b.objectName() == "dia_habito"]
        self.assertEqual(len(boton), 1)                                            # solo hoy se puede marcar
        boton[0].click()
        self.assertEqual(self.a.marcas_recientes(), {h.id: {HOY}})
        self.assertEqual(hoy.cuenta_habitos.text(), "1 de 1")
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        perfil = [l.text() for l in self.a.panel.findChildren(QLabel) if l.objectName() == "fila_titulo"]
        self.assertIn("Lavarme los dientes", perfil)

    def test_tarjeta_vacia_y_nuevo(self):
        self.a.refrescar()
        hoy = self.a.panel.pantalla_hoy
        self.assertEqual(hoy.cuenta_habitos.text(), "")
        hoy.nuevo_habito.emit()
        self.assertEqual(self.a.panel.entrada.text(), "nuevo hábito: ")


if __name__ == "__main__":
    unittest.main()
