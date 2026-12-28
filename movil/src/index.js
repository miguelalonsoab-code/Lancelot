/**
 * Servidor de Lancelot en Cloudflare.
 *
 * Hace tres cosas:
 *   1. Sirve la app del celular (la carpeta publico/: HTML, JS, íconos…). Eso lo hace Cloudflare solo.
 *   2. Atiende la API /api/... : listar, agregar, completar, posponer, editar y borrar tareas.
 *   3. Cada minuto (Cron Trigger) revisa qué venció y manda la notificación al celular,
 *      aunque la laptop esté apagada. A los eventos, además, les avisa con días de anticipación.
 *
 *   celular ──/api──► este Worker ──► D1 (base de datos)
 *                         │
 *                    cada minuto ──► notificación push ──► celular
 */
import { DIAS_CORTOS, aTexto, ahoraEn, conHora, ddmm, desdeTexto, describirFaltan, diaSemana, hhmm, soloFecha, sumarMinutos }
  from "../publico/comun/fechas.js";
import { esPrivado, interpretar, tituloVisible } from "../publico/comun/interprete.js";
import { aManana } from "../publico/comun/planificador.js";
import { Almacen, REPETICIONES_VALIDAS, TIPOS_VALIDOS, limpiarAnticipacion, limpiarDuracion } from "./almacen.js";
import { enviar } from "./push.js";
import { esDiaLibre, huecos, isoDia } from "../publico/comun/horario.js";
import { combinar, horasLibres, pausasDe, planDelDia } from "../publico/contexto.js";
import { avisoDespertar } from "../publico/comun/frases.js";
import { LIMITE_REAVISO, esUltimoReaviso, momentoTranquilo, momentosRevision, reavisoPendiente,
  registroReaviso, resumenPendientes, revisionPendiente } from "../publico/comun/insistencia.js";
import { accionValida, autorizado, firmarAccion } from "./seguridad.js";
import { avisosPendientes, claveAviso, textoAviso } from "../publico/comun/habitos.js";
import { detalleAviso } from "../publico/comun/importantes.js";
import { LIMITE_IA_DIA, MAX_TEXTO_IA, limpiarRespuesta, mensajesIa, preguntarIa, respuestaFalsa } from "./ia.js";
import { leerPlanes, leerRato, mensajesCitas } from "./citas.js";
import { limpiarPrefs } from "../publico/comun/citas.js";

const VERSION_SERVIDOR = "2.6";   // (el archivo principal de un Worker solo puede exportar "default")

export default {
  async fetch(request, env) {
    try {
      return await atender(request, env);
    } catch (e) {
      if (e instanceof ErrorPedido) return json({ error: e.message }, e.estado);
      console.error(e);
      return json({ error: "Error interno del servidor" }, 500);
    }
  },

  async scheduled(_evento, env, ctx) {
    ctx.waitUntil(avisarVencidas(env));
  },
};

class ErrorPedido extends Error {
  constructor(mensaje, estado = 400) { super(mensaje); this.estado = estado; }
}

const json = (datos, estado = 200) => new Response(JSON.stringify(datos), {
  status: estado,
  headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
});

const zonaDe = (env) => env.ZONA_HORARIA || "America/Lima";
const ahoraDe = (env) => ahoraEn(zonaDe(env));
/** "09:00" -> [9, 0]: la hora de los avisos anticipados. Opcional en "vars" de wrangler.jsonc; si no está, 9:00. */
const horaAvisoDe = (env) => {
  const m = /^(\d{1,2}):(\d{2})$/.exec(env.HORA_AVISO_PREVIO || "");
  return m && +m[1] < 24 && +m[2] < 60 ? [+m[1], +m[2]] : [9, 0];
};
// El celular espera unos minutos antes de mandar un aviso anticipado: si la laptop estaba prendida y ya lo
// mostró (y lo sincronizó), no se repite en el celular.
const MINUTOS_GRACIA_PREVIO = 5;

/** Servicios de notificaciones de los navegadores: solo a ellos se les envía (nada de direcciones inventadas). */
const SERVICIOS_PUSH = [/^fcm\.googleapis\.com$/, /\.push\.services\.mozilla\.com$/, /\.notify\.windows\.com$/,
  /\.push\.apple\.com$/, /^updates\.push\.services\.mozilla\.com$/];
const MAX_SUSCRIPCIONES = 10;
const MAX_ENVIOS_POR_MINUTO = 8;
const MAX_ACCIONES = 300;

async function leerJson(request, limite = 20000) {
  if (Number(request.headers.get("Content-Length") || 0) > limite) throw new ErrorPedido("Pedido demasiado grande", 413);
  try {
    return await request.json();
  } catch {
    throw new ErrorPedido("El cuerpo no es JSON válido");
  }
}

