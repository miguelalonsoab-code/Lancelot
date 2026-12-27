"""
v3.29: visión board — metas con las cuatro partes del WOOP, enlazadas a hábitos y tareas; meta del día que rota o se
fija; fotos, guía de tres pasos, tarjeta en Hoy y comandos.

    python -m unittest tests.test_v329 -v
"""
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nucleo.almacen import Almacen, Tarea
from nucleo.comandos import interpretar_comando
from nucleo.habitos import Habito
from nucleo.vision import (MAXIMO_METAS, Meta, anio_vision, avance, avanzo_esta_semana, constancia, elegir_meta_del_dia,
                           inferir_area, leer_metas, limpiar_plan, proximo_paso)

try:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

HOY = date(2026, 12, 23)                         # miércoles
AHORA = datetime.combine(HOY, time(10))
TODOS = tuple(range(7))


def tarea(titulo, fecha, estado="pendiente"):
    return Tarea(1, titulo, fecha, None, estado, False)


class TestLogica(unittest.TestCase):
    def test_area(self):
        for texto, area in (("Aprobar todo el ciclo 2027-1", "estudios"), ("Dormir antes de las 23:00", "salud"),
                            ("Conseguir mis prácticas en TI", "trabajo"), ("Terminar La Mazmorra del Dragón", "personal"),
                            ("App de Agua Casinera", "personal")):
            self.assertEqual(inferir_area(texto), area, texto)

    def test_leer_metas(self):
        self.assertEqual(leer_metas("- dormir temprano\n\n2) Leer más\n  dormir  temprano "), ["Dormir temprano", "Leer más"])

    def test_plan(self):
        si, entonces = limpiar_plan("Si a las 22:30 sigo en la laptop,", "entonces la cierro.")
        self.assertEqual((si, entonces), ("a las 22:30 sigo en la laptop", "la cierro"))
        self.assertEqual(Meta("x", plan_si=si, plan_entonces=entonces).plan,
                         "Si a las 22:30 sigo en la laptop, entonces la cierro.")
        self.assertEqual(Meta("x", plan_si=si).plan, "")
        self.assertEqual(Meta("x", plan_entonces="la cierro").plan, "La cierro.")

    def test_anio(self):
        self.assertEqual((anio_vision(date(2026, 11, 30)), anio_vision(HOY), anio_vision(date(2027, 1, 1))), (2026, 2027, 2027))

    def test_avance(self):
        h = Habito("Dormir", TODOS, None, HOY, id=1)
        quince = {HOY - timedelta(days=i) for i in range(15)}
        self.assertEqual(constancia(h, quince, HOY), 0.5)
        self.assertLess(constancia(h, {HOY}, HOY), 0.05)                       # nuevo y hecho hoy: no es 100 %
        hecha, falta = tarea("a", AHORA, "hecha"), tarea("b", AHORA)
        self.assertEqual(avance(Meta("m"), [h], [hecha], {1: quince}, HOY), 75)
        self.assertEqual(avance(Meta("m"), [], [hecha, falta], {}, HOY), 50)
        self.assertIsNone(avance(Meta("m"), [], [], {}, HOY))
        self.assertEqual(avance(Meta("m", cumplida=HOY), [], [], {}, HOY), 100)

    def test_proximo_paso(self):
        h = Habito("Dormir", TODOS, time(22, 30), HOY, id=1)
        manana = tarea("Repasar", AHORA + timedelta(days=1))
        self.assertEqual(proximo_paso([h], [manana], {}, AHORA).titulo, "Dormir")
        self.assertEqual(proximo_paso([h], [manana], {1: {HOY}}, AHORA).titulo, "Repasar")
        self.assertEqual(proximo_paso([h], [tarea("Vencida", AHORA - timedelta(days=2))], {}, AHORA).titulo, "Vencida")
        self.assertIsNone(proximo_paso([], [tarea("x", AHORA, "hecha")], {}, AHORA))

    def test_semana(self):
        h = Habito("Dormir", TODOS, None, HOY, id=1)
        self.assertTrue(avanzo_esta_semana([h], [], {1: {date(2026, 12, 21)}}, HOY))
        self.assertFalse(avanzo_esta_semana([h], [date(2026, 12, 20)], {1: {date(2026, 12, 20)}}, HOY))

    def test_meta_del_dia(self):
        ms = [Meta("a", id=1), Meta("b", id=2, cumplida=HOY), Meta("c", id=3)]
        ayer = HOY - timedelta(days=1)

        def elegir(*args, **kw):
            m = elegir_meta_del_dia(*args, **kw)
            return m and m.id
        self.assertEqual(elegir(ms, HOY), 1)
        self.assertEqual(elegir(ms, HOY, (HOY, 1)), 1)                          # todo el día, la misma
        self.assertEqual(elegir(ms, HOY, (ayer, 1)), 3)                         # rota y se salta la cumplida
        self.assertEqual(elegir(ms, HOY, (ayer, 3)), 1)                         # da la vuelta
        self.assertEqual(elegir(ms, HOY, (HOY, 1), saltar=True), 3)
        self.assertEqual(elegir(ms, HOY, (ayer, 1), fijada=1), 1)               # fijada: no rota
        self.assertEqual(elegir(ms, HOY, (HOY, 1), fijada=2), 1)                # la fijada ya se cumplió
        self.assertIsNone(elegir([], HOY))

    def test_comandos(self):
        for frase, accion in (("mis metas", "vision"), ("abre mis metas", "vision"), ("mi meta de hoy", "meta_dia"),
                              ("meta de estudio 90 minutos", "meta_estudio")):
            self.assertEqual(interpretar_comando(frase).accion, accion, frase)
        c = interpretar_comando("nueva meta: Aprobar Cálculo II")
        self.assertEqual((c.accion, c.texto), ("meta_nueva", "Aprobar Cálculo II"))


