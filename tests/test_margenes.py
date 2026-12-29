"""F6.3b1 (#478): la tabla `margenes`, con el margen de error al 95 % que publica una fuente junto a su valor.

Decisión del mantenedor del 2026-12-24 (#464): una fila por valor con margen publicado, con el `captura_id` de ese
valor; `observaciones` no cambia y los márgenes de los valores calculados siguen en `calculos` (regla 7).
"""

import shutil
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
from test_ech_microdatos_cargar import copiar_salida, quitar_fuente

from comun.capturas import nueva_captura
from comun.periodos import anio
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import COLUMNAS_MARGEN, ErrorCombinar, carpeta_fuente, combinar, escribir_fuente

FUENTES = cargar_fuentes(RAIZ / "fuentes")
FUENTE = "ine_ech_pobreza"  # una fuente del registro que el fixture no carga
SHA = "a" * 64
CAPTURA = f"{FUENTE}:{SHA[:12]}"
PAIS, MVD = "INE-2023/pais/UY", "INE-2023/departamento/01"


def observaciones() -> pd.DataFrame:
    filas = []
    for ind, terr, valor in [("pobreza_personas", PAIS, 17.3), ("pobreza_personas", MVD, 21.0),
                             ("pobreza_hogares", PAIS, 12.2)]:
        p = anio(2025)
        filas.append({"indicador": ind, "territorio_id": terr, **p.columnas(), "valor": valor, "es_estimado": False,
                      "captura_id": CAPTURA})
    return pd.DataFrame(filas)


def margenes(**cambios) -> pd.DataFrame:
    """El país de personas y de hogares con su margen; Montevideo, sin margen publicado."""
    df = pd.DataFrame([{"indicador": "pobreza_personas", "territorio_id": PAIS, "periodo": "2025",
                        "margen_error_95": 0.9, "captura_id": CAPTURA},
                       {"indicador": "pobreza_hogares", "territorio_id": PAIS, "periodo": "2025",
                        "margen_error_95": 0.7, "captura_id": CAPTURA}])
    for columna, valor in cambios.items():
        df.loc[0, columna] = valor
    return df


def indicadores() -> pd.DataFrame:
    return pd.DataFrame([{"codigo": c, "nombre": c, "unidad": "%", "tema": "Pobreza", "columna_origen": "Cuadro 1",
                          "fuente_id": FUENTE, "nota": ""} for c in ("pobreza_personas", "pobreza_hogares")])


def escribir(salida: Path, m: pd.DataFrame | None) -> None:
    escribir_fuente(salida, FUENTE, observaciones(), [nueva_captura(FUENTE, "ine_pobreza/2025.html", SHA,
                                                                    "2026-12-24T00:00:00+00:00")], indicadores(),
                    margenes=m)


@pytest.fixture
def entorno(salida, tmp_path):
    copia = copiar_salida(salida, tmp_path / "salida")
    quitar_fuente(copia, FUENTE)
    quitar_fuente(copia, "ine_ech_microdatos_pobreza")
    quitar_fuente(copia, "ine_ech_victimizacion")  # la otra fuente con márgenes publicados (#474)
    return copia


@pytest.fixture
def con_margenes(entorno):
    escribir(entorno, margenes())
    combinar(entorno, FUENTES)
    return entorno


def test_la_tabla_queda_en_la_salida_y_en_el_duckdb(con_margenes):
    m = pd.read_parquet(con_margenes / "margenes.parquet")
    assert m.columns.tolist() == COLUMNAS_MARGEN
    assert sorted(zip(m.indicador, m.margen_error_95)) == [("pobreza_hogares", 0.7), ("pobreza_personas", 0.9)]
    con = duckdb.connect(str(con_margenes / "observatorio.duckdb"), read_only=True)
    try:
        filas = con.sql("""SELECT o.valor, m.margen_error_95 FROM observaciones o
                           JOIN margenes m USING (indicador, territorio_id, periodo, captura_id)
                           ORDER BY o.valor""").fetchall()
    finally:
        con.close()
    assert filas == [(12.2, 0.7), (17.3, 0.9)]
    obs = pd.read_parquet(con_margenes / "observaciones.parquet")
    assert "margen_error_95" not in obs.columns  # observaciones no cambia


def test_sin_fuentes_con_margen_la_tabla_queda_vacia_con_sus_columnas(entorno):
    combinar(entorno, FUENTES)
    m = pd.read_parquet(entorno / "margenes.parquet")
    assert m.empty and m.columns.tolist() == COLUMNAS_MARGEN


@pytest.mark.parametrize("cambios, mensaje", [
    ({"territorio_id": "INE-2023/departamento/02"}, "sin su valor"),           # un margen de un valor que no está
    ({"captura_id": f"{FUENTE}:{'b' * 12}"}, "sin su valor"),                  # el valor es de otra captura
    ({"indicador": "pobreza_hogares"}, "repetidos"),                          # dos márgenes para un mismo valor
    ({"margen_error_95": -0.1}, "negativos o vacíos"),
    ({"margen_error_95": float("nan")}, "negativos o vacíos"),
])
def test_combinar_frena_con_margenes_que_no_encajan(entorno, cambios, mensaje):
    escribir(entorno, margenes(**cambios))
    with pytest.raises(ErrorCombinar, match=mensaje):
        combinar(entorno, FUENTES)


