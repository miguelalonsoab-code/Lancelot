// El contexto en el celular (v3.19): lo de la laptop + lo hecho aquí, horas libres, plan y agenda del día.
import { test } from "node:test";
import assert from "node:assert/strict";
import { aTexto, desdeTexto } from "../publico/comun/fechas.js";
import { deIsoDia } from "../publico/comun/horario.js";
import { actividadesQueNombra, agendaDelDia, combinar, hechasEntre, horasLibres, marcasDelMes, planDelDia, tareasDelDia }
  from "../publico/contexto.js";

const f = desdeTexto;
const LAPTOP = {
  version: 1,
  perfil: { despertar: "06:00", dormir: "23:00", meta_estudio: 100, minutos_para_arrancar: 30 },
  horario: [{ dias: [0, 1, 2, 3, 4], inicio: "08:30", fin: "17:30", titulo: "Trabajo en Sanna", traslado: 45 }],
  excepciones: [{ desde: "2026-11-02", hasta: "2026-11-02", filtro: "traba", titulo: "No trabajo" }],
  actividades: [{ id: 1, nombre: "Gimnasio", minutos: 60, veces_semana: 3, momento: "tarde" },
                { id: 2, nombre: "Leer", minutos: 30, veces_semana: null, momento: "noche" }],
  hechas: { 1: ["2026-10-19", "2026-10-12"] }, estudio: { "2026-10-22": 40 }, evitar: {}, sugeridas: ["s-1"],
};
const TAREAS = [
  { id: "t-1", titulo: "Examen de redes", fecha: "2026-10-23 19:00", tipo: "evento", duracion: 120, repeticion: null },
  { id: "t-2", titulo: "Pagar la luz", fecha: "2026-10-22 09:00", tipo: "tarea", duracion: null, repeticion: null },
  { id: "t-3", titulo: "Regar plantas", fecha: "2026-10-20 07:00", tipo: "tarea", duracion: null, repeticion: "diaria" },
];

test("combinar: lo pendiente del celular se suma al contexto", () => {
  const ctx = combinar(LAPTOP, [
    { id: 1, tipo: "hecha", datos: { actividad_id: 1, dia: "2026-10-22" } },
    { id: 2, tipo: "excepcion", datos: { desde: "2026-10-23", hasta: "2026-10-23", filtro: "", titulo: "Feriado" } },
    { id: 3, tipo: "sugerida", datos: { tarea: "s-2", actividad_id: 1 } }]);
  assert.deepEqual(ctx.hechas["1"], ["2026-10-12", "2026-10-19", "2026-10-22"]);
  assert.deepEqual(ctx.excepciones.map((e) => e.titulo), ["Feriado", "No trabajo"]);
  assert.ok(ctx.excepciones[0].pendiente);
  assert.deepEqual([...ctx.sugeridas], ["s-1", "s-2"]);
  assert.deepEqual(hechasEntre(ctx, deIsoDia("2026-10-19"), deIsoDia("2026-10-22")), [{ 1: 2 }, new Set([1])]);
  assert.equal(combinar(null).conocido, false);
});

test("tareas del día, con repeticiones", () => {
  assert.deepEqual(tareasDelDia(TAREAS, deIsoDia("2026-10-22")).map((t) => [t.id, aTexto(t.ocurrencia)]),
    [["t-3", "2026-10-22 07:00"], ["t-2", "2026-10-22 09:00"]]);
  assert.deepEqual(tareasDelDia(TAREAS, deIsoDia("2026-10-19")), []);
});

test("horas libres: horario, excepción y tareas con duración", () => {
  const ctx = combinar(LAPTOP);
  const txt = (l) => l.map(([a, b]) => `${aTexto(a).slice(11)}-${aTexto(b).slice(11)}`);
  // v3.25: sin la rutina de la mañana (30 min) ni el descanso al llegar del trabajo (18:15–18:45: lo que queda
  // antes del examen de las 19:00 son 15 min, menos que el mínimo de 30)
  assert.deepEqual(txt(horasLibres(ctx, TAREAS, deIsoDia("2026-10-23"), null)), ["06:30-07:45", "21:00-23:00"]);
  assert.deepEqual(txt(horasLibres(ctx, TAREAS, deIsoDia("2026-11-02"), null)), ["06:30-23:00"]);   // no trabaja
});

