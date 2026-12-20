"""
Configuración general del asistente.
Todo lo que quieras personalizar (nombre, colores, tiempos) está aquí,
para no tener que buscar valores sueltos dentro del código.
"""
import os
import sys
from pathlib import Path

# --- Identidad ---------------------------------------------------------------
NOMBRE_ASISTENTE = "Lancelot"           # cómo se llama (burbujas, notificaciones, voz)
NOMBRE_USUARIO = "Miguel"               # cómo te llama al avisarte
APP_ID_WINDOWS = "miguel.asistente.recordatorios"  # para que Windows agrupe sus notificaciones
VERSION = "3.28.2"                         # sale en el panel y en el instalador (súbela en cada versión)
MUTEX_WINDOWS = "LancelotEnEjecucion"   # el instalador lo busca para saber si Lancelot está abierto

# --- Rutas -------------------------------------------------------------------
# Si corre como Lancelot.exe (empaquetado con construir.py), sus datos viven en
# %LOCALAPPDATA%\Lancelot: así reconstruir el .exe nunca borra tus tareas.
# Si corre con "python main.py", usa la carpeta datos/ del proyecto, como siempre.
EMPAQUETADO = getattr(sys, "frozen", False)
CARPETA_PROYECTO = Path(__file__).resolve().parent
CARPETA_DATOS_EXE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / NOMBRE_ASISTENTE
CARPETA_DATOS = CARPETA_DATOS_EXE if EMPAQUETADO else CARPETA_PROYECTO / "datos"
# Recursos que vienen DENTRO del instalador (modelo de voz y voces Piper), junto a Lancelot.exe.
# Se usan solo si no los tienes ya en tu carpeta de datos. Con "python main.py" no hay.
CARPETA_RECURSOS = Path(sys.executable).parent / "recursos" if EMPAQUETADO else None
RUTA_BD = CARPETA_DATOS / "tareas.db"
RUTA_REGISTRO = CARPETA_DATOS / "lancelot.log"   # registro de eventos y errores
CARPETA_RESPALDOS = CARPETA_DATOS / "respaldos"  # copia diaria de tareas.db
RESPALDOS_A_CONSERVAR = 7
NIVEL_REGISTRO = "INFO"           # "DEBUG" también guarda lo que el oído reconoce de tu voz

# --- Tiempos -----------------------------------------------------------------
SEGUNDOS_ENTRE_REVISIONES = 10    # cada cuánto el núcleo revisa si algo venció
HORA_POR_DEFECTO = (9, 0)         # si dices "mañana" sin hora, se asume 09:00
MINUTOS_POSPONER = 10             # botón "+10 min" de la burbuja
HORA_DORMIR = 23                  # desde esta hora la cara se duerme si no hay nada pendiente
HORA_DESPERTAR = 6

# --- Actualizaciones -------------------------------------------------------------
# Repositorio de GitHub donde publicas las versiones ("usuario/repositorio"). Vacío = no busca.
# Debe ser PÚBLICO (o tener sus Releases en un repositorio público): ver README, "Actualizaciones".
REPO_ACTUALIZACIONES = "miguelalonsoab-code/Lancelot"
HORAS_ENTRE_BUSQUEDAS = 6

# --- Sincronización con el celular (Fase 2, etapa 3) -------------------------------
# "npm run configurar" (carpeta movil) crea nube.json en tu carpeta de datos con la dirección y la clave.
# Si no existe, Lancelot no sincroniza (funciona igual que antes).
NOMBRE_ARCHIVO_NUBE = "nube.json"
SEGUNDOS_ENTRE_SINCRONIZACIONES = 60
BUSCAR_ACTUALIZACIONES_EN_DESARROLLO = False   # con "python main.py" se actualiza con git pull

