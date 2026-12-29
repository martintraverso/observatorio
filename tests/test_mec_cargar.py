"""F4.4 (#167): captura y carga de los anuarios del MEC (AC-E4…E7, AC-E16).

Sobre una copia de la salida del Censo (con el nivel region) y anuarios capturados desde un sitio falso armado con
los fixtures de F4.1 (2024 y 2023; 2020–2022 dan HTTP 404).
"""

from __future__ import annotations

import io
import json
import re
import shutil
import urllib.error
import zipfile
from pathlib import Path

import mec_anuario_cargar
import pandas as pd
import pytest
import yaml
from mec_anuario_captura import FUENTE_ID, capturar_anuarios
from test_ech_cargar import completar_departamentos

from comun.xlsx import _hojas

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "mec_anuario"
FUENTE = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))
URL = {a: f["url"] for a, f in FUENTE["anuarios"].items()}
PAIS = "INE-2023/pais/UY"


def sitio(archivos: dict):
    def bajar(url):
        if url not in archivos:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return archivos[url]
    return bajar


def fix(anio):
    return (FIX / f"{anio}.xlsx").read_bytes()


def con_valor(xlsx: bytes, cuadro: str, celda: str, valor: int) -> bytes:
    """El mismo anuario con una celda numérica de un cuadro cambiada (una revisión del MEC)."""
    entrada = zipfile.ZipFile(io.BytesIO(xlsx))
    hoja = next(r for n, r in _hojas(entrada).items() if n.strip() == cuadro)
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for info in entrada.infolist():
            datos = entrada.read(info.filename)
            if info.filename == hoja:
                texto, n = re.subn(rf'(<c r="{celda}"[^>]*>(?:<f>.*?</f>)?<v>)[^<]*(</v>)', rf"\g<1>{valor}\g<2>",
                                   datos.decode("utf-8"), count=1)
                assert n == 1
                datos = texto.encode("utf-8")
            z.writestr(info, datos)
    return salida.getvalue()


def ajustar(xlsx: bytes, cuadro: str, cambios: list[tuple[str, str, int]]) -> bytes:
    """Una revisión coherente del MEC: suma `delta` a la celda (fila con ese rótulo, columna) de cada cambio."""
    import mec_anuario as mec

    celdas, combinadas = mec.celdas_de(xlsx, mec.hoja_del_cuadro(xlsx, cuadro))
    filas = {rot: r for r, rot in mec.estructura(celdas, combinadas, cuadro).filas}
    for rotulo, col, delta in cambios:
        r = filas[rotulo]
        xlsx = con_valor(xlsx, cuadro, f"{col}{r}", int(celdas[(r, mec._col(col))]) + delta)
    return xlsx


def promovidos_revisados(anio: int, delta: int = 10) -> bytes:
    """II-2.2.13: Artigas gana y Canelones pierde `delta` promovidos urbanos (total y urbana): los totales del país
    y las sumas por área siguen cerrando."""
    return ajustar(fix(anio), "II-2.2.13", [("Artigas", "B", delta), ("Artigas", "C", delta),
                                            ("Canelones", "B", -delta), ("Canelones", "C", -delta)])


def preparar(salida, base: Path):
    """(crudo, salida) en `base`: copia de la salida del Censo y los anuarios 2023 y 2024 capturados."""
    copia = base / "salida"

    def ignorar(carpeta, nombres):
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, copia, ignore=ignorar)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    completar_departamentos(copia)  # el fixture del Censo trae 4 departamentos; el anuario publica los 19
    crudo = base / "crudo"
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: fix(2024)}), hoy="2026-11-23")
    return crudo, copia


@pytest.fixture
def entorno(salida, tmp_path):
    """Sin cargar todavía: para los tests que cambian los anuarios, la salida o el registro."""
    return preparar(salida, tmp_path)


@pytest.fixture(scope="module")
def cargado(salida, tmp_path_factory):
    """Ya cargado con los fixtures, una vez por módulo: solo para tests que leen y no escriben nada en (crudo, salida).
    Cada carga lleva de 15 a 40 s (más con los datos completos), y la mayoría de los tests no la cambia."""
    crudo, copia = preparar(salida, tmp_path_factory.mktemp("mec_cargado"))
    correr(crudo, copia)
    return crudo, copia


def correr(crudo, salida, *extra):
    assert mec_anuario_cargar.main([str(crudo / "mec_anuario"), "--salida", str(salida), *extra]) == 0


def tablas(salida):
    o = pd.read_parquet(salida / "observaciones.parquet")
    c = pd.read_parquet(salida / "capturas.parquet")
    c = c[c.fuente_id == FUENTE_ID]
    i = pd.read_parquet(salida / "indicadores.parquet")
    return o[o.captura_id.isin(c.id)], c, i[i.fuente_id == FUENTE_ID]


def valor(o, ind, territorio=PAIS, periodo="2024"):
    f = o[(o.indicador == ind) & (o.territorio_id == territorio) & (o.periodo == periodo)]
    assert len(f) == 1, (ind, territorio, periodo)
    return f.valor.iloc[0]


def test_ac_e4_cada_anio_es_una_captura_guardada_sin_cambios(cargado):
    crudo, salida = cargado
    assert (crudo / "mec_anuario" / "2024.xlsx").read_bytes() == fix(2024)
    registro = json.loads((crudo / "mec_anuario" / "capturas.json").read_text(encoding="utf-8"))
    por_anio = {c["codigo"]: c for c in registro["capturas"]}
    assert set(por_anio) == {"2023", "2024"}
    assert por_anio["2024"]["url"] == URL[2024] and por_anio["2024"]["descargado"] == "2026-11-23"
    o, c, _ = tablas(salida)
    assert set(c.url) == {URL[2023], URL[2024]} and c.vigente.all()
    assert set(o.periodo) >= {"2023", "2024"}


def test_ac_e5_un_anio_con_error_se_reporta_y_los_demas_se_cargan(entorno):
    crudo, salida = entorno
    correr(crudo, salida)
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "## Educación (MEC" in reporte
    assert "**2020**" in reporte and "404" in reporte
    o, _, _ = tablas(salida)
    assert valor(o, "edu_ii_2_2_1_total") == 284944 and valor(o, "edu_ii_2_2_1_total", periodo="2023") == 287805


def test_ac_e6_sin_cambios_no_recarga_y_una_revision_reemplaza_su_anio(entorno):
    crudo, salida = entorno
    correr(crudo, salida)
    assert mec_anuario_cargar.cargar(crudo, salida, mec_anuario_cargar.cargar_fuentes(RAIZ / "fuentes"))["resultado"] == "sin cambios"
    revisado = promovidos_revisados(2024)  # Artigas +10 promovidos, Canelones −10
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: revisado}), hoy="2026-11-30")
    antes = valor(tablas(salida)[0], "edu_ii_2_2_13_rendimiento_escolar_promovidos_total", "INE-2023/departamento/02")
    correr(crudo, salida)
    o, c, _ = tablas(salida)
    assert valor(o, "edu_ii_2_2_13_rendimiento_escolar_promovidos_total", "INE-2023/departamento/02") == antes + 10
    assert len(c) == 3 and c.vigente.sum() == 2  # la captura anterior de 2024 queda, no vigente
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert re.search(r"Cambios: \d+ valores cambiaron", reporte) and "el cambio más grande" in reporte


