"""F5.y4 (#474): captura y carga de los informes de victimización (AC-VI2, VI3, VI4, VI11, VI12, VI13). Sin red: el
«sitio» es un diccionario URL → bytes con los fixtures de F5.y2."""

from __future__ import annotations

import re
import urllib.error

import ine_victimizacion_cargar as ivc
import pandas as pd
import pytest
from ech_ingresos_captura import ErrorCaptura, leer_completo, leer_registro
from ine_victimizacion_captura import CARPETA, FUENTE_ID, archivos, capturar_victimizacion
from test_ech_microdatos_cargar import copiar_salida, quitar_fuente

from comun.registro import RAIZ, a_procesar, cargar_fuentes

FUENTES = cargar_fuentes(RAIZ / "fuentes")
F = FUENTES[FUENTE_ID]
URL = {a.codigo: a.url for a in archivos(F)}
ORIGINALES = {f"informe_{k}": (RAIZ / "tests" / "fixtures" / "ine_victimizacion" / i["fixture"]).read_bytes()
              for k, i in F["informes"].items()}
PAIS = "INE-2023/pais/UY"
ANUAL, ULTIMO = "informe_2025", "informe_2026-S1"


def capturar(crudo, hoy="2026-12-29", pedidas=None, cambios=None):
    """Captura con el sitio falso; `cambios`: código → bytes nuevos, o None si el archivo ya no está (404)."""
    sitio = {URL[c]: d for c, d in {**ORIGINALES, **(cambios or {})}.items() if d is not None}

    def bajar(url):
        if pedidas is not None:
            pedidas.append(url)
        if url not in sitio:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return sitio[url]
    return capturar_victimizacion(crudo, F, bajar, hoy)


def cambiar(codigo: str, viejo: str, nuevo: str) -> bytes:
    if " (" in viejo:  # el margen va en otra etiqueta que su valor: «3,9 <span …>(0,4)</span>»
        valor, margen = viejo.split(" ")
        patron, nuevo = rf"{valor}(\s*<span[^>]*>){re.escape(margen)}", "{}\\g<1>{}".format(*nuevo.split(" "))
    else:
        patron = re.escape(viejo)
    texto, n = re.subn(patron, nuevo, ORIGINALES[codigo].decode("utf-8"))
    assert n
    return texto.encode("utf-8")


@pytest.fixture
def entorno(salida, tmp_path):
    copia = copiar_salida(salida, tmp_path / "salida")
    quitar_fuente(copia, FUENTE_ID)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    return tmp_path / "crudo", copia


def correr(crudo, salida, *extra):
    assert ivc.main([str(crudo / CARPETA), "--salida", str(salida), *extra]) == 0
    return (salida / "reporte_validacion.md").read_text(encoding="utf-8")


def leer(salida, tabla):
    df = pd.read_parquet(salida / f"{tabla}.parquet")
    ids = df.fuente_id == FUENTE_ID if tabla == "capturas" else df.captura_id.str.startswith(f"{FUENTE_ID}:")
    return df[ids]


def fila(df, ind, periodo):
    f = df[(df.indicador == ind) & (df.periodo == periodo)]
    assert len(f) == 1, (ind, periodo)
    return f.iloc[0]


@pytest.fixture
def cargado(entorno):
    crudo, salida = entorno
    capturar(crudo)
    return crudo, salida, correr(crudo, salida)


# ------------------------------------------------------------------ captura

def test_ac_vi2_solo_las_url_del_registro_y_sin_cambios_en_los_originales(tmp_path):
    pedidas = []
    r = capturar(tmp_path, pedidas=pedidas)
    assert (r.nuevas, r.errores) == (4, []) and pedidas == [i["url"] for i in F["informes"].values()]
    for c in leer_registro(tmp_path, CARPETA):
        assert c["archivo"] == f"{CARPETA}/{c['codigo']}.html" and c["id"] == f"{FUENTE_ID}:{c['sha256'][:12]}"
        assert (tmp_path / c["archivo"]).read_bytes() == ORIGINALES[c["codigo"]]
    assert capturar(tmp_path).sin_cambios == 4
    otra = {**F, "informes": {"2025": {**F["informes"]["2025"], "url": "https://example.com/informe.html"}}}
    with pytest.raises(ErrorCaptura, match="oficial"):
        capturar_victimizacion(tmp_path, otra, lambda url: b"")


