/**
 * Insistencia (v3.26): lo mismo que nucleo/insistencia.py de la laptop. El servidor lo usa para volver a avisar
 * al celular y para el repaso de pendientes; tests/casos_interprete.json comprueba que da lo mismo que Python.
 *
 * Fechas: de pared, como en fechas.js. Tareas: { titulo, fecha: "AAAA-MM-DD HH:MM", tipo: "tarea" | "evento" }.
 * Bloques y excepciones: los del contexto (ver horario.js). Pausas: [inicio, fin, título] (rutina y descansos).
 */
import { aTexto, conHora, desdeTexto, hhmm, sumarMinutos } from "./fechas.js";
import { tituloVisible } from "./interprete.js";
import { categoriaDe, delDia, hm, isoDia } from "./horario.js";

export const PASOS_REAVISO = [10, 30];
export const LIMITE_REAVISO = 180;
export const VENTANA_REVISION = 120;
export const MINUTOS_ANTES_DE_DORMIR = 60;
const MAX_NOMBRES = 3;
const MIN = 60000;

export const TITULO_REVISION = { manana: "Tu día", tarde: "Repaso de la tarde", noche: "Antes de dormir" };

// ------------------------------------------------------------------ re-avisos
/** "2026-12-07 08:00#1" */
export const registroReaviso = (fecha, n) => `${aTexto(fecha)}#${n}`;

/** Cuántas veces ya se volvió a avisar de ESTA ocurrencia (0 si el registro es de otra fecha o no hay). */
export function leerReaviso(registro, fecha) {
  const i = (registro || "").lastIndexOf("#");
  if (i < 0) return 0;
  const n = registro.slice(i + 1);
  return registro.slice(0, i) === aTexto(fecha) && /^\d+$/.test(n) ? Number(n) : 0;
}

/** null si no toca; si toca, el nuevo número de re-avisos hechos. Nunca dos seguidos de la misma tarea. */
export function reavisoPendiente(fecha, registro, ahora, pasos = PASOS_REAVISO, limite = LIMITE_REAVISO) {
  if (ahora < fecha || ahora - fecha > limite * MIN) return null;
  const pasados = pasos.filter((p) => sumarMinutos(fecha, p) <= ahora).length;
  return pasados > leerReaviso(registro, fecha) ? pasados : null;
}

export const esUltimoReaviso = (n, pasos = PASOS_REAVISO) => n >= pasos.length;

// ------------------------------------------------------------- momentos tranquilos
const vueltaDe = (b) => (b.traslado_vuelta ?? null) === null ? (b.traslado || 0) : b.traslado_vuelta;
const minutosDe = (texto) => { const [h, m] = hm(texto); return h * 60 + m; };

export function esDeNoche(ahora, despertar, dormir) {
  const t = ahora.getUTCHours() * 60 + ahora.getUTCMinutes();
  const [d, n] = [minutosDe(despertar), minutosDe(dormir)];
  return n > d ? t >= n || t < d : n <= t && t < d;
}

/** "noche" | "bloque" | "pausa" si conviene callarse; null si se puede insistir. El viaje no cuenta. */
export function momentoTranquilo(ahora, bloques, excepciones, pausas, despertar, dormir) {
  if (esDeNoche(ahora, despertar, dormir)) return "noche";
  const dia = conHora(ahora, 0, 0);
  if (delDia(dia, bloques, excepciones).some((b) =>
    conHora(dia, ...hm(b.inicio)) <= ahora && ahora < conHora(dia, ...hm(b.fin)))) return "bloque";
  if (pausas.some(([a, z]) => a <= ahora && ahora < z)) return "pausa";
  return null;
}

// ------------------------------------------------------------------ repaso
/** [["manana", f], ["tarde", f], ["noche", f]]: fin de la rutina, fin del descanso del trabajo, 1 h antes de dormir. */
export function momentosRevision(dia, bloques, excepciones, despertar, dormir, rutina = 0, descansoTrabajo = 0) {
  const salida = [["manana", sumarMinutos(conHora(dia, ...hm(despertar)), rutina)]];
  const trabajo = delDia(dia, bloques, excepciones).filter((b) => categoriaDe(b) === "trabajo");
  if (trabajo.length) {
    const ultimo = trabajo.reduce((a, b) => (minutosDe(b.fin) > minutosDe(a.fin) ? b : a));
    salida.push(["tarde", sumarMinutos(conHora(dia, ...hm(ultimo.fin)), vueltaDe(ultimo) + descansoTrabajo)]);
  }
  let noche = sumarMinutos(conHora(dia, ...hm(dormir)), -MINUTOS_ANTES_DE_DORMIR);
  if (minutosDe(dormir) <= minutosDe(despertar)) noche = sumarMinutos(noche, 1440);
  salida.push(["noche", noche]);
  return salida.sort((a, b) => a[1] - b[1]);
}

/** El repaso que toca ahora o null. 'hechas': Set de los de hoy que ya salieron. */
export function revisionPendiente(momentos, hechas, ahora, tranquilo, ventana = VENTANA_REVISION) {
  for (const [clave, cuando] of momentos) {
    if (hechas.has(clave) || !(cuando <= ahora && ahora < sumarMinutos(cuando, ventana))) continue;
    if (tranquilo && clave !== "manana") return null;
    return clave;
  }
  return null;
}

const nombres = (titulos) => titulos.slice(0, MAX_NOMBRES).join(", ")
  + (titulos.length > MAX_NOMBRES ? ` y ${titulos.length - MAX_NOMBRES} más` : "");

/** [título, cuerpo] del repaso, o null si no hay nada pendiente. */
export function resumenPendientes(tareas, ahora, momento = "noche") {
  const hoy0 = isoDia(ahora);
  const conFecha = tareas.map((t) => ({ ...t, f: desdeTexto(t.fecha) })).sort((a, b) => a.f - b.f);
  const vencidas = conFecha.filter((t) => t.tipo !== "evento" && t.f <= ahora);
  const hoy = conFecha.filter((t) => t.f > ahora && isoDia(t.f) === hoy0);
  if (!vencidas.length && !hoy.length) return null;
  const partes = [];
  if (vencidas.length) {
    partes.push(`${vencidas.length} vencida${vencidas.length > 1 ? "s" : ""}: ${nombres(vencidas.map((t) => tituloVisible(t.titulo)))}`);
  }
  if (hoy.length) partes.push(`${hoy.length} para hoy: ${nombres(hoy.map((t) => `${tituloVisible(t.titulo)} (${hhmm(t.f)})`))}`);
  const pregunta = { manana: "¿Con cuál empiezas?", tarde: "¿Cuál sacas ahora?",
    noche: "¿Cierras alguna antes de dormir o la pasamos a mañana?" }[momento];
  return [TITULO_REVISION[momento], `${partes.join(" · ")}. ${pregunta}`];
}
