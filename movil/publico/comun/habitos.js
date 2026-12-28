/**
 * Hábitos (v3.28): lo mismo que nucleo/habitos.py de la laptop. tests/casos_interprete.json comprueba que den igual.
 *
 * Un hábito llega en el contexto como { id, nombre, dias: [0..6], hora: "HH:MM" | null, creado: "AAAA-MM-DD" }
 * (v3.29.1: y a veces antes: [["AAAA-MM-DD", [0..6]], …], los días que tenía antes de cambiarlos, y en_libres),
 * y sus marcas como { "<id>": ["AAAA-MM-DD", …] } (últimos 60 días). Fechas de pared, como en fechas.js.
 */
import { conHora, diaSemana, sumarDias, sumarMinutos } from "./fechas.js";
import { deIsoDia, describirDias, hm, isoDia, leerDias } from "./horario.js";
import { normalizar } from "./interprete.js";

export const LETRAS = ["L", "M", "X", "J", "V", "S", "D"];
export const COMODINES_POR_SEMANA = 1;
export const VENTANA_AVISO = 60;
const MAXIMO_RACHA = 400;
export const DIAS_ATRAS = 7;
const MAXIMO_ANTES = 20;

const ESCENAS = [
  ["dientes", ["diente", "cepill"]],
  ["cara", ["cara", "aseo", "asear", "duch"]],
  ["desayuno", ["desayun", "almorz", "comer", "cena"]],
  ["dormir", ["dorm", "acost", "acuest"]],
  ["agua", ["agua", "tomar agua", "hidrat"]],
  ["leer", ["leer", "lectur", "libro"]],
  ["ejercicio", ["ejercic", "gimnas", "correr", "entren", "camin", "pesas"]],
  ["meditar", ["medit", "respir"]],
];

export function inferirEscena(nombre) {
  const t = normalizar(nombre);
  for (const [escena, raices] of ESCENAS) if (raices.some((r) => t.includes(normalizar(r)))) return escena;
  return "otro";
}

const creadoDe = (h) => (h.creado ? deIsoDia(h.creado) : null);
export const diasDe = (h) => (Array.isArray(h.dias) && h.dias.length ? h.dias : [0, 1, 2, 3, 4, 5, 6]);
/** Los días de la semana que valían en esa fecha (v3.29.1). */
const diasEn = (h, dia) => (h.antes || []).find(([hasta]) => isoDia(dia) <= hasta)?.[1] ?? diasDe(h);

/** ¿Ese hábito toca ese día? (dia: fecha de pared a las 00:00) */
export function toca(h, dia) {
  const c = creadoDe(h);
  return (!c || dia >= c) && diasEn(h, dia).includes(diaSemana(dia));
}

/** Hoy o un día reciente que tocaba (igual que se_puede_marcar() de Python). */
export const sePuedeMarcar = (h, dia, hoy) => dia <= hoy && dia >= sumarDias(hoy, -DIAS_ATRAS) && toca(h, dia);

/** El hábito con sus cambios {nombre?, dias?, hora?, en_libres?}, sin romper la racha (igual que editado()). */
export function editado(h, cambios, hoy) {
  const orden = (ds) => [...ds].sort((a, b) => a - b);
  const nuevo = { ...h, ...cambios, dias: orden(cambios.dias ?? diasDe(h)) };
  if (String(nuevo.dias) === String(orden(diasDe(h)))) return nuevo;
  const antes = h.antes || [], ayer = isoDia(sumarDias(hoy, -1));
  if ((!h.creado || h.creado <= ayer) && !(antes.length && antes.at(-1)[0] >= ayer)) {
    nuevo.antes = [...antes, [ayer, orden(diasDe(h))]].slice(-MAXIMO_ANTES);
  }
  return nuevo;
}

export function describirHabito(h) {
  return [h.nombre, describirDias(diasDe(h)), ...(h.hora ? [h.hora] : [])].join(" · ");
}

