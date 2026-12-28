// v3.29.2: fechas importantes: lo mismo que nucleo/importantes.py (tests/casos_importantes.py)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deIsoDia, isoDia } from "../publico/comun/horario.js";
import { aplicarCambio, buscarFecha, buscarPersona, claseDe, describirDias, describirNumero, detalleAviso, listaFechas, personaDe,
  proximaFecha, resolverNombre, tituloDe }
  from "../publico/comun/importantes.js";

const { importantes: c } = JSON.parse(readFileSync(new URL("../../tests/casos_interprete.json", import.meta.url), "utf8"));

for (const x of c.titulos) test(`fecha · «${x.titulo}»`, () => assert.deepEqual([claseDe(x.titulo), personaDe(x.titulo)], [x.clase, x.persona]));
test("fecha · armar el título", () => { for (const x of c.armar) assert.equal(tituloDe(x.clase, x.nombre), x.titulo); });
for (const x of c.cambios) {
  test(`persona · ${JSON.stringify(x.cambio)}`, () => {
    const antes = JSON.stringify(c.personas);
    assert.deepEqual(aplicarCambio(c.personas, x.cambio), x.resultado);
    assert.equal(JSON.stringify(c.personas), antes, "no toca la lista original");
  });
}
test("persona · sin ideas ni años desaparece", () => assert.deepEqual(c.vaciar.cambios.reduce(aplicarCambio, c.personas), c.vaciar.resultado));
test("fechas · lista ordenada con años e ideas", () =>
  assert.deepEqual(listaFechas(c.eventos.map(([id, t, f]) => [id, t, deIsoDia(f)]), c.personas, deIsoDia(c.hoy)), c.fechas));
test("fechas · buscar persona y fecha", () => {
  for (const x of c.personas_buscar) assert.equal(buscarPersona(x.texto, c.personas)?.nombre ?? null, x.resultado, x.texto);
  for (const x of c.resolver) assert.equal(resolverNombre(x.texto, x.nombres), x.resultado, x.texto);
  for (const x of c.fechas_buscar) assert.equal(buscarFecha(x.texto, c.fechas)?.id ?? null, x.resultado, x.texto);
});
test("fechas · el aviso dice cuántas ideas, no cuáles", () => {
  for (const x of c.avisos) assert.equal(detalleAviso(x.titulo, c.personas, deIsoDia(x.fecha), x.dias), x.resultado, x.titulo);
});
test("fechas · la próxima vez que cae", () => {
  for (const x of c.proximas) { const f = proximaFecha(x.dia, x.mes, deIsoDia(x.hoy)); assert.equal(f && isoDia(f), x.resultado, `${x.dia}/${x.mes}`); }
});
test("fechas · textos", () => {
  for (const [clase, n, texto] of c.textos.numeros) assert.equal(describirNumero(clase, n), texto);
  for (const [n, texto] of c.textos.dias) assert.equal(describirDias(n), texto);
});
