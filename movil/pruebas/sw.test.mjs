// App 1.18 y 1.19: la app abre desde la copia guardada, aunque la red no responda nunca
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const PUBLICO = new URL("../publico/", import.meta.url);
const leer = (ruta) => readFileSync(new URL("." + ruta, PUBLICO), "utf8");

function cargarSw(fetch) {
  const oyentes = {}, guardado = new Map();
  const cache = { match: async (q) => guardado.get(new URL(q.url ?? q, "https://l.test").pathname), put: async () => {}, addAll: async (l) => l.forEach((a) => guardado.set(a, `copia ${a}`)) };
  const mundo = { self: { addEventListener: (t, f) => { oyentes[t] = f; }, skipWaiting() {} }, caches: { open: async () => cache },
    location: { origin: "https://l.test" }, URL, Response: { error: () => "error" }, fetch };
  const archivos = runInNewContext(leer("/sw.js") + "\n;ARCHIVOS", mundo);
  const pedir = (ruta, mode = "cors") => { let r; oyentes.fetch({ request: { method: "GET", url: "https://l.test" + ruta, mode }, respondWith: (x) => { r = x; }, waitUntil() {} }); return r; };
  return { archivos: [...archivos], pedir, instalar: () => new Promise((ok) => oyentes.install({ waitUntil: (p) => ok(p) })) };
}

test("sw: la copia guardada trae todos los archivos que la app importa", () => {
  const { archivos } = cargarSw();
  const vistos = new Set(), cola = ["/app.js"];
  while (cola.length) {
    const ruta = cola.pop();
    if (vistos.has(ruta)) continue;
    vistos.add(ruta);
    for (const [, otra] of leer(ruta).matchAll(/from\s+"(\.[^"]+)"/g)) cola.push(new URL(otra, "https://l.test" + ruta).pathname);
  }
  assert.ok(vistos.size > 10);
  assert.deepEqual([...vistos].filter((r) => !archivos.includes(r)), []);
  assert.ok(!archivos.some((a) => a.endsWith(".html")), "Cloudflare redirige los .html, y una página redirigida no abre");
  for (const a of archivos) assert.ok(a === "/" || existsSync(new URL("." + a, PUBLICO)), `existe ${a}`);    // si falta uno, no se instala
});

test("sw: abre con una red que nunca responde, y no cambia un .js por la página", async () => {
  const sw = cargarSw(() => new Promise(() => {}));
  await sw.instalar();
  assert.equal(await sw.pedir("/?nueva", "navigate"), "copia /");
  assert.equal(await sw.pedir("/app.js"), "copia /app.js");
  assert.equal(sw.pedir("/api/tareas"), undefined, "la API va en vivo");
  const sinRed = cargarSw(async () => { throw new Error("sin red"); });
  assert.equal(await sinRed.pedir("/comun/otro.js"), "error");
});
