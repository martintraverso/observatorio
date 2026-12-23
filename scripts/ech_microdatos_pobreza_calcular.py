"""F6.5a (#466): pobreza e indigencia por departamento calculadas con los microdatos de la ECH, en local, una vez por año.

El INE no publica la pobreza por departamento con números (el Mapa 1 del informe es una imagen por tramos). Como los
ingresos de F3.9b1 (`scripts/ech_microdatos_calcular.py`), los microdatos no se versionan ni van a los releases
(AC-PB23). El mantenedor baja la base anual del catálogo del INE y corre este script. El script escribe solo el
archivo agregado `fuentes/calculados/ech_pobreza_departamentos_<año>.csv`, que carga F6.5b (#467) en la fuente
`ine_ech_microdatos_pobreza`.

Método (AC-PB18), el del INE, hallado en la base 2025:
- Un hogar es pobre si su ingreso sin valor locativo (`YDA_SVL`) es menor que la línea de pobreza de su hogar
  (`lp_17`, por región, tamaño y tenencia, como en el Cuadro 7). Es indigente si es menor que `li_17`. Esas son las
  marcas `pobre17` e `indig17` del INE: el script las recalcula y frena si no coinciden en todos los hogares.
- Incidencia en hogares: media ponderada de la marca con el peso anual `W_ANO`, una fila por hogar.
- Incidencia en personas: la misma razón con el número de integrantes del hogar. Es igual a la media de las
  personas, porque el peso es el del hogar.
- Margen de error al 95 % y CV con la aproximación de AC-I27 (`estimar` de F3.9b1). Por la linealización de la
  razón y el efecto de diseño de Kish del departamento es una cota inferior: la base pública no trae la UPM.

Antes de escribir (AC-PB19): país, Montevideo, Interior y sus dos áreas tienen que caer dentro del margen al 95 % de
los Cuadros 9 y 10 del informe del año (`PUBLICADOS`). Si no caen, no se escribe nada. Un valor con CV > 15 % no se
escribe y se lista (AC-PB21).

Uso: python scripts/ech_microdatos_pobreza_calcular.py <ECH_2025_implantacion.csv> --anio 2025 \
     --bajada 2026-12-23 --url https://www4.ine.gub.uy/anda/index.php/catalog/779
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ech_microdatos_calcular import COLUMNAS, CV_MAXIMO, URL_CATALOGO, estimar  # noqa: E402
from ech_microdatos_spike import sha256_archivo  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
LEER = ["ID", "nper", "dpto", "region", "W_ANO", "YDA_SVL", "lp_17", "li_17", "pobre17", "indig17"]
MEDIDAS = {"pobreza": ("lp_17", "pobre17"), "indigencia": ("li_17", "indig17")}
UNIDADES = ("personas", "hogares")
# región de la ECH → territorio de las regiones que publica el INE (la variable `region`: 1 Montevideo, 2 localidades
# de 5.000 habitantes o más del Interior, 3 localidades menores y zonas rurales)
REGIONES = {
    "INE-2023/pais/UY": lambda h: h.index == h.index,
    "INE-2023/departamento/01": lambda h: h.dpto == 1,
    "INE-2023/region/interior": lambda h: h.dpto != 1,
    "INE-2023/region/interior-5000": lambda h: h.region == 2,
    "INE-2023/region/interior-menores": lambda h: h.region == 3,
}
# Cuadros 9 (hogares) y 10 (personas) del informe 2025, «Estimación puntual y márgenes de error al 95%, según
# región»: (valor, margen) en %. El test los compara con el fixture del informe.
PUBLICADOS = {
    2025: {
        "hogares": {"INE-2023/pais/UY": (13.2, 0.5), "INE-2023/departamento/01": (14.1, 0.9),
                    "INE-2023/region/interior": (12.5, 0.7), "INE-2023/region/interior-5000": (12.3, 0.8),
                    "INE-2023/region/interior-menores": (13.2, 1.3)},
        "personas": {"INE-2023/pais/UY": (16.6, 0.7), "INE-2023/departamento/01": (18.7, 1.3),
                     "INE-2023/region/interior": (15.3, 0.9), "INE-2023/region/interior-5000": (14.9, 1.1),
                     "INE-2023/region/interior-menores": (16.6, 1.8)},
    },
}
METODO = (
    "Calculado por el observatorio con los microdatos de la ECH {anio} (INE, base anual), con el método del INE: un "
    "hogar está bajo la línea de {linea} si su ingreso sin valor locativo (YDA_SVL) es menor que la línea de su hogar "
    "({variable}, por región, tamaño y tenencia), como las marcas {marca} de la base. Porcentaje de {unidad} con el "
    "peso anual W_ANO{por_personas}. Margen de error al 95 %: 1,96 × raíz de (varianza de muestreo simple de la razón "
    "× efecto de diseño de Kish del departamento). Es una aproximación y una cota inferior: la base pública no trae "
    "la unidad primaria de muestreo."
)
LINEA = {"pobreza": "pobreza", "indigencia": "indigencia"}


class MetodoDistinto(ValueError):
    """Las marcas del INE no son las que recalcula el observatorio: el método cambió (AC-PB18)."""


def hogares(personas: pd.DataFrame) -> pd.DataFrame:
    """Una fila por hogar con sus integrantes (`personas`) y las marcas recalculadas, que tienen que ser las del INE."""
    if personas[LEER].isna().any().any():
        raise ValueError(f"hay valores faltantes en {', '.join(c for c in LEER if personas[c].isna().any())}")
    if (personas.groupby("ID").W_ANO.nunique() > 1).any():
        raise MetodoDistinto("el peso W_ANO cambia dentro de un hogar")
    h = personas[personas.nper == 1].set_index("ID")
    h["personas"] = personas.groupby("ID").size().reindex(h.index)
    for medida, (linea, marca) in MEDIDAS.items():
        h[medida] = (h.YDA_SVL < h[linea]).astype(int)
        if distintos := int((h[medida] != h[marca]).sum()):
            raise MetodoDistinto(f"{distintos} hogares con YDA_SVL < {linea} distinto de {marca}")
    return h


def incidencia(h: pd.DataFrame, medida: str, unidad: str) -> dict:
    """Porcentaje de hogares o de personas bajo la línea, con su margen y su CV (`estimar` de F3.9b1)."""
    m = h.personas if unidad == "personas" else pd.Series(1.0, index=h.index)
    g = pd.DataFrame({"W_ANO": h.W_ANO, "y": h[medida] * m, "HT19": m})
    est = estimar(g, "pc")  # razón Σw·y / Σw·m
    return {**est, "valor": 100 * est["valor"], "margen_error_95": 100 * est["margen_error_95"]}


def comparar(h: pd.DataFrame, anio: int) -> pd.DataFrame:
    """País, Montevideo, Interior y sus áreas contra los Cuadros 9 y 10 del informe (AC-PB19)."""
    if anio not in PUBLICADOS:
        raise ValueError(f"{anio}: faltan los valores publicados del informe en PUBLICADOS")
    filas = []
    for unidad, publicados in PUBLICADOS[anio].items():
        for territorio, (valor, margen) in publicados.items():
            if not (region := h[REGIONES[territorio](h)]).shape[0]:
                raise ValueError(f"la base no tiene hogares de {territorio}")
            calc = incidencia(region, "pobreza", unidad)["valor"]
            filas.append({"unidad": unidad, "territorio_id": territorio, "calculado": calc, "publicado": valor,
                          "margen": margen, "dentro": abs(calc - valor) <= margen})
    return pd.DataFrame(filas)


def calcular(h: pd.DataFrame, anio: int, meta: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(filas a escribir, filas excluidas por CV > 15 %) para cada departamento e indicador (AC-PB20, AC-PB21)."""
    filas = []
    for dpto, g in h.groupby("dpto"):
        if len(g) < 2:
            raise ValueError(f"departamento {dpto}: menos de 2 hogares, no se puede estimar la varianza")
        for medida, (linea, marca) in MEDIDAS.items():
            for unidad in UNIDADES:
                est = incidencia(g, medida, unidad)
                por_personas = ", con el número de integrantes de cada hogar" if unidad == "personas" else ""
                filas.append({
                    "indicador": f"{medida}_{unidad}_calc", "territorio_id": f"INE-2023/departamento/{int(dpto):02d}",
                    "periodo": str(anio), "valor": est["valor"], "margen_error_95": est["margen_error_95"],
                    "cv": est["cv"], "n_hogares": est["n_hogares"], "efecto_diseno": est["kish"],
                    "metodo": METODO.format(anio=anio, linea=LINEA[medida], variable=linea, marca=marca, unidad=unidad,
                                            por_personas=por_personas),
                    "microdatos_url": meta["url"], "microdatos_sha256": meta["sha256"],
                    "microdatos_bajada": meta["bajada"],
                })
    t = pd.DataFrame(filas, columns=COLUMNAS)
    alto = t.cv > CV_MAXIMO
    return t[~alto].reset_index(drop=True), t[alto].reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("base", type=Path, help="CSV de la base anual (implantación) de la ECH")
    p.add_argument("--anio", type=int, default=2025)
    p.add_argument("--bajada", required=True, help="fecha en que el mantenedor bajó la base (AAAA-MM-DD)")
    p.add_argument("--url", required=True, help=f"página del catálogo de microdatos del INE (2025: {URL_CATALOGO})")
    p.add_argument("--salida", type=Path, default=RAIZ / "fuentes" / "calculados")
    a = p.parse_args(argv)

    h = hogares(pd.read_csv(a.base, usecols=LEER, low_memory=False))
    comparacion = comparar(h, a.anio)
    print(comparacion.to_string(index=False, float_format="%.2f"))
    if not comparacion.dentro.all():
        print(f"{a.anio}: no reproduce al INE dentro de su margen; no se escribe nada (AC-PB19).")
        return 1
    meta = {"url": a.url, "sha256": sha256_archivo(a.base), "bajada": a.bajada}
    filas, excluidos = calcular(h, a.anio, meta)
    a.salida.mkdir(parents=True, exist_ok=True)
    destino = a.salida / f"ech_pobreza_departamentos_{a.anio}.csv"
    filas.to_csv(destino, index=False, float_format="%.6f")
    print(f"{destino.relative_to(RAIZ) if destino.is_relative_to(RAIZ) else destino}: {len(filas)} valores")
    for r in excluidos.itertuples():
        print(f"no se publica (AC-PB21, CV {100 * r.cv:.1f} % > 15 %): {r.indicador} {r.territorio_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
