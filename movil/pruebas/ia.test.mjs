// v3.28.2: la IA de respaldo. Lo que se prueba sin red: los mensajes, la limpieza de la respuesta, y que cada
// ejemplo que se le enseña a la IA lo entienda de verdad el intérprete del celular.
import { test } from "node:test";
import assert from "node:assert/strict";
import { FORMAS_COMANDO, FORMAS_TAREA, MODELOS_IA, limpiarRespuesta, mensajesIa, preguntarIa, respuestaFalsa, textoDe } from "../src/ia.js";
import { interpretarComando, parecePregunta } from "../publico/comun/comandos.js";
import { interpretar } from "../publico/comun/interprete.js";

const AHORA = new Date(Date.UTC(2026, 11, 19, 12, 10));      // sábado 19/12/2026 12:10 (hora local guardada en UTC)

test("los mensajes llevan la fecha de hoy y ejemplos con fechas calculadas", () => {
  const m = mensajesIa("llamar al banco a fin de mes", AHORA);
  assert.equal(m[0].role, "system");
  assert.match(m[0].content, /Hoy es sábado 19 de diciembre de 2026 y son las 12:10\./);
  assert.match(m[0].content, /Fin de mes es el 31 de diciembre\. El próximo sábado es el 26 de diciembre\. El próximo viernes es el 25 de diciembre\./);
  assert.equal(m.at(-1).content, "llamar al banco a fin de mes");
  assert.deepEqual(m.slice(1, 3).map((x) => x.content),
    ["recuérdame pagar el cable a fin de mes", "pagar el cable el 31 de diciembre a las 9"]);
  const febrero = mensajesIa("x", new Date(Date.UTC(2028, 1, 10, 8, 0)));
  assert.match(febrero[0].content, /Fin de mes es el 29 de febrero/);           // año bisiesto
});

test("cada ejemplo que ve la IA lo entiende el intérprete", () => {
  for (const f of FORMAS_COMANDO) assert.ok(interpretarComando(f), `comando: ${f}`);
  for (const f of FORMAS_TAREA) {
    const r = interpretar(f, new Date(2026, 11, 19, 12, 10));
    assert.ok(r.fecha && r.titulo && !interpretarComando(f), `tarea: ${f}`);
  }
  for (const m of mensajesIa("x", AHORA).filter((x) => x.role === "assistant" && x.content !== "NADA")) {
    const r = interpretar(m.content, new Date(2026, 11, 19, 12, 10));
    assert.ok(interpretarComando(m.content) || r.fecha, `ejemplo: ${m.content}`);
  }
});

test("limpiarRespuesta deja solo la frase", () => {
  const casos = [
    ["pagar el cable el 31 de diciembre a las 9", "pagar el cable el 31 de diciembre a las 9"],
    ["<think>\nhmm\n</think>\n\n«modo estudio 50».", "modo estudio 50"],
    ["Frase: \"mis hábitos\"", "mis hábitos"],
    ["- ¿Qué tengo para hoy?\nexplicación que sobra", "¿Qué tengo para hoy?"],
    ["NADA", null], ["Nada.", null], ["", null], [null, null], ["<think>sin cerrar", null],
    ["x".repeat(201), null],
  ];
  for (const [entrada, salida] of casos) assert.equal(limpiarRespuesta(entrada), salida, String(entrada).slice(0, 30));
});

test("textoDe acepta las distintas formas de respuesta de Workers AI", () => {
  assert.equal(textoDe({ response: "a" }), "a");
  assert.equal(textoDe({ choices: [{ message: { content: "b" } }] }), "b");
  assert.equal(textoDe({ choices: [{ text: "c" }] }), "c");
  assert.equal(textoDe("d"), "d");
  assert.equal(textoDe({}), "");
  assert.equal(respuestaFalsa('{"hola":"mis hábitos"}', "hola"), "mis hábitos");
  assert.equal(respuestaFalsa("no es json", "hola"), "NADA");
});

test("parecePregunta", () => {
  for (const f of ["qué tengo mañana", "¿tengo algo el jueves", "cuándo es el examen?", "Cuántas tareas me quedan",
    "tengo algo hoy", "hay algo pendiente"]) assert.ok(parecePregunta(f), f);
  for (const f of ["pagar la luz mañana", "queso para la cena", "comprar pan a las 5", "llamar a quique"]) {
    assert.ok(!parecePregunta(f), f);
  }
});

test("si retiran un modelo, responde el siguiente", async () => {
  const pedidos = [];
  const con = (respuestas) => async (modelo, pedido) => {
    pedidos.push(modelo);
    assert.equal(pedido.chat_template_kwargs.enable_thinking, false);
    const r = respuestas[modelo];
    if (r === undefined) throw new Error(`5028: ${modelo} was deprecated`);
    return { choices: [{ message: { content: r } }] };
  };
  const [primero, segundo] = MODELOS_IA;
  assert.equal(await preguntarIa(con({ [primero]: "mis hábitos" }), []), "mis hábitos");
  assert.deepEqual(pedidos.splice(0), [primero]);                                  // si el primero va, no gasta otro
  assert.equal(await preguntarIa(con({ [segundo]: "mis hábitos" }), []), "mis hábitos");
  assert.equal(await preguntarIa(con({ [primero]: " ", [segundo]: "NADA" }), []), "NADA");
  pedidos.length = 0;
  assert.equal(await preguntarIa(con({ [primero]: "ok" }), [], "@cf/otro"), "ok");  // MODELO_IA primero, y de respaldo la lista
  assert.deepEqual(pedidos, ["@cf/otro", primero]);
  await assert.rejects(preguntarIa(con({}), []), /5028/);
  assert.ok(!MODELOS_IA.includes("@cf/qwen/qwen3-30b-a3b-fp8"));                   // retirado el 20/11/2026
});