/** Días seguidos cumplidos, con un comodín por semana (igual que racha() de Python). hechos: Set de "AAAA-MM-DD". */
export function racha(h, hechos, hoy, comodines = COMODINES_POR_SEMANA) {
  let total = 0;
  const usados = {};
  let dia = hechos.has(isoDia(hoy)) || !toca(h, hoy) ? hoy : sumarDias(hoy, -1);
  const c = creadoDe(h);
  for (let i = 0; i < MAXIMO_RACHA; i++) {
    if (c && dia < c) break;
    if (toca(h, dia)) {
      if (hechos.has(isoDia(dia))) total += 1;
      else {
        const semana = isoDia(sumarDias(dia, -diaSemana(dia)));
        if ((usados[semana] || 0) >= comodines) break;
        usados[semana] = (usados[semana] || 0) + 1;
      }
    }
    dia = sumarDias(dia, -1);
  }
  return total;
}

export const describirRacha = (n) => (n === 0 ? "sin racha" : `racha ${n} día${n > 1 ? "s" : ""}`);

/** Los 7 círculos de la semana de 'hoy': [{ dia, letra, estado }] (hecho | hoy | falta | futuro | no_toca). */
export function semana(h, hechos, hoy) {
  const lunes = sumarDias(hoy, -diaSemana(hoy));
  return LETRAS.map((letra, i) => {
    const dia = sumarDias(lunes, i), iso = isoDia(dia);
    const estado = hechos.has(iso) ? "hecho" : !toca(h, dia) ? "no_toca" : iso === isoDia(hoy) ? "hoy"
      : dia > hoy ? "futuro" : "falta";
    return { dia: iso, letra, estado };
  });
}

/** [marcados, tocaban] ese día. marcas: { id: [días] } */
export function deHoy(habitos, marcas, dia) {
  const iso = isoDia(dia);
  const tocan = habitos.filter((h) => toca(h, dia));
  return [tocan.filter((h) => (marcas[String(h.id)] || []).includes(iso)).length, tocan.length];
}

export const claveAviso = (h, dia) => `${h.id}:${isoDia(dia)}`;

/** Hábitos con hora que hay que recordar ahora (igual que avisos_pendientes() de Python). */
export function avisosPendientes(habitos, marcas, ahora, avisados, ventana = VENTANA_AVISO, diaLibre = false) {
  const hoy = conHora(ahora, 0, 0), iso = isoDia(hoy);
  return habitos.filter((h) => {
    if (diaLibre && !h.en_libres) return false;                  // v3.29.1
    if (!h.hora || !toca(h, hoy) || (marcas[String(h.id)] || []).includes(iso) || avisados.has(claveAviso(h, hoy))) return false;
    const cuando = conHora(hoy, ...hm(h.hora));
    return cuando <= ahora && ahora < sumarMinutos(cuando, ventana);
  });
}

export function textoAviso(h) {
  const preguntas = { dientes: "¿Ya te lavaste los dientes?", cara: "¿Ya te lavaste la cara?", desayuno: "¿Ya desayunaste?",
    dormir: "Es hora de alistarte para dormir.", agua: "¿Tomaste agua?" };
  return [h.nombre, preguntas[inferirEscena(h.nombre)] || `Toca: ${h.nombre.toLowerCase()}.`];
}

// ------------------------------------------------------------------ texto
const PATRON_HORA = /\ba las? (\d{1,2})(?::(\d{2}))?(?:\s?(am|pm|a\.m\.|p\.m\.))?(?: de la (manana|tarde|noche))?\b/;
const P_DIA = "(?:lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)";
const SOBRA = new RegExp(String.raw`\s*(?:,\s*)?\b(?:todos los dias|cada dia|diario|(?:los )?fines? de semana|(?:de )?${P_DIA}` +
  String.raw`(?:(?: a |, ?| y | e )(?:los )?${P_DIA})*|(?:los|cada|el) (?=lunes|martes|miercoles|jueves|viernes|sabado|domingo))\b`, "g");

