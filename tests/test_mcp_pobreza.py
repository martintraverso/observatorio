"""AC-PB29 (F6.7c, #486): la pobreza en el servidor MCP y en las descargas. Los informes de los fixtures de F6.1 cargados
por el pipeline, con la fuente activada solo en la copia de la base, más un departamento calculado con microdatos."""

from __future__ import annotations

import duckdb
import pytest
import web
from ine_pobreza_captura import FUENTE_ID
from observatorio_mcp.busqueda import ETIQUETA_CALCULO
from observatorio_mcp.servidor import crear_servidor
from test_ine_pobreza_cargar import INT, MVD, PAIS, capturar, correr, entorno  # noqa: F401
from test_mcp import Base, llamar

FLORES, CALC = "INE-2023/departamento/07", "ine_ech_microdatos_pobreza"
METODO = "Kish, conglomerado UPM"


@pytest.fixture
def salida_pobreza(entorno):  # noqa: F811
    crudo, salida = entorno
    capturar(crudo)
    correr(crudo, salida)
    return salida


@pytest.fixture
def ruta(salida_pobreza):
    ruta = salida_pobreza / "observatorio.duckdb"
    with duckdb.connect(str(ruta)) as con:
        con.execute(f"update fuentes set estado = 'activa' where id in ('{FUENTE_ID}', '{CALC}')")
    return ruta


def con_calculado(ruta, *territorios):
    """Agrega `pobreza_personas_calc` (con su fila en `calculos`) copiando la estructura de `pobreza_personas`."""
    with duckdb.connect(str(ruta)) as con:
        con.execute("delete from indicadores where codigo = 'pobreza_personas_calc'")
        con.execute(f"insert into indicadores select * replace ('pobreza_personas_calc' as codigo, '{CALC}' as fuente_id, "
                    "true as es_calculado) from indicadores where codigo = 'pobreza_personas'")
        con.execute(f"insert into capturas select * replace ('{CALC}:abc' as id, '{CALC}' as fuente_id) from capturas "
                    f"where fuente_id = '{FUENTE_ID}' limit 1")
        for t in territorios:
            con.execute(f"insert into observaciones select * replace ('pobreza_personas_calc' as indicador, '{t}' as "
                        f"territorio_id, 20.5 as valor, '{CALC}:abc' as captura_id) from observaciones where indicador = "
                        f"'pobreza_personas' and territorio_id = '{INT}' and periodo = '2025'")
            con.execute("insert into calculos (indicador, territorio_id, periodo, metodo, margen_error_95) values "
                        f"('pobreza_personas_calc', '{t}', '2025', '{METODO}', 4.4)")


def test_ac_pb29_lo_publicado_va_con_el_margen_del_ine_y_no_es_calculado(ruta):
    s = crear_servidor(Base(ruta, "datos-prueba"))
    r = llamar(s, "obtener_valores", {"indicador": "pobreza_personas", "territorios": [PAIS, MVD, INT], "periodo": "2025"})
    assert {v["territorio"]["id"]: (v["valor"], v["margen_error_95"]) for v in r["valores"]} == {
        PAIS: (16.6, 0.7), MVD: (18.7, 1.3), INT: (15.3, 0.9)}
    assert r["indicador"]["calculado"] is False and "etiqueta_calculo" not in r["indicador"]
    assert not any("metodo" in v or v["calculado"] for v in r["valores"])
    assert all(v["cita"]["captura_id"].startswith(f"{FUENTE_ID}:") for v in r["valores"])

    puntos = {p["periodo"]: p for p in llamar(s, "obtener_serie", {"indicador": "pobreza_personas", "territorio": PAIS})
              ["tramos"][0]["puntos"]}
    assert puntos["2025"]["margen_error_95"] == 0.7 and "metodo" not in puntos["2025"]
    assert "margen_error_95" not in puntos["2015"]  # el INE no lo publica: no se inventa

    c = llamar(s, "comparar", {"indicador": "pobreza_personas", "nivel": "departamento", "periodo": "2025"})
    assert [(v["id"], v["margen_error_95"]) for v in c["valores"]] == [(MVD, 1.3)]
    assert (c["total_publicado"]["valor"], c["total_publicado"]["margen_error_95"]) == (16.6, 0.7)


def test_ac_pb29_el_margen_de_otra_captura_no_vale(ruta):
    with duckdb.connect(str(ruta)) as con:
        con.execute(f"update margenes set captura_id = '{FUENTE_ID}:otra' where territorio_id = '{PAIS}'")
    r = llamar(crear_servidor(Base(ruta, "datos-prueba")), "obtener_valores",
               {"indicador": "pobreza_personas", "territorios": [PAIS], "periodo": "2025"})
    assert r["valores"][0]["valor"] == 16.6 and "margen_error_95" not in r["valores"][0]


