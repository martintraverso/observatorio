"""F5.y3 (#473): los cuadros de los informes de victimización del INE, AC-VI5 a AC-VI10."""

import datetime as dt
import re

import ine_victimizacion as v
import pytest

from comun.periodos import semestre
from comun.registro import RAIZ

FIX = RAIZ / "tests" / "fixtures" / "ine_victimizacion"
REG = v.registro()
INFORMES = REG["informes"]
CLAVES = list(INFORMES)


def html(clave: str) -> str:
    return (FIX / INFORMES[clave]["fixture"]).read_text(encoding="utf-8")


def parsear(clave: str, cambios: tuple[tuple[str, str], ...] = ()) -> v.Resultado:
    t = re.sub(r"(<t[dh][^>]*>)\s*(.*?)\s*(</t[dh]>)", r"\1\2\3", html(clave), flags=re.S)  # celdas sin espacios
    t = re.sub(r"<caption.*?</caption>", lambda m: " ".join(m[0].split()), t, flags=re.S)  # ni títulos cortados
    for a, b in cambios:
        assert a in t, a
        t = t.replace(a, b)
    return v.parsear_informe(t.encode(), clave)


@pytest.fixture(scope="module")
def informes():
    return {c: parsear(c).observaciones for c in CLAVES}


def valor(df, indicador, periodo, categoria=""):
    g = df[(df.indicador == indicador) & (df.periodo == periodo) & (df.categoria == categoria)]
    assert len(g) == 1, (indicador, periodo, categoria, len(g))
    margen = g.margen_error_95.iloc[0]
    return g.valor.iloc[0], None if margen != margen else margen


def test_semestre():
    assert semestre(2024, 2) == ("2024-S2", dt.date(2024, 7, 1), dt.date(2024, 12, 31), "semestre")
    assert semestre(2025, 1)[1:3] == (dt.date(2025, 1, 1), dt.date(2025, 6, 30))
    with pytest.raises(ValueError):
        semestre(2025, 3)


# --- AC-VI10: valores de referencia ---------------------------------------------------------------------------------

@pytest.mark.parametrize("clave,indicador,periodo,categoria,esperado", [
    ("2025", "vict_prevalencia_hogares", "2025", "", (4.0, 0.3)),
    ("2025", "vict_prevalencia_personas", "2025", "", (2.8, 0.3)),
    ("2025", "vict_robos_hogares", "2025", "", (23.9, 2.9)),
    ("2025", "vict_eventos_personas", "2025", "Robos", (16.4, 2.5)),
    ("2025", "vict_eventos_personas", "2025", "Estafas", (19.5, 3.5)),
    ("2025", "vict_eventos_violentos_hogares", "2025", "", (1.3, None)),
    ("2025", "vict_eventos_violentos_personas", "2025-S2", "", (6.5, None)),
    ("2025", "vict_reportados", "2025", "", (39.7, None)),
    ("2025", "vict_denunciados", "2025-S1", "Estafas", (16.6, None)),
    ("2025", "vict_percepcion_noche", "2025", "Muy seguro/a", (10.3, None)),
    ("2025", "vict_prevalencia_personas", "2025-S2", "", (2.6, 0.4)),
    ("2024-S2", "vict_prevalencia_hogares", "2024-S2", "", (5.2, 0.5)),
    ("2024-S2", "vict_robos_hogares", "2024-S2", "", (31.7, 8.3)),
    ("2024-S2", "vict_eventos_personas", "2024-S2", "Estafas", (26.9, 5.6)),
    ("2024-S2", "vict_percepcion_noche", "2024-S2", "Muy inseguro/a", (7.5, None)),
    ("2025-S1", "vict_prevalencia_hogares", "2025-S1", "", (4.3, 0.5)),
    ("2025-S1", "vict_prevalencia_hogares", "2024-S2", "", (5.2, 0.5)),
    ("2025-S1", "vict_eventos_personas", "2024-S2", "Robos", (23.5, 4.2)),
    ("2025-S1", "vict_denunciados", "2025-S1", "Robos", (39.2, None)),
    ("2026-S1", "vict_prevalencia_hogares", "2024-S2", "", (5.2, 0.5)),  # «5,2 (0,5)(2)» (AC-VI7)
    ("2026-S1", "vict_robos_hogares", "2024-S2", "", (31.7, 8.3)),  # «31,7 (8,3)(3)»
    ("2026-S1", "vict_eventos_personas", "2026-S1", "Estafas", (12.5, 2.9)),
    ("2026-S1", "vict_reportados", "2026-S1", "Estafas", (31.2, None)),
    ("2026-S1", "vict_percepcion_noche", "2026-S1", "Inseguro/a", (35.6, None)),
])
def test_valores_de_referencia_ac_vi10(informes, clave, indicador, periodo, categoria, esperado):
    assert valor(informes[clave], indicador, periodo, categoria) == esperado


