"""F6.3b2 (#479): captura y carga de los informes de pobreza y de la planilla de líneas (AC-PB2, PB3, PB4, PB7, PB9,
PB10, PB11 y D-PB.4). Sin red: el «sitio» es un diccionario URL → bytes con los fixtures de F6.1."""

from __future__ import annotations

import json
import re
import urllib.error

import ine_pobreza_cargar as ipc
import pandas as pd
import pytest
from ech_ingresos_captura import ErrorCaptura, leer_completo, leer_registro
from ine_pobreza import lineas_del_informe
from ine_pobreza_captura import CARPETA, FUENTE_ID, archivos, capturar_pobreza
from ine_pobreza_lineas import parsear_lineas
from test_ech_microdatos_cargar import copiar_salida, quitar_fuente

from comun.registro import RAIZ, cargar_fuentes

FIX = RAIZ / "tests" / "fixtures" / "ine_pobreza"
FUENTES = cargar_fuentes(RAIZ / "fuentes")
F = FUENTES[FUENTE_ID]
URL = {a.codigo: a.url for a in archivos(F)}
ORIGINALES = {"informe_2024": (FIX / "informe_pobreza_2024.html").read_bytes(),
              "informe_2025": (FIX / "informe_pobreza_2025.html").read_bytes(),
              "lineas": (FIX / "CBA_LP_LI M2017.xls").read_bytes()}
PAIS, MVD, INT = "INE-2023/pais/UY", "INE-2023/departamento/01", "INE-2023/region/interior"
CLAVE = ["indicador", "territorio_id", "periodo"]


def capturar(crudo, hoy="2026-12-28", pedidas=None, **cambios):
    """Captura con el sitio falso; `cambios`: código → bytes nuevos, o None si el archivo ya no está (404)."""
    sitio = {URL[c]: d for c, d in {**ORIGINALES, **cambios}.items() if d is not None}

    def bajar(url):
        if pedidas is not None:
            pedidas.append(url)
        if url not in sitio:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return sitio[url]
    return capturar_pobreza(crudo, F, bajar, hoy)


def cambiar(codigo: str, viejo: str, nuevo: str) -> bytes:
    texto = ORIGINALES[codigo].decode("utf-8")
    assert viejo in texto
    return texto.replace(viejo, nuevo).encode("utf-8")


@pytest.fixture
def entorno(salida, tmp_path):
    copia = copiar_salida(salida, tmp_path / "salida")
    quitar_fuente(copia, FUENTE_ID)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    return tmp_path / "crudo", copia


def correr(crudo, salida, *extra):
    assert ipc.main([str(crudo / CARPETA), "--salida", str(salida), *extra]) == 0
    return (salida / "reporte_validacion.md").read_text(encoding="utf-8")


def leer(salida, tabla):
    df = pd.read_parquet(salida / f"{tabla}.parquet")
    if tabla == "capturas":
        return df[df.fuente_id == FUENTE_ID]
    return df[df.captura_id.str.startswith(f"{FUENTE_ID}:")]


def fila(df, ind, territorio, periodo):
    f = df[(df.indicador == ind) & (df.territorio_id == territorio) & (df.periodo == periodo)]
    assert len(f) == 1, (ind, territorio, periodo)
    return f.iloc[0]


# ------------------------------------------------------------------ captura

def test_ac_pb2_solo_las_url_del_registro_y_sin_cambios_en_los_originales(tmp_path):
    pedidas = []
    r = capturar(tmp_path, pedidas=pedidas)
    assert (r.nuevas, r.errores) == (3, [])
    assert pedidas == [F["informes"][2024]["url"], F["informes"][2025]["url"], F["lineas"]["url"]]
    reg = {c["codigo"]: c for c in leer_registro(tmp_path, CARPETA)}
    assert [c["archivo"] for c in reg.values()] == [f"{CARPETA}/informe_2024.html", f"{CARPETA}/informe_2025.html",
                                                    f"{CARPETA}/lineas.xls"]
    for codigo, c in reg.items():
        assert (tmp_path / c["archivo"]).read_bytes() == ORIGINALES[codigo]
        assert c["id"] == f"{FUENTE_ID}:{c['sha256'][:12]}" and c["descargado"] == "2026-12-28"
    assert capturar(tmp_path).sin_cambios == 3