def test_un_valor_calculado_lleva_su_margen_en_calculos_no_en_margenes(entorno):
    ind = indicadores().assign(es_calculado=True)
    calc = observaciones()[["indicador", "territorio_id", "periodo"]].assign(
        metodo="m", margen_error_95=1.0, cv=0.05, n_hogares=100, efecto_diseno=1.5, microdatos_sha256=SHA)
    escribir_fuente(entorno, FUENTE, observaciones(), [nueva_captura(FUENTE, "x.csv", SHA, "2026-12-24")], ind,
                    calculos=calc, margenes=margenes())
    with pytest.raises(ErrorCombinar, match="calculados van en calculos"):
        combinar(entorno, FUENTES)


def test_como_en_actions_se_rearma_desde_duckdb(con_margenes):
    # publicar.py baja las tablas y el DuckDB, pero no margenes.parquet ni las carpetas de las fuentes.
    shutil.rmtree(con_margenes / "fuentes")
    (con_margenes / "margenes.parquet").unlink()
    combinar(con_margenes, FUENTES)
    assert len(pd.read_parquet(carpeta_fuente(con_margenes, FUENTE) / "margenes.parquet")) == 2
    assert len(pd.read_parquet(con_margenes / "margenes.parquet")) == 2


def test_un_release_sin_margenes_sigue_leyendose(con_margenes):
    """Los releases anteriores a F6.3b1 no tienen la tabla, ni en parquet ni en el DuckDB."""
    shutil.rmtree(con_margenes / "fuentes")
    (con_margenes / "margenes.parquet").unlink()
    con = duckdb.connect(str(con_margenes / "observatorio.duckdb"))
    try:
        con.execute("DROP TABLE margenes")
    finally:
        con.close()
    combinar(con_margenes, FUENTES)
    assert pd.read_parquet(con_margenes / "margenes.parquet").empty


def test_margenes_se_publica_en_el_release(tmp_path):
    import importlib.util
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))  # publicar.py importa gh_cli
    spec = importlib.util.spec_from_file_location("publicar", RAIZ / "scripts" / "publicar.py")
    publicar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publicar)
    salida = tmp_path / "salida"
    (salida / "web").mkdir(parents=True)
    (salida / "web" / "manifest.json").write_text("{}")
    (salida / "descargas").mkdir()
    (salida / "descargas" / "observaciones.csv").write_text("x")
    for nombre in [*publicar.TABLAS, "calculos.parquet", "observatorio.duckdb", "reporte_validacion.md"]:
        (salida / nombre).write_text("x")
    with pytest.raises(FileNotFoundError, match="margenes.parquet"):
        publicar.archivos_a_publicar(salida, tmp_path)
    (salida / "margenes.parquet").write_text("x")
    assert salida / "margenes.parquet" in publicar.archivos_a_publicar(salida, tmp_path)
    assert "margenes.parquet" not in publicar.PATRONES_BAJAR  # los releases anteriores no lo tienen


def leer(salida: Path, tabla: str) -> pd.DataFrame:
    return pd.read_parquet(salida / f"{tabla}.parquet")


def test_csv_con_el_margen_publicado_y_sin_marcarlo_calculado(con_margenes):
    from web import csv_observaciones

    s = con_margenes
    csv = csv_observaciones(gpd.read_parquet(s / "territorios.parquet"), leer(s, "observaciones"),
                            leer(s, "indicadores"), leer(s, "capturas"), leer(s, "fuentes"), leer(s, "calculos"),
                            leer(s, "margenes"))
    pob = csv[csv.indicador.str.startswith("pobreza_")].set_index(["indicador", "territorio_id"])
    assert pob.loc[("pobreza_personas", PAIS), "margen_error_95"] == 0.9
    assert pob.loc[("pobreza_hogares", PAIS), "margen_error_95"] == 0.7
    assert pd.isna(pob.loc[("pobreza_personas", MVD), "margen_error_95"])  # sin margen publicado, sin margen
    assert (pob.es_calculado == "false").all() and (pob.metodo == "").all()


def test_fichas_y_mapa_con_el_margen_publicado(con_margenes):
    import web

    t, obs, ind, cap, fue, corr, _, _ = web.preparar_tablas(con_margenes, incluir_en_preparacion=True)
    pais = web.valores_por_nivel(t, obs)["pais"]
    assert pais["margenes"]["pobreza_personas"]["2025"] == {"UY": 0.9}
    assert pais["margenes"]["pobreza_hogares"]["2025"] == {"UY": 0.7}
    mvd = web.valores_por_nivel(t, obs)["departamento"]
    assert "pobreza_personas" not in mvd.get("margenes", {})
    fichas = web.construir_fichas(t, obs, ind, cap, fue, corr)
    o = next(o for o in fichas[PAIS]["observaciones"] if o["indicador"] == "pobreza_personas")
    assert o["margen_error_95"] == 0.9 and "metodo" not in o  # publicado: margen sin método
