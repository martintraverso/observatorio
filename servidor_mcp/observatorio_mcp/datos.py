"""Acceso a la base del release (MCP.2, AC-MCP5): baja `observatorio.duckdb` de `releases/latest` a la caché del
usuario con su etiqueta, la reusa, busca un release más nuevo como mucho una vez cada 24 h y sigue andando con la copia
que tiene si no puede actualizarla (sin red, GitHub con límite, un release sin la base…). `OBS_MCP_DB` apunta a una
base local. Una descarga se comprueba contra el tamaño y el sha256 que publica GitHub antes de reemplazar la copia."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

API_LATEST = "https://api.github.com/repos/martintraverso/observatorio/releases/latest"
ARCHIVO = "observatorio.duckdb"
CADA = 24 * 3600  # segundos entre búsquedas de un release nuevo
TIEMPO_RED = 30


class ErrorDatos(RuntimeError):
    """No hay base para usar: el mensaje dice cómo arreglarlo."""


class _NoSePudoActualizar(Exception):
    """Algo impidió bajar el release (se usa la copia si hay)."""


@dataclass
class Base:
    ruta: Path
    release: str  # etiqueta del release, o «local» con OBS_MCP_DB
    nota: str = ""  # p. ej. «Sin conexión: se usan los datos del release …»


def carpeta_cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "observatorio-mcp"


def _pedido(url: str, acepta: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"Accept": acepta, "User-Agent": "observatorio-mcp"})


def _leer_json(url: str) -> dict:
    with urllib.request.urlopen(_pedido(url, "application/vnd.github+json"), timeout=TIEMPO_RED) as r:  # noqa: S310
        return json.load(r)


def _bajar(asset: dict, destino: Path) -> None:
    """Baja el asset a un temporal propio (dos procesos a la vez no se pisan), comprueba tamaño y sha256 contra lo que
    publica GitHub y recién entonces reemplaza la copia. Si algo falla, la copia anterior queda como estaba."""
    tmp = Path(tempfile.NamedTemporaryFile(dir=destino.parent, prefix=".bajando-", delete=False).name)
    try:
        h, n = hashlib.sha256(), 0
        with urllib.request.urlopen(_pedido(asset["browser_download_url"], "application/octet-stream"),  # noqa: S310
                                    timeout=TIEMPO_RED) as r, open(tmp, "wb") as f:
            while bloque := r.read(1 << 20):
                f.write(bloque)
                h.update(bloque)
                n += len(bloque)
        if asset.get("size") is not None and n != asset["size"]:
            raise _NoSePudoActualizar(f"la descarga quedó incompleta ({n} de {asset['size']} bytes)")
        digest = asset.get("digest") or ""
        if digest.startswith("sha256:") and h.hexdigest() != digest.split(":", 1)[1]:
            raise _NoSePudoActualizar("el archivo bajado no coincide con el sha256 del release")
        tmp.replace(destino)
    finally:
        tmp.unlink(missing_ok=True)


def _escribir_meta(ruta: Path, meta: dict) -> None:
    tmp = ruta.with_name(f".release-{os.getpid()}.json")
    tmp.write_text(json.dumps(meta), encoding="utf-8")
    tmp.replace(ruta)


def _leer_meta(ruta: Path) -> dict | None:
    try:
        meta = json.loads(ruta.read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) and meta.get("release") else None
    except (OSError, ValueError):
        return None  # sin metadatos o a medio escribir: como si no hubiera copia


def _sin_conexion(e: BaseException) -> bool:
    return isinstance(e, (urllib.error.URLError, ConnectionError, TimeoutError)) and not isinstance(e, urllib.error.HTTPError)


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
    meta = _leer_meta(meta_ruta) if ruta.exists() else None
    if meta and ahora - meta.get("comprobado", 0) < CADA:
        return Base(ruta, meta["release"])
    try:
        cache.mkdir(parents=True, exist_ok=True)
        rel = _leer_json(os.environ.get("OBS_MCP_API", API_LATEST))
        tag = rel["tag_name"]
        if not meta or meta["release"] != tag:
            asset = next((a for a in rel.get("assets", []) if a.get("name") == ARCHIVO), None)
            if asset is None:
                raise _NoSePudoActualizar(f"el release {tag} no tiene {ARCHIVO}")
            _bajar(asset, ruta)
        _escribir_meta(meta_ruta, {"release": tag, "comprobado": ahora})
        return Base(ruta, tag)
    except (OSError, ValueError, KeyError, _NoSePudoActualizar) as e:
        motivo = "Sin conexión" if _sin_conexion(e) else f"No se pudo actualizar ({e})"
        if meta:
            return Base(ruta, meta["release"], f"{motivo}: se usan los datos del release {meta['release']} que ya estaban bajados.")
        arreglo = ("Conectate a internet y volvé a iniciar el servidor" if _sin_conexion(e)
                   else "Probá de nuevo más tarde")
        raise ErrorDatos(
            f"No se pudieron bajar los datos del observatorio y no hay una copia en la caché ({cache}). {arreglo}, "
            f"o apuntá OBS_MCP_DB a un observatorio.duckdb local (está en los releases del repositorio). Detalle: {e}"
        ) from e