def test_ac_pb2_ac_pb3_un_archivo_que_falta_se_informa_y_no_frena_los_demas(tmp_path):
    r = capturar(tmp_path, informe_2025=None, lineas=b"<html>No encontrado</html>")
    assert r.nuevas == 1
    assert {e["codigo"]: e["url"] for e in r.errores} == {k: URL[k] for k in ("informe_2025", "lineas")}
    assert "404" in r.errores[0]["error"] and "xls" in r.errores[1]["error"]
    assert leer_completo(tmp_path, CARPETA)["ultima_corrida"]["errores"] == r.errores


def test_una_pagina_sin_tablas_no_es_un_informe(tmp_path):
    r = capturar(tmp_path, informe_2025=b"<html>En mantenimiento</html>")
    assert [e["codigo"] for e in r.errores] == ["informe_2025"]


def test_ac_pb2_solo_urls_oficiales(tmp_path):
    otra = {**F, "lineas": {**F["lineas"], "url": "https://example.com/lineas.xls"}}
    with pytest.raises(ErrorCaptura, match="oficial"):
        capturar_pobreza(tmp_path, otra, lambda url: b"")


# ------------------------------------------------------------------ carga

@pytest.fixture
def cargado(entorno):
    crudo, salida = entorno
    capturar(crudo)
    return crudo, salida, correr(crudo, salida)


def test_ac_pb10_los_valores_del_informe_2025_con_su_captura_y_su_margen(cargado):
    _, salida, _ = cargado
    obs, marg, cap = leer(salida, "observaciones"), leer(salida, "margenes"), leer(salida, "capturas").set_index("id")
    for ind, ter, valor, margen in [("pobreza_personas", PAIS, 16.6, 0.7), ("pobreza_personas", MVD, 18.7, 1.3),
                                    ("pobreza_personas", INT, 15.3, 0.9), ("pobreza_hogares", PAIS, 13.2, 0.5),
                                    ("indigencia_personas", PAIS, 1.7, 0.2)]:
        o, m = fila(obs, ind, ter, "2025"), fila(marg, ind, ter, "2025")
        assert (o.valor, m.margen_error_95, o.tipo_periodo) == (valor, margen, "anio")
        assert o.captura_id == m.captura_id and cap.url[o.captura_id] == URL["informe_2025"]
    assert set(obs.captura_id) == set(cap.index) and not obs.es_estimado.any()


def test_ac_pb7_solo_los_valores_con_margen_publicado_tienen_margen(cargado):
    _, salida, _ = cargado
    marg = leer(salida, "margenes")
    assert set(marg.periodo) == {"2024", "2025"} and (marg.margen_error_95 > 0).all()
    assert marg[(marg.indicador == "indigencia_personas") & (marg.territorio_id == MVD)].empty  # el INE no lo publica
    assert not marg.indicador.str.startswith("linea_").any()


def test_ac_pb9_la_serie_sale_del_informe_2024_y_el_pais_2024_del_informe_2025(cargado):
    _, salida, _ = cargado
    obs, cap = leer(salida, "observaciones"), leer(salida, "capturas").set_index("id")
    url = lambda ind, ter, a: cap.url[fila(obs, ind, ter, a).captura_id]  # noqa: E731
    assert url("pobreza_personas", PAIS, "2015") == URL["informe_2024"]
    assert url("pobreza_personas", MVD, "2024") == URL["informe_2024"]
    assert url("pobreza_personas", PAIS, "2024") == URL["informe_2025"]
    anual = obs[obs.tipo_periodo == "anio"]
    assert sorted(set(anual.periodo)) == [str(a) for a in range(2015, 2026)]


def test_ac_pb11_las_seis_lineas_por_mes_con_la_captura_de_la_planilla(cargado):
    _, salida, _ = cargado
    obs, cap = leer(salida, "observaciones"), leer(salida, "capturas").set_index("id")
    lineas = obs[obs.indicador.str.startswith("linea_")]
    assert set(lineas.tipo_periodo) == {"mes"} and (lineas.groupby("periodo").size() == 6).all()
    assert len(lineas) == len(parsear_lineas(ORIGINALES["lineas"]))
    assert set(cap.url[lineas.captura_id]) == {URL["lineas"]}
    assert round(fila(obs, "linea_indigencia", MVD, "2024-12").valor, 2) == 6309.49


