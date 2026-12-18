"""F5.6b (#366): carga de los conteos del MI en el pipeline y revisiones (AC-C7), y el Censo que no borra las seccionales."""

import hashlib
import json
import re
import shutil
from pathlib import Path

import geopandas as gpd
import mi_delitos_cargar as mc
import pandas as pd
import pytest
import territorios_2023 as tp
import yaml
from conftest import MODO
from mi_delitos import HOMICIDIOS_CARCELES, INDICADORES
from mi_delitos_tasas import codigo_tasa
from test_ech_cargar import completar_departamentos
from test_mi_seccionales import ESPERADO, KML, quitar_mi

from comun.capturas import Historial
from comun.registro import RAIZ

FIX = RAIZ / "tests" / "fixtures" / "mi_delitos"
POBLACION = [RAIZ / "tests" / "fixtures" / "ine_poblacion" / f"ine_poblacion_{x}_departamentos_rev2025.xlsx"
             for x in ("A12", "B12")]
HOM, OTROS = "Homicidios dolosos consumados", "Denuncias de otros delitos"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capturar(crudo, nombre, origen, last_modified, texto=None):
    """Como mi_delitos_captura: copia el archivo y deja su captura vigente (las anteriores del recurso, no)."""
    carpeta = crudo / "mi_delitos"
    carpeta.mkdir(parents=True, exist_ok=True)
    reg_path = carpeta / "capturas.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {"fuente_id": "mi_delitos",
                                                                                         "capturas": []}
    contenido = origen.read_text(encoding="utf-8-sig" if nombre == OTROS else "utf-8") if texto is None else texto
    datos = ("﻿" if nombre == OTROS else "") + contenido
    h = hashlib.sha256(datos.encode("utf-8")).hexdigest()
    destino = carpeta / f"{origen.stem}-{h[:8]}{origen.suffix}"
    destino.write_text(datos, encoding="utf-8")
    for c in reg["capturas"]:
        if c["nombre"] == nombre:
            c["vigente"] = False
    reg["capturas"].append({"id": f"mi_delitos:{h[:12]}", "fuente_id": "mi_delitos", "nombre": nombre,
                            "url": "https://catalogodatos.gub.uy/x", "archivo": f"mi_delitos/{destino.name}",
                            "sha256": h, "sha256_original": h, "comprimido": False, "last_modified": last_modified,
                            "descargado": "2026-12-09", "vigente": True})
    reg_path.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    return f"mi_delitos:{h[:12]}"


@pytest.fixture
def censo(salida, tmp_path):
    """Copia de la salida del Censo (solo tablas y carpetas de fuentes), con los 19 departamentos."""
    copia = tmp_path / "salida"

    def ignorar(carpeta, nombres):
        return [] if Path(carpeta) != Path(salida) else [n for n in nombres if (Path(carpeta) / n).is_dir()
                                                          and n != "fuentes" or n.endswith(".pmtiles")]
    shutil.copytree(salida, copia, ignore=ignorar)
    (copia / "reporte_validacion.md").write_text("# Reporte\n", encoding="utf-8")
    completar_departamentos(copia)
    quitar_mi(copia)
    return copia


@pytest.fixture
def entorno(censo, tmp_path):
    """(crudo, salida): la salida del Censo con las seccionales del fixture y la población del INE, y los dos archivos
    del MI capturados."""
    import ine_poblacion as ip
    import mi_seccionales as ms

    assert ms.main([str(KML), "--salida", str(censo), "--esperado", str(ESPERADO)]) == 0
    for planilla in POBLACION:
        assert ip.main([str(planilla), "--salida", str(censo), "--hoy", "2026-12-17"]) == 0
    crudo = tmp_path / "crudo"
    capturar(crudo, HOM, FIX / "homicidios_dolosos_consumados.csv", "2026-10-19T19:03:01")
    capturar(crudo, OTROS, FIX / "otros-delitos-2.csv", "2026-10-20T18:05:19")
    return crudo, censo


def poblar_seccionales(salida):
    """Fixture: ningún segmento del recorte del Censo cae en las seccionales del recorte del KML. Le da a la 0110 la
    población de un segmento (con tasa, estimada) y a la 0116, 999 habitantes (sin tasa). Devuelve la de la 0110."""
    p = salida / "correspondencias.parquet"
    seg = pd.read_parquet(salida / "observaciones.parquet").query(
        "indicador == 'pob_total' and valor > 1000 and territorio_id.str.contains('/segmento/')").iloc[0]
    secc = "MI-2025/seccional_policial/"
    nuevas = pd.DataFrame([[seg.territorio_id, secc + "0110", "interseca", 1.0, "interseccion_area"],
                           [seg.territorio_id, secc + "0116", "interseca", 999 / seg.valor, "interseccion_area"]],
                          columns=["origen_id", "destino_id", "tipo", "peso", "metodo"])
    pd.concat([pd.read_parquet(p), nuevas], ignore_index=True).to_parquet(p, index=False)
    return seg.valor


