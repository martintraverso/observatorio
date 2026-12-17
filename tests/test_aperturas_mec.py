"""M14.3a (#378), M14.3b (#379) y M14.3c (#380), AC-V61; D-M14.7 a D-M14.9: familia y apertura de los indicadores de educación."""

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


# --- M14.3b (#379): las reglas y claves del registro que piden II-3 y II-4 ---

@pytest.mark.parametrize("ruta, apertura", [
    # respuesta 1 en #379: «TOTAL <valor conocido>» es esa apertura, no un total
    ("TOTAL PRIVADOS", [par("Administración", "Privada")]),
    ("TOTAL LICEOS PÚBLICOS", [par("Administración", "Pública")]),
    # …salvo que esa dimensión ya esté en la ruta: entonces es el total de lo anterior
    ("FORMA DE ADMINISTRACIÓN/PÚBLICA/Total Público", [par("Administración", "Pública")]),
    # «SEXO/T»: el total de sexo; «RENDIMIENTO/<medida>» no deja par
    ("SEXO/T", []),
    ("RENDIMIENTO/Promovido/SEXO/Mujer", [par("Sexo", "Mujeres")]),
    ("RURAL", [par("Área", "Rural")]),
])
def test_rutas_leidas_ii_3_y_ii_4(ruta, apertura):
    assert am.analizar(ruta, None, {})[1] == apertura


def test_rendimiento_separa_medidas_sin_importar_mayusculas():
    assert am.analizar("RENDIMIENTO/No Promovido", None, {})[0] == am.analizar("RENDIMIENTO/No promovido", None, {})[0]
    assert am.analizar("RENDIMIENTO/Promovido", None, {})[0] != am.analizar("RENDIMIENTO/No promovido", None, {})[0]


def test_registro_plan_como_dimension_y_lista_de_dimensiones():
    # respuesta 2 en #379: «Plan» es una dimensión; «TOTAL PLAN 94» es Plan: 1994; un encabezado abre dos dimensiones
    reg = {"II-9.9.9": {"dimensiones": {"ORIENTACIÓN PLAN": ["Plan", "Orientación"]},
                        "valores": {"94": "Plan: 1994", "PLAN 94": "Plan: 1994", "REFORMULACIÓN 2006": "Plan: 2006"}}}
    s, err = am.familias([
        fila("t", "TOTAL GENERAL"), fila("p94", "TOTAL PLAN 94"),
        fila("b", "ORIENTACIÓN PLAN / 94/2º B"), fila("art", "ORIENTACIÓN PLAN / REFORMULACIÓN 2006/DivArt"),
    ], reg)
    assert err == []
    assert s["p94"] == {"familia": "t", "apertura": [par("Plan", "1994")]}
    assert s["b"]["apertura"] == [par("Plan", "1994"), par("Orientación", "2º B")]
    assert s["art"]["apertura"] == [par("Plan", "2006"), par("Orientación", "DivArt")]


def test_registro_valores_oferta_y_filas():
    reg = {"fila": "Turno", "dimensiones": {"TIPO DE CURSO": "Oferta"}, "valores": {
        "SEXTO GRADO": "Oferta: ",  # un nivel que agrupa todo el cuadro: no suma a la oferta
        "MEDIA BÁSICA PÚBLICA": "Administración: Pública",
        "FORMACIÓN PROFESIONAL BÁSICA PLAN: 2007": "Oferta: Formación profesional básica (plan 2007)"}}
    _, a, _ = am.analizar("SEXTO GRADO/TOTAL Plan 94", None, reg)
    assert a == []
    _, a, _ = am.analizar("TOTAL", None, reg, fila="MEDIA BÁSICA PÚBLICA")
    assert a == [par("Administración", "Pública")]  # la fila nombrada por el registro, no «Turno»
    _, a, _ = am.analizar("TOTAL", None, reg, fila="Diurna")
    assert a == [par("Turno", "Diurna")]
    _, a, _ = am.analizar("TIPO DE CURSO/FORMACIÓN PROFESIONAL BÁSICA PLAN: 2007/Sexo/M", None, reg)
    assert a == [par("Oferta", "Formación profesional básica (plan 2007)"), par("Sexo", "Mujeres")]


