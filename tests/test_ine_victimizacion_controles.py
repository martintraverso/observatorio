"""F5.y5 (#475): controles de la victimización (AC-VI14…AC-VI16) y aviso de informes nuevos (AC-VI17). Sin red."""

from __future__ import annotations

import re

import ine_victimizacion_novedades as nov
import pandas as pd
import pytest
from ine_victimizacion import parsear_informe
from ine_victimizacion_controles import PERCEPCION, controles, tabla_md
from ine_victimizacion_novedades import TEMA, informes_publicados, novedades, resumen_md
from test_ine_victimizacion_cargar import (  # noqa: F401
    ORIGINALES,
    ULTIMO,
    F,
    cambiar,
    capturar,
    cargado,
    correr,
    entorno,
    leer,
)

TOTAL = {"informe": "2025", "cuadro": "Cuadro 2", "periodo": "2025", "de": "todos", "publicado": 59.8, "suma": 59.8,
         "partes": 3}


def tabla(**cambios) -> pd.DataFrame:
    base = {**dict(zip(PERCEPCION, (10.3, 49.7, 34.1, 5.9))), "vict_reportados": 39.7, "vict_denunciados": 31.8,
            "vict_reportados_robos": 48.4, "vict_denunciados_robos": 38.1, "vict_reportados_estafas": 21.7,
            "vict_denunciados_estafas": 18.6}
    return pd.DataFrame([{"indicador": i, "periodo": "2025", "valor": v} for i, v in {**base, **cambios}.items()])


def fallas(totales=(TOTAL,), **cambios) -> set[str]:
    return {f["control"].split()[0] for f in controles(tabla(**cambios), list(totales)).fallas}


# ------------------------------------------------------------------ controles

@pytest.mark.parametrize("cambios, esperado", [
    ({}, set()),
    ({"vict_percepcion_noche_seguro": 49.9}, set()),  # 100,2: el redondeo de cuatro números
    ({"vict_percepcion_noche_seguro": 50.0}, {"AC-VI14"}),
    ({"vict_percepcion_noche_seguro": 49.4}, {"AC-VI14"}),
    ({"vict_denunciados": 39.7}, set()),  # iguales
    ({"vict_denunciados": 39.8}, {"AC-VI16"}),
    ({"vict_denunciados_estafas": 21.8}, {"AC-VI16"}),
    ({"vict_denunciados_robos": 48.5}, {"AC-VI16"}),
])
def test_ac_vi14_ac_vi16_cada_control_detecta_su_caso(cambios, esperado):
    assert fallas(**cambios) == esperado


@pytest.mark.parametrize("cambios, avisa", [
    ({}, False), ({"publicado": 60.0}, False), ({"publicado": 60.1}, True), ({"publicado": 59.5}, True),
    ({"partes": 1, "publicado": 59.9}, False), ({"partes": 1, "publicado": 60.0}, True),
    ({"partes": 0, "suma": 0.0, "publicado": 0.0}, True), ({"publicado": None}, True),
])
def test_ac_vi15_la_tolerancia_es_la_del_redondeo_de_sus_partes(cambios, avisa):
    assert (fallas([TOTAL, {**TOTAL, **cambios}]) == {"AC-VI15"}) is avisa


def test_el_detalle_dice_cuanto_se_comparo():
    detalle = {f["control"].split()[0]: f["detalle"] for f in controles(tabla(), [TOTAL]).lista}
    assert detalle == {"AC-VI14": "1 comparados", "AC-VI15": "1 comparados", "AC-VI16": "3 comparados"}
    assert {f["detalle"] for f in controles(tabla().iloc[:1], []).lista} == {"sin datos para comparar"}
    assert "AC-VI15" not in "".join(tabla_md(controles(tabla())))  # sin leer los informes no se da por bueno


def test_ac_vi15_los_totales_de_cada_informe_con_todas_sus_partes():
    totales = {k: parsear_informe(d, k.removeprefix("informe_"), F).totales for k, d in ORIGINALES.items()}
    assert {k: len(t) for k, t in totales.items()} == {"informe_2024-S2": 5, "informe_2025-S1": 10, "informe_2025": 23,
                                                       "informe_2026-S1": 20}
    por = {(t["cuadro"], t["periodo"], t["de"]): (t["publicado"], t["suma"], t["partes"]) for t in totales["informe_2025"]}
    assert por["Cuadro 2", "2025", "Robos"] == (40.3, 40.3, 2)  # hogares y personas
    assert por["Cuadro 2", "2025", "personas"] == (35.9, 35.9, 2)  # robos y estafas
    assert por["Cuadro 2", "2025", "todos"] == (59.8, 59.8, 3)
    assert por["Cuadro 2b", "2025", "todos"] == (9.9, 9.9, 2)  # con violencia
    assert por["Cuadro 6", "2025-S2", "todos"] == (51.8, 51.7, 3)  # el redondeo del INE
    assert controles(tabla(), sum(totales.values(), [])).fallas == []


