"""F6.6 (#436): controles de la pobreza publicada (AC-PB13…PB15), su reporte (AC-PB16) y los informes nuevos (AC-PB25)."""

from __future__ import annotations

import ine_pobreza_cargar as ipc
import ine_pobreza_novedades as nov
import pandas as pd
import pytest
from ine_pobreza_captura import FUENTE_ID
from ine_pobreza_controles import INTERIOR, MVD, PAIS, controles
from ine_pobreza_novedades import PAGINAS, informes_anuales, novedades, resumen_md
from test_ine_pobreza_cargar import FUENTES, cambiar, capturar, cargado, correr, entorno, leer  # noqa: F401

F = FUENTES[FUENTE_ID]


def tabla(cambios: dict | None = None) -> pd.DataFrame:
    """Un año coherente; `cambios`: (indicador, territorio) → (valor, margen)."""
    base = {("pobreza_personas", PAIS): (16.6, 0.7), ("pobreza_personas", MVD): (18.7, 1.3),
            ("pobreza_personas", INTERIOR): (15.3, 0.9), ("indigencia_personas", PAIS): (1.7, 0.2),
            ("indigencia_personas", MVD): (2.3, None), ("indigencia_personas", INTERIOR): (1.3, None),
            ("pobreza_hogares", PAIS): (13.2, 0.5), ("indigencia_hogares", PAIS): (0.3, 0.3)}
    return pd.DataFrame([{"indicador": i, "territorio_id": t, "periodo": "2025", "tipo_periodo": "anio", "valor": v,
                          "margen_error_95": m} for (i, t), (v, m) in {**base, **(cambios or {})}.items()])


def fallas(cambios=None) -> set[str]:
    return {f["control"].split()[0] for f in controles(tabla(cambios)).fallas}


def test_un_anio_coherente_pasa_y_un_valor_menor_a_1_puede_tener_un_margen_igual():
    assert fallas() == set()


@pytest.mark.parametrize("cambios, control", [
    ({("pobreza_hogares", PAIS): (101.0, 0.5)}, "AC-PB13"),
    ({("pobreza_hogares", PAIS): (-0.1, None)}, "AC-PB13"),
    ({("indigencia_hogares", PAIS): (13.3, 0.5)}, "AC-PB13"),
    ({("pobreza_personas", PAIS): (18.8, 0.7)}, "AC-PB14"),
    ({("pobreza_personas", PAIS): (15.2, 0.7)}, "AC-PB14"),
    ({("pobreza_personas", MVD): (18.7, 0.0)}, "AC-PB15"),
    ({("pobreza_personas", MVD): (18.7, 18.7)}, "AC-PB15"),
    ({("indigencia_hogares", PAIS): (0.3, 0.0)}, "AC-PB15"),
])
def test_cada_control_detecta_su_falla(cambios, control):
    assert fallas(cambios) == {control}


def test_el_detalle_dice_cuanto_se_comparo():
    detalle = {f["control"]: f["detalle"] for f in controles(tabla()).lista}
    assert detalle["AC-PB14 El país está entre Montevideo y el Interior"] == "2 comparados"
    sin_nada = controles(tabla().assign(tipo_periodo="mes", margen_error_95=float("nan"))).lista
    assert all(f["ok"] and f["detalle"] == "sin datos para comparar" for f in sin_nada)


def test_una_falla_no_publica_nada(entorno):  # noqa: F811
    """El Interior y Montevideo de 2025 quedan los dos por encima del país (AC-PB14)."""
    crudo, salida = entorno
    antes = pd.read_parquet(salida / "observaciones.parquet")
    capturar(crudo, informe_2025=cambiar("informe_2025", "15,3", "17,3"))
    with pytest.raises(ipc.ErrorCarga, match="AC-PB14"):
        ipc.cargar(crudo, salida, FUENTES)
    pd.testing.assert_frame_equal(pd.read_parquet(salida / "observaciones.parquet"), antes)


def test_ac_pb16_el_reporte_trae_estado_periodos_cambios_controles_y_ultimos_valores(cargado):  # noqa: F811
    crudo, salida, primero = cargado
    segundo = correr(crudo, salida)  # sin capturas nuevas, los controles y los valores siguen en el reporte
    assert "Cambios: 0 valores" in primero and "Sin capturas nuevas" in segundo
    for reporte in (primero, segundo):
        assert "| informe_2025 | cargado |" in reporte and "| 2015 a 2024 |" in reporte
        assert all(f"| {ac} " in reporte for ac in ("AC-PB13", "AC-PB14", "AC-PB15")) and "| FALLA |" not in reporte
        assert "| Total país | 16,6 (± 0,7) | 13,2 (± 0,5) | 1,7 (± 0,2) | 1,3 (± 0,2) |" in reporte
        assert "| Montevideo | 18,7 (± 1,3) | 14,1 (± 0,9) | 2,3 | 1,7 |" in reporte
        ultimo_mes = leer(salida, "observaciones").query("tipo_periodo == 'mes'").periodo.max()
        assert f"en pesos corrientes por mes ({ultimo_mes}):" in reporte


# ------------------------------------------------------------------ informes nuevos (AC-PB25)

