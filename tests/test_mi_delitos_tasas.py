"""F5.6c (#367): tasas de delitos por 100.000 habitantes (AC-C14, AC-C15, AC-C16)."""

import json

import ine_poblacion as ip
import mi_delitos_cargar as mc
import mi_delitos_tasas as mt
import pandas as pd
import pytest
from conftest import MODO
from mi_delitos import INDICADORES
from test_mi_delitos_cargar import POBLACION, censo, correr, entorno, obs_mi, valor  # noqa: F401

from comun.capturas import Historial

PAIS, MVD = "INE-2023/pais/UY", "INE-2023/departamento/01"
SECC = "MI-2025/seccional_policial/"


def conteo(indicador, territorio, periodo, v):
    return {"indicador": indicador, "territorio_id": territorio, "periodo": str(periodo), "valor": float(v),
            "es_estimado": False, "captura_id": "mi_delitos:x"}


def poblacion(*filas):
    return pd.DataFrame(filas, columns=["territorio_id", "periodo", "poblacion", "estimada"])


# AC-C16: la cuenta con la cifra del país de AC-C13 (376 víctimas en 2025) y la planilla real del INE
def test_ac_c16_tasa_de_homicidios_del_pais_2025():
    pais_2025 = ip.leer_planilla(POBLACION[1].read_bytes(), "proyectada")[PAIS][2025]
    t, sin = mt.calcular(pd.DataFrame([conteo("crim_homicidios", PAIS, 2025, 376)]),
                         poblacion((PAIS, "2025", pais_2025, False)))
    assert t.indicador.tolist() == ["crim_homicidios_tasa"] and sin == {}
    assert t.valor.item() == pytest.approx(376 / pais_2025 * 100_000, rel=1e-12)
    assert 10 < t.valor.item() < 11 and t.valor.item() != round(t.valor.item(), 1)  # sin redondear
    assert t.captura_id.item() == "mi_delitos:x" and not t.es_estimado.item()


# AC-C15: sin tasa con menos de 1.000 habitantes; AC-C16: sin población, sin tasa
def test_ac_c15_sin_tasa_con_poblacion_chica_o_sin_poblacion():
    o = pd.DataFrame([conteo("crim_hurtos", SECC + c, 2020, 5) for c in ("0101", "0102", "0103", "0104")])
    t, sin = mt.calcular(o, poblacion((SECC + "0101", None, 999.9, True), (SECC + "0102", None, 1000.0, True),
                                      (SECC + "0103", None, 0.0, True)))
    assert t.territorio_id.tolist() == [SECC + "0102"] and t.valor.item() == 500 and t.es_estimado.item()
    assert sin == {SECC + "0101": 999.9, SECC + "0103": 0.0, SECC + "0104": 0.0}


def test_sin_la_poblacion_del_anio_en_un_departamento_frena():
    o = pd.DataFrame([conteo("crim_hurtos", MVD, a, 5) for a in (2024, 2025)])
    with pytest.raises(mt.ErrorTasas, match="2025"):
        mt.calcular(o, poblacion((MVD, "2024", 1e6, False)))


# AC-C15: Σ(POB_TOT_23 del segmento × peso); la sección y el barrio, que también se superponen, no cuentan
def test_ac_c15_poblacion_de_la_seccional_desde_los_segmentos():
    censo_ = pd.Series({"INE-2023/segmento/1": 1000.0, "INE-2023/segmento/2": 500.0, "INE-2023/seccion/1": 9e9})
    corr = pd.DataFrame([["INE-2023/segmento/1", SECC + "0101", "interseca", 0.25],
                         ["INE-2023/segmento/1", SECC + "0102", "interseca", 0.75],
                         ["INE-2023/segmento/2", SECC + "0102", "interseca", 1.0],
                         ["INE-2023/seccion/1", SECC + "0101", "interseca", 1.0],
                         ["INE-2023/segmento/2", "INE-2023/localidad/1", "pertenece_a", 1.0]],
                        columns=["origen_id", "destino_id", "tipo", "peso"])
    assert mt.poblacion_seccionales(censo_, corr).to_dict() == {SECC + "0101": 250.0, SECC + "0102": 1250.0}


