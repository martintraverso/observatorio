"""Escritura de las salidas: Parquet por tabla y una base DuckDB con todo."""

from __future__ import annotations

from pathlib import Path

import duckdb


def escribir_duckdb(salida: Path, tablas: list[str], geometria: dict[str, str] | None = None,
                    vistas: dict[str, str] | None = None) -> Path:
    """Crea `<salida>/observatorio.duckdb` desde `<salida>/<tabla>.parquet`.

    `geometria` = {tabla: columna_wkb}: la columna `geometry` del GeoParquet se guarda con ese nombre.
    `vistas` = {nombre: SELECT ...}.
    """
    db = Path(salida) / "observatorio.duckdb"
    db.unlink(missing_ok=True)
    geometria, vistas = geometria or {}, vistas or {}
    con = duckdb.connect(str(db))
    try:
        for t in tablas:
            origen = str(Path(salida) / f"{t}.parquet")
            if t in geometria:
                con.execute(f"CREATE TABLE {t} AS SELECT * EXCLUDE (geometry), geometry AS {geometria[t]} "
                            "FROM read_parquet(?)", [origen])
            else:
                con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_parquet(?)", [origen])
        for nombre, sql in vistas.items():
            con.execute(f"CREATE VIEW {nombre} AS {sql}")
    finally:
        con.close()
    return db


# ---------------------------------------------------------------- varias fuentes (F2.5c)
#
# Cada fuente escribe lo suyo en <salida>/fuentes/<fuente_id>/ (observaciones, capturas e indicadores).
# `combinar` arma con eso las tablas compartidas de <salida>/ y la base DuckDB, y controla que encajen.
# Los territorios y sus correspondencias son la geografía del Censo: los escribe su script en <salida>/.

COLUMNAS_OBSERVACION = ["indicador", "territorio_id", "periodo", "periodo_inicio", "periodo_fin", "tipo_periodo",
                        "valor", "es_estimado", "captura_id"]
COLUMNAS_INDICADOR = ["codigo", "nombre", "unidad", "tema", "columna_origen", "fuente_id", "nota", "es_derivado", "formula",
                      "es_calculado"]
# F3.9b2 (#335, regla 7 de §4): cada valor calculado por el observatorio a partir de microdatos, con su método, su
# margen de error, su CV, la muestra y el sha256 de los microdatos. Una fila por observación de un indicador
# con `es_calculado`; `observaciones` no cambia (decisión del mantenedor del 2026-12-06, #160).
COLUMNAS_CALCULO = ["indicador", "territorio_id", "periodo", "metodo", "margen_error_95", "cv", "n_hogares",
                    "efecto_diseno", "microdatos_sha256"]
# F6.3b1 (#478): el margen de error al 95 % que publica la fuente junto a un valor, con el `captura_id` de ese valor.
# Una fila por valor con margen publicado; `observaciones` no cambia y los calculados llevan el suyo en `calculos`
# (decisión del mantenedor del 2026-12-24, #464).
COLUMNAS_MARGEN = ["indicador", "territorio_id", "periodo", "margen_error_95", "captura_id"]
VISTA_OBSERVACIONES = """
    SELECT o.*, t.nivel, t.codigo, t.nombre AS territorio, t.depto,
           i.nombre AS indicador_nombre, i.unidad, c.fuente_id, c.fecha_proceso
    FROM observaciones o
    JOIN territorios t ON t.id = o.territorio_id
    JOIN indicadores i ON i.codigo = o.indicador
    JOIN capturas c ON c.id = o.captura_id
"""


# MCP.1 (#260, AC-MCP2, D-MCP.7): lo que se publica en la app y en el servidor MCP, solo de fuentes activas (las «en
# preparación» quedan en el release pero no se muestran, F2.5d).
VISTA_PUBLICADAS = """
    SELECT v.* FROM v_observaciones v JOIN fuentes f ON f.id = v.fuente_id WHERE f.estado = 'activa'
"""


class ErrorCombinar(ValueError):
    pass