class TestAlmacen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.al = Almacen(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.al.con.close()
        self.tmp.cleanup()

    def test_metas_y_enlaces(self):
        m = self.al.guardar_meta(Meta("Dormir", "salud", "d", "r", "o", "s", "e", date(2027, 6, 30), "f.jpg"))
        self.assertEqual(self.al.metas(), [m])
        m = self.al.guardar_meta(replace(m, titulo="Dormir bien", cumplida=HOY))
        self.assertEqual(self.al.metas(), [m])
        h = self.al.agregar_habito(Habito("Dormir", TODOS, None, HOY))
        for _ in range(2):                                                      # dos veces no duplica
            self.al.enlazar(m.id, "habito", h.id)
        self.al.enlazar(999, "habito", h.id)                                    # meta que no existe: nada
        self.assertEqual({k: v["habito"] for k, v in self.al.enlaces().items()}, {m.id: [h.id]})
        self.al.borrar_habito(h.id)
        self.assertFalse(any(v["habito"] for v in self.al.enlaces().values()))

    def test_borrar_meta_no_borra_lo_enlazado(self):
        m = self.al.guardar_meta(Meta("Dormir"))
        self.al.agregar("Repasar", AHORA + timedelta(days=300))
        id_ = self.al.pendientes()[0].id
        self.al.enlazar(m.id, "tarea", id_)
        self.assertIn(id_, self.al.tareas_enlazadas())
        self.al.borrar_meta(m.id)
        self.assertEqual((self.al.metas(), self.al.enlaces(), len(self.al.pendientes())), ([], {}, 1))


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestAsistenteV329(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        import interfaz.app as modulo
        self.tmp = tempfile.TemporaryDirectory()
        self.a = modulo.Asistente(self.app, ruta_bd=Path(self.tmp.name) / "t.db")
        self.dicho = []
        self.a.voz.habla.decir = lambda *x: self.dicho.append(x)
        self.a.notificador_windows.mensaje = lambda *_: None
        self.a.guardar_perfil(time(5, 30), time(23, 0))
        self.a.burbuja.ocultar()
        self.p, self.v = self.a.panel, self.a.panel.pantalla_vision
        self.hoy = self.a.panel.pantalla_hoy

    def tearDown(self):
        self.a.salir()
        self.a.almacen.con.close()
        self.tmp.cleanup()

    def metas(self, *titulos):
        for t in titulos:
            self.a.almacen.guardar_meta(Meta(t, inferir_area(t)))
        self.a.refrescar()
        return self.a.almacen.metas()

    def test_guia(self):
        from interfaz.vision import GUIA, LISTA
        self.a.vision.abrir()                                   # sin metas: abre las tres preguntas
        self.assertEqual(self.v.currentIndex(), GUIA)
        self.v._avanzar_guia()
        self.assertFalse(self.v.guia_error.isHidden())          # no deja pasar en blanco
        self.v.guia_metas.setPlainText("\n".join(f"Meta {i}" for i in range(MAXIMO_METAS + 1)))
        self.v._avanzar_guia()
        self.assertEqual(self.v._paso, 0)                       # ni más de 8
        self.v.guia_metas.setPlainText("Aprobar el ciclo\nDormir temprano")
        self.v._avanzar_guia()
        self.v._campos_guia[1][1].setText("Programo hasta tarde")
        self.v._avanzar_guia()
        self.v._paso_guia(1)                                    # ir atrás no borra lo escrito
        self.assertEqual(self.v._campos_guia[1][1].text(), "Programo hasta tarde")
        self.v._avanzar_guia()
        self.v._campos_guia[1][0].setText("si son las 22:30")
        self.v._campos_guia[1][1].setText("cierro la laptop")
        self.v._avanzar_guia()
        a, b = self.a.almacen.metas()
        self.assertEqual((a.area, b.area, b.obstaculo, b.plan),
                         ("estudios", "salud", "Programo hasta tarde", "Si son las 22:30, entonces cierro la laptop."))
        self.assertEqual(self.v.currentIndex(), LISTA)

    def test_editor(self):
        from interfaz.vision import DETALLE, EDITOR
        self.v.nueva()
        self.v._al_guardar()
        self.assertFalse(self.v.editor_error.isHidden())
        self.v.c_titulo.setText("conseguir prácticas")
        self.assertEqual(self.v.c_area.currentData(), "trabajo")          # propone el área mientras escribes
        self.a.refrescar()                                                # el refresco no toca lo que escribes
        self.assertEqual((self.v.currentIndex(), self.v.c_titulo.text()), (EDITOR, "conseguir prácticas"))
        self.v._al_guardar()
        m = self.a.almacen.metas()[0]
        self.assertEqual((m.titulo, m.area, m.fecha), ("Conseguir prácticas", "trabajo", None))
        self.assertEqual(self.v.currentIndex(), DETALLE)

    def test_enlazar_y_avance(self):
        m, _ = self.metas("Dormir antes de las 23:00", "Aprobar el ciclo")
        self.a.almacen.agregar("Repasar OpenGL", datetime.now() + timedelta(days=1))
        id_ = self.a.almacen.pendientes()[0].id
        self.a.refrescar()
        self.p.ver_vision(m.id)
        menu = self.v.menu_enlazar(self.v.fichas[0])
        next(x for x in menu.actions() if x.text() == "Repasar OpenGL").trigger()
        self.assertEqual((self.v.fichas[0].avance, self.v.fichas[0].paso), (0, "Repasar OpenGL"))
        self.assertIn("TAREA Repasar OpenGL", self.v.textos_enlaces[0])
        self.a.almacen.completar(id_)
        self.a.refrescar()
        self.assertEqual((self.v.fichas[0].avance, self.v.avanzaron), (100, 1))
        self.v.enlazar.emit(m.id, "tarea", id_, False)
        self.assertIsNone(self.v.fichas[0].avance)

    def test_fijar_rotar_y_hoy(self):
        self.a.refrescar()
        self.assertTrue(self.hoy.tarjeta_meta.isHidden())                 # sin metas, sin tarjeta
        a, b = self.metas("Dormir antes de las 23:00", "Aprobar el ciclo")
        self.assertFalse(self.hoy.tarjeta_meta.isHidden())
        gestor, hoy = self.a.vision, date.today()
        self.assertEqual(gestor.meta_del_dia().id, a.id)
        self.hoy.b_otra_meta.click()
        self.assertEqual(gestor.meta_del_dia().id, b.id)
        self.hoy.b_fijar_meta.click()
        self.assertEqual(gestor.fijada, b.id)
        self.assertTrue(self.hoy.b_otra_meta.isHidden())
        for d in range(4):
            self.assertEqual(gestor.meta_del_dia(hoy + timedelta(days=d)).id, b.id)
        self.hoy.b_fijar_meta.click()                                     # soltar: sigue hoy y mañana rota
        self.assertEqual(gestor.meta_del_dia().id, b.id)
        self.assertEqual(gestor.meta_del_dia(hoy + timedelta(days=1)).id, a.id)

    def test_cumplir_borrar_y_limite(self):
        ms = self.metas(*(f"Meta {i}" for i in range(MAXIMO_METAS)))
        self.a.vision.guardar(Meta("Una más"))
        self.assertIsNone(self.a.vision.nueva_por_texto("otra más"))
        self.assertEqual(len(self.a.almacen.metas()), MAXIMO_METAS)
        self.a.vision.fijar(ms[0].id, True)
        self.a.vision.cumplir(ms[0].id, True)
        self.assertEqual((self.a.almacen.metas()[0].cumplida, self.a.vision.fijada), (date.today(), None))
        self.assertIsNone(self.a.vision.nueva_por_texto("META 1"))        # repetida
        self.assertIsNotNone(self.a.vision.nueva_por_texto("otra más"))   # cumplir una dejó su lugar
        self.a.vision.cumplir(ms[0].id, False)                            # reabrirla pasaría de 8
        self.assertFalse(self.a.almacen.metas()[0].activa)
        self.p.ver_vision(ms[1].id)
        self.v.b_borrar.click()
        self.assertEqual(len(self.a.almacen.metas()), MAXIMO_METAS + 1)   # primero pregunta
        self.v.b_borrar.click()
        self.assertNotIn(ms[1].id, [m.id for m in self.a.almacen.metas()])

    def test_foto(self):
        m, = self.metas("Dormir")
        original = Path(self.tmp.name) / "f.png"
        imagen = QImage(3000, 1500, QImage.Format_RGB32)
        imagen.fill(QColor("#336699"))
        imagen.save(str(original))
        self.a.vision.poner_foto(m.id, str(original))
        guardada = self.a.vision.carpeta / self.a.almacen.metas()[0].imagen
        self.assertEqual(QImage(str(guardada)).width(), 1200)
        malo = Path(self.tmp.name) / "malo.jpg"
        malo.write_text("no soy una foto")
        self.a.vision.poner_foto(m.id, str(malo))                         # se queda la que había
        self.assertEqual(self.a.almacen.metas()[0].imagen, guardada.name)
        self.a.vision.poner_foto(m.id, None)
        self.assertFalse(guardada.exists())
        self.assertTrue(original.exists())                                # la tuya no se toca

    def test_comandos_y_saludo(self):
        self.a.ejecutar_comando(interpretar_comando("nueva meta: aprobar el ciclo"), False)
        m, = self.a.almacen.metas()
        self.assertEqual((m.titulo, m.area), ("Aprobar el ciclo", "estudios"))
        self.a.almacen.guardar_meta(replace(m, plan_si="me trabo", plan_entonces="pregunto al profe"))
        self.metas("Dormir")
        self.a.burbuja.ocultar()
        self.a.saludar(forzado=True)
        self.assertIn("Tu meta de hoy: Aprobar el ciclo", self.a.burbuja.titulo.text())
        self.a.ejecutar_comando(interpretar_comando("mi meta de hoy"), False)
        self.assertEqual(self.a.burbuja.extra.text(), "Si me trabo, entonces pregunto al profe.")
        self.a.avisos._al_pulsar_boton("otra_meta")
        self.assertEqual(self.a.burbuja.titulo.text(), "Dormir")

    def test_burbuja_no_corta_el_texto(self):
        """Al cambiar de mensaje con la burbuja a la vista se medía mal: saltaba de tamaño y podía tapar el detalle."""
        b, donde = self.a.burbuja, QRect(600, 400, 100, 100)
        botones = [("Entendido", "cerrar"), ("Otra meta", "otra_meta")]
        b.mostrar_mensaje("Hola", "Hoy no tienes nada agendado.\nTu meta de hoy: Aprobar todo el ciclo", botones, "#8fc0ff", 0, donde)
        self.app.processEvents()
        b.grab()                                                          # obliga a Qt a repartir el espacio ya
        b.mostrar_mensaje("Tu meta de hoy", "Dormir antes de las 23:00", botones, "#8fc0ff", 0, donde, dibujo="montana",
                          detalle="Si a las 22:30 sigo en la laptop, entonces guardo, la cierro y dejo el celular lejos de la cama.")
        medida = b.size()
        self.app.processEvents()
        b.grab()
        self.assertEqual(b.size(), medida)                                # la primera medida ya era la buena
        for e in (b.titulo, b.extra):
            self.assertGreaterEqual(e.height(), e.heightForWidth(e.width()))
        self.assertLess(b.extra.geometry().bottom(), b.fila_botones.geometry().top())


if __name__ == "__main__":
    unittest.main()