// ------------------------------------------------------------------- rutas
async function atender(request, env) {
  const url = new URL(request.url);
  const ruta = url.pathname;
  const metodo = request.method;
  if (!ruta.startsWith("/api/")) return env.ASSETS.fetch(request);

  // Sin clave: estado (para saber si la dirección es correcta) y botones de notificaciones (con firma)
  if (ruta === "/api/estado") {
    return json({ ok: true, version: VERSION_SERVIDOR, configurado: Boolean(env.CLAVE && env.VAPID_PUBLICA) });
  }
  if (ruta === "/api/accion" && metodo === "POST") return accionDeNotificacion(await leerJson(request), env);

  if (!(await autorizado(request, env))) return json({ error: "Clave incorrecta" }, 401);
  const almacen = new Almacen(env.DB);
  const ahora = ahoraDe(env);

  if (ruta === "/api/tareas" && metodo === "GET") {
    return json({ ahora: aTexto(ahora), tareas: await almacen.pendientes() });
  }
  if (ruta === "/api/tareas" && metodo === "POST") {
    const datos = await leerJson(request);
    const t = datos.texto !== undefined
      ? desdeTextoLibre(datos.texto, ahora, (await almacen.preferencias()).vocabulario) : validar(datos, ahora);
    if (t.falta) return json(t, 422);                  // la app pregunta lo que falta y vuelve a enviar
    return json({ tarea: await almacen.agregar(t.titulo, t.fecha, t.repeticion, ahora, t.tipo, t.anticipacion, t.duracion) }, 201);
  }
  // La primera sincronización sube TODAS las tareas (también el historial de hechas): puede pesar bastante
  if (ruta === "/api/sync" && metodo === "POST") return sincronizar(await leerJson(request, 1_000_000), almacen, ahora);
  if (ruta === "/api/preferencias" && metodo === "GET") return json(await almacen.preferencias());
  // v3.19: lo que sabe la laptop (para que el celular calcule horas libres y sugerencias) y lo hecho aquí
  if (ruta === "/api/contexto" && metodo === "GET") {
    return json({ ahora: aTexto(ahora), contexto: await almacen.contexto(), acciones: await almacen.acciones(),
      avisar_habitos: (await almacen.leerAjuste("habitos_celular"))?.activo !== false });
  }
  if (ruta === "/api/habitos/avisos" && metodo === "POST") {           // v3.29.1: el interruptor del celular
    const { activo } = await leerJson(request);
    if (typeof activo !== "boolean") throw new ErrorPedido("Falta activo (true o false)");
    await almacen.guardarAjuste("habitos_celular", { activo });
    return json({ activo });
  }
  if (ruta === "/api/acciones" && metodo === "POST") {
    const { tipo, datos } = validarAccion(await leerJson(request));
    if ((await almacen.contarAcciones()) >= MAX_ACCIONES) {
      throw new ErrorPedido("Hay demasiadas acciones esperando a la laptop. Ábrela para que se sincronice.", 429);
    }
    return json({ accion: await almacen.agregarAccion(tipo, datos) }, 201);
  }
  if (ruta === "/api/citas" && metodo === "POST") return proponerCitas(await leerJson(request), env, almacen, ahora);  // v3.29.3
  if (ruta === "/api/ia" && metodo === "POST") return entenderConIa(await leerJson(request), env, almacen, ahora);  // v3.28.2
  if (ruta === "/api/vencidas/manana" && metodo === "POST") {
    const vencidas = (await almacen.pendientes()).filter((t) => t.fecha <= aTexto(ahora) && t.tipo !== "evento");
    for (const t of vencidas) await almacen.reprogramar(t.id, aTexto(aManana(desdeTexto(t.fecha), ahora)));
    return json({ movidas: vencidas.length });
  }

  const m = /^\/api\/tareas\/([\w-]{1,64})(?:\/(hecho|posponer|reprogramar))?$/.exec(ruta);
  if (m) {
    const [, id, accion] = m;
    let existia;
    if (!accion && metodo === "PATCH") {
      const t = validar(await leerJson(request), ahora, true);
      existia = await almacen.editar(id, t.titulo, t.fecha, t.repeticion, t.tipo, t.anticipacion, t.duracion);
    } else if (!accion && metodo === "DELETE") {
      existia = await almacen.eliminar(id);
    } else if (accion === "hecho" && metodo === "POST") {
      const cuerpo = await request.text();               // opcional: { fecha } = la ocurrencia que viste
      let esperada = null;
      try { esperada = cuerpo ? JSON.parse(cuerpo).fecha : null; } catch { throw new ErrorPedido("El cuerpo no es JSON válido"); }
      const t = await almacen.completar(id, ahora, esperada || null);
      if (!t) return json({ error: "No existe esa tarea" }, 404);
      return t.yaResuelta ? json({ error: "Esa tarea ya estaba resuelta.", tarea: t.tarea }, 409) : json({ tarea: t });
    } else if (accion === "posponer" && metodo === "POST") {
      const minutos = Number((await leerJson(request)).minutos);
      if (!Number.isInteger(minutos) || minutos < 1 || minutos > 7 * 1440) throw new ErrorPedido("Minutos inválidos");
      existia = await almacen.posponer(id, minutos, ahora);
    } else if (accion === "reprogramar" && metodo === "POST") {
      const f = desdeTexto((await leerJson(request)).fecha);
      if (!f || aTexto(f) <= aTexto(ahora)) throw new ErrorPedido("Elige una fecha futura");
      existia = await almacen.reprogramar(id, aTexto(f));
    } else {
      return json({ error: "Método no permitido" }, 405);
    }
    return existia ? json({ tarea: await almacen.obtener(id) }) : json({ error: "No existe esa tarea" }, 404);
  }

  // Notificaciones
  if (ruta === "/api/push/clave" && metodo === "GET") return json({ clave: env.VAPID_PUBLICA || null });
  if (ruta === "/api/push/suscribir" && metodo === "POST") {
    const { suscripcion: s, dispositivo } = await leerJson(request);
    const local = env.PERMITIR_PUSH_LOCAL === "1" && s?.endpoint?.startsWith("http://127.0.0.1");   // solo en pruebas
    let servicio = "";
    try { const u = new URL(s.endpoint); servicio = u.protocol === "https:" ? u.hostname : ""; } catch { /* inválida */ }
    if (!(local || SERVICIOS_PUSH.some((r) => r.test(servicio))) || s.endpoint.length > 1000 ||
        !s.keys?.p256dh || !s.keys?.auth) {
      throw new ErrorPedido("Suscripción inválida");
    }
    if ((await almacen.contarSuscripciones()) >= MAX_SUSCRIPCIONES) {
      throw new ErrorPedido("Hay demasiados dispositivos suscritos. Desactiva las notificaciones en alguno.");
    }
    await almacen.guardarSuscripcion(s, String(dispositivo || "").slice(0, 80), ahora);
    return json({ ok: true });
  }
  if (ruta === "/api/push/desuscribir" && metodo === "POST") {
    await almacen.borrarSuscripcion(String((await leerJson(request)).endpoint || ""));
    return json({ ok: true });
  }
  if (ruta === "/api/push/prueba" && metodo === "POST") {
    const { enviadas } = await enviarATodos(env, almacen, {
      tipo: "prueba", titulo: "🔔 Notificaciones listas",
      cuerpo: "Así te avisaré de tus tareas, aunque la laptop esté apagada.",
    });
    return json({ enviadas });
  }

  return json({ error: "No existe esa ruta" }, 404);
}

// ------------------------------------------------------------ validaciones
/**
 * tipo y anticipacion son opcionales: al crear, si faltan, es una tarea sin avisos previos;
 * al editar (editando = true), si faltan, se deja lo que tenía (undefined).
 */
function validar(datos, ahora, editando = false) {
  const titulo = String(datos.titulo ?? "").trim().slice(0, 200);
  const f = desdeTexto(String(datos.fecha ?? ""));
  const repeticion = datos.repeticion || null;
  if (!titulo) throw new ErrorPedido("Falta el título");
  if (!f) throw new ErrorPedido("Fecha inválida (formato AAAA-MM-DD HH:MM)");
  const fecha = aTexto(f);                       // siempre igual de escrita: así se comparan bien como texto
  if (repeticion && !REPETICIONES_VALIDAS.has(repeticion)) throw new ErrorPedido("Repetición inválida");
  if (datos.tipo !== undefined && !TIPOS_VALIDOS.has(datos.tipo)) throw new ErrorPedido("Tipo inválido (tarea o evento)");
  if (!editando && fecha <= aTexto(ahora) && !repeticion) throw new ErrorPedido("Esa fecha ya pasó. Elige una hora futura.");
  const tipo = datos.tipo ?? (editando ? undefined : "tarea");
  const anticipacion = datos.anticipacion !== undefined ? limpiarAnticipacion(datos.anticipacion)
    : (editando ? undefined : null);
  const duracion = datos.duracion !== undefined ? limpiarDuracion(datos.duracion) : (editando ? undefined : null);
  return { titulo, fecha, repeticion, tipo, anticipacion, duracion };
}

/** "mañana 8pm pagar la luz" -> tarea, o { falta: "fecha" | "titulo" } para que la app pregunte. */
function desdeTextoLibre(texto, ahora, vocabulario = null) {
  const r = interpretar(String(texto).slice(0, 300), ahora, undefined, vocabulario);
  const extra = { repeticion: r.repeticion, tipo: r.tipo, anticipacion: r.avisos, duracion: r.duracion };
  if (!r.titulo) return { falta: "titulo", fecha: r.fecha && aTexto(r.fecha), ...extra };
  if (!r.fecha) return { falta: "fecha", titulo: r.titulo, ...extra };
  return validar({ titulo: r.titulo, fecha: aTexto(r.fecha), ...extra }, ahora);
}

