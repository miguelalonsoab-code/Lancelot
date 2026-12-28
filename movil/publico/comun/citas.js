/**
 * Citas y sorpresas (v3.29.3): lo mismo que nucleo/citas.py de la laptop (contrato: tests/casos_citas.py).
 * Cuándo pueden salir y qué se anota al elegir un plan. Los planes los propone la IA (movil/src/citas.js).
 */
import { aTexto, conHora, desdeTexto, hhmm, soloFecha, sumarDias, sumarMinutos } from "./fechas.js";
import { MARCA_PRIVADA, normalizar } from "./interprete.js";

const MINIMO = 180, COLA = 90, MAXIMO_MOMENTOS = 8, MAXIMO_LISTA = 20;
const minutosEntre = (a, b) => Math.floor((b - a) / 60000);
const alCuarto = (f) => sumarMinutos(f, (15 - (f.getUTCMinutes() % 15)) % 15);

function lista(valor) {
  const partes = typeof valor === "string" ? valor.split(/[,;\n]/) : Array.isArray(valor) ? valor.map(String) : [];
  const vistas = new Set(), salida = [];
  for (const x of partes) {
    const p = x.replace(/\s+/g, " ").replace(/^[ .]+|[ .]+$/g, "").slice(0, 40);
    if (p && !vistas.has(normalizar(p))) { vistas.add(normalizar(p)); salida.push(p); }
  }
  return salida.slice(0, 12);
}

function soles(valor) {
  const m = valor === null || valor === undefined ? null : /\d+/.exec(String(valor));
  return m ? Math.min(Number(m[0]), 5000) : null;
}

export function limpiarPrefs(d) {
  d = d && typeof d === "object" ? d : {};
  let minimo = soles(d.minimo), maximo = soles(d.maximo);
  if (minimo !== null && maximo !== null && minimo > maximo) [minimo, maximo] = [maximo, minimo];
  return { con: String(d.con || "").replace(/\s+/g, " ").trim().slice(0, 40), gustos: lista(d.gustos), zonas: lista(d.zonas), ya: lista(d.ya), minimo, maximo };
}

export function describirPresupuesto({ minimo: a, maximo: b }) {
  return a !== null && b !== null ? `S/ ${a}–${b}` : b !== null ? `hasta S/ ${b}` : a !== null ? `desde S/ ${a}` : "";
}

/** De tus horas libres [[inicio, fin]], los ratos en que cabe una cita: [{desde, hasta, inicio}] */
export function momentos(libres) {
  const salida = [];
  for (const [ini, fin] of libres) {
    const dia = soloFecha(ini);
    const a = alCuarto(new Date(Math.max(ini, conHora(dia, 11, 0)))), b = new Date(Math.min(fin, conHora(dia, 22, 30)));
    if (minutosEntre(a, b) < MINIMO) continue;
    const tarde = conHora(dia, 16, 0);
    const inicio = a <= tarde && minutosEntre(tarde, b) >= MINIMO ? tarde : a;
    salida.push({ desde: aTexto(a), hasta: aTexto(b), inicio: aTexto(inicio) });
  }
  return salida.slice(0, MAXIMO_MOMENTOS);
}

export function cuandoPreparar(inicio, ahora) {
  let f = conHora(sumarDias(soloFecha(inicio), -3), 19, 0);
  if (f <= ahora) {
    f = alCuarto(sumarMinutos(ahora, 60));
    const h = f.getUTCHours();
    if (h >= 22 || h < 7) f = conHora(sumarDias(soloFecha(f), h >= 22 ? 1 : 0), 9, 0);
  }
  return f < inicio ? f : new Date(Math.max(sumarMinutos(ahora, 5), sumarMinutos(inicio, -60)));
}

/** Las horas a las que puede empezar en ese rato, dejando 3 horas: ["11:15", "12:00", … "19:00"] */
export function horasDeInicio(momento) {
  const a = desdeTexto(momento.desde), b = desdeTexto(momento.hasta), salida = [hhmm(a)];
  for (let f = conHora(a, a.getUTCHours() + 1, 0); minutosEntre(f, b) >= MINIMO; f = sumarMinutos(f, 60)) salida.push(hhmm(f));
  return salida;
}

/** "cumpleaños" o "aniversario" si cae a 3 días o menos de la cita (fechas: listaFechas()). */
export function motivo(fechas, con, dia) {
  for (const f of fechas) {
    const suya = normalizar(f.persona || "") === normalizar(con);
    const cerca = Math.abs(minutosEntre(desdeTexto(`${dia} 00:00`), desdeTexto(`${f.fecha} 00:00`))) <= 3 * 1440;
    if (cerca && con && ["cumple", "aniversario"].includes(f.clase) && (suya || (f.clase === "aniversario" && !f.persona))) {
      return f.clase === "cumple" ? "cumpleaños" : "aniversario";
    }
  }
  return "";
}