def test_ac_vi2_ac_vi3_un_informe_que_falta_se_informa_y_no_frena_los_demas(entorno):
    crudo, salida = entorno
    r = capturar(crudo, cambios={ULTIMO: None, "informe_2025-S1": b"<html>En mantenimiento</html>"})
    assert r.nuevas == 2 and {e["codigo"]: e["url"] for e in r.errores} == {
        k: URL[k] for k in (ULTIMO, "informe_2025-S1")}
    assert leer_completo(crudo, CARPETA)["ultima_corrida"]["errores"] == r.errores
    reporte = correr(crudo, salida)
    assert f"**{ULTIMO}**" in reporte and "404" in reporte
    assert f"{ULTIMO}: está en el registro de la fuente y no tiene captura" in reporte
    obs = leer(salida, "observaciones")
    assert "2026-S1" not in set(obs.periodo) and fila(obs, "vict_prevalencia_hogares", "2024-S2").valor == 5.2


# ------------------------------------------------------------------ carga

def test_ac_vi11_cada_valor_en_el_pais_con_la_captura_de_su_informe(cargado):
    _, salida, _ = cargado
    obs, cap = leer(salida, "observaciones"), leer(salida, "capturas").set_index("id")
    assert len(obs) == 81 and set(obs.territorio_id) == {PAIS} and not obs.es_estimado.any()
    assert {p: set(g.tipo_periodo) for p, g in obs.groupby("periodo")} == {
        "2024-S2": {"semestre"}, "2025-S1": {"semestre"}, "2025-S2": {"semestre"}, "2026-S1": {"semestre"},
        "2025": {"anio"}}
    for ind, periodo, valor, informe in [("vict_prevalencia_hogares", "2025", 4.0, ANUAL),
                                         ("vict_robos_hogares", "2025", 23.9, ANUAL),
                                         ("vict_prevalencia_hogares", "2024-S2", 5.2, ULTIMO),  # republicado (AC-VI9)
                                         ("vict_eventos_violentos_personas", "2025-S2", 6.5, ANUAL),
                                         ("vict_reportados_estafas", "2026-S1", 31.2, ULTIMO)]:
        o = fila(obs, ind, periodo)
        assert (o.valor, cap.url[o.captura_id]) == (valor, URL[informe]), (ind, periodo)


def test_ac_vi12_los_margenes_publicados_con_la_captura_de_su_valor(cargado):
    _, salida, _ = cargado
    obs, marg = leer(salida, "observaciones"), leer(salida, "margenes")
    for ind, periodo, margen in [("vict_prevalencia_hogares", "2025", 0.3), ("vict_robos_hogares", "2025", 2.9),
                                 ("vict_eventos_personas_estafas", "2024-S2", 5.6)]:
        m = fila(marg, ind, periodo)
        assert m.margen_error_95 == margen and m.captura_id == fila(obs, ind, periodo).captura_id
    assert len(marg) == 5 * 5  # cinco indicadores con margen, en los cinco períodos
    assert not marg.indicador.str.contains("reportados|denunciados|percepcion|violentos").any()


def test_cada_apertura_es_un_indicador_y_las_sumas_no_se_cargan(cargado):
    _, salida, _ = cargado
    obs = leer(salida, "observaciones")
    ind = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    ind = ind[ind.fuente_id == FUENTE_ID]
    assert set(ind.index) == set(obs.indicador) and len(ind) == 17
    assert set(ind.tema) == {"Seguridad"} and not ind.es_calculado.any() and not ind.es_derivado.any()
    assert {"vict_eventos_personas", "vict_percepcion_noche"}.isdisjoint(ind.index)  # su total es una suma (AC-VI8)
    assert ind.nombre["vict_eventos_personas_robos"] == "Delitos contra las personas por mes · Tipo de delito: Robos"


def test_ac_vi13_sin_capturas_nuevas_no_se_vuelve_a_cargar(cargado):
    crudo, salida, _ = cargado
    antes = leer(salida, "observaciones")
    r = ivc.cargar(crudo, salida, FUENTES)
    assert r["resultado"] == "sin cambios" and r["parseadas"] == 0
    reporte = correr(crudo, salida)
    assert reporte.count("## Victimización (ECH)") == 1 and "Sin capturas nuevas" in reporte
    pd.testing.assert_frame_equal(leer(salida, "observaciones"), antes)
    assert ivc.cargar(crudo, salida, FUENTES, forzar=True)["resultado"] == "reprocesado"


