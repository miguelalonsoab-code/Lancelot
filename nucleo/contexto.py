"""
El "contexto" que la laptop comparte con el celular (v3.19).

La laptop es la que guarda tu horario, tus días libres, tu perfil y tus actividades. Para que el celular
pueda calcular tus horas libres y sugerencias (con la misma lógica, portada a movil/publico/comun/),
la laptop sube una foto de todo eso en cada sincronización, solo cuando cambió:

    {
      "version": 1,
      "perfil":      {"despertar": "06:00", "dormir": "23:00", "meta_estudio": 100, "minutos_para_arrancar": 30,
                      "descanso_trabajo": 30, "descanso_clase": 15, "avisar_despertar": true, "nombre": "Miguel",  # v3.25
                      "avisar_huecos": true},
      "horario":     [{"id": 1, "dias": [0,1,2,3,4], "inicio": "08:30", "fin": "17:30", "titulo": "Trabajo", "traslado": 45,
                      "categoria": "trabajo"}],       # categoria: trabajo | clase | otro (v3.22)
      "excepciones": [{"desde": "2026-11-01", "hasta": "2026-11-01", "filtro": "traba", "titulo": "No trabajo"}],
      "actividades": [{"id": 1, "nombre": "Gimnasio", "minutos": 60, "veces_semana": 3, "momento": "tarde"}],
      "hechas":      {"1": ["2026-10-20"]},          # últimos 14 días
      "estudio":     {"2026-10-21": 40},              # minutos estudiados, últimos 7 días
      "evitar":      {"gimnasio": ["tarde"]},         # lo que rechazaste seguido
      "sugeridas":   ["uuid-de-tarea", …],            # tareas agendadas desde sugerencias (no "vencen")
      "hueco_avisado": "2026-10-21 18:15"             # el último hueco que la laptop ya te ofreció
    }

Lógica pura (sin SQLite ni Qt): convierte en ambos sentidos. Los tests y tests/generar_casos.py usan
también la vuelta (de_dict) para armar los mismos escenarios en Python y en JavaScript.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, time

from nucleo.habitos import Habito
from nucleo.horario import Bloque, Excepcion, inferir_categoria
from nucleo.perfil import Actividad

VERSION_CONTEXTO = 1


def bloque_a_dict(b: Bloque) -> dict:
    return {"id": b.id, "dias": list(b.dias), "inicio": f"{b.inicio:%H:%M}", "fin": f"{b.fin:%H:%M}",
            "titulo": b.titulo, "traslado": b.traslado, "categoria": b.categoria, "traslado_vuelta": b.traslado_vuelta}


def bloque_de_dict(d: dict) -> Bloque:
    # Un bloque que viene sin categoría (un contexto o una acción de antes de la v3.22) se clasifica por su título
    return Bloque(tuple(d["dias"]), time.fromisoformat(d["inicio"]), time.fromisoformat(d["fin"]), d["titulo"],
                  d.get("id"), d.get("traslado", 0), d.get("categoria") or inferir_categoria(d["titulo"]),
                  d.get("traslado_vuelta"))


def excepcion_a_dict(e: Excepcion) -> dict:
    return {"desde": e.desde.isoformat(), "hasta": e.hasta.isoformat(), "filtro": e.filtro, "titulo": e.titulo}


def excepcion_de_dict(d: dict) -> Excepcion:
    return Excepcion(date.fromisoformat(d["desde"]), date.fromisoformat(d["hasta"]), d.get("filtro", ""), d["titulo"])


def actividad_a_dict(a: Actividad) -> dict:
    return {"id": a.id, "nombre": a.nombre, "minutos": a.minutos, "veces_semana": a.veces_semana, "momento": a.momento}


def actividad_de_dict(d: dict) -> Actividad:
    return Actividad(d["nombre"], d["minutos"], d.get("veces_semana"), d.get("momento"), d.get("id"))


def habito_a_dict(h: Habito) -> dict:
    """v3.28: {"id": 1, "nombre": "Desayunar", "dias": [0..6], "hora": "06:15" | None, "creado": "2026-12-18"}"""
    d = {"id": h.id, "nombre": h.nombre, "dias": list(h.dias), "hora": f"{h.hora:%H:%M}" if h.hora else None,
         "creado": h.creado.isoformat()}
    if h.antes:                                         # v3.29.1: solo si los tiene (el contexto no crece de más)
        d["antes"] = [[hasta.isoformat(), list(dias)] for hasta, dias in h.antes]
    if h.en_libres:
        d["en_libres"] = True
    return d


def cambios_de_habito(d: dict) -> dict:
    """v3.29.1: los cambios que manda el celular, con los tipos de editado()."""
    cambios = {k: d[k] for k in ("nombre", "en_libres") if k in d}
    if "dias" in d:
        cambios["dias"] = tuple(d["dias"])
    if "hora" in d:
        cambios["hora"] = time.fromisoformat(d["hora"]) if d["hora"] else None
    return cambios


def habito_de_dict(d: dict) -> Habito:
    hora = d.get("hora")
    return Habito(d["nombre"], tuple(d.get("dias") or range(7)),
                  time.fromisoformat(hora) if hora else None,
                  date.fromisoformat(d["creado"]) if d.get("creado") else date.today(), d.get("id"),
                  tuple((date.fromisoformat(h), tuple(ds)) for h, ds in d.get("antes") or ()), bool(d.get("en_libres")))


def armar(perfil, minutos_para_arrancar: int, horario: list[Bloque], excepciones: list[Excepcion],
          hechas: dict[int, list[date]], estudio: dict[date, int], evitar: dict[str, set[str]],
          sugeridas: list[str], hueco_avisado: str | None = None, avisar_huecos: bool = True,
          avisar_despertar: bool = True, nombre: str = "", insistir: bool = True,
          avisar_revision: bool = True, revision_avisada: dict | None = None, habitos: list[Habito] = (),
          marcas: dict[int, list[date]] | None = None, habitos_avisados: list[str] = (),
          personas: list[dict] = (), citas: dict | None = None) -> dict:
    """
    hueco_avisado: inicio ('AAAA-MM-DD HH:MM') del último hueco libre que la laptop ya te ofreció en la burbuja:
    el servidor no repite ese aviso en el celular. avisar_huecos: SUGERENCIAS_EN_CELULAR de config.py.
    v3.26: insistir / avisar_revision = INSISTIR / REPASO_PENDIENTES de config.py; revision_avisada =
    {"dia": "2026-12-07", "claves": ["manana", "tarde"]}: los repasos que la laptop ya mostró hoy (el celular no los repite).
    v3.28: habitos y marcas (últimos 60 días, para la racha); habitos_avisados = ['<id>:<día>'] que la laptop ya
    recordó hoy (el celular no los repite).
    """
    return {
        "version": VERSION_CONTEXTO,
        "perfil": {"despertar": f"{perfil.despertar:%H:%M}", "dormir": f"{perfil.dormir:%H:%M}",
                   "meta_estudio": perfil.meta_estudio, "minutos_para_arrancar": minutos_para_arrancar,
                   # v3.25: la rutina de la mañana es minutos_para_arrancar; el descanso, por categoría
                   "descanso_trabajo": perfil.descanso_trabajo, "descanso_clase": perfil.descanso_clase,
                   "avisar_despertar": avisar_despertar, "nombre": nombre,
                   "insistir": insistir, "avisar_revision": avisar_revision,
                   "avisar_huecos": avisar_huecos},
        "horario": [bloque_a_dict(b) for b in horario],
        "excepciones": [excepcion_a_dict(e) for e in excepciones],
        "actividades": [actividad_a_dict(a) for a in perfil.actividades],
        "hechas": {str(i): sorted(d.isoformat() for d in dias) for i, dias in sorted(hechas.items())},
        "estudio": {d.isoformat(): m for d, m in sorted(estudio.items())},
        "evitar": {n: sorted(ms) for n, ms in sorted(evitar.items())},
        "sugeridas": sorted(sugeridas),
        "hueco_avisado": hueco_avisado,
        "revision_avisada": revision_avisada,
        "habitos": [habito_a_dict(h) for h in habitos],
        "marcas": {str(i): sorted(d.isoformat() for d in dias) for i, dias in sorted((marcas or {}).items()) if dias},
        "habitos_avisados": sorted(habitos_avisados),
        "personas": list(personas),                       # v3.29.2: años e ideas de regalo (nucleo/importantes.py)
        "citas": citas,                                   # v3.29.3: gustos, presupuesto y citas (nucleo/citas.py)
    }


def huella(contexto: dict) -> str:
    """Para subirlo solo si cambió."""
    return hashlib.sha256(json.dumps(contexto, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