def test_registro_valor_con_su_modalidad():
    reg = {"valores": {"DGES": "Modalidad: DGES"}}
    assert am.analizar("MODALIDAD/DGES/TOTAL PRIVADOS", None, reg)[1] == [
        par("Modalidad", "DGES"), par("Administración", "Privada")]


def test_tasa_con_periodo_en_el_nombre_es_la_misma_medida_que_sus_aperturas():
    filas = [fila("edu_p", "RENDIMIENTO/Promovido"), fila("edu_pf", "FIGARI/RENDIMIENTO/Promovido"),
             fila("edu_t", "", nombre="Tasa de promoción (2021–2023)", derivado=True, formula="edu_p / x"),
             fila("edu_tf", "", nombre="Tasa de promoción — figari", derivado=True, formula="edu_pf / y")]
    s, err = am.familias(filas, {})
    assert err == [] and s["edu_tf"] == {"familia": "edu_t", "apertura": [par("Oferta", "Figari")]}


def test_registro_totales_y_medidas():
    # respuesta 3 en #379: «TOTAL DOCENTES» es el total de la medida «Personal docente», no de todo el cuadro
    reg = {"II-9.9.9": {"medidas": ["PERSONAL DOCENTE", "HORAS DOCENTES"],
                        "totales": {"TOTAL DOCENTES": "PERSONAL DOCENTE", "TOTAL HORAS": "HORAS DOCENTES"},
                        "valores": {"TITULADOS": "Titulación: Titulados"}}}
    s, err = am.familias([
        fila("td", "TOTAL DOCENTES"), fila("pd_t", "PERSONAL DOCENTE/TITULADOS"),
        fila("th", "TOTAL HORAS"), fila("hd_t", "HORAS DOCENTES/TITULADOS"),
    ], reg)
    assert err == []
    assert s["pd_t"] == {"familia": "td", "apertura": [par("Titulación", "Titulados")]}
    assert s["hd_t"] == {"familia": "th", "apertura": [par("Titulación", "Titulados")]}


def test_registro_aparte_por_codigo_conserva_su_apertura():
    # el total «sin privados» de 2020–2022 tiene la misma ruta que el de 2023–2024: aparte por patrón de código
    reg = {"II-9.9.9": {"fila": "Edad", "aparte": {"edu_x_sin_privados__*": "otro concepto"}}}
    filas = [fila("edu_x__10", "TOTAL", nombre="T: TOTAL — 10 años"),
             fila("edu_x_sin_privados__10", "TOTAL", nombre="T: TOTAL — 10 años"),
             fila("edu_x_sin_privados__11", "SEXO/M", nombre="T: SEXO/M — 11 años")]
    s, err = am.familias(filas, reg)
    assert err == []
    assert s["edu_x_sin_privados__10"] == {"familia": "edu_x_sin_privados__10", "apertura": [par("Edad", "10 años")],
                                           "sin_total": True}
    assert s["edu_x_sin_privados__11"]["apertura"] == [par("Sexo", "Mujeres"), par("Edad", "11 años")]
    assert s["edu_x__10"]["familia"] == "edu_x__10"


def test_registro_jerarquia_de_la_oferta_gana_sobre_total():
    # respuesta 1 en #380: «Total Universidades» lo nombra el registro (no es el total del cuadro) y la «Oferta» trae
    # su jerarquía con « › »
    reg = {"II-9.9.9": {"valores": {"Total Universidades": "Oferta: Universidades",
                                    "UTEC": "Oferta: Universidades › Públicas › UTEC"}}}
    s, err = am.familias([fila("t", "TOTAL"), fila("u", "Total Universidades"), fila("utec", "UTEC")], reg)
    assert err == []
    assert s["u"] == {"familia": "t", "apertura": [par("Oferta", "Universidades")]}
    assert s["utec"] == {"familia": "t", "apertura": [par("Oferta", "Universidades › Públicas › UTEC")],
                         "detalle": True}


