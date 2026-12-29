"""F5.y4 (#474): captura de los informes de victimización del INE (AC-VI2, AC-VI3, AC-VI4).

Baja cada informe desde la URL del registro (`informes` de `fuentes/ine_ech_victimizacion.yml`), sin armar ni adivinar
ninguna, y lo guarda sin cambios en `<crudo>/ine_victimizacion/informe_<período>.html`. Las capturas por sha256 y los
errores por archivo son los de `ech_ingresos_captura.capturar`, como en la pobreza.

Uso: python pipeline/ine_victimizacion_captura.py [--crudo datos/crudo] [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ech_descubrimiento import bajar_bytes
from ech_ingresos_captura import Planilla, ResumenCaptura, capturar
from ine_pobreza_captura import INFORME, validar

from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "ine_ech_victimizacion"
CARPETA = "ine_victimizacion"


def archivos(fuente: dict) -> list[Planilla]:
    """Los informes, en el orden del registro, con su URL tal como está ahí."""
    return [Planilla(f"{INFORME}{clave}", i["url"]) for clave, i in fuente["informes"].items()]


def capturar_victimizacion(crudo: Path, fuente: dict, bajar=bajar_bytes, hoy: str | None = None) -> ResumenCaptura:
    return capturar(archivos(fuente), crudo, bajar, hoy, carpeta=CARPETA, fuente_id=FUENTE_ID, validar=validar)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=Path("datos/crudo"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    args = ap.parse_args(argv)
    fuente = cargar_fuentes(args.fuentes)[FUENTE_ID]
    resumen = capturar_victimizacion(args.crudo, fuente)
    print(json.dumps({**resumen.como_dict(), "archivos": len(archivos(fuente))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