def test_ac_vi4_un_informe_revisado_es_otra_captura_y_el_reporte_dice_que_cambio(cargado):
    crudo, salida, _ = cargado
    assert capturar(crudo, "2027-01-10", cambios={ULTIMO: cambiar(ULTIMO, "3,9 (0,4)", "4,1 (0,5)")}).nuevas == 1
    reporte = correr(crudo, salida)
    assert "Cambios: 1 valor o margen cambió" in reporte
    assert "- `vict_prevalencia_hogares`, 2026-S1: 3,9 (± 0,4) → 4,1 (± 0,5)" in reporte
    cap = leer(salida, "capturas")
    assert cap[cap.url == URL[ULTIMO]].set_index("descargado").vigente.to_dict() == {"2026-12-29": False,
                                                                                    "2027-01-10": True}
    # el INE retira la revisión: vuelve la captura anterior
    assert capturar(crudo, "2027-02-10").revertidas == [ULTIMO]
    assert "Volvieron a una versión ya capturada" in correr(crudo, salida)
    assert fila(leer(salida, "observaciones"), "vict_prevalencia_hogares", "2026-S1").valor == 3.9


def test_ac_vi9_un_semestre_que_cambia_entre_informes_queda_en_las_advertencias(entorno):
    crudo, salida = entorno
    capturar(crudo, cambios={ULTIMO: cambiar(ULTIMO, "4,3 (0,5)", "4,4 (0,5)")})
    reporte = correr(crudo, salida)
    assert "vict_prevalencia_hogares 2025-S1: el informe 2026-S1 cambia 4.3 (± 0.5) por 4.4 (± 0.5)" in reporte
    assert fila(leer(salida, "observaciones"), "vict_prevalencia_hogares", "2025-S1").valor == 4.4


def test_ac_vi5_un_informe_ilegible_no_se_carga_y_los_demas_si(entorno):
    crudo, salida = entorno
    capturar(crudo, cambios={ANUAL: cambiar(ANUAL, "Muy Inseguro/a", "Nada seguro/a")})
    reporte = correr(crudo, salida)
    assert f"**{ANUAL}** no se cargó" in reporte and "| 2025 | sin cargar |" in reporte
    obs = leer(salida, "observaciones")
    assert "2025" not in set(obs.periodo) and "2025-S2" in set(obs.periodo)  # los semestres, del 2026-S1
    assert "| 2024-S2 | republicado |" in reporte
    # la corrida siguiente no lo vuelve a leer, y no lo da por bueno
    assert "| 2025 | sin valores en vigor (ilegible o republicado) |" in correr(crudo, salida)


def test_una_revision_ilegible_no_borra_lo_publicado(cargado):
    crudo, salida, _ = cargado
    antes = leer(salida, "observaciones")
    capturar(crudo, "2027-01-10", cambios={ANUAL: cambiar(ANUAL, "Muy Inseguro/a", "Nada seguro/a")})
    with pytest.raises(ivc.ErrorCarga, match=ANUAL):
        ivc.main([str(crudo / CARPETA), "--salida", str(salida)])
    pd.testing.assert_frame_equal(leer(salida, "observaciones"), antes)
    h = pd.read_parquet(salida / "capturas_historial.parquet")
    assert h[h.fuente_id == FUENTE_ID].resultado.iloc[-1] == "error"


def test_se_carga_y_no_se_muestra_en_la_app(cargado):
    """En preparación hasta F5.y7 (#477); en la vista previa, tampoco va al mapa (D-VI.1)."""
    import web

    assert FUENTE_ID in {f["id"] for f in a_procesar(FUENTES)}
    _, obs, ind, *_ = web.preparar_tablas(cargado[1], False)
    assert not ind.codigo.str.startswith("vict_").any() and not obs.indicador.str.startswith("vict_").any()
    t, obs, ind, *_ = web.preparar_tablas(cargado[1], True)
    cat = {f["codigo"]: f for f in web.con_nombres_del_mapa(web.disponibilidad(ind, t, obs))}
    assert len([c for c in cat if c.startswith("vict_")]) == 17
    assert not any(f.get("mapa") for c, f in cat.items() if c.startswith("vict_"))