/** "a las 6" -> { hora: "06:00", tramo: [a, b] } */
export function leerHoraHabito(texto) {
  const m = PATRON_HORA.exec(texto);
  if (!m) return null;
  let h = Number(m[1]);
  const minuto = Number(m[2] || 0), ampm = (m[3] || "").replace(/\./g, ""), parte = m[4];
  if ((ampm === "pm" && h < 12) || ((parte === "tarde" || parte === "noche") && h < 12)) h += 12;
  if (ampm === "am" && h === 12) h = 0;
  if (h > 23 || minuto > 59) return null;
  return { hora: `${String(h).padStart(2, "0")}:${String(minuto).padStart(2, "0")}`, tramo: [m.index, m.index + m[0].length] };
}

/** "lavarme los dientes todos los días a las 6" -> { nombre, dias, hora } o un texto de error. */
export function interpretarHabito(texto) {
  let limpio = normalizar(texto);
  const dias = leerDias(limpio) || [0, 1, 2, 3, 4, 5, 6];
  let hora = null;
  const r = leerHoraHabito(limpio);
  if (r) {
    hora = r.hora;
    limpio = limpio.slice(0, r.tramo[0]) + limpio.slice(r.tramo[1]);
  }
  limpio = limpio.replace(SOBRA, " ");
  const palabras = Object.fromEntries((texto.match(/[\wáéíóúüñÁÉÍÓÚÜÑ]+/g) || []).map((p) => [normalizar(p), p]));
  const nombre = (limpio.match(/[a-z0-9ñ]+/g) || []).map((p) => palabras[p] || p).join(" ").trim();
  if (nombre.length < 3) return "Dime qué hábito: por ejemplo «nuevo hábito: lavarme los dientes a las 6».";
  return { nombre: nombre[0].toUpperCase() + nombre.slice(1), dias: [...dias].sort((a, b) => a - b), hora };
}

const SIN_AVISO = /\bsin (?:aviso|hora|recordatorio|avisarme)s?\b/g;

/** v3.29.1: «desayunar a las 6:30» -> { habito, cambios } o un texto de error (igual que interpretar_cambio()). */
export function interpretarCambio(texto, habitos) {
  let limpio = normalizar(texto);
  const cambios = {};
  const r = leerHoraHabito(limpio);
  if (r) {
    cambios.hora = r.hora;
    limpio = limpio.slice(0, r.tramo[0]) + limpio.slice(r.tramo[1]);
  } else if (limpio.search(SIN_AVISO) >= 0) {
    cambios.hora = null;
    limpio = limpio.replace(SIN_AVISO, " ");
  }
  const dias = leerDias(limpio);
  if (dias) {
    cambios.dias = [...dias].sort((a, b) => a - b);
    limpio = limpio.replace(SOBRA, " ");
  }
  const habito = buscarHabito(limpio, habitos);
  return habito ? { habito, cambios } : `No encontré ese hábito: «${texto.trim()}».`;
}

/** «ya me lavé los dientes» -> el hábito que nombra (por escena, si no por palabras), o null. */
export function buscarHabito(texto, habitos) {
  const escena = inferirEscena(texto);
  if (escena !== "otro") {
    const porEscena = habitos.filter((h) => inferirEscena(h.nombre) === escena);
    if (porEscena.length === 1) return porEscena[0];
  }
  const palabras = [...new Set(normalizar(texto).split(/\s+/).filter((p) => p.length >= 4).map((p) => p.slice(0, 5)))];
  const puntos = habitos.map((h) => [palabras.filter((p) => normalizar(h.nombre).includes(p)).length, h])
    .sort((a, b) => b[0] - a[0]);
  if (puntos.length && puntos[0][0] > 0 && (puntos.length === 1 || puntos[0][0] > puntos[1][0])) return puntos[0][1];
  return null;
}
