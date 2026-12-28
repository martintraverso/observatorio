"""F6.3b2 (#479): captura de los informes de pobreza del INE y de la planilla de las líneas (AC-PB2, PB3, PB4).

Baja cada archivo desde la URL del registro (`informes` y `lineas` de `fuentes/ine_ech_pobreza.yml`), sin armar ni
adivinar ninguna, y lo guarda sin cambios en `<crudo>/ine_pobreza/` como `informe_<año>.html` y `lineas.xls`. Usa el
registro de capturas por sha256 de ingresos (`ech_ingresos_captura.capturar`):
- un archivo que cambió es una captura nueva, y la anterior deja de ser vigente;
- uno que falta o no es lo esperado queda en `ultima_corrida.errores` y no frena los demás.

Uso: python pipeline/ine_pobreza_captura.py [--crudo datos/crudo] [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ech_descubrimiento import bajar_bytes
from ech_ingresos_captura import Planilla, ResumenCaptura, capturar

from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "ine_ech_pobreza"
CARPETA = "ine_pobreza"
LINEAS = "lineas"
INFORME = "informe_"
XLS = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # firma de los .xls (OLE2)


def archivos(fuente: dict) -> list[Planilla]:
    """Los informes, por año, y la planilla de las líneas, con la URL tal como está en el registro."""
    return [*(Planilla(f"{INFORME}{a}", i["url"]) for a, i in sorted(fuente["informes"].items())),
            Planilla(LINEAS, fuente["lineas"]["url"])]


def validar(codigo: str, datos: bytes) -> str:
    """La extensión del archivo; `ValueError` si no es un informe con tablas o un .xls."""
    if codigo == LINEAS:
        if not datos.startswith(XLS):
            raise ValueError(f"el contenido no es una planilla xls ({len(datos)} bytes)")
        return "xls"
    if b"<table" not in datos.lower():
        raise ValueError(f"el contenido no es un informe HTML con tablas ({len(datos)} bytes)")
    return "html"


def capturar_pobreza(crudo: Path, fuente: dict, bajar=bajar_bytes, hoy: str | None = None) -> ResumenCaptura:
    return capturar(archivos(fuente), crudo, bajar, hoy, carpeta=CARPETA, fuente_id=FUENTE_ID, validar=validar)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=Path("datos/crudo"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    args = ap.parse_args(argv)
    fuente = cargar_fuentes(args.fuentes)[FUENTE_ID]
    resumen = capturar_pobreza(args.crudo, fuente)
    print(json.dumps({**resumen.como_dict(), "archivos": len(archivos(fuente))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