def test_ac_e7_la_serie_sale_del_ultimo_anuario_y_una_diferencia_es_advertencia(entorno):
    crudo, salida = entorno
    import mec_anuario as mec

    xlsx = fix(2024)
    hoja = next(h for h in mec.nombres_de_hojas(xlsx) if h.startswith(mec.SERIE))
    filas, _ = mec.leer_hoja(xlsx, hoja)
    r = next(r for r, cols in filas.items() if any(isinstance(v, str) and v.strip() == "Primaria Común" for v in cols.values()))
    c = next(c for c, v in filas[max(k for k in filas if k < r and any(v == 2024.0 for v in filas[k].values()))].items() if v == 2024.0)
    revisado = con_valor(xlsx, hoja.strip(), f"{mec.letra(c)}{r}", 284000)  # la serie ya no coincide con el cuadro
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: revisado}), hoy="2026-11-30")
    correr(crudo, salida)
    o, _, _ = tablas(salida)
    serie = "edu_serie_total_educacion_primaria_primaria_comun"
    assert valor(o, serie) == 284000 and valor(o, "edu_ii_2_2_1_total") == 284944  # se guardan los dos
    assert valor(o, serie, periodo="2002") > 0 and valor(o, "edu_serie_total_sistema") == 1042564
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "2024: la serie nacional dice 284.000 y edu_ii_2_2_1_total dice 284.944" in reporte


def test_ac_e16_tasas_derivadas(cargado):
    crudo, salida = cargado
    o, _, i = tablas(salida)
    tasa = "edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total"
    assert round(valor(o, tasa), 2) == 97.97  # 232.567 / (232.567 + 4.818)
    fila = i.set_index("codigo").loc[tasa]
    assert fila.es_derivado and fila.unidad == "%" and "promovidos" in fila.formula
    assert round(valor(o, "edu_ii_2_2_1_pct_privada"), 2) == round(47559 / 284944 * 100, 2)
    publicados = i[~i.es_derivado]
    assert (publicados.formula == "").all() and set(publicados.unidad) <= {"estudiantes", "establecimientos", "docentes", "grupos", "alumnos por grupo", "horas docentes",
                                                                         "cursos", "horas", "funcionarios"}  # #225, #233, #300 (COCAP)


def test_resto_del_pais_va_a_la_region_interior(cargado):
    crudo, salida = cargado
    o, _, _ = tablas(salida)
    assert valor(o, "edu_ii_2_2_1_total", "INE-2023/region/interior") == 182762


def test_ac_e16_sin_uno_de_los_dos_no_hay_tasa():
    obs = pd.DataFrame([
        {"indicador": "edu_ii_2_2_13_x_promovidos_total", "territorio_id": PAIS, "periodo": "2024", "valor": 90,
         "codigo_cuadro": "II-2.2.13"},
        {"indicador": "edu_ii_2_2_13_x_no_promovidos_total", "territorio_id": PAIS, "periodo": "2024", "valor": 10,
         "codigo_cuadro": "II-2.2.13"},
        {"indicador": "edu_ii_2_2_13_x_no_promovidos_rural", "territorio_id": PAIS, "periodo": "2024", "valor": 3,
         "codigo_cuadro": "II-2.2.13"},  # sin «promovidos rural»: no hay tasa
    ])
    d, formulas = mec_anuario_cargar.derivados(obs)
    assert d.set_index("indicador").valor.to_dict() == {"edu_ii_2_2_13_x_tasa_promocion_total": 90.0}


def test_ac_e6_una_revision_solo_parsea_el_anio_que_cambio(entorno, monkeypatch):
    crudo, salida = entorno
    correr(crudo, salida)
    revisado = promovidos_revisados(2024)
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: revisado}), hoy="2026-11-30")
    leidos = []
    original = mec_anuario_cargar.leer_anuario
    monkeypatch.setattr(mec_anuario_cargar, "leer_anuario", lambda x, a, *r: leidos.append(a) or original(x, a, *r))
    r = mec_anuario_cargar.cargar(crudo, salida, mec_anuario_cargar.cargar_fuentes(RAIZ / "fuentes"))
    assert leidos == [2024] and r["parseadas"] == 1
    o, _, i = tablas(salida)
    assert valor(o, "edu_ii_2_2_1_total", periodo="2023") == 287805  # 2023 sigue, tomado de lo publicado
    assert i.set_index("codigo").loc["edu_ii_2_2_13_rendimiento_escolar_promovidos_total"].nota  # nota conservada


def test_ac_e6_una_revision_de_un_anio_viejo_deja_el_catalogo_como_una_carga_completa(entorno, tmp_path):
    crudo, salida = entorno
    correr(crudo, salida)
    revisado = promovidos_revisados(2023)
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: revisado, URL[2024]: fix(2024)}), hoy="2026-11-30")
    copia = tmp_path / "forzada"
    shutil.copytree(salida, copia)
    correr(crudo, salida)  # solo parsea 2023
    correr(crudo, copia, "--forzar")  # parsea todo
    _, _, incremental = tablas(salida)
    _, _, completa = tablas(copia)
    cols = ["codigo", "nombre", "unidad", "nota", "es_derivado", "formula"]
    pd.testing.assert_frame_equal(incremental[cols].sort_values("codigo").reset_index(drop=True),
                                  completa[cols].sort_values("codigo").reset_index(drop=True))


# ---------------------------------------------------------------- F4.5a (#188): controles (AC-E17…E22, E24)

def test_ac_e24_la_seccion_tiene_controles_cuadros_y_ultimos_valores(cargado):
    crudo, salida = cargado
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    for texto in ("### Controles (AC-E17…AC-E22)", "| AC-E17 Montevideo + 18 departamentos = TOTAL | OK |",
                  "| AC-E19 Desgloses", "| AC-E20 ", "| AC-E21 ", "AC-E22", "### Cuadros (AC-E24)",
                  "Mapeados y cargados (ola 1):", "### Últimos valores", "| Matrícula de primaria común (II-2.2.1) | 2024 | 284.944 | 102.182 |"):
        assert texto in reporte, texto
    # una excepción de la fuente va como advertencia, con su motivo
    assert "II-4.2.13 2023" in reporte and "no es la suma de los departamentos" in reporte
    # #301 (AC-E24/E33): II-7.2.8 se carga aparte (serie por institución), no figura como «sin carga»
    assert "+ 1 aparte (II-7.2.8)" in reporte and "Listados sin carga: 0." in reporte
    assert "II-7.2.8 2024" not in reporte


def test_ac_e17_un_departamento_que_no_cierra_frena_la_carga(entorno):
    crudo, salida = entorno
    correr(crudo, salida)
    antes = (salida / "observaciones.parquet").read_bytes()
    roto = con_valor(fix(2024), "II-2.2.1", "B12", 7300)  # Artigas sube y el TOTAL no
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: roto}), hoy="2026-11-30")
    with pytest.raises(mec_anuario_cargar.ErrorCarga, match="AC-E17"):
        mec_anuario_cargar.cargar(crudo, salida, mec_anuario_cargar.cargar_fuentes(RAIZ / "fuentes"))
    assert (salida / "observaciones.parquet").read_bytes() == antes  # no se publicó nada


def test_ac_e18_un_resto_del_pais_que_no_cierra_saltea_solo_esa_fila(entorno):
    crudo, salida = entorno
    roto = ajustar(fix(2024), "II-2.2.18", [("RESTO DEL PAÍS", "B", -82)])  # 4.182 → 4.100 ≠ 6.981 − 2.799
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: roto}), hoy="2026-11-30")
    correr(crudo, salida)
    o, _, _ = tablas(salida)
    interior, ind = "INE-2023/region/interior", "edu_ii_2_2_18_asistencia_insuficiente_solo_1_er_ano"
    assert o[(o.indicador == ind) & (o.territorio_id == interior) & (o.periodo == "2024")].empty
    assert valor(o, "edu_ii_2_2_18_asistencia_insuficiente_1_o_a_6_o_anos", interior) == 24194  # las demás columnas siguen
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Resto del país 4100 ≠ 6981 − 2799; no se carga la fila del Interior" in reporte


