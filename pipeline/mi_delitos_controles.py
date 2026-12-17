"""F5.7 (#311): controles de calidad de los delitos del MI. Los usa `mi_delitos_cargar.py` antes de publicar.

Sobre los valores por indicador, territorio y año, y los `restos` (filas que no entran en ningún territorio de un nivel,
`mi_delitos.Conteos`):

- AC-C17  19 departamentos (+ centros carcelarios, solo en homicidios) = país.              Falla.
- AC-C18  seccionales + filas sin seccional = su departamento.                              Falla.
- AC-C19  barrios + «SIN CLASIFICAR» = Montevideo (todos menos homicidios).                 Falla.
- AC-C20  todo departamento tiene todos los años completos desde 2013; conteos y tasas ≥ 0. Falla.
- AC-C21  país contra las cifras oficiales del registro, diferencias de más de 1 %.         Advertencia.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from mi_delitos import INDICADORES, PAIS, PRIMER_ANIO
from mi_delitos_tasas import codigo_tasa
from territorios_2023 import NOMBRES_DEPTO, tid

from comun.controles import Controles

HOMICIDIOS = "crim_homicidios"
MONTEVIDEO = tid("departamento", "01")
TOLERANCIA_OFICIAL = 0.01
# Cifra oficial de un concepto más amplio que el nuestro: se muestra como referencia, sin advertencia (registro)
REFERENCIAS = {"violencia_domestica_y_asociados": "crim_violencia_domestica"}
GRUPO = ["indicador", "periodo", "padre"]


def num(v: float, decimales: int = 0) -> str:
    return f"{v:,.{decimales}f}".translate(str.maketrans(",.", ".,"))


def padre(territorio_id: str, nivel: str) -> str:
    """El territorio en el que suman los de `nivel`: las dos primeras cifras de CODIGOSECC son su departamento."""
    if nivel == "departamento":
        return PAIS
    return MONTEVIDEO if nivel == "barrio_mvd" else tid("departamento", territorio_id.rsplit("/", 1)[1][:2])


def diferencias(conteos: pd.DataFrame, restos: pd.DataFrame, nivel: str, indicadores: list[str]) -> pd.DataFrame:
    """Donde la suma de los territorios de `nivel` más sus restos no da el total publicado del territorio que suman."""
    c = conteos[conteos.indicador.isin(indicadores)]
    hijos = c[c.territorio_id.str.contains(f"/{nivel}/")]
    hijos = hijos.assign(padre=[padre(t, nivel) for t in hijos.territorio_id])
    r = restos[(restos.nivel == nivel) & restos.indicador.isin(indicadores)]
    if nivel == "departamento":  # solo los homicidios tienen filas sin departamento (cárceles)
        r = r[r.indicador == HOMICIDIOS]
    suma = pd.concat([hijos[[*GRUPO, "valor"]], r[[*GRUPO, "n"]].rename(columns={"n": "valor"})]).groupby(GRUPO).valor.sum()
    padres = {"departamento": [PAIS], "barrio_mvd": [MONTEVIDEO]}.get(
        nivel, [tid("departamento", d) for d in NOMBRES_DEPTO])
    total = c[c.territorio_id.isin(padres)].rename(columns={"territorio_id": "padre"}).set_index(GRUPO).valor
    m = pd.concat([total.rename("total"), suma.rename("suma")], axis=1).astype(float).reset_index()
    m["suma"] = m.suma.fillna(0)  # un departamento sin territorios ni restos suma 0; un total que falta no cierra
    return m[~np.isclose(m.total, m.suma, rtol=0, atol=1e-6)]


def detalle(d: pd.DataFrame, bien: str) -> str:
    """Cuántas diferencias y las tres primeras; `bien` si no hay ninguna."""
    if d.empty:
        return bien
    casos = [f"{f.indicador} {f.periodo} {f.padre}: suma {f.suma:g}, total {f.total:g}" for f in d.head(3).itertuples()]
    return f"{len(d)} no cierran: " + "; ".join(casos)


def faltantes(conteos: pd.DataFrame) -> list[str]:
    """AC-C20: indicador, departamento y año sin valor, desde 2013 hasta el último año cargado de cada indicador."""
    deptos = [tid("departamento", d) for d in NOMBRES_DEPTO]
    hay = conteos.dropna(subset=["valor"])
    faltan = []
    for ind in INDICADORES:
        o = hay[hay.indicador == ind]
        if o.empty:
            faltan.append(f"{ind}: sin valores")
            continue
        tiene = set(zip(o.territorio_id, o.periodo))
        faltan += [f"{ind} {a} {d}" for a in range(PRIMER_ANIO, int(o.periodo.max()) + 1) for d in deptos
                   if (d, str(a)) not in tiene]
    return faltan


def controles(obs: pd.DataFrame, restos: pd.DataFrame) -> Controles:
    """AC-C17 a AC-C20. `obs`: conteos y, si están, tasas."""
    c = Controles()
    conteos = obs[obs.indicador.isin(INDICADORES)]
    restos = restos.assign(periodo=restos.anio.astype(int).astype(str))
    anios = conteos.periodo.nunique()
    otros = [i for i in INDICADORES if i != HOMICIDIOS]
    for nombre, nivel, indicadores in (
            ("AC-C17 Departamentos (+ cárceles en homicidios) = país", "departamento", list(INDICADORES)),
            ("AC-C18 Seccionales + filas sin seccional = departamento", "seccional_policial", list(INDICADORES)),
            ("AC-C19 Barrios + SIN CLASIFICAR = Montevideo (sin homicidios)", "barrio_mvd", otros)):
        d = diferencias(conteos, restos, nivel, indicadores)
        c.chk(nombre, d.empty, detalle(d, f"{len(indicadores)} indicadores, {anios} años"))
    faltan = faltantes(conteos)
    c.chk(f"AC-C20 Todo departamento tiene todos los años completos desde {PRIMER_ANIO}", not faltan,
          f"faltan {len(faltan)}: " + "; ".join(faltan[:3]) if faltan else f"{anios} años")
    malos = obs[~(obs.valor >= 0) | np.isinf(obs.valor)]  # NaN tampoco es ≥ 0
    c.chk("AC-C20 Conteos y tasas ≥ 0", malos.empty, "; ".join(
        f"{f.indicador} {f.periodo} {f.territorio_id}: {f.valor:g}" for f in malos.head(3).itertuples())
        or f"{num(len(obs))} valores")
    return c


def comparar_oficiales(obs: pd.DataFrame, cifras: list[dict]) -> list[dict]:
    """AC-C21: cada cifra oficial del registro con nuestro valor del país. Las de años sin cargar no se comparan."""
    pais = obs[obs.territorio_id == PAIS].set_index(["indicador", "periodo"]).valor
    filas = []
    for fuente in cifras:
        for clave, valores in fuente["valores"].items():
            ind = REFERENCIAS.get(clave, clave)
            if ind not in INDICADORES:
                raise ValueError(f"cifras_oficiales: «{clave}» no es un indicador de la fuente")
            for anio, oficial in sorted(valores.items()):
                if (ind, str(anio)) not in pais.index:
                    continue
                valor = float(pais[ind, str(anio)])
                dif = valor / oficial - 1
                filas.append({"indicador": ind, "anio": int(anio), "valor": valor, "oficial": oficial, "dif": dif,
                              "fuente": fuente["fuente"], "referencia": clave in REFERENCIAS,
                              "advierte": clave not in REFERENCIAS and abs(valor - oficial) > TOLERANCIA_OFICIAL * oficial})
    return filas


def advertencias_oficiales(comparadas: list[dict]) -> list[str]:
    return [f"{f['indicador']} {f['anio']}, país: {num(f['valor'])} y la cifra oficial es {num(f['oficial'])} "
            f"({'+' if f['dif'] > 0 else ''}{num(f['dif'] * 100, 1)} %; {f['fuente']})" for f in comparadas if f["advierte"]]


def advertencias_de_anios(antes: pd.DataFrame | None, obs: pd.DataFrame) -> list[str]:
    """Por indicador (los dos archivos se actualizan por separado): los años ya publicados que el archivo dejó de traer
    completos y los que dan 0 en todo el país (la carga pone 0 donde no hay filas: más que un 0, es un dato que falta)."""
    avisos = []
    for ind in INDICADORES:
        o = obs[obs.indicador == ind]
        if antes is not None and (perdidos := sorted(set(antes[antes.indicador == ind].periodo) - set(o.periodo))):
            avisos.append(f"{ind}: años publicados antes que el archivo ya no trae completos: {', '.join(perdidos)}")
        if en_cero := sorted(o[(o.territorio_id == PAIS) & (o.valor == 0)].periodo):
            avisos.append(f"{ind}: 0 en todo el país en {', '.join(en_cero)}; puede faltar en el archivo")
    return avisos


def seccion_controles(c: Controles, comparadas: list[dict]) -> list[str]:
    lineas = ["### Controles", "", *c.tabla_md(), "", "### Cifras oficiales, país (AC-C21)", ""]
    if not comparadas:
        return [*lineas, "Ninguna cifra oficial es de un año cargado."]
    avisos = sum(f["advierte"] for f in comparadas)
    lineas += [f"{len(comparadas)} comparadas; {avisos} con más de {num(TOLERANCIA_OFICIAL * 100)} % de diferencia "
               "(advertencia, no frenan la carga).", "",
               "| Indicador | Año | Cargado | Oficial | Diferencia (%) | |", "|---|---|---:|---:|---:|---|"]
    return lineas + [f"| {f['indicador']} | {f['anio']} | {num(f['valor'])} | {num(f['oficial'])} | "
                     f"{num(f['dif'] * 100, 1)} | "
                     f"{'concepto oficial más amplio' if f['referencia'] else 'advertencia' if f['advierte'] else ''} |"
                     for f in comparadas]


def ultimos_valores(obs: pd.DataFrame) -> list[str]:
    """AC-C22: el último año de cada indicador en el país y en Montevideo, con su tasa."""
    v = obs.set_index(["indicador", "territorio_id", "periodo"]).valor
    lineas = ["### Últimos valores", "", "| Indicador | Año | País | Tasa | Montevideo | Tasa |", "|---|---|---:|---:|---:|---:|"]
    for ind, (nombre, _, _) in INDICADORES.items():
        anio = obs[obs.indicador == ind].periodo.max()
        celdas = []
        for t in (PAIS, MONTEVIDEO):
            tasa = v.get((codigo_tasa(ind), t, anio))
            celdas += [num(v[ind, t, anio]), "—" if tasa is None else num(tasa, 1)]
        lineas.append(f"| {nombre} | {anio} | {' | '.join(celdas)} |")
    return lineas