test("plan del día: margen al despertar, estudio de hoy y lo ya agendado", () => {
  const ctx = combinar(LAPTOP);
  const p = planDelDia(ctx, TAREAS, deIsoDia("2026-10-22"), f("2026-10-22 05:00"));
  assert.equal(aTexto(p.sugerencias[0].inicio), "2026-10-22 06:30");                // 30 min después de despertar
  assert.ok(p.sugerencias.find((s) => s.nombre === "Estudiar").motivo.includes("1 h"));   // 100 - 40
  const agendado = [...TAREAS, { id: "x", titulo: "Gimnasio", fecha: "2026-10-22 18:15", tipo: "tarea", duracion: 60 }];
  assert.ok(!planDelDia(ctx, agendado, deIsoDia("2026-10-22"), f("2026-10-22 05:00")).sugerencias.some((s) => s.nombre === "Gimnasio"));
  assert.deepEqual(actividadesQueNombra(ctx, "ya fui al gimnasio").map((a) => a.nombre), ["Gimnasio"]);
});

test("agenda y marcas del calendario", () => {
  const ctx = combinar(LAPTOP);
  const agenda = agendaDelDia(ctx, TAREAS, deIsoDia("2026-10-23"), f("2026-10-22 10:00"));
  assert.deepEqual(agenda.map((i) => `${i.tipo} ${aTexto(i.inicio).slice(11)} ${i.titulo}`), [
    "pausa 06:00 Rutina de la mañana", "libre 06:30 Libre", "tarea 07:00 Regar plantas", "bloque 08:30 Trabajo en Sanna",
    "pausa 18:15 Descanso", "evento 19:00 Examen de redes", "libre 21:00 Libre"]);      // v3.25: rutina y descanso
  const libre = agendaDelDia(ctx, TAREAS, deIsoDia("2026-11-02"), f("2026-10-22 10:00"));
  assert.equal(libre[0].tipo, "excepcion");
  assert.ok(libre.find((i) => i.tipo === "bloque").liberado);
  const marcas = marcasDelMes(ctx, TAREAS, deIsoDia("2026-10-21"), deIsoDia("2026-11-02"));
  assert.deepEqual(marcas["2026-10-23"], { tareas: 1, eventos: 1, libre: false });
  assert.deepEqual(marcas["2026-11-02"], { tareas: 1, eventos: 0, libre: true });
});

test("v3.20: quitar días libres y agregar/quitar actividades desde el celular", () => {
  const ctx = combinar(LAPTOP, [
    { id: 1, tipo: "quitar_excepcion", datos: { desde: "2026-11-02", hasta: "2026-11-02", filtro: "traba" } },
    { id: 2, tipo: "actividad", datos: { nombre: "Yoga", minutos: 45, veces_semana: 2, momento: null } },
    { id: 3, tipo: "actividad", datos: { nombre: "gimnasio", minutos: 30, veces_semana: 1, momento: null } },   // ya existe
    { id: 4, tipo: "quitar_actividad", datos: { id: 2 } },
    { id: 5, tipo: "excepcion", datos: { desde: "2026-11-05", hasta: "2026-11-05", filtro: "", titulo: "Feriado" } },
    { id: 6, tipo: "quitar_excepcion", datos: { desde: "2026-11-05", hasta: "2026-11-05", filtro: "" } }]);
  assert.deepEqual(ctx.excepciones, []);
  assert.deepEqual(ctx.actividades.map((a) => [a.nombre, a.id, Boolean(a.pendiente)]), [["Gimnasio", 1, false], ["Yoga", null, true]]);
  // Una actividad nueva (sin id todavía) ya entra en las sugerencias
  const p = planDelDia(ctx, [], deIsoDia("2026-10-24"), f("2026-10-24 05:00"));
  assert.ok(p.sugerencias.some((s) => s.nombre === "Yoga"));
});