def correr(crudo, salida, *extra):
    return mc.main([str(crudo / "mi_delitos"), "--salida", str(salida), *extra])


def obs_mi(salida):
    o = pd.read_parquet(salida / "observaciones.parquet")
    cap = pd.read_parquet(salida / "capturas.parquet")
    return o[o.captura_id.isin(cap[cap.fuente_id == "mi_delitos"].id)], cap[cap.fuente_id == "mi_delitos"]


def valor(o, indicador, territorio, anio):
    return o[(o.indicador == indicador) & (o.territorio_id == territorio) & (o.periodo == str(anio))].valor.item()


def test_carga_los_conteos_con_la_captura_de_cada_archivo(entorno, capsys):
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["resultado"] == "nuevo"
    o, cap = obs_mi(salida)
    reg = {c["nombre"]: c["id"] for c in json.loads((crudo / "mi_delitos" / "capturas.json").read_text())["capturas"]}
    # cada valor lleva la captura del archivo del que salió
    homicidios = o.indicador.isin(["crim_homicidios", "crim_homicidios_tasa", HOMICIDIOS_CARCELES])
    assert set(o[homicidios].captura_id) == {reg[HOM]}
    assert set(o[~homicidios].captura_id) == {reg[OTROS]}
    assert sorted(cap.id) == sorted(reg.values()) and cap.vigente.all()
    # país, departamento, seccional y barrio, en territorios que existen (combinar lo controla)
    niveles = set(o.territorio_id.str.split("/").str[1])
    assert niveles == {"pais", "departamento", "seccional_policial", "barrio_mvd"}
    # los mismos conteos que F5.5 sobre el mismo archivo: la carga no cambia ningún valor
    import datetime as dt

    import mi_delitos as md
    secc = {i.rsplit("/", 1)[1] for i in o.territorio_id if i.startswith("MI-2025/")}
    f5 = md.contar_archivo(md.Archivo(FIX / "homicidios_dolosos_consumados.csv", dt.datetime(2026, 10, 19, 19, 3, 1)),
                           True, secc, md.barrios_ine()).obs
    m = f5.merge(o, on=["indicador", "territorio_id", "periodo"], suffixes=("_f5", ""))
    assert len(m) == len(f5) and (m.valor == m.valor_f5).all()
    ind = pd.read_parquet(salida / "indicadores.parquet")
    assert set(ind[ind.fuente_id == "mi_delitos"].codigo) == {HOMICIDIOS_CARCELES} | set(INDICADORES) | {
        codigo_tasa(c) for c in INDICADORES}
    assert Historial(salida).ultima_procesada("mi_delitos")["resultado"] == "nuevo"
    # el reporte tiene la sección del MI
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "## Seguridad: delitos denunciados (MI)" in reporte and "Primera carga" in reporte


def test_sin_cambios_no_vuelve_a_contar(entorno, capsys, monkeypatch):
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    monkeypatch.setattr(mc, "contar_archivo", lambda *a, **k: pytest.fail("no tenía que contar"))
    assert correr(crudo, salida) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["resultado"] == "sin cambios"


def test_un_indicador_nuevo_entra_con_las_mismas_capturas(entorno, capsys):
    """#416: una salida cargada antes de que existiera el indicador lo recibe en la corrida siguiente, sin --forzar."""
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    completa, _ = obs_mi(salida)
    for p in (salida / "observaciones.parquet", salida / "fuentes" / "mi_delitos" / "observaciones.parquet"):
        o = pd.read_parquet(p)
        o[o.indicador != HOMICIDIOS_CARCELES].to_parquet(p, index=False)
    capsys.readouterr()
    assert correr(crudo, salida) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["resultado"] == "reprocesado"
    ahora_, _ = obs_mi(salida)
    assert len(ahora_) == len(completa) and HOMICIDIOS_CARCELES in set(ahora_.indicador)
    assert HOMICIDIOS_CARCELES in Historial(salida).ultima_procesada("mi_delitos")["detalle"]


