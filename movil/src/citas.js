/**
 * v3.29.3: los planes para una cita. La IA propone y este archivo revisa: cada plan tiene que venir con sus partes,
 * caber en el rato libre y no pasarse del presupuesto; lo que no cumple se descarta. Si no queda nada, la laptop y el
 * celular ponen sus planes de base (comun/citas.js). Parte pura, sin red.
 *
 * El nombre de la persona nunca se le manda a la IA: no lo necesita.
 */
import { DIAS, MESES, desdeTexto, hhmm, diaSemana } from "../publico/comun/fechas.js";
import { normalizar } from "../publico/comun/interprete.js";

export const CUANTOS = 3;
const limpio = (t, n) => t.replace(/[*_#`"«»]/g, "").replace(/\s+/g, " ").trim().replace(/\.$/, "").slice(0, n);

/** {gustos, zonas, minimo, maximo}, el rato (fechas de pared) y lo que ya hicieron -> los mensajes para el modelo. */
export function mensajesCitas({ prefs, desde, hasta, ya, motivo }) {
  const dinero = prefs.maximo !== null ? `Presupuesto total para los dos: ${prefs.minimo !== null ? `entre ${prefs.minimo} y ` : "hasta "}${prefs.maximo} soles. Nunca te pases.` : "";
  const sistema = [
    "Eres quien organiza citas para una pareja en Lima, Perú. Propones planes concretos, variados y realistas.",
    `La cita es el ${DIAS[diaSemana(desde)].toLowerCase()} ${desde.getUTCDate()} de ${MESES[desde.getUTCMonth()]}, de ${hhmm(desde)} a ${hhmm(hasta)} como máximo.`,
    prefs.gustos.length ? `Les gusta: ${prefs.gustos.join(", ")}.` : "",
    prefs.zonas.length ? `Se mueven por: ${prefs.zonas.join(", ")}.` : "",
    dinero,
    ya.length ? `Ya hicieron esto, no lo repitas: ${ya.join(", ")}.` : "",
    motivo ? `Motivo especial: ${motivo}.` : "",
    "",
    `Responde con ${CUANTOS} planes distintos entre sí, cada uno EXACTAMENTE con estas cuatro líneas y nada más:`,
    "PLAN: nombre corto del plan",
    "PASOS: 16:00 qué hacen primero | 18:30 qué hacen después",
    "COSTO: 180",
    "ANTES: qué hay que reservar o comprar | otra cosa",
    "",
    "Reglas:",
    "- De 2 a 4 pasos, cada uno con su hora dentro del horario. Cuenta el tiempo de ir de un lugar a otro.",
    "- COSTO es un solo número en soles: el total aproximado para los dos.",
    "- ANTES tiene como máximo 2 cosas y empieza con un verbo. Si no hace falta nada, escribe ANTES: nada",
    "- Puedes nombrar parques, malecones y museos muy conocidos. No nombres restaurantes ni locales: no sabes si siguen " +
      "abiertos. Di el tipo de lugar y la zona («una cevichería en Surco»).",
    "- No menciones precios ni horarios de lugares como si los supieras.",
  ].filter((l, i, todas) => l || todas[i - 1]).join("\n");
  return [{ role: "system", content: sistema }, { role: "user", content: `Propón los ${CUANTOS} planes.` }];
}

/** El texto de la IA -> [{titulo, pasos: ["16:00 …"], costo, antes: []}], solo los que cumplen todo. */
export function leerPlanes(texto, { desde, hasta, maximo }) {
  const sinPensar = String(texto ?? "").replace(/<think>[\s\S]*?(?:<\/think>|$)/gi, "");
  const planes = [];
  for (const bloque of sinPensar.split(/^[\s*#\d.)-]*PLAN(?:\s*\d+)?\s*\**\s*:/im).slice(1)) {
    const parte = (nombre) => new RegExp(`^[\\s*-]*${nombre}\\s*\\**\\s*:(.*)$`, "im").exec(bloque)?.[1] ?? "";
    const titulo = limpio(bloque.split("\n")[0], 60);
    const pasos = parte("PASOS").split("|").map((p) => {
      const m = /^\W*(\d{1,2})[:.h](\d{2})\s*[-–:]?\s*(.+)$/.exec(p.trim());
      const texto_ = m && limpio(m[3], 140), hora = m && `${m[1].padStart(2, "0")}:${m[2]}`;
      return texto_ && hora >= hhmm(desde) && hora < hhmm(hasta) ? `${hora} ${texto_.charAt(0).toUpperCase()}${texto_.slice(1)}` : null;
    }).filter(Boolean).slice(0, 5).sort();
    const costo = Number(/\d+/.exec(parte("COSTO").replace(/(\d)[.,](?=\d{3}\b)/g, "$1"))?.[0] ?? NaN);
    const antes = parte("ANTES").split("|").map((a) => limpio(a, 100)).filter((a) => a.length > 3 && !/^(?:nada|ninguna?|no hace falta)\b/i.test(a))
      .map((a) => a.charAt(0).toUpperCase() + a.slice(1)).slice(0, 2);
    if (!titulo || !pasos.length || !Number.isFinite(costo) || (maximo !== null && costo > maximo)) continue;
    if (planes.some((p) => normalizar(p.titulo) === normalizar(titulo))) continue;
    planes.push({ titulo, pasos, costo, antes });
  }
  return planes.slice(0, CUANTOS);
}

/** Valida lo que manda la app: {desde, hasta} de un mismo día, con 1 hora al menos. null si no sirve. */
export function leerRato(d) {
  const f = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/;
  if (!f.test(d?.desde) || !f.test(d?.hasta) || d.desde.slice(0, 10) !== d.hasta.slice(0, 10)) return null;
  const desde = desdeTexto(d.desde), hasta = desdeTexto(d.hasta);
  return desde && hasta && hasta - desde >= 3600000 ? { desde, hasta } : null;
}
