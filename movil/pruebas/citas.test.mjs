// v3.29.3: citas y sorpresas: lo mismo que nucleo/citas.py (tests/casos_citas.py), y lo que el servidor le cree a la IA
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { aplicarCitas, cuandoPreparar, describirPresupuesto, horasDeInicio, limpiarPrefs, momentos, motivo, planesDeBase, tareasDe, titulosDe, yaHicieron }
  from "../publico/comun/citas.js";
import { aTexto, desdeTexto } from "../publico/comun/fechas.js";
import { esPrivado, tituloVisible } from "../publico/comun/interprete.js";
import { leerPlanes, leerRato, mensajesCitas } from "../src/citas.js";

const { citas: c } = JSON.parse(readFileSync(new URL("../../tests/casos_interprete.json", import.meta.url), "utf8"));

test("citas: el contrato con la laptop", () => {
  for (const p of c.prefs) {
    assert.deepEqual(limpiarPrefs(p.entrada), p.resultado);
    assert.equal(describirPresupuesto(p.resultado), p.presupuesto);
  }
  assert.deepEqual(momentos(c.libres.map(([a, b]) => [desdeTexto(a), desdeTexto(b)])), c.momentos);
  assert.deepEqual(c.momentos.map(horasDeInicio), c.horas);
  for (const p of c.preparar) assert.equal(aTexto(cuandoPreparar(desdeTexto(p.inicio), desdeTexto(p.ahora))), p.resultado, JSON.stringify(p));
  for (const b of c.base) assert.deepEqual(planesDeBase(b.prefs, desdeTexto(b.inicio), desdeTexto(b.hasta)), b.resultado);
  for (const t of c.tareas) {
    assert.deepEqual(titulosDe(t.cita), t.titulos);
    assert.deepEqual(tareasDe(t.cita, desdeTexto(t.ahora)), t.resultado);
  }
  for (const m of c.motivos) assert.equal(motivo(c.fechas, m.con, m.dia), m.resultado, JSON.stringify(m));
  let estado = null;
  for (const e of c.estado) {
    estado = aplicarCitas(estado, e.cambio);
    assert.deepEqual(estado, e.resultado);
    assert.deepEqual(yaHicieron(estado), e.ya);
  }
  for (const p of c.privados) assert.deepEqual([esPrivado(p.titulo), tituloVisible(p.titulo)], [p.privado, p.visible]);
});

const rato = { desde: desdeTexto("2027-01-02 16:00"), hasta: desdeTexto("2027-01-02 22:30") };
const BUENA = `Claro, aquí van:

PLAN: Arte y atardecer
PASOS: 16:00 visitar un museo en Barranco | 18:30 caminar por el malecón
COSTO: S/ 120
ANTES: comprar las entradas | revisar el horario

**PLAN 2:** Cena distinta
**PASOS:** 19:00 cena en una cevichería | 23:30 bailar
**COSTO:** 1,200 soles
**ANTES:** nada

3. PLAN: Taller de cerámica
PASOS: 9:00 desayuno | 17:00 - taller para dos
COSTO: 200
ANTES: nada`;

test("citas: lee los planes de la IA y descarta los que no cumplen", () => {
  assert.deepEqual(leerPlanes(BUENA, { ...rato, maximo: 200 }), [
    { titulo: "Arte y atardecer", pasos: ["16:00 Visitar un museo en Barranco", "18:30 Caminar por el malecón"], costo: 120, antes: ["Comprar las entradas", "Revisar el horario"] },
    { titulo: "Taller de cerámica", pasos: ["17:00 Taller para dos"], costo: 200, antes: [] }]);      // el 2 se pasaba; las 9:00 no era en ese rato
  assert.deepEqual(leerPlanes(BUENA, { ...rato, maximo: null }).map((p) => p.costo), [120, 1200, 200]);
  for (const mala of ["", null, "NADA", "PLAN: x", "PLAN: x\nPASOS: a las 4 algo\nCOSTO: 20", "<think>PLAN: a\nPASOS: 16:00 b\nCOSTO: 1</think>"]) {
    assert.deepEqual(leerPlanes(mala, { ...rato, maximo: null }), [], String(mala));
  }
  assert.equal(leerPlanes("PLAN: A\nPASOS: 16:00 b\nCOSTO: 1\n".repeat(5), { ...rato, maximo: null }).length, 1, "sin repetidos");
});

test("citas: el pedido a la IA lleva el rato, el dinero y lo que ya hicieron, y no lleva el nombre", () => {
  const prefs = c.prefs[2].resultado;
  const [{ content }] = mensajesCitas({ prefs, ...rato, ya: ["Circuito del agua"], motivo: "aniversario" });
  for (const parte of ["sábado 2 de enero, de 16:00 a 22:30", "entre 80 y 200 soles", "Barranco", "Circuito del agua", "aniversario"]) assert.ok(content.includes(parte), parte);
  assert.ok(!content.includes(prefs.con));
  const [{ content: vacio }] = mensajesCitas({ prefs: limpiarPrefs(null), ...rato, ya: [], motivo: "" });
  assert.ok(!/Presupuesto|Ya hicieron|Motivo|undefined|null/.test(vacio));
});

test("citas: el rato tiene que ser de un mismo día y de 1 hora al menos", () => {
  assert.ok(leerRato({ desde: "2027-01-02 16:00", hasta: "2027-01-02 17:00" }));
  for (const d of [null, {}, { desde: "2027-01-02 16:00", hasta: "2027-01-03 17:00" }, { desde: "2027-01-02 16:00", hasta: "2027-01-02 16:30" },
    { desde: "2027-13-02 16:00", hasta: "2027-13-02 18:00" }, { desde: "hoy", hasta: "mañana" }]) assert.equal(leerRato(d), null);
});
