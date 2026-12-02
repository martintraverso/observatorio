"""F5.4 (#308): población anual por departamento del INE, revisión 2025 (AC-C14, insumo de las tasas)."""

import datetime as dt
import shutil
from pathlib import Path

import ine_poblacion as ip
import pandas as pd
import pytest
from test_ech_cargar import completar_departamentos

from comun.registro import RAIZ, cargar_fuentes

FIX = RAIZ / "tests" / "fixtures" / "ine_poblacion"
EST = FIX / "ine_poblacion_A12_departamentos_rev2025.xlsx"
PROY = FIX / "ine_poblacion_B12_departamentos_rev2025.xlsx"
HOY = dt.date(2026, 12, 2)


@pytest.fixture
def entorno(salida, tmp_path):
    copia = tmp_path / "salida"

    def ignorar(carpeta, nombres):  # solo tablas y carpetas de fuentes (nada de web ni descargas)
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, copia, ignore=ignorar)
    # Con datos completos la salida ya trae estas fuentes cargadas: cada test parte sin ellas
    hist = copia / "capturas_historial.parquet"
    if hist.exists():
        h = pd.read_parquet(hist)
        h[~h.fuente_id.isin(ip.INDICADORES)].to_parquet(hist, index=False)
    for fid in ip.INDICADORES:
        shutil.rmtree(copia / "fuentes" / fid, ignore_errors=True)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    completar_departamentos(copia)  # el fixture del Censo trae 4 departamentos; el INE publica los 19
    return copia


def obs_de(salida, fuente_id):
    return pd.read_parquet(salida / "fuentes" / fuente_id / "observaciones.parquet")


def test_estimaciones_pais_y_19_departamentos_1996_2023(entorno):
    r = ip.cargar(EST, entorno, cargar_fuentes(RAIZ / "fuentes"), hoy=HOY)
    assert r["resultado"] == "nuevo" and r["fuente"] == "ine_poblacion_estimaciones_rev2025"
    o = obs_de(entorno, "ine_poblacion_estimaciones_rev2025")
    assert set(o.indicador) == {"pob_estimada_30jun"}
    assert o.territorio_id.nunique() == 20 and "INE-2023/pais/UY" in set(o.territorio_id)
    assert sorted(o.periodo.unique()) == [str(a) for a in range(1996, 2024)]
    assert set(o.tipo_periodo) == {"anio"} and not o.es_estimado.any()
    pais = o[o.territorio_id == "INE-2023/pais/UY"].set_index("periodo").valor
    assert round(pais["2023"]) == 3_496_400 and pais["2023"] != round(pais["2023"])  # como se publica, con decimales
    # Paysandú escribe «2023*» (cifras revisadas): igual entra 2023
    assert "2023" in set(o[o.territorio_id == "INE-2023/departamento/11"].periodo)
    ind = pd.read_parquet(entorno / "fuentes" / "ine_poblacion_estimaciones_rev2025" / "indicadores.parquet")
    assert ind.iloc[0].unidad == "personas" and not ind.iloc[0].es_derivado
    assert "Estimaciones intercensales" in (entorno / "reporte_validacion.md").read_text(encoding="utf-8")


def test_los_departamentos_suman_el_pais_cada_anio(entorno):
    ip.cargar(EST, entorno, cargar_fuentes(RAIZ / "fuentes"), hoy=HOY)
    o = obs_de(entorno, "ine_poblacion_estimaciones_rev2025")
    deptos = o[o.territorio_id != "INE-2023/pais/UY"].groupby("periodo").valor.sum()
    pais = o[o.territorio_id == "INE-2023/pais/UY"].set_index("periodo").valor
    assert ((deptos - pais).abs() <= 1).all()


def test_proyecciones_solo_hasta_el_anio_en_curso(entorno):
    fuentes = cargar_fuentes(RAIZ / "fuentes")
    r = ip.cargar(PROY, entorno, fuentes, hoy=HOY)
    o = obs_de(entorno, "ine_poblacion_proyecciones_rev2025")
    assert set(o.indicador) == {"pob_proyectada_30jun"}
    assert sorted(o.periodo.unique()) == ["2024", "2025", "2026"] and r["resultado"] == "nuevo"
    # El mismo archivo, sin año nuevo: sin cambios
    assert ip.cargar(PROY, entorno, fuentes, hoy=HOY)["resultado"] == "sin cambios"
    # Al llegar 2027 entra solo, aunque la planilla no cambió
    r = ip.cargar(PROY, entorno, fuentes, hoy=dt.date(2027, 1, 1))
    assert r["resultado"] == "reprocesado"
    assert obs_de(entorno, "ine_poblacion_proyecciones_rev2025").periodo.max() == "2027"


def test_un_departamento_que_no_suma_el_pais_frena_la_carga():
    datos = {"INE-2023/pais/UY": {2020: 100.0}, "INE-2023/departamento/01": {2020: 60.0},
             "INE-2023/departamento/02": {2020: 38.0}}
    errores, _ = ip.controles(datos, "pob_estimada_30jun")
    assert errores and "2020" in errores[0]


def test_2023_lejos_del_censo_es_advertencia():
    datos = {"INE-2023/pais/UY": {2023: 3_300_000.0}, "INE-2023/departamento/01": {2023: 3_300_000.0}}
    errores, advertencias = ip.controles(datos, "pob_estimada_30jun")
    assert not errores and "Censo 2023" in advertencias[0]


def test_una_planilla_que_no_es_del_registro_no_se_carga(entorno, tmp_path):
    otra = tmp_path / "otra.xlsx"
    otra.write_bytes(EST.read_bytes())
    with pytest.raises(ip.ErrorPoblacion, match="archivo_original"):
        ip.cargar(otra, entorno, cargar_fuentes(RAIZ / "fuentes"), hoy=HOY)


def test_fuera_del_mapa(entorno):
    import yaml
    r = yaml.safe_load((RAIZ / "fuentes" / "mapa" / "indicadores.yml").read_text(encoding="utf-8"))
    assert {"pob_estimada_30jun", "pob_proyectada_30jun"} <= set(r["fuera_del_mapa"])  # D9


def test_un_control_que_falla_frena_cargar_y_queda_en_el_historial(entorno, monkeypatch):
    monkeypatch.setattr(ip, "controles", lambda datos, codigo: (["2020: no suma"], []))
    with pytest.raises(ip.ErrorPoblacion, match="no suma"):
        ip.cargar(EST, entorno, cargar_fuentes(RAIZ / "fuentes"), hoy=HOY)
    assert not (entorno / "fuentes" / "ine_poblacion_estimaciones_rev2025" / "observaciones.parquet").exists()
    h = pd.read_parquet(entorno / "capturas_historial.parquet")
    assert h[h.fuente_id == "ine_poblacion_estimaciones_rev2025"].resultado.tolist() == ["error"]


def test_una_hoja_con_otra_estructura_no_se_lee():
    # La planilla de proyecciones no dice «población estimada»: leerla como estimaciones falla por el título
    with pytest.raises(ip.ErrorPoblacion, match="título inesperado"):
        ip.leer_planilla(PROY.read_bytes(), "estimada")