// ------------------------------------------------------------ sincronización
/**
 * La laptop manda sus cambios y recibe los de aquí, en un solo pedido:
 *   → { desde: 1730000000000, cambios: [ {id, titulo, fecha, repeticion, estado, creada, completada, actualizada, borrada} ] }
 *   ← { aceptados: 3, rechazados: [], cambios: [...lo que cambió aquí desde 'desde'...], cursor: 1730000123456 }
 * 'cursor' es lo que la laptop manda como 'desde' la próxima vez.
 */
async function sincronizar(datos, almacen, ahora) {
  const desde = Number(datos.desde) || 0;
  const cambios = Array.isArray(datos.cambios) ? datos.cambios : [];
  if (cambios.length > 500) throw new ErrorPedido("Demasiados cambios en un pedido (máximo 500)");
  let aceptados = 0;
  const rechazados = [];          // un cambio inválido no frena a los demás (si no, la laptop quedaría trabada)
  for (const bruto of cambios) {
    try {
      if (await almacen.aplicarCambio(validarCambio(bruto), ahora)) aceptados++;
    } catch (e) {
      if (!(e instanceof ErrorPedido)) throw e;
      rechazados.push({ id: String(bruto?.id ?? ""), error: e.message });
    }
  }
  if (datos.preferencias && typeof datos.preferencias === "object") await guardarPreferencias(datos.preferencias, almacen);
  // v3.19: primero el contexto nuevo y después se borran las acciones ya aplicadas: así el celular nunca
  // ve un momento en que la acción desapareció pero el contexto todavía no la incluye.
  if (datos.contexto !== undefined) await almacen.guardarContexto(validarContexto(datos.contexto));
  if (Array.isArray(datos.acciones_ok)) {
    await almacen.borrarAcciones(datos.acciones_ok.filter((x) => Number.isInteger(x) && x > 0).slice(0, 500));
  }
  const filas = await almacen.cambiosDesde(desde);
  const cursor = filas.length ? filas[filas.length - 1].recibida : desde;
  return json({ aceptados, rechazados, cursor, completo: filas.length < 1000,
                cambios: filas.map(({ recibida, ...t }) => ({ ...t, borrada: Boolean(t.borrada) })),
                acciones: await almacen.acciones() });
}

/** Frases y vocabulario que comparte la laptop. Se limpian: solo textos, con tope de cantidad y largo. */
async function guardarPreferencias(p, almacen) {
  if (Array.isArray(p.frases)) {
    const frases = p.frases.filter((f) => typeof f === "string" && f.trim()).map((f) => f.trim().slice(0, 300)).slice(0, 300);
    await almacen.guardarPreferencia("frases", frases);
  }
  if (p.vocabulario && typeof p.vocabulario === "object") {
    const lista = (x) => (Array.isArray(x) ? x.filter((w) => typeof w === "string" && /^[a-z]{2,30}$/.test(w)).slice(0, 200) : []);
    await almacen.guardarPreferencia("vocabulario", {
      evento: lista(p.vocabulario.evento), no_evento: lista(p.vocabulario.no_evento), verbos: lista(p.vocabulario.verbos) });
  }
}

// ------------------------------------------------------------ contexto y acciones (v3.19)
const DIA = /^\d{4}-\d{2}-\d{2}$/;
const esHora = (x) => typeof x === "string" && /^([01]\d|2[0-3]):[0-5]\d$/.test(x);
const esDia = (x) => typeof x === "string" && DIA.test(x) && Boolean(desdeTexto(`${x} 00:00`));

/** El contexto de la laptop: se guarda tal cual, pero solo si tiene la forma esperada y un tamaño razonable. */
function validarContexto(c) {
  if (!c || typeof c !== "object" || Array.isArray(c) || c.version !== 1) throw new ErrorPedido("Contexto inválido");
  for (const k of ["horario", "excepciones", "actividades", "sugeridas"]) {
    if (!Array.isArray(c[k] ?? [])) throw new ErrorPedido(`Contexto inválido (${k})`);
  }
  if (JSON.stringify(c).length > 200_000) throw new ErrorPedido("Contexto demasiado grande", 413);
  return c;
}

/** v3.29.1: de qué hábito habla: su {id}, o {habito: nombre} si lo creaste en el celular y la laptop aún no le dio id. */
function refHabito(d) {
  if (Number.isInteger(d.id) && d.id > 0) return { id: d.id };
  const habito = d.id === undefined && typeof d.habito === "string" ? d.habito.trim().slice(0, 60) : "";
  if (!habito) throw new ErrorPedido("Acción inválida");
  return { habito };
}

const esMomento = (x) => typeof x === "string" && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(x) && Boolean(desdeTexto(x));