@pytest.mark.parametrize("grupos, promedio, salteadas", [
    ((900, 300, 600), (25.0, 27.0, 24.0), set()),  # cierran: el conteo es país − Montevideo y el promedio queda entre
    ((900, 300, 590), (25.0, 27.0, 24.0), {"grupos"}),  # la categoría del Interior no es país − Montevideo
    ((900, 300, 600), (25.0, 27.0, 26.0), {"promedio"}),  # el promedio del país no queda entre los otros dos
])
def test_ac_e18_tambien_en_las_categorias_y_los_promedios_no_se_restan(grupos, promedio, salteadas):
    """#245: las categorías del Interior de un cuadro B (II-3.4.1) también son país − Montevideo; un promedio
    (`no_aditivos`) no se resta, pero el del país tiene que quedar entre el de Montevideo y el del Interior."""
    import mec_anuario_controles as mc

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    base = "edu_ii_3_4_1_forma_de_administracion_"
    ids = {"grupos": base + "grupos_en_educacion_media_basica_general__diurna",
           "promedio": base + "promedio_alumnos_por_grupo_de_media_basica__diurna"}
    terr = (PAIS, "INE-2023/departamento/01", "INE-2023/region/interior")
    obs = pd.DataFrame([{"indicador": ids[k], "territorio_id": t, "periodo": "2024", "valor": v}
                        for k, vs in (("grupos", grupos), ("promedio", promedio)) for t, v in zip(terr, vs)])
    r = mc.controles(obs, FUENTE, manual, set())
    assert r.region_salteada == {(ids[k], "2024") for k in salteadas}
    assert len([a for a in r.advertencias if a.startswith("AC-E18")]) == len(salteadas)


def test_ac_e18_una_categoria_del_interior_salteada_no_frena_las_particiones():
    """#245 (revisión): la categoría del Interior que AC-E18 saltea tampoco la suma AC-E19 (pública + privada = total,
    diurna + cuarto turno = pública): se saltea y se reporta, y la carga sigue."""
    import mec_anuario_controles as mc

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    base = "edu_ii_3_4_1_forma_de_administracion_grupos_en_educacion_media_basica_general__"
    valores = {"total": (900, 300, 600), "media_basica_publica": (700, 200, 490), "media_basica_privada": (200, 100, 100),
               "diurna": (600, 150, 450), "cuarto_turno": (100, 50, 50)}  # el Interior público: 490 ≠ 700 − 200
    terr = (PAIS, "INE-2023/departamento/01", "INE-2023/region/interior")
    obs = pd.DataFrame([{"indicador": base + c, "territorio_id": t, "periodo": "2024", "valor": v}
                        for c, vs in valores.items() for t, v in zip(terr, vs)])
    r = mc.controles(obs, FUENTE, manual, set())
    assert r.region_salteada == {(base + "media_basica_publica", "2024")}
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E19")], r.controles.fallas
    # sin la salteada, las particiones del país y de Montevideo se siguen probando: una que no cierra frena
    r = mc.controles(obs.assign(valor=obs.valor.where(~((obs.indicador == base + "diurna") & (obs.territorio_id == PAIS)), 601)),
                     FUENTE, manual, set())
    assert [f for f in r.controles.fallas if f["control"].startswith("AC-E19")]
    # sin particiones declaradas, la de siempre (total = todas las categorías) no se prueba en el Interior incompleto
    sin = {**manual, "particiones": {k: v for k, v in manual["particiones"].items() if k != "II-3.4.1"}}
    planos = {"total": (900, 300, 600), "media_basica_publica": (700, 200, 500), "media_basica_privada": (200, 100, 90)}
    r = mc.controles(pd.DataFrame([{"indicador": base + c, "territorio_id": t, "periodo": "2024", "valor": v}
                                   for c, vs in planos.items() for t, v in zip(terr, vs)]), FUENTE, sin, set())
    assert r.region_salteada == {(base + "media_basica_privada", "2024")}  # 90 ≠ 200 − 100
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E19")], r.controles.fallas
    # sin el territorio del Interior, también sus categorías quedan fuera de los controles
    r = mc.controles(obs, FUENTE, manual, set(), hay_interior=False)
    assert r.region_salteada == {(base + c, "2024") for c in valores}
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E19")], r.controles.fallas


def test_ac_e20_un_conteo_negativo_frena_la_carga(entorno):
    import mec_anuario_controles as mc

    crudo, salida = entorno
    correr(crudo, salida)
    o, _, i = tablas(salida)
    o = o.copy()
    o.loc[o.index[0], "valor"] = -1
    r = mc.controles(o, FUENTE, {}, set(i[i.es_derivado].codigo))
    assert [f["control"] for f in r.controles.fallas][0].startswith("AC-E20")



def test_ac_e19_un_desglose_que_no_cierra_frena_la_carga(entorno):
    crudo, salida = entorno
    roto = ajustar(fix(2024), "II-2.2.1", [("Artigas", "F", 10), ("Canelones", "F", -10)])  # pública varones
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: roto}), hoy="2026-11-30")
    with pytest.raises(mec_anuario_cargar.ErrorCarga, match="AC-E19.*departamento/02"):
        mec_anuario_cargar.cargar(crudo, salida, mec_anuario_cargar.cargar_fuentes(RAIZ / "fuentes"))


def test_ac_e18_un_resto_del_pais_con_desglose_que_no_cierra_no_frena(entorno):
    """La fila del Interior saltada por AC-E18 tampoco la mira AC-E19 (pública = varones + mujeres)."""
    crudo, salida = entorno
    roto = ajustar(fix(2024), "II-2.2.1", [("RESTO DEL PAÍS", "E", -50)])
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: roto}), hoy="2026-11-30")
    correr(crudo, salida)
    o, _, _ = tablas(salida)
    ind = "edu_ii_2_2_1_forma_de_administracion_publica_total"
    assert o[(o.indicador == ind) & (o.territorio_id == "INE-2023/region/interior") & (o.periodo == "2024")].empty
    assert valor(o, "edu_ii_2_2_1_total", "INE-2023/region/interior") == 182762


def test_ac_e18_sin_el_territorio_interior_se_saltean_las_filas_de_region(entorno):
    import geopandas as gpd

    crudo, salida = entorno
    t = gpd.read_parquet(salida / "territorios.parquet")
    t[t.id != "INE-2023/region/interior"].to_parquet(salida / "territorios.parquet")
    for p in ("correspondencias",):
        c = pd.read_parquet(salida / f"{p}.parquet")
        c[(c.origen_id != "INE-2023/region/interior") & (c.destino_id != "INE-2023/region/interior")].to_parquet(salida / f"{p}.parquet")
    o = pd.read_parquet(salida / "observaciones.parquet")
    o[o.territorio_id != "INE-2023/region/interior"].to_parquet(salida / "observaciones.parquet")
    for d in (salida / "fuentes").glob("*"):  # las fuentes que publican región (ingresos) quedan sin ella
        if (d / "observaciones.parquet").exists():
            od = pd.read_parquet(d / "observaciones.parquet")
            od[od.territorio_id != "INE-2023/region/interior"].to_parquet(d / "observaciones.parquet")
        if (d / "margenes.parquet").exists():  # los márgenes de esos valores (la pobreza)
            m = pd.read_parquet(d / "margenes.parquet")
            m[m.territorio_id != "INE-2023/region/interior"].to_parquet(d / "margenes.parquet")
    correr(crudo, salida)
    o, _, _ = tablas(salida)
    assert not (o.territorio_id == "INE-2023/region/interior").any() and len(o)
    assert "no existe: se saltean" in (salida / "reporte_validacion.md").read_text(encoding="utf-8")