# AC-C14
def test_ac_c14_catalogo_de_las_tasas():
    ind = mt.indicadores().set_index("codigo")
    assert set(ind.index) == {f"{c}_tasa" for c in INDICADORES}
    assert ind.es_derivado.all() and set(ind.tema) == {"Seguridad"}
    assert set(ind.unidad) == {"por 100.000 habitantes"}
    for c in INDICADORES:
        f = ind.loc[f"{c}_tasa"]
        assert f.formula.startswith(f"{c} / población × 100.000") and "pob_proyectada_30jun" in f.formula
        assert "INE" in f.nota and "revisión 2025" in f.nota and "Censo 2023" in f.nota
        assert "1.000 habitantes" in f.nota
    assert "cárceles" in ind.loc["crim_homicidios_tasa"].nota and "cárceles" not in ind.loc["crim_hurtos_tasa"].nota
    assert "barrio" not in ind.loc["crim_homicidios_tasa"].nota  # los homicidios no traen barrio


# AC-C14, AC-C15 sobre la carga completa del fixture
def test_cada_conteo_tiene_su_tasa_con_la_poblacion_de_su_nivel(entorno):  # noqa: F811
    crudo, salida = entorno
    if MODO == "fixture":  # ningún segmento del recorte del Censo cae en las seccionales del recorte del KML
        p = salida / "correspondencias.parquet"
        seg = pd.read_parquet(salida / "observaciones.parquet").query(
            "indicador == 'pob_total' and valor > 1000 and territorio_id.str.contains('/segmento/')").iloc[0]
        nuevas = pd.DataFrame([[seg.territorio_id, SECC + "0110", "interseca", 1.0, "interseccion_area"],
                               [seg.territorio_id, SECC + "0116", "interseca", 999 / seg.valor, "interseccion_area"]],
                              columns=["origen_id", "destino_id", "tipo", "peso", "metodo"])
        pd.concat([pd.read_parquet(p), nuevas], ignore_index=True).to_parquet(p, index=False)
    assert correr(crudo, salida) == 0
    o, _ = obs_mi(salida)
    if MODO == "fixture":
        assert valor(o, "crim_hurtos_tasa", SECC + "0110", 2013) == pytest.approx(
            valor(o, "crim_hurtos", SECC + "0110", 2013) / seg.valor * 100_000, rel=1e-12)
        assert not (o.territorio_id.eq(SECC + "0116") & o.indicador.str.endswith("_tasa")).any()  # 999 habitantes
    todas = pd.read_parquet(salida / "observaciones.parquet")
    pob = todas[todas.indicador.str.startswith("pob_")].set_index(["indicador", "territorio_id", "periodo"]).valor
    tasas = o[o.indicador.str.endswith("_tasa")]
    for anio, fuente in ((2013, "pob_estimada_30jun"), (2023, "pob_estimada_30jun"), (2024, "pob_proyectada_30jun"),
                         (2025, "pob_proyectada_30jun")):
        for t in (PAIS, MVD):
            assert valor(o, "crim_homicidios_tasa", t, anio) == pytest.approx(
                valor(o, "crim_homicidios", t, anio) / pob[fuente, t, str(anio)] * 100_000, rel=1e-12)
    # las víctimas en cárceles están en la tasa del país y en la de ningún departamento
    h = o[(o.indicador == "crim_homicidios") & (o.periodo == "2021")].set_index("territorio_id").valor
    assert h[PAIS] > h[h.index.str.contains("/departamento/")].sum()
    # barrio: la población del Censo 2023 en todos los años; no es una estimación
    barrio = tasas[tasas.territorio_id.str.contains("/barrio_mvd/") & (tasas.valor > 0)].iloc[0]
    n = valor(o, barrio.indicador.removesuffix("_tasa"), barrio.territorio_id, barrio.periodo)
    assert barrio.valor == pytest.approx(n / pob["pob_total", barrio.territorio_id, "2023"] * 100_000, rel=1e-12)
    # solo las tasas de las seccionales son estimadas; los conteos, nunca
    secc = tasas.territorio_id.str.startswith(SECC)
    assert secc.any() and tasas[secc].es_estimado.all() and not tasas[~secc].es_estimado.any()
    assert not o[~o.indicador.str.endswith("_tasa")].es_estimado.any()
    # país y departamentos: una tasa por conteo; el reporte nombra las seccionales sin tasa
    grandes = o[o.territorio_id.str.contains("/pais/|/departamento/")]
    assert 2 * grandes.indicador.str.endswith("_tasa").sum() == len(grandes)
    conteos_secc = set(o[o.territorio_id.str.startswith(SECC)].territorio_id)
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Tasas por 100.000 habitantes" in reporte
    for t in conteos_secc - set(tasas.territorio_id):
        assert t in reporte