def test_ac_pb6_cada_apertura_es_un_indicador_de_su_medida(cargado):
    _, salida, _ = cargado
    obs = leer(salida, "observaciones")
    ind = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    ind = ind[ind.fuente_id == FUENTE_ID]
    assert set(ind.index) == set(obs.indicador)
    assert not ind.es_calculado.any() and not ind.es_derivado.any() and set(ind.tema) == {"Pobreza"}
    assert fila(obs, "pobreza_personas_edad_0_5", PAIS, "2025").valor == 29.1
    assert ind.nombre["pobreza_personas_edad_0_5"] == "Personas bajo la línea de pobreza · Grupo de edad: Menores de 6 años"
    assert fila(obs, "pobreza_hogares_referente_mujer", MVD, "2025").valor == 16.7
    assert set(obs[obs.indicador.str.contains("_edad_|_ascendencia_")].territorio_id) == {PAIS}


def test_en_preparacion_no_llega_a_la_app_y_la_vista_previa_no_falla(cargado):
    """AC-PB30: la web publicada no la muestra. La vista previa la incluye, con personas y hogares en el mapa (AC-PB26)."""
    import web

    for previa in (False, True):
        t, obs, ind, *_ = web.preparar_tablas(cargado[1], previa)
        cat = {f["codigo"]: f for f in web.con_nombres_del_mapa(web.disponibilidad(ind, t, obs))}
        assert ("pobreza_personas" in cat) == previa
        en_mapa = {c for c, f in cat.items() if f.get("mapa") and f["tema"] == "Pobreza" and not f["es_calculado"]}
        assert en_mapa == ({"pobreza_personas", "pobreza_hogares"} if previa else set())


def test_ac_pb27_el_interior_va_como_referencia_solo_si_hay_pobreza_calculada(cargado):
    """#485: en los departamentos (no Montevideo ni otros niveles), con su margen y su captura, y nunca como valor propio."""
    import web

    t, obs, ind, cap, fue, corr, *_ = web.preparar_tablas(cargado[1], True)
    sin = web.construir_fichas(t, obs, ind, cap, fue, corr)
    assert "referencias" not in sin["INE-2023/departamento/07"]["region"]

    calc = obs[(obs.indicador == "pobreza_personas") & (obs.territorio_id == "INE-2023/departamento/01") & (obs.periodo == "2025")]
    calc = calc.assign(indicador="pobreza_personas_calc", territorio_id="INE-2023/departamento/02")
    ind_calc = ind[ind.codigo == "pobreza_personas"].assign(codigo="pobreza_personas_calc", es_calculado=True)
    con = web.construir_fichas(t, pd.concat([obs, calc]), pd.concat([ind, ind_calc]), cap, fue, corr)
    flores = con["INE-2023/departamento/07"]
    r = flores["region"]["referencias"]
    assert set(r) == {"pobreza_personas"}  # solo lo que se calcula
    assert (r["pobreza_personas"]["periodo"], r["pobreza_personas"]["valor"], r["pobreza_personas"]["margen_error_95"]) == ("2025", 15.3, 0.9)
    assert r["pobreza_personas"]["captura_id"].startswith("ine_ech_pobreza:")
    assert r["pobreza_personas"]["captura_id"] in flores["capturas"] and "ine_ech_pobreza" in flores["fuentes"]
    assert not any(o["indicador"].startswith("pobreza") for o in flores["observaciones"])
    assert "region" not in con["INE-2023/departamento/01"]
    assert all("referencias" not in f["region"] for f in con.values() if "region" in f and f["nivel"] != "departamento")


def test_una_categoria_que_no_esta_en_el_registro_no_se_carga_en_silencio(entorno):
    crudo, salida = entorno
    capturar(crudo, informe_2025=cambiar("informe_2025", "Menores de 6 años", "Menores de 5 años"))
    with pytest.raises(ipc.ErrorCarga, match="Menores de 5 años"):
        ipc.cargar(crudo, salida, FUENTES)


def test_ac_p8_sin_capturas_nuevas_no_se_vuelve_a_cargar(cargado):
    crudo, salida, _ = cargado
    antes = leer(salida, "observaciones")
    r = ipc.cargar(crudo, salida, FUENTES)
    assert r["resultado"] == "sin cambios" and r["parseadas"] == 0
    reporte = correr(crudo, salida)
    assert reporte.count("## Pobreza (ECH)") == 1 and "Sin capturas nuevas" in reporte
    pd.testing.assert_frame_equal(leer(salida, "observaciones"), antes)
    assert ipc.cargar(crudo, salida, FUENTES, forzar=True)["resultado"] == "reprocesado"


