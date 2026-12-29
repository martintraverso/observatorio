"""F6.6 (#436, AC-PB25): informes anuales de pobreza que el INE publicó y el registro todavía no tiene.

Lee las publicaciones que enlazan las primeras páginas del tema Pobreza del INE. El listado general de
publicaciones no sirve: muestra solo las diez últimas de todos los temas. Informa en el resumen de la corrida:
- `nuevos`: los informes anuales posteriores al último del registro, con su página y, si se encuentra, su archivo.
  **Nunca se cargan** hasta que su URL esté en `fuentes/ine_ech_pobreza.yml`;
- `actualizados`: el último informe del registro, si su página enlaza otro archivo;
- `sin_reconocer`: las publicaciones de pobreza que no parecen un informe anual ni uno semestral, por si el INE
  cambia la forma del enlace. El índice de pobreza multidimensional es otra medida y no se lista.

Una página que no responde queda en `errores`, y el resumen lo dice. Si no se encuentra ningún informe, sale con código 1.

Los informes semestrales están fuera de alcance (docs/PLAN_pobreza.md).

Uso: python pipeline/ine_pobreza_novedades.py [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urljoin

from ech_descubrimiento import bajar_bytes
from ine_pobreza_captura import FUENTE_ID

from comun.registro import RAIZ, cargar_fuentes

TEMA = "https://www.gub.uy/instituto-nacional-estadistica/tematica/pobreza"
PAGINAS = [TEMA, f"{TEMA}?page=1"]  # lo más nuevo va primero; dos páginas llegan a más de un año atrás
ENLACE = re.compile(r"""href=["']([^"'?#]*/comunicacion/publicaciones/[^"'?#/]*pobreza[^"'?#/]*)/?(?:[?#][^"']*)?["']""")
ANUAL = re.compile(r"/estimacion-pobreza-[a-z-]*-(\d{4})$")
ARCHIVO = re.compile(r"""href=["'](https://www5\.ine\.gub\.uy/documents/[^"']*/Pobreza/[^"']+\.html?)["']""", re.I)


def informes_anuales(html: str) -> tuple[dict[int, str], set[str]]:
    """{año: página} de los informes anuales que enlaza una página del INE («…-ano-2025», «…-2019»), y las demás
    publicaciones de pobreza que no se reconocen."""
    paginas, otras = {}, set()
    for enlace in ENLACE.findall(html):
        pagina = urljoin(TEMA, unescape(enlace))
        if re.search(r"semestre|multidimensional", enlace):
            continue
        if m := ANUAL.search(enlace):
            paginas[int(m.group(1))] = pagina
        else:
            otras.add(pagina)
    return paginas, otras


def archivo_del_informe(html: str, patron: re.Pattern = ARCHIVO) -> str:
    """El archivo que enlaza la página de un informe. La URL se lee, nunca se arma."""
    urls = sorted({unescape(u) for u in patron.findall(html)})
    if len(urls) != 1:
        raise ValueError(f"la página enlaza {len(urls)} archivos de informe; se espera uno")
    return urls[0]


def novedades(fuente: dict, pedir: Callable[[str], bytes] = bajar_bytes) -> dict:
    publicados: dict[int, str] = {}
    otras, errores = set(), {}
    for url in PAGINAS:
        try:
            anuales, sin_reconocer = informes_anuales(pedir(url).decode("utf-8"))
        except Exception as e:  # noqa: BLE001 — lo que se encontró en la otra página no se pierde
            errores[url] = f"{type(e).__name__}: {e}"
            continue
        publicados |= anuales
        otras |= sin_reconocer
    if not publicados and not errores:  # la página cambió: que se vea, y no que parezca «sin novedades»
        errores[TEMA] = "no enlaza ningún informe anual de pobreza: ¿cambió la página?"
    registro = {int(a): i for a, i in fuente["informes"].items()}
    ultimo = max(registro)
    r = {"publicados": sorted(publicados), "nuevos": [], "actualizados": [],
         "sin_reconocer": sorted(otras), "errores": errores}
    for anio in sorted(a for a in publicados if a >= ultimo):
        pagina = publicados[anio]
        try:
            archivo = archivo_del_informe(pedir(pagina).decode("utf-8"))
        except Exception as e:  # noqa: BLE001 — el informe se informa igual, sin su archivo
            archivo = None
            errores[pagina] = f"{type(e).__name__}: {e}"
        if anio not in registro:
            r["nuevos"].append({"anio": anio, "pagina": pagina, "archivo": archivo})
        elif archivo and unquote(archivo) != unquote(registro[anio]["url"]):
            r["actualizados"].append({"anio": anio, "pagina": pagina, "archivo": archivo,
                                      "en_el_registro": registro[anio]["url"]})
    return r


def resumen_md(r: dict) -> list[str]:
    lineas = ["### Informes de pobreza del INE", ""]
    lineas += [f"- **Informe nuevo: {n['anio']}** ({n['pagina']}). Archivo: {n['archivo'] or 'no se encontró'}. No se carga "
               "hasta que su URL esté en `fuentes/ine_ech_pobreza.yml`." for n in r["nuevos"]]
    lineas += [f"- **El informe {n['anio']} tiene otro archivo** ({n['pagina']}): {n['archivo']}. En el registro: "
               f"{n['en_el_registro']}." for n in r["actualizados"]]
    lineas += [f"- Publicación de pobreza que no se reconoce: {p}. Revisar si es un informe anual."
               for p in r["sin_reconocer"]]
    lineas += [f"- **No se pudo revisar** {p}: {e}" for p, e in r["errores"].items()]
    return lineas if len(lineas) > 2 else [*lineas, f"Sin novedades: el último publicado es {max(r['publicados'])}."]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    args = ap.parse_args(argv)
    r = novedades(cargar_fuentes(args.fuentes)[FUENTE_ID])
    print("\n".join(resumen_md(r)), "", json.dumps(r, ensure_ascii=False), sep="\n")
    return 0 if r["publicados"] else 1


if __name__ == "__main__":
    sys.exit(main())