def completar_indicadores(indicadores):
    """`es_derivado` (bool) y `formula` (texto) del catálogo (F4.2, AC-E3): un valor publicado tal cual no es
    derivado y no tiene fórmula; una tasa que calcula el observatorio a partir de conteos publicados (decisión D2
    de F4) es derivada y dice su fórmula. Completa las salidas de fuentes escritas antes de F4.2."""
    import numpy as np

    ind = indicadores.copy()
    if "es_derivado" not in ind.columns:
        ind["es_derivado"] = False
    if "formula" not in ind.columns:
        ind["formula"] = ""
    ind["es_derivado"] = ind["es_derivado"].fillna(False)
    raros = [v for v in ind["es_derivado"] if not isinstance(v, (bool, np.bool_))]
    if raros:  # «false» como texto sería True con astype(bool)
        raise ErrorCombinar(f"es_derivado tiene que ser bool, no {sorted(map(repr, raros))[:3]}")
    ind["es_derivado"] = ind["es_derivado"].astype(bool)
    ind["es_calculado"] = (ind["es_calculado"] if "es_calculado" in ind.columns else False)
    ind["es_calculado"] = ind["es_calculado"].fillna(False)
    if not all(isinstance(v, (bool, np.bool_)) for v in ind["es_calculado"]):
        raise ErrorCombinar("es_calculado tiene que ser bool")
    ind["es_calculado"] = ind["es_calculado"].astype(bool)
    ind["formula"] = ind["formula"].fillna("").astype(str)
    incoherentes = ind.codigo[ind.es_derivado != (ind.formula.str.strip() != "")].tolist()
    if incoherentes:
        raise ErrorCombinar(f"un indicador derivado dice su fórmula, y uno publicado no tiene: {incoherentes[:5]}")
    return ind


def carpeta_fuente(salida: Path, fuente_id: str) -> Path:
    return Path(salida) / "fuentes" / fuente_id


def escribir_fuente(salida: Path, fuente_id: str, observaciones, capturas, indicadores, calculos=None,
                    margenes=None) -> Path:
    """Guarda las tablas de una fuente en <salida>/fuentes/<fuente_id>/ (`calculos`, solo si calcula valores;
    `margenes`, solo si publica márgenes de error)."""
    from comun.capturas import tabla_capturas

    d = carpeta_fuente(salida, fuente_id)
    d.mkdir(parents=True, exist_ok=True)
    faltan = [c for c in COLUMNAS_OBSERVACION if c not in observaciones.columns]
    if faltan:
        raise ErrorCombinar(f"{fuente_id}: a las observaciones les faltan columnas {faltan}")
    observaciones[COLUMNAS_OBSERVACION].to_parquet(d / "observaciones.parquet", index=False)
    tabla_capturas(capturas).to_parquet(d / "capturas.parquet", index=False)
    completar_indicadores(indicadores)[COLUMNAS_INDICADOR].to_parquet(d / "indicadores.parquet", index=False)
    if calculos is not None:
        calculos[COLUMNAS_CALCULO].to_parquet(d / "calculos.parquet", index=False)
    if margenes is not None:
        margenes[COLUMNAS_MARGEN].to_parquet(d / "margenes.parquet", index=False)
    else:  # una corrida sin márgenes no deja los de una captura anterior
        (d / "margenes.parquet").unlink(missing_ok=True)
    return d


TIPOS_CALCULO_MARGEN = {"margen_error_95": "float64", "cv": "float64", "n_hogares": "int64", "efecto_diseno": "float64"}


def leer_tabla_de_fuentes(carpetas: list[Path], tabla: str, columnas: list[str]):
    """La tabla `tabla` de las fuentes que la tienen (vacía, con sus columnas, si ninguna)."""
    import pandas as pd

    partes = [pd.read_parquet(p / f"{tabla}.parquet") for p in carpetas if (p / f"{tabla}.parquet").exists()]
    if partes:
        return pd.concat(partes, ignore_index=True)
    return pd.DataFrame({c: pd.Series(dtype=TIPOS_CALCULO_MARGEN.get(c, "string")) for c in columnas})


def leer_calculos(carpetas: list[Path]):
    return leer_tabla_de_fuentes(carpetas, "calculos", COLUMNAS_CALCULO)


