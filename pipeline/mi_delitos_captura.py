"""Captura de los originales del Ministerio del Interior desde el Catálogo Nacional de Datos Abiertos (F5.6a, #365).

Por cada recurso registrado en `ckan.<dataset>.recursos` de fuentes/mi_delitos.yml y fuentes/mi_seccionales.yml
(CSV, JSON y KML: delitos, metadatos y la capa de seccionales):
- la URL sale de la API CKAN (`package_show`) en cada corrida; nunca se arma a mano (AC-C5);
- el archivo se baja en streaming a disco, calculando el sha256 mientras llega (nunca entero en memoria);
- se guarda sin cambios en datos/crudo/mi_delitos/. Uno de más de 100 MB se guarda comprimido (`.csv.gz`, gzip sin
  fecha ni nombre: el mismo original da siempre el mismo comprimido), con el sha256 del original y el del comprimido
  (D10);
- `last_modified` del recurso va en datos/crudo/mi_delitos/capturas.json (D11), el registro que
  scripts/crudos_carpeta.py sube al release `crudos` (`sha256` es el del archivo guardado; `sha256_original`, el del
  original, también cuando no se comprime).

Un recurso que no se puede bajar se informa y no frena la corrida: queda vigente la última captura buena (AC-C8).
Un recurso igual al vigente (mismo sha256 del original) no se vuelve a guardar. Y si el `metadata_modified` del dataset
es el de la última corrida que capturó bien todos sus recursos, no se baja nada (AC-C23: el archivo grande pesa 383 MB).

Uso: python pipeline/mi_delitos_captura.py [--crudo datos/crudo]
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import sys
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun.capturas import captura_id  # noqa: E402
from comun.registro import RAIZ  # noqa: E402

FUENTE_ID = "mi_delitos"
CARPETA = "mi_delitos"
REGISTRO = "capturas.json"
REGISTROS = ("mi_delitos.yml", "mi_seccionales.yml")
FORMATOS = {"CSV", "JSON", "KML"}
CKAN = "https://catalogodatos.gub.uy/api/3/action/package_show?id="
DOMINIOS = ("https://catalogodatos.gub.uy/",)
UMBRAL_COMPRIMIR = 100 * 1024 * 1024  # D10
BLOQUE = 1 << 20


class ErrorCaptura(RuntimeError):
    pass


@dataclass
class Recurso:
    dataset: str
    id: str
    nombre: str


@dataclass
class Resumen:
    nuevas: int = 0
    sin_cambios: int = 0
    sin_bajar: int = 0  # AC-C23: el dataset tiene el mismo metadata_modified
    revertidas: int = 0
    errores: list[dict] = field(default_factory=list)


def recursos(fuentes: Path = RAIZ / "fuentes") -> list[Recurso]:
    """Los recursos a capturar, en el orden de los registros."""
    lista = []
    for nombre in REGISTROS:
        reg = yaml.safe_load((fuentes / nombre).read_text(encoding="utf-8"))
        for ds in reg.get("ckan", {}).values():
            lista += [Recurso(ds["dataset"], r["id"], r["nombre"]) for r in ds["recursos"]
                      if str(r.get("formato", "")).upper() in FORMATOS]
    return lista


def package_show(dataset: str, timeout: int = 60) -> dict:
    with urllib.request.urlopen(CKAN + dataset, timeout=timeout) as r:
        datos = json.load(r)
    if not datos.get("success"):
        raise ErrorCaptura(f"CKAN no devolvió el dataset {dataset}")
    return datos["result"]


def bajar(url: str, timeout: int = 300) -> Iterable[bytes]:
    """El contenido de la URL en bloques: nunca entero en memoria. Una conexión que se corta antes de
    `Content-Length` es un error (http.client no lo avisa: `read` devuelve b"" y nada más)."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "observatorio-uruguay"}),
                                timeout=timeout) as r:
        if not r.geturl().startswith(DOMINIOS):  # urllib sigue redirecciones a cualquier sitio
            raise ErrorCaptura(f"la descarga redirige fuera de {', '.join(DOMINIOS)}: {r.geturl()}")
        esperado = r.headers.get("Content-Length")
        n = 0
        while bloque := r.read(BLOQUE):
            n += len(bloque)
            yield bloque
        if esperado is not None and n != int(esperado):
            raise ErrorCaptura(f"descarga incompleta: {n} de {esperado} bytes")