test("v3.21: horario fijo y perfil cambiados desde el celular", () => {
  const conIds = { ...LAPTOP, horario: LAPTOP.horario.map((b) => ({ ...b, id: 5 })) };
  const ctx = combinar(conIds, [
    { id: 1, tipo: "bloque", datos: { dias: [2], inicio: "19:30", fin: "22:40", titulo: "Computación Gráfica", traslado: 0 } },
    { id: 2, tipo: "quitar_bloque", datos: { id: 5 } },
    { id: 3, tipo: "perfil", datos: { dormir: "23:30", meta_estudio: 60 } }]);
  assert.deepEqual(ctx.horario.map((b) => [b.titulo, b.id, b.pendiente]), [["Computación Gráfica", null, true]]);
  assert.deepEqual([ctx.perfil.despertar, ctx.perfil.dormir, ctx.perfil.meta_estudio], ["06:00", "23:30", 60]);
  // Sin el trabajo, el miércoles queda libre hasta la clase
  const txt = (l) => l.map(([a, b]) => `${aTexto(a).slice(11)}-${aTexto(b).slice(11)}`);
  assert.deepEqual(txt(horasLibres(ctx, [], deIsoDia("2026-10-28"), null)), ["06:30-19:30", "22:40-23:30"]);   // v3.25: rutina
});

test("v3.22: la agenda trae la categoría de cada bloque (también con un contexto viejo, sin ella)", () => {
  const ctx = combinar({
    ...LAPTOP,
    horario: [{ id: 1, dias: [0], inicio: "08:30", fin: "17:30", titulo: "Trabajo en Sanna", traslado: 0, categoria: "trabajo" },
              { id: 2, dias: [0], inicio: "19:00", fin: "22:00", titulo: "Curso de Python", traslado: 0 },          // sin categoría: viene de la v3.21
              { id: 3, dias: [0], inicio: "22:00", fin: "23:00", titulo: "Trabajo extra", traslado: 0, categoria: "otro" }],
  });
  const bloques = agendaDelDia(ctx, [], deIsoDia("2026-10-26"), null).filter((i) => i.tipo === "bloque");
  assert.deepEqual(bloques.map((b) => [b.titulo, b.categoria]),
    [["Trabajo en Sanna", "trabajo"], ["Curso de Python", "clase"], ["Trabajo extra", "otro"]]);
});

test("v3.22: un bloque nuevo hecho en el celular conserva su categoría mientras espera a la laptop", () => {
  const ctx = combinar(LAPTOP, [{ id: 1, tipo: "bloque", datos: { dias: [2], inicio: "19:30", fin: "22:40", titulo: "Taller", traslado: 0, categoria: "clase" } }]);
  const nuevo = ctx.horario.find((b) => b.titulo === "Taller");
  assert.deepEqual([nuevo.categoria, nuevo.pendiente], ["clase", true]);
});

test("v3.23: la categoría cambiada en el celular se ve al instante (y solo en ese bloque)", () => {
  const conIds = { ...LAPTOP, horario: [
    { id: 5, dias: [0], inicio: "08:30", fin: "17:30", titulo: "Trabajo en Sanna", traslado: 0, categoria: "trabajo" },
    { id: 6, dias: [0], inicio: "19:00", fin: "22:00", titulo: "Inglés", traslado: 0, categoria: "otro" }] };
  const ctx = combinar(conIds, [{ id: 1, tipo: "categoria_bloque", datos: { id: 6, categoria: "clase" } }]);
  assert.deepEqual(ctx.horario.map((b) => [b.titulo, b.categoria, Boolean(b.categoriaPendiente)]),
    [["Trabajo en Sanna", "trabajo", false], ["Inglés", "clase", true]]);
  const [, ingles] = agendaDelDia(ctx, [], deIsoDia("2026-10-26"), null).filter((i) => i.tipo === "bloque");
  assert.equal(ingles.categoria, "clase");
});

