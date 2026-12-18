"""F5.6c (#367): tasas de delitos por 100.000 habitantes (AC-C14, AC-C15; decisiones D2 y D4).

`<indicador>_tasa` = conteo / población × 100.000, sin redondear, `es_derivado = true`. La población sale de las tablas
ya cargadas en la salida:

- **País y departamento:** INE, revisión 2025, del mismo año: `pob_estimada_30jun` hasta 2023 y `pob_proyectada_30jun`
  desde 2024 (`ine_poblacion.py`). Los homicidios del país incluyen cárceles; los de los departamentos, no.
- **Barrio:** `pob_total` del Censo 2023 (`POB_TOT_23`), para todos los años.
- **Seccional:** Σ(`pob_total` del segmento × `peso` de la correspondencia `interseca`), para todos los años. Es una
  estimación: la tasa lleva `es_estimado = true`. Esa población solo divide; no se guarda como valor (SYSTEM.md §4).
- Sin población, o con menos de 1.000 habitantes, no hay tasa: queda solo el conteo.

Cada tasa conserva el `captura_id` de su conteo; la fuente de la población está en `formula` y `nota`.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from mi_delitos import FUENTE_ID, VERSION_GEO_MI
from mi_delitos import INDICADORES as CONTEOS

POR = 100_000
POBLACION_MINIMA = 1_000
ANUALES = ("pob_estimada_30jun", "pob_proyectada_30jun")  # años disjuntos: 1996–2023 y desde 2024
CENSO = "pob_total"
ANUAL = r"/(?:pais|departamento)/"  # niveles con población del mismo año


class ErrorTasas(ValueError):
    pass


def codigo_tasa(indicador: str) -> str:
    return f"{indicador}_tasa"


def poblacion_seccionales(censo: pd.Series, correspondencias: pd.DataFrame) -> pd.Series:
    """AC-C15: Σ(población del segmento × peso) por seccional. `censo`: población por territorio_id."""
    c = correspondencias
    c = c[(c.tipo == "interseca") & c.origen_id.str.contains("/segmento/")
          & c.destino_id.str.startswith(f"{VERSION_GEO_MI}/seccional_policial/")]
    return (c.origen_id.map(censo).astype(float) * c.peso.astype(float)).groupby(c.destino_id).sum()


def poblacion(salida: Path) -> pd.DataFrame:
    """La población que divide: territorio_id, periodo (None = vale para todos los años), poblacion, estimada."""
    o = pd.read_parquet(Path(salida) / "observaciones.parquet",
                        columns=["indicador", "territorio_id", "periodo", "valor"])
    faltan = [i for i in (*ANUALES, CENSO) if not o.indicador.eq(i).any()]
    if faltan:
        raise ErrorTasas(f"Falta la población para las tasas: {faltan} (correr antes pipeline/ine_poblacion.py y "
                         "pipeline/territorios_2023.py)")
    anual = o[o.indicador.isin(ANUALES)]
    censo = o[o.indicador == CENSO].set_index("territorio_id").valor
    corr = pd.read_parquet(Path(salida) / "correspondencias.parquet")
    if not corr.destino_id.str.startswith(f"{VERSION_GEO_MI}/").any():  # p. ej. si el Censo las reescribió
        raise ErrorTasas("Falta la población de las seccionales: no hay correspondencias de la capa del MI (correr "
                         "antes pipeline/mi_seccionales.py)")
    secc = poblacion_seccionales(censo, corr)
    barrios = censo[censo.index.str.contains("/barrio_mvd/")]
    return pd.concat([
        pd.DataFrame({"territorio_id": anual.territorio_id, "periodo": anual.periodo, "poblacion": anual.valor,
                      "estimada": False}),
        pd.DataFrame({"territorio_id": barrios.index, "periodo": None, "poblacion": barrios.values, "estimada": False}),
        pd.DataFrame({"territorio_id": secc.index, "periodo": None, "poblacion": secc.values, "estimada": True}),
    ], ignore_index=True)


def calcular(conteos: pd.DataFrame, pob: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    """(tasas con la forma de `observaciones`, {territorio sin tasa: su población, 0 si no tiene})."""
    conteos = conteos[conteos.indicador.isin(CONTEOS)]  # sin tasa de los homicidios en cárceles (#416)
    anual = conteos.territorio_id.str.contains(ANUAL)
    a = conteos[anual].merge(pob[pob.periodo.notna()], on=["territorio_id", "periodo"], how="left")
    sin_anio = a[a.poblacion.isna()]
    if len(sin_anio):  # el país y los departamentos siempre tienen población: un año sin ella es un insumo viejo
        raise ErrorTasas("Sin población del INE para el mismo año: "
                         f"{sorted(set(zip(sin_anio.territorio_id, sin_anio.periodo)))[:5]}")
    b = conteos[~anual].merge(pob[pob.periodo.isna()].drop(columns="periodo"), on="territorio_id", how="left")
    t = pd.concat([x for x in (a, b) if len(x)], ignore_index=True)
    t["poblacion"] = t.poblacion.fillna(0.0)
    chica = t.poblacion < POBLACION_MINIMA
    sin_tasa = t[chica].groupby("territorio_id").poblacion.first().to_dict()
    t = t[~chica]
    t = t.assign(indicador=t.indicador.map(codigo_tasa), valor=t.valor / t.poblacion * POR,
                 es_estimado=t.estimada.astype(bool))
    return t[list(conteos.columns)].reset_index(drop=True), sin_tasa


def indicadores() -> pd.DataFrame:
    """Las tasas del catálogo: `formula` y la fuente de la población de cada nivel (AC-C14)."""
    filas = []
    for codigo, (nombre, _, delito) in CONTEOS.items():
        homicidios = delito is None
        chicos = "seccionales" if homicidios else "barrios y seccionales"
        nota = ("Calculada por el observatorio. Población: INE, estimaciones y proyecciones (revisión 2025) del mismo "
                f"año en país y departamentos; Censo 2023 para todos los años en {chicos}. La población de cada "
                "seccional se estima por la parte del área de cada segmento censal que le corresponde. Sin tasa con "
                "menos de 1.000 habitantes.")
        if homicidios:
            nota += " La tasa del país incluye las víctimas en cárceles; las de los departamentos, no."
        filas.append({
            "codigo": codigo_tasa(codigo), "nombre": f"Tasa de {nombre[0].lower()}{nombre[1:]}",
            "unidad": "por 100.000 habitantes", "tema": "Seguridad", "columna_origen": codigo, "fuente_id": FUENTE_ID,
            "nota": nota, "es_derivado": True,
            "formula": f"{codigo} / población × 100.000 (población: {ANUALES[0]} hasta 2023 y {ANUALES[1]} desde 2024 "
                       f"en país y departamentos; {CENSO} del Censo 2023 en {chicos})"})
    return pd.DataFrame(filas)