def test_ac_pb29_lo_calculado_va_con_etiqueta_margen_y_metodo(ruta):
    con_calculado(ruta, FLORES)
    r = llamar(crear_servidor(Base(ruta, "datos-prueba")), "obtener_valores",
               {"indicador": "pobreza_personas_calc", "territorios": [FLORES]})
    ind, v = r["indicador"], r["valores"][0]
    assert ind["calculado"] is True and ind["etiqueta_calculo"] == ETIQUETA_CALCULO and ind["metodo"] == METODO
    assert ind["metodo_url"].endswith(f"/fuentes/{CALC}")
    assert (v["valor"], v["margen_error_95"], v["calculado"]) == (20.5, 4.4, True)


def test_ac_pb29_ni_el_departamento_se_completa_con_el_interior_ni_al_reves(ruta):
    con_calculado(ruta, FLORES)
    s = crear_servidor(Base(ruta, "datos-prueba"))
    r = llamar(s, "obtener_valores", {"indicador": "pobreza_personas", "territorios": [FLORES], "periodo": "2025"})
    assert r["valores"] == []
    alternativas = r["sin_dato"][0]["alternativas"]["territorios_que_lo_contienen"]
    assert INT in {t["id"] for t in alternativas} and not any("valor" in t for t in alternativas)
    r = llamar(s, "obtener_valores", {"indicador": "pobreza_personas_calc", "territorios": [INT, PAIS]})
    assert r["valores"] == [] and {x["territorio"]["id"] for x in r["sin_dato"]} == {INT, PAIS}
    assert "20.5" not in str(r["sin_dato"])


def test_ac_pb29_un_departamento_sin_valor_calculado_dice_la_regla_de_precision(ruta):
    con_calculado(ruta, MVD)
    pedido = {"indicador": "pobreza_personas_calc", "territorios": [MVD, FLORES, PAIS]}
    with duckdb.connect(str(ruta)) as con:
        con.execute("insert into indicadores_web (codigo, niveles, periodos) values "
                    "('pobreza_personas_calc', ['departamento'], ['2025'])")
    s = crear_servidor(Base(ruta, "datos-prueba"))
    c = llamar(s, "comparar", {"indicador": "pobreza_personas_calc", "nivel": "departamento"})
    assert c["sin_valor"]["cantidad"] and "15 %" in c["sin_valor"]["motivo"]
    r = llamar(s, "obtener_valores", pedido)
    assert [v["territorio"]["id"] for v in r["valores"]] == [MVD]
    assert r["sin_dato"][1]["motivo"] == "no se publica por país"
    assert r["sin_dato"][0]["motivo"].startswith("sin dato para 2025 (") and "15 %" in r["sin_dato"][0]["motivo"]


def test_ac_pb29_sin_los_metadatos_de_niveles_no_se_afirma_la_razon(ruta):
    con_calculado(ruta, MVD)
    r = llamar(crear_servidor(Base(ruta, "datos-prueba")), "obtener_valores",
               {"indicador": "pobreza_personas_calc", "territorios": [MVD, FLORES, PAIS]})
    assert [x["motivo"] for x in r["sin_dato"]] == ["sin dato para 2025"] * 2


def test_ac_pb29_una_base_sin_la_tabla_margenes_sigue_andando(ruta):
    """Un release anterior a F6.3b1 (#478)."""
    with duckdb.connect(str(ruta)) as con:
        con.execute("drop table margenes")
    r = llamar(crear_servidor(Base(ruta, "datos-prueba")), "obtener_valores",
               {"indicador": "pobreza_personas", "territorios": [PAIS], "periodo": "2025"})
    assert r["valores"][0]["valor"] == 16.6 and "margen_error_95" not in r["valores"][0]


def test_el_resumen_dice_donde_se_publica_la_pobreza():
    from observatorio_mcp.comparar import SECCIONES_FICHA, texto_en_padre
    assert SECCIONES_FICHA.index(["Pobreza"]) == SECCIONES_FICHA.index(["Trabajo", "Ingresos"]) + 1
    assert texto_en_padre(["Pobreza"], "departamento") == "Pobreza: se publica para Montevideo"


def test_ac_pb29_las_descargas_llevan_los_dos_margenes(ruta, salida_pobreza):
    """El CSV sale de las mismas tablas: el margen del INE sin método, el calculado con el suyo."""
    con_calculado(ruta, FLORES)
    with duckdb.connect(str(ruta), read_only=True) as con:
        t, o, i, c, f, k, m = (con.execute(f"select * from {x}").df() for x in (
            "territorios", "observaciones", "indicadores", "capturas", "fuentes", "calculos", "margenes"))
    o = o[o.indicador.isin(["pobreza_personas", "pobreza_personas_calc"]) & (o.periodo == "2025")]
    d = web.csv_observaciones(t, o, i, c, f, k, m).set_index(["indicador", "territorio_id"])
    ine, calc = d.loc[("pobreza_personas", INT)], d.loc[("pobreza_personas_calc", FLORES)]
    assert (ine.valor, ine.margen_error_95, ine.metodo, ine.es_calculado) == (15.3, 0.9, "", "false")
    assert (calc.valor, calc.margen_error_95, calc.metodo, calc.es_calculado) == (20.5, 4.4, METODO, "true")
