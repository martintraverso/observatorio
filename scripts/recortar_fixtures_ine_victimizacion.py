"""Recorta los informes de victimización de la ECH (INE) para los fixtures (F5.y2, #472).

    python scripts/recortar_fixtures_ine_victimizacion.py \
        --informe 2024-S2=<Victimizacion 2sem 2024.html> --informe 2025-S1=<Informe-Victimización-S1-2025.html> \
        --informe 2025=<Informe-Victimización-Anual-2025.html> --informe 2026-S1=<Informe_Victimizacion_S1_2026.html> \
        --salida tests/fixtures/ine_victimizacion

Los informes pesan ~5–6,5 MB por los gráficos, el mapa y las fuentes tipográficas embebidas, como los de pobreza.
Se recortan igual (`recortar` de `recortar_fixtures_ine_pobreza.py`): sin las imágenes `data:image/...`, los
`<script>` ni los `<style>`, con las tablas, los títulos de los cuadros y las notas byte a byte. El recorte falla si
cambia alguna tabla o el texto visible.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recortar_fixtures_ine_pobreza import recortar, tablas  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--informe", action="append", required=True, metavar="PERÍODO=RUTA",
                    help="informe HTML; el período es el del informe (2024-S2, 2025)")
    ap.add_argument("--salida", type=Path, required=True)
    args = ap.parse_args(argv)
    args.salida.mkdir(parents=True, exist_ok=True)
    for par in args.informe:
        periodo, ruta = par.split("=", 1)
        original = Path(ruta).read_bytes()
        recorte = recortar(original)
        destino = args.salida / f"victimizacion_{periodo}.html"
        destino.write_bytes(recorte)
        print(f"{destino}: {len(original):,} → {len(recorte):,} bytes, {len(tablas(recorte))} tablas; "
              f"sha256 del original {hashlib.sha256(original).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
