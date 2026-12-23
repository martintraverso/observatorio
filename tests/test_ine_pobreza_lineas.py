"""F6.4 (#434): las líneas de pobreza e indigencia per cápita de `CBA_LP_LI M2017.xls` (AC-PB11, AC-PB12)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
import xlrd
import yaml
from ine_pobreza_lineas import INDICADORES, ErrorLineas, parsear_lineas

from comun.periodos import mes

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "ine_pobreza" / "CBA_LP_LI M2017.xls"
REG = yaml.safe_load((RAIZ / "fuentes" / "ine_ech_pobreza.yml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def lineas():
    return parsear_lineas(FIX.read_bytes())


def valor(df, ind, territorio, periodo):
    f = df[(df.indicador == ind) & (df.territorio_id == territorio) & (df.periodo == periodo)]
    assert len(f) == 1, (ind, territorio, periodo)
    return f.valor.iloc[0]


def test_ac_pb12_diciembre_2024_montevideo(lineas):
    """Los valores de enero de 2025 del Cuadro 8 del informe 2025 son los de diciembre de 2024 de la planilla (D-PB.4)."""
    mvd = "INE-2023/departamento/01"
    assert round(valor(lineas, "linea_indigencia", mvd, "2024-12"), 2) == 6309.49
    assert round(valor(lineas, "linea_pobreza_no_inquilinos", mvd, "2024-12"), 2) == 14583.84
    assert round(valor(lineas, "linea_pobreza_inquilinos", mvd, "2024-12"), 2) == 23702.72
    # el mes del informe no es el de la planilla: enero de 2025 en la planilla ya es otro valor (6.356)
    assert round(valor(lineas, "linea_indigencia", mvd, "2025-01")) == 6356


def test_ac_pb11_mensual_por_el_mes_de_la_planilla_y_sin_redondear(lineas):
    assert set(lineas.tipo_periodo) == {"mes"}
    primera = lineas[lineas.periodo == "2016-01"].iloc[0]
    assert (primera.periodo_inicio, primera.periodo_fin) == (dt.date(2016, 1, 1), dt.date(2016, 1, 31))
    assert valor(lineas, "linea_indigencia", "INE-2023/departamento/01", "2016-01") == 3135.517102948288
    assert valor(lineas, "linea_pobreza_no_inquilinos", "INE-2023/region/interior", "2016-01") == 6995.856260881796
    libro = xlrd.open_workbook(FIX)
    hoja = libro.sheet_by_name("CBA_CBNA_CBT")
    meses = sum(hoja.cell(r, 0).ctype == xlrd.XL_CELL_DATE for r in range(hoja.nrows))
    # cada mes: tres líneas (CBA, CBT de inquilinos y de no inquilinos) en Montevideo y en el Interior
    assert len(lineas) == meses * 6
    assert not lineas.duplicated(["indicador", "territorio_id", "periodo"]).any()


def test_ac_pb11_solo_montevideo_e_interior_y_los_indicadores_del_registro(lineas):
    assert set(lineas.territorio_id) == {"INE-2023/departamento/01", "INE-2023/region/interior"}
    catalogo = {i["id"] for i in REG["indicadores"]}
    assert set(lineas.indicador) == set(INDICADORES.values()) <= catalogo
    assert not lineas.es_estimado.any()


def test_una_columna_o_region_desconocida_frena_el_parser(monkeypatch):
    import ine_pobreza_lineas

    monkeypatch.setitem(ine_pobreza_lineas.REGIONES, "Montevideo", None)
    with pytest.raises(ErrorLineas, match="Montevideo"):
        parsear_lineas(FIX.read_bytes())


def test_sin_la_hoja_frena_el_parser(tmp_path):
    with pytest.raises(ErrorLineas):
        parsear_lineas(b"no es un xls")


def test_periodo_mes():
    p = mes(2024, 2)
    assert (p.etiqueta, p.inicio, p.fin, p.tipo) == ("2024-02", dt.date(2024, 2, 1), dt.date(2024, 2, 29), "mes")
    with pytest.raises(ValueError):
        mes(2024, 13)
