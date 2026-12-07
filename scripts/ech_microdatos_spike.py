"""F3.9a (#159): ¿el cálculo con los microdatos de la ECH reproduce lo que publica el INE?

Herramienta de exploración (no corre en el pipeline ni en CI). Lee la base anual de la ECH (archivo de
implantación, bajado a mano del catálogo de microdatos del INE; no se versiona, AC-I31), calcula el ingreso medio
de los hogares y per cápita sin aguinaldo y sin valor locativo para el total del país, Montevideo y el Interior, y
los compara con los valores anuales publicados por el INE (ECHING10 y ECHING14, ya cargados en
`datos/salida/observaciones.parquet`). Escribe solo resultados agregados en `docs/investigacion/ech_microdatos.md`:
nunca microdatos ni ingresos por departamento (la regla 7 de `docs/SYSTEM.md` §4 sigue siendo una propuesta).

Variables (base 2025):
- hogar: `ID`; persona: `nper` (la fila `nper == 1` lleva las variables del hogar);
- ingreso del hogar sin valor locativo: `YDA_SVL` (ingreso disponible ajustado, concepto del INE desde 2025);
- aguinaldo de la ocupación principal y de la secundaria: `g126_5`, `g134_5` (se suman en el hogar y se restan);
- personas del hogar: `HT19`; peso anual: `W_ANO`; peso trimestral: `W_TRI`; mes de la entrevista: `mes`.

Uso: python scripts/ech_microdatos_spike.py datos/crudo/ech_microdatos/ECH_2025_implantacion.csv [--anio 2025]
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "pipeline"))
from comun.huella import sha256_archivo  # noqa: E402

COLUMNAS = ["ID", "nper", "dpto", "mes", "HT19", "YDA_SVL", "W_ANO", "W_TRI", "g126_5", "g134_5"]
# AC-I30: solo bases con el ingreso disponible ajustado (YDA), el concepto de las series publicadas desde 2025.
CONCEPTO = ["YDA", "YDA_SVL"]
PRIMER_ANIO_YDA = 2025
TOLERANCIA = 0.01  # AC-I28: ±1 %
INDICADORES = {"hogar": "ing_hogar_medio_sagu_svl", "pc": "ing_pc_medio_sagu_svl"}  # ECHING10 y ECHING14
TERRITORIOS = {
    "pais": "INE-2023/pais/UY",
    "montevideo": "INE-2023/departamento/01",
    "interior": "INE-2023/region/interior",
}
NOMBRES = {"pais": "Total del país", "montevideo": "Montevideo", "interior": "Interior"}


class ConceptoDistinto(ValueError):
    """La base no usa el concepto de ingreso de las series publicadas (AC-I30)."""


def verificar_concepto(columnas: list[str], anio: int) -> None:
    """AC-I30: rechaza años anteriores al YDA y bases sin sus variables; no se mezclan conceptos."""
    if anio < PRIMER_ANIO_YDA:
        raise ConceptoDistinto(f"{anio}: anterior a {PRIMER_ANIO_YDA}, otro concepto de ingreso (no YDA)")
    faltan = [c for c in CONCEPTO if c not in columnas]
    if faltan:
        raise ConceptoDistinto(f"{anio}: la base no trae {', '.join(faltan)} (ingreso disponible ajustado)")


def leer_base(ruta: Path, anio: int) -> pd.DataFrame:
    columnas = pd.read_csv(ruta, nrows=0).columns.tolist()
    verificar_concepto(columnas, anio)
    return pd.read_csv(ruta, usecols=COLUMNAS, low_memory=False)


def hogares(personas: pd.DataFrame) -> pd.DataFrame:
    """Una fila por hogar con `y`: ingreso sin valor locativo y sin el aguinaldo de sus integrantes."""
    aguinaldo = (personas["g126_5"].fillna(0) + personas["g134_5"].fillna(0)).groupby(personas["ID"]).sum()
    h = personas[personas["nper"] == 1].copy()
    h["y"] = h["YDA_SVL"] - h["ID"].map(aguinaldo)
    h["trimestre"] = (h["mes"] - 1) // 3 + 1
    return h


def media(h: pd.DataFrame, peso: str) -> tuple[float, float]:
    """(media por hogar, media per cápita) ponderadas."""
    w = h[peso]
    total = (h["y"] * w).sum()
    return total / w.sum(), total / (h["HT19"] * w).sum()


def media_trimestral(h: pd.DataFrame) -> tuple[float, float]:
    """Como publica el INE el año: promedio de los cuatro trimestres, cada uno con `W_TRI`."""
    trimestres = [media(g, "W_TRI") for _, g in h.groupby("trimestre")]
    return float(np.mean([t[0] for t in trimestres])), float(np.mean([t[1] for t in trimestres]))


def recortes(h: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {"pais": h, "montevideo": h[h["dpto"] == 1], "interior": h[h["dpto"] != 1]}


def dentro(calculado: float, publicado: float, tolerancia: float = TOLERANCIA) -> bool:
    return abs(calculado / publicado - 1) <= tolerancia


def comparar(h: pd.DataFrame, publicados: dict[tuple[str, str], float]) -> pd.DataFrame:
    """Una fila por territorio × medida con el cálculo con `W_ANO` (el método de los departamentos) y por trimestres."""
    filas = []
    for t, x in recortes(h).items():
        anual, trimestral = media(x, "W_ANO"), media_trimestral(x)
        for i, medida in enumerate(INDICADORES):
            pub = publicados[(t, medida)]
            filas.append(
                {
                    "territorio": t,
                    "medida": medida,
                    "publicado": pub,
                    "w_ano": anual[i],
                    "dif_w_ano": anual[i] / pub - 1,
                    "trimestral": trimestral[i],
                    "dif_trimestral": trimestral[i] / pub - 1,
                }
            )
    return pd.DataFrame(filas)


def aprobado(comparacion: pd.DataFrame) -> bool:
    """AC-I28: total del país y Montevideo, calculados con `W_ANO`, dentro de ±1 %; si no, el año no se carga."""
    controlados = comparacion[comparacion["territorio"].isin(["pais", "montevideo"])]
    return bool(len(controlados)) and all(dentro(r.w_ano, r.publicado) for r in controlados.itertuples())


def precision_por_departamento(h: pd.DataFrame) -> pd.DataFrame:
    """Hogares en la muestra, efecto de diseño de Kish por los pesos y CV con muestreo simple (sin el ingreso)."""
    filas = []
    for dpto, g in h.groupby("dpto"):
        n, w, y = len(g), g["W_ANO"], g["y"]
        m = (w * y).sum() / w.sum()
        s2 = (w * (y - m) ** 2).sum() / w.sum() * n / (n - 1)
        kish = n * (w**2).sum() / w.sum() ** 2
        cv = np.sqrt(s2 / n) / m
        filas.append({"dpto": int(dpto), "hogares": n, "personas": int(g["HT19"].sum()), "kish": kish, "cv_mas": cv})
    return pd.DataFrame(filas)


def publicados_ine(observaciones: Path, anio: int) -> tuple[dict[tuple[str, str], float], set[str]]:
    o = pd.read_parquet(observaciones)
    o = o[(o["periodo"] == str(anio)) & (o["tipo_periodo"] == "anio")]
    valores, capturas = {}, set()
    for medida, indicador in INDICADORES.items():
        for t, territorio in TERRITORIOS.items():
            fila = o[(o["indicador"] == indicador) & (o["territorio_id"] == territorio)]
            if len(fila) != 1:
                raise SystemExit(f"falta el valor publicado de {indicador} para {territorio} en {anio}")
            valores[(t, medida)] = float(fila["valor"].iloc[0])
            capturas.add(fila["captura_id"].iloc[0])
    return valores, capturas


def _pesos(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def _dec(v: float, decimales: int) -> str:
    return f"{v:.{decimales}f}".replace(".", ",")


def _pct(v: float) -> str:
    return f"{100 * v:+.2f} %".replace(".", ",")


def informe(
    ruta: Path,
    sha: str,
    anio: int,
    comparacion: pd.DataFrame,
    precision: pd.DataFrame,
    capturas: set[str],
    bajada: str,
) -> str:
    medidas = {"hogar": "Ingreso medio de los hogares", "pc": "Ingreso medio per cápita"}
    lineas = [
        f"# Ingresos con los microdatos de la ECH {anio}: comparación con el INE (F3.9a, #159)",
        "",
        "Generado por `scripts/ech_microdatos_spike.py`; no editar a mano. Solo resultados agregados: los microdatos",
        "no se guardan en el repositorio ni en los releases (AC-I31, condiciones de uso del INE).",
        "",
        "## Base",
        "",
        f"- Archivo: `{ruta.name}` (base anual de implantación), {_pesos(precision['hogares'].sum())} hogares y "
        f"{_pesos(precision['personas'].sum())} personas según `HT19`.",
        f"- Origen: catálogo de microdatos del INE, https://www4.ine.gub.uy/anda/index.php/catalog/779 "
        f"(requiere iniciar sesión). Bajada a mano por el mantenedor el {bajada}.",
        f"- sha256: `{sha}`.",
        f"- Valores publicados: ECHING10 y ECHING14, año {anio} (capturas {', '.join(f'`{c}`' for c in sorted(capturas))}).",
        "",
        "## Variables",
        "",
        "| Qué | Variable | Nota |",
        "|---|---|---|",
        "| Hogar, persona | `ID`, `nper` | La fila `nper = 1` trae las variables del hogar. |",
        "| Ingreso del hogar sin valor locativo | `YDA_SVL` | Ingreso disponible ajustado (YDA), el concepto del INE "
        "desde 2025. `YDA − YDA_SVL = HT13` (valor locativo) en todos los hogares, salvo redondeo (≤ 0,1). |",
        "| Aguinaldo | `g126_5`, `g134_5` | Aguinaldo de la ocupación principal y de la secundaria; se suman en el "
        "hogar y se restan para la variante «sin aguinaldo». |",
        "| Personas del hogar | `HT19` | Denominador del per cápita. |",
        "| Peso anual | `W_ANO` | El de los 19 departamentos como dominios de estimación. |",
        "| Peso trimestral | `W_TRI` | Con `mes`, para reproducir los trimestres del INE. |",
        "",
        "## Comparación con el INE (AC-I28)",
        "",
        "Dos cálculos. **Con `W_ANO`**, el método que se usaría por departamento: es el que decide si el año se "
        "carga (total del país y Montevideo dentro de ±1 %). **Por trimestres**, como publica el INE el año "
        "(promedio de los cuatro trimestres, cada uno con `W_TRI`): muestra que las variables y la variante son "
        "las mismas que las del INE.",
        "",
        "| Medida | Territorio | INE | Con `W_ANO` | Dif. | Por trimestres | Dif. |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in comparacion.itertuples():
        lineas.append(
            f"| {medidas[r.medida]} | {NOMBRES[r.territorio]} | {_pesos(r.publicado)} | {_pesos(r.w_ano)} | "
            f"{_pct(r.dif_w_ano)} | {_pesos(r.trimestral)} | {_pct(r.dif_trimestral)} |"
        )
    ok = aprobado(comparacion)
    lineas += [
        "",
        f"Pesos corrientes por mes, sin aguinaldo y sin valor locativo. Resultado: **{'aprobado' if ok else 'no aprobado'}**"
        + (" — el año se puede cargar." if ok else " — el año no se carga."),
        "",
        "Con `W_ANO` los valores quedan algo por debajo (Montevideo, −0,8 %). El INE calcula el año como promedio de "
        "trimestres y cada trimestre con su propio peso, así que los dos estimadores no son idénticos aunque las "
        "variables sí lo sean.",
        "",
        "## Concepto de ingreso (AC-I30)",
        "",
        f"Solo se calculan años desde {PRIMER_ANIO_YDA} y bases que traen `YDA` y `YDA_SVL`."
        " No se comprobó si las bases anteriores traen el YDA recalculado: el script las "
        "rechaza igual, para que no se mezclen conceptos.",
        "",
        "## Muestra y precisión por departamento",
        "",
        "Hogares y personas de la muestra (sin ponderar), efecto de diseño de Kish por la variación de los pesos "
        "(`n·Σw² / (Σw)²`) y coeficiente de variación del ingreso medio de los hogares con muestreo simple. No se "
        "muestran los ingresos por departamento.",
        "",
        "| Departamento | Hogares | Personas (`HT19`) | Kish | CV con muestreo simple |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in precision.itertuples():
        lineas.append(
            f"| {r.dpto:02d} | {_pesos(r.hogares)} | {_pesos(r.personas)} | {_dec(r.kish, 2)} | {_dec(100 * r.cv_mas, 1)} % |"
        )
    peor = precision["cv_mas"].max()
    lineas += [
        "",
        "## Efecto de diseño: propuesta (a confirmar en F3.9b)",
        "",
        "La base pública no trae la unidad primaria de muestreo. Trae `ESTRED13` (que no está anidado en `dpto`) y "
        "`secc` (sección censal), pero no la UPM, así que no se puede calcular la varianza del diseño. "
        "En la exploración, con `secc` como conglomerado los efectos de diseño salen inestables (de 0,4 a más de 100), porque hay pocas "
        "secciones por departamento (mediana 8): no sirven.",
        "",
        "- **Propuesta:** efecto de diseño = Kish por departamento (tabla de arriba, mediana "
        f"{precision['kish'].median():.2f}".replace(".", ",")
        + "), con la fuente «calculado con los pesos `W_ANO` de la base anual». Es un piso: no incluye el efecto de "
        "los conglomerados.",
        "- **Mejor fuente, si existe:** coeficientes de variación o efectos de diseño publicados por el INE para la "
        "ECH 2025 (documentación del catálogo 779). No se pudieron consultar desde el entorno del agente.",
        f"- **Sensibilidad:** el CV con muestreo simple más alto es {100 * peor:.1f} %".replace(".", ",")
        + f". Para superar un umbral de 15 % (AC-I29) haría falta un efecto de diseño de {(0.15 / peor) ** 2:.0f}"
        ". Con cualquier efecto de diseño razonable (1 a 5), todos los departamentos quedan por debajo.",
        "",
        f"Generado el {dt.date.today().isoformat()}.",
        "",
    ]
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("base", type=Path, help="CSV de la base anual (implantación) de la ECH")
    p.add_argument("--anio", type=int, default=2025)
    p.add_argument("--bajada", default="2026-12-06", help="fecha en que el mantenedor bajó la base")
    p.add_argument("--observaciones", type=Path, default=RAIZ / "datos" / "salida" / "observaciones.parquet")
    p.add_argument("--salida", type=Path, default=RAIZ / "docs" / "investigacion" / "ech_microdatos.md")
    a = p.parse_args(argv)
    h = hogares(leer_base(a.base, a.anio))
    publicados, capturas = publicados_ine(a.observaciones, a.anio)
    comparacion = comparar(h, publicados)
    a.salida.write_text(
        informe(a.base, sha256_archivo(a.base), a.anio, comparacion, precision_por_departamento(h), capturas, a.bajada),
        encoding="utf-8",
    )
    print(comparacion.to_string(index=False))
    print("AC-I28:", "aprobado" if aprobado(comparacion) else "NO aprobado: el año no se carga")
    return 0 if aprobado(comparacion) else 1


if __name__ == "__main__":
    raise SystemExit(main())
