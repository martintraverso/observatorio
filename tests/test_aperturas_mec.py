"""M14.3a (#378, AC-V61; D-M14.7 a D-M14.9): familia y apertura de los indicadores de educación."""

import json
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import aperturas_mec as am  # noqa: E402
import web as w  # noqa: E402


def fila(codigo, ruta, cuadro="II-9.9.9", nombre=None, derivado=False, formula=""):
    return {"codigo": codigo, "cuadro": cuadro, "ruta": ruta, "es_derivado": derivado, "formula": formula,
            "nombre": nombre or f"Título del cuadro: {ruta}"}


def par(d, v):
    return {"dimension": d, "valor": v}


def test_encabezados_totales_y_oferta_con_detalle():
    s, err = am.familias([
        fila("t", "TOTAL"),
        fila("pub", "FORMA DE ADMINISTRACIÓN/PÚBLICA/Total Público"),
        fila("pub_rural_m", "FORMA DE ADMINISTRACIÓN/PÚBLICA/Educación Inicial/Jardín común/SEXO/M"),
        fila("pub_esc_v", "FORMA DE ADMINISTRACIÓN/PÚBLICA/Inicial en Escuelas/SEXO/V"),
        fila("priv", "FORMA DE ADMINISTRACIÓN/PRIVADA*/Total"),
    ], {})
    assert err == []
    assert {c: e["familia"] for c, e in s.items()} == dict.fromkeys(s, "t")
    assert s["t"] == {"familia": "t", "apertura": []}
    assert s["pub"]["apertura"] == [par("Administración", "Pública")]
    assert s["priv"]["apertura"] == [par("Administración", "Privada")]  # sin el «*» del MEC
    # respuesta 1 en #378: la ruta entera en «Oferta» y `detalle`; respuesta 2: dimensiones cruzadas
    assert s["pub_rural_m"] == {"familia": "t", "detalle": True, "apertura": [
        par("Administración", "Pública"), par("Oferta", "Educación Inicial › Jardín común"), par("Sexo", "Mujeres")]}
    assert "detalle" not in s["pub_esc_v"] and s["pub_esc_v"]["apertura"][1] == par("Oferta", "Inicial en Escuelas")


@pytest.mark.parametrize("ruta, apertura", [
    # encabezados seguidos: se cruzan, en orden (revisión de #378)
    ("FORMA DE ADMINISTRACIÓN/TIPO DE EDUCACIÓN/PÚBLICA/Común",
     [par("Administración", "Pública"), par("Tipo de educación", "Común")]),
    # «<ENCABEZADO>/TOTAL» consume ese encabezado; lo que sigue es de otra dimensión
    ("FORMA DE ADMINISTRACIÓN/TOTAL/MUJER", [par("Sexo", "Mujeres")]),
    ("GRADO/TOTAL/Privada", [par("Administración", "Privada")]),
    # valores conocidos sin encabezado
    ("PRIVADA*/SEXO/Mujer", [par("Administración", "Privada"), par("Sexo", "Mujeres")]),
    ("TOTAL/Pública", [par("Administración", "Pública")]),
    # la «/» de «Educador/a» no separa segmentos
    ("FUNCIÓN/Educador/a auxiliar", [par("Función", "Educador/a auxiliar")]),
])
def test_rutas_leidas(ruta, apertura):
    assert am.analizar(ruta, None, {})[1] == apertura