def test_los_controles_van_al_reporte(cargado):  # noqa: F811
    crudo, salida, primero = cargado
    assert "| AC-VI14 La percepción de seguridad suma 100 | OK | 5 comparados |" in primero
    assert "| AC-VI15 Los totales de eventos son la suma de sus partes | OK | 58 comparados |" in primero
    assert "| AC-VI16 Los reportados son al menos los denunciados | OK | 15 comparados |" in primero
    assert "Advertencias (no frenan la carga): 0." in primero
    segundo = correr(crudo, salida)
    assert "| AC-VI14 " in segundo and "| AC-VI15 " not in segundo and "se comparan al cargar" in segundo


@pytest.mark.parametrize("viejo, nuevo, control", [
    ("58,2", "68,2", "AC-VI15"), ("58,2", "s/d", "AC-VI15"), ("58,2", "..", "AC-VI15"),
    ("58,2", "", "AC-VI15"), ("35,5", "45,5", "AC-VI16"), ("46,0", "47,0", "AC-VI14")])
def test_una_advertencia_no_frena_la_carga(entorno, viejo, nuevo, control):  # noqa: F811
    crudo, salida = entorno
    capturar(crudo, cambios={ULTIMO: cambiar(ULTIMO, viejo, nuevo)})
    reporte = correr(crudo, salida)
    fila = next(x for x in reporte.splitlines() if x.startswith(f"| {control} "))
    assert "| ADVERTENCIA |" in fila and "2026-S1" in fila and f"- {control} " in reporte
    assert "Advertencias (no frenan la carga): 1." in reporte and len(leer(salida, "observaciones")) == 81


@pytest.mark.parametrize("celda, avisos", [("", 0), ("..", 0), ("58,2", 1)])
def test_ac_vi15_un_total_sin_periodo_no_frena_el_informe(celda, avisos):
    """Una fila «Total» al final del Cuadro 2, sin el período que traen las demás."""
    html = ORIGINALES[ULTIMO].decode()
    i = html.index("</tbody>", html.index("Cantidad de eventos de victimización mensuales"))
    ancho = len(re.findall(r"<td", html[html.rindex("<tr", 0, i):i]))
    fila = "<tr><td>Total</td>" + f"<td>{celda}</td>" + "<td></td>" * (ancho - 2) + "</tr>"
    r = parsear_informe((html[:i] + fila + html[i:]).encode(), "2026-S1", F)
    assert len(r.observaciones) == 60 and len(r.totales) == 20 + avisos
    mal = [f["detalle"] for f in controles(tabla(), r.totales).fallas]
    assert len(mal) == avisos and all("sin período" in d for d in mal)


def test_ac_vi15_un_cuadro_de_eventos_sin_totales_es_advertencia():
    sin = re.sub(r">\s*Total(?:\s+de\s+eventos\s*\(miles\))?\s*<", ">% de los robos<", ORIGINALES[ULTIMO].decode())
    r = parsear_informe(sin.encode(), "2026-S1", F)
    assert r.totales == [] and len(r.observaciones) == 60
    assert r.advertencias == ["informe 2026-S1: «Cuadro 2» no trae totales para comparar (AC-VI15)"]


# ------------------------------------------------------------------ informes nuevos (AC-VI17)

GUB = "https://www.gub.uy"
RUTA = "/instituto-nacional-estadistica/comunicacion/publicaciones/percepcion-seguridad-victimizacion-"
PAGINA = {"2024-S2": f"{RUTA}segundo-semestre-2024", "2025-S1": f"{RUTA}primer-semestre-2025", "2025": f"{RUTA}ano-2025",
          "2026-S1": RUTA.replace("percepcion", "informe-sobre-percepcion") + "primer-semestre-2026"}
OTROS = ["/instituto-nacional-estadistica/comunicacion/noticias/encuesta-nacional-victimizacion",
         "/instituto-nacional-estadistica/comunicacion/publicaciones/encuesta-nacional-victimizacion-2026"]
NUEVA = f"{RUTA}segundo-semestre-2026"
URL_NUEVA = "https://www5.ine.gub.uy/documents/DemografíayEESS/HTML/ECH/Vitimizacion/2026/Informe_S2_2026.html"


