"""Recorta los informes anuales de pobreza del INE para los fixtures (F6.1, #431).

    python scripts/recortar_fixtures_ine_pobreza.py --informe 2025=<Informe pobreza Anual-2025.html> \
        --informe 2024=<Estimacion de la pobreza ... anual 2024.html> --lineas <CBA_LP_LI M2017.xls> \
        --salida tests/fixtures/ine_pobreza

Los informes HTML pesan ~4,8 MB porque traen los gráficos y los mapas como imágenes embebidas (`data:image/...`).
El recorte saca esas imágenes (el `src` queda vacío y el resto de la etiqueta igual), los `<script>` y los `<style>`
(traen las fuentes tipográficas embebidas), y los `<link>` a hojas de estilo `data:text/css`. Las tablas, los títulos de los cuadros y las notas quedan byte a byte.
Antes de escribir, el script comprueba que las tablas del recorte son idénticas a las del original. El archivo de las
líneas (64 KB) se copia sin cambios.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

IMAGEN = re.compile(rb"""(src\s*=\s*)(["'])data:image/[^"']*\2""", re.IGNORECASE)
SCRIPT = re.compile(rb"<script\b.*?</script\s*>", re.IGNORECASE | re.DOTALL)
ESTILO = re.compile(rb"<style\b.*?</style\s*>", re.IGNORECASE | re.DOTALL)  # trae las fuentes embebidas (~420 KB)
# Hojas de estilo embebidas como enlace (las fuentes del informe de victimización 2024-S2, F5.y2, #472).
CSS_EMBEBIDO = re.compile(rb"""<link\b[^>]*\bhref\s*=\s*(["'])data:text/css[^"']*\1[^>]*>""", re.IGNORECASE)


class _Tablas(HTMLParser):
    """Las celdas de cada tabla de primer nivel, como texto con los espacios normalizados."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tablas: list[list[list[str]]] = []
        self._prof, self._fila, self._celda = 0, None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._prof += 1
            if self._prof == 1:
                self.tablas.append([])
        elif tag == "tr" and self._prof:
            self._fila = []
        elif tag in ("td", "th") and self._fila is not None:
            self._celda = []

    def handle_endtag(self, tag):
        if tag == "table" and self._prof:
            self._prof -= 1
        elif tag == "tr" and self._fila is not None:
            self.tablas[-1].append(self._fila)
            self._fila = None
        elif tag in ("td", "th") and self._celda is not None:
            self._fila.append(" ".join("".join(self._celda).split()))
            self._celda = None

    def handle_data(self, data):
        if self._celda is not None:
            self._celda.append(data)


class _Texto(HTMLParser):
    """El texto visible (fuera de `<script>` y `<style>`), con los espacios normalizados: títulos de cuadros y notas."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self._oculto = 0

    def handle_starttag(self, tag, attrs):
        self._oculto += tag in ("script", "style")

    def handle_endtag(self, tag):
        self._oculto -= tag in ("script", "style") and self._oculto > 0

    def handle_data(self, data):
        if not self._oculto:
            self.partes.append(data)


def texto(html: bytes) -> str:
    p = _Texto()
    p.feed(html.decode("utf-8", errors="replace"))
    return " ".join(" ".join(p.partes).split())


def tablas(html: bytes) -> list[list[list[str]]]:
    p = _Tablas()
    p.feed(html.decode("utf-8", errors="replace"))
    return p.tablas


def recortar(html: bytes) -> bytes:
    """El informe sin las imágenes embebidas, los scripts ni los estilos; falla si cambia alguna tabla."""
    recorte = CSS_EMBEBIDO.sub(b"", ESTILO.sub(b"", SCRIPT.sub(b"", IMAGEN.sub(rb"\1\2\2", html))))
    if tablas(recorte) != tablas(html):
        raise ValueError("el recorte cambió las tablas del informe")
    if texto(recorte) != texto(html):  # los títulos de los cuadros, con los que F6.3 los busca (AC-PB8)
        raise ValueError("el recorte cambió el texto del informe")
    return recorte


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--informe", action="append", required=True, metavar="AÑO=RUTA", help="informe anual HTML")
    ap.add_argument("--lineas", type=Path, required=True, help="CBA_LP_LI M2017.xls")
    ap.add_argument("--salida", type=Path, required=True)
    args = ap.parse_args(argv)
    args.salida.mkdir(parents=True, exist_ok=True)
    for par in args.informe:
        anio, ruta = par.split("=", 1)
        original = Path(ruta).read_bytes()
        recorte = recortar(original)
        destino = args.salida / f"informe_pobreza_{anio}.html"
        destino.write_bytes(recorte)
        print(f"{destino}: {len(original):,} → {len(recorte):,} bytes, {len(tablas(recorte))} tablas; "
              f"sha256 del original {hashlib.sha256(original).hexdigest()}")
    destino = args.salida / "CBA_LP_LI M2017.xls"
    shutil.copyfile(args.lineas, destino)
    print(f"{destino}: copiado ({destino.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