def test_promovidos_sin_encabezado_y_otra_forma_del_encabezado_son_otras_familias():
    reg = {"II-9.9.9": {"grupos": {"RENDIMIENTO ESCOLAR/": "2020"}}}
    s, err = am.familias([
        fila("p", "PROMOVIDOS/TOTAL"), fila("pm", "PROMOVIDOS/Sexo/Mujer"),
        fila("np", "NO PROMOVIDOS/TOTAL"), fila("npm", "NO PROMOVIDOS/Sexo/Mujer"),
        fila("p20", "RENDIMIENTO ESCOLAR/PROMOVIDOS/TOTAL"), fila("p20r", "RENDIMIENTO ESCOLAR/PROMOVIDOS/ÁREA/Rural"),
    ], reg)
    assert err == []
    assert [s[c]["familia"] for c in ("p", "pm", "np", "npm", "p20", "p20r")] == ["p", "p", "np", "np", "p20", "p20"]
    assert s["pm"]["apertura"] == [par("Sexo", "Mujeres")]


def test_una_familia_por_medida_y_sin_total_cuando_el_mec_no_lo_publica():
    s, err = am.familias([
        fila("p_pub", "RENDIMIENTO ESCOLAR/PROMOVIDOS/FORMA DE ADMINISTRACIÓN/PÚBLICA"),
        fila("p_priv", "RENDIMIENTO ESCOLAR/PROMOVIDOS/FORMA DE ADMINISTRACIÓN/PRIVADA"),
        fila("np_t", "RENDIMIENTO ESCOLAR/NO PROMOVIDOS/TOTAL"),
        fila("np_pub", "RENDIMIENTO ESCOLAR/NO PROMOVIDOS/FORMA DE ADMINISTRACIÓN/PÚBLICA"),
    ], {})
    assert err == []
    # «Promovidos» no tiene total: la familia es su primera apertura y todos llevan sin_total (D-M14.8, nunca una suma)
    assert s["p_pub"] == {"familia": "p_pub", "apertura": [par("Administración", "Pública")], "sin_total": True}
    assert s["p_priv"]["familia"] == "p_pub" and s["p_priv"]["sin_total"]
    assert s["np_pub"] == {"familia": "np_t", "apertura": [par("Administración", "Pública")]}


def test_tasa_calculada_toma_la_apertura_de_su_numerador_y_es_su_propia_medida():
    filas = [fila("prom_t", "RENDIMIENTO ESCOLAR/PROMOVIDOS/TOTAL"),
             fila("prom_r", "RENDIMIENTO ESCOLAR/PROMOVIDOS/ÁREA DEMOGRÁFICA/RURAL"),
             fila("tasa_t", "", nombre="Tasa de promoción (por área demográfica)", derivado=True,
                  formula="prom_t / (prom_t + x)"),
             fila("tasa_r", "", nombre="Tasa de promoción — área demográfica · rural", derivado=True,
                  formula="prom_r / (prom_r + y)")]
    for f in filas:  # los códigos reales empiezan con edu_
        f["codigo"] = "edu_" + f["codigo"]
        f["formula"] = f["formula"].replace("prom_", "edu_prom_")
    s, err = am.familias(filas, {})
    assert err == []
    assert s["edu_tasa_r"] == {"familia": "edu_tasa_t", "apertura": [par("Área", "Rural")]}
    assert s["edu_tasa_t"] == {"familia": "edu_tasa_t", "apertura": []}


def test_un_par_que_tienen_todos_es_la_medida_no_una_apertura():
    # «% en privada» viene de la columna PRIVADA: es su propia familia, como en el mapa
    s, _ = am.familias([fila("edu_priv", "FORMA DE ADMINISTRACIÓN/PRIVADA"),
                        fila("edu_pct", "", nombre="% en privada", derivado=True, formula="edu_priv / edu_t")], {})
    assert s["edu_pct"] == {"familia": "edu_pct", "apertura": []}


def test_filas_sexo_en_un_total_y_grados():
    reg = {"II-9.9.9": {"fila": "Grado"}}
    s, err = am.familias([
        fila("t", "TOTAL GENERAL"),
        fila("tm", "TOTAL MUJERES"),
        fila("g4", "SEXO/V", nombre="Título: SEXO/V — cuarto"),
        fila("g1", "GRADO/1°"),
    ], reg)
    assert err == []
    assert s["tm"]["apertura"] == [par("Sexo", "Mujeres")]  # «TOTAL MUJERES» no es un total
    assert s["g4"]["apertura"] == [par("Sexo", "Varones"), par("Grado", "4.º")]
    assert s["g1"]["apertura"] == [par("Grado", "1.º")]