def test_registro_medida_en_la_fila():
    # respuesta 2 en #380: en «UDELAR/Ingresados Grado», la parte que está en `medidas` es la medida
    reg = {"II-9.9.9": {"fila": "Institución", "medidas": ["Ingresados Grado", "Matrícula Grado"],
                        "dimensiones": {"ORIGEN": "Origen"}}}
    filas = [fila(f"{m}_{i}_{r}", ruta, nombre=f"T: {ruta} — {inst}/{med}")
             for m, med in (("ig", "Ingresados Grado"), ("mg", "Matrícula Grado"))
             for i, inst in (("u", "UdelaR"), ("c", "Universidad ORT"))
             for r, ruta in (("t", "TOTAL"), ("m", "ORIGEN/Montevideo"))]
    s, err = am.familias(filas, reg)
    assert err == []
    assert s["ig_u_m"]["familia"] == s["ig_c_t"]["familia"] != s["mg_u_m"]["familia"]  # una familia por medida
    assert s["ig_u_m"]["apertura"] == [par("Origen", "Montevideo"), par("Institución", "UdelaR")]
    assert s["mg_c_t"]["apertura"] == [par("Institución", "Universidad ORT")]


def test_registro_fila_total():
    # respuesta 3 en #380: la fila «CENFORES -INAU» es el total del cuadro, las otras son la formación
    reg = {"II-9.9.9": {"fila": "Formación", "fila_total": "CENFORES -INAU"}}
    s, err = am.familias([fila("t", "TOTAL", nombre="T: TOTAL — CENFORES -INAU"),
                          fila("d", "TOTAL", nombre="T: TOTAL — Con doctorado"),
                          fila("m", "SEXO/M", nombre="T: SEXO/M — CENFORES -INAU")], reg)
    assert err == []
    assert s["t"] == {"familia": "t", "apertura": []}
    assert s["d"] == {"familia": "t", "apertura": [par("Formación", "Con doctorado")]}
    assert s["m"] == {"familia": "t", "apertura": [par("Sexo", "Mujeres")]}


def test_serie_sin_cuadro_cada_nivel_su_familia():
    # respuesta 4 en #380: la serie nacional de matrícula (sin cuadro) no se agrupa: cada nivel es su familia
    s, err = am.familias([fila("edu_serie_total", "", cuadro=""), fila("edu_serie_inicial", "", cuadro="")], {})
    assert err == []
    assert s == {"edu_serie_total": {"familia": "edu_serie_total", "apertura": []},
                 "edu_serie_inicial": {"familia": "edu_serie_inicial", "apertura": []}}
    _, err = am.familias([fila("edu_otra", "TOTAL", cuadro="")], {})
    assert err and "edu_otra" in err[0]  # otra columna sin cuadro no pasa sin control


def test_el_registro_del_repo_cubre_los_capitulos_y_el_mapa_conserva_lo_suyo():
    """Con el catálogo de indicadores del MEC (fixture o completo): ningún error en todo el catálogo (#380), y los
    indicadores del mapa con la familia y la apertura de fuentes/mapa/indicadores.yml."""
    salida = Path(__file__).resolve().parents[1] / "datos" / "salida" / "indicadores.parquet"
    if not salida.exists():
        pytest.skip("sin datos/salida (correr el pipeline)")
    ind = pd.read_parquet(salida)
    f = w.familias_educacion(ind)  # frena con ErrorRegistroMapa si un cuadro cubierto no cumple AC-V61
    entradas, _ = w.leer_registro_mapa()
    assert all(isinstance(e.get("medida"), str) for e in f.values())  # M14.5 (#361), también los del mapa
    for codigo in set(f) & set(entradas):
        assert (f[codigo]["familia"], f[codigo]["apertura"]) == (entradas[codigo]["familia"], entradas[codigo]["apertura"])
    # en una familia con indicadores del mapa, una dimensión que solo traen las reglas tiene más de un valor (si no,
    # «Ver por» no la muestra y ese indicador queda inalcanzable: «Oferta» por «Tipo de curso», revisión de #379)
    del_mapa = {e["familia"] for e in entradas.values()}
    valores = defaultdict(set)
    for codigo, e in f.items():
        if e["familia"] in del_mapa:
            for p in e["apertura"]:
                valores[(e["familia"], p["dimension"])].add(p["valor"])
    assert not [c for c, e in f.items() if c not in entradas and e["familia"] in del_mapa
                and any(len(valores[(e["familia"], p["dimension"])]) == 1 for p in e["apertura"])]


