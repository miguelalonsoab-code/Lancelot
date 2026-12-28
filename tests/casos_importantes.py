"""Casos compartidos de las fechas importantes (v3.29.2): nucleo/importantes.py y movil/publico/comun/importantes.js."""
from datetime import date

from nucleo.importantes import (aplicar_cambio, buscar_fecha, buscar_persona, clase_de, describir_dias, describir_numero,
                                detalle_aviso, lista_fechas, persona_de, proxima_fecha, resolver_nombre, titulo_de)

TITULOS = ["Cumpleaños de Lucía", "cumpleaños de mi mamá", "Cumple de Tía Rosa", "CUMPLEAÑOS PAPÁ", "Aniversario", "aniversario con Lucía",
           "Aniversario de nuestro primer viaje", "Declaración de renta", "Incumplo", "Cumpleaños", "Cumpleaños de  la abuela ."]
MAMA = {"nombre": "Mamá", "ideas": [{"texto": "Cartera", "dada": 2025}, {"texto": "Perfume", "dada": None}], "anios": {"cumple": 1970}}
LUCIA = {"nombre": "Lucía", "ideas": [], "anios": {"cumple": 2001, "aniversario": 2023}}
ROSA = {"nombre": "Tía Rosa", "ideas": [{"texto": "Té", "dada": None}, {"texto": "Libro", "dada": None}], "anios": {}}
TODAS = [MAMA, LUCIA, ROSA]
CAMBIOS = [
    {"nombre": "mamá", "op": "idea", "texto": "  una   bufanda "}, {"nombre": "Mama", "op": "idea", "texto": "PERFUME"},
    {"nombre": "mi papá", "op": "idea", "texto": "reloj"}, {"nombre": "Mamá", "op": "quitar", "texto": "perfume"},
    {"nombre": "Mamá", "op": "dada", "texto": "Perfume", "anio": 2026}, {"nombre": "Mamá", "op": "dada", "texto": "Cartera", "anio": None},
    {"nombre": "Lucía", "op": "anio", "clase": "aniversario", "anio": None}, {"nombre": "Sofía", "op": "anio", "clase": "cumple", "anio": 1999},
    {"nombre": "Sofía", "op": "quitar", "texto": "nada"}, {"nombre": " ", "op": "idea", "texto": "x"}, {"nombre": "Lucía", "op": "idea", "texto": ""}]
VACIAR = [{"nombre": "Tía Rosa", "op": "quitar", "texto": "Té"}, {"nombre": "Tía Rosa", "op": "quitar", "texto": "Libro"}]
EVENTOS = [("a", "Cumpleaños de Lucía", "2027-09-20"), ("b", "Cumpleaños de mi mamá", "2027-01-15"), ("c", "Aniversario con Lucía", "2027-01-15"),
           ("d", "Renovar el DNI", "2026-12-27"), ("e", "Cumple de Tía Rosa", "2026-12-28"), ("f", "Cumpleaños de Lucho", "2027-03-01")]
HOY = "2026-12-27"
BUSCAR = ["cumpleaños de mi mamá", "cumple de rosa", "aniversario", "aniversario con lucía", "cumpleaños de Pedro", "cumpleaños"]
AVISOS = [("Cumpleaños de mamá", "2027-01-15", 30), ("Cumpleaños de mamá", "2027-01-15", 1), ("Aniversario con Lucía", "2027-01-15", 7),
          ("Cumpleaños de Tía Rosa", "2027-01-15", 7), ("Cumpleaños de Lucho", "2027-01-15", 1), ("Aniversario", "2027-01-15", 7), ("Examen", "2027-01-15", 7)]


def calcular_importantes() -> dict:
    dia = date.fromisoformat
    fechas = lista_fechas([(i, t, dia(f)) for i, t, f in EVENTOS], TODAS, dia(HOY))
    vacia = TODAS
    for c in VACIAR:
        vacia = aplicar_cambio(vacia, c)
    return {
        "titulos": [{"titulo": t, "clase": clase_de(t), "persona": persona_de(t)} for t in TITULOS],
        "armar": [{"clase": c, "nombre": n, "titulo": titulo_de(c, n)} for c, n in
                  (("cumple", "mi mamá"), ("aniversario", ""), ("aniversario", "lucía"), ("otra", "Renovar el DNI"))],
        "personas": TODAS, "hoy": HOY, "eventos": EVENTOS, "fechas": fechas,
        "cambios": [{"cambio": c, "resultado": aplicar_cambio(TODAS, c)} for c in CAMBIOS],
        "vaciar": {"cambios": VACIAR, "resultado": vacia},
        "personas_buscar": [{"texto": t, "resultado": (buscar_persona(t, TODAS) or {}).get("nombre")}
                            for t in ("mi mamá", "MAMA", "rosa", "Tía Carmen", "mamá de Lucía", "", "Pedro")],
        "resolver": [{"texto": t, "nombres": n, "resultado": resolver_nombre(t, n)} for t, n in (
            ("rosa", ["Tía Rosa", "Mamá"]), ("mi mama", ["Tía Rosa", "Mamá", "Mamá de Lucía"]), ("tía", ["Tía Rosa", "Tía Carmen"]),
            ("tía Carmen", ["Tía Rosa"]), ("rosa", ["Tía Rosa", "Tía Rosa"]), ("pedro", []), (" ", ["Mamá"]))],
        "fechas_buscar": [{"texto": t, "resultado": (buscar_fecha(t, fechas) or {}).get("id")} for t in BUSCAR],
        "avisos": [{"titulo": t, "fecha": f, "dias": d, "resultado": detalle_aviso(t, TODAS, dia(f), d)} for t, f, d in AVISOS],
        "proximas": [{"dia": d, "mes": m, "hoy": h, "resultado": (f := proxima_fecha(d, m, dia(h))) and f.isoformat()} for d, m, h in (
            (5, 3, HOY), (27, 12, HOY), (26, 12, HOY), (29, 2, HOY), (29, 2, "2027-12-27"), (31, 4, HOY), (1, 13, HOY), (0, 5, HOY))],
        "textos": {"numeros": [[c, n, describir_numero(c, n)] for c, n in (("cumple", 26), ("aniversario", 1), ("aniversario", 4), ("cumple", None))],
                   "dias": [[n, describir_dias(n)] for n in (0, 1, 2, 30)]}}