/** Lo que el celular pide hacer a la laptop. Se valida todo: lo que entra aquí, la laptop lo aplica. */
function validarAccion(a) {
  const tipo = a?.tipo, d = a?.datos || {};
  if (tipo === "hecha") {
    if (!Number.isInteger(d.actividad_id) || d.actividad_id <= 0 || !esDia(d.dia)) throw new ErrorPedido("Acción inválida");
    return { tipo, datos: { actividad_id: d.actividad_id, dia: d.dia } };
  }
  if (tipo === "excepcion") {
    const titulo = String(d.titulo ?? "").trim().slice(0, 60);
    const filtro = String(d.filtro ?? "");
    if (!esDia(d.desde) || !esDia(d.hasta) || d.desde > d.hasta || !titulo || !/^[a-z]{0,5}$/.test(filtro) ||
        (desdeTexto(`${d.hasta} 00:00`) - desdeTexto(`${d.desde} 00:00`)) / 86400000 > 120) {
      throw new ErrorPedido("Excepción inválida");
    }
    return { tipo, datos: { desde: d.desde, hasta: d.hasta, filtro, titulo } };
  }
  if (tipo === "quitar_excepcion") {
    if (!esDia(d.desde) || !esDia(d.hasta) || !/^[a-z]{0,5}$/.test(String(d.filtro ?? ""))) throw new ErrorPedido("Acción inválida");
    return { tipo, datos: { desde: d.desde, hasta: d.hasta, filtro: String(d.filtro ?? "") } };
  }
  if (tipo === "actividad") {
    const nombre = String(d.nombre ?? "").trim().slice(0, 60);
    const veces = d.veces_semana ?? null, momento = d.momento ?? null;
    if (!nombre || !Number.isInteger(d.minutos) || d.minutos < 1 || d.minutos > 1440 ||
        (veces !== null && (!Number.isInteger(veces) || veces < 1 || veces > 7)) ||
        (momento !== null && !["manana", "tarde", "noche"].includes(momento))) {
      throw new ErrorPedido("Actividad inválida");
    }
    return { tipo, datos: { nombre, minutos: d.minutos, veces_semana: veces, momento } };
  }
  if (tipo === "quitar_actividad") {
    if (!Number.isInteger(d.id) || d.id <= 0) throw new ErrorPedido("Acción inválida");
    return { tipo, datos: { id: d.id } };
  }
  if (tipo === "bloque") {                     // v3.21: horario fijo desde el celular
    const dias = Array.isArray(d.dias) ? [...new Set(d.dias)] : [];
    const titulo = String(d.titulo ?? "").trim().slice(0, 80);
    // v3.22: categoría opcional (un celular sin actualizar no la manda: la laptop la deduce del título)
    if (d.categoria !== undefined && !["trabajo", "clase", "otro"].includes(d.categoria)) throw new ErrorPedido("Bloque inválido");
    if (!dias.length || dias.some((x) => !Number.isInteger(x) || x < 0 || x > 6) || !esHora(d.inicio) || !esHora(d.fin) ||
        d.inicio >= d.fin || !titulo || !Number.isInteger(d.traslado ?? 0) || (d.traslado ?? 0) < 0 || (d.traslado ?? 0) > 240) {
      throw new ErrorPedido("Bloque inválido");
    }
    const datos = { dias: dias.sort((x, y) => x - y), inicio: d.inicio, fin: d.fin, titulo, traslado: d.traslado ?? 0 };
    if (d.categoria !== undefined) datos.categoria = d.categoria;
    return { tipo, datos };
  }
  if (tipo === "traslado_bloque") {            // v3.25: minutos de ida y de vuelta (null = vuelta igual que la ida)
    const minutos = (x) => Number.isInteger(x) && x >= 0 && x <= 240;
    const datos = { id: d.id };
    if (d.ida !== undefined) datos.ida = d.ida;
    if (d.vuelta !== undefined) datos.vuelta = d.vuelta;
    if (!Number.isInteger(d.id) || d.id <= 0 || (datos.ida === undefined && datos.vuelta === undefined) ||
        (datos.ida !== undefined && !minutos(datos.ida)) || (datos.vuelta !== undefined && datos.vuelta !== null && !minutos(datos.vuelta))) {
      throw new ErrorPedido("Acción inválida");
    }
    return { tipo, datos };
  }
  if (tipo === "categoria_bloque") {           // v3.23: Trabajo · Clase · Otro desde el celular
    if (!Number.isInteger(d.id) || d.id <= 0 || !["trabajo", "clase", "otro"].includes(d.categoria)) {
      throw new ErrorPedido("Acción inválida");
    }
    return { tipo, datos: { id: d.id, categoria: d.categoria } };
  }
  if (tipo === "quitar_bloque") {
    if (!Number.isInteger(d.id) || d.id <= 0) throw new ErrorPedido("Acción inválida");
    return { tipo, datos: { id: d.id } };
  }
  if (tipo === "perfil") {
    const datos = {};
    if (d.despertar !== undefined) datos.despertar = d.despertar;
    if (d.dormir !== undefined) datos.dormir = d.dormir;
    if (d.meta_estudio !== undefined) datos.meta_estudio = d.meta_estudio;
    for (const k of ["rutina", "descanso_trabajo", "descanso_clase"]) if (d[k] !== undefined) datos[k] = d[k];   // v3.25
    const minutosMal = ["rutina", "descanso_trabajo", "descanso_clase"]
      .some((k) => datos[k] !== undefined && (!Number.isInteger(datos[k]) || datos[k] < 0 || datos[k] > 240));
    if (!Object.keys(datos).length || [datos.despertar, datos.dormir].some((h) => h !== undefined && !esHora(h)) || minutosMal ||
        (datos.meta_estudio !== undefined && (!Number.isInteger(datos.meta_estudio) || datos.meta_estudio < 0 || datos.meta_estudio > 1440))) {
      throw new ErrorPedido("Perfil inválido");
    }
    return { tipo, datos };
  }
  if (tipo === "habito") {                     // v3.28: hábito nuevo desde el celular
    const nombre = String(d.nombre ?? "").trim().slice(0, 60);
    const dias = Array.isArray(d.dias) ? [...new Set(d.dias)] : [];
    const hora = d.hora ?? null;
    if (!nombre || !dias.length || dias.some((x) => !Number.isInteger(x) || x < 0 || x > 6) || (hora !== null && !esHora(hora)) ||
        (d.creado !== undefined && !esDia(d.creado))) {
      throw new ErrorPedido("Hábito inválido");
    }
    const datos = { nombre, dias: dias.sort((x, y) => x - y), hora };
    if (d.creado !== undefined) datos.creado = d.creado;
    return { tipo, datos };
  }
  if (tipo === "persona") {                    // v3.29.2: ideas de regalo y años (ver comun/importantes.js)
    const nombre = String(d.nombre ?? "").trim().slice(0, 40), datos = { nombre, op: d.op };
    const texto = String(d.texto ?? "").trim().slice(0, 120), anio = d.anio ?? null;
    if (!nombre || !["idea", "quitar", "dada", "anio"].includes(d.op) || (d.op !== "anio" && !texto) ||
        (d.op === "anio" && !["cumple", "aniversario"].includes(d.clase)) ||
        (anio !== null && (!Number.isInteger(anio) || anio < 1900 || anio > 2200))) {
      throw new ErrorPedido("Acción inválida");
    }
    if (d.op === "anio") Object.assign(datos, { clase: d.clase, anio });
    else { datos.texto = texto; if (d.op === "dada") datos.anio = anio; }
    return { tipo, datos };
  }
  if (tipo === "cita") {                       // v3.29.3: gustos, presupuesto y citas planeadas (ver comun/citas.js)
    if (d.op === "prefs") return { tipo, datos: { op: "prefs", prefs: limpiarPrefs(d.prefs) } };
    if (d.op === "quitar" && esMomento(d.inicio)) return { tipo, datos: { op: "quitar", inicio: d.inicio } };
    const c = d.cita, textos = (x, n) => Array.isArray(x) && x.length <= n && x.every((y) => typeof y === "string" && y.trim() && y.length <= 160);
    if (d.op !== "agregar" || !esMomento(c?.inicio) || typeof c.titulo !== "string" || !c.titulo.trim() || c.titulo.length > 60 ||
        !textos(c.pasos, 5) || !c.pasos.length || c.pasos.some((p) => !/^\d{2}:\d{2} /.test(p)) || !textos(c.antes, 2) ||
        !Number.isInteger(c.costo) || c.costo < 0 || typeof c.sorpresa !== "boolean") {
      throw new ErrorPedido("Cita inválida");
    }
    return { tipo, datos: { op: "agregar", cita: { titulo: c.titulo.trim(), inicio: c.inicio, pasos: c.pasos, costo: c.costo, antes: c.antes, sorpresa: c.sorpresa } } };
  }
  if (tipo === "quitar_habito") return { tipo, datos: refHabito(d) };
  if (tipo === "marca_habito") {
    if (!esDia(d.dia) || typeof (d.hecho ?? true) !== "boolean") throw new ErrorPedido("Acción inválida");
    return { tipo, datos: { ...refHabito(d), dia: d.dia, hecho: d.hecho ?? true } };
  }
  if (tipo === "editar_habito") {              // v3.29.1: solo viaja lo que cambió, y el día en que lo cambiaste
    const c = d.cambios && typeof d.cambios === "object" ? d.cambios : {}, cambios = {};
    if (c.nombre !== undefined) cambios.nombre = String(c.nombre).trim().slice(0, 60);
    if (c.dias !== undefined) cambios.dias = Array.isArray(c.dias) ? [...new Set(c.dias)].sort((x, y) => x - y) : [];
    if (c.hora !== undefined) cambios.hora = c.hora;
    if (c.en_libres !== undefined) cambios.en_libres = c.en_libres;
    if (!Object.keys(cambios).length || !esDia(d.dia) || cambios.nombre === "" || (cambios.hora ?? null) !== null && !esHora(cambios.hora) ||
        (cambios.dias && (!cambios.dias.length || cambios.dias.some((x) => !Number.isInteger(x) || x < 0 || x > 6))) ||
        !["undefined", "boolean"].includes(typeof cambios.en_libres)) {
      throw new ErrorPedido("Hábito inválido");
    }
    return { tipo, datos: { ...refHabito(d), cambios, dia: d.dia } };
  }
  if (tipo === "sugerida") {
    const tarea = String(d.tarea ?? "");
    const actividad = d.actividad_id ?? null;
    if (!/^[\w-]{8,64}$/.test(tarea) || (actividad !== null && (!Number.isInteger(actividad) || actividad <= 0))) {
      throw new ErrorPedido("Acción inválida");
    }
    return { tipo, datos: { tarea, actividad_id: actividad } };
  }
  throw new ErrorPedido("Tipo de acción desconocido");
}

