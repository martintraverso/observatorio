"""F3.9b2 (#335): ingresos por departamento calculados, como fuente del pipeline (AC-I26, AC-I27, AC-I31)."""

import shutil
from pathlib import Path

import duckdb
import ech_microdatos as em
import geopandas as gpd
import pandas as pd
import pytest
from test_ech_cargar import completar_departamentos

from comun.registro import RAIZ, cargar_fuentes, validar_fuente
from comun.salida import ErrorCombinar, carpeta_fuente, combinar

CARPETA = RAIZ / "fuentes" / "calculados"
FUENTES = cargar_fuentes(RAIZ / "fuentes")


def quitar_fuente(salida: Path, fuente_id: str) -> None:
    """Deja la salida como si la fuente nunca se hubiera cargado (con datos completos puede venir cargada)."""
    capturas = pd.read_parquet(salida / "capturas.parquet")
    ids = set(capturas.id[capturas.fuente_id == fuente_id])
    capturas[~capturas.id.isin(ids)].to_parquet(salida / "capturas.parquet", index=False)
    for t in ("observaciones", "margenes"):
        if (salida / f"{t}.parquet").exists():
            df = pd.read_parquet(salida / f"{t}.parquet")
            df[~df.captura_id.isin(ids)].to_parquet(salida / f"{t}.parquet", index=False)
    ind = pd.read_parquet(salida / "indicadores.parquet")
    codigos = set(ind.codigo[ind.fuente_id == fuente_id])
    ind[~ind.codigo.isin(codigos)].to_parquet(salida / "indicadores.parquet", index=False)
    if (salida / "calculos.parquet").exists():
        k = pd.read_parquet(salida / "calculos.parquet")
        k[~k.indicador.isin(codigos)].to_parquet(salida / "calculos.parquet", index=False)
    if (salida / "capturas_historial.parquet").exists():
        h = pd.read_parquet(salida / "capturas_historial.parquet")
        h[h.fuente_id != fuente_id].to_parquet(salida / "capturas_historial.parquet", index=False)
    shutil.rmtree(salida / "fuentes" / fuente_id, ignore_errors=True)


def copiar_salida(salida: Path, destino: Path) -> Path:
    def ignorar(carpeta, nombres):  # solo tablas y carpetas de fuentes
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, destino, ignore=ignorar)
    hist = destino / "capturas_historial.parquet"
    if hist.exists():  # con datos completos la fuente puede venir cargada: cada test parte sin ella
        h = pd.read_parquet(hist)
        h[h.fuente_id != em.FUENTE_ID].to_parquet(hist, index=False)
    shutil.rmtree(destino / "fuentes" / em.FUENTE_ID, ignore_errors=True)
    return destino


@pytest.fixture
def entorno(salida, tmp_path):
    copia = copiar_salida(salida, tmp_path / "salida")
    for f in ("ine_ech_pobreza", "ine_ech_microdatos_pobreza"):  # activas desde #438: estos tests miran solo los ingresos
        quitar_fuente(copia, f)
    completar_departamentos(copia)  # el fixture del Censo trae 4 departamentos
    return copia


@pytest.fixture
def cargado(entorno):
    assert em.cargar(CARPETA, entorno, FUENTES)["resultado"] == "nuevo"
    return entorno


def test_indicadores_propios_por_departamento_ac_i26(cargado):
    obs = pd.read_parquet(cargado / "observaciones.parquet")
    ind = pd.read_parquet(cargado / "indicadores.parquet").set_index("codigo")
    calc = obs[obs.indicador.isin(em.INDICADORES)]
    assert len(calc) == 38 and calc.territorio_id.str.startswith("INE-2023/departamento/").all()
    assert set(calc.periodo) == {"2025"} and (calc.tipo_periodo == "anio").all()
    assert ind.loc[list(em.INDICADORES), "es_calculado"].all()
    assert (ind.loc[list(em.INDICADORES), "fuente_id"] == em.FUENTE_ID).all()
    # Los publicados por el INE no son calculados ni vienen de esta fuente.
    assert not ind.drop(index=list(em.INDICADORES)).es_calculado.any()


