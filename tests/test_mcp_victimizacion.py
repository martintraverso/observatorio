"""AC-VI22 y AC-VI23 (F5.y6, #476): la victimización en las descargas y en el servidor MCP. Los informes de los fixtures
cargados por el pipeline, con la fuente activada solo en la copia de la base."""

from __future__ import annotations

import duckdb
import pandas as pd
import pytest
import web
from ine_victimizacion_captura import FUENTE_ID
from observatorio_mcp.servidor import crear_servidor
from test_ine_victimizacion_cargar import PAIS, cargado, entorno  # noqa: F401
from test_mcp import Base, llamar

MVD, HOGARES = "INE-2023/departamento/01", "vict_prevalencia_hogares"


@pytest.fixture
def servidor(cargado):  # noqa: F811
    ruta = cargado[1] / "observatorio.duckdb"
    with duckdb.connect(str(ruta)) as con:
        con.execute(f"update fuentes set estado = 'activa' where id = '{FUENTE_ID}'")
        con.execute(f"delete from indicadores_web where codigo = '{HOGARES}'")
        con.execute(f"insert into indicadores_web (codigo, niveles, periodos) values ('{HOGARES}', ['pais'], ['2025', '2026-S1'])")
    return crear_servidor(Base(ruta, "datos-prueba"))


def test_ac_vi23_el_pais_con_su_margen_y_su_captura(servidor):
    r = llamar(servidor, "obtener_valores", {"indicador": HOGARES, "territorios": [PAIS], "periodo": "2026-S1"})
    v = r["valores"][0]
    assert (v["valor"], v["margen_error_95"], v["unidad"]) == (3.9, 0.4, "%")
    assert v["periodo"] == {"etiqueta": "2026-S1", "inicio": "2026-01-01", "fin": "2026-06-30", "tipo": "semestre"}
    assert v["cita"]["captura_id"].startswith(f"{FUENTE_ID}:") and r["indicador"]["calculado"] is False
    puntos = llamar(servidor, "obtener_serie", {"indicador": HOGARES, "territorio": PAIS})["tramos"][0]["puntos"]
    assert {(p["periodo"], p["tipo"]) for p in puntos} == {("2024-S2", "semestre"), ("2025-S1", "semestre"),
                                                           ("2025-S2", "semestre"), ("2025", "anio"), ("2026-S1", "semestre")}


def test_ac_vi23_un_departamento_dice_que_solo_se_publica_el_pais(servidor):
    motivo = "no se publica por departamento: la fuente publica solo el total del país"
    r = llamar(servidor, "obtener_valores", {"indicador": HOGARES, "territorios": [MVD]})
    assert r["valores"] == [] and r["sin_dato"][0]["sin_dato"] is True and r["sin_dato"][0]["motivo"] == motivo
    assert [t["id"] for t in r["sin_dato"][0]["alternativas"]["territorios_que_lo_contienen"]] == [PAIS]
    assert "3.9" not in str(r["sin_dato"])  # el valor del país no se da en lugar del pedido
    c = llamar(servidor, "comparar", {"indicador": HOGARES, "nivel": "departamento"})
    assert (c["valores"], c["motivo"]) == ([], motivo)


def test_ac_vi23_un_indicador_de_solo_pais_de_otra_fuente_no_dice_que_es_el_total(cargado):  # noqa: F811
    """En los cuadros del MEC, un indicador que solo tiene el nivel país puede ser «Montevideo» o «Resto del país»."""
    ruta = cargado[1] / "observatorio.duckdb"
    with duckdb.connect(str(ruta)) as con:
        con.execute(f"update fuentes set estado = 'activa', niveles_publicados = ['pais', 'departamento'] where id = '{FUENTE_ID}'")
        con.execute(f"delete from indicadores_web where codigo = '{HOGARES}'")
        con.execute(f"insert into indicadores_web (codigo, niveles, periodos) values ('{HOGARES}', ['pais'], ['2026-S1'])")
    s = crear_servidor(Base(ruta, "datos-prueba"))
    r = llamar(s, "obtener_valores", {"indicador": HOGARES, "territorios": [MVD]})
    assert r["sin_dato"][0]["motivo"] == "no se publica por departamento"
    assert llamar(s, "comparar", {"indicador": HOGARES, "nivel": "departamento"})["motivo"] == "no se publica por departamento"


def test_ac_vi22_el_csv_lleva_el_periodo_el_margen_y_la_captura(cargado):  # noqa: F811
    s = cargado[1]
    t, obs, ind, cap = (pd.read_parquet(s / f"{n}.parquet") for n in ("territorios", "observaciones", "indicadores", "capturas"))
    with duckdb.connect(str(s / "observatorio.duckdb"), read_only=True) as con:
        fuentes = con.execute("select * from fuentes").df()
    csv = web.csv_observaciones(t, obs, ind, cap, fuentes, None, web.leer_margenes_publicados(s))
    v = csv[csv.indicador.str.startswith("vict_")]
    assert len(v) == 81 and v.margen_error_95.notna().sum() == 25
    f = v[(v.indicador == HOGARES) & (v.periodo == "2026-S1")].iloc[0]
    assert (f.valor, f.margen_error_95, f.tipo_periodo) == (3.9, 0.4, "semestre")
    # la captura: el archivo del informe y su sha256
    vigentes = cap[(cap.fuente_id == FUENTE_ID) & cap.vigente].set_index("archivo").sha256
    assert (v.archivo_origen.map(vigentes) == v.sha256).all() and f.archivo_origen.endswith("informe_2026-S1.html")