function validarCambio(c) {
  const id = String(c?.id ?? "");
  if (!/^[\w-]{8,64}$/.test(id)) throw new ErrorPedido("Cambio con id inválido");
  const t = validar({ titulo: c.titulo, fecha: c.fecha, repeticion: c.repeticion,
                     tipo: TIPOS_VALIDOS.has(c.tipo) ? c.tipo : undefined, anticipacion: c.anticipacion,
                     duracion: c.duracion }, null, true);
  const actualizada = Number(c.actualizada);
  if (!Number.isInteger(actualizada) || actualizada <= 0 || actualizada > Date.now() + 86400000) {
    throw new ErrorPedido("Cambio con fecha de modificación inválida");
  }
  const estado = c.estado === "hecha" ? "hecha" : "pendiente";
  const creada = desdeTexto(String(c.creada || "")) ? String(c.creada) : t.fecha;
  const completada = c.completada && desdeTexto(String(c.completada)) ? String(c.completada) : null;
  const avisoPrevio = c.aviso_previo && desdeTexto(String(c.aviso_previo)) ? String(c.aviso_previo) : null;
  return { id, ...t, estado, creada, completada, actualizada, borrada: c.borrada ? 1 : 0, aviso_previo: avisoPrevio };
}

// ------------------------------------------------------------ notificaciones
async function accionDeNotificacion({ id, fecha, accion, firma, nombre }, env) {
  if (!["hecho", "posponer", "manana", "lo_hago", "luego", "habito"].includes(accion) ||
      !(await accionValida(env, id, fecha, accion, firma))) {
    return json({ error: "Firma inválida" }, 403);
  }
  const almacen = new Almacen(env.DB);
  if (accion === "habito") {                       // v3.28: «✓ Hecho» del aviso de un hábito (id = hábito, fecha = día)
    const habito = Number(id);
    if (!Number.isInteger(habito) || habito <= 0 || !esDia(fecha)) return json({ error: "Acción inválida" }, 400);
    await almacen.agregarAccion("marca_habito", { id: habito, dia: fecha, hecho: true });
    return json({ ok: true, mensaje: `✓ ${String(nombre || "Hábito").slice(0, 60)}` });
  }
  if (accion === "lo_hago" || accion === "luego") return accionDeSugerencia(almacen, env, id, fecha, accion, nombre);
  const tarea = await almacen.obtener(id);
  if (!tarea || tarea.estado !== "pendiente" || tarea.fecha !== fecha) {
    return json({ ok: true, mensaje: "Esa tarea ya estaba resuelta." });      // botón de una notificación vieja
  }
  const ahora = ahoraDe(env);
  if (accion === "hecho") {
    const r = await almacen.completar(id, ahora, fecha);
    return json({ ok: true, mensaje: r?.yaResuelta ? "Esa tarea ya estaba resuelta." : `✓ ${tituloVisible(tarea.titulo)}` });
  }
  if (accion === "manana") {                       // v3.26: el botón del último re-aviso
    const nueva = aManana(desdeTexto(tarea.fecha), ahora);
    await almacen.reprogramar(id, aTexto(nueva));
    return json({ ok: true, mensaje: `Mañana a las ${hhmm(nueva)}: ${tituloVisible(tarea.titulo)}` });
  }
  await almacen.posponer(id, 10, ahora);
  return json({ ok: true, mensaje: `+10 min: ${tituloVisible(tarea.titulo)}` });
}

/** Botones de la notificación de hueco libre. id = cuándo empezó el hueco; que = "estudio" o id de actividad. */
async function accionDeSugerencia(almacen, env, id, que, accion, nombre) {
  const ahora = ahoraDe(env);
  const quien = String(nombre || "").slice(0, 60) || (que === "estudio" ? "Estudiar" : "tu actividad");
  if (accion === "luego") {
    const cuando = aTexto(sumarMinutos(ahora, minutosMasTarde(env)));
    await almacen.guardarAjuste("hueco_pospuesto", { cuando, que });
    return json({ ok: true, mensaje: `⏰ Te lo vuelvo a proponer desde las ${cuando.slice(11)} si estás libre.` });
  }
  if (que === "estudio") return json({ ok: true, mensaje: "📚 ¡A estudiar! Abre el modo estudio en la laptop y cuenta." });
  const actividad = Number(que);
  if (!Number.isInteger(actividad) || actividad <= 0) return json({ error: "Acción inválida" }, 400);
  await almacen.agregarAccion("hecha", { actividad_id: actividad, dia: isoDia(ahora) });
  return json({ ok: true, mensaje: `💪 ¡Vamos! Cuento ${quien} como hecho hoy.` });
}

const vapidDe = (env) => ({ publica: env.VAPID_PUBLICA, privada: env.VAPID_PRIVADA,
  contacto: env.CONTACTO_PUSH || "https://github.com/miguelalonsoab-code/Lancelot" });

/**
 * Envía a todos los celulares suscritos. Devuelve { enviadas, intentos }.
 * Borra las suscripciones muertas: 404/410 (el celular ya no existe) y 401/403 (fue creada con otras
 * claves de notificación, así que nunca más va a funcionar: la app se vuelve a suscribir sola al abrirse).
 */
async function enviarATodos(env, almacen, datos, firmas = new Map()) {
  if (!env.VAPID_PUBLICA || !env.VAPID_PRIVADA) return { enviadas: 0, intentos: 0 };
  const suscripciones = await almacen.suscripciones();
  const estados = await Promise.all(suscripciones.map((s) => enviar(s, datos, vapidDe(env), firmas).catch(() => 0)));
  let enviadas = 0;
  for (const [i, estado] of estados.entries()) {
    if ([401, 403, 404, 410].includes(estado)) await almacen.borrarSuscripcion(suscripciones[i].endpoint);
    else if (estado >= 200 && estado < 300) enviadas++;
    else console.warn("push no entregado", estado);
  }
  return { enviadas, intentos: suscripciones.length };
}

/** "falta 1 semana · dom 15/11 09:00" */
const textoPrevio = (f, ahora, t, personas) => {
  const faltan = describirFaltan(f, ahora);
  const detalle = t.repeticion === "anual" ? detalleAviso(t.titulo, personas, f, Math.round((soloFecha(f) - soloFecha(ahora)) / 86400000)) : "";
  return `${faltan.charAt(0).toUpperCase()}${faltan.slice(1)} · ${DIAS_CORTOS[diaSemana(f)]} ${ddmm(f)} ${hhmm(f)}` +
    (detalle && `\n${detalle}`);
};