def test_ac_e21_un_territorio_sin_valor_ni_sin_dato_frena():
    import mec_anuario as mec
    import mec_anuario_controles as mc
    e = FUENTE["cuadros"]["II-2.2.1"]
    c = mec.parsear_cuadro(fix(2024), "II-2.2.1", 2024, e["mapeo"][2024], "A")
    sin_colonia = c.datos[~((c.datos.indicador == "edu_ii_2_2_1_total") & (c.datos.territorio_id == "INE-2023/departamento/05"))]
    fuente = {"cuadros": {"II-2.2.1": e}}
    ok = mc.controles(c.datos, fuente, {}, set(), set(c.sin_dato_claves), {"2024"})
    assert not ok.controles.fallas
    r = mc.controles(sin_colonia, fuente, {}, set(), set(c.sin_dato_claves), {"2024"})
    assert [f["control"] for f in r.controles.fallas if f["control"].startswith("AC-E21")]
    # publicado sin dato («s/d»): no es una falla
    r = mc.controles(sin_colonia, fuente, {}, set(), set(c.sin_dato_claves) | {("edu_ii_2_2_1_total", "INE-2023/departamento/05", "2024")}, {"2024"})
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E21")]


def test_ac_e22_y_e24_en_una_corrida_sin_cambios(entorno):
    crudo, salida = entorno
    correr(crudo, salida)
    correr(crudo, salida)  # sin cambios: el reporte igual trae controles, cuadros y últimos valores
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Sin capturas nuevas" in reporte and "### Controles (AC-E17…AC-E22)" in reporte and "### Últimos valores" in reporte
    assert re.search(r"AC-E22, advertencia\): \d+ \(en \d+ indicadores\)", reporte)
    assert re.search(r"^- `edu_[^`]+`, [^,]+, 2023 → 2024: ", reporte, re.M)
    assert "Faltantes: 0." in reporte


def test_196_ii_3_2_10_2024_no_se_carga_y_el_control_lo_atrapa_si_vuelve():
    """#196: en el archivo 2024 de II-3.2.10, el TOTAL y «Articulación» son iguales en todas las filas y «EBI» los
    repite en el Interior. El cuadro-año no se carga (mantenedor); si un anuario vuelve a publicar un total que no es
    la suma de los tipos de curso, AC-E19 (`desgloses_extra`) frena la carga."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    e = FUENTE["cuadros"]["II-3.2.10"]
    assert e["mapeo"][2024] is None and "Articulación" in e["sin_cargar"][2024]
    assert e["mapeo"][2023]  # los demás años siguen
    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    # el mapeo de 2024 como sería sin la decisión (una columna por ruta): el control lo frena
    xlsx = fix(2024)
    celdas, combinadas = mec.celdas_de(xlsx, mec.hoja_del_cuadro(xlsx, "II-3.2.10"))
    est = mec.estructura(celdas, combinadas, "II-3.2.10")
    m24 = [{"col": mec.letra(c), "ruta": r, "id": f"edu_ii_3_2_10_{mec.slug(r)}"} for c, r in sorted(est.rutas.items())]
    c = mec.parsear_cuadro(xlsx, "II-3.2.10", 2024, m24, "A")
    fuente = {"cuadros": {"II-3.2.10": {**e, "mapeo": {**e["mapeo"], 2024: m24}}}}
    r = mc.controles(c.datos, fuente, manual, set(), set(c.sin_dato_claves), {"2024"})
    assert any(f["control"].startswith("AC-E19") and "II-3.2.10" in f["detalle"] for f in r.controles.fallas)


def test_213_titulos_y_tasas_con_la_ortografia_del_archivo():
    """#213: el título conserva sus siglas; la tasa se nombra con el nivel del título y la apertura de su «promovidos»."""
    from mec_anuario_cargar import legible, nombre_tasa

    assert legible("ESTUDIANTES MATRICULADOS DE LA DGEIP POR SEXO") == "Estudiantes matriculados de la DGEIP por sexo"
    e = {"titulo": "RENDIMIENTO ESCOLAR EN EDUCACIÓN PRIMARIA COMÚN PÚBLICA POR ÁREA DEMOGRÁFICA SEGÚN DEPARTAMENTO"}
    assert nombre_tasa("II-2.2.13", e, "RENDIMIENTO ESCOLAR/PROMOVIDOS/ÁREA DEMOGRÁFICA/Rural") == (
        "Tasa de promoción en educación primaria común pública — área demográfica · rural")
    assert nombre_tasa("II-2.2.13", e, "RENDIMIENTO ESCOLAR/PROMOVIDOS/TOTAL") == "Tasa de promoción en educación primaria común pública"
    assert nombre_tasa("II-3.2.1", {"titulo": "X EN EDUCACIÓN MEDIA BÁSICA POR GRADO"}, "GRADO/PRIMERO/RENDIMIENTO/Promovido",
                       "1 año") == "Tasa de promoción en educación media básica — grado · primero; 1 año"
    # sin emparejar dimensión y valor (II-3.2.11: «PRIVADA/…/SEXO/Mujer» no es «privada sexo, mujer»)
    e11 = {"titulo": "RENDIMIENTO EDUCATIVO EN EDUCACIÓN MEDIA BÁSICA GENERAL POR FORMA DE ADMINISTRACIÓN"}
    assert nombre_tasa("II-3.2.11", e11, "PRIVADA/RENDIMIENTO/Promovido/SEXO/Mujer") == (
        "Tasa de promoción en educación media básica general — privada · sexo · mujer")
    # una letra (M, V) y las siglas con puntos quedan como en el archivo
    e15 = {"titulo": "RENDIMIENTO ESCOLAR EN EDUCACIÓN PRIMARIA COMÚN PRIVADA POR SEXO SEGÚN DEPARTAMENTO"}
    assert nombre_tasa("II-2.2.15", e15, "RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/M").endswith("— sexo · M")
    assert legible("C.B.T. AGRARIO", False) == "C.B.T. agrario" and legible("E. M. P. ESPECIALIZACIÓN", False) == "E. M. P. especialización"


def test_213_ninguna_tasa_repite_nombre_en_su_cuadro(cargado):
    """#213: con la carga de los fixtures, dos tasas calculadas del mismo cuadro nunca se llaman igual, y ningún nombre
    queda con el código del cuadro en lugar del nivel (el formato viejo «Tasa de promoción (II-…)»)."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet")
    t = i[i.es_derivado & i.nombre.str.startswith("Tasa de promoción")]
    assert len(t) > 0
    assert not t.nombre.str.contains(r"\(II-").any()
    cuadro = t.columna_origen.str.extract(r"Cuadro (II-[\d.]+)")[0]
    repetidos = t.assign(c=cuadro).groupby(["c", "nombre"]).size()
    assert (repetidos == 1).all(), repetidos[repetidos > 1].head().to_dict()
    # #214: van juntas en la lista del mapa: tampoco se repiten entre cuadros (II-2.2.13 y II-2.2.14, por área y por sexo)
    assert not t.nombre.duplicated().any(), t[t.nombre.duplicated(keep=False)].nombre.head().tolist()


def test_225_los_promedios_se_cargan_con_su_unidad_y_sin_sumarlos(cargado):
    """#225 (mantenedor): el «promedio de alumnos por grupo» de II-3.4.1 y II-4.4.1 se carga como valor publicado, con
    su unidad, y queda fuera del control de sumas (AC-E19); los grupos sí cierran con sus `particiones`."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    prom = i[i.index.str.startswith(("edu_ii_3_4_1_", "edu_ii_4_4_1_")) & i.index.str.contains("promedio")]
    grupos = i[i.index.str.startswith(("edu_ii_3_4_1_", "edu_ii_4_4_1_")) & ~i.index.str.contains("promedio")]
    assert len(prom) > 0 and (prom.unidad == "alumnos por grupo").all()
    assert len(grupos) > 0 and (grupos.unidad == "grupos").all()