def test_metodo_margen_y_muestra_por_valor_ac_i27(cargado):
    con = duckdb.connect(str(cargado / "observatorio.duckdb"), read_only=True)
    filas = con.sql("""
        SELECT o.valor, k.metodo, k.margen_error_95, k.cv, k.n_hogares, k.microdatos_sha256, c.url, c.descargado
        FROM observaciones o JOIN calculos k USING (indicador, territorio_id, periodo)
        JOIN capturas c ON c.id = o.captura_id WHERE o.indicador LIKE '%_calc'""").df()
    assert len(filas) == 38
    assert filas.metodo.str.contains("Kish").all() and filas.metodo.str.contains("W_ANO").all()
    assert (filas.margen_error_95 > 0).all() and (filas.cv <= 0.15).all() and (filas.n_hogares >= 298).all()
    # AC-I31: la captura guarda la URL y la fecha de bajada de los microdatos; su sha256 queda en calculos.
    assert filas.url.str.startswith("https://www4.ine.gub.uy/anda/").all() and (filas.descargado == "2026-12-06").all()
    assert filas.microdatos_sha256.str.fullmatch(r"[0-9a-f]{64}").all()


def test_activa_se_publica_en_la_app_y_el_mcp(cargado):
    """F3.9c2b (#344): la fuente está activa: sus 38 valores están en v_publicadas (app y servidor MCP)."""
    con = duckdb.connect(str(cargado / "observatorio.duckdb"), read_only=True)
    assert con.sql("SELECT count(*) FROM v_publicadas WHERE indicador LIKE '%_calc'").fetchall() == [(38,)]


def test_sin_cambios_y_carpeta_reconstruida_con_sus_calculos(cargado):
    assert em.cargar(CARPETA, cargado, FUENTES)["resultado"] == "sin cambios"
    shutil.rmtree(carpeta_fuente(cargado, em.FUENTE_ID))  # como en Actions, que baja solo las tablas compartidas
    combinar(cargado, FUENTES)
    assert len(pd.read_parquet(carpeta_fuente(cargado, em.FUENTE_ID) / "calculos.parquet")) == 38


def test_un_valor_calculado_sin_su_fila_en_calculos_no_combina(cargado):
    d = carpeta_fuente(cargado, em.FUENTE_ID)
    pd.read_parquet(d / "calculos.parquet").iloc[1:].to_parquet(d / "calculos.parquet", index=False)
    with pytest.raises(ErrorCombinar, match="sin método ni margen"):
        combinar(cargado, FUENTES)


@pytest.mark.parametrize("cambio, error", [
    (lambda a: a.assign(cv=a.cv.where(a.index > 0, 0.2)), "CV mayor a 15"),
    (lambda a: a.assign(territorio_id=a.territorio_id.where(a.index > 0, "INE-2023/pais/UY")), "departamentos"),
    (lambda a: a.assign(periodo="2024"), "el período"),
    (lambda a: a.assign(microdatos_sha256=None), "procedencia"),
    (lambda a: a.assign(margen_error_95=a.margen_error_95.where(a.index > 0)), "vacíos"),
    (lambda a: a.assign(microdatos_bajada=a.microdatos_bajada.where(a.index > 0, "2027-01-01")), "una sola"),
])
def test_archivo_agregado_invalido_no_se_carga(tmp_path, cambio, error):
    a = pd.read_csv(CARPETA / "ech_ingresos_departamentos_2025.csv", dtype={"periodo": str})
    path = tmp_path / "ech_ingresos_departamentos_2025.csv"
    cambio(a).to_csv(path, index=False)
    with pytest.raises(em.ErrorCalculados, match=error):
        em.leer_archivo(path)


