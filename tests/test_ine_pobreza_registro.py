"""F6.2 (#432): registro de la fuente de pobreza del INE (AC-PB1, D-PB.2, D-PB.4)."""

import importlib.util
import re

from comun.registro import RAIZ, cargar_fuentes

_spec = importlib.util.spec_from_file_location("recortar_pobreza", RAIZ / "scripts" / "recortar_fixtures_ine_pobreza.py")
recortar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recortar)

FIX = RAIZ / "tests" / "fixtures" / "ine_pobreza"
F = cargar_fuentes(RAIZ / "fuentes")["ine_ech_pobreza"]
SHA = re.compile(r"^[0-9a-f]{64}$")


def test_en_preparacion_y_se_carga():
    """F6.3b2 (#479): el pipeline la carga, pero la app no la muestra hasta F6.8 (AC-PB30)."""
    assert F["estado"] == "en preparación" and F["cargar"] is True
    assert F["script"] == "pipeline/ine_pobreza_cargar.py" and F["carpeta_original"] == "ine_pobreza"


def test_solo_los_informes_2024_y_2025_con_su_archivo_y_sha256():
    """D-PB.2: los informes 2016–2023 (LP 2006) no se capturan."""
    assert set(F["informes"]) == {2024, 2025}
    for anio, inf in F["informes"].items():
        assert inf["pagina"].startswith("https://www.gub.uy/instituto-nacional-estadistica/"), anio
        assert inf["url"].startswith("https://www5.ine.gub.uy/documents/"), anio
        assert f"/Pobreza/{anio}/" in inf["url"] and inf["formato"] == "html"
        assert SHA.match(inf["sha256"]) and re.fullmatch(r"\d\d/\d\d/\d{4}", inf["publicado"])
        assert "2017" in inf["metodo"]


def test_la_serie_arranca_en_2015_y_2024_sale_de_los_dos_informes():
    anios = F["informes"]
    assert anios[2024]["anios"] == list(range(2015, 2025))
    assert anios[2025]["anios"] == [2024, 2025]


def test_la_planilla_de_lineas():
    lin = F["lineas"]
    assert lin["url"].endswith("CBA_LP_LI%20M2017.xls") and lin["formato"] == "xls"
    assert SHA.match(lin["sha256"]) and lin["desde"] == "2016-01"


def test_cada_encabezado_de_region_de_los_fixtures_tiene_territorio():
    """AC-PB5: los nombres de región de 2024 y 2025 difieren; los dos quedan en el registro. Se miran los encabezados
    (las dos primeras filas) y la primera celda de cada fila, donde los cuadros con margen ponen la región."""
    regiones = re.compile(r"pa[ií]s|interior|^loc|^montevideo$", re.I)
    vistos = set()
    for anio in (2024, 2025):
        for filas in recortar.tablas((FIX / f"informe_pobreza_{anio}.html").read_bytes()):
            celdas = {c for f in filas[:2] for c in f} | {f[0] for f in filas if f}
            vistos |= {c for c in celdas if regiones.search(c) and not c.startswith("Fuente")}
    # «Interior» solo (grupo de columnas o fila de la serie comparada) e «Interior (no) inquilinos» (líneas) no son
    # una columna de incidencia: los resuelve F6.3.
    vistos -= {"Interior", "Interior inquilinos", "Interior no inquilinos"}
    assert {"Total interior", "Loc. 5000 hab. o más", "Loc. menos de 5000 hab. y rural", "Tot país"} <= vistos
    assert vistos <= set(F["columnas"]), vistos - set(F["columnas"])
    assert set(F["columnas"].values()) == {"pais/UY", "departamento/01", "region/interior", "region/interior-5000",
                                           "region/interior-menores"}


def test_catalogo_de_indicadores():
    """D-PB.3 y D-PB.4: incidencia de personas y hogares, pobreza e indigencia, y las líneas de las dos tenencias."""
    ids = [i["id"] for i in F["indicadores"]]
    assert len(ids) == len(set(ids))
    assert {"pobreza_personas", "pobreza_hogares", "indigencia_personas", "indigencia_hogares"} <= set(ids)
    assert {"linea_indigencia", "linea_pobreza_inquilinos", "linea_pobreza_no_inquilinos"} <= set(ids)
    for i in F["indicadores"]:
        assert i["nombre"] and i["unidad"] and i["niveles"]
        assert set(i["niveles"]) <= set(F["niveles_publicados"])
        assert "2006" not in i["id"]


def test_las_decisiones_quedan_en_notas_internas_y_no_en_las_publicas():
    """AC-V19: lo del mantenedor va en notas_internas; nada de eso en lo que se publica (COLUMNAS de la tabla fuentes)."""
    from comun.registro import COLUMNAS

    assert any("#432" in n for n in F["notas_internas"])
    publico = [*F["notas"], *(str(F[c]) for c in COLUMNAS if c in F and c != "notas")]
    assert not any(re.search(r"#\d+|mantenedor|AC-|D-PB", t) for t in publico)


def test_ac_pb27_las_dos_fuentes_de_pobreza_se_activan_juntas():
    """#485: con una sola activa la app mostraría la cifra calculada de Montevideo o no diría por qué falta un valor."""
    from comun.registro import RAIZ, cargar_fuentes

    fuentes = cargar_fuentes(RAIZ / "fuentes")
    assert fuentes["ine_ech_pobreza"]["estado"] == fuentes["ine_ech_microdatos_pobreza"]["estado"]