def sha256_archivo(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while bloque := f.read(BLOQUE):
            h.update(bloque)
    return h.hexdigest()


def leer_registro(crudo: Path) -> dict:
    path = crudo / CARPETA / REGISTRO
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"fuente_id": FUENTE_ID, "capturas": []}


def escribir_registro(crudo: Path, registro: dict) -> None:
    path = crudo / CARPETA / REGISTRO
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def comprimir(origen: Path, destino: Path) -> None:
    """gzip sin fecha ni nombre en el encabezado (con la misma zlib, el mismo original da el mismo comprimido).
    Se escribe a un temporal y se renombra: una compresión cortada no deja un `.gz` a medias con el nombre final."""
    tmp = destino.with_name(f".{destino.name}.parcial")
    try:
        with open(origen, "rb") as f, open(tmp, "wb") as salida, \
                gzip.GzipFile(filename="", mode="wb", fileobj=salida, mtime=0) as gz:
            shutil.copyfileobj(f, gz, BLOQUE)
        tmp.replace(destino)
    finally:
        tmp.unlink(missing_ok=True)


def guardar(recurso: Recurso, url: str, last_modified: str | None, crudo: Path, registro: dict,
            bajar_: Callable[[str], Iterable[bytes]], hoy: str, umbral: int) -> str:
    """Baja el recurso y lo registra: «nueva», «sin cambios» o «revertida» (la fuente volvió a una versión que ya
    está capturada: esa captura vuelve a ser la vigente, sin otra copia ni otro id)."""
    carpeta = crudo / CARPETA
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = PurePosixPath(unquote(urlparse(url).path)).name
    if not nombre or nombre in (REGISTRO, f"{REGISTRO}.gz"):
        raise ErrorCaptura(f"la URL no tiene un nombre de archivo válido: {url}")
    parcial = carpeta / f".{nombre}.parcial"
    h, n = hashlib.sha256(), 0
    try:
        with open(parcial, "wb") as f:
            for bloque in bajar_(url):
                h.update(bloque)
                f.write(bloque)
                n += len(bloque)
        if n == 0:
            raise ErrorCaptura("el archivo vino vacío")
        original = h.hexdigest()
        del_recurso = [c for c in registro["capturas"] if c["recurso"] == recurso.id]
        vigente = next((c for c in reversed(del_recurso) if c["vigente"]), None)
        if vigente and vigente["sha256_original"] == original:
            return "sin cambios"
        previa = next((c for c in del_recurso if c["sha256_original"] == original), None)
        if previa is not None:  # A → B → A
            if sha256_archivo(crudo / previa["archivo"]) != previa["sha256"]:
                raise ErrorCaptura(f"el original {previa['archivo']} no coincide con el sha256 de su captura")
            for c in del_recurso:
                c["vigente"] = c is previa
            return "revertida"
        archivo = f"{nombre}.gz" if n > umbral else nombre
        destino = carpeta / archivo
        if destino.exists():  # nunca se pisa un original: el nuevo lleva su sha256 en el nombre
            base, punto, ext = nombre.partition(".")
            archivo = f"{base}.{original[:12]}{punto}{ext}" + (".gz" if n > umbral else "")
            destino = carpeta / archivo
            if destino.exists():
                raise ErrorCaptura(f"ya existe {destino} y no es de ninguna captura registrada")
        if n > umbral:
            comprimir(parcial, destino)
            parcial.unlink()
        else:
            parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)
    guardado = sha256_archivo(destino)
    for c in del_recurso:
        c["vigente"] = False
    registro["capturas"].append({
        "id": captura_id(FUENTE_ID, guardado), "fuente_id": FUENTE_ID, "dataset": recurso.dataset,
        "recurso": recurso.id, "nombre": recurso.nombre, "url": url, "archivo": f"{CARPETA}/{archivo}",
        "sha256": guardado, "sha256_original": original, "bytes_original": n, "comprimido": n > umbral,
        "last_modified": last_modified, "descargado": hoy, "vigente": True})
    return "nueva"


