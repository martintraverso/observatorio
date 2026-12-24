"""F6.5b (#467): la pobreza por departamento calculada, como fuente del pipeline (AC-PB17, AC-PB18, AC-PB20, AC-PB22,
AC-PB24)."""

import shutil
from pathlib import Path

import duckdb
import ech_microdatos_pobreza as emp
import pandas as pd
import pytest
from ech_microdatos import ErrorCalculados, cargar
from test_ech_cargar import completar_departamentos
from test_ech_microdatos_cargar import copiar_salida

from comun.registro import RAIZ, cargar_fuentes, validar_fuente

CARPETA = RAIZ / "fuentes" / "calculados"
FUENTES = cargar_fuentes(RAIZ / "fuentes")
AGREGADO = CARPETA / "ech_pobreza_departamentos_2025.csv"


@pytest.fixture
def entorno(salida, tmp_path):
    copia = copiar_salida(salida, tmp_path / "salida")
    shutil.rmtree(copia / "fuentes" / emp.FUENTE_ID, ignore_errors=True)
    completar_departamentos(copia)  # el fixture del Censo trae 4 departamentos
    return copia


@pytest.fixture
def cargado(entorno):
    r = cargar(CARPETA, entorno, FUENTES, cfg=emp.POBREZA)
    assert r["resultado"] == "nuevo" and r["advertencias"] == []
    return entorno


def test_ac_pb17_indicadores_propios_de_la_fuente_hermana(cargado):
    obs = pd.read_parquet(cargado / "observaciones.parquet")
    ind = pd.read_parquet(cargado / "indicadores.parquet").set_index("codigo")
    calc = obs[obs.indicador.isin(emp.INDICADORES)]
    assert len(calc) == len(pd.read_csv(AGREGADO)) and calc.territorio_id.str.startswith("INE-2023/departamento/").all()
    assert (calc.tipo_periodo == "anio").all() and set(calc.periodo) == {"2025"}
    fila = ind.loc[list(emp.INDICADORES)]
    assert fila.es_calculado.all() and (fila.fuente_id == emp.FUENTE_ID).all() and (fila.unidad == "%").all()
    # no se mezcla con los ingresos calculados ni con lo que publica el INE (ine_ech_pobreza: pobreza_personas…)
    assert not set(emp.INDICADORES) & {"pobreza_personas", "pobreza_hogares"}
    assert "ine_ech_microdatos" not in set(fila.fuente_id)


def test_ac_pb20_metodo_margen_y_muestra_por_valor(cargado):
    con = duckdb.connect(str(cargado / "observatorio.duckdb"), read_only=True)
    filas = con.sql("""
        SELECT k.metodo, k.margen_error_95, k.n_hogares, c.url, c.descargado, c.fuente_id
        FROM observaciones o JOIN calculos k USING (indicador, territorio_id, periodo)
        JOIN capturas c ON c.id = o.captura_id WHERE o.indicador IN ?""", params=[list(emp.INDICADORES)]).df()
    assert len(filas) == len(pd.read_csv(AGREGADO)) and (filas.fuente_id == emp.FUENTE_ID).all()
    assert filas.metodo.str.contains("YDA_SVL").all() and (filas.margen_error_95 > 0).all()
    assert (filas.n_hogares > 0).all() and (filas.descargado == "2026-12-23").all()


def test_ac_pb24_csv_con_es_calculado_metodo_y_margen(cargado):
    import geopandas as gpd
    from web import csv_observaciones

    leer = lambda t: pd.read_parquet(cargado / f"{t}.parquet")  # noqa: E731
    csv = csv_observaciones(gpd.read_parquet(cargado / "territorios.parquet"), leer("observaciones"),
                            leer("indicadores"), leer("capturas"), leer("fuentes"), leer("calculos"))
    calc = csv[csv.indicador.isin(emp.INDICADORES)]
    assert len(calc) == len(pd.read_csv(AGREGADO)) and (calc.es_calculado == "true").all()
    assert calc.metodo.str.contains("YDA_SVL").all() and (calc.margen_error_95 > 0).all()


def test_ac_pb18_y_ac_pb22_el_registro_trae_el_metodo_y_el_mapa_1():
    f = FUENTES[emp.FUENTE_ID]
    assert validar_fuente(f, "ine_ech_microdatos_pobreza.yml") == []
    assert f["estado"] == "en preparación" and not f.get("cargar")  # se activa en F6.8 (#438)
    assert all(v in f["metodo"] for v in ("YDA_SVL", "lp_17", "li_17", "pobre17", "W_ANO"))
    m = f["mapa"][2025]
    assert sorted(m["departamentos"]) == [f"{i:02d}" for i in range(1, 20)]
    assert set(m["departamentos"].values()) == {1, 2, 3} and [c["hasta"] for c in m["clases"]] == [8.9, 14.9, 23.9]


def test_ac_pb22_los_hogares_de_2025_caen_en_su_clase_del_mapa_1():
    obs = pd.read_csv(AGREGADO, dtype={"periodo": str})
    assert emp.control_mapa(obs, FUENTES) == []
    # las clases no se cargan como valores: ningún indicador de la fuente es una clase
    assert set(obs.indicador) <= set(emp.INDICADORES)


@pytest.mark.parametrize("valor,resultado", [
    (13.0, None),        # clase 2, como el mapa
    (8.94, "advertencia"),  # se redondea a un decimal como la leyenda: 8,9 es la clase 1, y Montevideo está en la 2
    (16.0, "advertencia"),
    (25.0, "frena"),     # por encima de la última clase: dos clases lejos
])
def test_ac_pb22_otra_clase_es_advertencia_y_dos_clases_frenan(valor, resultado):
    obs = pd.DataFrame({"indicador": [emp.MAPA_INDICADOR], "territorio_id": ["INE-2023/departamento/01"],
                        "periodo": ["2025"], "valor": [valor]})
    if resultado == "frena":
        with pytest.raises(ErrorCalculados, match="dos clases"):
            emp.control_mapa(obs, FUENTES)
        return
    adv = emp.control_mapa(obs, FUENTES)
    assert (len(adv) == 1) == (resultado == "advertencia")
    if valor == 8.94:
        assert "cae en la clase 1" in adv[0]


def test_ac_pb22_dos_clases_lejos_no_carga_el_anio(entorno, tmp_path):
    carpeta = tmp_path / "calculados"
    carpeta.mkdir()
    a = pd.read_csv(AGREGADO, dtype={"periodo": str})
    a.loc[(a.indicador == emp.MAPA_INDICADOR) & (a.territorio_id == "INE-2023/departamento/05"), "valor"] = 20.0
    a.to_csv(carpeta / AGREGADO.name, index=False)
    with pytest.raises(ErrorCalculados, match="departamento/05"):
        cargar(carpeta, entorno, FUENTES, cfg=emp.POBREZA)
    assert not (entorno / "fuentes" / emp.FUENTE_ID).exists()


def test_sin_mapa_del_anio_se_avisa():
    obs = pd.DataFrame({"indicador": [emp.MAPA_INDICADOR], "territorio_id": ["INE-2023/departamento/01"],
                        "periodo": ["2031"], "valor": [10.0]})
    assert "no trae el Mapa 1" in emp.control_mapa(obs, FUENTES)[0]


def test_el_cargador_de_ingresos_sigue_leyendo_solo_sus_archivos():
    import ech_microdatos as em

    assert not em.PATRON.fullmatch(AGREGADO.name) and emp.PATRON.fullmatch(AGREGADO.name)
    assert Path(em.__file__).name == "ech_microdatos.py"
