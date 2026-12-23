"""F6.3a (#463): el parser de los informes anuales de pobreza del INE (AC-PB5…AC-PB10)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
import yaml
from ine_pobreza import ErrorInforme, columnas_registro, parsear_informe, vigentes

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "ine_pobreza"
REG = yaml.safe_load((RAIZ / "fuentes" / "ine_ech_pobreza.yml").read_text(encoding="utf-8"))
PAIS, MVD, INT = "INE-2023/pais/UY", "INE-2023/departamento/01", "INE-2023/region/interior"


def html(anio: int) -> bytes:
    return (FIX / f"informe_pobreza_{anio}.html").read_bytes()


def parsear(anio: int, contenido: bytes | None = None):
    return parsear_informe(html(anio) if contenido is None else contenido, anio, REG["informes"][anio]["anios"])


@pytest.fixture(scope="module")
def informes():
    return {a: parsear(a) for a in (2024, 2025)}


@pytest.fixture(scope="module")
def todo(informes):
    return vigentes({a: r.observaciones for a, r in informes.items()})


def fila(df, ind, territorio, periodo, dimension="", categoria=""):
    f = df[(df.indicador == ind) & (df.territorio_id == territorio) & (df.periodo == periodo)
           & (df.dimension == dimension) & (df.categoria == categoria)]
    assert len(f) == 1, (ind, territorio, periodo, dimension, categoria)
    return f.iloc[0]


def valor_margen(df, *args):
    f = fila(df, *args)
    return f.valor, (None if math.isnan(f.margen_error_95) else f.margen_error_95)


def test_ac_pb10_golden_2025(informes):
    d = informes[2025].observaciones
    assert valor_margen(d, "pobreza_personas", PAIS, "2025") == (16.6, 0.7)
    assert valor_margen(d, "pobreza_personas", MVD, "2025") == (18.7, 1.3)
    assert valor_margen(d, "pobreza_personas", INT, "2025") == (15.3, 0.9)
    assert valor_margen(d, "pobreza_hogares", PAIS, "2025") == (13.2, 0.5)
    assert valor_margen(d, "indigencia_personas", PAIS, "2025") == (1.7, 0.2)


def test_ac_pb5_las_cinco_regiones_de_los_dos_informes(informes):
    regiones = {PAIS, MVD, INT, "INE-2023/region/interior-5000", "INE-2023/region/interior-menores"}
    for a in (2024, 2025):
        d = informes[a].observaciones
        assert set(d[d.periodo == str(a)].territorio_id) == regiones
    # los nombres de 2024 («Tot país», «Loc. 5000 hab. o más») y los de 2025 («Interior / Total») están en el registro
    assert {"Tot país", "Interior / Total", "Loc. menos de 5000 hab. y rural"} <= set(columnas_registro())


def test_ac_pb5_una_region_desconocida_frena_el_parser():
    raro = html(2025).replace(b"Loc 5000 hab o +", b"Ciudades grandes", 1)
    with pytest.raises(ErrorInforme, match="región desconocida «Interior / Ciudades grandes»"):
        parsear(2025, raro)


def test_ac_pb6_un_indicador_por_medida_y_las_aperturas_son_del_indicador(informes):
    d = informes[2025].observaciones
    assert set(d.indicador) == {"pobreza_personas", "pobreza_hogares", "indigencia_personas", "indigencia_hogares"}
    assert set(d.tipo_periodo) == {"anio"}
    ap = d[d.dimension != ""]
    assert set(zip(ap.indicador, ap.dimension)) == {
        ("pobreza_personas", "Grupo de edad"), ("pobreza_personas", "Ascendencia étnico-racial"),
        ("pobreza_hogares", "Sexo del referente del hogar")}
    catalogo = {a["dimension"] for i in REG["indicadores"] for a in i.get("aperturas", [])}
    assert set(ap.dimension) == catalogo
    assert valor_margen(d, "pobreza_personas", PAIS, "2025", "Grupo de edad", "Menores de 6 años") == (29.1, 1.8)
    # el sexo del referente también por región, sin margen publicado
    assert valor_margen(d, "pobreza_hogares", INT, "2025", "Sexo del referente del hogar", "Mujer") == (15.4, None)
    # la fila «Total» de edad y ascendencia es el país sin apertura: no queda como categoría
    assert "Total" not in set(ap.categoria)


def test_ac_pb7_margen_entre_parentesis_de_otro_cuadro_o_ninguno(informes):
    d = informes[2025].observaciones
    # «16,6 (0,7)» del Cuadro 1: valor y margen aparte
    assert fila(d, "pobreza_personas", PAIS, "2025").cuadro == "Cuadro 1"
    # Montevideo del Cuadro 2 (sin margen) toma el del Cuadro 10
    assert fila(d, "pobreza_personas", MVD, "2025").cuadro == "Cuadro 10"
    # la indigencia por región no tiene margen publicado: queda sin margen
    assert valor_margen(d, "indigencia_personas", MVD, "2025") == (2.3, None)


def test_ac_pb7_un_margen_que_difiere_entre_cuadros_es_advertencia(informes):
    # inconsistencia del INE en 2024: personas bajo la LP del país, 0,9 en el Cuadro 1 y 1,0 en el Cuadro 12
    adv = informes[2024].advertencias
    assert len(adv) == 1 and "Cuadro 12': 1.0" in adv[0] and "vale el de Cuadro 1" in adv[0]


def test_un_valor_que_difiere_entre_cuadros_frena_el_parser():
    # Montevideo, personas bajo la LP: 18,7 en el Cuadro 2 y en el Cuadro 10; se cambia la celda del Cuadro 2
    raro = re.sub(rb"(>\s*)18,7(\s*</td>)", rb"\g<1>18,8\2", html(2025), count=1)
    with pytest.raises(ErrorInforme, match="vale distinto según el cuadro"):
        parsear(2025, raro)


def test_ac_pb8_por_el_titulo_no_por_el_numero():
    renumerado = html(2025).replace(b"Cuadro 2:", b"Cuadro 22:").replace(b"Cuadro 10:", b"Cuadro 3b:")
    d = parsear(2025, renumerado).observaciones
    assert valor_margen(d, "pobreza_personas", MVD, "2025") == (18.7, 1.3)


def test_ac_pb8_un_cuadro_que_falta_frena_el_anio():
    sin_edad = html(2025).replace("según grupos de edades".encode(), b"seg otra cosa")
    with pytest.raises(ErrorInforme, match="Cuadro desconocido"):
        parsear(2025, sin_edad)
    # sin el cuadro: se saca la tabla entera de edad
    sin_titulo = re.sub(rb"<table(?:(?!</table>).)*grupos de edades.*?</table>", b"", html(2025), count=1, flags=re.S)
    with pytest.raises(ErrorInforme, match="faltan cuadros: edad"):
        parsear(2025, sin_titulo)


def test_ac_pb9_solo_lp_2017_y_la_serie_2015_2023_del_informe_2024(informes, todo):
    d = informes[2024].observaciones
    # Cuadro 8 de 2024, hogares bajo la LP del país en 2015: 6,4 con la LP 2006 y 13,2 con la LP 2017
    assert valor_margen(d, "pobreza_hogares", PAIS, "2015") == (13.2, None)
    assert valor_margen(d, "indigencia_personas", INT, "2023") == (1.7, None)
    serie = d[d.periodo.astype(int) < 2024]
    assert set(serie.territorio_id) == {PAIS, MVD, INT}
    assert (serie.dimension == "").all() and serie.margen_error_95.isna().all()
    assert sorted(set(serie.periodo)) == [str(a) for a in range(2015, 2024)]
    assert len(serie) == 9 * 3 * 4
    # el país de 2024 vale el del informe 2025, con su margen; Montevideo 2024 queda del informe 2024
    p = fila(todo.observaciones, "pobreza_personas", PAIS, "2024")
    assert (p.valor, p.margen_error_95, p.informe) == (17.3, 0.9, 2025)
    assert fila(todo.observaciones, "pobreza_personas", MVD, "2024").informe == 2024
    assert todo.advertencias == []


def test_ac_pb9_el_informe_2025_solo_aporta_el_pais_de_2024(informes):
    d = informes[2025].observaciones
    anterior = d[d.periodo == "2024"]
    assert set(anterior.territorio_id) == {PAIS} and len(anterior) == 4 and (anterior.dimension == "").all()


def test_vigentes_avisa_si_un_informe_posterior_cambia_un_valor(informes):
    d2025 = informes[2025].observaciones.copy()
    d2025.loc[(d2025.periodo == "2024") & (d2025.indicador == "pobreza_hogares"), "valor"] = 13.5
    r = vigentes({2024: informes[2024].observaciones, 2025: d2025})
    assert len(r.advertencias) == 1 and "13.4" in r.advertencias[0] and "13.5" in r.advertencias[0]


def sin_cuadro(contenido: bytes, titulo: str) -> bytes:
    """El informe sin la tabla cuyo título contiene `titulo`."""
    patron = rb"<table(?:(?!</table>).)*" + re.escape(titulo.encode()) + rb".*?</table>"
    recorte = re.sub(patron, b"", contenido, count=1, flags=re.S)
    assert recorte != contenido
    return recorte


@pytest.mark.parametrize("anio,titulo", [
    (2025, "Cuadro 6:"),   # indigencia por región: el otro cuadro «por región» sigue
    (2025, "Cuadro 10:"),  # márgenes de personas: los de hogares siguen
    (2024, "Cuadro 7:"),   # serie de la indigencia: la de la pobreza sigue
])
def test_ac_pb8_un_cuadro_que_falta_de_un_par_frena_el_anio(anio, titulo):
    with pytest.raises(ErrorInforme, match="le faltan valores o márgenes"):
        parsear(anio, sin_cuadro(html(anio), titulo))


def test_ac_pb5_una_region_desconocida_de_2024_frena_el_parser():
    raro = html(2024).replace(b"Tot interior", b"Resto", 1)
    with pytest.raises(ErrorInforme, match="región desconocida «Resto»"):
        parsear(2024, raro)


def test_rowspan_o_un_archivo_que_no_es_utf8_frenan_el_parser():
    with pytest.raises(ErrorInforme, match="rowspan"):
        parsear(2025, html(2025).replace(b'colspan="1"', b'rowspan="2"', 1))
    with pytest.raises(ErrorInforme, match="UTF-8"):
        parsear(2025, html(2025).replace("país".encode(), "país".encode("latin-1"), 1))