# --- Saludo del día ------------------------------------------------------------
SALUDO_ACTIVO = True              # el primer saludo del día con tus pendientes y tu racha
HORA_SALUDO = HORA_DESPERTAR      # no saluda antes de esta hora (laptop prendida toda la noche)
SALUDO_HABLADO = True             # además de la burbuja, lo dice en voz alta (salvo modo silencio)
SEGUNDOS_SALUDO = 20              # cuánto queda visible la burbuja del saludo

# --- Frases al dejar el mouse sobre la cara (v3.10) ----------------------------
# Si dejas el mouse quieto sobre la cara, te dice una frase (solo si no hay avisos ni modo estudio).
# Tus propias frases: frases.txt en la carpeta de datos (una por línea), o di «guarda esta frase: …».
FRASES_ACTIVAS = True
SEGUNDOS_MOUSE_PARA_FRASE = 1.5   # cuánto tiempo quieto encima antes de hablar
SEGUNDOS_ENTRE_FRASES = 120       # como mucho una frase cada 2 minutos (para que no canse)
SEGUNDOS_FRASE = 9                # cuánto queda visible
NOMBRE_ARCHIVO_FRASES = "frases.txt"
FRASES_HABLADAS = True            # además de mostrarla, la dice en voz alta (salvo modo silencio)

# --- Sugerencias (v3.15) --------------------------------------------------------------
# Con tus horas libres, tus actividades y tu meta de estudio, Lancelot te sugiere qué hacer.
# Pregúntale «¿qué hago hoy?» o «recomiéndame algo». Además, al EMPEZAR un hueco libre (sales del trabajo,
# terminó una clase) te propone lo que toca, una sola vez por hueco y solo si estás frente a la laptop.
SUGERENCIAS_AL_QUEDAR_LIBRE = True
MINUTOS_PARA_SUGERIR = 20         # si llegas a la laptop hasta 20 min después de quedar libre, todavía te avisa
MINUTOS_PARA_ARRANCAR = 30        # rutina de la mañana: nada se sugiere en los primeros 30 min tras despertar (v3.16)
#                                   (v3.25: es el valor inicial; cámbialo en la pestaña Perfil)
DESCANSO_TRABAJO = 30             # v3.25: descanso después del trabajo, desde que llegas (editable en Perfil)
DESCANSO_CLASE = 15               # v3.25: descanso después de una clase (editable en Perfil)
AVISO_DESPERTAR = True            # v3.25: a tu hora de despertar, la cara te ayuda a arrancar (si la laptop está prendida)
AVISO_DESPERTAR_EN_CELULAR = True  # v3.25: y el servidor te manda la misma notificación al celular
RECHAZOS_PARA_APRENDER = 2        # si dices "Ahora no" 2 veces a lo mismo en el mismo momento del día…
DIAS_QUE_RECUERDA_RECHAZOS = 21   # …durante 3 semanas no te lo sugiere en ese momento (mañana/tarde/noche)
SUGERENCIAS_EN_CELULAR = True     # el servidor también te avisa en el celular al quedar libre (v3.20)
# v3.26: insistencia. Si una tarea sigue pendiente, se vuelve a avisar a los +10 y +30 min (laptop y celular),
# nunca de noche, en el trabajo, en clase, en la rutina ni en el descanso (ver nucleo/insistencia.py).
INSISTIR = True
# Repaso de pendientes: al terminar la rutina (en la laptop, es el saludo), al terminar el descanso del trabajo
# y una hora antes de dormir. Solo si hay algo pendiente.
REPASO_PENDIENTES = True
MINUTOS_MAS_TARDE = 60            # «⏰ Más tarde»: te lo vuelve a proponer en 1 hora o en tu próximo hueco (v3.17)
# v3.28.1: si te alejas de la laptop (o la apagas) al menos este rato y vuelves, una sola burbuja con lo que
# venció mientras no estabas y los hábitos que se quedaron sin marcar, en vez de una fila de avisos.
RESUMEN_AL_VOLVER = True
MINUTOS_AUSENCIA_RESUMEN = 120
# v3.28.2: si escribes algo que Lancelot no entiende (una tarea sin fecha o una pregunta que no es comando), le
# pide a la IA de tu servidor (Cloudflare Workers AI) que lo reescriba; la frase queda en el campo y tú confirmas.
# Ese texto sale hacia Cloudflare: no escribas contraseñas ni datos de pacientes. False = nunca se usa.
IA_DE_RESPALDO = True

