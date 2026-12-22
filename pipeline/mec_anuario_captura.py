"""F4.4 (#167): captura de los anuarios del MEC (AC-E4, AC-E5, AC-E6 parte de captura).

Baja el xlsx de cada año del registro (`anuarios` de `fuentes/mec_anuario_educacion.yml`, URL tomada de la página
del anuario en F4.1) y lo guarda sin cambios en `<crudo>/mec_anuario/<año>.xlsx`, con su registro de capturas
`<crudo>/mec_anuario/capturas.json`. Usa la misma captura que las planillas de ingresos (F3.4a): un archivo sin
cambios no se vuelve a guardar; uno cambiado es una captura nueva `vigente`; un original guardado nunca se pisa;
un año que da error queda en `ultima_corrida.errores` y los demás se capturan igual (AC-E5).

F4.9b (#450, AC-E34, AC-E35): los anuarios 2017–2019 se publican en .rar (`formato: rar` en el registro). El .rar se
guarda sin cambios en `<crudo>/mec_anuario/<año>.rar` y es la captura (su sha256 es el del `captura_id`); el .xlsm de
adentro no es una captura aparte. `extraer_xlsm` lo saca con `bsdtar` (libarchive) a un directorio temporal nuevo: al
capturar, para comprobar que el archivo trae exactamente un .xlsm, y al cargar, para leerlo.

Uso: python pipeline/mec_anuario_captura.py [--crudo datos/crudo] [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from ech_ingresos_captura import Planilla, capturar, solo_xlsx

from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "mec_anuario_educacion"
CARPETA = "mec_anuario"
OFICIAL = ("https://www.gub.uy/ministerio-educacion-cultura/",)
MAX_BYTES = 50_000_000  # los anuarios pesan ~2 MB; los .rar, 2,5–4 MB
RAR = b"Rar!\x1a\x07"  # firma de RAR 4 (…\x00) y RAR 5 (…\x01\x00)


class ErrorExtraccion(ValueError):
    """El .rar no se pudo abrir o no trae exactamente un .xlsm."""


def es_rar(datos: bytes) -> bool:
    return datos.startswith(RAR)


def extraer_xlsm(rar: bytes, anio) -> bytes:
    """El único .xlsm del .rar, sin cambios. Falla (`ErrorExtraccion`, con el año) si no hay `bsdtar`, si el archivo
    no abre o si no trae exactamente un .xlsm. bsdtar no escribe fuera del directorio de destino (rutas absolutas o
    con «..»), que es temporal y nuevo."""
    bsdtar = shutil.which("bsdtar")
    if bsdtar is None:
        raise ErrorExtraccion(f"{anio}: falta bsdtar (paquete libarchive-tools) para abrir el .rar")
    with tempfile.TemporaryDirectory(prefix=f"mec_{anio}_") as d:
        archivo, destino = Path(d) / "anuario.rar", Path(d) / "extraido"
        archivo.write_bytes(rar)
        destino.mkdir()
        try:
            r = subprocess.run([bsdtar, "-xf", str(archivo), "-C", str(destino)], capture_output=True, text=True,
                               errors="replace", timeout=300)
        except (subprocess.TimeoutExpired, OSError) as e:  # un error de este año, no de la corrida (AC-E5)
            raise ErrorExtraccion(f"{anio}: bsdtar no pudo abrir el .rar: {type(e).__name__}: {e}") from e
        if r.returncode != 0:
            raise ErrorExtraccion(f"{anio}: bsdtar no pudo abrir el .rar: {r.stderr.strip()[:300]}")
        # un enlace simbólico podría apuntar fuera del directorio temporal: no cuenta como .xlsm
        xlsm = [p for p in destino.rglob("*") if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".xlsm"]
        if len(xlsm) != 1:
            raise ErrorExtraccion(f"{anio}: el .rar trae {len(xlsm)} archivos .xlsm; se espera uno")
        return xlsm[0].read_bytes()


def validar(codigo: str, datos: bytes) -> str:
    """Un xlsx, o un .rar con un solo .xlsm adentro (F4.9b); si no, error de ese año (AC-E5)."""
    if es_rar(datos):
        extraer_xlsm(datos, codigo)
        return "rar"
    return solo_xlsx(codigo, datos)


def contenido(crudo: Path, captura: dict) -> bytes:
    """El libro de una captura para leerlo: el xlsx tal cual o el .xlsm de adentro del .rar."""
    datos = (Path(crudo) / captura["archivo"]).read_bytes()
    return extraer_xlsm(datos, captura["codigo"]) if captura["archivo"].endswith(".rar") else datos


def anuarios(fuente: dict) -> list[Planilla]:
    """Un archivo por año, en orden: el código es el año."""
    return [Planilla(str(a), f["url"]) for a, f in sorted(fuente["anuarios"].items())]


def bajar(url: str, timeout: int = 180) -> bytes:
    """Trae el archivo sin modificarlo, solo del sitio oficial del MEC (también después de redirecciones)."""
    if not url.startswith(OFICIAL):
        raise ValueError(f"Solo se admite el sitio oficial del MEC: {url}")
    pedido = urllib.request.Request(url, headers={"User-Agent": "observatorio-uruguay/1.0"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        if not r.geturl().startswith(OFICIAL):
            raise ValueError(f"La descarga terminó fuera del sitio oficial del MEC: {r.geturl()}")
        datos = r.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ValueError(f"{url} pesa más de {MAX_BYTES // 1_000_000} MB")
    return datos


def capturar_anuarios(crudo: Path, fuente: dict, bajar_=bajar, hoy: str | None = None):
    return capturar(anuarios(fuente), crudo, bajar_, hoy, carpeta=CARPETA, fuente_id=FUENTE_ID, dominios=OFICIAL,
                    validar=validar)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=Path("datos/crudo"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--control-ine", action="store_true",
                    help="bajar también las tablas 3.1.x del Anuario del INE para el control cruzado (AC-E23)")
    args = ap.parse_args(argv)
    fuente = cargar_fuentes(args.fuentes)[FUENTE_ID]
    resumen = capturar_anuarios(args.crudo, fuente)
    salida = {**resumen.como_dict(), "anuarios": len(fuente["anuarios"])}
    if args.control_ine:
        import mec_ine_control

        m = mec_ine_control.capturar(args.crudo)
        salida["control_ine"] = {"tablas": len(m["tablas"]), "errores": m["errores"]}
    print(json.dumps(salida, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
