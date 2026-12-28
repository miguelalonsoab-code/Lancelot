"""
Sincronización con el servidor de Cloudflare (y, a través de él, con el celular).

Cada minuto, y unos segundos después de cada cambio que hagas en la laptop:

    laptop ──{ desde, cambios de aquí }──► /api/sync ──► servidor
    laptop ◄──{ cambios de allá, cursor }──────────────┘

Todo lo que toca internet corre en un hilo aparte y avisa con una señal; los cambios a la
base de datos los hace app.py en el hilo principal (SQLite no se comparte entre hilos).

La dirección y la clave las escribe "npm run configurar" en nube.json, dentro de tu carpeta de datos.
Sin ese archivo, Lancelot funciona igual que antes, sin sincronizar.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)


@dataclass
class Resultado:
    ok: bool
    subidos: list[dict] = field(default_factory=list)     # lo que se mandó (para marcarlo como sincronizado)
    cambios: list[dict] = field(default_factory=list)     # lo que llegó del servidor
    cursor: int = 0
    completo: bool = True
    rechazados: list[dict] = field(default_factory=list)
    error: str = ""
    preferencias: dict | None = None                      # frases/vocabulario que se subieron en este pedido
    extra: dict | None = None                             # contexto / acciones_ok que se subieron (v3.19)
    acciones: list[dict] = field(default_factory=list)    # lo que pidió el celular: la laptop lo aplica (v3.19)


def leer_configuracion(ruta: Path) -> tuple[str, str] | None:
    """(url, clave) de nube.json, o None si no está o está incompleto."""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        url, clave = str(datos["url"]).rstrip("/"), str(datos["clave"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not url.startswith("https://") or not clave:
        return None
    return url, clave


class Sincronizador(QObject):
    terminado = Signal(object)            # Resultado
    planes_listos = Signal(str, object)   # v3.29.3: (inicio pedido, [planes] o None si no hubo respuesta)
    ia_respondio = Signal(str, object)    # v3.28.2: (texto, {"frase": … | None} o {"error": …})

    def __init__(self, url: str, clave: str, version: str):
        super().__init__()
        self.url, self.clave, self.version = url, clave, version
        self.ocupado = False

    def sincronizar(self, desde: int, cambios: list[dict], preferencias: dict | None = None,
                    extra: dict | None = None) -> bool:
        """
        Empieza en segundo plano. Devuelve False si ya había una sincronización en curso.
        preferencias: tus frases y lo aprendido de tus correcciones, solo cuando cambiaron (para el celular).
        extra: {"contexto": …, "acciones_ok": […]} (v3.19), solo lo que haga falta subir.
        """
        if self.ocupado:
            return False
        self.ocupado = True
        threading.Thread(target=self._trabajar, args=(desde, cambios, preferencias, extra), daemon=True,
                         name="sincronizar").start()
        return True

    def _trabajar(self, desde: int, cambios: list[dict], preferencias: dict | None = None,
                  extra: dict | None = None):
        try:
            cuerpo = {"desde": desde, "cambios": cambios, **(extra or {})}
            if preferencias:
                cuerpo["preferencias"] = preferencias
            datos = self.pedir(cuerpo)
            resultado = Resultado(True, cambios, datos.get("cambios", []), int(datos.get("cursor", desde)),
                                  bool(datos.get("completo", True)), datos.get("rechazados", []),
                                  preferencias=preferencias, extra=extra, acciones=datos.get("acciones", []))
        except urllib.error.HTTPError as e:
            texto = ("La clave no coincide con la del servidor. Vuelve a ejecutar «npm run configurar»."
                     if e.code == 401 else f"El servidor respondió con un error ({e.code}).")
            log.warning("sincronizar: HTTP %s", e.code)
            resultado = Resultado(False, error=texto)
        except Exception as e:                                    # sin internet, DNS, tiempo agotado…
            log.info("sincronizar: sin conexión (%s)", e)
            resultado = Resultado(False, error="Sin conexión con el servidor. Lo intento de nuevo en un minuto.")
        finally:
            self.ocupado = False
        self.terminado.emit(resultado)

    def entender(self, texto: str):
        """v3.28.2: le pide a la IA del servidor que reescriba la frase (en segundo plano; responde por ia_respondio)."""
        threading.Thread(target=self._entender, args=(texto,), daemon=True, name="ia").start()

    def _entender(self, texto: str):
        try:
            respuesta = self.pedir_ia(texto)
        except urllib.error.HTTPError as e:
            try:
                error = json.load(e).get("error")
            except Exception:
                error = None
            respuesta = {"error": error or f"El servidor respondió con un error ({e.code})."}
            log.info("ia: HTTP %s", e.code)
        except Exception as e:
            log.info("ia: sin conexión (%s)", e)
            respuesta = {"error": "Sin conexión con el servidor."}
        self.ia_respondio.emit(texto, respuesta)

    def pedir_planes(self, cuerpo: dict):
        """v3.29.3: planes para una cita (en segundo plano; responde por planes_listos)."""
        threading.Thread(target=self._pedir_planes, args=(cuerpo,), daemon=True, name="citas").start()

    def _pedir_planes(self, cuerpo: dict):
        try:
            planes = self.pedir(cuerpo, "/api/citas", 60).get("planes")
        except Exception as e:                            # sin internet, sin IA, o el servidor todavía es el anterior
            log.info("citas: %s", e)
            planes = None
        self.planes_listos.emit(cuerpo["desde"], planes or None)

    def pedir_ia(self, texto: str) -> dict:
        """Separado para poder reemplazarlo en las pruebas."""
        return self.pedir({"texto": texto}, ruta="/api/ia")

    def pedir(self, cuerpo: dict, ruta: str = "/api/sync", espera: int = 20) -> dict:
        """Separado para poder reemplazarlo en las pruebas."""
        pedido = urllib.request.Request(
            self.url + ruta, data=json.dumps(cuerpo).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self.clave}", "Content-Type": "application/json",
                     "User-Agent": f"Lancelot/{self.version}"})
        with urllib.request.urlopen(pedido, timeout=espera) as r:
            return json.load(r)