def test_con_una_geografia_parcial_se_omite_aunque_este_activa(salida, tmp_path):
    """#344: el pipeline del CI sobre el fixture del Censo (4 departamentos) omite la fuente activa, no falla."""
    copia = copiar_salida(salida, tmp_path / "salida")
    deptos = pd.read_parquet(copia / "territorios.parquet", columns=["nivel"]).nivel.eq("departamento").sum()
    if deptos == 19:
        pytest.skip("con datos completos están los 19 departamentos")
    for estado in ("activa", "en preparación"):
        f = {**FUENTES, em.FUENTE_ID: {**FUENTES[em.FUENTE_ID], "estado": estado}}
        assert em.cargar(CARPETA, copia, f)["resultado"] == "omitida", estado


def test_con_la_geografia_completa_un_departamento_que_falta_es_un_error(entorno):
    """Con los 19 departamentos, uno que el archivo nombra y la geografía no tiene frena la carga de la fuente activa."""
    t = gpd.read_parquet(entorno / "territorios.parquet")
    otro = t[t.id == "INE-2023/departamento/07"].assign(id="INE-2023/departamento/99", codigo="99")
    pd.concat([t[t.id != "INE-2023/departamento/07"], otro]).to_parquet(entorno / "territorios.parquet")  # 19, sin Flores
    activa = {**FUENTES, em.FUENTE_ID: {**FUENTES[em.FUENTE_ID], "estado": "activa"}}
    with pytest.raises(em.ErrorCalculados, match="departamentos"):
        em.cargar(CARPETA, entorno, activa)


def test_registro_con_originales_en_el_repo():
    f = FUENTES[em.FUENTE_ID]
    assert f["carpeta_en_repo"] == "fuentes/calculados" and validar_fuente(f, "ine_ech_microdatos.yml") == []
    assert "no existe la carpeta" in " ".join(validar_fuente({**f, "carpeta_en_repo": "fuentes/nada"},
                                                             "ine_ech_microdatos.yml"))


def test_como_en_actions_se_rearma_desde_duckdb_y_queda_sin_cambios(cargado):
    # publicar.py baja las tablas y el DuckDB, pero no calculos.parquet ni las carpetas de las fuentes.
    shutil.rmtree(cargado / "fuentes")
    (cargado / "calculos.parquet").unlink()
    # Corrida semanal: ninguna fuente cambió, así que nadie llamó a combinar antes.
    assert em.cargar(CARPETA, cargado, FUENTES)["resultado"] == "sin cambios"
    assert len(pd.read_parquet(carpeta_fuente(cargado, em.FUENTE_ID) / "calculos.parquet")) == 38
    combinar(cargado, FUENTES)
    assert len(pd.read_parquet(cargado / "calculos.parquet")) == 38


def test_calculos_se_publica_en_el_release(tmp_path):
    import importlib.util
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))  # publicar.py importa gh_cli
    spec = importlib.util.spec_from_file_location("publicar", RAIZ / "scripts" / "publicar.py")
    publicar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publicar)
    salida = tmp_path / "salida"
    (salida / "web").mkdir(parents=True)
    (salida / "web" / "manifest.json").write_text("{}")
    (salida / "descargas").mkdir()
    (salida / "descargas" / "observaciones.csv").write_text("x")
    for nombre in [*publicar.TABLAS, "margenes.parquet", "observatorio.duckdb", "reporte_validacion.md"]:
        (salida / nombre).write_text("x")
    with pytest.raises(FileNotFoundError, match="calculos.parquet"):
        publicar.archivos_a_publicar(salida, tmp_path)
    (salida / "calculos.parquet").write_text("x")
    assert salida / "calculos.parquet" in publicar.archivos_a_publicar(salida, tmp_path)
    assert "calculos.parquet" not in publicar.PATRONES_BAJAR  # los releases anteriores no lo tienen


