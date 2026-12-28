/**
 * v3.28.2: IA de respaldo (Cloudflare Workers AI, incluida en el plan Free: 10.000 Neurons al día).
 *
 * La IA NO anota nada ni devuelve datos estructurados: solo REESCRIBE lo que escribiste como una frase que el
 * intérprete de Lancelot ya entiende («pagar el cable a fin de mes» → «pagar el cable el 31 de diciembre a las 9»).
 * Esa frase vuelve a la laptop o al celular, aparece en el campo de texto con su vista previa de siempre, y tú
 * decides con Enter. Así toda la validación sigue siendo el código de siempre, con sus pruebas.
 *
 * Aquí solo está la parte pura (sin red): armar los mensajes y limpiar la respuesta.
 */

// v3.29: Cloudflare retiró qwen3-30b-a3b el 20/11/2026 (responde 410, código 5028). Ahora hay una lista: si uno
// falla o lo retiran, se prueba el siguiente. ≈10 Neurons por pedido: con el tope de 150 al día sobra de lo gratis.
// Se puede poner otro primero, sin tocar el código, con la variable MODELO_IA en wrangler.jsonc.
export const MODELOS_IA = ["@cf/google/gemma-4-26b-a4b-it", "@cf/zai-org/glm-4.7-flash"];
export const LIMITE_IA_DIA = 150;     // muy por debajo de lo gratis: un tope por si algo se descontrola
export const MAX_TEXTO_IA = 200;
export const MAX_FRASE_IA = 200;

const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
  "noviembre", "diciembre"];

/** Formas de tarea que el intérprete entiende (comprobadas en las pruebas, en Python y en JS). */
export const FORMAS_TAREA = [
  "pagar el cable el 31 de diciembre a las 9",
  "llamar a mamá pasado mañana a las 7 de la noche",
  "revisar el correo el lunes a las 15:00",
  "comprar pan en 20 minutos",
  "regar las plantas todos los sábados a las 8",
  "sacar la basura todos los días a las 9 de la noche",
  "evento cena familiar el 24 de diciembre de 8 a 11 de la noche",
];

/** Un ejemplo por comando que vale la pena reescribir (cada uno se comprueba en las pruebas). */
export const FORMAS_COMANDO = [
  "¿Qué tengo para hoy?", "qué tengo vencido", "pasa las vencidas a mañana", "¿Cuándo estoy libre?",
  "¿Qué hago hoy?", "mi horario", "mis días libres", "El 1 de noviembre no trabajo", "modo estudio 50",
  "modo silencio", "quita el silencio", "resumen semanal", "mis hábitos",
  "nuevo hábito: lavarme los dientes todos los días a las 6", "ya me lavé los dientes", "borra el hábito de leer",
  "cambia el hábito de leer a las 9 de la noche", "ayer me lavé los dientes",
  "mis fechas importantes", "¿Cuándo es el cumpleaños de mamá?", "idea de regalo para mamá: una cartera",
  "planea una cita", "ya fui al gimnasio", "mis actividades", "Motívame", "¿Qué hora es?", "¿Qué sabes de mí?",
  "me despierto a las 6:30", "meta de estudio 120 minutos", "abre spotify",
];

const fechaLarga = (d) => `${DIAS[d.getUTCDay()]} ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]} de ${d.getUTCFullYear()}`;
const diaYMes = (d) => `el ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`;
const dos = (n) => String(n).padStart(2, "0");

/** El próximo `dia` de la semana (0 = domingo), sin contar hoy. `ahora` es la hora local guardada en UTC. */
function proximo(ahora, dia) {
  const d = new Date(ahora);
  d.setUTCDate(d.getUTCDate() + (((dia - d.getUTCDay() + 7) % 7) || 7));
  return d;
}

/**
 * Los mensajes para el modelo: instrucciones + ejemplos con fechas de verdad (calculadas desde hoy, para que el
 * modelo no tenga que hacer cuentas de calendario) + tu frase.
 */