# --- Eventos (v3.10) ----------------------------------------------------------------
# Hora de los avisos anticipados ("📅 Aniversario · falta 1 semana"). Si la cambias, cambia también
# "HORA_AVISO_PREVIO": "HH:MM" dentro de "vars" en movil/wrangler.jsonc y ejecuta npm run configurar,
# para que el celular coincida (sin esa línea, el celular usa las 9:00).
HORA_AVISO_PREVIO = (9, 0)

# --- Apariencia de la cara ---------------------------------------------------
TAMANO_CARA = 150                 # diámetro en píxeles
FPS_ANIMACION = 30
MIRAR_AL_MOUSE = True             # v3.28.1: los ojos te siguen (el cursor) a cualquier distancia

COLORES = {
    "fondo_bisel": "#16181d",     # el "cuerpo" alrededor de la pantalla
    "pantalla": "#050608",        # la pantalla negra donde viven los ojos
    "ojos": "#f2f5f7",
    # El anillo cambia de color según el estado:
    "tranquilo": "#4fd1c5",       # nada pendiente para hoy
    "pendiente": "#f6c453",       # hay tareas para hoy
    "alerta": "#ff6b4a",          # algo venció y está esperando respuesta
    "feliz": "#5be37d",           # acabas de completar algo
    "dormido": "#3a4a6b",         # de noche y sin pendientes
    "evento": "#c9b8ff",          # avisos anticipados de eventos (aniversario, examen…)
    # Categorías del horario (v3.22; colores del sistema de diseño en la v3.23): el color de cada bloque.
    # No se usa naranja: en el sistema de diseño el naranja es "vencida/error".
    "bloque_trabajo": "#3460b8",  # azul medio (texto claro encima)
    "bloque_clase": "#b9a7ff",    # lavanda (texto oscuro encima)
    "bloque_otro": "#3a4254",     # gris pizarra oscuro (texto claro encima; más oscuro que trabajo)
    # Modo estudio
    "estudio": "#8b7cf6",         # enfocado (el anillo se va vaciando con el tiempo)
    "descanso": "#5be3c8",        # en descanso
    "esperando": "#8b7cf6",       # terminó el descanso, esperando que sigas
    "sospecha": "#ff9f43",        # detectó una distracción
    # Voz
    "escuchando": "#4fc3ff",      # esperando que le digas algo
}

# --- Modos -------------------------------------------------------------------
# Puedes renombrarlos: es solo el texto que se muestra.
NOMBRES_MODO = {
    "normal": "Normal",
    "estudio": "Modo estudio",
    "silencio": "Modo silencio",
}

# --- Pomodoro ----------------------------------------------------------------
MINUTOS_ENFOQUE = 25
MINUTOS_DESCANSO = 5
MINUTOS_DESCANSO_LARGO = 15
CICLOS_PARA_DESCANSO_LARGO = 4
META_ESTUDIO_DIARIO = 100         # minutos por día; se marca con una línea en el gráfico semanal

# --- Distracciones (solo durante el modo estudio) ----------------------------
# Se busca cada palabra en el TÍTULO de la ventana activa o en el nombre del programa.
# Nada se guarda ni se envía: solo se compara en el momento.
# Formato:  "texto a buscar": "nombre que se muestra"
DISTRACCIONES = {
    "youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram",
    "facebook": "Facebook", "netflix": "Netflix", "twitch": "Twitch",
    "reddit": "Reddit", "twitter": "Twitter / X", "prime video": "Prime Video",
    "disney+": "Disney+", "crunchyroll": "Crunchyroll",
    "steam.exe": "Steam", "epicgameslauncher": "Epic Games",
}
SEGUNDOS_DE_GRACIA = 60          # cuánto tiempo seguido en una distracción antes de avisar
MINUTOS_ENTRE_AVISOS_DISTRACCION = 5
SEGUNDOS_MENSAJE = 12            # cuánto dura visible una burbuja de aliento