def sitio(*extra, archivos=None):
    """El INE como hoy, más los enlaces `extra`; `archivos`: ruta → archivo que enlaza (None: la página no responde)."""
    # la página del INE escribe «DemografíayEESS» con tilde; el registro, «Demograf%C3%ADayEESS»
    enlaza = {p: F["informes"][k]["url"].replace("%C3%AD", "í") for k, p in PAGINA.items()} | (archivos or {})
    tema = "".join(f'<a href="{x}">x</a>' for x in [*PAGINA.values(), *OTROS, *extra])

    def pedir(url: str) -> bytes:
        if url == TEMA:
            return tema.encode("utf-8")
        if archivo := enlaza.get(url.removeprefix(GUB)):
            return f'<a href="{archivo}">Informe</a>'.encode("utf-8")
        raise OSError(f"404 {url}")
    return pedir


def test_ac_vi17_sin_informes_nuevos():
    r = novedades(F, sitio())
    assert r == {"publicados": ["2024-S2", "2025", "2025-S1", "2026-S1"], "nuevos": [], "actualizados": [],
                 "sin_reconocer": [], "errores": {}}
    assert resumen_md(r)[-1] == "Sin novedades: están en el registro los 4 informes que enlaza el INE."


@pytest.mark.parametrize("ruta, clave", [(NUEVA, "2026-S2"), (f"{NUEVA}/", "2026-S2"), (f"{NUEVA}?x=1#a", "2026-S2"),
                                         (f"{RUTA}ano-2026", "2026")])
def test_ac_vi17_un_informe_nuevo_se_nombra_y_no_se_captura(ruta, clave, tmp_path):
    limpia = ruta.split("?")[0].rstrip("/")
    r = novedades(F, sitio(ruta, archivos={limpia: URL_NUEVA}))
    assert r["nuevos"] == [{"informe": clave, "pagina": GUB + limpia, "archivo": URL_NUEVA}]
    texto = "\n".join(resumen_md(r))
    assert f"Informe nuevo: {clave}" in texto and URL_NUEVA in texto and "No se carga" in texto
    pedidas = []
    capturar(tmp_path, pedidas=pedidas)
    assert pedidas == [i["url"] for i in F["informes"].values()]  # la captura solo conoce el registro


def test_ac_vi17_un_informe_nuevo_sin_archivo_se_informa_igual():
    r = novedades(F, sitio(NUEVA))
    assert r["nuevos"][0]["archivo"] is None and "404" in r["errores"][GUB + NUEVA]
    assert "no se encontró" in "\n".join(resumen_md(r))


def test_ac_vi17_un_informe_del_registro_con_otro_archivo():
    r = novedades(F, sitio(archivos={PAGINA["2025"]: URL_NUEVA}))
    assert [(a["informe"], a["archivo"]) for a in r["actualizados"]] == [("2025", URL_NUEVA)] and r["nuevos"] == []
    assert "El informe 2025 tiene otro archivo" in "\n".join(resumen_md(r))


@pytest.mark.parametrize("primero", [True, False])
def test_ac_vi17_dos_paginas_del_mismo_periodo_se_miran_las_dos(primero):
    otra = f"{RUTA.replace('percepcion', 'actualizacion-percepcion')}primer-semestre-2026"
    pedir = sitio(otra, archivos={otra: URL_NUEVA})
    enlace = f'<a href="{otra}">x</a>'.encode()

    def ordenado(url):
        html = pedir(url)
        return enlace + html.replace(enlace, b"") if url == TEMA and primero else html
    r = novedades(F, ordenado)
    assert [(a["informe"], a["pagina"]) for a in r["actualizados"]] == [("2026-S1", GUB + otra)] and r["nuevos"] == []


@pytest.mark.parametrize("ruta", [f"{NUEVA}-0", f"{RUTA}2026", RUTA.replace("-victimizacion", "") + "primer-semestre-2027"])
def test_ac_vi17_un_enlace_con_otra_forma_se_nombra_y_la_env_no(ruta):
    publicados, otras = informes_publicados(sitio(ruta)(TEMA).decode())
    assert {k for k, _ in publicados} == set(PAGINA) and otras == {GUB + ruta}
    assert "no se reconoce" in "\n".join(resumen_md(novedades(F, sitio(ruta))))


@pytest.mark.parametrize("pedir, texto", [(lambda url: b"<html></html>", "no enlaza ningún informe"),
                                          (lambda url: 1 / 0, "No se pudo revisar")])
def test_ac_vi17_si_no_se_puede_revisar_se_ve_en_el_resumen_y_falla_el_paso(pedir, texto, monkeypatch, capsys):
    monkeypatch.setattr(nov.novedades, "__defaults__", (pedir,))
    assert nov.main([]) == 1
    salida = capsys.readouterr().out
    assert texto in salida and "Sin novedades" not in salida
