"""F6.1 (#431): los fixtures de los informes de pobreza del INE y su script de recorte."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
import xlrd

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "ine_pobreza"
_spec = importlib.util.spec_from_file_location("recortar_pobreza", RAIZ / "scripts" / "recortar_fixtures_ine_pobreza.py")
recortar_pobreza = importlib.util.module_from_spec(_spec)
sys.modules["recortar_pobreza"] = recortar_pobreza
_spec.loader.exec_module(recortar_pobreza)


def _tabla(anio: int, primera: str) -> list[list[str]]:
    """La tabla del informe cuya primera fila empieza con `primera`."""
    ts = recortar_pobreza.tablas((FIX / f"informe_pobreza_{anio}.html").read_bytes())
    return next(t for t in ts if t and t[0] and t[0][0] == primera)


def test_recortar_saca_imagenes_scripts_y_estilos_y_conserva_las_tablas():
    html = (b'<html><style>@font-face{src:url(data:font/ttf;base64,AAAA)}</style><script>x()</script>'
            b'<img alt="Mapa 1" src="data:image/png;base64,iVBORw0KGgo="><p>Cuadro 9</p>'
            b"<table><tr><th>Regi\xc3\xb3n</th><td>13,2</td></tr></table></html>")
    r = recortar_pobreza.recortar(html)
    assert b"data:" not in r and b"<script" not in r and b"<style" not in r
    assert b'<img alt="Mapa 1" src="">' in r
    assert recortar_pobreza.tablas(r) == [[["Región", "13,2"]]]


def test_recortar_saca_las_hojas_de_estilo_embebidas_como_enlace():
    # las fuentes del informe de victimización 2024-S2 (F5.y2, #472); un <link> a una URL no se toca
    html = (b'<head><link href="data:text/css,%40font-face%7B%7D" rel="stylesheet"><link rel="icon" href="i.png">'
            b"</head><table><tr><td>5,2</td></tr></table>")
    r = recortar_pobreza.recortar(html)
    assert b"data:text/css" not in r and b'<link rel="icon" href="i.png">' in r
    assert recortar_pobreza.tablas(r) == [[["5,2"]]]


def test_recortar_falla_si_cambiaria_una_tabla():
    # una celda cuyo texto parece un src de imagen: el recorte lo borraría, así que no escribe nada
    html = b"<table><tr><td>src='data:image/png;base64,AAAA'</td></tr></table>"
    with pytest.raises(ValueError, match="cambió las tablas"):
        recortar_pobreza.recortar(html)


def test_recortar_falla_si_cambiaria_el_texto():
    html = b"<p>Cuadro 9: src='data:image/png;base64,AAAA'</p><table><tr><td>1</td></tr></table>"
    with pytest.raises(ValueError, match="cambió el texto"):
        recortar_pobreza.recortar(html)


def test_fixtures_chicos_y_sin_imagenes():
    for nombre in ("informe_pobreza_2025.html", "informe_pobreza_2024.html", "CBA_LP_LI M2017.xls"):
        assert (FIX / nombre).stat().st_size < 100_000, nombre
    for anio in (2024, 2025):
        assert b"data:image" not in (FIX / f"informe_pobreza_{anio}.html").read_bytes()


def test_2025_cuadros_9_y_10_con_margen():
    # los valores contra los que se compara el cálculo con microdatos (AC-PB19)
    hogares = _tabla(2025, "Región")
    assert hogares[1:4] == [["Total país", "13,2", "0,5"], ["Montevideo", "14,1", "0,9"], ["Total interior", "12,5", "0,7"]]
    ts = recortar_pobreza.tablas((FIX / "informe_pobreza_2025.html").read_bytes())
    personas = [t for t in ts if t and t[0][0] == "Región"][1]
    assert personas[1:4] == [["Total país", "16,6", "0,7"], ["Montevideo", "18,7", "1,3"], ["Total interior", "15,3", "0,9"]]


def test_2024_trae_la_serie_2015_2024_con_las_dos_metodologias():
    ts = recortar_pobreza.tablas((FIX / "informe_pobreza_2024.html").read_bytes())
    pobreza = next(t for t in ts if len(t) > 1 and t[1][:3] == ["Año", "LP 2006", "LP 2017"])
    pais = pobreza[pobreza.index(["Total país"]) + 1:pobreza.index(["Montevideo"])]
    assert [f[0] for f in pais] == [str(a) for a in range(2015, 2025)]
    assert pais[-1] == ["2024", "5,8", "13,4", "8,3", "17,3"]


def test_lineas_2017_mensuales_desde_enero_2016():
    libro = xlrd.open_workbook(FIX / "CBA_LP_LI M2017.xls")
    hoja = libro.sheet_by_index(0)
    assert hoja.cell_value(0, 0).startswith("Líneas de pobreza e indigencia per cápita - Metodología 2017")
    fechas = [xlrd.xldate_as_datetime(hoja.cell_value(r, 0), libro.datemode) for r in range(hoja.nrows)
              if hoja.cell(r, 0).ctype == xlrd.XL_CELL_DATE]
    assert (fechas[0].year, fechas[0].month) == (2016, 1)
    assert len(fechas) == (fechas[-1].year - 2016) * 12 + fechas[-1].month


def test_lineas_del_informe_2025_van_un_mes_despues_que_el_xls():
    # hallazgo de F6.1: el mes m del Cuadro 8 del informe es el mes m - 1 del XLS (enero 2025 del informe = diciembre 2024)
    libro = xlrd.open_workbook(FIX / "CBA_LP_LI M2017.xls")
    hoja = libro.sheet_by_index(0)
    cba_mvd = {xlrd.xldate_as_datetime(hoja.cell_value(r, 0), libro.datemode).strftime("%Y-%m"): round(hoja.cell_value(r, 1))
               for r in range(hoja.nrows) if hoja.cell(r, 0).ctype == xlrd.XL_CELL_DATE}
    meses = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Setiembre", "Octubre",
             "Noviembre", "Diciembre"]
    ts = recortar_pobreza.tablas((FIX / "informe_pobreza_2025.html").read_bytes())
    cuadro8 = next(t for t in ts if any(f and f[0] == "Enero" for f in t))
    informe = {meses.index(f[0]) + 1: int(f[1].replace(".", "")) for f in cuadro8 if f and f[0] in meses}
    assert len(informe) == 12
    anterior = {m: f"{2025 - (m == 1)}-{(m - 2) % 12 + 1:02d}" for m in informe}
    assert all(informe[m] == cba_mvd[anterior[m]] for m in informe)
    assert informe[1] == 6309 and cba_mvd["2025-01"] == 6356