def test_233_el_desglose_de_columnas_se_prueba_en_cada_fila_de_un_cuadro_b():
    """#233: en los cuadros B y C cada valor lleva su categoría (`__fila`); AC-E19 prueba el desglose de columnas
    (TOTAL = varones + mujeres + sin dato) en cada fila. Antes no se probaba nunca en esos cuadros."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    e = FUENTE["cuadros"]["II-1.2.5"]
    c = mec.parsear_cuadro(fix(2024), "II-1.2.5", 2024, e["mapeo"][2024], "B")
    fuente = {"cuadros": {"II-1.2.5": e}}
    r = mc.controles(c.datos, fuente, manual, set(), set(), {"2024"})
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E19")]  # cierra con `desgloses_extra`
    roto = c.datos.copy()
    k = roto.index[roto.indicador.eq("edu_ii_1_2_5_sexo_v__3_anos")][0]
    roto.loc[k, "valor"] = roto.loc[k, "valor"] + 5
    r = mc.controles(roto, fuente, manual, set(), set(), {"2024"})
    assert any(f["control"].startswith("AC-E19") and "II-1.2.5" in f["detalle"] and "[3_anos]" in f["detalle"]
               for f in r.controles.fallas)


def test_233_las_horas_por_asignatura_de_2020_y_2021_no_se_cargan():
    """#233 (mantenedor): de II-3.3.1 e II-4.3.1, las horas por asignatura de 2020 y 2021 no se cargan; sí el total de
    horas, los docentes por asignatura y las horas de los demás años."""
    from mec_anuario_cargar import quitar_sin_cargar, regla_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    reglas = manual["observaciones_sin_cargar"]
    cuadro_de = {"edu_ii_3_3_1_total_horas": "II-3.3.1", "edu_ii_3_3_1_total_docentes": "II-3.3.1"}
    obs = pd.DataFrame([
        {"indicador": "edu_ii_3_3_1_total_horas__biologia", "periodo": "2020", "valor": 1},
        {"indicador": "edu_ii_3_3_1_total_horas__biologia", "periodo": "2021", "valor": 1},
        {"indicador": "edu_ii_3_3_1_total_horas__biologia", "periodo": "2022", "valor": 1},
        {"indicador": "edu_ii_3_3_1_total_horas__total", "periodo": "2020", "valor": 1},
        {"indicador": "edu_ii_3_3_1_total_docentes__biologia", "periodo": "2020", "valor": 1},
    ])
    quedan = quitar_sin_cargar(obs, reglas, cuadro_de)
    assert set(zip(quedan.indicador, quedan.periodo)) == {
        ("edu_ii_3_3_1_total_horas__biologia", "2022"), ("edu_ii_3_3_1_total_horas__total", "2020"),
        ("edu_ii_3_3_1_total_docentes__biologia", "2020")}
    assert regla_sin_cargar(reglas, "II-3.3.1", "edu_ii_3_3_1_total_horas__biologia")["motivo"].startswith("Las horas")
    assert regla_sin_cargar(reglas, "II-3.3.1", "edu_ii_3_3_1_total_horas__total") is None


def test_233_las_horas_van_con_su_unidad(cargado):
    """#233: las columnas de horas de II-3.3.1 e II-4.3.1 tienen la unidad «horas docentes»; los docentes, «docentes»."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    d = i[i.index.str.startswith(("edu_ii_3_3_1_", "edu_ii_4_3_1_"))]
    assert len(d) and (d[d.index.str.contains("horas")].unidad == "horas docentes").all()
    assert (d[~d.index.str.contains("horas")].unidad == "docentes").all()


def test_233_con_genero_el_total_es_varones_mujeres_y_trans():
    """#233 (revisión): con el encabezado GÉNERO (II-3.3.2 2023–, II-4.3.2 2024–), AC-E19 prueba en cada fila TOTAL =
    varones + mujeres + trans (`desgloses_extra`); II-4.3.2 2024 queda con sus dos filas exceptuadas, con su motivo."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    e = FUENTE["cuadros"]["II-4.3.2"]
    c = mec.parsear_cuadro(fix(2024), "II-4.3.2", 2024, e["mapeo"][2024], "B")
    r = mc.controles(c.datos, {"cuadros": {"II-4.3.2": e}}, manual, set(), set(), {"2024"})
    assert not [f for f in r.controles.fallas if f["control"].startswith("AC-E19")]
    exceptuadas = [a for a in r.advertencias if a.startswith("II-4.3.2 2024")]
    for fila in ("[educacion_media_superior]", "[educacion_media_tecnologica]"):  # las dos sin el docente trans
        assert any(fila in a and "trans" in a for a in exceptuadas), r.advertencias
    # sin la excepción, el control las atrapa
    sin = {**manual, "controles_excepciones": {}}
    r = mc.controles(c.datos, {"cuadros": {"II-4.3.2": e}}, sin, set(), set(), {"2024"})
    falla = next(f for f in r.controles.fallas if f["control"].startswith("AC-E19"))
    assert "[educacion_media_superior]" in falla["detalle"] or "[educacion_media_tecnologica]" in falla["detalle"]


def test_173_las_horas_de_2020_de_ii_6_3_1_no_se_cargan():
    """#173 (mantenedor, 2.a): las horas de II-6.3.1 en 2020 (0 en los totales, «s/d» en el resto) no se cargan; los
    docentes de 2020 y las horas de los demás años, sí."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    cuadro_de = {"edu_ii_6_3_1_cantidad_de_horas": "II-6.3.1", "edu_ii_6_3_1_cantidad_de_docentes": "II-6.3.1"}
    obs = pd.DataFrame([
        {"indicador": "edu_ii_6_3_1_cantidad_de_horas", "periodo": "2020", "valor": 0},
        {"indicador": "edu_ii_6_3_1_cantidad_de_horas", "periodo": "2021", "valor": 10265.5},
        {"indicador": "edu_ii_6_3_1_cantidad_de_docentes", "periodo": "2020", "valor": 2869},
    ])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert set(zip(quedan.indicador, quedan.periodo)) == {("edu_ii_6_3_1_cantidad_de_horas", "2021"),
                                                          ("edu_ii_6_3_1_cantidad_de_docentes", "2020")}


def test_173_ii_6_unidades_y_nota_del_origen_geografico(cargado):
    """#173: matrícula en estudiantes y horas en horas docentes; II-6.3.3 lleva la nota del mantenedor (4.a)."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    assert i.at["edu_ii_6_1_1_total", "unidad"] == "estudiantes" and i.at["edu_ii_6_1_1_docentes", "unidad"] == "docentes"
    assert i.at["edu_ii_6_3_1_cantidad_de_horas", "unidad"] == "horas docentes"
    assert i.at["edu_ii_6_2_1_total_matr", "unidad"] == "estudiantes"
    assert "coinciden con los del departamento donde se estudia" in i.at["edu_ii_6_3_3_estudiantes_ingresados", "nota"]


def test_241_el_cero_de_la_udelar_sin_dato_no_se_carga_y_cuenta_como_sin_dato():
    """#241 (mantenedor): la matrícula de posgrado de Salto 2023 (0: la UdelaR, su única oferta, sin dato) no se carga y
    queda como publicada sin dato (AC-E21); los demás territorios y años, sí. El 0 de Rocha 2024 es del IPES, publicado
    0 en total y por sexo: es un dato y se carga."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    cuadro_de = {"edu_ii_7_1_2_matricula_total": "II-7.1.2"}
    obs = pd.DataFrame([
        {"indicador": "edu_ii_7_1_2_matricula_total", "territorio_id": "INE-2023/departamento/15", "periodo": "2023", "valor": 0},
        {"indicador": "edu_ii_7_1_2_matricula_total", "territorio_id": "INE-2023/departamento/15", "periodo": "2024", "valor": 3},
        {"indicador": "edu_ii_7_1_2_matricula_total", "territorio_id": "INE-2023/departamento/10", "periodo": "2023", "valor": 50},
        {"indicador": "edu_ii_7_1_2_matricula_total", "territorio_id": "INE-2023/departamento/14", "periodo": "2024", "valor": 0},
    ])
    sin_dato = set()
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de, sin_dato)
    assert len(quedan) == 3 and sin_dato == {("edu_ii_7_1_2_matricula_total", "INE-2023/departamento/15", "2023")}


