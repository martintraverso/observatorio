"""F6.4 (#434): las líneas de pobreza e indigencia per cápita de `CBA_LP_LI M2017.xls` (AC-PB11, AC-PB12)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
import xlrd
import yaml
from ine_pobreza_lineas import INDICADORES, ErrorLineas, leer_hoja, parsear_lineas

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


class Hoja:
    """La hoja del fixture con algunas celdas cambiadas: {(fila, columna): (ctype, valor)}."""

    def __init__(self, cambios: dict, sin_filas: set = frozenset()):
        libro = xlrd.open_workbook(FIX)
        self.datemode = libro.datemode
        h = libro.sheet_by_name("CBA_CBNA_CBT")
        filas = [r for r in range(h.nrows) if r not in sin_filas]
        self.celdas = [[(h.cell(r, c).ctype, h.cell_value(r, c)) for c in range(h.ncols)] for r in filas]
        for (r, c), v in cambios.items():
            self.celdas[r][c] = v
        self.nrows, self.ncols = len(self.celdas), h.ncols

    def cell(self, r, c):
        return xlrd.sheet.Cell(*self.celdas[r][c])

    def cell_value(self, r, c):
        return self.celdas[r][c][1]


TEXTO, NUMERO = xlrd.XL_CELL_TEXT, xlrd.XL_CELL_NUMBER


def leer(hoja: Hoja):
    return leer_hoja(hoja, hoja.datemode)


def test_la_hoja_del_fixture_se_lee_igual_que_el_archivo(lineas):
    assert leer(Hoja({})).equals(lineas)


@pytest.mark.parametrize("cambios,mensaje", [
    ({(3, 1): (TEXTO, "Canelones")}, "Región desconocida.*Canelones"),
    ({(4, 2): (TEXTO, "CBX (2)")}, "Columna desconocida.*CBX"),
    ({(5, 4): (TEXTO, "propietarios")}, "Columna desconocida.*CBT propietarios"),
    ({(4, 4): (TEXTO, "")}, "no trae las 6 columnas"),
    ({(20, 1): (TEXTO, "s/d")}, "no numérico.*s/d"),
    ({(20, 0): (TEXTO, "Ene-25")}, "sin fecha.*Ene-25"),
    ({(9, 0): (xlrd.XL_CELL_DATE, 42370.0)}, "repite un mes"),
])
def test_lo_que_no_es_la_planilla_esperada_frena_el_parser(cambios, mensaje):
    with pytest.raises(ErrorLineas, match=mensaje):
        leer(Hoja(cambios))


def test_un_mes_que_falta_frena_el_parser():
    with pytest.raises(ErrorLineas, match="le falta el mes 2016-03"):
        leer(Hoja({}, sin_filas={10}))


def test_sin_la_hoja_o_sin_planilla_frena_el_parser(monkeypatch):
    import ine_pobreza_lineas

    with pytest.raises(ErrorLineas, match="No se pudo leer"):
        parsear_lineas(b"no es un xls")
    monkeypatch.setattr(ine_pobreza_lineas, "HOJA", "OTRA")  # el archivo del fixture solo tiene CBA_CBNA_CBT
    with pytest.raises(ErrorLineas, match="no tiene la hoja OTRA"):
        parsear_lineas(FIX.read_bytes())


def test_periodo_mes():
    p = mes(2024, 2)
    assert (p.etiqueta, p.inicio, p.fin, p.tipo) == ("2024-02", dt.date(2024, 2, 1), dt.date(2024, 2, 29), "mes")
    with pytest.raises(ValueError):
        mes(2024, 13)