# --- AC-VI5 a AC-VI8 ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("clave", CLAVES)
def test_cada_informe_completo_y_solo_el_pais(informes, clave):
    """15 valores por período, y 2 más donde el INE publica los eventos con violencia (desde 2025, en el anual)."""
    df = informes[clave]
    assert set(df.periodo) == set(INFORMES[clave]["periodos"])
    violencia = INFORMES[clave].get("con_violencia", False)
    for p, g in df.groupby("periodo"):
        assert len(g) == 15 + (2 if violencia and p != "2024-S2" else 0), p
    assert set(df.territorio_id) == {v.PAIS} and set(df.informe) == {clave}
    assert not df.duplicated(v.CLAVE).any()
    assert parsear(clave).advertencias == []


def test_tipo_de_periodo_ac_vi6(informes):
    df = informes["2025"]
    assert set(df[df.periodo == "2025"].tipo_periodo) == {"anio"}
    assert set(df[df.periodo != "2025"].tipo_periodo) == {"semestre"}
    fila = df[df.periodo == "2025-S2"].iloc[0]
    assert (fila.periodo_inicio, fila.periodo_fin) == (dt.date(2025, 7, 1), dt.date(2025, 12, 31))


def test_el_cuadro_se_busca_por_titulo_ac_vi5():
    t = parsear("2024-S2", (("Cuadro 4:", "Cuadro 9:"),)).observaciones
    assert set(t[t.indicador == "vict_prevalencia_hogares"].cuadro) == {"Cuadro 9"}


@pytest.mark.parametrize("clave,titulo", [
    ("2024-S2", "Prevalencia mensual de victimización"),
    ("2025", "Cantidad de eventos de victimización con violencia"),
])
def test_sin_un_cuadro_esperado_no_se_carga_ac_vi5(clave, titulo):
    with pytest.raises(v.ErrorInforme, match="faltan valores"):
        parsear(clave, ((titulo, "Otro cuadro"),))


def test_un_cuadro_nuevo_es_advertencia():
    nuevo = "<table><caption>Cuadro 5: Otra cosa.</caption><tbody><tr><td>a</td><td>1,0</td></tr></tbody></table>"
    r = v.parsear_informe((html("2024-S2") + nuevo).encode(), "2024-S2")
    assert r.advertencias == ["informe 2024-S2: cuadro sin leer «Cuadro 5: Otra cosa.»"]


@pytest.mark.parametrize("clave,antes,despues,error", [
    ("2026-S1", "Primer semestre 2026", "Primer cuatrimestre 2026", "encabezado desconocido"),
    ("2026-S1", "Primer semestre 2026", "Primer semestre 2027", "período inesperado"),
    ("2025-S1", "S1 2025", "S2 2025", "período inesperado"),
    ("2024-S2", "segundo semestre 2024", "primer semestre 2025", "no dice el período"),
    ("2025", "Muy Inseguro/a", "Nada seguro/a", "encabezado desconocido"),
    ("2024-S2", "45,0", "4S,0", "valor no numérico"),
    ("2024-S2", "9,9", "..", "faltan valores"),
])
def test_lo_que_no_se_conoce_frena_el_informe(clave, antes, despues, error):
    with pytest.raises(v.ErrorInforme, match=error):
        parsear(clave, ((antes, despues),))


