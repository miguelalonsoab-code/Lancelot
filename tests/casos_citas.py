"""Casos de citas y sorpresas (v3.29.3) para tests/casos_interprete.json: lo que sale de aquí lo repite comun/citas.js."""
from datetime import datetime

from nucleo.citas import (aplicar_citas, cita_de, cuando_preparar, describir_presupuesto, horas_de_inicio, limpiar_prefs, momentos, motivo,
                          planes_de_base, tareas_de, titulos_de, ya_hicieron)
from nucleo.interprete import es_privado, titulo_visible

PREFS = [None, {}, {"con": "  Lucía ", "gustos": "museos, Comer rico ; MUSEOS,\n caminar.", "zonas": ["Barranco", "San Isidro"], "ya": "Circuito del agua", "minimo": "80", "maximo": "S/ 200"},
         {"gustos": "", "minimo": 300, "maximo": 100}, {"maximo": 0, "minimo": ""}, {"minimo": 50, "gustos": "bailar, cine"}, {"maximo": "99999"}]
LIBRES = [("2027-01-02 07:30", "2027-01-02 23:00"), ("2027-01-03 18:10", "2027-01-03 23:59"), ("2027-01-04 19:31", "2027-01-04 23:00"),
          ("2027-01-05 11:07", "2027-01-05 14:15"), ("2027-01-06 11:16", "2027-01-06 14:15"), ("2027-01-07 14:00", "2027-01-07 18:30")]
PREPARAR = [("2027-01-10 16:00", "2027-01-02 10:00"), ("2027-01-04 16:00", "2027-01-02 10:07"), ("2027-01-04 16:00", "2027-01-02 21:30"),
            ("2027-01-02 16:00", "2027-01-02 15:30"), ("2027-01-02 11:00", "2027-01-01 23:50"), ("2027-01-05 19:00", "2027-01-02 19:00"),
            ("2027-01-02 11:00", "2027-01-02 05:10")]
PLAN = {"titulo": "Museo y café", "pasos": ["16:00 Museo", "18:30 Café"], "costo": 90, "antes": ["Comprar entradas"]}
FECHAS = [{"clase": "cumple", "persona": "Lucía", "fecha": "2027-01-10"}, {"clase": "aniversario", "persona": "", "fecha": "2027-02-14"},
          {"clase": "cumple", "persona": "Mamá", "fecha": "2027-03-01"}, {"clase": "otra", "persona": "", "fecha": "2027-04-01"}]


def calcular_citas() -> dict:
    f = lambda t: datetime.strptime(t, "%Y-%m-%d %H:%M")   # noqa: E731
    ratos = momentos([(f(a), f(b)) for a, b in LIBRES])
    citas = [cita_de(PLAN, "2027-01-09", True), cita_de({**PLAN, "titulo": "Picnic", "antes": []}, "2027-01-02", False)]
    estado, pasos = None, []
    for c in ({"op": "prefs", "prefs": PREFS[2]}, {"op": "agregar", "cita": citas[0]}, {"op": "agregar", "cita": citas[1]},
              {"op": "agregar", "cita": {**citas[1], "titulo": "Cine"}}, {"op": "quitar", "inicio": citas[0]["inicio"]}, {"op": "quitar", "inicio": "x"}):
        estado = aplicar_citas(estado, c)
        pasos.append({"cambio": c, "resultado": estado, "ya": ya_hicieron(estado)})
    limpias = [limpiar_prefs(p) for p in PREFS]
    return {
        "prefs": [{"entrada": p, "resultado": r, "presupuesto": describir_presupuesto(r)} for p, r in zip(PREFS, limpias, strict=True)],
        "libres": LIBRES, "momentos": ratos, "horas": [horas_de_inicio(m) for m in ratos],
        "preparar": [{"inicio": i, "ahora": a, "resultado": cuando_preparar(f(i), f(a)).strftime("%Y-%m-%d %H:%M")} for i, a in PREPARAR],
        "base": [{"prefs": p, "inicio": i, "hasta": h, "resultado": planes_de_base(p, f(i), f(h))} for p in limpias
                 for i, h in (("2027-01-02 16:00", "2027-01-02 22:30"), ("2027-01-02 17:00", "2027-01-02 19:00"))],
        "tareas": [{"cita": c, "ahora": "2027-01-01 10:00", "titulos": titulos_de(c), "resultado": tareas_de(c, f("2027-01-01 10:00"))} for c in citas],
        "motivos": [{"con": c, "dia": d, "resultado": motivo(FECHAS, c, d)} for c, d in (
            ("Lucía", "2027-01-08"), ("lucia", "2027-01-13"), ("Lucía", "2027-01-14"), ("Lucía", "2027-02-15"), ("", "2027-02-14"), ("Lucía", "2027-03-01"), ("Lucía", "2027-04-01"))],
        "fechas": FECHAS, "estado": pasos,
        "privados": [{"titulo": t, "privado": es_privado(t), "visible": titulo_visible(t)} for t in ("🔒 Comprar flores", "Comprar flores", "Abrir el 🔒 candado", "")]}