def leer_margenes(carpetas: list[Path]):
    return leer_tabla_de_fuentes(carpetas, "margenes", COLUMNAS_MARGEN)


def leer_compartida(salida: Path, tabla: str):
    """Una tabla compartida opcional (`calculos`, `margenes`): de su parquet o, si no está, del DuckDB (en Actions
    se baja el DuckDB y no estos parquet, #335). None si ninguno la tiene (releases anteriores)."""
    import duckdb
    import pandas as pd

    if (salida / f"{tabla}.parquet").exists():
        return pd.read_parquet(salida / f"{tabla}.parquet")
    if not (salida / "observatorio.duckdb").exists():
        return None
    con = duckdb.connect(str(salida / "observatorio.duckdb"), read_only=True)
    try:
        if con.sql("SELECT count(*) FROM information_schema.tables WHERE table_name = ?", params=[tabla]).fetchall()[0][0]:
            return con.sql(f"SELECT * FROM {tabla}").df()
    finally:
        con.close()
    return None


def reconstruir_carpetas(salida: Path) -> list[str]:
    """Si una fuente está en las tablas compartidas pero no tiene carpeta (p. ej. en Actions, donde se baja del
    release solo lo compartido y esa fuente dio «sin cambios»), su carpeta se arma separando esas tablas."""
    import pandas as pd

    salida = Path(salida)
    if not all((salida / f"{t}.parquet").exists() for t in ("observaciones", "capturas", "indicadores")):
        return []
    cap = pd.read_parquet(salida / "capturas.parquet")
    obs = pd.read_parquet(salida / "observaciones.parquet")
    ind = pd.read_parquet(salida / "indicadores.parquet")
    calc, marg = leer_compartida(salida, "calculos"), leer_compartida(salida, "margenes")
    hechas = []
    for fuente_id, caps in cap.groupby("fuente_id"):
        if carpeta_fuente(salida, fuente_id).exists():
            continue
        propios = completar_indicadores(ind[ind.fuente_id == fuente_id])
        suyos = None if calc is None else calc[calc.indicador.isin(propios.codigo[propios.es_calculado])]
        sus_margenes = None if marg is None else marg[marg.captura_id.isin(caps.id)]
        escribir_fuente(salida, fuente_id, obs[obs.captura_id.isin(caps.id)], caps.to_dict("records"), propios,
                        suyos if suyos is not None and len(suyos) else None,
                        sus_margenes if sus_margenes is not None and len(sus_margenes) else None)
        hechas.append(fuente_id)
    return hechas


def errores_margenes(marg, obs, ind) -> list[str]:
    """F6.3b1: cada margen publicado es de un valor de `observaciones` de su misma captura, uno solo por valor, no
    negativo, y nunca de un indicador calculado (esos van en `calculos`, regla 7)."""
    clave = ["indicador", "territorio_id", "periodo", "captura_id"]
    errores = []
    sueltos = marg.merge(obs[clave], on=clave, how="left", indicator=True).query("_merge == 'left_only'")
    if len(sueltos):
        errores.append(f"{len(sueltos)} márgenes publicados sin su valor en observaciones (misma captura): "
                       f"{sueltos[clave[:3]].head(3).to_dict('records')}")
    repetidos = marg.duplicated(clave[:3])
    if repetidos.any():
        errores.append(f"{int(repetidos.sum())} márgenes publicados repetidos (mismo indicador, territorio y período)")
    malos = marg[~(marg.margen_error_95.astype(float) >= 0)]  # NaN y pd.NA también
    if len(malos):
        errores.append(f"{len(malos)} márgenes publicados negativos o vacíos")
    calculados = marg[marg.indicador.isin(ind.codigo[ind.es_calculado])]
    if len(calculados):
        errores.append(f"{len(calculados)} márgenes de indicadores calculados: los calculados van en calculos")
    return errores