/** Lo que corre cada minuto. */
async function avisarVencidas(env) {
  const almacen = new Almacen(env.DB);
  const ahora = ahoraDe(env);
  await almacen.adelantarRepetitivasOlvidadas(ahora);
  await almacen.cerrarEventosPasados(ahora);
  const puedeAvisar = Boolean(env.VAPID_PUBLICA && env.VAPID_PRIVADA) && (await almacen.contarSuscripciones()) > 0;
  const hace10min = aTexto(sumarMinutos(ahora, -10));
  const firmas = new Map();
  let intentos = 0;
  // Plan gratuito: 10 ms de CPU por ejecución y cifrar una notificación cuesta ~1,5 ms.
  // Por eso hay un tope de envíos por minuto; lo que no alcance, sale al minuto siguiente.
  for (const t of await almacen.porAvisar(ahora, 5)) {
    if (!puedeAvisar) { await almacen.marcarAvisada(t.id, t.fecha); continue; }   // nadie a quien avisar
    if (intentos >= MAX_ENVIOS_POR_MINUTO) break;
    const r = await enviarATodos(env, almacen, await avisoDeTarea(env, t, ["hecho", "posponer"]), firmas);
    intentos += r.intentos;
    // Una sola notificación por ocurrencia. Si no llegó a ningún celular (Google caído, sin internet),
    // se reintenta cada minuto durante 10 minutos.
    if (r.enviadas > 0 || t.fecha <= hace10min) {
      await almacen.marcarAvisada(t.id, t.fecha);
      // v3.26: si el aviso salió tarde (+10 o +30 ya pasaron), esas marcas cuentan como hechas: no llega un re-aviso
      // pegado al primero
      const pasados = reavisoPendiente(desdeTexto(t.fecha), null, ahora);
      if (pasados) await almacen.marcarReaviso(t.id, t.fecha, registroReaviso(desdeTexto(t.fecha), pasados));
    }
  }
  // Avisos anticipados de eventos ("📅 Aniversario · falta 1 semana"). Un solo intento: si no llegó,
  // el próximo aviso (o el del mismo día) lo cubre.
  const conGracia = sumarMinutos(ahora, -MINUTOS_GRACIA_PREVIO);
  const previos = await almacen.porAvisarAntes(conGracia, zonaDe(env), horaAvisoDe(env));
  // v3.29.2: a un cumpleaños se le suma cuántos cumple y cuántas ideas de regalo tienes (nunca cuáles)
  const { personas } = previos.length ? combinar(await almacen.contexto(), await almacen.acciones()) : { personas: [] };
  for (const { tarea: t } of previos) {
    if (puedeAvisar) {
      if (intentos >= MAX_ENVIOS_POR_MINUTO) break;
      const r = await enviarATodos(env, almacen, {
        tipo: "previo", id: t.id, titulo: `📅 ${tituloVisible(t.titulo)}`, cuerpo: textoPrevio(desdeTexto(t.fecha), ahora, t, personas),
      }, firmas);
      intentos += r.intentos;
    }
    await almacen.marcarAvisoPrevio(t.id, ahora);
  }
  if (puedeAvisar && intentos < MAX_ENVIOS_POR_MINUTO) intentos += await avisarDespertar(env, almacen, ahora, firmas);
  if (puedeAvisar && intentos < MAX_ENVIOS_POR_MINUTO) intentos += await reavisar(env, almacen, ahora, firmas, intentos);
  if (puedeAvisar && intentos < MAX_ENVIOS_POR_MINUTO) intentos += await avisarRevision(env, almacen, ahora, firmas);
  if (puedeAvisar && intentos < MAX_ENVIOS_POR_MINUTO) intentos += await avisarHabitos(env, almacen, ahora, firmas);
  if (puedeAvisar && intentos < MAX_ENVIOS_POR_MINUTO) await avisarHueco(env, almacen, ahora, firmas);
}

// ------------------------------------------------------------ insistencia (v3.26)
/** Los datos de la tarea para la notificación, con sus dos botones firmados. */
async function avisoDeTarea(env, t, botones, extra = {}) {
  const firmas = {};
  for (const b of botones) firmas[b] = await firmarAccion(env, t.id, t.fecha, b);
  return { tipo: "tarea", evento: t.tipo === "evento", id: t.id, titulo: tituloVisible(t.titulo), fecha: t.fecha,
           hora: hhmm(desdeTexto(t.fecha)), firmas, ...extra };
}

/** Horario, rutina y descansos (lo que sabe la laptop) para decidir si ahora conviene callarse. */
async function tranquiloAhora(almacen, ahora) {
  const base = await almacen.contexto();
  const ctx = combinar(base, await almacen.acciones());
  const p = ctx.perfil;
  return { base, ctx, tranquilo: momentoTranquilo(ahora, ctx.horario, ctx.excepciones,
    pausasDe(ctx, conHora(ahora, 0, 0)), p.despertar, p.dormir) };
}

/**
 * Vuelve a avisar de las tareas que siguen pendientes: a los +10 y +30 min (comun/insistencia.js). No insiste de
 * noche, en el trabajo, en clase, en la rutina ni en el descanso: espera a que termines (si pasaron las dos
 * marcas, llega UN solo aviso). En el último, «+10 min» se cambia por «Mañana». Un solo intento por re-aviso.
 * Se apaga desde la laptop: INSISTIR = False en config.py. Devuelve cuántos envíos intentó.
 */
async function reavisar(env, almacen, ahora, firmas, yaIntentados) {
  const tareas = await almacen.porReavisar(ahora, LIMITE_REAVISO);
  if (!tareas.length) return 0;
  const { base, tranquilo } = await tranquiloAhora(almacen, ahora);
  if (base?.perfil?.insistir === false || tranquilo) return 0;
  let intentos = 0;
  for (const t of tareas) {
    const fecha = desdeTexto(t.fecha);
    const n = reavisoPendiente(fecha, t.reaviso, ahora);
    if (n === null) continue;
    if (yaIntentados + intentos >= MAX_ENVIOS_POR_MINUTO) break;
    const ultimo = esUltimoReaviso(n);
    const r = await enviarATodos(env, almacen,
      await avisoDeTarea(env, t, ["hecho", ultimo ? "manana" : "posponer"], { reaviso: n, ultimo }), firmas);
    intentos += r.intentos;
    await almacen.marcarReaviso(t.id, t.fecha, registroReaviso(fecha, n));
  }
  return intentos;
}

const MINUTOS_GRACIA_REVISION = 5;   // si la laptop ya te lo mostró (estabas frente a ella), aquí no se repite

/**
 * Repaso de pendientes: al terminar la rutina, al terminar el descanso después del trabajo y una hora antes de
 * dormir. Solo si hay algo pendiente (vencidas o lo que queda de hoy). Cada uno, una vez al día: lo que ya
 * salió se guarda en el ajuste 'revision_avisada' y la laptop sube los suyos en el contexto.
 * Se apaga desde la laptop: REPASO_EN_CELULAR = False en config.py.
 */
