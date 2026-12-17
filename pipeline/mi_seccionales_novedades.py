"""F5.8 (#312, AC-C23): avisa si el MI publicó otra capa de seccionales. Otra capa es otra `version_geo`: cambian ids,
correspondencias y la población de las tasas, así que nunca se carga sola. La captura nueva queda guardada en «crudos»;
la carga sigue con la de `capa_aprobada` (fuentes/mi_seccionales.yml) hasta que el mantenedor apruebe la otra.

Con `--issues` abre un issue con la etiqueta `necesita-humano`, uno por capa (por su sha256), abierto o cerrado.

Uso: python pipeline/mi_seccionales_novedades.py [--crudo datos/crudo] [--issues]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from mec_anuario_novedades import gh_cli, issue_existe
from mi_delitos_captura import leer_registro

from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "mi_seccionales"


def titulo_issue(sha: str) -> str:
    return f"El MI publicó otra capa de seccionales ({sha[:12]}): revisar antes de cargar"


def cuerpo_issue(c: dict, aprobada: str) -> str:
    return (f"La corrida semanal de datos encontró otra capa de seccionales policiales (AC-C23).\n\n"
            f"- Archivo: {c['url']}\n- last_modified: {c['last_modified']}\n- sha256: `{c['sha256_original']}`\n"
            f"- Capa cargada hoy: `{aprobada}`\n\n"
            "Está guardada en el release `crudos`, pero **no se carga**: otra capa es otra `version_geo`, con otros ids, "
            "correspondencias y tasas.\n"
            "1. Comparar las dos capas: seccionales nuevas, suprimidas y con otros límites.\n"
            "2. Decidir la `version_geo` nueva y qué pasa con los ids de la anterior (D6).\n"
            "3. Recién entonces cambiar `capa_aprobada`, `version_geo` y los valores esperados de la capa.\n")


def novedades(crudo: Path, fuente: dict, gh: Callable[..., str] | None = None) -> dict:
    """La captura vigente de la capa, si no es la aprobada; con `gh`, abre su issue una sola vez."""
    aprobada = fuente["capa_aprobada"]["sha256"]
    recurso = next(r["id"] for r in fuente["ckan"]["seccionales"]["recursos"] if r["formato"] == "KML")
    c = next((c for c in leer_registro(crudo)["capturas"] if c["recurso"] == recurso and c["vigente"]), None)
    if c is None or c["sha256_original"] == aprobada:
        return {"capa_nueva": None, "issue": False}
    titulo = titulo_issue(c["sha256_original"])
    abrir = gh is not None and not issue_existe(titulo, gh)
    if abrir:
        gh("issue", "create", "--title", titulo, "--label", "necesita-humano", "--body", cuerpo_issue(c, aprobada))
    return {"capa_nueva": c["sha256_original"], "issue": abrir}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crudo", type=Path, default=RAIZ / "datos" / "crudo")
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--issues", action="store_true", help="abrir el issue de la capa nueva (con gh)")
    args = ap.parse_args(argv)
    r = novedades(args.crudo, cargar_fuentes(args.fuentes)[FUENTE_ID], gh_cli if args.issues else None)
    print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
