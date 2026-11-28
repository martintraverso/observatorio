"""Acceso a la base del release (MCP.2, AC-MCP5): baja `observatorio.duckdb` de `releases/latest` a la caché del
usuario con su etiqueta, la reusa, busca un release más nuevo como mucho una vez cada 24 h y sigue andando sin red con
la copia que tiene. `OBS_MCP_DB` apunta a una base local."""

from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

API_LATEST = "https://api.github.com/repos/martintraverso/observatorio/releases/latest"
ARCHIVO = "observatorio.duckdb"
CADA = 24 * 3600  # segundos entre búsquedas de un release nuevo
TIEMPO_RED = 30


class ErrorDatos(RuntimeError):
    pass


@dataclass
class Base:
    ruta: Path
    release: str  # etiqueta del release, o «local» con OBS_MCP_DB
    nota: str = ""  # p. ej. «sin red: se usa la copia del release …»


def carpeta_cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "observatorio-mcp"


def _leer_json(url: str) -> dict:
    pedido = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "observatorio-mcp"})
    with urllib.request.urlopen(pedido, timeout=TIEMPO_RED) as r:  # noqa: S310 (URL fija o de OBS_MCP_API)
        return json.load(r)


def _bajar(url: str, destino: Path) -> None:
    tmp = destino.with_suffix(".parcial")
    pedido = urllib.request.Request(url, headers={"Accept": "application/octet-stream", "User-Agent": "observatorio-mcp"})
    with urllib.request.urlopen(pedido, timeout=TIEMPO_RED) as r, open(tmp, "wb") as f:  # noqa: S310
        while bloque := r.read(1 << 20):
            f.write(bloque)
    tmp.replace(destino)  # nunca queda una base a medio bajar con el nombre bueno


def obtener_base(ahora: float | None = None) -> Base:
    """La base a usar. Con OBS_MCP_DB, esa. Si no, la de la caché, bajada o actualizada según AC-MCP5."""
    if local := os.environ.get("OBS_MCP_DB"):
        ruta = Path(local)
        if not ruta.exists():
            raise ErrorDatos(f"OBS_MCP_DB apunta a {ruta}, que no existe.")
        return Base(ruta, "local")
    ahora = time.time() if ahora is None else ahora
    cache = carpeta_cache()
    ruta, meta_ruta = cache / ARCHIVO, cache / "release.json"
    meta = json.loads(meta_ruta.read_text(encoding="utf-8")) if meta_ruta.exists() and ruta.exists() else None
    if meta and ahora - meta.get("comprobado", 0) < CADA:
        return Base(ruta, meta["release"])
    try:
        rel = _leer_json(os.environ.get("OBS_MCP_API", API_LATEST))
        tag = rel["tag_name"]
        if not meta or meta.get("release") != tag:
            asset = next((a for a in rel.get("assets", []) if a.get("name") == ARCHIVO), None)
            if asset is None:
                raise ErrorDatos(f"El release {tag} no tiene {ARCHIVO}.")
            cache.mkdir(parents=True, exist_ok=True)
            _bajar(asset["browser_download_url"], ruta)
        meta_ruta.parent.mkdir(parents=True, exist_ok=True)
        meta_ruta.write_text(json.dumps({"release": tag, "comprobado": ahora}), encoding="utf-8")
        return Base(ruta, tag)
    except (OSError, ValueError, KeyError) as e:  # sin red, o una respuesta rara: la copia que haya
        if meta:
            return Base(ruta, meta["release"], f"Sin conexión: se usan los datos del release {meta['release']} que ya estaban bajados.")
        raise ErrorDatos(
            "No se pudieron bajar los datos del observatorio y no hay una copia en la caché "
            f"({cache}). Conectate a internet y volvé a iniciar el servidor, o apuntá OBS_MCP_DB a un "
            f"observatorio.duckdb local (descargable de los releases del repositorio). Detalle: {e}"
        ) from e