def test_255_d4_por_fila_la_institucion_que_repite_el_anio_anterior_no_se_carga():
    """#255: en 2024 la UDE repite su dato de 2023 (pie) y en 2023 el Crandon el de 2022: esa institución no se carga
    ese año (`categorias` en `observaciones_sin_cargar`); las demás, y la misma institución otro año, sí."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    cuadro_de = {"edu_ii_7_2_2_ingreso_total": "II-7.2.2"}
    obs = pd.DataFrame([
        {"indicador": "edu_ii_7_2_2_ingreso_total__universidad_de_la_empresa", "territorio_id": "INE-2023/pais/UY", "periodo": "2024", "valor": 855},
        {"indicador": "edu_ii_7_2_2_ingreso_total__universidad_de_la_empresa", "territorio_id": "INE-2023/pais/UY", "periodo": "2023", "valor": 855},
        {"indicador": "edu_ii_7_2_2_ingreso_total__ucu", "territorio_id": "INE-2023/pais/UY", "periodo": "2024", "valor": 1694},
    ])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert sorted(zip(quedan.indicador.str.split("__").str[1], quedan.periodo)) == [("ucu", "2024"), ("universidad_de_la_empresa", "2023")]
    # #255 (revisión): el 0 de 2020 de la Fundación Politécnico, con el sexo «s/d», no es un dato (como #173 y #241)
    cuadro_de = {"edu_ii_7_2_3_matricula_total": "II-7.2.3"}
    obs = pd.DataFrame([
        {"indicador": f"edu_ii_7_2_3_matricula_total__{c}", "territorio_id": "INE-2023/pais/UY", "periodo": p, "valor": v}
        for c, p, v in (("fundacion_politecnico_de_punta_del_este", "2020", 0), ("inst_metodista_univ_crandon", "2023", 23),
                        ("inst_metodista_univ_crandon", "2022", 23), ("inst_univ_cediiap", "2020", 18))])
    sin_dato = set()
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de, sin_dato)
    assert sorted(zip(quedan.indicador.str.split("__").str[1], quedan.periodo)) == [
        ("inst_metodista_univ_crandon", "2022"), ("inst_univ_cediiap", "2020")]
    assert ("edu_ii_7_2_3_matricula_total__fundacion_politecnico_de_punta_del_este", "INE-2023/pais/UY", "2020") in sin_dato


def test_268_el_origen_de_la_udelar_no_se_carga():
    """#268 (mantenedor en #243, 1.a): el origen de la UdelaR no se carga en ningún año (es un reparto estimado); su
    total y el origen de las demás instituciones, sí."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    base = "edu_ii_7_2_4_origen_de_los_estudiantes_montevideo"
    cuadro_de = {base: "II-7.2.4", "edu_ii_7_2_4_total": "II-7.2.4"}
    obs = pd.DataFrame([{"indicador": i, "territorio_id": "INE-2023/pais/UY", "periodo": p, "valor": 1} for i, p in (
        (f"{base}__udelar_ingresados_grado", "2024"), (f"{base}__udelar_matricula_posgrado", "2020"),
        (f"{base}__ucu_ingresados_grado", "2024"), ("edu_ii_7_2_4_total__udelar_ingresados_grado", "2024"))])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert sorted(quedan.indicador) == [f"{base}__ucu_ingresados_grado", "edu_ii_7_2_4_total__udelar_ingresados_grado"]
    # revisión del PR #271: el origen del posgrado de la UCU de 2022–2023 (residencia, mantenedor) y la UDE 2024 y el
    # Crandon 2023 (D4: repiten el año anterior) tampoco se cargan; la nota del indicador lo explica
    obs = pd.DataFrame([{"indicador": i, "territorio_id": "INE-2023/pais/UY", "periodo": p, "valor": 1} for i, p in (
        (f"{base}__ucu_matricula_posgrado", "2023"), (f"{base}__ucu_matricula_posgrado", "2024"),
        ("edu_ii_7_2_4_total__universidad_de_la_empresa_matricula_grado", "2024"),
        ("edu_ii_7_2_4_total__universidad_de_la_empresa_matricula_grado", "2023"),
        ("edu_ii_7_2_4_total__inst_metodista_univ_crandon_matricula_grado", "2023"))])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert sorted(zip(quedan.indicador.str.split("__").str[1], quedan.periodo)) == [
        ("ucu_matricula_posgrado", "2024"), ("universidad_de_la_empresa_matricula_grado", "2023")]
    assert "UdelaR" in manual["notas_indicador"]["edu_ii_7_2_4_total"]
    assert manual["notas_indicador"][base] == manual["notas_indicador"]["edu_ii_7_2_4_total"]


def test_269_ii_7_2_8_sale_del_anuario_mas_reciente_y_la_udelar_desde_2018(cargado):
    """#269: la serie por institución se carga solo del anuario más reciente (como la serie nacional, mantenedor en
    #243). La UdelaR y los totales que la incluyen, desde 2018 (antes es una proyección, mantenedor); las demás
    instituciones, la serie entera; la UDE de 2024 repite 2023 y no se carga (D4)."""
    _, salida = cargado
    o, c, i = tablas(salida)
    s = o[o.indicador.str.startswith("edu_ii_7_2_8_")]
    assert set(s.captura_id) == {c.sort_values("archivo").id.iloc[-1]} and set(s.territorio_id) == {"INE-2023/pais/UY"}
    por = s.groupby(s.indicador.str.split("__").str[1]).periodo.agg(["min", "max"])
    for cat in ("udelar", "universidades_publicas", "total_universidades", "total"):
        assert por.loc[cat, "min"] == "2018", cat
    assert por.loc["univ_ort_uruguay", "min"] == "2000" and por.loc["univ_de_la_empresa", "max"] == "2023"
    nota = i.set_index("codigo").loc["edu_ii_7_2_8_matricula__udelar", "nota"]
    assert "Serie del anuario más reciente." in nota and "desde 2018" in nota


def test_269_control_de_la_serie_por_institucion():
    """#269 (revisión): AC-E19 en II-7.2.8. Cada subtotal es la suma de sus instituciones; «no corresponde» (n/c,
    celda vacía) cuenta 0, y un año al que le falta otro componente (s/d, D4) no se prueba. Una diferencia falla salvo
    excepción de la fuente."""
    from mec_anuario_controles import Excepciones, Resultado, control_serie_instituciones

    def obs(filas):
        return pd.DataFrame([{"indicador": f"edu_ii_7_2_8_matricula__{c}", "territorio_id": "INE-2023/pais/UY", "periodo": p,
                              "valor": v} for c, p, v in filas])
    manual = {"serie_instituciones": {"particiones": {"priv": ["a", "b"]}}}
    res = Resultado()
    control_serie_instituciones(obs([("priv", "2010", 5), ("a", "2010", 5), ("priv", "2011", 9), ("a", "2011", 4),
                                     ("priv", "2012", 7), ("a", "2012", 3), ("b", "2012", 4)]),
                                manual, res, Excepciones(manual), {("b", "2010")})
    assert res.controles.fallas == []  # 2010: b no corresponde (0); 2011: b sin dato, no se prueba; 2012: 3 + 4
    res = Resultado()
    control_serie_instituciones(obs([("priv", "2012", 8), ("a", "2012", 3), ("b", "2012", 4)]), manual, res, Excepciones(manual), set())
    assert len(res.controles.fallas) == 1
    manual["controles_excepciones"] = {"AC-E19": {"II-7.2.8": {2012: {"motivo": "del archivo", "indicadores": ["edu_ii_7_2_8_matricula__priv"]}}}}
    res = Resultado()
    control_serie_instituciones(obs([("priv", "2012", 8), ("a", "2012", 3), ("b", "2012", 4)]), manual, res, Excepciones(manual), set())
    assert res.controles.fallas == [] and any("del archivo" in a for a in res.advertencias)