@pytest.mark.parametrize("clave,texto,periodo", [
    ("2025-S1", "2025", "2025-S1"), ("2025-S1", "2024", "2024-S2"), ("2025", "2025", "2025"),
    ("2025", "Año 2025", "2025"), ("2026-S1", "S2 2025", "2025-S2"), ("2026-S1", "Segundo semestre 2024", "2024-S2"),
])
def test_periodo_segun_el_informe_ac_vi6(clave, texto, periodo):
    assert v.periodo_de(texto, clave, INFORMES[clave]["periodos"]).etiqueta == periodo


def test_un_anio_solo_que_puede_ser_dos_semestres_frena_ac_vi6():
    with pytest.raises(v.ErrorInforme, match="ambiguo"):
        v.periodo_de("2025", "2026-S1", INFORMES["2026-S1"]["periodos"])
    with pytest.raises(v.ErrorInforme, match="período inesperado"):  # en el anual, «2024» es el año, no el semestre
        v.periodo_de("2024", "2025", INFORMES["2025"]["periodos"])


@pytest.mark.parametrize("celda,esperado", [
    ("23,9 (2,9)", (23.9, 2.9)), ("5,2 (0,5)(2)", (5.2, 0.5)), ("5,2 (2)", (5.2, None)), ("48,1", (48.1, None)),
    ("0,0", (0.0, None)), ("..", None), ("", None),
])
def test_celdas_ac_vi7_ac_vi8(celda, esperado):
    assert v._numero(celda, "x") == esperado


@pytest.mark.parametrize("clave,antes,despues,error", [
    # una llamada en superíndice sin paréntesis queda pegada al número: «45,0<sup>1</sup>» no es 45,01 (AC-VI7)
    ("2026-S1", ">45,0<", ">45,0<sup>1</sup><", "valor no numérico"),
    ("2024-S2", ">5,2<", ">5,2<sup>2</sup><", "valor no numérico"),
    ("2024-S2", ">0,5<", ">0,5<sup>2</sup><", "valor no numérico"),  # en la columna del margen
    ("2024-S2", ">48,1<", ">481<", "valor no numérico"),
    # la unidad escrita tiene que ser la del registro
    ("2026-S1", "Eventos a las personas (miles)", "Eventos a las personas (%)", "unidad"),
    # el título dice algo que hoy no dice
    ("2026-S1", "(en miles)", "(cada 1.000)", "el título dice"),
    ("2026-S1", "según tipo (en miles)", "según tipo en cientos", "el título dice"),
    ("2026-S1", "Total país", "Total país urbano", "el título dice.*urbano"),
    ("2024-S2", "denunciados a la policía.", "denunciados a la policía, personas.", "el título dice"),
    ("2024-S2", "segundo semestre 2024", "primer y segundo semestre 2024", "el título dice"),
    # reportes y denuncias no se abren por hogares y personas
    ("2026-S1", ">Total (robos y estafas)<", ">Personas<", "no se abre por hogares y personas"),
    # el título nombra un período que el cuadro no trae
    ("2025-S1", "las personas. Primer semestre 2025 y segundo semestre 2024", "las personas. Año 2025", "no trae"),
    ("2025", "las personas. Valores promedio mensuales. Año 2025", "las personas. Segundo semestre 2025", "no trae"),
    ("2026-S1", "Eventos en hogares (miles)", "Eventos en hogares (%)", "unidad"),
    ("2025", ">En miles<", ">Porcentaje<", "unidad"),
    # un paréntesis donde el INE no publica margen es otra cosa («% de los robos» en el Cuadro 2b)
    ("2025", ">8,6<", ">8,6 (52,5)<", "no espera margen"),
    # celdas de más corren los valores
    ("2024-S2", ">45,0<", ">1,5</td><td>45,0<", "celdas"),
])
def test_un_cambio_de_formato_no_se_lee_mal(clave, antes, despues, error):
    with pytest.raises(v.ErrorInforme, match=error):
        parsear(clave, ((antes, despues),))