def combinar(salida: Path, fuentes: dict[str, dict]) -> dict:
    """Tablas compartidas desde las carpetas de cada fuente, controles de encaje y base DuckDB."""
    import pandas as pd

    from comun.registro import tabla_fuentes

    salida = Path(salida)
    reconstruir_carpetas(salida)
    carpetas = sorted(p for p in (salida / "fuentes").glob("*") if p.is_dir())
    if not carpetas:
        raise ErrorCombinar(f"No hay salidas de fuentes en {salida / 'fuentes'}")
    desconocidas = [p.name for p in carpetas if p.name not in fuentes]
    if desconocidas:
        raise ErrorCombinar(f"Salidas de fuentes que no están en el registro: {desconocidas}")
    tablas = {t: pd.concat([pd.read_parquet(p / f"{t}.parquet") for p in carpetas], ignore_index=True)
              for t in ("observaciones", "capturas", "indicadores")}
    tablas["indicadores"] = completar_indicadores(tablas["indicadores"])
    tablas["calculos"] = leer_calculos(carpetas)
    tablas["margenes"] = leer_margenes(carpetas)
    obs, cap, ind, calc = tablas["observaciones"], tablas["capturas"], tablas["indicadores"], tablas["calculos"]
    territorios = pd.read_parquet(salida / "territorios.parquet", columns=["id"])

    errores = []
    if not ind.codigo.is_unique:
        errores.append(f"indicadores repetidos entre fuentes: {sorted(ind.codigo[ind.codigo.duplicated()])}")
    if not cap.id.is_unique:
        errores.append(f"capturas repetidas: {sorted(cap.id[cap.id.duplicated()])}")
    sin_captura = set(obs.captura_id) - set(cap.id)
    if sin_captura:
        errores.append(f"observaciones con captura_id que no está en capturas: {sorted(sin_captura)[:5]}")
    sin_territorio = set(obs.territorio_id) - set(territorios.id)
    if sin_territorio:
        errores.append(f"observaciones sin territorio: {sorted(sin_territorio)[:5]}")
    sin_indicador = set(obs.indicador) - set(ind.codigo)
    if sin_indicador:
        errores.append(f"observaciones de indicadores que no están en el catálogo: {sorted(sin_indicador)}")
    repetidas = obs.duplicated(["indicador", "territorio_id", "periodo"])
    if repetidas.any():
        errores.append(f"{int(repetidas.sum())} observaciones repetidas (mismo indicador, territorio y período)")
    # AC-I27: cada valor de un indicador calculado tiene su fila en `calculos`, y cada fila de `calculos` es un valor
    # de un indicador calculado.
    clave = ["indicador", "territorio_id", "periodo"]
    calculados = obs[obs.indicador.isin(ind.codigo[ind.es_calculado])]
    sin_calculo = calculados.merge(calc[clave], on=clave, how="left", indicator=True).query("_merge == 'left_only'")
    if len(sin_calculo):
        errores.append(f"{len(sin_calculo)} valores calculados sin método ni margen en calculos")
    sueltos = calc.merge(calculados[clave], on=clave, how="left", indicator=True).query("_merge == 'left_only'")
    if len(sueltos):
        errores.append(f"{len(sueltos)} filas de calculos sin un valor de un indicador calculado")
    errores += errores_margenes(tablas["margenes"], obs, ind)
    if errores:
        raise ErrorCombinar("Las salidas de las fuentes no encajan:\n  " + "\n  ".join(errores))

    for t, df in tablas.items():
        df.to_parquet(salida / f"{t}.parquet", index=False)
    tabla_fuentes(fuentes).to_parquet(salida / "fuentes.parquet", index=False)
    # MCP.1 (#260, AC-MCP1): los metadatos que la app lee de indicadores.json, de las mismas funciones de web.py
    from web import metadatos_indicadores

    territorios_nivel = pd.read_parquet(salida / "territorios.parquet", columns=["id", "nivel"])
    metadatos_indicadores(ind, territorios_nivel, obs).to_parquet(salida / "indicadores_web.parquet", index=False)
    escribir_duckdb(salida, ["territorios", "observaciones", "correspondencias", "indicadores", "indicadores_web",
                             "capturas", "fuentes", "calculos", "margenes"],
                    geometria={"territorios": "geom_wkb"},
                    vistas={"v_observaciones": VISTA_OBSERVACIONES, "v_publicadas": VISTA_PUBLICADAS})
    return {"fuentes": [p.name for p in carpetas], "observaciones": len(obs), "capturas": len(cap)}