# AC-C7
def test_archivo_revisado_reemplaza_todos_los_anios_y_el_reporte_resume_los_cambios(entorno, capsys):
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    antes, _ = obs_mi(salida)
    texto = (FIX / "otros-delitos-2.csv").read_text(encoding="utf-8-sig")
    lineas = texto.splitlines(keepends=True)
    # el MI revisó 2013: una violencia doméstica de Montevideo pasa a ser una rapiña
    i = next(i for i, x in enumerate(lineas) if ";VIOLENCIA DOMÉSTICA;" in x and ";01.01.2013;" in x)
    lineas[i] = lineas[i].replace(";VIOLENCIA DOMÉSTICA;", ";RAPIÑA;")
    nueva = capturar(crudo, OTROS, FIX / "otros-delitos-2.csv", "2026-12-01T10:00:00", "".join(lineas))
    capsys.readouterr()
    assert correr(crudo, salida) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["resultado"] == "nuevo"
    o, cap = obs_mi(salida)
    # todos los años de los otros delitos vienen de la captura nueva; la anterior queda, no vigente
    assert set(o[~o.indicador.str.startswith("crim_homicidios")].captura_id) == {nueva}
    assert set(o[~o.indicador.str.startswith("crim_homicidios")].periodo) == set(antes[~antes.indicador.str.startswith("crim_homicidios")].periodo)
    assert cap.set_index("id").vigente.to_dict()[nueva] and (~cap.vigente).sum() == 1
    mvd = "INE-2023/departamento/01"
    assert valor(o, "crim_rapinas", mvd, 2013) == valor(antes, "crim_rapinas", mvd, 2013) + 1
    assert valor(o, "crim_violencia_domestica", mvd, 2013) == valor(antes, "crim_violencia_domestica", mvd, 2013) - 1
    # el reporte lista, por indicador y año, cuántos valores cambiaron y el cambio más grande
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    reporte = reporte[reporte.index("### Revisiones (AC-C7)"):]
    assert "| crim_rapinas | 2013 |" in reporte and "| crim_violencia_domestica | 2013 |" in reporte
    assert "| crim_hurtos |" not in reporte  # sin cambios: no se lista
    assert "| crim_rapinas_tasa | 2013 |" in reporte  # la tasa publicada también cambió


def test_resumen_de_revisiones_por_indicador_y_anio():
    clave = ["indicador", "territorio_id", "periodo"]
    antes = pd.DataFrame([["a", "t1", "2013", 5.0], ["a", "t2", "2013", 3.0], ["a", "t1", "2014", 1.0],
                          ["b", "t1", "2013", 2.0]], columns=[*clave, "valor"])
    ahora = antes.assign(valor=[6.0, 0.0, 1.0, 2.0])
    r = mc.revisiones(antes, ahora)
    assert r.to_dict("records") == [{"indicador": "a", "periodo": "2013", "cambiaron": 2, "territorio_id": "t2",
                                     "antes": 3.0, "ahora": 0.0}]
    assert mc.revisiones(None, ahora).empty


def test_sin_la_capa_de_seccionales_frena(censo, tmp_path):
    crudo = tmp_path / "crudo"
    capturar(crudo, HOM, FIX / "homicidios_dolosos_consumados.csv", "2026-10-19T19:03:01")
    capturar(crudo, OTROS, FIX / "otros-delitos-2.csv", "2026-10-20T18:05:19")
    with pytest.raises(mc.ErrorCarga, match="seccionales"):
        correr(crudo, censo)