async function avisarRevision(env, almacen, ahora, firmas) {
  const { base, ctx, tranquilo } = await tranquiloAhora(almacen, ahora);
  if (!base?.perfil?.despertar || base.perfil.avisar_revision === false) return 0;
  const p = ctx.perfil;
  const dia = conHora(ahora, 0, 0), hoy = isoDia(dia);
  const deHoy = (r) => (r?.dia === hoy && Array.isArray(r.claves) ? r.claves : []);
  const propio = await almacen.leerAjuste("revision_avisada");
  const hechas = new Set([...deHoy(propio), ...deHoy(base.revision_avisada)]);
  const momentos = momentosRevision(dia, ctx.horario, ctx.excepciones, p.despertar, p.dormir,
    p.minutos_para_arrancar ?? 30, p.descanso_trabajo ?? 30);
  const clave = revisionPendiente(momentos, hechas, sumarMinutos(ahora, -MINUTOS_GRACIA_REVISION), tranquilo);
  if (!clave) return 0;
  await almacen.guardarAjuste("revision_avisada", { dia: hoy, claves: [...deHoy(propio), clave] });  // un intento
  const resumen = resumenPendientes(await almacen.pendientes(), ahora, clave);
  if (!resumen) return 0;                                  // nada pendiente: nada de ruido
  const r = await enviarATodos(env, almacen, { tipo: "revision", id: `${hoy}-${clave}`, titulo: resumen[0],
                                               cuerpo: resumen[1] }, firmas);
  return r.intentos;
}

// ------------------------------------------------------------ IA de respaldo (v3.28.2)
/** Cuenta un pedido a la IA (aunque falle: es un intento) y devuelve cuántos quedan hoy. Error si no hay IA o se acabaron. */
async function gastarPedidoIa(env, almacen, ahora) {
  if (!env.AI && !env.IA_FALSA) throw new ErrorPedido("La IA no está activada en tu servidor: corre «npm run configurar».", 503);
  const hoy = isoDia(ahora);
  const uso = await almacen.leerAjuste("ia_uso");
  const usadas = uso?.dia === hoy && Number.isInteger(uso.n) ? uso.n : 0;
  if (usadas >= LIMITE_IA_DIA) throw new ErrorPedido("Hoy ya le pregunté mucho a la IA. Mañana vuelve a estar.", 429);
  await almacen.guardarAjuste("ia_uso", { dia: hoy, n: usadas + 1 });
  return LIMITE_IA_DIA - usadas - 1;
}

/**
 * v3.29.3: POST /api/citas { desde, hasta, prefs, ya, motivo } → { planes, restantes }. No anota nada: eliges tú.
 * Sin planes que sirvan responde 502, y la laptop o el celular ponen los de base.
 */
async function proponerCitas(cuerpo, env, almacen, ahora) {
  const rato = leerRato(cuerpo);
  if (!rato || rato.hasta <= ahora) return json({ error: "Ese rato no sirve para una cita." }, 400);
  const prefs = limpiarPrefs(cuerpo.prefs), { ya } = limpiarPrefs({ ya: cuerpo.ya });
  const motivo = ["cumpleaños", "aniversario"].includes(cuerpo.motivo) ? cuerpo.motivo : "";
  const restantes = await gastarPedidoIa(env, almacen, ahora);
  let salida;
  try {
    salida = env.IA_FALSA ? respuestaFalsa(env.IA_FALSA, `cita ${cuerpo.desde}`)
      : await preguntarIa((modelo, pedido) => env.AI.run(modelo, pedido), mensajesCitas({ prefs, ...rato, ya, motivo }), env.MODELO_IA,
        { max_completion_tokens: 900, temperature: 0.8 });
  } catch (e) {
    console.error("IA (citas):", e?.message || e);
    return json({ error: "La IA no respondió. Inténtalo en un rato." }, 502);
  }
  const planes = leerPlanes(salida, { ...rato, maximo: prefs.maximo });
  return planes.length ? json({ planes, restantes }) : json({ error: "La IA no propuso nada que calce." }, 502);
}

/**
 * {texto} → {frase, restantes}: la IA reescribe lo que el intérprete no entendió como una frase que sí entiende
 * (frase = null si no era un recordatorio ni un comando). No guarda nada: la laptop o el celular ponen la frase en
 * el campo de texto y tú confirmas. Lleva la cuenta del día en el ajuste 'ia_uso' (tope LIMITE_IA_DIA).
 */
async function entenderConIa(cuerpo, env, almacen, ahora) {
  const texto = typeof cuerpo?.texto === "string" ? cuerpo.texto.trim().replace(/\s+/g, " ") : "";
  if (!texto || texto.length > MAX_TEXTO_IA) return json({ error: "Texto inválido" }, 400);
  const restantes = await gastarPedidoIa(env, almacen, ahora);
  let salida;
  try {
    salida = env.IA_FALSA ? respuestaFalsa(env.IA_FALSA, texto)
      : await preguntarIa((modelo, pedido) => env.AI.run(modelo, pedido), mensajesIa(texto, ahora), env.MODELO_IA);
  } catch (e) {
    console.error("IA:", e?.message || e);
    return json({ error: "La IA no respondió. Inténtalo en un rato." }, 502);
  }
  let frase = limpiarRespuesta(salida);
  if (frase && esPrivado(interpretar(texto, ahora).titulo) && !esPrivado(interpretar(frase, ahora).titulo)) frase = `sorpresa: ${frase}`;   // v3.29.3
  if (frase && frase.toLowerCase() === texto.toLowerCase()) return json({ frase: null, restantes });
  return json({ frase, restantes });
}

// ------------------------------------------------------------ hábitos (v3.28)
const MINUTOS_GRACIA_HABITO = 5;     // si la laptop ya te lo preguntó (estabas frente a ella), aquí no se repite

/**
 * A la hora de cada hábito (si no lo marcaste): «¿Ya te lavaste los dientes?» con «✓ Hecho». Uno por minuto y
 * una vez al día por hábito: lo que ya salió se guarda en el ajuste 'habitos_avisados' y la laptop sube los suyos.
 * Espera unos minutos para que la laptop, si está prendida, te lo diga primero. Devuelve cuántos envíos intentó.
 */
async function avisarHabitos(env, almacen, ahora, firmas) {
  const base = await almacen.contexto();
  if (!base?.habitos?.length) return 0;
  if ((await almacen.leerAjuste("habitos_celular"))?.activo === false) return 0;      // v3.29.1: los apagaste ahí
  const ctx = combinar(base, await almacen.acciones());
  const hoy = isoDia(ahora);
  const propio = await almacen.leerAjuste("habitos_avisados");
  const deHoy = propio?.dia === hoy && Array.isArray(propio.claves) ? propio.claves : [];
  const avisados = new Set([...deHoy, ...(Array.isArray(base.habitos_avisados) ? base.habitos_avisados : [])]);
  const con_id = ctx.habitos.filter((h) => Number.isInteger(h.id));
  const conGracia = sumarMinutos(ahora, -MINUTOS_GRACIA_HABITO);
  const libre = esDiaLibre(conHora(ahora, 0, 0), ctx.horario, ctx.excepciones);        // v3.29.1
  const [h] = avisosPendientes(con_id, ctx.marcas, ahora, avisados, undefined, libre)
    .filter((x) => conHora(ahora, ...x.hora.split(":").map(Number)) <= conGracia);
  if (!h) return 0;
  await almacen.guardarAjuste("habitos_avisados", { dia: hoy, claves: [...deHoy, claveAviso(h, ahora)] });  // un intento
  const [titulo, cuerpo] = textoAviso(h);
  const r = await enviarATodos(env, almacen, { tipo: "habito", id: String(h.id), fecha: hoy, titulo, cuerpo,
    nombre: h.nombre, firmas: { habito: await firmarAccion(env, String(h.id), hoy, "habito") } }, firmas);
  return r.intentos;
}

// ------------------------------------------------------------ despertar (v3.25)
const MINUTOS_PARA_DESPERTAR = 10;   // si el cron se atrasó o el servidor estuvo caído, hasta 10 min después

