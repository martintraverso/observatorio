"""F5.1 (#304): registro del MI (AC-C5, parte del registro), tabla de barrios y fixtures recortados."""

import csv
from pathlib import Path

import duckdb
import yaml

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "mi_delitos"


def _registro(nombre):
    return yaml.safe_load((RAIZ / "fuentes" / nombre).read_text(encoding="utf-8"))


def test_c5_registro_con_los_ids_ckan_de_los_dos_datasets():
    r = _registro("mi_delitos.yml")
    assert r["estado"] == "activa"  # F5.12 (#441)
    assert "package_show" in r["url_descarga"]  # las URL salen de la API, no se arman (AC-C5)
    assert r["ckan"]["delitos"]["dataset"] == "ministerio-del-interior-delitos_denunciados_en_el_uruguay"
    s = _registro("mi_seccionales.yml")  # la capa es su propia fuente (#320)
    assert s["ckan"]["seccionales"]["dataset"] == "tic-ministerio-del-interior-seccionales-policiales"
    recursos = {x["nombre"]: x for reg in (r, s) for d in reg["ckan"].values() for x in d["recursos"]}
    for nombre in ["Homicidios dolosos consumados", "Denuncias de otros delitos", "Seccionales Policiales",
                   "Metadatos de homicidios dolosos consumados", "Metadatos de denuncias de otros delitos"]:
        assert recursos[nombre]["id"] and recursos[nombre]["last_modified"] and recursos[nombre]["bytes"] > 0
    assert "DAG" in r["licencia"] and r["cita"]
    # AC-C21: cifras oficiales con su URL, para comparar (nunca se cargan)
    oficiales = r["cifras_oficiales"][0]
    assert oficiales["url"].startswith("https://www.gub.uy/ministerio-interior/")
    assert oficiales["valores"]["crim_homicidios"][2024] == 383


def test_poblacion_ine_son_dos_fuentes_una_por_planilla():
    # #308: estimaciones y proyecciones, cada una con su archivo_original (respuesta del mantenedor)
    for nombre in ("ine_poblacion_estimaciones_rev2025.yml", "ine_poblacion_proyecciones_rev2025.yml"):
        r = _registro(nombre)
        assert r["estado"] == "activa" and r["cargar"] is True  # F5.12 (#441)
        assert r["niveles_publicados"] == ["pais", "departamento"] and r["archivo_original"].endswith(".xlsx")


def test_tabla_de_barrios_exactas_y_la_confirmada_por_el_mantenedor():
    filas = list(csv.DictReader((RAIZ / "fuentes" / "mi_barrios_ine2023.csv").open(encoding="utf-8")))
    assert len(filas) == 62
    assert len({f["codigo_ine2023"] for f in filas}) == 62
    assert all(len(f["codigo_ine2023"]) == 7 and f["codigo_ine2023"] != "1000000" for f in filas)
    assert sum(f["coincidencia"] == "exacta" for f in filas) == 61
    # La única que no coincide exactamente la decidió el mantenedor en #304
    otras = [(f["barrio_mi"], f["codigo_ine2023"]) for f in filas if f["coincidencia"] != "exacta"]
    assert otras == [("VILLA GARCIA, MANGA RURAL", "1000061")]


def test_fixtures_traen_los_casos_borde():
    c = duckdb.connect()
    otros = f"read_csv('{FIX / 'otros-delitos-2.csv'}', delim=';', all_varchar=true)"
    homic = f"read_csv('{FIX / 'homicidios_dolosos_consumados.csv'}', all_varchar=true)"
    cuenta = lambda q: c.sql(q).fetchall()[0][0]  # noqa: E731
    assert (FIX / "otros-delitos-2.csv").read_bytes().startswith(b"\xef\xbb\xbfID_EVENTO;")  # BOM y separador
    assert (FIX / "homicidios_dolosos_consumados.csv").read_bytes().startswith(b'"ID_VICTIMA","FECHA"')
    assert cuenta(f"select count(distinct DELITO) from {otros}") == 5
    for anio in ("2025", "2026"):
        assert cuenta(f"select count(*) from {otros} where AÑO = '{anio}'") > 0
        assert cuenta(f"select count(*) from {homic} where AÑO = '{anio}'") > 0
    assert cuenta(f"select count(*) from {homic} where DEPARTAMENTO = 'CENTROS CARCELARIOS'") > 0
    for juris in ("PREFECTURA", "POLICÍA MARÍTIMA", "SIN CLASIFICAR"):
        assert cuenta(f"select count(*) from {otros} where JURISDICCION = '{juris}'") > 0
    assert cuenta(f"select count(*) from {otros} where DEPTO = 'PAYSANDU' and JURISDICCION = 'SECCIONAL 13'") > 0
    assert cuenta(f"select count(distinct BARRIO_MONTEVIDEO) from {otros} "
                  "where DEPTO = 'MONTEVIDEO' and BARRIO_MONTEVIDEO <> 'SIN CLASIFICAR'") >= 3
    assert cuenta(f"select count(*) from {otros} where BARRIO_MONTEVIDEO = 'SIN CLASIFICAR'") > 0
    assert cuenta(f"select count(*) from {otros} where TENTATIVA = 'SI'") > 0
    kml = (FIX / "seccionalespoliciales-kml.kml").read_text(encoding="utf-8")
    assert kml.count("<Placemark") == 6 and "TACUEREMBO" in kml