def test_ac_pb4_un_informe_revisado_reemplaza_los_valores_y_el_reporte_dice_que_cambio(cargado):
    crudo, salida, _ = cargado
    fecha_vieja = "2026-12-28T00:00:00+00:00"  # para distinguirla de la fecha de esta corrida
    for path in (salida / "capturas.parquet", salida / "fuentes" / FUENTE_ID / "capturas.parquet"):
        c = pd.read_parquet(path)
        c.loc[c.fuente_id == FUENTE_ID, "fecha_proceso"] = fecha_vieja
        c.to_parquet(path, index=False)
    # el INE corrige el valor de una apertura
    nuevo = cambiar("informe_2025", "26,5", "26,9")
    assert capturar(crudo, hoy="2027-01-10", informe_2025=nuevo).nuevas == 1
    reporte = correr(crudo, salida)
    obs, cap = leer(salida, "observaciones"), leer(salida, "capturas")
    o = fila(obs, "pobreza_personas_edad_13_17", PAIS, "2025")
    del_informe = cap[cap.url == URL["informe_2025"]].set_index("descargado")
    assert o.valor == 26.9 and o.captura_id == del_informe.id["2027-01-10"]
    assert del_informe.vigente.to_dict() == {"2026-12-28": False, "2027-01-10": True}
    fechas = pd.read_parquet(salida / "fuentes" / FUENTE_ID / "capturas.parquet").set_index("id").fecha_proceso
    assert fechas[del_informe.id["2026-12-28"]] == fecha_vieja  # la captura anterior no se volvió a leer
    assert "1 valor o margen cambió" in reporte
    assert "`pobreza_personas_edad_13_17`, INE-2023/pais/UY, 2025: 26,5 (± 1,6) → 26,9 (± 1,6)" in reporte
    # el INE retira la revisión: vuelve la captura anterior
    assert capturar(crudo, hoy="2027-02-10").revertidas == ["informe_2025"]
    assert "Volvieron a una versión ya capturada" in correr(crudo, salida)
    assert fila(leer(salida, "observaciones"), "pobreza_personas_edad_13_17", PAIS, "2025").valor == 26.5


def test_ac_pb3_un_error_de_captura_queda_en_el_reporte_y_lo_demas_se_carga(entorno):
    crudo, salida = entorno
    capturar(crudo, informe_2025=None)
    reporte = correr(crudo, salida)
    assert "**informe_2025**" in reporte and "404" in reporte
    assert "informe_2025: está en el registro de la fuente y no tiene captura" in reporte
    obs = leer(salida, "observaciones")
    assert "2025" not in set(obs.periodo)
    assert fila(obs, "pobreza_personas", PAIS, "2024").valor == 17.3  # sin el informe 2025, vale el del 2024


def sin_cuadro_de_edad() -> bytes:
    """El informe 2025 sin la tabla «…según grupos de edades»."""
    tablas = re.findall(r"<table.*?</table>", ORIGINALES["informe_2025"].decode("utf-8"), re.S)
    return cambiar("informe_2025", next(t for t in tablas if "según grupos de edades" in t), "")


def fila_corta(titulo: str, etiqueta: str) -> bytes:
    """El informe 2025 con una celda menos en la fila `etiqueta` del cuadro cuyo título contiene `titulo`."""
    tablas = re.findall(r"<table.*?</table>", ORIGINALES["informe_2025"].decode("utf-8"), re.S)
    tabla = next(t for t in tablas if titulo in t)
    fila_ = next(f for f in re.findall(r"<tr.*?</tr>", tabla, re.S) if etiqueta in f)
    corta = re.sub(r"<td[^>]*>(?:(?!<td).)*</td>(?=\s*</tr>)", "", fila_, flags=re.S)
    assert corta != fila_
    return cambiar("informe_2025", tabla, tabla.replace(fila_, corta))


