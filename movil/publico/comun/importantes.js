/**
 * Fechas importantes (v3.29.2): lo mismo que nucleo/importantes.py de la laptop. tests/casos_interprete.json comprueba
 * que den igual. La fecha es un evento anual; aquí se le suma la persona, los años que cumple y tus ideas de regalo.
 */
import { crear, esValida, soloFecha } from "./fechas.js";
import { normalizar } from "./interprete.js";
import { isoDia } from "./horario.js";

export const CLASES = { cumple: "Cumpleaños", aniversario: "Aniversario", otra: "Otra fecha" };
export const DIAS_CERCA = 30;
const MAXIMO_IDEAS = 30, MAXIMO_PERSONAS = 60;

const PATRON = /(?:^|[^\p{L}])(cumplea[ñn]os|cumple|aniversario)(?!\p{L})(?:\s+(?:de|del|con)(?!\p{L}))?\s*(.*)$/iu;
const MIO = /^(?:mi|mis|la|el|nuestro|nuestra)\s+/i;
const mayuscula = (t) => t.slice(0, 1).toUpperCase() + t.slice(1);
const igual = (a, b) => normalizar(a) === normalizar(b);

export function claseDe(titulo) {
  const m = PATRON.exec(titulo);
  return !m ? "otra" : m[1].toLowerCase() === "aniversario" ? "aniversario" : "cumple";
}

export const limpiarPersona = (texto) =>
  mayuscula(texto.replace(/\s+/g, " ").replace(/^[ .,:;]+|[ .,:;]+$/g, "").replace(MIO, "").slice(0, 40));

export function personaDe(titulo) {
  const m = PATRON.exec(titulo);
  return m ? limpiarPersona(m[2]) : "";
}

export function tituloDe(clase, nombre) {
  const n = limpiarPersona(nombre);
  if (clase === "cumple") return `Cumpleaños de ${n}`;
  if (clase === "aniversario") return n ? `Aniversario con ${n}` : "Aniversario";
  return n;
}

/** El próximo día/mes (hoy cuenta); 29/2 cae el 28 si no es bisiesto. null si no existe (31/4). */
export function proximaFecha(dia, mes, hoy) {
  if (!(mes >= 1 && mes <= 12) || !(dia >= 1) || !esValida(2000, mes, dia)) return null;
  for (const anio of [hoy.getUTCFullYear(), hoy.getUTCFullYear() + 1]) {
    const f = crear(anio, mes, esValida(anio, mes, dia) ? dia : 28);
    if (f >= soloFecha(hoy)) return f;
  }
  return null;
}

const palabrasDe = (t) => normalizar(t).split(" ").filter(Boolean);

/** La persona con ese nombre exacto (sin mirar tildes ni «mi»). «Tía Carmen» no es «Tía Rosa». */
export function buscarPersona(nombre, personas) {
  const t = normalizar(limpiarPersona(nombre));
  return (t && personas.find((p) => normalizar(p.nombre) === t)) || null;
}

/** A quién te refieres: «rosa» -> «Tía Rosa» si es la única. Si no, el nombre tal como lo dijiste. */
export function resolverNombre(texto, nombres) {
  const dicho = limpiarPersona(texto), palabras = palabrasDe(dicho);
  const exacto = nombres.find((n) => igual(n, dicho));
  if (exacto) return exacto;
  const calzan = [...new Set(nombres)].filter((n) => palabras.length && palabras.every((w) => palabrasDe(n).includes(w)));
  return calzan.length === 1 ? calzan[0] : dicho;
}

/** Un cambio {nombre, op: idea|quitar|dada|anio, …} sobre las personas: devuelve la lista nueva (igual que Python). */
export function aplicarCambio(personas, c) {
  const nombre = limpiarPersona(c.nombre);
  const vieja = personas.find((p) => igual(p.nombre, nombre));
  const p = { nombre: vieja?.nombre ?? nombre, ideas: (vieja?.ideas ?? []).map((i) => ({ ...i })), anios: { ...(vieja?.anios ?? {}) } };
  const texto = (c.texto || "").replace(/\s+/g, " ").trim().slice(0, 120);
  if (c.op === "idea") {
    if (texto && p.ideas.length < MAXIMO_IDEAS && !p.ideas.some((i) => igual(i.texto, texto))) p.ideas.push({ texto: mayuscula(texto), dada: null });
  } else if (c.op === "quitar") p.ideas = p.ideas.filter((i) => !igual(i.texto, texto));
  else if (c.op === "dada") for (const i of p.ideas) { if (igual(i.texto, texto)) i.dada = c.anio ?? null; }
  else if (c.op === "anio") {
    delete p.anios[c.clase];
    if (c.anio) p.anios[c.clase] = c.anio;
  }
  if (!nombre || !(p.ideas.length || Object.keys(p.anios).length) || (!vieja && personas.length >= MAXIMO_PERSONAS)) {
    return personas.filter((x) => x !== vieja);
  }
  return vieja ? personas.map((x) => (x === vieja ? p : x)) : [...personas, p];
}

export const ideasPendientes = (persona) => (persona?.ideas ?? []).filter((i) => !i.dada).map((i) => i.texto);

export function cumpleNumero(clase, persona, fecha) {
  const anio = persona?.anios?.[clase], y = fecha.getUTCFullYear();
  return anio && y > anio ? y - anio : null;
}

export const describirNumero = (clase, n) => (n === null ? "" : clase === "cumple" ? `cumple ${n}` : `${n} año${n !== 1 ? "s" : ""}`);
export const describirDias = (dias) => (dias <= 0 ? "hoy" : dias === 1 ? "mañana" : `en ${dias} días`);

/** eventos: [[id, título, fecha de pared]] -> [{id, titulo, clase, persona, fecha, dias, numero, ideas}] por cercanía. */
export function listaFechas(eventos, personas, hoy) {
  const salida = eventos.map(([id, titulo, f]) => {
    const dia = soloFecha(f), clase = claseDe(titulo), nombre = personaDe(titulo), p = buscarPersona(nombre, personas);
    return { id, titulo, clase, persona: p?.nombre ?? nombre, fecha: isoDia(dia), dias: Math.round((dia - soloFecha(hoy)) / 86400000),
      numero: cumpleNumero(clase, p, dia), ideas: ideasPendientes(p).length };
  });
  const orden = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return salida.sort((a, b) => a.dias - b.dias || orden(normalizar(a.titulo), normalizar(b.titulo)));
}

/** Lo que se suma al aviso anticipado: cuántas ideas tienes, nunca cuáles (esa persona puede estar al lado). */
export function detalleAviso(titulo, personas, fecha, dias) {
  const clase = claseDe(titulo), nombre = personaDe(titulo);
  if (clase === "otra" || !nombre) return "";
  const p = buscarPersona(nombre, personas), n = ideasPendientes(p).length;
  const numero = describirNumero(clase, cumpleNumero(clase, p, fecha));
  const partes = numero ? [`${mayuscula(numero)}.`] : [];
  if (n) partes.push(`Tienes ${n} idea${n > 1 ? "s" : ""} de regalo anotada${n > 1 ? "s" : ""}.`);
  else if (dias > 1) partes.push("Todavía no anotaste ideas de regalo.");
  return partes.join(" ");
}

export function buscarFecha(texto, fechas) {
  const clase = claseDe(texto), palabras = palabrasDe(personaDe(texto));
  return fechas.find((f) => f.clase === clase && palabras.every((w) => palabrasDe(f.persona).includes(w))) ?? null;
}