def test_256_la_matricula_del_total_de_universidades_publicas_no_se_carga():
    """#256 (mantenedor): en II-7.2.5 la matrícula de la UdelaR es «s/d» todos los años, así que la del TOTAL es solo la
    UTEC: no se carga (la de la UTEC sí, y el ingreso del TOTAL también). En II-7.2.6 la UDE de 2024 repite 2023 (D4)."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    cuadro_de = {"edu_ii_7_2_5_matricula_total": "II-7.2.5", "edu_ii_7_2_5_matricula_sexo_v": "II-7.2.5",
                 "edu_ii_7_2_5_ingreso_total": "II-7.2.5", "edu_ii_7_2_6_ingreso_total": "II-7.2.6"}
    obs = pd.DataFrame([
        {"indicador": i, "territorio_id": "INE-2023/pais/UY", "periodo": p, "valor": v}
        for i, p, v in (("edu_ii_7_2_5_matricula_total__total", "2024", 356), ("edu_ii_7_2_5_matricula_sexo_v__total", "2020", 116),
                        ("edu_ii_7_2_5_matricula_total__utec", "2024", 356), ("edu_ii_7_2_5_ingreso_total__total", "2024", 2783),
                        ("edu_ii_7_2_6_ingreso_total__universidad_de_la_empresa", "2024", 138),
                        ("edu_ii_7_2_6_ingreso_total__universidad_de_la_empresa", "2023", 138))])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert sorted(zip(quedan.indicador, quedan.periodo)) == [
        ("edu_ii_7_2_5_ingreso_total__total", "2024"), ("edu_ii_7_2_5_matricula_total__utec", "2024"),
        ("edu_ii_7_2_6_ingreso_total__universidad_de_la_empresa", "2023")]


def test_257_sexo_de_la_udelar_y_del_total_y_filas_en_cero_no_se_cargan():
    """#257 (mantenedor): el sexo de la UdelaR y el del TOTAL no se cargan en ningún año (sí su carga horaria); las
    filas con 0 en todas las celdas (IUACJ 2023–2024, Crandon 2024, Politécnico 2020) y la UDE 2024 (D4) tampoco."""
    from mec_anuario_cargar import quitar_sin_cargar

    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    base = "edu_ii_7_3_1_carga_horaria_semanal"
    cuadro_de = {f"{base}_19_y_sexo_v": "II-7.3.1", f"{base}_total": "II-7.3.1", f"{base}_19_y_total": "II-7.3.1"}
    filas = (
        (f"{base}_19_y_sexo_v__udelar", "2021", 1743), (f"{base}_19_y_sexo_v__total", "2022", 5073),
        (f"{base}_19_y_total__udelar", "2021", 3663), (f"{base}_19_y_sexo_v__ucu", "2021", 805),
        (f"{base}_total__inst_univ_asociacion_cristiana_de_jovenes", "2023", 0),
        (f"{base}_total__inst_univ_asociacion_cristiana_de_jovenes", "2021", 255),
        (f"{base}_total__inst_metodista_univ_crandon", "2024", 0), (f"{base}_total__universidad_de_la_empresa", "2024", 1208),
        (f"{base}_total__fundacion_politecnico_de_punta_del_este", "2020", 0),
    )
    obs = pd.DataFrame([{"indicador": i, "territorio_id": "INE-2023/pais/UY", "periodo": p, "valor": v} for i, p, v in filas])
    quedan = quitar_sin_cargar(obs, manual["observaciones_sin_cargar"], cuadro_de)
    assert sorted(zip(quedan.indicador, quedan.periodo)) == [
        (f"{base}_19_y_sexo_v__ucu", "2021"), (f"{base}_19_y_total__udelar", "2021"),
        (f"{base}_total__inst_univ_asociacion_cristiana_de_jovenes", "2021")]


def test_298_ii_8_1_1_lleva_la_nota_del_sexo_invertido(cargado):
    """#298 (mantenedor, opción c): los indicadores de II-8.1.1 dicen que en 2024 el sexo se cargó invertido."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo")
    for codigo in ("edu_ii_8_1_1_total_sexo_varon__ascensos_m_mercante", "edu_ii_8_1_1_total_sexo_total__total"):
        assert "las carga invertidas (mantenedor, #298)" in i.at[codigo, "nota"]
    assert i.at["edu_ii_8_1_3_total", "unidad"] == "estudiantes"


def test_300_lo_que_repite_otro_anio_no_se_carga_y_las_unidades_de_cocap(cargado):
    """#300 (revisión, D4): en II-8.1.7 la UdE 2024 y el Crandon 2023 repiten el dato del año anterior (pie): no se
    cargan. II-8.3.1 tiene cursos, horas, estudiantes, docentes y funcionarios, cada uno con su unidad."""
    crudo, salida = cargado
    o = pd.read_parquet(salida / "observaciones.parquet")
    o717 = o[o.indicador.str.startswith("edu_ii_8_1_7_")]
    assert not ((o717.periodo == "2024") & o717.indicador.str.endswith("__universidad_de_la_empresa")).any()
    assert not ((o717.periodo == "2023") & o717.indicador.str.endswith("__instituto_metodista_universitario_crandon")).any()
    assert ((o717.periodo == "2023") & o717.indicador.str.endswith("__universidad_de_la_empresa")).any()
    u = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo").unidad
    assert u["edu_ii_8_3_1_cursos_cantidad__total"] == "cursos"
    assert u["edu_ii_8_3_1_estudiantes_matriculados_total__total"] == "estudiantes"
    assert u["edu_ii_8_3_1_recursos_humanos_docentes_total__total"] == "docentes"


def _manual():
    return yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))


def _fallas_e19(r):
    return [f for f in r.controles.fallas if f["control"].startswith("AC-E19")]


@pytest.mark.parametrize("cuadro, indicador", [
    ("II-3.3.1", "edu_ii_3_3_1_personal_docente_titulados__biologia"),
    ("II-3.3.1", "edu_ii_3_3_1_horas_docentes_no_titulados__total"),
    ("II-4.3.1", "edu_ii_4_3_1_personal_docente_no_titulados__total"),
    ("II-4.3.1", "edu_ii_4_3_1_horas_docentes_titulados__biologia"),
    ("II-3.2.8", "edu_ii_3_2_8_privada_sexo_varon__programas_y_certificaciones_genericos"),
    ("II-3.2.8", "edu_ii_3_2_8_publica_sexo_mujer__programas_y_certificaciones_genericos"),
])
@pytest.mark.parametrize("anio", [2023, 2024])
def test_237_titulados_y_sexo_por_administracion_suman_su_total(cuadro, indicador, anio):
    """#237 (AC-E19): titulados + no titulados = total (docentes y horas) en II-3.3.1 e II-4.3.1, y varones + mujeres =
    total de la pública y de la privada en II-3.2.8: cierran en el anuario y, si un valor no cierra, el control falla."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    e = FUENTE["cuadros"][cuadro]
    c = mec.parsear_cuadro(fix(anio), cuadro, anio, e["mapeo"][anio], e["tipos"][anio])
    fuente = {"cuadros": {cuadro: e}}
    assert not _fallas_e19(mc.controles(c.datos, fuente, _manual(), set(), set(), {str(anio)}))
    roto = c.datos.copy()
    k = roto.index[roto.indicador.eq(indicador) & roto.territorio_id.eq(PAIS)][0]
    roto.loc[k, "valor"] = roto.loc[k, "valor"] + 5
    total = {"titulados": "total docentes", "horas": "total horas", "privada": "privada/total privada",
             "publica": "publica/total publica"}
    clave = next(x for x in ("horas", "privada", "publica", "titulados") if x in indicador)
    falla = _fallas_e19(mc.controles(roto, fuente, _manual(), set(), set(), {str(anio)}))
    assert falla and cuadro in falla[0]["detalle"] and f"«{total[clave]}»" in falla[0]["detalle"], falla


def test_237_avisa_si_un_desglose_declarado_queda_sin_probar():
    """#237: si un anuario trae «GÉNERO» sin la columna Trans, la declaración de `desgloses_extra` no aplica: el cuadro
    y año queda sin probar y el reporte lo advierte (no frena la carga)."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    e = FUENTE["cuadros"]["II-3.3.2"]
    c = mec.parsear_cuadro(fix(2024), "II-3.3.2", 2024, e["mapeo"][2024], "B")
    sin_probar = [a for a in mc.controles(c.datos, {"cuadros": {"II-3.3.2": e}}, _manual(), set(), set(), {"2024"}).advertencias
                  if "sin probar" in a]
    assert not sin_probar
    sin_trans = [x for x in e["mapeo"][2024] if "Trans" not in x["ruta"]]
    fuente = {"cuadros": {"II-3.3.2": {**e, "mapeo": {2024: sin_trans}}}}
    datos = c.datos[~c.datos.indicador.str.contains("trans")]
    r = mc.controles(datos, fuente, _manual(), set(), set(), {"2024"})
    avisos = [a for a in r.advertencias if a.startswith("AC-E19 II-3.3.2 2024") and "sin probar" in a]
    assert len(avisos) == 1 and "genero/trans" in avisos[0], r.advertencias
    assert not _fallas_e19(r)