@pytest.mark.parametrize("codigo, datos", [
    ("lineas", lambda: ORIGINALES["lineas"][:len(ORIGINALES["lineas"]) // 2]),  # una descarga cortada
    ("informe_2025", lambda: cambiar("informe_2025", "Estimación", "Valor")),
    ("informe_2025", lambda: fila_corta("según grupos de edades", "13 a 17 años")),
])
def test_ac_pb8_un_archivo_danado_es_un_error_de_ese_archivo(entorno, codigo, datos):
    crudo, salida = entorno
    capturar(crudo, **{codigo: datos()})
    assert f"**{codigo}** no se cargó" in correr(crudo, salida)
    obs = leer(salida, "observaciones")
    assert fila(obs, "pobreza_personas", MVD, "2024").valor == 17.5
    assert ("2025" in set(obs.periodo)) == (codigo == "lineas") == (not obs.indicador.str.startswith("linea_").any())


def test_d_pb4_un_cuadro_de_lineas_danado_es_solo_una_advertencia(entorno):
    crudo, salida = entorno
    capturar(crudo, informe_2025=fila_corta("Líneas de pobreza e indigencia per cápita", "Marzo"))
    assert "informe 2025: sin control de las líneas" in correr(crudo, salida)
    assert fila(leer(salida, "observaciones"), "pobreza_personas", PAIS, "2025").valor == 16.6


def test_una_captura_que_desaparece_del_registro_no_borra_lo_publicado(cargado):
    crudo, salida, _ = cargado
    path = crudo / CARPETA / "capturas.json"
    reg = json.loads(path.read_text(encoding="utf-8"))
    reg["capturas"] = [c for c in reg["capturas"] if c["codigo"] != "informe_2024"]
    path.write_text(json.dumps(reg), encoding="utf-8")
    with pytest.raises(ipc.ErrorCarga, match="ya no están"):
        ipc.cargar(crudo, salida, FUENTES)


def test_ac_pb8_un_informe_sin_un_cuadro_se_informa_y_ese_anio_no_se_carga(entorno):
    crudo, salida = entorno
    capturar(crudo, informe_2025=sin_cuadro_de_edad())
    reporte = correr(crudo, salida)
    assert "**informe_2025** no se cargó: Al informe 2025 le faltan cuadros: edad" in reporte
    obs = leer(salida, "observaciones")
    assert "2025" not in set(obs.periodo) and "2024" in set(obs.periodo) and "2024-12" in set(obs.periodo)
    # la corrida siguiente, sin capturas nuevas, lo sigue diciendo
    assert "Capturados sin valores cargados: informe_2025" in correr(crudo, salida)


def test_una_revision_que_no_se_puede_leer_no_borra_lo_publicado(cargado):
    crudo, salida, _ = cargado
    antes = leer(salida, "observaciones")
    capturar(crudo, hoy="2027-01-10", informe_2025=sin_cuadro_de_edad())
    with pytest.raises(ipc.ErrorCarga, match="informe_2025"):
        ipc.main([str(crudo / CARPETA), "--salida", str(salida)])
    pd.testing.assert_frame_equal(leer(salida, "observaciones"), antes)
    h = pd.read_parquet(salida / "capturas_historial.parquet")
    assert h[h.fuente_id == FUENTE_ID].resultado.iloc[-1] == "error"


def test_sin_capturas_falla(entorno):
    crudo, salida = entorno
    with pytest.raises(ipc.ErrorCarga, match="No hay capturas"):
        ipc.cargar(crudo, salida, FUENTES)


# ------------------------------------------------------------------ control de las líneas (D-PB.4)

@pytest.mark.parametrize("anio", [2024, 2025])
def test_d_pb4_el_mes_del_informe_es_el_anterior_de_la_planilla(anio):
    l_ = lineas_del_informe(ORIGINALES[f"informe_{anio}"], anio)
    assert len(l_) == 12 * 6 and set(l_.periodo) == {f"{anio - 1}-12", *(f"{anio}-{m:02d}" for m in range(1, 12))}
    assert ipc.control_lineas({anio: l_}, parsear_lineas(ORIGINALES["lineas"])) == []


def test_d_pb4_una_diferencia_es_advertencia_en_el_reporte_y_no_frena(entorno):
    crudo, salida = entorno
    capturar(crudo, informe_2025=cambiar("informe_2025", "14.584", "14.594"))
    reporte = correr(crudo, salida)
    assert "linea_pobreza_no_inquilinos INE-2023/departamento/01 2024-12" in reporte
    assert "14.594" in reporte and "14.583,84" in reporte
    assert round(fila(leer(salida, "observaciones"), "linea_pobreza_no_inquilinos", MVD, "2024-12").valor, 2) == 14583.84


def test_d_pb4_un_mes_que_la_planilla_no_trae_es_advertencia():
    planilla = parsear_lineas(ORIGINALES["lineas"])
    r = ipc.control_lineas({2025: lineas_del_informe(ORIGINALES["informe_2025"], 2025)},
                           planilla[planilla.periodo != "2025-03"])
    assert len(r) == 6 and all("2025-03" in x for x in r)


def test_d_pb4_un_informe_sin_el_cuadro_de_lineas_es_advertencia(entorno):
    crudo, salida = entorno
    html = cambiar("informe_2025", "Líneas de pobreza e indigencia per cápita", "Valor de la línea de pobreza del hogar")
    capturar(crudo, informe_2025=html)
    assert "informe 2025: sin control de las líneas" in correr(crudo, salida)
