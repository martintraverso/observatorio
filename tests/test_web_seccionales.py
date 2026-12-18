"""F5.3c (#321, AC-C3): las seccionales policiales se exportan como los niveles del INE.

La salida del fixture no trae seccionales: se corre `mi_seccionales` sobre una copia (el `entorno` de F5.3a) y después
`pipeline/web.py`.
"""

import json
import shutil
from pathlib import Path

import geopandas as gpd
import pytest
import shapely
import web as w
from conftest import CON_PMTILES, MODO
from shapely.geometry import box
from test_ech_cargar import completar_departamentos
from test_mi_seccionales import correr

# Con datos completos la salida ya trae las seccionales del MI cuando estén capturadas (#365); copiarla entera y correr
# web.py otra vez sumaría minutos a datos.yml. La lógica se prueba con el fixture.
pytestmark = pytest.mark.skipif(MODO != "fixture", reason="corre con el fixture")

CODIGOS = {"0110", "0116", "0328", "1001", "1101", "1801"}


@pytest.fixture(scope="module")
def salida_web(salida, tmp_path_factory):
    """Una sola corrida por módulo (web.py tarda): la copia del Censo de F5.3a, las seccionales y web.py."""
    copia = tmp_path_factory.mktemp("web_seccionales") / "salida"

    def ignorar(carpeta, nombres):
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, copia, ignore=ignorar)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    completar_departamentos(copia)
    assert correr(copia) == 0
    # `completar_departamentos` copia la geometría de un departamento para llegar a 19: copias que se solapan no son una
    # cobertura y web.py no las puede simplificar. Cada departamento agregado pasa a ser un cuadradito propio.
    reales = set(gpd.read_parquet(salida / "territorios.parquet").query("nivel == 'departamento'").codigo)
    t = gpd.read_parquet(copia / "territorios.parquet")
    agregados = (t.nivel == "departamento") & ~t.codigo.isin(reales)
    t.loc[agregados, "geometry"] = [box(-50 + i * 0.1, -40, -49.95 + i * 0.1, -39.95) for i in range(agregados.sum())]
    t.to_parquet(copia / "territorios.parquet")
    # Las seccionales están «en preparación» (F5.8): solo la vista previa las muestra.
    assert w.main(["--salida", str(copia), "--incluir-en-preparacion", *([] if CON_PMTILES else ["--sin-pmtiles"])]) == 0
    return copia


def leer(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_ac_c3_niveles_json_con_version_geo(salida_web):
    cat = {n["id"]: n for n in leer(salida_web / "web" / "niveles.json")}
    s = cat["seccional_policial"]
    assert s["version_geo"] == "MI-2025" and s["dibujable"] and s["capa"] and s["minzoom"] is None
    assert {n["version_geo"] for i, n in cat.items() if i != "seccional_policial"} == {"INE-2023"}
    # Entre municipio y sección (D2)
    assert cat["municipio_mvd"]["orden"] < s["orden"] < cat["seccion"]["orden"]


def test_ac_c3_indice_y_fichas(salida_web):
    web = salida_web / "web"
    sec = [t for t in leer(web / "territorios_index.json") if t["nivel"] == "seccional_policial"]
    assert {t["codigo"] for t in sec} == CODIGOS
    for t in sec:
        assert t["id"] == f"MI-2025/seccional_policial/{t['codigo']}"
        assert t["nombre"].startswith("Seccional ") and t["nombre_busqueda"] == w.plegar(t["nombre"])
        assert t["padre_id"] == f"INE-2023/departamento/{t['depto']}"
        oeste, sur, este, norte = t["bbox"]
        assert -59 < oeste < este < -53 and -35.5 < sur < norte < -30
        f = leer(web / "fichas" / "seccional_policial" / f"{t['codigo']}.json")
        assert f["id"] == t["id"] and f["nivel"] == "seccional_policial" and f["version_geo"] == "MI-2025"


def test_ac_c3_geojson_y_descargas_como_geometria_del_mi(salida_web):
    gj = leer(salida_web / "web" / "seccional_policial.geojson")
    assert {f["properties"]["codigo"] for f in gj["features"]} == CODIGOS
    # Simplificada como cobertura: sin solapes ni huecos nuevos entre seccionales vecinas
    assert shapely.coverage_is_valid(shapely.from_geojson([json.dumps(f["geometry"]) for f in gj["features"]]))
    archivos = {a["nombre"]: a for a in leer(salida_web / "web" / "descargas.json")["archivos"]}
    for nombre in ("territorios_seccional_policial.parquet", "territorios_seccional_policial.geojson"):
        assert "Ministerio del Interior" in archivos[nombre]["descripcion"], nombre
        assert (salida_web / "descargas" / nombre).exists()
    assert "INE" not in archivos["territorios_seccional_policial.parquet"]["descripcion"]


@pytest.mark.skipif(not CON_PMTILES, reason="sin tippecanoe")
def test_ac_c3_capa_en_el_pmtiles_con_atribucion_del_mi(salida_web):
    from pmtiles.reader import MmapSource, Reader

    with open(salida_web / "web" / "territorios.pmtiles", "rb") as f:
        meta = Reader(MmapSource(f)).metadata()
    assert "seccional_policial" in {c["id"] for c in meta["vector_layers"]}
    assert "Seccionales: Ministerio del Interior" in meta["attribution"]


@pytest.mark.skipif(not CON_PMTILES, reason="sin tippecanoe")
def test_sin_seccionales_la_atribucion_es_solo_del_ine(web):
    """La atribución del MI va solo si la capa está: la salida de la sesión no tiene seccionales."""
    from pmtiles.reader import MmapSource, Reader

    with open(web / "territorios.pmtiles", "rb") as f:
        meta = Reader(MmapSource(f)).metadata()
    assert meta["attribution"] == w.ATRIBUCION and "seccional_policial" not in {c["id"] for c in meta["vector_layers"]}


def test_ac_c2_bordes_que_no_coinciden_se_limpian_antes_de_simplificar():
    """#313: en la capa del MI las vecinas se solapan o dejan un hueco fino; sin limpiarlas, web.py se caía."""
    geoms = [box(-56, -34, -55, -33), box(-55.0001, -34, -54, -33), box(-56, -35, -54, -34.0001)]
    t = gpd.GeoDataFrame({"nivel": "seccional_policial", "codigo": ["a", "b", "c"]}, geometry=geoms, crs=4326)
    assert not shapely.coverage_is_valid(geoms)
    g = w.simplificar(t).geometry.values
    assert shapely.coverage_is_valid(g) and not w.agujeros(g)
    assert all(abs(x.area - y.area) / y.area < 0.001 for x, y in zip(g, geoms))
    assert list(t.geometry) == geoms  # la geometría original no cambia