@pytest.mark.parametrize("cuadro", ["II-3.4.1", "II-4.4.1"])
def test_237_el_promedio_por_grupo_queda_fuera_de_ac_e19(cuadro):
    """#237 (#225): el promedio de alumnos por grupo no se suma entre categorías; sin `no_aditivos`, AC-E19 fallaría."""
    import mec_anuario as mec
    import mec_anuario_controles as mc

    e = FUENTE["cuadros"][cuadro]
    c = mec.parsear_cuadro(fix(2024), cuadro, 2024, e["mapeo"][2024], "B")
    assert c.datos.indicador.str.contains("promedio").any()
    fuente = {"cuadros": {cuadro: e}}
    assert not _fallas_e19(mc.controles(c.datos, fuente, _manual(), set(), set(), {"2024"}))
    sin = {**_manual(), "no_aditivos": {}}
    falla = _fallas_e19(mc.controles(c.datos, fuente, sin, set(), set(), {"2024"}))
    assert falla and "promedio" in falla[0]["detalle"]


def test_237_notas_de_horas_sin_cargar_plan_y_total_de_grupos(cargado):
    """#237: la nota dice por qué faltan las horas por asignatura (#233), de qué plan son las horas de cada año en
    II-3.3.1 y que el total de grupos de II-3.4.1 y II-4.4.1 es el mismo dato (mantenedor)."""
    crudo, salida = cargado
    i = pd.read_parquet(salida / "indicadores.parquet").set_index("codigo").nota
    motivo, plan = "Las horas por asignatura de 2020 y 2021 no se cargan", "Plan Reformulación 2006 en 2020–2022"
    for cuadro in ("3_3_1", "4_3_1"):
        assert motivo in i[f"edu_ii_{cuadro}_total_horas__biologia"]
        assert motivo not in i[f"edu_ii_{cuadro}_total_horas__total"]
        assert motivo not in i[f"edu_ii_{cuadro}_total_docentes__biologia"]
    horas = i[i.index.str.startswith("edu_ii_3_3_1_") & i.index.str.contains("horas")]
    assert len(horas) and horas.str.contains(plan).all()
    assert not i[i.index.str.startswith("edu_ii_3_3_1_") & ~i.index.str.contains("horas")].str.contains(plan).any()
    grupos = i[i.index.str.startswith(("edu_ii_3_4_1_", "edu_ii_4_4_1_"))]
    total = grupos.index.str.contains("total_de_grupos")
    assert total.sum() == 10 and grupos[total].str.contains("mismo dato").all()
    assert not grupos[~total].str.contains("mismo dato").any()


@pytest.mark.parametrize("anio", [2023, 2024])
def test_237_el_total_de_grupos_es_el_mismo_en_los_dos_cuadros(anio):
    """#237: lo que dice la nota se cumple en el anuario: el total de grupos es igual en II-3.4.1 y II-4.4.1, fila por
    fila, y es básica + superior."""
    import mec_anuario as mec

    def grupos(cuadro, filas):
        d = mec.parsear_cuadro(fix(anio), cuadro, anio, FUENTE["cuadros"][cuadro]["mapeo"][anio], "B").datos
        d = d[~d.indicador.str.contains("promedio")]
        base, fila = d.indicador.str.split("__").str[0], d.indicador.str.split("__").str[1].replace(filas)
        es_total = base.str.contains("total_de_grupos")
        clave = list(zip(fila, d.territorio_id))
        return ({k: v for k, v, t in zip(clave, d.valor, es_total) if t},
                {k: v for k, v, t in zip(clave, d.valor, es_total) if not t})

    total_b, basica = grupos("II-3.4.1", {"media_basica_publica": "publica", "media_basica_privada": "privada"})
    total_s, superior = grupos("II-4.4.1", {"educacion_media_superior_publica": "publica", "nocturna": "cuarto_turno",
                                            "educacion_media_superior_privada": "privada"})
    assert len(total_b) == 15 and total_b == total_s == {k: basica[k] + superior[k] for k in basica}


def test_ac_e39_los_pares_de_control_serie_coinciden_en_2023_2024(cargado):
    """F4.9d1 (#458): cada par de `control_serie` que los fixtures traen da lo mismo en el cuadro y en la serie nacional
    (con los datos publicados se comprobó 2020–2024). Ninguna advertencia AC-E39 en el reporte."""
    from mec_anuario_controles import PAIS, control_serie

    _, salida = cargado
    o, _, _ = tablas(salida)
    manual = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
    pais = o[o.territorio_id == PAIS]
    hay = set(zip(pais.indicador, pais.periodo.astype(str)))
    probados = [p for p in manual["control_serie"] for a in ("2023", "2024")
                if (p["cuadro"], a) in hay and (p["serie"], a) in hay]
    assert len(probados) >= 4
    assert control_serie(o, manual) == []
    assert "AC-E39" not in (salida / "reporte_validacion.md").read_text(encoding="utf-8")


def test_459_el_sufijo_de_anios_de_un_nombre_se_recalcula_aunque_el_anio_no_se_parsee(entorno):
    """F4.9d2 (#459): un nombre publicado con los años que lo distinguían (#213, «… (2020–2022)») no se arrastra a la
    carga siguiente: el sufijo se vuelve a calcular con los años de ahora, aunque el año del indicador no se lea de
    nuevo (antes, al sumar 2019, quedaba «(2020–2022)» en una serie 2019–2022)."""
    crudo, salida = entorno
    correr(crudo, salida)
    i = pd.read_parquet(salida / "indicadores.parquet")
    o, _, _ = tablas(salida)
    solo_2023 = set(o.groupby("indicador").periodo.agg(set).loc[lambda s: s.map(lambda x: x == {"2023"})].index)
    elegidos = (i.fuente_id == FUENTE_ID) & i.codigo.isin(solo_2023) & i.codigo.str.contains("__")
    assert elegidos.sum() > 0
    bien = i[elegidos].set_index("codigo").nombre.to_dict()
    i.loc[elegidos, "nombre"] = i.loc[elegidos, "nombre"] + " (2020–2022)"
    i.to_parquet(salida / "indicadores.parquet", index=False)
    capturar_anuarios(crudo, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: promovidos_revisados(2024)}), hoy="2026-12-22")
    correr(crudo, salida)  # solo parsea 2024
    _, _, despues = tablas(salida)
    assert despues.set_index("codigo").nombre.reindex(list(bien)).to_dict() == bien
