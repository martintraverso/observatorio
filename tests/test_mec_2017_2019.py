"""F4.9c (#451) y F4.9d1 (#458): mapeo de los cuadros 2017–2019 del MEC a los conceptos de 2020+ (AC-E36, AC-E37),
en las mismas claves del registro que 2020+ (`mapeo`, `sin_cargar`, `tipos`, `anios`).

Los fixtures `tests/fixtures/mec_anuario/2017.xlsx` y `2019.xlsx` son unos pocos cuadros del .xlsm de cada .rar
(`scripts/fixtures_mec.py --previos`): mapeados (iguales o con otros rótulos) y no mapeados con cada motivo.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import mec_anuario as mec
import pytest
import yaml

from comun.xlsx import nombres_de_hojas

RAIZ = Path(__file__).resolve().parents[1]
REG = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))
MANUAL = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
FIX = RAIZ / "tests" / "fixtures" / "mec_anuario"
XLSX = {a: (FIX / f"{a}.xlsx").read_bytes() for a in (2017, 2019)}
PREVIOS = (2017, 2018, 2019)
CRUDO_MEC = RAIZ / "datos" / "crudo" / "mec_anuario"

_spec = importlib.util.spec_from_file_location("inventario_mec", RAIZ / "scripts" / "inventario_mec.py")
inv = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("inventario_mec", inv)
_spec.loader.exec_module(inv)


def codigos(xlsx: bytes) -> list[str]:
    return [h.strip() for h in nombres_de_hojas(xlsx) if inv.CODIGO_HOJA.match(h)]


def tratamiento(cod: str, anio: int) -> str | None:
    """«mapeo», el motivo de `sin_cargar` / `cuadros_solo_2017_2019`, o None si el registro no lo trata."""
    e = REG["cuadros"].get(cod)
    if e is None:
        return ((REG["cuadros_solo_2017_2019"].get(cod) or {}).get("sin_cargar") or {}).get(anio)
    if (e.get("mapeo") or {}).get(anio):
        return "mapeo"
    return (e.get("sin_cargar") or {}).get(anio)


def mapeo_previo(e: dict) -> dict:
    return {a: m for a, m in (e.get("mapeo") or {}).items() if a in PREVIOS and m}


def ids_referencia(e: dict) -> list[str]:
    return [x["id"] for x in e["mapeo"][inv.referencia(e)]]


# ---------------------------------------------------------------- AC-E36: mapeado o con motivo


def test_ac_e36_cada_cuadro_de_los_fixtures_esta_mapeado_o_tiene_motivo():
    for anio, xlsx in XLSX.items():
        assert {c: tratamiento(c, anio) for c in codigos(xlsx) if not tratamiento(c, anio)} == {}, anio
    assert tratamiento("II-1.1.1", 2017).startswith("cambia respecto de 2020: ")
    assert tratamiento("II-3.2.2", 2017).startswith("otro cuadro con el mismo código: «ESTUDIANTES MATRICULADOS EN EL CETP")
    assert tratamiento("II-6.1.1", 2017).startswith("el pie nombra otro año, puede traer datos de ese año (D4)")
    # «se reporta 2016 como último año válido»: las columnas privadas de 2017 son las de 2016 (revisión de #457)
    assert "último año válido" in tratamiento("II-2.2.8", 2017)
    # II-7.1.1: en 2020 el TOTAL incluye a la UdelaR sin sexo (renombre a mano); en 2017 la UdelaR solo está en el pie,
    # con el censo 2012, y TOTAL = V + M sin ella: no se mapea (revisión de #457)
    assert "Censo de estudiantes de grado 2012" in tratamiento("II-7.1.1", 2017)
    assert tratamiento("II-7.2.2", 2017).startswith("B «TOTAL» tiene un renombre a mano de 2020 que no se comprobó")
    assert tratamiento("II-2.2.7", 2019) == "el título dice 2018 (AC-E10: debe ser el año del archivo)"


def test_ac_e36_ningun_cuadro_anio_esta_mapeado_y_con_motivo_a_la_vez():
    for cod, e in REG["cuadros"].items():
        assert not set(mapeo_previo(e)) & set(e.get("sin_cargar") or {}), cod
        assert all(a in e["anios"] and a in e["tipos"] for a in set(mapeo_previo(e)) | set(e.get("sin_cargar") or {})), cod
    for cod, e in REG["cuadros_solo_2017_2019"].items():  # códigos que no siguen desde 2020
        assert cod not in REG["cuadros"] and e["sin_cargar"] and set(e["sin_cargar"]) <= set(PREVIOS), cod


def test_ac_e36_el_registro_cubre_lo_que_dijo_el_spike():
    """45, 45 y 51 cuadros mapeados, 36 en los tres (el spike: 54, 55 y 69, 51). La diferencia: pies que nombran otro año
    (D4), renombres a mano de 2020 que no se comprobaron para ese año, y (#458, mantenedor) los cuadros-año que no pasan
    AC-E17, AC-E19 o AC-E21 (o, II-4.2.3 de 2019, AC-V61) con los datos reales (`cuadros_sin_cargar`), que quedan para revisar a mano."""
    mapeados = {a: {c for c, e in REG["cuadros"].items() if a in mapeo_previo(e)} for a in PREVIOS}
    assert {a: len(m) for a, m in mapeados.items()} == {2017: 45, 2018: 45, 2019: 51}
    assert len(mapeados[2017] & mapeados[2018] & mapeados[2019]) == 36
    assert REG["cuadros"]["II-3.2.3"]["sin_cargar"][2017].startswith("no pasa AC-E17")


@pytest.mark.skipif(not (CRUDO_MEC / "2017.rar").exists(), reason="sin los .rar completos en datos/crudo/mec_anuario")
def test_ac_e36_todos_los_codigos_de_los_rar_completos_estan_tratados():
    from mec_anuario_captura import extraer_xlsm

    for anio in PREVIOS:
        xlsx = extraer_xlsm((CRUDO_MEC / f"{anio}.rar").read_bytes(), anio)
        assert [c for c in codigos(xlsx) if not tratamiento(c, anio)] == [], anio


# ---------------------------------------------------------------- AC-E37: mismos conceptos, el parser los lee


def mapeados_en_fixtures():
    return [(a, c) for a, x in XLSX.items() for c in codigos(x) if tratamiento(c, a) == "mapeo"]


@pytest.mark.parametrize("anio,cod", mapeados_en_fixtures())
def test_ac_e37_el_cuadro_mapeado_da_los_conceptos_de_2020_y_se_lee(anio, cod):
    e = REG["cuadros"][cod]
    ref = inv.referencia(e)
    m = e["mapeo"][anio]
    assert [x["id"] for x in m] == ids_referencia(e)  # mismos conceptos, columna por columna
    c = mec.parsear_cuadro(XLSX[anio], cod, anio, m, e["tipos"][ref], (), e.get("secciones_por_institucion"),
                           e.get("solo_filas") or (), e.get("filas_de_establecimiento"), e.get("rotulos_de_fila"),
                           e.get("grupos_por_fila") or (), bool(e.get("solo_enteros")), None)
    cargables = {x["id"] for x in m if not x.get("omitir")}
    assert not c.datos.empty  # en los cuadros B y C el indicador lleva `__<categoría>` (como en 2020+)
    assert [i for i in set(c.datos.indicador) if not any(i == k or i.startswith(k + "__") for k in cargables)] == []
    assert [k for k in cargables if not any(i == k or i.startswith(k + "__") for i in set(c.datos.indicador))] == []
    assert set(c.datos.periodo.astype(str)) == {str(anio)}


@pytest.mark.parametrize("anio,cod", [(a, c) for a, x in XLSX.items() for c in codigos(x)])
def test_ac_e37_el_registro_sale_del_inventario(anio, cod):
    """El mapeo (o el motivo) del registro es el que calcula `mapear_previo` sobre el cuadro de los fixtures."""
    e = REG["cuadros"][cod]
    c = inv.cuadro(XLSX[anio], next(h for h in nombres_de_hojas(XLSX[anio]) if h.strip() == cod))
    if (tipo := (MANUAL.get("tipos_a_mano") or {}).get(cod)) and c.get("tipo"):
        c["tipo"] = tipo
    m, motivo = inv.mapear_previo(cod, c, e, anio, MANUAL)
    assert (m, motivo) == ((e.get("mapeo") or {}).get(anio) or None, (e.get("sin_cargar") or {}).get(anio))


def test_ac_e37_un_cuadro_que_cambia_no_tiene_mapeo():
    e = REG["cuadros"]["II-1.1.1"]
    assert 2017 not in mapeo_previo(e)


def test_un_renombre_a_mano_solo_se_copia_si_es_el_del_sexo_m_f():
    """Los renombres a mano de 2020 se decidieron con sus datos: en 2017–2019 solo se copia el del rótulo M/F (II-6.3.2)."""
    copiados = {x["comprobado"].split(":", 1)[1] for e in REG["cuadros"].values() for m in mapeo_previo(e).values()
                for x in m if str(x.get("comprobado", "")).startswith("como en")}
    assert copiados and all("rotula el sexo" in c for c in copiados)


def test_ac_e37_los_rotulos_equivalentes_quedan_explicitos():
    """Consejos de ANEP (CES → DGES) y sexo: la ruta de 2017 y la de 2020 a la que equivale, en el registro."""
    m = REG["cuadros"]["II-3.1.2"]["mapeo"][2017]
    assert any("CES" in x["ruta"] and "DGES" in x["ruta_2020"] for x in m)
    assert REG["equivalencias_2017_2019"]["consejos"] == {"ceip": "dgeip", "ces": "dges", "cetp": "dgetp"}
    assert REG["equivalencias_2017_2019"]["palabras"] == {"alumnos": "estudiantes"}


# ---------------------------------------------------------------- «M»: el sexo, como en 2020+


def test_m_junto_a_v_es_mujer_y_junto_a_f_es_varon():
    assert inv.normalizar(["TOTAL/SEXO/V", "TOTAL/SEXO/M"]) == inv.normalizar(["TOTAL/SEXO/VARÓN", "TOTAL/SEXO/MUJER"])
    assert inv.normalizar(["SEXO/M", "SEXO/F"]) == inv.normalizar(["SEXO/Varón", "SEXO/Mujer"])


def test_m_de_2017_va_al_concepto_mujer_de_2020():
    """II-2.2.1 rotula «V/M» en 2017 y en 2020: «M» es mujer en los dos, y va al mismo id."""
    e = REG["cuadros"]["II-2.2.1"]
    m, ref = e["mapeo"][2017], e["mapeo"][2020]
    sexo = inv.normalizar([x["ruta"] for x in ref])
    con_m = [k for k, x in enumerate(m) if x["ruta"].endswith("/M")]
    assert con_m and all(sexo[k].endswith("/mujeres") and m[k]["id"] == ref[k]["id"] for k in con_m)


def test_m_de_ii_6_3_2_rotulado_m_f_va_a_varon_como_en_2020():
    m = REG["cuadros"]["II-6.3.2"]["mapeo"][2017]
    con_m = [x for x in m if x["ruta"].endswith("/SEXO/M")]
    assert con_m and all(x["id"].endswith("_sexo_v") for x in con_m)


# ---------------------------------------------------------------- AC-E39: la matrícula del país contra la serie nacional
def test_ac_e39_una_diferencia_con_la_serie_es_advertencia_y_un_anio_sin_par_no_cuenta():
    import pandas as pd
    from mec_anuario_controles import PAIS, control_serie

    manual = {"control_serie": [{"cuadro": "edu_ii_x_total", "serie": "edu_serie_x"}]}
    obs = pd.DataFrame([("edu_ii_x_total", PAIS, "2017", 10.0), ("edu_serie_x", PAIS, "2017", 12.0),
                        ("edu_ii_x_total", PAIS, "2018", 11.0), ("edu_serie_x", PAIS, "2018", 11.0),
                        ("edu_ii_x_total", PAIS, "2019", 9.0),
                        ("edu_ii_x_total", "INE-2023/departamento/01", "2018", 5.0)],
                       columns=["indicador", "territorio_id", "periodo", "valor"])
    assert control_serie(obs, manual) == [
        "AC-E39 2017 `edu_ii_x_total`: 10 en el cuadro, 12 en la serie nacional (`edu_serie_x`)"]


def test_ac_e39_los_pares_son_indicadores_del_registro_y_de_la_serie():
    """Cada par de `control_serie` nombra un indicador mapeado de un cuadro y una fila de la serie nacional. Que
    coincidan en 2020–2024 se comprobó con los datos publicados (#458) y lo vuelve a mirar el reporte en cada carga."""
    pares = MANUAL["control_serie"]
    ids = {x["id"] for e in REG["cuadros"].values() for m in (e.get("mapeo") or {}).values() if m for x in m if "id" in x}
    assert len(pares) == 14
    for par in pares:
        assert par["serie"].startswith("edu_serie_total_"), par
        assert par["cuadro"] in ids or par["cuadro"].split("__")[0] in ids, par


def test_ac_e24_un_cuadro_solo_de_2017_2019_no_es_faltante(monkeypatch):
    from mec_anuario_cargar import faltantes

    fuente = {"cuadros": {}, "cuadros_solo_2017_2019": {"II-8.1.8": {"sin_cargar": {2017: "solo 2017–2018"}}}}
    monkeypatch.setattr(mec, "nombres_de_hojas", lambda xlsx: ["II-8.1.8", "II-8.1.9"])
    assert faltantes(fuente, {2017: b""}) == ["II-8.1.9 2017: está en el anuario y no en el registro"]


def test_ac_e38_los_conteos_con_ruido_de_punto_flotante_son_enteros():
    assert mec.numero(1993.0000000000002) == 1993 and isinstance(mec.numero(1993.0000000000002), int)
    assert mec.numero(75.99999999999999) == 76 and isinstance(mec.numero(75.99999999999999), int)
    for v in (12.3, 0.5000000000001, 36.214):
        assert mec.numero(v) == v and isinstance(mec.numero(v), float)
    assert mec.numero(float("inf")) == float("inf")


@pytest.mark.parametrize("anio,cod", [(a, c) for a, x in XLSX.items() for c in codigos(x)
                                      if (REG["cuadros"][c].get("mapeo") or {}).get(a)][:3])
def test_ac_e38_un_cuadro_anio_en_cuadros_sin_cargar_no_se_mapea_y_lleva_su_motivo(anio, cod):
    """La decisión del mantenedor en #458 (1a): un cuadro-año que no pasa los controles no se mapea, aunque el
    generador lo mapearía; los demás cuadros de ese año no cambian."""
    def leer(x):
        return inv.cuadro(XLSX[anio], next(h for h in nombres_de_hojas(XLSX[anio]) if h.strip() == x))
    motivo = "no pasa AC-E17 en ese año: se revisa a mano (mantenedor, #458)"
    manual = {**MANUAL, "cuadros_sin_cargar": {**MANUAL["cuadros_sin_cargar"], cod: {anio: motivo}}}
    assert inv.mapear_previo(cod, leer(cod), REG["cuadros"][cod], anio, manual) == (None, motivo)
    otro = next(x for x in codigos(XLSX[anio]) if x != cod and (REG["cuadros"][x].get("mapeo") or {}).get(anio))
    assert inv.mapear_previo(otro, leer(otro), REG["cuadros"][otro], anio, manual)[0] == REG["cuadros"][otro]["mapeo"][anio]