const BASE = [      // [gustos que calzan, título, [[minutos desde el inicio, qué]], qué % del presupuesto, antes]
  [/muse|arte|histori|cultur/, "Museo y café", [[0, "Un museo o galería en {zona}"], [120, "Café y postre cerca"]], 20, ["Revisar el horario del museo"]],
  [/restaurant|comer|comida|cena|cevich/, "Cena en un lugar nuevo", [[0, "Caminata corta por {zona}"], [90, "Cena en un restaurante que no conozcan"]], 80, ["Reservar mesa"]],
  [/activid|taller|juego|deporte|bail/, "Algo para hacer juntos", [[0, "Un taller para dos (cerámica, cocina o pintura) o una sala de escape"], [150, "Algo rico para comer cerca"]], 90, ["Reservar el taller"]],
  [/parque|pase|camin|naturale|playa|malec/, "Paseo y picnic", [[0, "Picnic en un parque de {zona}"], [120, "Un helado y una caminata"]], 10, ["Comprar cosas para el picnic"]],
  [/cine|peli|teatro|music|concierto/, "Función y cena", [[0, "Cine o teatro en {zona}"], [150, "Cena corta para conversar de la función"]], 50, ["Comprar las entradas"]],
];

/** Tres planes sin IA (sin internet, o si no respondió): primero los que calzan con sus gustos. */
export function planesDeBase(prefs, inicio, hasta) {
  const gustos = normalizar(prefs.gustos.join(" ")), zonas = prefs.zonas.length ? prefs.zonas : ["su zona"];
  const a = prefs.minimo || 0, b = prefs.maximo ?? Math.max(a, 200);
  return [...BASE.filter(([re]) => re.test(gustos)), ...BASE.filter(([re]) => !re.test(gustos))].slice(0, 3)
    .map(([, titulo, pasos, parte, antes], i) => ({ titulo, costo: Math.min(b, Math.floor((a * 100 + (b - a) * parte + 500) / 1000) * 10), antes: [...antes],
      pasos: pasos.map(([m, que]) => [sumarMinutos(inicio, m), que]).filter(([f]) => f < hasta)
        .map(([f, que]) => `${hhmm(f)} ${que.replace("{zona}", zonas[i % zonas.length])}`) }));
}

/** Los títulos de lo que se anotó con esa cita: primero el evento y después los preparativos. */
export function titulosDe(cita) {
  const marca = cita.sorpresa ? MARCA_PRIVADA : "", [, mes, dia] = cita.inicio.slice(0, 10).split("-");
  return [`${marca}Cita: ${cita.titulo}`, ...(cita.antes || []).map((t) => `${marca}${t} (cita del ${dia}/${mes})`)];
}

/** Lo que se guarda al elegir un plan: empieza a la hora de su primer paso. */
export const citaDe = (plan, dia, sorpresa) => ({ titulo: plan.titulo, inicio: `${dia} ${plan.pasos[0].slice(0, 5)}`, pasos: plan.pasos,
  costo: plan.costo, antes: plan.antes, sorpresa: Boolean(sorpresa) });

/** Lo que se anota: el evento (hasta 1 h 30 después del último paso) y lo que hay que dejar listo antes. */
export function tareasDe(cita, ahora) {
  const inicio = desdeTexto(cita.inicio);
  const ultimo = desdeTexto(`${cita.inicio.slice(0, 10)} ${cita.pasos.map((p) => p.slice(0, 5)).sort().at(-1)}`);
  const antes = aTexto(cuandoPreparar(inicio, ahora));
  const [evento, ...previas] = titulosDe(cita);
  return [{ titulo: evento, fecha: cita.inicio, tipo: "evento", anticipacion: "1", duracion: minutosEntre(inicio, ultimo) + COLA },
    ...previas.map((titulo) => ({ titulo, fecha: antes, tipo: "tarea", duracion: null, anticipacion: null }))];
}

/** Un cambio {op: "prefs", prefs} | {op: "agregar", cita} | {op: "quitar", inicio}: el estado nuevo. */
export function aplicarCitas(estado, c) {
  const e = { prefs: limpiarPrefs(estado?.prefs), lista: [...(estado?.lista || [])] };
  if (c.op === "prefs") e.prefs = limpiarPrefs(c.prefs);
  else if (c.op === "quitar") e.lista = e.lista.filter((x) => x.inicio !== c.inicio);
  else if (c.op === "agregar") {
    e.lista = [...e.lista.filter((x) => x.inicio !== c.cita.inicio), c.cita].sort((a, b) => (a.inicio < b.inicio ? -1 : 1)).slice(-MAXIMO_LISTA);
  }
  return e;
}

export const yaHicieron = (estado) => lista([...estado.prefs.ya, ...[...estado.lista].reverse().map((x) => x.titulo)]);