RUTA = "/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-"
# como los enlaza la página del tema: anuales, semestrales y otras publicaciones, mezclados
TEMA_HOY = "".join(f'<a href="{x}">x</a>' for x in (
    f"{RUTA}primer-semestre-2026", f"{RUTA}ano-2025", f"{RUTA}ano-2024", f"{RUTA}2019",
    "/instituto-nacional-estadistica/comunicacion/publicaciones/pobreza-multidimensional-2026"))
URL_2026 = "https://www5.ine.gub.uy/documents/DemografíayEESS/HTML/ECH/Pobreza/2026/Informe%20pobreza%202026.html"


def sitio(tema=TEMA_HOY, archivos=None):
    # la página del INE escribe «DemografíayEESS» con tilde; el registro, «Demograf%C3%ADayEESS»
    archivos = {2025: F["informes"][2025]["url"].replace("%C3%AD", "í"), **(archivos or {})}

    def pedir(url: str) -> bytes:
        if url in PAGINAS:
            return (tema if url == PAGINAS[0] else "").encode("utf-8")
        for anio, archivo in archivos.items():
            if url.endswith(f"ano-{anio}"):
                return f'<a href="{archivo}">Informe</a>'.encode("utf-8")
        raise OSError(f"404 {url}")
    return pedir


def test_ac_pb25_solo_los_informes_anuales():
    anuales, otras = informes_anuales(TEMA_HOY)
    assert sorted(anuales) == [2019, 2024, 2025] and otras == set()


def test_ac_pb25_sin_informes_nuevos():
    r = novedades(F, sitio())
    assert (r["nuevos"], r["actualizados"], r["errores"]) == ([], [], {})
    assert resumen_md(r)[-1] == "Sin novedades: el último publicado es 2025."


def test_ac_pb25_un_informe_nuevo_se_nombra_en_el_resumen_y_no_se_captura(tmp_path):
    r = novedades(F, sitio(TEMA_HOY + f'<a href="{RUTA}ano-2026">x</a>', {2026: URL_2026}))
    pagina = f"https://www.gub.uy{RUTA}ano-2026"
    assert r["nuevos"] == [{"anio": 2026, "pagina": pagina, "archivo": URL_2026}]
    texto = "\n".join(resumen_md(r))
    assert "Informe nuevo: 2026" in texto and URL_2026 in texto and "No se carga" in texto
    pedidas = []
    capturar(tmp_path, pedidas=pedidas)
    assert not any("2026" in u for u in pedidas)  # la captura solo conoce el registro


def test_ac_pb25_un_informe_nuevo_sin_archivo_se_informa_igual():
    r = novedades(F, sitio(TEMA_HOY + f'<a href="{RUTA}ano-2026">x</a>'))
    assert r["nuevos"][0]["archivo"] is None and "404" in r["errores"][f"https://www.gub.uy{RUTA}ano-2026"]
    assert "no se encontró" in "\n".join(resumen_md(r))


def test_ac_pb25_el_ultimo_informe_con_otro_archivo_en_su_pagina():
    otro = "https://www5.ine.gub.uy/documents/X/Pobreza/2025/Informe%20v2.html"
    r = novedades(F, sitio(archivos={2025: otro}))
    assert [(a["anio"], a["archivo"]) for a in r["actualizados"]] == [(2025, otro)] and r["nuevos"] == []


def test_ac_pb25_una_pagina_sin_informes_se_ve_en_el_resumen_y_falla_el_paso(monkeypatch, capsys):
    monkeypatch.setattr(nov.novedades, "__defaults__", (sitio(tema="<html></html>"),))
    assert nov.main([]) == 1
    texto = capsys.readouterr().out
    assert "no enlaza ningún informe" in texto and "Sin novedades" not in texto


@pytest.mark.parametrize("slug", ["ano-2026/", "ano-2026?x=1", "ano-2026#a"])
def test_ac_pb25_el_enlace_puede_traer_barra_o_parametros(slug):
    r = novedades(F, sitio(TEMA_HOY + f'<a href="{RUTA}{slug}">x</a>', {2026: URL_2026}))
    assert [n["anio"] for n in r["nuevos"]] == [2026] and r["sin_reconocer"] == []


@pytest.mark.parametrize("ruta", [f"{RUTA}ano-2026-0", f"{RUTA}ano-2026-actualizado",
                                  RUTA.replace("estimacion-", "estimacion-de-la-") + "ano-2026"])
def test_ac_pb25_un_enlace_con_otra_forma_se_nombra_en_el_resumen(ruta):
    r = novedades(F, sitio(TEMA_HOY + f'<a href="{ruta}">x</a>'))
    assert r["sin_reconocer"] == [f"https://www.gub.uy{ruta}"]
    texto = "\n".join(resumen_md(r))
    assert ruta in texto and "Sin novedades" not in texto


def test_ac_pb25_si_falla_una_pagina_no_se_pierde_lo_de_la_otra():
    pedir = sitio(TEMA_HOY + f'<a href="{RUTA}ano-2026">x</a>', {2026: URL_2026})

    def con_falla(url):
        if url == PAGINAS[1]:
            raise OSError("503")
        return pedir(url)
    r = novedades(F, con_falla)
    assert [n["anio"] for n in r["nuevos"]] == [2026] and "503" in r["errores"][PAGINAS[1]]
    assert "No se pudo revisar" in "\n".join(resumen_md(r))