@pytest.mark.parametrize("ambito", ["Montevideo", "Interior"])
def test_un_cuadro_que_no_es_del_pais_no_se_carga_d_vi_1(ambito):
    with pytest.raises(v.ErrorInforme, match="faltan valores"):  # en lugar del cuadro del país
        parsear("2026-S1", (("Total país", ambito),))
    extra = html("2024-S2").replace("Total país", ambito)  # además del cuadro del país: se ignora, con advertencia
    r = v.parsear_informe((html("2024-S2") + extra).encode(), "2024-S2")
    assert r.observaciones.equals(parsear("2024-S2").observaciones) and len(r.advertencias) == 4


def test_etiquetas_que_se_contradicen_frenan():
    with pytest.raises(v.ErrorInforme, match="se contradicen"):
        v._juntar({"periodo": "2025-S1"}, {"periodo": "2024-S2"}, "x")


def test_en_el_anual_un_titulo_de_un_semestre_no_es_el_anio():
    assert v._dice("Valores promedio mensuales. Año 2025. Total país.", "2025")
    assert not v._dice("Valores del segundo semestre del año 2025. Total país.", "2025")
    assert not v._dice("Primer semestre 2025 y segundo semestre 2024. Total país.", "2025-S1")


def test_un_cuadro_sin_encabezado_es_un_error_del_informe():
    with pytest.raises(v.ErrorInforme, match="sin encabezado"):
        parsear("2024-S2", (("<thead>", "<tbody>"), ("</thead>", "</tbody>")))


def test_un_margen_que_falta_donde_el_ine_lo_publica_frena():
    with pytest.raises(v.ErrorInforme, match="faltan márgenes"):
        parsear("2025-S1", (("4,3 (0,5)", "4,3"),))


def test_las_sumas_no_se_cargan_ac_vi8(informes):
    for clave, df in informes.items():
        ev = df[df.indicador == "vict_eventos_personas"]
        assert set(ev.categoria) == {"Robos", "Estafas"}, clave
        assert set(df[df.indicador == "vict_percepcion_noche"].valor.eq(100)) == {False}
        assert set(df[df.indicador == "vict_reportados"].categoria) == {"", "Robos", "Estafas"}


def test_estafas_a_los_hogares_con_valor_frena():
    """El INE no las releva («..»): un número ahí es un cambio del cuadro que hay que mirar."""
    with pytest.raises(v.ErrorInforme, match="estafas de hogares"):
        parsear("2025", (("..", "3,0"),))


# --- AC-VI9 ---------------------------------------------------------------------------------------------------------

def test_vigentes_vale_el_informe_mas_reciente_ac_vi9(informes):
    r = v.vigentes(informes)
    df = r.observaciones
    assert not df.duplicated(v.CLAVE).any() and r.advertencias == []
    assert set(df.periodo) == {"2024-S2", "2025-S1", "2025-S2", "2025", "2026-S1"}
    assert set(df[df.periodo == "2024-S2"].informe) == {"2026-S1"}
    assert set(df[df.periodo == "2025"].informe) == {"2025"}
    # los eventos con violencia solo están en el anual: siguen saliendo de ahí
    assert set(df[df.indicador == "vict_eventos_violentos_personas"].informe) == {"2025"}


def test_vigentes_un_cambio_es_advertencia_y_manda_la_fecha_de_publicacion_ac_vi9(informes):
    """El anual 2025 se publicó después que el 2025-S1, aunque su clave ordene antes."""
    cambiado = parsear("2025", (("4,3 (0,5)", "4,4 (0,6)"),)).observaciones
    r = v.vigentes({"2025": cambiado, "2025-S1": informes["2025-S1"]})
    assert valor(r.observaciones, "vict_prevalencia_hogares", "2025-S1") == (4.4, 0.6)
    assert len(r.advertencias) == 1
    assert "vict_prevalencia_hogares 2025-S1: el informe 2025 cambia 4.3 (± 0.5) por 4.4 (± 0.6)" in r.advertencias[0]