def test_una_poblacion_revisada_vuelve_a_calcular_las_tasas(entorno, capsys):  # noqa: F811
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    antes, _ = obs_mi(salida)
    d = salida / "fuentes" / "ine_poblacion_proyecciones_rev2025" / "observaciones.parquet"
    for p in (d, salida / "observaciones.parquet"):
        o = pd.read_parquet(p)
        o.loc[(o.indicador == "pob_proyectada_30jun") & (o.periodo == "2025"), "valor"] *= 2
        o.to_parquet(p, index=False)
    capsys.readouterr()
    assert correr(crudo, salida) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["resultado"] == "reprocesado"
    assert "cambió la población" in Historial(salida).ultima_procesada("mi_delitos")["detalle"]
    ahora, _ = obs_mi(salida)
    assert valor(ahora, "crim_homicidios_tasa", PAIS, 2025) == pytest.approx(
        valor(antes, "crim_homicidios_tasa", PAIS, 2025) / 2)
    assert valor(ahora, "crim_homicidios", PAIS, 2025) == valor(antes, "crim_homicidios", PAIS, 2025)


@pytest.mark.parametrize("falta", ["pob_estimada_30jun", "pob_total", "correspondencias"])
def test_sin_la_poblacion_frena(entorno, falta):  # noqa: F811
    _, salida = entorno
    if falta == "correspondencias":
        c = pd.read_parquet(salida / "correspondencias.parquet")
        c[c.tipo != "interseca"].to_parquet(salida / "correspondencias.parquet", index=False)
    else:
        o = pd.read_parquet(salida / "observaciones.parquet")
        o[o.indicador != falta].to_parquet(salida / "observaciones.parquet", index=False)
    with pytest.raises(mt.ErrorTasas, match="población"):
        mt.poblacion(salida)


def test_el_reporte_cuenta_las_tasas_que_entran_y_salen():
    clave = ["indicador", "territorio_id", "periodo"]
    antes = pd.DataFrame([["a", "t1", "2013"], ["a_tasa", "t1", "2013"]], columns=clave)
    ahora = pd.DataFrame([["a", "t1", "2013"], ["a_tasa", "t2", "2013"], ["a_tasa", "t3", "2013"]], columns=clave)
    assert mc.tasas_que_entran_y_salen(antes, ahora) == (2, 1)
    assert mc.tasas_que_entran_y_salen(None, ahora) == (0, 0)


def test_una_tasa_que_no_cambia_no_es_una_revision():
    clave = ["indicador", "territorio_id", "periodo"]
    antes = pd.DataFrame([["a_tasa", "t1", "2013", 0.1 + 0.2]], columns=[*clave, "valor"])
    assert mc.revisiones(antes, antes.assign(valor=0.3)).empty