test("v3.25: traslado de ida y vuelta y perfil (rutina, descansos) cambiados desde el celular", () => {
  const conIds = { ...LAPTOP, horario: LAPTOP.horario.map((b) => ({ ...b, id: 5, categoria: "trabajo" })) };
  const ctx = combinar(conIds, [
    { id: 1, tipo: "traslado_bloque", datos: { id: 5, ida: 45, vuelta: 65 } },
    { id: 2, tipo: "perfil", datos: { rutina: 45, descanso_trabajo: 20 } }]);
  const [b] = ctx.horario;
  assert.deepEqual([b.traslado, b.traslado_vuelta, b.trasladoPendiente], [45, 65, true]);
  assert.deepEqual([ctx.perfil.minutos_para_arrancar, ctx.perfil.descanso_trabajo], [45, 20]);
  const txt = (l) => l.map(([a, z]) => `${aTexto(a).slice(11)}-${aTexto(z).slice(11)}`);
  // 06:00 + 45 min de rutina; vuelve 17:30 + 65 = 18:35, descansa 20 min -> libre desde 18:55
  assert.deepEqual(txt(horasLibres(ctx, [], deIsoDia("2026-10-28"), null)), ["06:45-07:45", "18:55-23:00"]);
  const vuelta = combinar(conIds, [{ id: 1, tipo: "traslado_bloque", datos: { id: 5, vuelta: null } }]).horario[0];
  assert.deepEqual([vuelta.traslado, vuelta.traslado_vuelta], [45, null], "vuelta null = igual que la ida");
  const agenda = agendaDelDia(ctx, [], deIsoDia("2026-10-28"), null).find((i) => i.tipo === "bloque");
  assert.equal(agenda.detalle, "Traslado: 45 min antes y 1 h 5 min después");
});

test("v3.28: combinar suma los hábitos y las marcas del celular al instante", () => {
  const laptop = { habitos: [{ id: 1, nombre: "Lavarme los dientes", dias: [0, 1, 2, 3, 4, 5, 6], hora: "06:00", creado: "2026-12-01" },
                             { id: 2, nombre: "Desayunar", dias: [0, 1, 2, 3, 4], hora: null, creado: "2026-12-01" }],
                   marcas: { 1: ["2026-12-16"] } };
  const c = combinar(laptop, [
    { tipo: "marca_habito", datos: { id: 1, dia: "2026-12-17", hecho: true } },
    { tipo: "marca_habito", datos: { id: 1, dia: "2026-12-16", hecho: false } },     // desmarcar ayer
    { tipo: "marca_habito", datos: { id: 2, dia: "2026-12-17", hecho: true } },
    { tipo: "quitar_habito", datos: { id: 2 } },
    { tipo: "habito", datos: { nombre: "Leer", dias: [5, 6], hora: null } },
    { tipo: "habito", datos: { nombre: "lavarme los dientes", dias: [0], hora: null } },  // duplicado: no se suma
  ]);
  assert.deepEqual(c.habitos.map((h) => [h.nombre, h.id, Boolean(h.pendiente)]),
    [["Lavarme los dientes", 1, false], ["Leer", "n:leer", true]]);
  assert.deepEqual(c.marcas, { 1: ["2026-12-17"], 2: ["2026-12-17"] });
  assert.deepEqual(laptop.marcas, { 1: ["2026-12-16"] }, "no toca el contexto original");
  assert.deepEqual(combinar({}).habitos, []);
});

test("v3.29.1: un hábito recién creado aquí ya se puede marcar, editar y quitar", () => {
  const nuevo = { tipo: "habito", datos: { nombre: "Leer", dias: [0, 1, 2, 3, 4, 5, 6], hora: null, creado: "2026-12-17" } };
  const marca = { tipo: "marca_habito", datos: { habito: "leer", dia: "2026-12-17", hecho: true } };
  const editar = { tipo: "editar_habito", datos: { habito: "Leer", cambios: { nombre: "Leer 20 min", hora: "21:00" }, dia: "2026-12-17" } };
  const c = combinar({}, [nuevo, marca, editar]);
  assert.deepEqual(c.habitos.map((h) => [h.nombre, h.hora, h.pendiente]), [["Leer 20 min", "21:00", true]]);
  assert.deepEqual(c.marcas[c.habitos[0].id], ["2026-12-17"]);
  assert.deepEqual(combinar({}, [nuevo, { tipo: "quitar_habito", datos: { habito: "Leer" } }]).habitos, []);
  // la laptop ya le dio su id, pero la marca todavía espera: cae en el hábito correcto
  const laptop = { habitos: [{ id: 5, ...nuevo.datos }], marcas: {} };
  assert.deepEqual(combinar(laptop, [nuevo, marca]).marcas, { 5: ["2026-12-17"] });
  assert.deepEqual(combinar(laptop, [{ tipo: "marca_habito", datos: { habito: "No existe", dia: "2026-12-17" } }]).marcas, {});
  assert.equal(laptop.habitos[0].nombre, "Leer", "no toca el contexto original");
});
