"""Pruebas de la automatización de datos (M3): correr.py, conseguir_originales.py y publicar.py.

Siempre sobre el fixture y con un `gh` falso (tests/gh_falso.py): nada toca GitHub ni la red.
AC-A2 y AC-A3 se verifican a mano en GitHub; acá se prueba la lógica que los sostiene.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pandas as pd
import pytest
import yaml
from conftest import FIXTURES, RAIZ

FUENTE = "ine_unidades_geoestadisticas_2023"
ORIGINAL = "Unidades_Geoestadisticas_Censo_2023.zip"
ARG_FIXTURE = f"{FUENTE}=--esperado {FIXTURES / 'esperado.yml'}"


@pytest.fixture
def gh(tmp_path, monkeypatch) -> Path:
    """Pone un `gh` falso primero en el PATH; devuelve la carpeta donde guarda los releases."""
    binario = tmp_path / "bin"
    binario.mkdir()
    (binario / "gh").write_text(f"#!/bin/sh\nexec {sys.executable} {RAIZ / 'tests' / 'gh_falso.py'} \"$@\"\n")
    (binario / "gh").chmod((binario / "gh").stat().st_mode | stat.S_IEXEC)
    datos = tmp_path / "github"
    monkeypatch.setenv("PATH", f"{binario}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_FALSO_DIR", str(datos))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return datos


def estado(gh: Path) -> dict:
    return json.loads((gh / "estado.json").read_text()) if (gh / "estado.json").exists() else {}


def correr(script: str, *args, env=None):
    r = subprocess.run([sys.executable, str(RAIZ / script), *map(str, args)], capture_output=True, text=True,
                       cwd=RAIZ, env={**os.environ, **(env or {})})
    return r


def solo_censo(carpeta: Path) -> Path:
    """Registro con solo el Censo: estos tests son de la orquestación sobre su fixture (la ECH, que necesita
    los 19 departamentos y sus originales en crudos, se prueba en test_ech_cargar.py y más abajo)."""
    f = carpeta / "fuentes_censo"
    if not f.exists():
        f.mkdir(parents=True)
        shutil.copy(RAIZ / "fuentes" / f"{FUENTE}.yml", f)
    return f


def pipeline(crudo: Path, salida: Path, *extra):
    # Sin PMTiles: acá se prueba la orquestación, no las teselas (eso está en test_web.py).
    r = correr("pipeline/correr.py", "--crudo", crudo, "--salida", salida, "--argumentos", ARG_FIXTURE,
               "--fuentes", solo_censo(crudo.parent), "--sin-pmtiles", *extra)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture
def crudo(tmp_path) -> Path:
    """datos/crudo de prueba: el fixture con el nombre del original real."""
    c = tmp_path / "crudo"
    c.mkdir()
    shutil.copy(FIXTURES / "ine_2023_mini.zip", c / ORIGINAL)
    return c


# ------------------------------------------------------------------ correr.py (un comando reconstruye todo)

def test_correr_procesa_publica_y_despues_dice_sin_cambios(crudo, tmp_path):
    salida = tmp_path / "salida"
    r1 = pipeline(crudo, salida)
    assert r1["fuentes"][FUENTE]["resultado"] == "nuevo"
    assert r1["web"] and r1["publicar"] and r1["errores"] == []
    assert (salida / "web" / "manifest.json").exists()

    r2 = pipeline(crudo, salida)
    assert r2["fuentes"][FUENTE]["resultado"] == "sin cambios"
    assert not r2["web"] and not r2["publicar"]

    r3 = pipeline(crudo, salida, "--forzar")
    assert r3["fuentes"][FUENTE]["resultado"] == "reprocesado" and r3["publicar"]

    r4 = pipeline(crudo, salida, "--web")  # sin cambios, pero se pide web/ igual
    assert r4["fuentes"][FUENTE]["resultado"] == "sin cambios" and r4["web"] and not r4["publicar"]


def test_una_fuente_no_activa_con_error_no_frena_la_publicacion_de_las_activas(crudo, tmp_path):
    """Decisión del mantenedor en #147 (opción B): si falla una fuente que no está activa (p. ej. ingresos «en
    preparación», con una revisión del INE que no pasa los controles), las activas se publican igual. La falla queda
    en el resumen y en stderr; los valores publicados de esa fuente no cambian."""
    fuentes = tmp_path / "fuentes_dos"
    fuentes.mkdir()
    shutil.copy(RAIZ / "fuentes" / f"{FUENTE}.yml", fuentes)
    ingresos = yaml.safe_load((RAIZ / "fuentes" / "ine_ech_ingresos_series.yml").read_text(encoding="utf-8"))
    ingresos.update(estado="en preparación", cargar=True)  # el caso de la decisión: una fuente que no está activa
    (fuentes / "ine_ech_ingresos_series.yml").write_text(yaml.safe_dump(ingresos, allow_unicode=True), encoding="utf-8")
    (crudo / "ech_ingresos").mkdir()
    (crudo / "ech_ingresos" / "capturas.json").write_text('{"capturas": []}', encoding="utf-8")  # la carga falla
    r = correr("pipeline/correr.py", "--crudo", crudo, "--salida", tmp_path / "salida", "--argumentos", ARG_FIXTURE,
               "--fuentes", fuentes, "--sin-pmtiles")
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["fuentes"]["ine_ech_ingresos_series"]["resultado"] == "error"
    assert res["errores"] == [] and res["errores_no_activas"] == ["ine_ech_ingresos_series"]
    assert res["web"] and res["publicar"]
    assert "ADVERTENCIA: ine_ech_ingresos_series (no activa" in r.stderr  # se informa
    assert "::warning title=Fuente no activa con error::ine_ech_ingresos_series" in r.stdout  # y se anota en Actions


def test_correr_falla_si_falta_el_original(tmp_path):
    (tmp_path / "crudo").mkdir()
    r = correr("pipeline/correr.py", "--crudo", tmp_path / "crudo", "--salida", tmp_path / "salida")
    assert r.returncode != 0
    assert "falta el original" in r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1])["publicar"] is False


# ------------------------------------------------------------------ publicar.py

@pytest.fixture
def procesado(crudo, tmp_path) -> tuple[Path, Path]:
    salida = tmp_path / "salida"
    resumen = tmp_path / "resumen.json"
    pipeline(crudo, salida, "--resumen", resumen)
    return salida, resumen


def test_publica_release_nuevo_como_latest(gh, procesado):
    salida, resumen = procesado
    r = correr("scripts/publicar.py", "subir", "--salida", salida, "--resumen", resumen)
    assert r.returncode == 0, r.stderr
    (tag, rel), = estado(gh).items()
    assert tag.startswith("datos-") and rel == {**rel, "draft": False, "latest": True}
    subidos = {p.name for p in (gh / tag).iterdir()}
    assert {"web.zip", "manifest.json", "observatorio.duckdb", "reporte_validacion.md", "observaciones.parquet",
            "territorios.parquet", "capturas_historial.parquet", "fuentes.parquet", "observaciones.csv",
            "territorios_segmento.parquet", "territorios_segmento.geojson"} <= subidos
    # Se creó como borrador y se publicó solo después de subir todo.
    llamadas = (gh / "llamadas.log").read_text().splitlines()
    orden = [next(i for i, linea in enumerate(llamadas) if linea.startswith(f"release {c}")) for c in
             ("create", "upload", "edit")]
    assert orden == sorted(orden) and "--draft" in llamadas[orden[0]]


def test_si_la_subida_falla_el_latest_anterior_queda_intacto(gh, procesado):
    salida, resumen = procesado
    assert correr("scripts/publicar.py", "subir", "--salida", salida, "--resumen", resumen).returncode == 0
    (bueno,) = estado(gh)
    antes = sorted(p.name for p in (gh / bueno).iterdir())

    r = correr("scripts/publicar.py", "subir", "--salida", salida, "--resumen", resumen,
               env={"GH_FALSO_FALLAR": "upload"})
    assert r.returncode != 0
    assert list(estado(gh)) == [bueno]  # el borrador fallido se borró
    assert estado(gh)[bueno]["latest"] is True
    assert sorted(p.name for p in (gh / bueno).iterdir()) == antes


def test_con_errores_no_se_publica(gh, tmp_path):
    resumen = tmp_path / "resumen.json"
    resumen.write_text(json.dumps({"fuentes": {}, "publicar": False, "errores": [FUENTE]}))
    r = correr("scripts/publicar.py", "subir", "--salida", tmp_path, "--resumen", resumen)
    assert r.returncode != 0 and estado(gh) == {}


def test_ciclo_semanal_sin_cambios_en_un_runner_limpio(gh, crudo, tmp_path):
    """Como en Actions: cada corrida empieza sin datos/salida y baja la publicación anterior."""
    def ciclo(n, *extra):
        salida, resumen = tmp_path / f"runner{n}", tmp_path / f"resumen{n}.json"
        assert correr("scripts/publicar.py", "bajar", "--salida", salida).returncode == 0
        res = pipeline(crudo, salida, "--resumen", resumen, *extra)
        r = correr("scripts/publicar.py", "subir", "--salida", salida, "--resumen", resumen)
        assert r.returncode == 0, r.stderr
        return res

    assert ciclo(1)["fuentes"][FUENTE]["resultado"] == "nuevo"
    (tag,) = estado(gh)
    assert ciclo(2)["fuentes"][FUENTE]["resultado"] == "sin cambios"
    assert list(estado(gh)) == [tag]  # no hay release nuevo
    historial = pd.read_parquet(gh / tag / "capturas_historial.parquet").resultado.tolist()
    assert historial == ["nuevo", "sin cambios"]  # pero el historial publicado se actualizó

    assert ciclo(3, "--forzar")["fuentes"][FUENTE]["resultado"] == "reprocesado"
    nuevos = [t for t in estado(gh) if t != tag]
    assert len(nuevos) == 1 and estado(gh)[nuevos[0]]["latest"] and not estado(gh)[tag]["latest"]


# ------------------------------------------------------------------ conseguir_originales.py

def fuentes_con_url(tmp_path, url: str) -> Path:
    carpeta = tmp_path / "fuentes"
    carpeta.mkdir()
    f = yaml.safe_load((RAIZ / "fuentes" / f"{FUENTE}.yml").read_text(encoding="utf-8"))
    f["url_descarga"] = url
    (carpeta / f"{FUENTE}.yml").write_text(yaml.safe_dump(f, allow_unicode=True), encoding="utf-8")
    return carpeta


def test_original_desde_crudos(gh, tmp_path):
    (gh / "crudos").mkdir(parents=True)
    shutil.copy(FIXTURES / "ine_2023_mini.zip", gh / "crudos" / ORIGINAL)
    (gh / "estado.json").write_text(json.dumps({"crudos": {"draft": False, "latest": False, "createdAt": "2026"}}))
    fuentes = fuentes_con_url(tmp_path, "http://no-se-usa.invalid/x.zip")
    r = correr("scripts/conseguir_originales.py", "--crudo", tmp_path / "crudo", "--fuentes", fuentes)
    assert r.returncode == 0, r.stderr
    assert "release crudos" in r.stdout
    assert (tmp_path / "crudo" / ORIGINAL).read_bytes() == (FIXTURES / "ine_2023_mini.zip").read_bytes()


def test_original_desde_la_fuente_se_agrega_a_crudos(gh, tmp_path):
    fuentes = fuentes_con_url(tmp_path, (FIXTURES / "ine_2023_mini.zip").as_uri())
    r = correr("scripts/conseguir_originales.py", "--crudo", tmp_path / "crudo", "--fuentes", fuentes)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "crudo" / ORIGINAL).exists()
    assert estado(gh)["crudos"]["latest"] is False  # crudos nunca es el "latest"
    assert (gh / "crudos" / ORIGINAL).exists()
    assert "--clobber" not in (gh / "llamadas.log").read_text().split("release upload")[-1]


def test_sin_crudos_ni_fuente_falla(gh, tmp_path):
    fuentes = fuentes_con_url(tmp_path, (tmp_path / "no-existe.zip").as_uri())
    r = correr("scripts/conseguir_originales.py", "--crudo", tmp_path / "crudo", "--fuentes", fuentes, "--espera", 0)
    assert r.returncode != 0 and "FALLA" in r.stderr


# ------------------------------------------------------------------ fuentes con carpeta de originales (F2.5d, #59)

ECH = "ine_ech_mercado_trabajo_departamental"


def crudo_ech(tmp_path, informes=("2024_09", "2026_09")) -> Path:
    """datos/crudo con ech_mt/ capturado desde los fixtures (sin red)."""
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from ech_captura import capturar
    from ech_descubrimiento import Informe

    from comun.periodos import trimestre_movil

    w = "https://www5.ine.gub.uy/documents/ECH/"
    sitio = {f"{w}{i}.html": (FIXTURES / "ech_mt" / f"ech_mt_{i}.html").read_bytes() for i in informes}
    lista = [Informe(trimestre_movil(int(i[:4]), int(i[5:])), f"https://www.gub.uy/x-{i}", f"{w}{i}.html")
             for i in informes]
    c = tmp_path / "crudo_ech"
    capturar(lista, c, sitio.__getitem__, hoy="2026-11-18")
    return c


def test_subir_crudos_sube_cada_original_una_vez_y_el_registro(gh, tmp_path):
    c = crudo_ech(tmp_path)
    r = correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_mt")
    assert r.returncode == 0, r.stderr
    from ech_captura import leer_registro

    reg = leer_registro(c)
    subidos = sorted(p.name for p in (gh / "crudos").iterdir())
    assert [n for n in subidos if n.endswith(".html")] == sorted(f"ech_mt-{x['sha256'][:12]}.html" for x in reg)
    (registro,) = [n for n in subidos if n.endswith(".json")]
    assert registro.startswith("ech_mt-capturas-0002-")
    for x in reg:  # sin cambios
        assert (gh / "crudos" / f"ech_mt-{x['sha256'][:12]}.html").read_bytes() == (c / x["archivo"]).read_bytes()
    # otra vez: no sube nada (nunca reemplaza)
    antes = (gh / "llamadas.log").read_text().count("release upload")
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_mt").returncode == 0
    assert (gh / "llamadas.log").read_text().count("release upload") == antes


def test_bajar_crudos_reconstruye_la_carpeta_con_el_ultimo_registro(gh, tmp_path):
    c = crudo_ech(tmp_path, ("2024_09",))
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_mt").returncode == 0
    c2 = crudo_ech(tmp_path / "otro", ("2024_09", "2026_09"))
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", c2, "--carpeta", "ech_mt").returncode == 0
    limpio = tmp_path / "runner"
    r = correr("scripts/crudos_carpeta.py", "bajar", "--crudo", limpio, "--carpeta", "ech_mt")
    assert r.returncode == 0, r.stderr
    from ech_captura import leer_registro, verificar

    reg = leer_registro(limpio)
    assert len(reg) == 2  # el registro más reciente
    for x in reg:
        verificar(limpio, x)
    # un asset alterado frena la bajada
    nombre = f"ech_mt-{reg[0]['sha256'][:12]}.html"
    (gh / "crudos" / nombre).write_bytes(b"otro contenido")
    r = correr("scripts/crudos_carpeta.py", "bajar", "--crudo", tmp_path / "runner2", "--carpeta", "ech_mt")
    assert r.returncode != 0 and "sha256" in r.stderr


def crudo_ingresos(tmp_path) -> Path:
    """datos/crudo con ech_ingresos/ capturado desde los fixtures de F3.1 (sin red)."""
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from ech_ingresos_captura import Planilla, capturar

    w = "https://www5.ine.gub.uy/documents/ingresos/"
    sitio = {f"{w}{c}.xlsx": (FIXTURES / "ech_ingresos" / f"{c}.xlsx").read_bytes() for c in ("ECHING07", "ECHING09")}
    c = tmp_path / "crudo_ingresos"
    capturar([Planilla(k, f"{w}{k}.xlsx") for k in ("ECHING07", "ECHING09")], c, sitio.__getitem__, hoy="2026-11-21")
    return c


def crudo_mec(tmp_path) -> Path:
    """datos/crudo con mec_anuario/ capturado desde los fixtures de F4.1 (sin red; 2020–2022 dan error)."""
    import yaml

    sys.path.insert(0, str(RAIZ / "pipeline"))
    from mec_anuario_captura import capturar_anuarios

    fuente = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))
    sitio = {fuente["anuarios"][a]["url"]: (FIXTURES / "mec_anuario" / f"{a}.xlsx").read_bytes() for a in (2023, 2024)}

    def bajar(url):
        if url not in sitio:
            raise OSError("404")
        return sitio[url]
    c = tmp_path / "crudo_mec"
    capturar_anuarios(c, fuente, bajar, hoy="2026-11-23")
    return c


def crudo_pobreza(tmp_path) -> Path:
    """datos/crudo con ine_pobreza/ capturado desde los fixtures de F6.1 (sin red)."""
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from ine_pobreza_captura import capturar_pobreza

    fuente = yaml.safe_load((RAIZ / "fuentes" / "ine_ech_pobreza.yml").read_text(encoding="utf-8"))
    fix = FIXTURES / "ine_pobreza"
    sitio = {i["url"]: (fix / f"informe_pobreza_{a}.html").read_bytes() for a, i in fuente["informes"].items()}
    sitio[fuente["lineas"]["url"]] = (fix / "CBA_LP_LI M2017.xls").read_bytes()
    c = tmp_path / "crudo_pobreza"
    capturar_pobreza(c, fuente, sitio.__getitem__, hoy="2026-12-28")
    return c


def crudo_victimizacion(tmp_path) -> Path:
    """datos/crudo con ine_victimizacion/ capturado desde los fixtures de F5.y2 (sin red)."""
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from ine_victimizacion_captura import capturar_victimizacion

    fuente = yaml.safe_load((RAIZ / "fuentes" / "ine_ech_victimizacion.yml").read_text(encoding="utf-8"))
    sitio = {i["url"]: (FIXTURES / "ine_victimizacion" / i["fixture"]).read_bytes() for i in fuente["informes"].values()}
    c = tmp_path / "crudo_victimizacion"
    capturar_victimizacion(c, fuente, sitio.__getitem__, hoy="2026-12-29")
    return c


def test_crudos_de_ingresos_suben_y_bajan_como_xlsx(gh, tmp_path):
    """F3.4c (#139, AC-I4): los originales de ingresos van al release crudos con su extensión, sin cambios."""
    c = crudo_ingresos(tmp_path)
    r = correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_ingresos")
    assert r.returncode == 0, r.stderr
    from ech_ingresos_captura import leer_registro, verificar

    reg = leer_registro(c)
    subidos = sorted(p.name for p in (gh / "crudos").iterdir())
    assert [n for n in subidos if n.endswith(".xlsx")] == sorted(f"ech_ingresos-{x['sha256'][:12]}.xlsx" for x in reg)
    assert any(n.startswith("ech_ingresos-capturas-0002-") for n in subidos)
    limpio = tmp_path / "runner"
    r = correr("scripts/crudos_carpeta.py", "bajar", "--crudo", limpio, "--carpeta", "ech_ingresos")
    assert r.returncode == 0, r.stderr
    for x in leer_registro(limpio):
        verificar(limpio, x)
        assert (limpio / x["archivo"]).read_bytes() == (c / x["archivo"]).read_bytes()


def test_recapturar_sin_cambios_y_revertir_no_rompe_el_release(gh, tmp_path):
    """Revisión de #143: ech_ingresos reescribe `ultima_corrida` en cada captura y una vuelta atrás (A → B → A)
    cambia `vigente` sin sumar capturas. Subir otra vez no puede dejar dos registros con el mismo número."""
    from ech_ingresos_captura import Planilla, capturar, leer_registro

    w = "https://www5.ine.gub.uy/documents/ingresos/"
    a = (FIXTURES / "ech_ingresos" / "ECHING07.xlsx").read_bytes()
    entrada, salida = zipfile.ZipFile(io.BytesIO(a)), io.BytesIO()  # B: una revisión, otro texto en la planilla
    with zipfile.ZipFile(salida, "w") as z:
        for i in entrada.infolist():
            d = entrada.read(i.filename)
            z.writestr(i, d.replace(b"noviembre 2026", b"diciembre 2026") if i.filename.endswith("sharedStrings.xml") else d)
    b = salida.getvalue()
    pl, c = [Planilla("ECHING07", f"{w}ECHING07.xlsx")], tmp_path / "crudo"

    def ciclo(contenido, hoy):
        capturar(pl, c, {pl[0].url: contenido}.__getitem__, hoy=hoy)
        assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_ingresos").returncode == 0

    ciclo(a, "2026-11-21")
    ciclo(a, "2026-12-21")  # sin cambios: no se sube otro registro
    registros = [p.name for p in (gh / "crudos").iterdir() if p.name.startswith("ech_ingresos-capturas-")]
    assert len(registros) == 1
    ciclo(b, "2027-01-10")  # revisión: 2 capturas
    ciclo(a, "2027-02-10")  # vuelta atrás: siguen siendo 2 capturas, cambia la vigente
    registros = sorted(p.name for p in (gh / "crudos").iterdir() if p.name.startswith("ech_ingresos-capturas-"))
    assert [n.split("-")[2] for n in registros] == ["0001", "0002", "0003"]
    limpio = tmp_path / "runner"
    r = correr("scripts/crudos_carpeta.py", "bajar", "--crudo", limpio, "--carpeta", "ech_ingresos")
    assert r.returncode == 0, r.stderr
    assert [x["vigente"] for x in leer_registro(limpio)] == [True, False]  # el último registro: A vigente


def test_subir_desde_un_registro_desactualizado_falla_y_no_toca_el_release(gh, tmp_path):
    """Revisión de #143: subir desde una copia local con menos capturas que crudos no puede hacerla retroceder."""
    viejo = crudo_ech(tmp_path / "viejo", ("2024_09",))
    nuevo = crudo_ech(tmp_path / "nuevo", ("2024_09", "2026_09"))
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", viejo, "--carpeta", "ech_mt").returncode == 0
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", nuevo, "--carpeta", "ech_mt").returncode == 0
    antes = sorted(p.name for p in (gh / "crudos").iterdir())
    r = correr("scripts/crudos_carpeta.py", "subir", "--crudo", viejo, "--carpeta", "ech_mt")
    assert r.returncode != 0 and "desactualizado" in r.stderr
    assert sorted(p.name for p in (gh / "crudos").iterdir()) == antes
    r = correr("scripts/crudos_carpeta.py", "bajar", "--crudo", tmp_path / "runner", "--carpeta", "ech_mt")
    assert r.returncode == 0 and json.loads(r.stdout)["capturas"] == 2


def test_conseguir_originales_baja_tambien_las_carpetas(gh, tmp_path):
    c = crudo_ech(tmp_path)
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", c, "--carpeta", "ech_mt").returncode == 0
    ci = crudo_ingresos(tmp_path)
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", ci, "--carpeta", "ech_ingresos").returncode == 0
    cm = crudo_mec(tmp_path)  # F4.4: los anuarios del MEC
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", cm, "--carpeta", "mec_anuario").returncode == 0
    cp = crudo_pobreza(tmp_path)  # F6.3b2: los informes (.html) y la planilla de líneas (.xls)
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", cp, "--carpeta", "ine_pobreza").returncode == 0
    cv = crudo_victimizacion(tmp_path)  # F5.y4: los informes de victimización
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", cv, "--carpeta", "ine_victimizacion").returncode == 0
    mi = tmp_path / "crudo_mi" / "mi_delitos"  # F5.8: los delitos y la capa de seccionales, la misma carpeta
    mi.mkdir(parents=True)
    kml = (FIXTURES / "mi_delitos" / "seccionalespoliciales-kml.kml").read_bytes()
    (mi / "capa.kml").write_bytes(kml)
    (mi / "capturas.json").write_text(json.dumps({"capturas": [{
        "id": "mi_delitos:x", "archivo": "mi_delitos/capa.kml", "sha256": hashlib.sha256(kml).hexdigest()}]}))
    assert correr("scripts/crudos_carpeta.py", "subir", "--crudo", mi.parent, "--carpeta", "mi_delitos").returncode == 0
    shutil.copy(FIXTURES / "ine_2023_mini.zip", gh / "crudos" / ORIGINAL)
    destino = tmp_path / "crudo"
    r = correr("scripts/conseguir_originales.py", "--crudo", destino, "--sin-subir")
    assert r.returncode == 0, r.stderr
    assert (destino / ORIGINAL).exists() and (destino / "ech_mt" / "capturas.json").exists()
    assert f"| {ECH} | `ech_mt/` (2 informes) | release crudos |" in r.stdout
    assert (destino / "ech_ingresos" / "capturas.json").exists() and (destino / "ech_ingresos" / "ECHING07.xlsx").exists()
    assert (destino / "mi_delitos" / "capa.kml").read_bytes() == kml
    for n in ("informe_2024.html", "informe_2025.html", "lineas.xls"):
        assert (destino / "ine_pobreza" / n).read_bytes() == (cp / "ine_pobreza" / n).read_bytes()
    for n in ("informe_2024-S2.html", "informe_2025.html"):
        assert (destino / "ine_victimizacion" / n).read_bytes() == (cv / "ine_victimizacion" / n).read_bytes()
    assert (destino / "mec_anuario" / "2024.xlsx").read_bytes() == (FIXTURES / "mec_anuario" / "2024.xlsx").read_bytes()


def test_las_fuentes_a_procesar_son_las_activas_y_las_que_se_cargan_con_la_geografia_primero():
    from comun.registro import a_procesar, cargar_fuentes

    fuentes = cargar_fuentes(RAIZ / "fuentes")
    assert fuentes[ECH]["estado"] == "activa" and fuentes[ECH]["carpeta_original"] == "ech_mt"
    # el Censo (territorios) antes que las demás
    assert [f["id"] for f in a_procesar(fuentes)] == [FUENTE, "mi_seccionales", "ine_ech_ingresos_series", ECH,
                                                     "ine_ech_microdatos", "ine_ech_microdatos_pobreza", "ine_ech_pobreza",
                                                     "ine_ech_victimizacion",
                                                     "ine_poblacion_estimaciones_rev2025",
                                                     "ine_poblacion_proyecciones_rev2025", "mec_anuario_educacion", "mi_delitos"]


def test_una_fuente_con_carpeta_sin_originales_se_omite_y_una_activa_de_un_archivo_falla(crudo, tmp_path):
    """Como el paso «Datos del fixture» de CI: solo el zip del Censo en crudo."""
    r = correr("pipeline/correr.py", "--crudo", crudo, "--salida", tmp_path / "salida", "--argumentos", ARG_FIXTURE,
               "--sin-pmtiles")
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["fuentes"][FUENTE]["resultado"] == "nuevo" and res["fuentes"][ECH]["resultado"] == "omitida"
    # #441: una fuente activa de un archivo que no trae territorios (la población del INE) también se omite
    assert res["fuentes"]["ine_poblacion_estimaciones_rev2025"]["resultado"] == "omitida"
    assert res["errores"] == [] and res["web"]
    (crudo / ORIGINAL).unlink()  # una fuente activa sin original sí es un error
    r = correr("pipeline/correr.py", "--crudo", crudo, "--salida", tmp_path / "salida2", "--sin-pmtiles")
    assert r.returncode != 0 and json.loads(r.stdout.strip().splitlines()[-1])["fuentes"][FUENTE]["resultado"] == "error"


# F3.6 (#130, AC-I19): la corrida semanal captura las planillas de ingresos y sube lo nuevo a crudos

def test_el_workflow_de_datos_captura_y_sube_los_ingresos():
    pasos = yaml.safe_load((RAIZ / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8"))["jobs"]["datos"]["steps"]
    nombres = [p.get("name", "") for p in pasos]
    i = {n: nombres.index(n) for n in ("Conseguir originales", "Capturar ingresos (INE)",
                                       "Subir originales nuevos de ingresos a crudos", "Procesar")}
    assert i["Conseguir originales"] < i["Capturar ingresos (INE)"] < i["Subir originales nuevos de ingresos a crudos"] < i["Procesar"]
    assert "pipeline/ech_ingresos_captura.py --crudo datos/crudo" in pasos[i["Capturar ingresos (INE)"]]["run"]
    assert "crudos_carpeta.py subir --crudo datos/crudo --carpeta ech_ingresos" in pasos[i["Subir originales nuevos de ingresos a crudos"]]["run"]


def test_ciclo_semanal_de_ingresos_captura_una_revision_y_la_deja_en_crudos(gh, tmp_path):
    """Lo que hace el workflow, cuatro semanas: bajar de crudos, capturar del INE, subir lo nuevo."""
    from ech_ingresos_captura import Planilla, capturar, leer_registro

    w = "https://www5.ine.gub.uy/documents/ingresos/"
    a = (FIXTURES / "ech_ingresos" / "ECHING07.xlsx").read_bytes()
    entrada, salida = zipfile.ZipFile(io.BytesIO(a)), io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:  # la revisión de la segunda semana
        for i in entrada.infolist():
            d = entrada.read(i.filename)
            z.writestr(i, d.replace(b"noviembre 2026", b"diciembre 2026") if i.filename.endswith("sharedStrings.xml") else d)
    b = salida.getvalue()
    pl = [Planilla("ECHING07", f"{w}ECHING07.xlsx")]

    def semana(runner, contenido, hoy):
        if any((gh / "crudos").glob("ech_ingresos-capturas-*.json")):
            assert correr("scripts/crudos_carpeta.py", "bajar", "--crudo", runner, "--carpeta", "ech_ingresos").returncode == 0
        capturar(pl, runner, {pl[0].url: contenido}.__getitem__, hoy=hoy)
        r = correr("scripts/crudos_carpeta.py", "subir", "--crudo", runner, "--carpeta", "ech_ingresos")
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)["subidos"]

    assert semana(tmp_path / "s1", a, "2026-11-23") == 2      # el original y el registro
    assert semana(tmp_path / "s2", a, "2026-11-30") == 0      # sin cambios: nada
    assert semana(tmp_path / "s3", b, "2026-12-07") == 2      # la revisión y el registro nuevo
    limpio = tmp_path / "s4"
    assert correr("scripts/crudos_carpeta.py", "bajar", "--crudo", limpio, "--carpeta", "ech_ingresos").returncode == 0
    reg = leer_registro(limpio)
    assert [c["vigente"] for c in reg] == [False, True] and reg[-1]["descargado"] == "2026-12-07"


# F2.7 (#46, AC-L22): la corrida semanal captura los informes nuevos de mercado de trabajo y los sube a crudos

def test_el_workflow_de_datos_captura_y_sube_mercado_de_trabajo():
    pasos = yaml.safe_load((RAIZ / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8"))["jobs"]["datos"]["steps"]
    nombres = [p.get("name", "") for p in pasos]
    captura, subida = "Capturar mercado de trabajo (INE)", "Subir informes nuevos de mercado de trabajo a crudos"
    i = {n: nombres.index(n) for n in ("Conseguir originales", captura, subida, "Procesar")}
    assert i["Conseguir originales"] < i[captura] < i[subida] < i["Procesar"]
    assert "pipeline/ech_captura.py --crudo datos/crudo" in pasos[i[captura]]["run"]
    # si el INE no responde, la corrida sigue con lo que ya está en crudos; el fallo se ve (pipefail con tee)
    assert pasos[i[captura]]["continue-on-error"] is True and pasos[i[captura]]["shell"] == "bash"
    assert pasos[i[captura]]["timeout-minutes"] <= 15  # un INE lento no se come los 60 min del job
    assert "crudos_carpeta.py subir --crudo datos/crudo --carpeta ech_mt" in pasos[i[subida]]["run"]


def test_ciclo_semanal_de_mercado_de_trabajo_captura_el_informe_nuevo_y_lo_deja_en_crudos(gh, tmp_path):
    """Lo que hace el workflow, cuatro semanas: bajar de crudos, capturar del INE, subir lo nuevo. Un informe ya
    capturado no se vuelve a bajar; el del mes nuevo entra como captura nueva y vigente."""
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from ech_captura import capturar, leer_registro
    from ech_descubrimiento import Informe

    from comun.periodos import trimestre_movil

    w = "https://www5.ine.gub.uy/documents/ECH/"
    sitio = {f"{w}{i}.html": (FIXTURES / "ech_mt" / f"ech_mt_{i}.html").read_bytes() for i in ("2024_09", "2026_09")}
    publicados = [Informe(trimestre_movil(int(i[:4]), int(i[5:])), f"https://www.gub.uy/x-{i}", f"{w}{i}.html")
                  for i in ("2024_09", "2026_09")]
    bajados: list[str] = []

    def bajar(url: str) -> bytes:
        bajados.append(url)
        return sitio[url]

    def semana(runner, informes, hoy):
        if any((gh / "crudos").glob("ech_mt-capturas-*.json")):
            assert correr("scripts/crudos_carpeta.py", "bajar", "--crudo", runner, "--carpeta", "ech_mt").returncode == 0
        capturar(informes, runner, bajar, hoy=hoy)
        r = correr("scripts/crudos_carpeta.py", "subir", "--crudo", runner, "--carpeta", "ech_mt")
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)["subidos"]

    assert semana(tmp_path / "s1", publicados[:1], "2026-11-23") == 2  # el informe y el registro
    assert semana(tmp_path / "s2", publicados[:1], "2026-11-30") == 0  # sin informe nuevo: nada se baja ni se sube
    assert semana(tmp_path / "s3", publicados, "2026-12-07") == 2      # el informe del mes nuevo y el registro
    assert bajados == [f"{w}2024_09.html", f"{w}2026_09.html"]       # cada informe se bajó una sola vez
    limpio = tmp_path / "s4"
    assert correr("scripts/crudos_carpeta.py", "bajar", "--crudo", limpio, "--carpeta", "ech_mt").returncode == 0
    reg = leer_registro(limpio)
    assert [(c["periodo"], c["vigente"], c["descargado"]) for c in reg] == [
        (publicados[0].periodo.etiqueta, True, "2026-11-23"), (publicados[1].periodo.etiqueta, True, "2026-12-07")]


# F5.8 (#312, AC-C23): la corrida semanal captura los delitos del MI y avisa si cambió la capa de seccionales

def test_el_workflow_de_datos_captura_y_sube_la_pobreza():
    """AC-PB25: la corrida semanal captura los informes y las líneas, y avisa de un informe nuevo."""
    pasos = yaml.safe_load((RAIZ / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8"))["jobs"]["datos"]["steps"]
    nombres = [p.get("name", "") for p in pasos]
    orden = ["Conseguir originales", "Capturar pobreza (INE)", "Subir originales nuevos de pobreza a crudos", "Procesar"]
    i = [nombres.index(n) for n in orden]
    assert i == sorted(i)
    captura, novedades = pasos[i[1]], pasos[nombres.index("Novedades de los informes de pobreza (INE)")]
    assert i[2] < nombres.index("Novedades de los informes de pobreza (INE)") < i[3]
    assert "pipeline/ine_pobreza_captura.py --crudo datos/crudo" in captura["run"]
    assert "pipeline/ine_pobreza_novedades.py" in novedades["run"]
    assert all(p["continue-on-error"] is True and p["shell"] == "bash" and p["timeout-minutes"] <= 15
               and "GITHUB_STEP_SUMMARY" in p["run"] for p in (captura, novedades))
    assert "crudos_carpeta.py subir --crudo datos/crudo --carpeta ine_pobreza" in pasos[i[2]]["run"]


def test_el_workflow_de_datos_captura_y_sube_la_victimizacion():
    """AC-VI17: la corrida semanal captura los informes del registro y avisa de uno nuevo."""
    pasos = yaml.safe_load((RAIZ / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8"))["jobs"]["datos"]["steps"]
    nombres = [p.get("name", "") for p in pasos]
    i = [nombres.index(n) for n in ("Conseguir originales", "Capturar victimización (INE)",
                                    "Subir originales nuevos de victimización a crudos",
                                    "Novedades de los informes de victimización (INE)", "Procesar")]
    assert i == sorted(i)
    captura, subida, novedades = (pasos[k] for k in i[1:4])
    assert "pipeline/ine_victimizacion_captura.py --crudo datos/crudo" in captura["run"]
    assert "crudos_carpeta.py subir --crudo datos/crudo --carpeta ine_victimizacion" in subida["run"]
    assert "pipeline/ine_victimizacion_novedades.py" in novedades["run"]
    assert all(p["continue-on-error"] is True and p["shell"] == "bash" and p["timeout-minutes"] <= 15
               and "GITHUB_STEP_SUMMARY" in p["run"] for p in (captura, novedades))


def test_el_workflow_de_datos_captura_y_sube_los_datos_del_mi():
    pasos = yaml.safe_load((RAIZ / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8"))["jobs"]["datos"]["steps"]
    nombres = [p.get("name", "") for p in pasos]
    # el issue dice que la capa está guardada en «crudos»: se sube antes de abrirlo
    orden = ["Conseguir originales", "Capturar delitos y seccionales (MI)", "Subir capturas nuevas del MI a crudos",
             "Novedades de la capa de seccionales (MI)", "Procesar"]
    i = [nombres.index(n) for n in orden]
    assert i == sorted(i)
    captura, subida, novedades = (pasos[k] for k in i[1:4])
    assert "pipeline/mi_delitos_captura.py --crudo datos/crudo" in captura["run"]
    assert "mi_seccionales_novedades.py --crudo datos/crudo --issues" in novedades["run"]
    assert all(p["continue-on-error"] is True and p["shell"] == "bash" and p["timeout-minutes"] <= 15
               for p in (captura, novedades))
    assert "crudos_carpeta.py subir --crudo datos/crudo --carpeta mi_delitos" in subida["run"]
