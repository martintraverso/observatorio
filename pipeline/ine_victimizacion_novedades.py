"""F5.y5 (#475, AC-VI17): informes de victimización que el INE publicó y el registro todavía no tiene.

Como `ine_pobreza_novedades.py`, lee las publicaciones que enlaza la página del tema del INE e informa en el resumen:
- `nuevos`: los informes, semestrales o anuales, que no están en el registro, con su página y, si se encuentra, su
  archivo. **Nunca se cargan** hasta que su URL esté en `fuentes/ine_ech_victimizacion.yml`;
- `actualizados`: los informes del registro cuya página enlaza otro archivo;
- `sin_reconocer`: las publicaciones de victimización con otra forma de enlace. La Encuesta Nacional de Victimización
  (ENV) es otra encuesta y no se lista.

Una página que no responde queda en `errores`, y el resumen lo dice. Si no se encuentra ningún informe, sale con código 1.

Uso: python pipeline/ine_victimizacion_novedades.py [--fuentes fuentes/]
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
from ine_pobreza_novedades import archivo_del_informe
from ine_victimizacion_captura import FUENTE_ID

from comun.registro import RAIZ, cargar_fuentes

TEMA = "https://www.gub.uy/instituto-nacional-estadistica/tematica/victimizacion"
# el INE escribe «Vitimizacion» en la carpeta de sus archivos: se aceptan las dos formas
ENLACE = re.compile(r"""href=["']([^"'?#]*/comunicacion/publicaciones/[^"'?#/]*(?:vic?timizacion|percepcion-seguridad)"""
                    r"""[^"'?#/]*)/?(?:[?#][^"']*)?["']""")
INFORME = re.compile(r"victimizacion-(ano|primer-semestre|segundo-semestre)-(20\d{2})$")
SUFIJO = {"ano": "", "primer-semestre": "-S1", "segundo-semestre": "-S2"}
ARCHIVO = re.compile(r"""href=["'](https://www5\.ine\.gub\.uy/documents/[^"']*/Vic?timizacion/[^"']+\.html?)["']""", re.I)


def informes_publicados(html: str) -> tuple[set[tuple[str, str]], set[str]]:
    """(clave, página) de los informes que enlaza la página del tema («2026-S1», «2025»), y las demás publicaciones.
    Un período puede tener más de una página (una actualización): se miran todas."""
    paginas, otras = set(), set()
    for enlace in ENLACE.findall(html):
        pagina = urljoin(TEMA, unescape(enlace))
        if "encuesta-nacional-victimizacion" in enlace:
            continue
        if m := INFORME.search(enlace):
            paginas.add((m[2] + SUFIJO[m[1]], pagina))
        else:
            otras.add(pagina)
    return paginas, otras


def novedades(fuente: dict, pedir: Callable[[str], bytes] = bajar_bytes) -> dict:
    registro = {str(k): i for k, i in fuente["informes"].items()}
    r = {"publicados": [], "nuevos": [], "actualizados": [], "sin_reconocer": [], "errores": {}}
    try:
        publicados, otras = informes_publicados(pedir(TEMA).decode("utf-8"))
    except Exception as e:  # noqa: BLE001 — el resumen dice que no se pudo revisar
        r["errores"][TEMA] = f"{type(e).__name__}: {e}"
        return r
    if not publicados:  # la página cambió: que se vea, y no que parezca «sin novedades»
        r["errores"][TEMA] = "no enlaza ningún informe de victimización: ¿cambió la página?"
    r |= {"publicados": sorted({clave for clave, _ in publicados}), "sin_reconocer": sorted(otras)}
    for clave, pagina in sorted(publicados):
        try:
            archivo = archivo_del_informe(pedir(pagina).decode("utf-8"), ARCHIVO)
        except Exception as e:  # noqa: BLE001 — el informe se informa igual, sin su archivo
            archivo = None
            r["errores"][pagina] = f"{type(e).__name__}: {e}"
        if clave not in registro:
            r["nuevos"].append({"informe": clave, "pagina": pagina, "archivo": archivo})
        elif archivo and unquote(archivo) != unquote(registro[clave]["url"]):
            r["actualizados"].append({"informe": clave, "pagina": pagina, "archivo": archivo,
                                      "en_el_registro": registro[clave]["url"]})
    return r


def resumen_md(r: dict) -> list[str]:
    lineas = ["### Informes de victimización del INE", ""]
    lineas += [f"- **Informe nuevo: {n['informe']}** ({n['pagina']}). Archivo: {n['archivo'] or 'no se encontró'}. No se "
               "carga hasta que su URL esté en `fuentes/ine_ech_victimizacion.yml`." for n in r["nuevos"]]
    lineas += [f"- **El informe {n['informe']} tiene otro archivo** ({n['pagina']}): {n['archivo']}. En el registro: "
               f"{n['en_el_registro']}." for n in r["actualizados"]]
    lineas += [f"- Publicación de victimización que no se reconoce: {p}. Revisar si es un informe." for p in r["sin_reconocer"]]
    lineas += [f"- **No se pudo revisar** {p}: {e}" for p, e in r["errores"].items()]
    return lineas if len(lineas) > 2 else [*lineas, f"Sin novedades: están en el registro los {len(r['publicados'])} "
                                                    "informes que enlaza el INE."]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    args = ap.parse_args(argv)
    r = novedades(cargar_fuentes(args.fuentes)[FUENTE_ID])
    print("\n".join(resumen_md(r)), "", json.dumps(r, ensure_ascii=False), sep="\n")
    return 0 if r["publicados"] else 1


if __name__ == "__main__":
    sys.exit(main())