def test_m14_5_la_medida_de_cada_indicador_para_ver_por():
    """M14.5 (#361): la medida que separa las familias de un cuadro, con un nombre para personas (R3); la forma del
    encabezado (otro año) va aparte, y una columna «aparte» lo dice."""
    reg = {"II-9.9.9": {"grupos": {"RENDIMIENTO ESCOLAR/": "encabezado de 2020"}, "medidas": ["EGR."],
                        "aparte": {"PRIVADA/TOTAL": "repite otra columna"}}}
    s, err = am.familias([
        fila("t", "TOTAL"), fila("m", "SEXO/M"), fila("edu_prom", "PROMOVIDOS/TOTAL"), fila("egr", "EGR./TOTAL"),
        fila("edu_prom20", "RENDIMIENTO ESCOLAR/PROMOVIDOS/TOTAL"), fila("rep", "PRIVADA/TOTAL"),
        fila("tasa", "", nombre="Tasa de promoción en educación primaria común (2021–2024)", derivado=True,
             formula="edu_prom / (edu_prom + x) × 100"),
        fila("priv", "", nombre="Matrícula de primaria común: % en privada", derivado=True, formula="m / t × 100"),
    ], reg, con_medida=True)
    assert err == []
    assert {c: e["medida"] for c, e in s.items()} == {
        "t": "", "m": "", "edu_prom": "Promovidos", "egr": "Egresados", "edu_prom20": "Promovidos", "rep": "",
        "tasa": "Tasa de promoción", "priv": "% en privada"}
    assert {c: e["forma"] for c, e in s.items() if "forma" in e} == {"edu_prom20": "encabezado de 2020"}
    assert [c for c, e in s.items() if e.get("aparte")] == ["rep"]


def test_ac_v61_en_cada_educacion_json(web, modo):
    """AC-V61 (data) sobre lo publicado: todo indicador de educación (#380: todo el catálogo, también la serie de
    matrícula sin cuadro) tiene familia y apertura; cada
    familia tiene un solo total o todos sus indicadores `sin_total`; ninguna apertura se repite en una familia."""
    archivos = sorted((web / "fichas").glob("*/*/educacion.json"))
    if not archivos:
        assert modo != "completo", "con datos completos hay educación en las fichas"
        pytest.skip("el fixture no tiene educación en la salida de la sesión")
    from web import leer_educacion

    for path in archivos:
        ind = leer_educacion(path)["indicadores"]  # #354: el índice y sus cuadros
        fams = defaultdict(list)
        for codigo, i in ind.items():
            assert "familia" in i and isinstance(i.get("apertura"), list), f"{path}: {codigo} sin familia"
            assert isinstance(i.get("medida"), str), f"{path}: {codigo} sin medida (M14.5, #361)"
            fams[i["familia"]].append(i)
        for familia, miembros in fams.items():
            totales = [m for m in miembros if not m["apertura"]]
            # una ficha puede no tener el valor del total de su territorio: se controla que no haya dos, y que
            # `sin_total` sea igual en toda la familia
            assert len(totales) <= 1 and len({bool(m.get("sin_total")) for m in miembros}) == 1, f"{path}: {familia}"
            claves = [tuple((p["dimension"], p["valor"]) for p in m["apertura"]) for m in miembros]
            assert len(claves) == len(set(claves)), f"{path}: apertura repetida en {familia}"
