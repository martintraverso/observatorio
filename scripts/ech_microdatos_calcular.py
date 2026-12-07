"""F3.9b1 (#334): ingresos por departamento calculados con los microdatos de la ECH, en local, una vez por año.

Los microdatos no se versionan ni van a los releases (AC-I31): el mantenedor baja la base anual del catálogo del
INE a `datos/crudo/ech_microdatos/` y corre este script, que escribe solo el archivo agregado
`fuentes/calculados/ech_ingresos_departamentos_<año>.csv`. El pipeline carga ese archivo en CI (F3.9b2).

Método (`docs/PLAN_ingresos.md` → F3.9; decisiones del mantenedor del 2026-11-21 y 2026-12-06):
- ingreso del hogar sin aguinaldo y sin valor locativo: `YDA_SVL` menos el aguinaldo de sus integrantes (`g126_5` +
  `g134_5`), como en el spike F3.9a (#159), que reproduce las cifras del INE;
- media por hogar y per cápita (dividida por `HT19`) con el peso anual `W_ANO`, para los 19 departamentos;
- margen de error al 95 %: 1,96 × √(varianza de muestreo simple de la razón × efecto de diseño de Kish del
  departamento). Es una aproximación y una cota inferior: la base pública no trae la UPM;
- antes de escribir, el total del país y Montevideo tienen que quedar dentro de ±1 % de ECHING10/14 (AC-I28) y la
  base tiene que traer el YDA (AC-I30); si no, no se escribe nada;
- un valor con CV > 15 % no se escribe y se lista (AC-I29).

Uso: python scripts/ech_microdatos_calcular.py datos/crudo/ech_microdatos/ECH_2025_implantacion.csv \
     --anio 2025 --bajada 2026-12-06 --url https://www4.ine.gub.uy/anda/index.php/catalog/779
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ech_microdatos_spike as spike  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
URL_CATALOGO = "https://www4.ine.gub.uy/anda/index.php/catalog/779"  # ECH 2025; cada año tiene su catálogo
CV_MAXIMO = 0.15  # AC-I29, decisión del 2026-12-06: por encima no se publica
Z_95 = 1.96
INDICADORES = {"hogar": "ing_hogar_medio_sagu_svl_calc", "pc": "ing_pc_medio_sagu_svl_calc"}
COLUMNAS = [
    "indicador", "territorio_id", "periodo", "valor", "margen_error_95", "cv", "n_hogares", "efecto_diseno",
    "metodo", "microdatos_url", "microdatos_sha256", "microdatos_bajada",
]  # fmt: skip
METODO = (
    "Calculado por el observatorio con los microdatos de la ECH {anio} (INE, base anual): media ponderada con el peso "
    "anual W_ANO del ingreso del hogar sin valor locativo (YDA_SVL) menos el aguinaldo de sus integrantes "
    "(g126_5 + g134_5){per_capita}. Margen de error al 95 %: 1,96 × raíz de (varianza de muestreo simple × efecto "
    "de diseño de Kish del departamento, n·Σw²/(Σw)², calculado con los pesos W_ANO de la base anual de la ECH). "
    "Es una aproximación y una cota inferior: la base pública no trae la unidad primaria de muestreo."
)


PER_CAPITA = (
    "; per cápita: suma ponderada de esos ingresos dividida por la suma ponderada de los integrantes de los hogares "
    "(HT19), Σw·y / Σw·HT19, como el INE"
)


def estimar(h: pd.DataFrame, medida: str) -> dict:
    """Razón ponderada Σw·y / Σw·m (m = 1 por hogar, m = HT19 per cápita), su margen de error y su CV."""
    w, y = h["W_ANO"].astype(float), h["y"].astype(float)
    m = pd.Series(1.0, index=h.index) if medida == "hogar" else h["HT19"].astype(float)
    n = len(h)
    r = (w * y).sum() / (w * m).sum()
    e = y - r * m  # linealización de la razón
    s2 = (w * e**2).sum() / w.sum() * n / (n - 1)
    m_media = (w * m).sum() / w.sum()
    kish = n * (w**2).sum() / w.sum() ** 2
    se = np.sqrt(s2 / n * kish) / m_media
    return {"valor": r, "margen_error_95": Z_95 * se, "cv": se / r, "n_hogares": n, "kish": kish}


def calcular(h: pd.DataFrame, anio: int, meta: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(filas a escribir, filas excluidas por CV > 15 %) para cada departamento e indicador."""
    filas = []
    if h[["dpto", "y", "HT19", "W_ANO"]].isna().any().any():
        raise ValueError("hay valores faltantes en dpto, y, HT19 o W_ANO")
    for dpto, g in h.groupby("dpto"):
        if len(g) < 2:
            raise ValueError(f"departamento {dpto}: menos de 2 hogares, no se puede estimar la varianza")
        for medida, indicador in INDICADORES.items():
            est = estimar(g, medida)
            filas.append(
                {
                    "indicador": indicador,
                    "territorio_id": f"INE-2023/departamento/{int(dpto):02d}",
                    "periodo": str(anio),
                    "valor": est["valor"],
                    "margen_error_95": est["margen_error_95"],
                    "cv": est["cv"],
                    "n_hogares": est["n_hogares"],
                    "efecto_diseno": est["kish"],
                    "metodo": METODO.format(anio=anio, per_capita=PER_CAPITA * (medida == "pc")),
                    "microdatos_url": meta["url"],
                    "microdatos_sha256": meta["sha256"],
                    "microdatos_bajada": meta["bajada"],
                }
            )
    t = pd.DataFrame(filas, columns=COLUMNAS)
    alto = t["cv"] > CV_MAXIMO
    return t[~alto].reset_index(drop=True), t[alto].reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("base", type=Path, help="CSV de la base anual (implantación) de la ECH")
    p.add_argument("--anio", type=int, default=2025)
    p.add_argument("--bajada", required=True, help="fecha en que el mantenedor bajó la base (AAAA-MM-DD)")
    p.add_argument("--url", required=True, help=f"página del catálogo de microdatos del INE (2025: {URL_CATALOGO})")
    p.add_argument("--observaciones", type=Path, default=RAIZ / "datos" / "salida" / "observaciones.parquet")
    p.add_argument("--salida", type=Path, default=RAIZ / "fuentes" / "calculados")
    a = p.parse_args(argv)

    h = spike.hogares(spike.leer_base(a.base, a.anio))  # AC-I30: rechaza bases sin YDA
    publicados, _ = spike.publicados_ine(a.observaciones, a.anio)
    comparacion = spike.comparar(h, publicados)
    if not spike.aprobado(comparacion):  # AC-I28
        print(comparacion.to_string(index=False))
        print(f"{a.anio}: no reproduce al INE dentro de ±1 %; no se escribe nada (AC-I28).")
        return 1

    meta = {"url": a.url, "sha256": spike.sha256_archivo(a.base), "bajada": a.bajada}
    filas, excluidos = calcular(h, a.anio, meta)
    a.salida.mkdir(parents=True, exist_ok=True)
    destino = a.salida / f"ech_ingresos_departamentos_{a.anio}.csv"
    filas.to_csv(destino, index=False, float_format="%.6f")
    print(f"{destino.relative_to(RAIZ) if destino.is_relative_to(RAIZ) else destino}: {len(filas)} valores")
    for r in excluidos.itertuples():
        print(f"no se publica (AC-I29, CV {100 * r.cv:.1f} % > 15 %): {r.indicador} {r.territorio_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
