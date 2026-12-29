"""F6.6 (#436): controles de calidad de la pobreza publicada por el INE y sus últimos valores para el reporte.

Sobre las observaciones en vigor de la fuente, con su `margen_error_95`. Una falla frena la carga, como en ingresos:
- AC-PB13  cada incidencia está entre 0 y 100, y la indigencia es ≤ la pobreza (mismo territorio, año y unidad);
- AC-PB14  mismo indicador y año: el país está entre Montevideo y el Interior. No se suma ni se promedia nada;
- AC-PB15  cada margen es > 0 y menor que su valor, salvo en los valores menores a 1 %.
"""

from __future__ import annotations

import pandas as pd
from ech_ingresos_cargar import _num

from comun.controles import Controles

PAIS, MVD = "INE-2023/pais/UY", "INE-2023/departamento/01"
INTERIOR = "INE-2023/region/interior"
NOMBRES = {PAIS: "Total país", MVD: "Montevideo", INTERIOR: "Interior",
           "INE-2023/region/interior-5000": "Interior: 5.000 o más",
           "INE-2023/region/interior-menores": "Interior: pequeñas y rurales"}
INCIDENCIAS = {"pobreza_personas": "Pobreza, personas", "pobreza_hogares": "Pobreza, hogares",
               "indigencia_personas": "Indigencia, personas", "indigencia_hogares": "Indigencia, hogares"}
LINEAS = {"linea_indigencia": "Línea de indigencia", "linea_pobreza_no_inquilinos": "Línea de pobreza, no inquilinos",
          "linea_pobreza_inquilinos": "Línea de pobreza, inquilinos"}


def _casos(df: pd.DataFrame, columnas: list[str], n: int = 3) -> str:
    if df.empty:
        return ""
    return f"{len(df)} casos: " + "; ".join(" ".join(map(str, f)) for f in df[columnas].head(n).itertuples(index=False))


def controles(obs: pd.DataFrame) -> Controles:
    c = Controles()

    def chk(nombre: str, mal: pd.DataFrame, columnas: list[str], comparados: int) -> None:
        # el detalle dice cuánto se comparó: un «OK» sin datos no es lo mismo que uno con todos
        c.chk(nombre, mal.empty, _casos(mal, columnas)
              or (f"{comparados} comparados" if comparados else "sin datos para comparar"))
    inc = obs[obs.tipo_periodo == "anio"]
    fila = ["indicador", "territorio_id", "periodo", "valor"]

    fuera = inc[~inc.valor.between(0, 100)]
    chk("AC-PB13 Cada incidencia está entre 0 y 100", fuera, fila, len(inc))
    w = inc.pivot(index=["territorio_id", "periodo"], columns="indicador", values="valor")
    for unidad in ("personas", "hogares"):
        pobreza, indigencia = f"pobreza_{unidad}", f"indigencia_{unidad}"
        x = w.reindex(columns=[pobreza, indigencia]).dropna()
        chk(f"AC-PB13 La indigencia no supera a la pobreza ({unidad})", x[x[indigencia] > x[pobreza]].reset_index(),
            ["territorio_id", "periodo", indigencia, pobreza], len(x))

    t = inc.pivot(index=["indicador", "periodo"], columns="territorio_id", values="valor").reindex(
        columns=[PAIS, MVD, INTERIOR]).dropna()
    mal = t[(t[PAIS] < t[[MVD, INTERIOR]].min(axis=1)) | (t[PAIS] > t[[MVD, INTERIOR]].max(axis=1))].reset_index()
    chk("AC-PB14 El país está entre Montevideo y el Interior", mal, ["indicador", "periodo", PAIS, MVD, INTERIOR], len(t))

    m = obs[obs.margen_error_95.notna()]
    mal = m[~(m.margen_error_95 > 0) | ((m.valor >= 1) & (m.margen_error_95 >= m.valor))]
    chk("AC-PB15 Cada margen es mayor que 0 y menor que su valor", mal, [*fila, "margen_error_95"], len(m))
    return c


def _tabla(obs: pd.DataFrame, indicadores: dict[str, str], titulo: str, decimales: int) -> list[str]:
    x = obs[obs.indicador.isin(indicadores)]
    if x.empty:
        return []
    ultimo = x.periodo.max()
    x = x[x.periodo == ultimo].set_index(["territorio_id", "indicador"])

    def celda(territorio, indicador):
        if (territorio, indicador) not in x.index:
            return "—"
        r = x.loc[(territorio, indicador)]
        margen = "" if pd.isna(r.margen_error_95) else f" (± {_num(r.margen_error_95, 1)})"
        return _num(r.valor, decimales) + margen
    territorios = [ter for ter in NOMBRES if ter in x.index.get_level_values(0)]
    return ["", f"{titulo} ({ultimo}):", "", "| Territorio | " + " | ".join(indicadores.values()) + " |",
            "|---|" + "---:|" * len(indicadores),
            *[f"| {NOMBRES[ter]} | " + " | ".join(celda(ter, i) for i in indicadores) + " |" for ter in territorios]]


def ultimos_valores(obs: pd.DataFrame) -> list[str]:
    """AC-PB16: las incidencias del último año, con su margen, y las líneas del último mes, por territorio."""
    return [*_tabla(obs, INCIDENCIAS, "Últimos valores, en porcentaje, con el margen de error al 95 % que publica el INE", 1),
            *_tabla(obs, LINEAS, "Últimas líneas per cápita, en pesos corrientes por mes", 2)]