def capturar(crudo: Path, lista: list[Recurso], ckan: Callable[[str], dict] = package_show,
             bajar_: Callable[[str], Iterable[bytes]] = bajar, hoy: str | None = None,
             umbral: int = UMBRAL_COMPRIMIR) -> Resumen:
    crudo, hoy = Path(crudo), hoy or dt.date.today().isoformat()
    registro, resumen = leer_registro(crudo), Resumen()
    for c in registro["capturas"]:
        if c["vigente"] and sha256_archivo(crudo / c["archivo"]) != c["sha256"]:
            raise ErrorCaptura(f"el original {c['archivo']} no coincide con el sha256 de su captura {c['id']}")
    paquetes: dict[str, dict | Exception] = {}
    completos = registro.setdefault("datasets", {})  # dataset → metadata_modified de su última captura completa
    con_vigente = {c["recurso"] for c in registro["capturas"] if c["vigente"]}
    fallados: set[str] = set()
    try:
        for rec in lista:
            try:
                if rec.dataset not in paquetes:
                    try:
                        paquetes[rec.dataset] = ckan(rec.dataset)
                    except Exception as e:  # noqa: BLE001 — se informa en cada recurso del dataset
                        paquetes[rec.dataset] = e
                paquete = paquetes[rec.dataset]
                if isinstance(paquete, Exception):
                    raise ErrorCaptura(f"package_show de {rec.dataset}: {type(paquete).__name__}: {paquete}")
                if (m := paquete.get("metadata_modified")) and completos.get(rec.dataset) == m and rec.id in con_vigente:
                    resumen.sin_bajar += 1
                    continue
                r = next((x for x in paquete.get("resources", []) if x.get("id") == rec.id), None)
                if r is None:
                    raise ErrorCaptura(f"el recurso {rec.id} ya no está en el dataset {rec.dataset}")
                url = r.get("url") or ""
                if not url.startswith(DOMINIOS):
                    raise ErrorCaptura(f"solo se admiten URLs de {', '.join(DOMINIOS)}: {url}")
                resultado = guardar(rec, url, r.get("last_modified"), crudo, registro, bajar_, hoy, umbral)
                if resultado == "sin cambios":
                    resumen.sin_cambios += 1
                else:
                    resumen.nuevas += resultado == "nueva"
                    resumen.revertidas += resultado == "revertida"
                    escribir_registro(crudo, registro)  # una corrida cortada no pierde lo guardado
            except Exception as e:  # noqa: BLE001 — AC-C8: se informa y sigue; queda la última captura buena
                fallados.add(rec.dataset)
                resumen.errores.append({"recurso": rec.id, "nombre": rec.nombre, "error": f"{type(e).__name__}: {e}"})
        # con un recurso fallado no se anota: la próxima corrida lo intenta de nuevo
        completos.update({ds: p["metadata_modified"] for ds, p in paquetes.items()
                          if ds not in fallados and not isinstance(p, Exception) and p.get("metadata_modified")})
    finally:
        registro["ultima_corrida"] = {"fecha": hoy, "errores": resumen.errores}
        escribir_registro(crudo, registro)
    return resumen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=Path(os.environ.get("OBS_CRUDO", RAIZ / "datos" / "crudo")))
    args = ap.parse_args(argv)
    try:
        r = capturar(args.crudo, recursos())
    except ErrorCaptura as e:
        print(f"FALLA: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"nuevas": r.nuevas, "sin_cambios": r.sin_cambios, "sin_bajar": r.sin_bajar, "revertidas": r.revertidas,
                      "errores": r.errores}, ensure_ascii=False))
    for e in r.errores:
        print(f"::warning::MI: no se pudo bajar {e['nombre']}: {e['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
