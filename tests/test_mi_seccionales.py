"""F5.3a (#320): seccionales policiales como territorios y sus correspondencias (AC-C1, AC-C2, AC-C4, AC-C4b)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import mi_seccionales as ms
import pandas as pd
import pytest
import yaml
from shapely.geometry import box
from test_ech_cargar import completar_departamentos

from comun.registro import RAIZ

FIX = RAIZ / "tests" / "fixtures" / "mi_delitos"
KML = FIX / "seccionalespoliciales-kml.kml"
ESPERADO = FIX / "esperado_seccionales.yml"


@pytest.fixture
def entorno(salida, tmp_path):
    """Copia de la salida del Censo (solo tablas y carpetas de fuentes), con los 19 departamentos."""
    copia = tmp_path / "salida"

    def ignorar(carpeta, nombres):
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, copia, ignore=ignorar)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    completar_departamentos(copia)
    return copia


def correr(entorno, *extra):
    return ms.main([str(KML), "--salida", str(entorno), "--esperado", str(ESPERADO), *extra])


# AC-C1
def test_territorios_id_nombre_y_padre():
    t, advertencias = ms.construir_territorios(ms.leer_kml(KML))
    assert len(t) == 6 and t.id.is_unique and set(t.version_geo) == {"MI-2025"}
    fila = t.set_index("codigo").loc
    assert fila["1801"].id == "MI-2025/seccional_policial/1801"
    assert fila["1801"].padre_id == "INE-2023/departamento/18"  # «TACUEREMBO» es Tacuarembó
    assert fila["1801"].nombre == "Seccional 1 — CIUDAD DE TACUAREMBÓ"
    assert fila["1101"].nombre == "Seccional 1"  # sin NOMBRE_1
    assert fila["0328"].padre_id == "INE-2023/departamento/03"
    assert not t.geometry.has_z.any() and t.geometry.is_valid.all()
    assert advertencias == []


def test_codigo_de_departamento_distinto_es_advertencia():
    kml = ms.leer_kml(KML)
    kml.loc[kml.CODIGOSECC == "0110", "CODIGODPTO"] = "02"
    _, advertencias = ms.construir_territorios(kml)
    assert len(advertencias) == 1 and "0110" in advertencias[0] and "CODIGODPTO 02" in advertencias[0]


def test_departamento_desconocido_frena():
    kml = ms.leer_kml(KML)
    kml.loc[0, "DEPARTAMEN"] = "ATLANTIDA"
    with pytest.raises(ms.ErrorSeccionales, match="ATLANTIDA"):
        ms.construir_territorios(kml)


# AC-C4: pesos con geometrías sintéticas (el fixture del Censo y el de seccionales casi no se superponen)
def cuadrados():
    secc = gpd.GeoDataFrame({"id": ["MI-2025/seccional_policial/0101", "MI-2025/seccional_policial/0102"]},
                            geometry=[box(-56.2, -34.9, -56.1, -34.8), box(-56.1, -34.9, -56.0, -34.8)], crs=4326)
    ine = gpd.GeoDataFrame({
        "id": ["INE-2023/segmento/A", "INE-2023/segmento/B", "INE-2023/segmento/C", "INE-2023/departamento/01"],
        "nivel": ["segmento", "segmento", "segmento", "departamento"],
    }, geometry=[box(-56.15, -34.9, -56.05, -34.85),   # mitad en cada una
                 box(-56.19, -34.89, -56.11, -34.81),  # entera en la primera
                 box(-56.05, -34.85, -55.95, -34.80),  # mitad fuera de la capa (costa)
                 box(-57, -35, -55, -34)], crs=4326)
    return secc, ine


def test_pesos_son_la_parte_del_area_del_segmento():
    secc, ine = cuadrados()
    c = ms.construir_correspondencias(secc, ine)
    assert set(c.tipo) == {"interseca"} and set(c.metodo) == {"interseccion_area"}
    assert "INE-2023/departamento/01" not in set(c.origen_id)  # solo segmento, sección y barrio
    p = c.set_index(["origen_id", "destino_id"]).peso
    assert p["INE-2023/segmento/A", "MI-2025/seccional_policial/0101"] == pytest.approx(0.5, abs=0.01)
    assert p["INE-2023/segmento/A", "MI-2025/seccional_policial/0102"] == pytest.approx(0.5, abs=0.01)
    assert p["INE-2023/segmento/B", "MI-2025/seccional_policial/0101"] == pytest.approx(1)
    assert c[c.origen_id == "INE-2023/segmento/B"].shape[0] == 1  # el borde que toca no cuenta
    suma = c.groupby("origen_id").peso.sum()
    assert suma["INE-2023/segmento/A"] == pytest.approx(1, abs=0.01)
    assert suma["INE-2023/segmento/C"] == pytest.approx(0.5, abs=0.01)  # costa: no suma 1


def test_segmento_que_no_suma_1_es_advertencia():
    secc, ine = cuadrados()
    secc["padre_id"], secc["area_km2"] = "INE-2023/departamento/01", 1.0
    c = ms.construir_correspondencias(secc, ine)
    advertencias = []
    ms.validar(secc, c, ine, {"seccionales": 2, "area_km2": 2, "tolerancia_area": 0.02}, advertencias)
    assert any("1 segmentos con pesos que no suman 1" in a and "segmento/C" in a for a in advertencias)


def test_seccional_fuera_de_su_departamento_es_advertencia():
    secc, ine = cuadrados()
    secc["padre_id"], secc["area_km2"] = "INE-2023/departamento/01", 1.0
    ine.loc[ine.nivel == "departamento", "geometry"] = box(-56.2, -34.9, -56.1, -34.8)  # solo la 0101
    advertencias = []
    ms.validar(secc, ms.construir_correspondencias(secc, ine), ine,
               {"seccionales": 2, "area_km2": 2, "tolerancia_area": 0.02}, advertencias)
    assert [a for a in advertencias if "dentro de" in a] == [
        "MI-2025/seccional_policial/0102: 0.0% de su área dentro de INE-2023/departamento/01"]


# AC-C2 y la corrida sobre la salida del Censo
def test_corrida_agrega_seccionales_y_correspondencias(entorno):
    antes = gpd.read_parquet(entorno / "territorios.parquet")
    corr_antes = pd.read_parquet(entorno / "correspondencias.parquet")
    assert correr(entorno) == 0
    t = gpd.read_parquet(entorno / "territorios.parquet")
    s = t[t.nivel == "seccional_policial"]
    assert len(s) == 6 and len(t) == len(antes) + 6
    assert t[t.version_geo == "INE-2023"].id.tolist() == antes.id.tolist()  # el Censo, intacto
    assert s.area_km2.sum() == pytest.approx(150.5, rel=0.02)
    c = pd.read_parquet(entorno / "correspondencias.parquet")
    nuevas = c[c.destino_id.str.startswith("MI-2025/")]
    assert len(c) == len(corr_antes) + len(nuevas)
    # Las dos de Montevideo cruzan barrios del fixture
    assert nuevas.origen_id.str.contains("/barrio_mvd/").any() and set(nuevas.tipo) == {"interseca"}
    reporte = (entorno / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "## Seccionales policiales (MI)" in reporte and "| 6 seccionales | OK |" in reporte
    # La captura del KML queda registrada (la fuente no tiene observaciones)
    cap = pd.read_parquet(entorno / "capturas.parquet")
    assert (cap.fuente_id == "mi_seccionales").sum() == 1


def test_area_fuera_de_tolerancia_frena(entorno, tmp_path):
    malo = tmp_path / "esperado.yml"
    malo.write_text(yaml.safe_dump({"seccionales": 6, "area_km2": 300, "tolerancia_area": 0.02}), encoding="utf-8")
    antes = (entorno / "territorios.parquet").read_bytes()
    assert ms.main([str(KML), "--salida", str(entorno), "--esperado", str(malo)]) == 1
    assert (entorno / "territorios.parquet").read_bytes() == antes  # nada escrito


# AC-C4b
def test_sin_cambios_y_vuelve_si_el_censo_reescribe_la_geografia(entorno, capsys):
    assert correr(entorno) == 0
    capsys.readouterr()
    assert correr(entorno) == 0
    assert json.loads(capsys.readouterr().out)["resultado"] == "sin cambios"
    # El Censo reescribe territorios y correspondencias solo con lo suyo
    t = gpd.read_parquet(entorno / "territorios.parquet")
    t[t.version_geo == "INE-2023"].to_parquet(entorno / "territorios.parquet")
    c = pd.read_parquet(entorno / "correspondencias.parquet")
    c[~c.destino_id.str.startswith("MI-2025/")].to_parquet(entorno / "correspondencias.parquet")
    assert correr(entorno) == 0
    assert json.loads(capsys.readouterr().out)["resultado"] == "reprocesado"
    assert (gpd.read_parquet(entorno / "territorios.parquet").nivel == "seccional_policial").sum() == 6


def test_correr_pasa_el_censo_y_despues_las_seccionales(tmp_path):
    """AC-C4b con correr.py: el Censo reprocesado y en la misma corrida las seccionales. Registro de prueba con las dos
    fuentes cargadas (en el real, mi_seccionales todavía no tiene `cargar: true`, respuesta del mantenedor en #320)."""
    fuentes = tmp_path / "fuentes"
    fuentes.mkdir()
    for f in ("ine_unidades_geoestadisticas_2023.yml", "mi_seccionales.yml"):
        r = yaml.safe_load((RAIZ / "fuentes" / f).read_text(encoding="utf-8"))
        if r["id"] == "mi_seccionales":
            r["cargar"] = True
        (fuentes / f).write_text(yaml.safe_dump(r, allow_unicode=True), encoding="utf-8")
    crudo = tmp_path / "crudo"
    crudo.mkdir()
    shutil.copy(RAIZ / "tests" / "fixtures" / "ine_2023_mini.zip", crudo / "Unidades_Geoestadisticas_Censo_2023.zip")
    shutil.copy(KML, crudo / KML.name)
    salida = tmp_path / "salida"
    censo = f"--esperado {RAIZ / 'tests' / 'fixtures' / 'esperado.yml'} --fuentes {fuentes}"

    def corrida(*extra_censo):
        cmd = [sys.executable, str(RAIZ / "pipeline" / "correr.py"), "--crudo", str(crudo), "--salida", str(salida),
               "--fuentes", str(fuentes), "--sin-pmtiles",
               "--argumentos", f"ine_unidades_geoestadisticas_2023={censo} {' '.join(extra_censo)}",
               "--argumentos", f"mi_seccionales=--esperado {ESPERADO} --fuentes {fuentes}"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        resumen = json.loads(r.stdout.strip().splitlines()[-1])
        assert (gpd.read_parquet(salida / "territorios.parquet").nivel == "seccional_policial").sum() == 6, r.stderr
        return {k: v["resultado"] for k, v in resumen["fuentes"].items()}

    # Primero el Censo, después las seccionales (las fuentes con version_geo van primero, por id)
    assert list(corrida().items()) == [("ine_unidades_geoestadisticas_2023", "nuevo"), ("mi_seccionales", "nuevo")]
    # El Censo se reprocesa y reescribe la geografía: las seccionales se vuelven a agregar en la misma corrida
    assert corrida("--forzar") == {"ine_unidades_geoestadisticas_2023": "reprocesado", "mi_seccionales": "reprocesado"}
    # Nada cambió: las dos sin cambios
    assert set(corrida().values()) == {"sin cambios"}


def test_registro_sin_cargar_por_ahora():
    r = yaml.safe_load((RAIZ / "fuentes" / "mi_seccionales.yml").read_text(encoding="utf-8"))
    assert r["estado"] == "en preparación" and not r.get("cargar") and r["version_geo"] == "MI-2025"
    assert r["script"] == "pipeline/mi_seccionales.py" and "package_show" in r["url_descarga"]
    assert yaml.safe_load(ms.ESPERADO_COMPLETO.read_text(encoding="utf-8"))["seccionales"] == 280