export function mensajesIa(texto, ahora) {
  const finDeMes = new Date(Date.UTC(ahora.getUTCFullYear(), ahora.getUTCMonth() + 1, 0));
  const sabado = proximo(ahora, 6);
  const viernes = proximo(ahora, 5);
  const sistema = [
    "Eres el traductor de Lancelot, un asistente de recordatorios en español de Perú.",
    "Recibes lo que escribió la persona y lo reescribes como UNA frase corta que Lancelot entienda.",
    `Hoy es ${fechaLarga(ahora)} y son las ${dos(ahora.getUTCHours())}:${dos(ahora.getUTCMinutes())}.`,
    `Fin de mes es ${diaYMes(finDeMes)}. El próximo sábado es ${diaYMes(sabado)}. El próximo viernes es ${diaYMes(viernes)}.`,
    "",
    "Formas de recordatorio que entiende (qué + cuándo):",
    ...FORMAS_TAREA.map((f) => `- ${f}`),
    "",
    "Comandos que entiende (escríbelos tal cual, cambiando solo lo variable):",
    ...FORMAS_COMANDO.map((f) => `- ${f}`),
    "",
    "Reglas:",
    "- Conserva las palabras de la persona para el «qué»; no inventes tareas ni detalles.",
    "- Convierte lo vago en algo concreto: «a fin de mes» → la fecha de fin de mes; «en la tarde» → a las 4 de la " +
      "tarde; «en la noche» → a las 8 de la noche; «temprano» → a las 8; «el finde» → el sábado.",
    "- Si no dice la hora, usa las 9.",
    "- Si pregunta por algo que ningún comando hace, o no es un recordatorio ni un comando, responde NADA.",
    "- Responde SOLO la frase, en una línea, sin comillas ni explicaciones.",
  ].join("\n");
  const ejemplos = [
    ["recuérdame pagar el cable a fin de mes", `pagar el cable ${diaYMes(finDeMes)} a las 9`],
    ["llamar a mi vieja el finde en la tarde", `llamar a mi vieja ${diaYMes(sabado)} a las 4 de la tarde`],
    ["qué tengo pa hoy", "¿Qué tengo para hoy?"],
    ["cuando ando libre", "¿Cuándo estoy libre?"],
    ["ponme 50 min de estudio", "modo estudio 50"],
    ["jajaja qué onda", "NADA"],
  ];
  return [
    { role: "system", content: sistema },
    ...ejemplos.flatMap(([u, a]) => [{ role: "user", content: u }, { role: "assistant", content: a }]),
    { role: "user", content: texto },
  ];
}

/** El texto de la respuesta, venga como venga (los modelos de Workers AI no responden todos igual). */
export function textoDe(resultado) {
  if (typeof resultado === "string") return resultado;
  if (typeof resultado?.response === "string") return resultado.response;
  const choice = resultado?.choices?.[0];
  if (typeof choice?.message?.content === "string") return choice.message.content;
  if (typeof choice?.text === "string") return choice.text;
  return "";
}

/**
 * Le pregunta a la IA y devuelve su texto. `ejecutar(modelo, pedido)` es env.AI.run (o uno falso en las pruebas).
 * Prueba los modelos en orden: pasa al siguiente si da error (p. ej. lo retiraron) o si vino vacío.
 * Sin «pensar en voz alta»: para reescribir una frase solo gastaría Neurons y espacio de la respuesta.
 */
export async function preguntarIa(ejecutar, messages, preferido, opciones = {}) {
  const pedido = { messages, max_completion_tokens: 200, temperature: 0.1, chat_template_kwargs: { enable_thinking: false }, ...opciones };
  let error = null;
  for (const modelo of new Set([preferido, ...MODELOS_IA].filter(Boolean))) {
    try {
      const texto = textoDe(await ejecutar(modelo, pedido));
      if (texto.trim()) return texto;
      error = new Error(`${modelo}: respuesta vacía`);
    } catch (e) {
      error = e;
    }
    console.warn("IA:", modelo, error?.message || error);
  }
  throw error;
}

/**
 * Deja solo la frase: sin «pensamientos» (<think>…</think>), sin comillas, sin «Frase:», una sola línea.
 * Devuelve null si dijo NADA, si vino vacía o si es demasiado larga para ser una frase de Lancelot.
 */
export function limpiarRespuesta(salida) {
  let t = String(salida ?? "").replace(/<think>[\s\S]*?(?:<\/think>|$)/gi, "");
  t = t.split(/\r?\n/).map((l) => l.trim()).find((l) => l) || "";
  t = t.replace(/^(?:frase|respuesta|lancelot)\s*:\s*/i, "").replace(/^[-*•]\s*/, "");
  t = t.replace(/^["'«“`\s]+/, "").replace(/["'»”`.\s]+$/, "");      // comillas y punto final, en cualquier orden
  if (!t || /^nada\b/i.test(t) || t.length > MAX_FRASE_IA) return null;
  return t;
}

/**
 * Solo para las pruebas (variable IA_FALSA del entorno local): un JSON {texto: respuesta}; lo que no esté → NADA.
 * En Cloudflare nunca se define, así que siempre se usa la IA de verdad.
 */
export function respuestaFalsa(tabla, texto) {
  try {
    return JSON.parse(tabla)[texto] ?? "NADA";
  } catch {
    return "NADA";
  }
}