def test_un_archivo_cambiado_en_el_disco_frena(entorno):
    crudo, salida = entorno
    archivo = next((crudo / "mi_delitos").glob("homicidios*"))
    archivo.write_text(archivo.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(mc.ErrorCarga, match="sha256"):
        correr(crudo, salida)


# Riesgo de #325: el Censo reprocesado no borra las seccionales de las que dependen las observaciones del MI
@pytest.mark.skipif(MODO == "completo", reason="reprocesa el Censo del fixture: con los datos completos, no")
def test_censo_reprocesado_conserva_las_seccionales(entorno):
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    o, _ = obs_mi(salida)
    zip_censo = RAIZ / "tests" / "fixtures" / "ine_2023_mini.zip"
    # solo las seccionales y el país: el fixture del Censo trae 4 departamentos, y el MI y la población del INE
    # publican los 19 (eso no es de este test)
    carpeta = salida / "fuentes" / "mi_delitos"
    solo = o[o.territorio_id.str.startswith("MI-2025/")]
    solo.to_parquet(carpeta / "observaciones.parquet", index=False)
    for f in (salida / "fuentes").glob("ine_poblacion_*/observaciones.parquet"):
        pob = pd.read_parquet(f)
        pob[pob.territorio_id == "INE-2023/pais/UY"].to_parquet(f, index=False)
    assert tp.main([str(zip_censo), "--salida", str(salida), "--esperado",
                    str(RAIZ / "tests" / "fixtures" / "esperado.yml"), "--forzar"]) == 0
    t = gpd.read_parquet(salida / "territorios.parquet")
    assert (t.nivel == "seccional_policial").sum() == 6
    assert set(solo.territorio_id) <= set(t.id)
    obs = pd.read_parquet(salida / "observaciones.parquet")
    assert len(obs[obs.territorio_id.str.startswith("MI-2025/")]) == len(solo)


def test_conservar_otras_geografias():
    nuevos = gpd.GeoDataFrame({"id": ["INE-2023/pais/UY"], "version_geo": ["INE-2023"]}, geometry=[None], crs=4326)
    previos = gpd.GeoDataFrame({"id": ["INE-2023/pais/UY", "INE-2023/viejo/1", "MI-2025/seccional_policial/0101"],
                                "version_geo": ["INE-2023", "INE-2023", "MI-2025"]}, geometry=[None] * 3, crs=4326)
    assert list(tp.conservar_otras_geografias(nuevos, previos).id) == ["INE-2023/pais/UY",
                                                                       "MI-2025/seccional_policial/0101"]
    assert list(tp.conservar_otras_geografias(nuevos, None).id) == ["INE-2023/pais/UY"]


def test_ac_c23_un_anio_nuevo_completo_entra_solo_y_el_reporte_lo_dice(entorno, capsys):
    """F5.8 (#312): el archivo siguiente trae 2026 completo; nadie toca nada y el reporte dice qué año se agregó."""
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    assert "Años agregados en esta carga: ninguno." in (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    texto = (FIX / "homicidios_dolosos_consumados.csv").read_text(encoding="utf-8")
    fila = next(x for x in texto.splitlines() if '.2025",2025,' in x)
    capturar(crudo, HOM, FIX / "homicidios_dolosos_consumados.csv", "2027-01-15T10:00:00",
             texto.rstrip("\n") + "\n" + re.sub(r'"\d\d\.\d\d\.2025",2025,', '"30.12.2026",2026,', fila) + "\n")
    capsys.readouterr()
    assert correr(crudo, salida) == 0
    r = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert r["anios_agregados"] == {"2026": ["crim_homicidios"]}
    o, _ = obs_mi(salida)
    assert o[o.indicador == "crim_homicidios"].periodo.max() == "2026" and o[o.indicador == "crim_hurtos"].periodo.max() == "2025"
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Años agregados en esta carga: 2026 (crim_homicidios)." in reporte


def test_registro_se_carga_en_preparacion():
    r = yaml.safe_load((RAIZ / "fuentes" / "mi_delitos.yml").read_text(encoding="utf-8"))
    assert r["script"] == "pipeline/mi_delitos_cargar.py" and r["carpeta_original"] == "mi_delitos"
    assert r["cargar"] is True and r["estado"] == "en preparación"  # F5.8 (#312)
    assert "seccional_policial" in r["niveles_publicados"]


def test_ac_c29_el_csv_trae_los_delitos_con_periodo_unidad_y_marcas(entorno):
    """AC-C29 (#414): en `observaciones.csv`, las cantidades y las tasas con su tipo de período, unidad y marcas."""
    from web import csv_observaciones

    crudo, salida = entorno
    if MODO == "fixture":
        poblar_seccionales(salida)
    assert correr(crudo, salida) == 0
    tablas = {n: pd.read_parquet(salida / f"{n}.parquet")
              for n in ("territorios", "observaciones", "indicadores", "capturas", "fuentes")}
    csv = csv_observaciones(tablas["territorios"], tablas["observaciones"], tablas["indicadores"], tablas["capturas"],
                            tablas["fuentes"])
    crim = csv[csv.indicador.str.startswith("crim_")]
    tasas = crim.indicador.str.endswith("_tasa")
    assert set(crim.tipo_periodo) == {"anio"} and (crim.periodo_inicio.str[5:] == "01-01").all()
    assert set(crim[tasas].unidad) == {"por 100.000 habitantes"} and set(crim[tasas].es_derivado) == {"true"}
    assert set(crim[~tasas].unidad) == {"víctimas", "denuncias"} and set(crim[~tasas].es_derivado) == {"false"}
    # D4: solo las tasas de una seccional son estimadas (su población se estima por superposición de segmentos)
    assert set(crim[~tasas].es_estimado) == {"false"}
    assert (crim[tasas].nivel == "seccional_policial").any()
    assert (crim[tasas].es_estimado == (crim[tasas].nivel == "seccional_policial").map({True: "true", False: "false"})).all()
    assert crim.fuente.str.startswith("Ministerio del Interior").all() and (crim.sha256.str.len() == 64).all()
