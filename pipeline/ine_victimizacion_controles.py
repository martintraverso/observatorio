"""F5.y5 (#475): controles de calidad de la victimización del INE. Son advertencias: van al reporte y no frenan la carga.

- AC-VI14  las cuatro categorías de la percepción de seguridad suman 100 en cada período;
- AC-VI15  cada total de eventos que publica un informe es la suma de sus partes en ese informe (robos y estafas,
           hogares y personas). Los totales no se cargan (AC-VI8): solo se comparan al leer los informes;
- AC-VI16  los delitos reportados son al menos los denunciados, por tipo y período.

La tolerancia es la del redondeo: el INE publica un decimal, así que cada número puede estar corrido hasta 0,05.
"""

from __future__ import annotations

import pandas as pd
from ine_pobreza_controles import _casos

from comun.controles import Controles

REDONDEO, EPSILON = 0.05, 1e-6
PERCEPCION = [f"vict_percepcion_noche_{c}" for c in ("muy_seguro", "seguro", "inseguro", "muy_inseguro")]


def controles(obs: pd.DataFrame, totales: list[dict] | None = None) -> Controles:
    """`totales`: los de `parsear_informe`; None si la corrida no leyó los informes (AC-VI13), y AC-VI15 no se informa."""
    c = Controles()

    def chk(nombre: str, mal: pd.DataFrame, columnas: list[str], comparados: int) -> None:
        c.chk(nombre, mal.empty, _casos(mal, columnas)
              or (f"{comparados} comparados" if comparados else "sin datos para comparar"))
    w = obs.pivot(index="periodo", columns="indicador", values="valor")

    x = w.reindex(columns=PERCEPCION).dropna()
    x = x.assign(suma=x.sum(axis=1).round(1)).reset_index()
    chk("AC-VI14 La percepción de seguridad suma 100",
        x[(x.suma - 100).abs() > REDONDEO * len(PERCEPCION) + EPSILON], ["periodo", "suma"], len(x))

    if totales is not None:
        t = pd.DataFrame(totales, columns=["informe", "cuadro", "periodo", "de", "publicado", "suma", "partes"])
        t["publicado"] = t.publicado.astype("float64")
        # un total ilegible o sin partes no se compara con nada: es un caso para mirar
        mal = t[t.publicado.isna() | (t.partes == 0) | ((t.publicado - t.suma).abs() > REDONDEO * (t.partes + 1) + EPSILON)]
        chk("AC-VI15 Los totales de eventos son la suma de sus partes", mal,
            ["informe", "cuadro", "periodo", "de", "publicado", "suma"], len(t))

    pares = [w.reindex(columns=[f"vict_reportados{s}", f"vict_denunciados{s}"]).dropna()
             .set_axis(["reportados", "denunciados"], axis=1).assign(tipo=s.strip("_") or "total").reset_index()
             for s in ("", "_robos", "_estafas")]
    r = pd.concat(pares, ignore_index=True)
    chk("AC-VI16 Los reportados son al menos los denunciados", r[r.reportados < r.denunciados],
        ["tipo", "periodo", "reportados", "denunciados"], len(r))
    return c


def tabla_md(c: Controles) -> list[str]:
    """La tabla del reporte. Dice «ADVERTENCIA» y no «FALLA»: ninguno frena la carga."""
    return [fila.replace("| FALLA |", "| ADVERTENCIA |") for fila in c.tabla_md()]
