"""F5.y2 (#472): registro de la victimización de la ECH (AC-VI1, D-VI.1 a D-VI.4) y sus fixtures."""

import importlib.util
import re
import sys

from comun.periodos import TIPOS_PERIODO
from comun.registro import RAIZ, cargar_fuentes, validar_fuente

_spec = importlib.util.spec_from_file_location("recortar_victimizacion",
                                               RAIZ / "scripts" / "recortar_fixtures_ine_victimizacion.py")
recortar_victimizacion = importlib.util.module_from_spec(_spec)
sys.modules["recortar_victimizacion"] = recortar_victimizacion
_spec.loader.exec_module(recortar_victimizacion)
tablas = recortar_victimizacion.tablas

FIX = RAIZ / "tests" / "fixtures" / "ine_victimizacion"
F = cargar_fuentes(RAIZ / "fuentes")["ine_ech_victimizacion"]
SHA = re.compile(r"^[0-9a-f]{64}$")
PERIODO = re.compile(r"^\d{4}(-S[12])?$")


def titulos(nombre: str) -> list[str]:
    html = (FIX / nombre).read_bytes().decode("utf-8")
    return [" ".join(re.sub(r"<[^>]+>", "", c).split())
            for c in re.findall(r"<caption[^>]*>(.*?)</caption>", html, re.S)]


def tabla(nombre: str, numero: str) -> list[list[str]]:
    """La tabla del cuadro `numero` («2b») del fixture."""
    i = next(i for i, t in enumerate(titulos(nombre)) if t.startswith(f"Cuadro {numero}:"))
    return tablas((FIX / nombre).read_bytes())[i]


def test_valida_en_preparacion_y_se_carga_desde_f5_y4():
    assert validar_fuente(F, "ine_ech_victimizacion.yml") == []
    assert F["estado"] == "en preparación" and F["cargar"] is True
    assert F["temas"] == ["Seguridad"]


def test_solo_el_pais_d_vi_1():
    assert F["niveles_publicados"] == ["pais"] and F["nivel_mas_detallado"] == "pais"


def test_cada_informe_con_su_pagina_archivo_sha256_y_periodos_ac_vi1():
    assert set(F["informes"]) == {"2024-S2", "2025-S1", "2025", "2026-S1"}
    for clave, inf in F["informes"].items():
        assert inf["pagina"].startswith("https://www.gub.uy/instituto-nacional-estadistica/comunicacion/"), clave
        assert inf["url"].startswith("https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Vitimizacion/")
        assert inf["url"].endswith(".html") and " " not in inf["url"] and inf["formato"] == "html"
        assert SHA.match(inf["sha256"]) and re.fullmatch(r"\d\d/\d\d/\d{4}", inf["publicado"])
        assert clave in inf["periodos"] and all(PERIODO.match(p) for p in inf["periodos"])
        assert (FIX / inf["fixture"]).exists(), inf["fixture"]


def test_semestres_desde_2024_s2_y_anios_desde_2025_d_vi_2():
    assert {"semestre", "anio"} <= set(TIPOS_PERIODO)
    periodos = {p for inf in F["informes"].values() for p in inf["periodos"]}
    assert min(p for p in periodos if "-S" in p) == "2024-S2"
    assert {p for p in periodos if "-S" not in p} == {"2025"}


def test_catalogo_d_vi_4():
    ind = {i["id"]: i for i in F["indicadores"]}
    assert all(c.startswith("vict_") for c in ind)
    con_margen = {c for c, i in ind.items() if i.get("margen")}
    assert con_margen == {"vict_prevalencia_hogares", "vict_prevalencia_personas", "vict_robos_hogares",
                          "vict_eventos_personas"}
    # estafas, solo de personas: en hogares el INE publica «..» (no corresponde)
    assert "aperturas" not in ind["vict_robos_hogares"]
    assert list(ind["vict_percepcion_noche"]["aperturas"][0]["categorias"]) == [
        "Muy seguro/a", "Seguro/a", "Inseguro/a", "Muy inseguro/a"]


def test_cada_apertura_tiene_su_codigo():
    codigos = [c for i in F["indicadores"] for a in i.get("aperturas", []) for c in a["categorias"].values()]
    assert len(codigos) == len(set(codigos)) == 10
    assert all(c.startswith(f"{i['id']}_") for i in F["indicadores"] for a in i.get("aperturas", [])
               for c in a["categorias"].values())


def test_cada_cuadro_del_catalogo_esta_en_los_informes():
    """Los cuadros se buscan por título (AC-VI5). Los de eventos con violencia, solo en el anual (`con_violencia`)."""
    assert [k for k, inf in F["informes"].items() if inf.get("con_violencia")] == ["2025"]
    for inf in F["informes"].values():
        ts = [t.lower() for t in titulos(inf["fixture"])]
        for i in F["indicadores"]:
            esta = any(i["cuadro"].lower() in t for t in ts)
            assert esta == (inf.get("con_violencia", False) or "violencia" not in i["cuadro"]), (inf["fixture"], i["cuadro"])


def test_fixtures_chicos_sin_imagenes_ni_estilos():
    nombres = sorted(p.name for p in FIX.glob("*.html"))
    assert nombres == sorted(inf["fixture"] for inf in F["informes"].values())
    for n in nombres:
        datos = (FIX / n).read_bytes()
        assert len(datos) < 60_000, n
        assert b"data:image" not in datos and b"data:text/css" not in datos and b"<script" not in datos, n


def test_cuadros_de_cada_fixture():
    assert [t.split(":")[0] for t in titulos("victimizacion_2025.html")] == [
        "Cuadro 1", "Cuadro 2", "Cuadro 2b", "Cuadro 3", "Cuadro 4", "Cuadro 5", "Cuadro 6", "Cuadro 6b", "Cuadro 7",
        "Cuadro 8"]
    for n in ("victimizacion_2024-S2.html", "victimizacion_2025-S1.html", "victimizacion_2026-S1.html"):
        assert [t.split(":")[0] for t in titulos(n)] == ["Cuadro 1", "Cuadro 2", "Cuadro 3", "Cuadro 4"], n


def test_valores_de_referencia_ac_vi10():
    """Los dos formatos del margen (AC-VI7): entre paréntesis o en su columna (2024-S2 y el Cuadro 4 del anual)."""
    assert tabla("victimizacion_2025.html", "4")[1:3] == [["Hogares", "4,0", "0,3"], ["Personas", "2,8", "0,3"]]
    assert tabla("victimizacion_2025.html", "2")[1] == ["Robos", "40,3", "23,9 (2,9)", "16,4 (2,5)"]
    assert tabla("victimizacion_2024-S2.html", "2")[1] == ["Robos", "55,2", "31,7", "8,3", "23,5", "4,2"]
    assert tabla("victimizacion_2024-S2.html", "4")[1] == ["Hogares", "5,2", "0,5"]
    # la republicación (D-VI.3): el 2024-S2 del informe 2026-S1, con una llamada «(2)» pegada al margen
    assert tabla("victimizacion_2026-S1.html", "4")[1] == ["Segundo semestre 2024", "5,2 (0,5)(2)", "3,6 (0,4)"]