@pytest.mark.parametrize("filas, reg, error", [
    ([fila("a", "TOTAL"), fila("b", "Total")], {}, "2 totales"),
    ([fila("a", "SEXO/M"), fila("b", "SEXO/MUJER")], {}, "aperturas repetidas"),
    ([fila("a", "SEXO/M", nombre="T: SEXO/M — 10 años")], {}, "falta `fila`"),
    ([fila("a", "TOTAL"), fila("b", "Común"), fila("c", "TIPO DE EDUCACIÓN/Común")], {}, "como «Oferta» y como otra"),
])
def test_ac_v61_lo_que_no_cumple_se_informa(filas, reg, error):
    assert any(error in e for e in am.familias(filas, reg)[1])


def test_registro_aparte_nunca_descarta():
    reg = {"II-9.9.9": {"aparte": {"SEXO/MUJER": "repite «M» con otros valores"}}}
    s, err = am.familias([fila("t", "TOTAL"), fila("m", "SEXO/M"), fila("m2", "SEXO/MUJER")], reg)
    assert err == []
    assert s["m2"] == {"familia": "m2", "apertura": []} and s["m"]["familia"] == "t"


def test_el_registro_del_repo_cubre_ii_1_y_ii_2_y_el_mapa_conserva_lo_suyo():
    """Con el catálogo de indicadores del MEC (fixture o completo): ningún error en los capítulos cubiertos, y los
    indicadores del mapa con la familia y la apertura de fuentes/mapa/indicadores.yml."""
    salida = Path(__file__).resolve().parents[1] / "datos" / "salida" / "indicadores.parquet"
    if not salida.exists():
        pytest.skip("sin datos/salida (correr el pipeline)")
    ind = pd.read_parquet(salida)
    f = w.familias_educacion(ind)  # frena con ErrorRegistroMapa si un cuadro cubierto no cumple AC-V61
    entradas, _ = w.leer_registro_mapa()
    for codigo in set(f) & set(entradas):
        assert (f[codigo]["familia"], f[codigo]["apertura"]) == (entradas[codigo]["familia"], entradas[codigo]["apertura"])


def test_ac_v61_en_cada_educacion_json(web, modo):
    """AC-V61 (data) sobre lo publicado: en los capítulos cubiertos, cada indicador tiene familia y apertura; cada
    familia tiene un solo total o todos sus indicadores `sin_total`; ninguna apertura se repite en una familia."""
    archivos = sorted((web / "fichas").glob("*/*/educacion.json"))
    if not archivos:
        assert modo != "completo", "con datos completos hay educación en las fichas"
        pytest.skip("el fixture no tiene educación en la salida de la sesión")
    for path in archivos:
        ind = json.loads(path.read_text(encoding="utf-8"))["indicadores"]
        fams = defaultdict(list)
        for codigo, i in ind.items():
            if not (i.get("cuadro") or "").startswith(am.CUBIERTOS):
                continue
            assert "familia" in i and isinstance(i.get("apertura"), list), f"{path}: {codigo} sin familia"
            fams[i["familia"]].append(i)
        for familia, miembros in fams.items():
            totales = [m for m in miembros if not m["apertura"]]
            # una ficha puede no tener el valor del total de su territorio: se controla que no haya dos, y que
            # `sin_total` sea igual en toda la familia
            assert len(totales) <= 1 and len({bool(m.get("sin_total")) for m in miembros}) == 1, f"{path}: {familia}"
            claves = [tuple((p["dimension"], p["valor"]) for p in m["apertura"]) for m in miembros]
            assert len(claves) == len(set(claves)), f"{path}: apertura repetida en {familia}"