/**
 * A tu hora de despertar: «Buenos días, Miguel. Son las 05:30. Levántate, toma agua, aséate y desayuna…».
 * Una vez por día (ajuste 'despertar_avisado'). Se apaga desde la laptop: AVISO_DESPERTAR_EN_CELULAR = False.
 * Devuelve cuántos envíos intentó (para el tope por minuto).
 */
async function avisarDespertar(env, almacen, ahora, firmas) {
  const base = await almacen.contexto();
  if (!base?.perfil?.despertar || base.perfil.avisar_despertar === false) return 0;
  const ctx = combinar(base, await almacen.acciones());
  const p = ctx.perfil;
  const inicio = conHora(ahora, ...p.despertar.split(":").map(Number));
  if (ahora < inicio || ahora >= sumarMinutos(inicio, MINUTOS_PARA_DESPERTAR)) return 0;
  const hoy = isoDia(ahora);
  if ((await almacen.leerAjuste("despertar_avisado")) === hoy) return 0;
  await almacen.guardarAjuste("despertar_avisado", hoy);                 // un solo intento, llegue o no
  const [titulo, cuerpo] = avisoDespertar(p.despertar, p.minutos_para_arrancar ?? 30, p.nombre || "");
  const r = await enviarATodos(env, almacen, { tipo: "despertar", id: hoy, titulo, cuerpo }, firmas);
  return r.intentos;
}

// ------------------------------------------------------------ hueco libre (v3.20)
const MINUTOS_GRACIA_HUECO = 5;      // si la laptop te lo ofreció (estabas frente a ella), aquí no se repite
const MINUTOS_PARA_SUGERIR = 20;     // si el hueco empezó hace más, ya no se avisa
// «⏰ Más tarde» en la notificación (v3.21). Opcional en "vars" de wrangler.jsonc: MINUTOS_MAS_TARDE.
const minutosMasTarde = (env) => (/^\d{1,3}$/.test(env.MINUTOS_MAS_TARDE || "") ? Number(env.MINUTOS_MAS_TARDE) : 60);

/**
 * Al empezar un hueco libre (saliste del trabajo, terminó una clase) te propone qué hacer, con la misma
 * lógica que la laptop y el celular (comun/horario.js, comun/recomendador.js). Una vez por hueco.
 * Espera unos minutos: si la laptop ya te lo dijo en la burbuja, sube 'hueco_avisado' y aquí se calla.
 * Se apaga desde la laptop: SUGERENCIAS_EN_CELULAR = False en config.py.
 */
async function avisarHueco(env, almacen, ahora, firmas) {
  const base = await almacen.contexto();
  if (!base || base.perfil?.avisar_huecos === false || !base.horario?.length) return;
  const ctx = combinar(base, await almacen.acciones());
  const dia = conHora(ahora, 0, 0);
  const tareas = await almacen.pendientes();
  if (await avisarPospuesto(env, almacen, ctx, tareas, dia, ahora, firmas)) return;
  const despertar = conHora(dia, ...ctx.perfil.despertar.split(":").map(Number));
  const inicio = huecos(dia, ctx.horario, ctx.perfil.despertar, ctx.perfil.dormir, null, 30, ctx.excepciones,
    [...tareas.filter((t) => t.duracion && t.fecha.startsWith(isoDia(dia)))
      .map((t) => [desdeTexto(t.fecha), sumarMinutos(desdeTexto(t.fecha), t.duracion), t.titulo]),
     ...pausasDe(ctx, dia)])                      // v3.25: tras la rutina y tras el descanso, no antes
    .map(([a]) => a)
    .find((a) => a > despertar && sumarMinutos(a, MINUTOS_GRACIA_HUECO) <= ahora && ahora < sumarMinutos(a, MINUTOS_PARA_SUGERIR));
  if (!inicio) return;
  const clave = aTexto(inicio);
  if (base.hueco_avisado === clave || (await almacen.leerAjuste("hueco_avisado")) === clave) return;
  await almacen.guardarAjuste("hueco_avisado", clave);       // se intenta una sola vez, llegue o no
  const plan = planDelDia(ctx, tareas, dia, ahora);
  const s = plan.sugerencias[0];
  if (!s || s.inicio > sumarMinutos(ahora, 30)) return;
  const hasta = horasLibres(ctx, tareas, dia, ahora, 1).find(([a, b]) => a <= s.inicio && s.inicio < b)?.[1] || s.fin;
  const que = s.clase === "estudio" ? "estudiar" : s.nombre;
  await enviarSugerencia(env, almacen, clave, s, "💡 Tienes un hueco libre",
    `Hasta las ${hhmm(hasta)}. ¿Qué tal ${que}? (${s.motivo})`, firmas);
}

/** La notificación con «✓ Lo hago» y «⏰ Más tarde» (v3.21). Cada botón lleva su firma (ver seguridad.js). */
async function enviarSugerencia(env, almacen, clave, s, titulo, cuerpo, firmas) {
  const que = claveSugerencia(s);
  return enviarATodos(env, almacen, {
    tipo: "hueco", id: clave, que, nombre: s.nombre, titulo, cuerpo,
    firmas: { lo_hago: await firmarAccion(env, clave, que, "lo_hago"), luego: await firmarAccion(env, clave, que, "luego") },
  }, firmas);
}

/** "estudio" o el id de la actividad: es lo que firma el botón (no se puede cambiar por otra cosa). */
const claveSugerencia = (s) => (s.clase === "estudio" || s.actividad_id === null ? "estudio" : String(s.actividad_id));

/**
 * «⏰ Más tarde» en la notificación: pasada MINUTOS_MAS_TARDE se vuelve a proponer lo mismo, si estás libre.
 * Si en ese momento estás ocupado, espera a que quedes libre (ese mismo día). Devuelve true si avisó.
 */
async function avisarPospuesto(env, almacen, ctx, tareas, dia, ahora, firmas) {
  const p = await almacen.leerAjuste("hueco_pospuesto");
  if (!p?.cuando) return false;
  if (p.cuando.slice(0, 10) !== isoDia(dia)) { await almacen.guardarAjuste("hueco_pospuesto", null); return false; }
  if (aTexto(ahora) < p.cuando) return false;
  const libre = horasLibres(ctx, tareas, dia, ahora, 1).find(([a, b]) => a <= ahora && ahora < b);
  if (!libre) return false;                                   // sigues ocupado: se intenta el minuto siguiente
  await almacen.guardarAjuste("hueco_pospuesto", null);
  const plan = planDelDia(ctx, tareas, dia, ahora);
  const s = plan.sugerencias.find((x) => claveSugerencia(x) === p.que) || sugerenciaDe(ctx, p.que, ahora);
  if (!s) return false;
  const que = s.clase === "estudio" ? "estudiar" : s.nombre;
  await enviarSugerencia(env, almacen, aTexto(ahora), s, "⏰ Lo dejaste para más tarde",
    `¿Ahora sí, ${que}? Estás libre hasta las ${hhmm(libre[1])}.`, firmas);
  return true;
}

function sugerenciaDe(ctx, que, ahora) {
  if (que === "estudio") return { nombre: "Estudiar", clase: "estudio", actividad_id: null, inicio: ahora };
  const a = ctx.actividades.find((x) => String(x.id) === que);
  return a ? { nombre: a.nombre, clase: "actividad", actividad_id: a.id, inicio: ahora } : null;
}