def test_csv_de_observaciones_con_metodo_y_margen_ac_i33(cargado):
    """F3.9b3 (#336): las filas calculadas traen es_calculado, método y margen; las publicadas, vacíos."""
    import geopandas as gpd
    from web import COLUMNAS_CSV, csv_observaciones

    leer = lambda t: pd.read_parquet(cargado / f"{t}.parquet")  # noqa: E731
    csv = csv_observaciones(gpd.read_parquet(cargado / "territorios.parquet"), leer("observaciones"),
                            leer("indicadores"), leer("capturas"), leer("fuentes"), leer("calculos"))
    assert csv.columns.tolist() == COLUMNAS_CSV and COLUMNAS_CSV[-3:] == ["es_calculado", "metodo", "margen_error_95"]
    calc = csv[csv.indicador.isin(em.INDICADORES)]
    assert len(calc) == 38 and (calc.es_calculado == "true").all()
    assert calc.metodo.str.contains("Kish").all() and (calc.margen_error_95 > 0).all()
    otros = csv[~csv.indicador.isin(em.INDICADORES)]
    assert (otros.es_calculado == "false").all() and (otros.metodo == "").all() and otros.margen_error_95.isna().all()


def _web(cargado, incluir_en_preparacion):
    """Lo que web.py escribe en indicadores.json, valores/departamento.json y las fichas, sin geometrías (las de los
    departamentos que completa el fixture no se pueden simplificar)."""
    import web
    t, obs, ind, cap, fue, corr, _, _ = web.preparar_tablas(cargado, incluir_en_preparacion)
    catalogo = {f["codigo"]: f for f in web.con_nombres_del_mapa(web.disponibilidad(ind, t, obs))}
    fichas = web.construir_fichas(t, obs, ind, cap, fue, corr)
    return catalogo, web.valores_por_nivel(t, obs).get("departamento", {}), fichas


def test_exportacion_para_la_app_ac_i32(cargado):
    """F3.9c1 (#339): indicadores.json marca los calculados (etiqueta y método) y cada valor calculado lleva su
    margen de error en las fichas y en los valores del mapa. Vista previa: la fuente sigue «en preparación»."""
    cat, valores, fichas = _web(cargado, True)
    for codigo in em.INDICADORES:
        f = cat[codigo]
        assert f["es_calculado"] is True and f["mapa"] is True
        assert f["etiqueta_calculo"] == "calculado por el observatorio a partir de los microdatos de la ECH (INE)"
        assert f["metodo_url"] == "/fuentes/ine_ech_microdatos"
        assert f["nombre_corto"].endswith("por departamento (calculado)") and f["familia"] == codigo
    otro = cat["pob_total"]
    assert otro["es_calculado"] is False and "etiqueta_calculo" not in otro and "metodo_url" not in otro

    calc = pd.read_parquet(cargado / "calculos.parquet")
    for r in calc.itertuples():
        codigo = r.territorio_id.rsplit("/", 1)[1]
        assert valores["margenes"][r.indicador][r.periodo][codigo] == pytest.approx(r.margen_error_95)
        assert valores["indicadores"][r.indicador][r.periodo][codigo] is not None
    # los calculados y, si la pobreza está cargada (datos completos), los que publica el INE con margen
    publicados = set(pd.read_parquet(cargado / "margenes.parquet").indicador)
    assert set(em.INDICADORES) <= set(valores["margenes"]) <= set(em.INDICADORES) | publicados

    mvd = fichas["INE-2023/departamento/01"]
    obs = [o for o in mvd["observaciones"] if o["indicador"] in em.INDICADORES]
    assert len(obs) == 2 and all(o["margen_error_95"] > 0 and "Kish" in o["metodo"] for o in obs)
    assert all("margen_error_95" not in o for o in mvd["observaciones"] if o["indicador"] not in {*em.INDICADORES, *publicados})
    assert mvd["indicadores"]["ing_hogar_medio_sagu_svl_calc"]["metodo_url"] == "/fuentes/ine_ech_microdatos"


def test_activa_llega_a_la_app(cargado):
    """F3.9c2b (#344): la fuente está activa: sin la vista previa, lo calculado llega al catálogo, a los valores del
    mapa y a las fichas de los 19 departamentos, con su margen."""
    cat, valores, fichas = _web(cargado, False)
    assert set(em.INDICADORES) <= set(cat) and set(valores["margenes"]) == set(em.INDICADORES)
    deptos = {i for i, f in fichas.items() if any(o["indicador"] in em.INDICADORES for o in f["observaciones"])}
    assert len(deptos) == 19 and all("/departamento/" in i for i in deptos)
