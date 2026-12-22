"""F3.4a (#137): captura de las planillas de ingresos del INE (AC-I4 parte local, AC-I5 y AC-I6 parte de captura).

Baja cada planilla del conjunto mínimo (las de `archivos` del registro que tienen `indicador`) desde la URL que
dice el registro y la guarda sin cambios en `<crudo>/ech_ingresos/<código>.xlsx`. El registro de capturas,
`<crudo>/ech_ingresos/capturas.json`, anota de cada una el código, la URL, el sha256, la fecha de descarga y si es
la versión vigente, como `ech_captura.py` (F2.5b):

- Si el archivo no cambió (mismo sha256 que la captura vigente de ese código), no se vuelve a guardar.
- Si cambió, es una captura nueva y la anterior queda con `vigente = false`. Un original guardado nunca se pisa
  ni se borra: si el nombre ya existe, el nuevo se guarda como `<código>.<sha12>.xlsx`.
- Si el INE vuelve a una versión ya capturada de esa planilla (A → B → A), vuelve a ser vigente esa captura (su
  original ya está guardado y verificado). Si el contenido es el de una captura de otra planilla, es un error de
  esta planilla y las demás se capturan igual.
- Si una planilla da error (HTTP 404, contenido que no es xlsx), queda en `ultima_corrida.errores` del registro
  y las demás se capturan igual (AC-I5). El reporte lo arma la carga (F3.4b).
- Si un original guardado ya no coincide con su sha256, la captura falla: los originales son inmutables.

Uso: python pipeline/ech_ingresos_captura.py [--crudo datos/crudo] [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, NamedTuple

from ech_descubrimiento import DOMINIOS_OFICIALES, bajar_bytes

from comun.capturas import captura_id
from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "ine_ech_ingresos_series"
CARPETA = "ech_ingresos"
REGISTRO = "capturas.json"


class ErrorCaptura(ValueError):
    pass


class Planilla(NamedTuple):
    codigo: str
    url: str


@dataclass
class ResumenCaptura:
    nuevas: int = 0
    sin_cambios: int = 0
    revertidas: list[str] = field(default_factory=list)  # códigos que volvieron a una versión ya capturada
    errores: list[dict] = field(default_factory=list)  # {codigo, url, error}

    def como_dict(self) -> dict:
        return {"nuevas": self.nuevas, "sin_cambios": self.sin_cambios, "revertidas": self.revertidas,
                "errores": self.errores}


def planillas(fuente: dict) -> list[Planilla]:
    """Las planillas del conjunto mínimo (con indicador), en el orden del registro."""
    return [Planilla(a["codigo"], a["url"]) for a in fuente["archivos"] if a.get("indicador")]


def sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def leer_completo(crudo: Path, carpeta: str = CARPETA) -> dict:
    """El registro completo: capturas y, si hubo, `ultima_corrida` (fecha, errores, revertidas)."""
    path = Path(crudo) / carpeta / REGISTRO
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"capturas": []}


def leer_registro(crudo: Path, carpeta: str = CARPETA) -> list[dict]:
    """Las capturas, en orden de captura."""
    return leer_completo(crudo, carpeta)["capturas"]


def escribir_registro(crudo: Path, capturas: list[dict], ultima_corrida: dict | None, carpeta: str = CARPETA,
                      fuente_id: str = FUENTE_ID) -> None:
    path = Path(crudo) / carpeta / REGISTRO
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    contenido = {"fuente_id": fuente_id, "capturas": capturas}
    if ultima_corrida is not None:
        contenido["ultima_corrida"] = ultima_corrida
    tmp.write_text(json.dumps(contenido, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def verificar(crudo: Path, captura: dict) -> None:
    path = Path(crudo) / captura["archivo"]
    if not path.exists():
        raise ErrorCaptura(f"Falta el original de la captura {captura['id']}: {path}")
    if sha256(path.read_bytes()) != captura["sha256"]:
        raise ErrorCaptura(f"El original {path} no coincide con el sha256 de su captura {captura['id']}")


def es_xlsx(datos: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            return "xl/workbook.xml" in z.namelist()
    except zipfile.BadZipFile:
        return False


def solo_xlsx(codigo: str, datos: bytes) -> str:
    """La extensión con la que se guarda el archivo; `ValueError` si no es lo esperado (error de ese código)."""
    if not es_xlsx(datos):
        raise ValueError(f"el contenido no es una planilla xlsx ({len(datos)} bytes)")
    return "xlsx"


def capturar(lista: list[Planilla], crudo: Path, bajar: Callable[[str], bytes], hoy: str | None = None, *,
             carpeta: str = CARPETA, fuente_id: str = FUENTE_ID, dominios: tuple[str, ...] = DOMINIOS_OFICIALES,
             validar: Callable[[str, bytes], str] = solo_xlsx) -> ResumenCaptura:
    """Baja cada planilla y actualiza el registro de capturas. `carpeta`, `fuente_id` y `dominios` permiten usarla
    para otra fuente de planillas (F4.4: los anuarios del MEC, un código por año). `validar(codigo, datos)` da la
    extensión con la que se guarda el archivo, o `ValueError` si no es lo esperado (F4.9b: los .rar del MEC)."""
    crudo, hoy = Path(crudo), hoy or dt.date.today().isoformat()
    fuera = [pl.url for pl in lista if not pl.url.startswith(dominios)]
    if fuera:
        raise ErrorCaptura(f"Solo se admiten URLs oficiales ({', '.join(dominios)}): {fuera}")
    registro, resumen = leer_registro(crudo, carpeta), ResumenCaptura()
    anterior = leer_completo(crudo, carpeta).get("ultima_corrida")  # se conserva hasta que termine esta corrida
    for c in registro:
        verificar(crudo, c)

    try:
        for pl in lista:
            try:
                datos = bajar(pl.url)
            except Exception as e:  # noqa: BLE001 — cualquier falla de la descarga se informa y se sigue (AC-I5)
                resumen.errores.append({"codigo": pl.codigo, "url": pl.url, "error": f"{type(e).__name__}: {e}"})
                continue
            try:
                extension = validar(pl.codigo, datos)
            except ValueError as e:
                resumen.errores.append({"codigo": pl.codigo, "url": pl.url, "error": str(e)})
                continue
            huella = sha256(datos)
            del_codigo = [c for c in registro if c["codigo"] == pl.codigo]
            vigente = next((c for c in reversed(del_codigo) if c["vigente"]), None)
            if vigente and vigente["sha256"] == huella:
                resumen.sin_cambios += 1
                continue
            ya = next((c for c in registro if c["sha256"] == huella), None)
            if ya is not None and ya["codigo"] == pl.codigo:  # el INE volvió a una versión anterior (A → B → A)
                verificar(crudo, ya)
                for c in del_codigo:
                    c["vigente"] = c is ya
                resumen.revertidas.append(pl.codigo)
                escribir_registro(crudo, registro, anterior, carpeta, fuente_id)
                continue
            if ya is not None:
                resumen.errores.append({"codigo": pl.codigo, "url": pl.url, "error": (
                    f"el contenido es el de la planilla {ya['codigo']} (captura {ya['id']}); no se captura")})
                continue
            destino = Path(carpeta) / f"{pl.codigo}.{extension}"
            if (crudo / destino).exists():  # nunca se pisa un original
                destino = destino.with_name(f"{pl.codigo}.{huella[:12]}.{extension}")
            if (crudo / destino).exists():
                raise ErrorCaptura(f"Ya existe {destino} y no es de ninguna captura registrada")
            (crudo / destino).parent.mkdir(parents=True, exist_ok=True)
            (crudo / destino).write_bytes(datos)
            for c in del_codigo:
                c["vigente"] = False
            registro.append({"id": captura_id(fuente_id, huella), "fuente_id": fuente_id, "codigo": pl.codigo,
                             "url": pl.url, "archivo": destino.as_posix(), "sha256": huella, "descargado": hoy,
                             "vigente": True})
            resumen.nuevas += 1
            escribir_registro(crudo, registro, anterior, carpeta, fuente_id)  # una corrida cortada no pierde lo guardado
    finally:
        escribir_registro(crudo, registro, {"fecha": hoy, "errores": resumen.errores, "revertidas": resumen.revertidas},
                          carpeta, fuente_id)
    return resumen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=Path("datos/crudo"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    args = ap.parse_args(argv)
    lista = planillas(cargar_fuentes(args.fuentes)[FUENTE_ID])
    resumen = capturar(lista, args.crudo, bajar_bytes)
    print(json.dumps({**resumen.como_dict(), "planillas": len(lista)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