# --- Voz: escuchar -------------------------------------------------------------
# Formas en que el reconocedor puede escribir el nombre. Si al probar (probar_voz.py)
# ves que te entiende otra cosa cuando dices "Lancelot" o "Lance", agrégala aquí.
PALABRAS_ACTIVACION = ["lancelot", "lance lot", "lanzelot", "lanselot", "lance", "lans", "lanz"]
SEGUNDOS_ESPERA_ORDEN = 7         # si solo dices "Lancelot", cuánto espera la orden
# Atajo para hablar sin decir el nombre: se pulsa una vez y hablas (termina al callarte)
ATAJO_HABLAR = "Ctrl+Alt+Espacio"
MODELO_VOSK = "vosk-model-small-es-0.42"
URL_MODELO_VOSK = "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
CARPETA_VOZ = CARPETA_DATOS / "voz"          # aquí se descarga el modelo (39 MB, una sola vez)

# --- Voz: hablar ---------------------------------------------------------------
# "auto": usa una voz Piper si pones un archivo .onnx (y su .onnx.json) en datos/voces/;
#         si no hay, usa las voces que trae Windows.
VOZ_MOTOR = "auto"                # "auto" | "piper" | "windows"
CARPETA_VOCES = CARPETA_DATOS / "voces"
VOZ_WINDOWS_PREFERIDA = ""        # parte del nombre de la voz de Windows, p. ej. "Sabina" o "Helena"
VOZ_VELOCIDAD = 1.0               # 1.0 normal · 1.2 más rápido · 0.9 más lento
HABLAR_RECORDATORIOS = True       # decir en voz alta las tareas cuando vencen
HABLAR_MENSAJES_ESTUDIO = True    # decir los mensajes de fin de pomodoro, descanso, distracción

# --- Apps y páginas extra para "abre ..." -----------------------------------------
# Lo que está en tu menú Inicio se encuentra solo. Aquí van páginas web o apodos:
#   "apodo": "https://pagina.com"            -> abre la página
#   "apodo": "Nombre de la app en el menú"   -> apodo de esa app, p. ej. "el código": "Visual Studio Code"
#   "apodo": "C:\\ruta\\al\\programa.exe"     -> abre ese programa
# Páginas que entiende por nombre: "abre netflix", "abre netflix desde chrome".
# Agrega las tuyas (por ejemplo, el aula virtual de la UPN).
SITIOS_CONOCIDOS = {
    "netflix": "https://www.netflix.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com", "correo": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com", "whatsapp web": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "tiktok": "https://www.tiktok.com",
    "twitter": "https://x.com", "x": "https://x.com",
    "twitch": "https://www.twitch.tv",
    "crunchyroll": "https://www.crunchyroll.com",
    "disney": "https://www.disneyplus.com", "disney plus": "https://www.disneyplus.com",
    "prime video": "https://www.primevideo.com", "amazon prime": "https://www.primevideo.com",
    "spotify": "https://open.spotify.com",
    "github": "https://github.com",
    "drive": "https://drive.google.com", "google drive": "https://drive.google.com",
    "classroom": "https://classroom.google.com",
    "google": "https://www.google.com",
    "maps": "https://maps.google.com", "google maps": "https://maps.google.com",
    "traductor": "https://translate.google.com",
    "claude": "https://claude.ai",
    "linkedin": "https://www.linkedin.com",
    "outlook": "https://outlook.live.com",
    "canva": "https://www.canva.com",
}

APPS_EXTRA = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "correo": "https://mail.google.com",
    "whatsapp web": "https://web.whatsapp.com",
}
