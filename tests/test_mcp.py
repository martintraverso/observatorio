"""MCP.2 (#261): el servidor MCP del observatorio (servidor_mcp/), sobre la base del fixture (o la completa)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import anyio
import duckdb
import pydantic_core
import pytest
from mcp import StdioServerParameters
from mcp.client import Client
from observatorio_mcp import busqueda, comparar, datos, valores
from observatorio_mcp.datos import Base, ErrorDatos, obtener_base
from observatorio_mcp.servidor import crear_servidor

RAIZ = Path(__file__).resolve().parents[1]
HERRAMIENTAS = {"listar_fuentes", "buscar_territorios", "buscar_indicadores", "obtener_valores",
                "obtener_serie", "comparar", "resumen_territorio"}


@pytest.fixture(scope="module")
def base(salida) -> Base:
    return Base(salida / "observatorio.duckdb", "datos-prueba")


@pytest.fixture(scope="module")
def servidor(base):
    return crear_servidor(base)


def conversar(servidor, fn):
    async def correr():
        async with Client(servidor) as c:
            return await fn(c)
    return anyio.run(correr)


def test_mcp3_lista_herramientas_en_espanol_y_el_recurso_de_reglas(servidor):
    """AC-MCP3: el cliente en memoria del SDK lista cada herramienta, con descripción en español y esquema JSON, y el
    recurso observatorio://reglas."""
    async def f(c):
        return await c.list_tools(), await c.list_resources(), await c.read_resource("observatorio://reglas")
    herramientas, recursos, reglas = conversar(servidor, f)
    assert {t.name for t in herramientas.tools} == HERRAMIENTAS
    for t in herramientas.tools:
        assert t.description and any(p in t.description for p in (" las ", " de ", " del ")), t.name
        assert t.input_schema["type"] == "object"
    assert [str(r.uri) for r in recursos.resources] == ["observatorio://reglas"]
    assert "Nunca se suman territorios" in reglas.contents[0].text


def test_mcp3_observatorio_mcp_arranca_un_servidor_stdio(salida):
    """AC-MCP3: el comando del paquete arranca un servidor stdio (acá, `python -m observatorio_mcp` con OBS_MCP_DB)."""
    params = StdioServerParameters(command=sys.executable, args=["-m", "observatorio_mcp"], cwd=str(RAIZ / "servidor_mcp"),
                                   env={**os.environ, "OBS_MCP_DB": str(salida / "observatorio.duckdb")})
    async def correr():
        async with Client(params) as c:
            return [t.name for t in (await c.list_tools()).tools]
    assert set(anyio.run(correr)) == HERRAMIENTAS


def test_mcp4_las_instrucciones_dicen_datos_reglas_y_como_citar(servidor):
    """AC-MCP4: en no más de 12 líneas, qué son los datos (fuentes, años, niveles), las cuatro reglas de §4 y que cada
    número se cita con su fuente y su período."""
    async def leer(c):
        return c.instructions
    texto = conversar(servidor, leer)
    lineas = texto.splitlines()
    assert len(lineas) <= 12
    assert "Censo 2023" in texto and "release datos-prueba" in texto and "Niveles:" in texto
    for regla in ("nunca sumes territorios", "estimación", "captura", "nivel más cercano"):
        assert regla in texto, regla
    assert "Citá cada número con su fuente y su período" in texto
    assert "no lo completes con cifras de memoria" in texto  # MCP.6 (#265): la pregunta 4 de mcp_preguntas.md


def test_mcp6_la_base_se_abre_en_solo_lectura_y_ninguna_herramienta_acepta_sql(servidor):
    """AC-MCP6: la base es de solo lectura y ninguna herramienta recibe SQL, ni nombres de tabla o columna."""
    with pytest.raises(duckdb.Error):
        servidor._conexion.execute("create table intruso (a int)")
    herramientas = conversar(servidor, lambda c: c.list_tools()).tools
    for t in herramientas:
        props = set(t.input_schema.get("properties", {}))
        assert not props & {"sql", "consulta", "query", "tabla", "columna", "table", "column"}, t.name


def test_mcp7_listar_fuentes_trae_cada_fuente_activa_con_su_ultima_captura_y_su_cita(servidor, base):
    """AC-MCP7: cada fuente activa, con nombre, organismo, licencia, página, frecuencia, última captura (archivo,
    sha256, fecha) y el texto para citarla; el resultado dice de qué release es."""
    r = conversar(servidor, lambda c: c.call_tool("listar_fuentes", {}))
    datos_ = json.loads(r.content[0].text)
    activas = {f for (f,) in duckdb.connect(str(base.ruta), read_only=True).execute(
        "select id from fuentes where estado = 'activa'").fetchall()}
    assert datos_["release"] == "datos-prueba"
    assert {f["id"] for f in datos_["fuentes"]} == activas
    for f in datos_["fuentes"]:
        assert all(f[k] for k in ("nombre", "organismo", "licencia", "pagina", "frecuencia")), f["id"]
        c = f["ultima_captura"]
        assert f["organismo"] in f["cita"]
        if c is None:  # fuente activa sin capturas en esta base (en el fixture solo se carga el Censo)
            assert "Archivo" not in f["cita"]
            continue
        assert c["archivo"] and len(c["sha256"]) == 64 and c["fecha_proceso"]
        assert c["sha256"][:12] in f["cita"] and c["archivo"] in f["cita"]
    assert any(f["ultima_captura"] for f in datos_["fuentes"])


# ---------------------------------------------------------------- AC-MCP5: bajar, cachear y andar sin red

class _Release(BaseHTTPRequestHandler):
    """Un GitHub de mentira: /latest con la etiqueta y el asset, y el asset."""
    def do_GET(self):  # noqa: N802
        srv = self.server
        srv.pedidos.append(self.path)
        if self.path == "/latest":
            assets = [] if srv.sin_asset else [{
                "name": "observatorio.duckdb", "browser_download_url": f"http://127.0.0.1:{srv.server_port}/base",
                "size": len(srv.contenido), "digest": "sha256:" + (srv.digest or hashlib.sha256(srv.contenido).hexdigest())}]
            cuerpo = json.dumps({"tag_name": srv.tag, "assets": assets}).encode()
        elif self.path == "/base":
            cuerpo = srv.contenido
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        # `cortar`: anuncia el largo entero y manda la mitad (una conexión que se corta)
        self.wfile.write(cuerpo[: len(cuerpo) // 2] if (srv.cortar and self.path == "/base") else cuerpo)

    def log_message(self, *a):
        pass


@pytest.fixture
def github(monkeypatch, tmp_path):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Release)
    srv.tag, srv.contenido, srv.pedidos = "datos-1", b"base uno", []
    srv.sin_asset, srv.cortar, srv.digest = False, False, None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.delenv("OBS_MCP_DB", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("OBS_MCP_API", f"http://127.0.0.1:{srv.server_port}/latest")
    yield srv
    srv.shutdown()


def test_mcp5_baja_la_base_del_ultimo_release_y_la_guarda_con_su_etiqueta(github):
    b = obtener_base(ahora=1000)
    assert b.release == "datos-1" and b.ruta.read_bytes() == b"base uno" and b.ruta.parent == datos.carpeta_cache()
    assert json.loads((b.ruta.parent / "release.json").read_text())["release"] == "datos-1"


def test_mcp5_usa_la_cache_y_busca_un_release_nuevo_a_lo_sumo_una_vez_por_dia(github):
    obtener_base(ahora=1000)
    github.pedidos.clear()
    github.tag, github.contenido = "datos-2", b"base dos"
    b = obtener_base(ahora=1000 + 3600)  # a la hora: la caché, sin preguntar
    assert b.release == "datos-1" and github.pedidos == []
    b = obtener_base(ahora=1000 + 25 * 3600)  # al otro día: hay uno nuevo y lo baja
    assert b.release == "datos-2" and b.ruta.read_bytes() == b"base dos" and "/base" in github.pedidos


def test_mcp5_sin_red_usa_la_cache_y_dice_de_que_release(github, monkeypatch):
    obtener_base(ahora=1000)
    monkeypatch.setenv("OBS_MCP_API", "http://127.0.0.1:9/latest")  # nadie escucha
    b = obtener_base(ahora=1000 + 25 * 3600)
    assert b.release == "datos-1" and "Sin conexión" in b.nota and "datos-1" in b.nota


def test_mcp5_sin_red_y_sin_cache_el_error_dice_como_arreglarlo(github, monkeypatch):
    monkeypatch.setenv("OBS_MCP_API", "http://127.0.0.1:9/latest")
    with pytest.raises(ErrorDatos, match="Conectate a internet.*OBS_MCP_DB"):
        obtener_base(ahora=1000)


def test_mcp5_las_herramientas_avisan_si_los_datos_son_de_la_copia_sin_red(salida):
    s = crear_servidor(Base(salida / "observatorio.duckdb", "datos-1", "Sin conexión: se usan los datos del release datos-1."))
    r = json.loads(conversar(s, lambda c: c.call_tool("listar_fuentes", {})).content[0].text)
    assert r["release"] == "datos-1" and r["aviso"].startswith("Sin conexión")




def _al_otro_dia(github, **cambios):
    obtener_base(ahora=1000)
    github.tag, github.contenido = "datos-2", b"base dos, mas larga"
    for k, v in cambios.items():
        setattr(github, k, v)
    return obtener_base(ahora=1000 + 25 * 3600)


def test_mcp5_una_descarga_cortada_no_reemplaza_la_copia(github):
    """Revisión: el servidor anuncia el largo y corta a la mitad; la copia y su etiqueta quedan, con aviso, y no queda
    ningún temporal en la caché."""
    b = _al_otro_dia(github, cortar=True)
    assert b.release == "datos-1" and b.ruta.read_bytes() == b"base uno" and "incompleta" in b.nota
    assert sorted(p.name for p in b.ruta.parent.iterdir()) == ["observatorio.duckdb", "release.json"]


def test_mcp5_un_archivo_que_no_coincide_con_el_sha256_no_reemplaza_la_copia(github):
    b = _al_otro_dia(github, digest="0" * 64)
    assert b.release == "datos-1" and b.ruta.read_bytes() == b"base uno" and "sha256" in b.nota


def test_mcp5_un_release_sin_la_base_usa_la_copia(github):
    """Revisión: un «latest» sin observatorio.duckdb (un release que no es de datos) no tira el servidor."""
    b = _al_otro_dia(github, sin_asset=True)
    assert b.release == "datos-1" and "no tiene observatorio.duckdb" in b.nota


def test_mcp5_un_release_json_roto_se_toma_como_sin_copia(github):
    b = obtener_base(ahora=1000)
    (b.ruta.parent / "release.json").write_text("{a medio", encoding="utf-8")
    assert obtener_base(ahora=1001).release == "datos-1" and "/latest" in github.pedidos[-2:]


def test_mcp3_una_base_que_no_es_duckdb_da_un_mensaje_y_no_un_traceback(tmp_path, monkeypatch, capsys):
    from observatorio_mcp.servidor import main

    falsa = tmp_path / "observatorio.duckdb"
    falsa.write_bytes(b"no soy una base")
    monkeypatch.setenv("OBS_MCP_DB", str(falsa))
    assert main() == 1
    assert "no se pudo abrir la base" in capsys.readouterr().err


# ---------------------------------------------------------------- MCP.3 (#262): búsqueda, AC-MCP8…MCP11

def llamar(servidor, herramienta, argumentos):
    r = conversar(servidor, lambda c: c.call_tool(herramienta, argumentos))
    assert not r.is_error, r.content[0].text
    return json.loads(r.content[0].text)


def error_de(servidor, herramienta, argumentos) -> str:
    r = conversar(servidor, lambda c: c.call_tool(herramienta, argumentos))
    assert r.is_error
    return r.content[0].text


def test_mcp8_plegar_es_el_de_la_app_y_el_pipeline():
    """AC-MCP8: el plegado es el mismo de pipeline/web.py (y de app/src/lib/busqueda.ts)."""
    from web import plegar
    for texto in ("Paysandú", "  SAN   José ", "Tacuarembó", "Ñangapiré", "Juan José Castro", "Sección 05"):
        assert busqueda.plegar(texto) == plegar(texto)


@pytest.mark.parametrize("texto, esperado", [("flores", "departamento/07"), ("SAN JOSE", "departamento/16"),
                                             ("san josé", "departamento/16"), ("trinidad", "localidad/07320"),
                                             ("uruguay", "pais/UY"), ("07", "departamento/07"), ("0703", "seccion/0703")])
def test_mcp8_buscar_territorios_sin_tildes_ni_mayusculas(servidor, texto, esperado):
    """AC-MCP8: sin importar tildes ni mayúsculas, el primero es el esperado; cada resultado trae id, nivel, nombre,
    depto y padre."""
    r = llamar(servidor, "buscar_territorios", {"texto": texto})
    assert r["release"] == "datos-prueba"
    primero = r["territorios"][0]
    assert primero["id"].endswith("/" + esperado), r["territorios"][:3]
    for t in r["territorios"]:
        assert {"id", "nivel", "nombre", "depto", "padre"} <= set(t)


def test_mcp8_paysandu_devuelve_el_departamento_primero(servidor, base):
    """AC-MCP8: `buscar_territorios("paysandu")` devuelve `departamento/11` primero (antes que la localidad
    «Paysandu»). Con los datos completos; en el fixture, el mismo orden con Flores y su sección."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    if not con.execute("select 1 from territorios where id like '%/departamento/11'").fetchone():
        pytest.skip("el fixture no tiene Paysandú (corre con OBS_DATOS=completo)")
    r = llamar(servidor, "buscar_territorios", {"texto": "paysandu"})
    assert r["territorios"][0]["id"].endswith("/departamento/11")
    assert r["territorios"][0]["nombre"] == "Paysandú" and r["territorios"][0]["padre"] is None


def test_mcp8_el_padre_y_el_contexto(servidor):
    """AC-MCP8: la sección dice su padre (el departamento) y el contexto como la app."""
    t = llamar(servidor, "buscar_territorios", {"texto": "0701"})["territorios"][0]
    assert t["padre"] == {"id": "INE-2023/departamento/07", "nombre": "Flores"}
    assert t["depto"] == "07" and t["nivel"] == "seccion" and t["contexto"] == "Sección censal · Flores"


def test_mcp9_filtra_por_nivel_y_depto(servidor):
    """AC-MCP9: filtra por nivel y por depto (código o nombre); «sección 3» dentro de Flores es la 0703."""
    r = llamar(servidor, "buscar_territorios", {"nivel": "seccion", "depto": "Flores"})
    assert r["total"] == 6 and {t["nivel"] for t in r["territorios"]} == {"seccion"}
    assert {t["depto"] for t in r["territorios"]} == {"07"}
    assert llamar(servidor, "buscar_territorios", {"nivel": "seccion", "depto": "7"})["total"] == 6
    r = llamar(servidor, "buscar_territorios", {"texto": "sección 3", "nivel": "seccion", "depto": "07"})
    assert [t["id"] for t in r["territorios"]] == ["INE-2023/seccion/0703"]
    r = llamar(servidor, "buscar_territorios", {"texto": "Sección 3", "depto": "Flores"})  # sin nivel
    assert r["territorios"][0]["id"] == "INE-2023/seccion/0703"
    assert llamar(servidor, "buscar_territorios", {"texto": "7"})["total"] == 0  # como la app: 2 caracteres o más
    r = llamar(servidor, "buscar_territorios", {"texto": "flores", "nivel": "localidad"})
    assert all(t["nivel"] == "localidad" for t in r["territorios"])
    assert "Niveles:" in error_de(servidor, "buscar_territorios", {"texto": "x", "nivel": "provincia"})
    assert "departamento" in error_de(servidor, "buscar_territorios", {"depto": "Atlantida del Sur"})


def test_mcp9_como_mucho_20_por_defecto_con_hay_mas(servidor):
    """AC-MCP9: como mucho 20 resultados por defecto, con `hay_mas` y cuántos más hay."""
    r = llamar(servidor, "buscar_territorios", {"nivel": "segmento"})
    assert r["total"] > 20 and r["devueltos"] == len(r["territorios"]) == 20
    assert r["hay_mas"] is True and r["cuantos_mas"] == r["total"] - 20
    r = llamar(servidor, "buscar_territorios", {"texto": "flores"})
    assert r["hay_mas"] is (r["total"] > 20)


def test_mcp10_buscar_indicadores_trae_lo_que_hace_falta(servidor, base):
    """AC-MCP10: código, nombre, unidad, tema, fuente, niveles y períodos con datos, y `calculado` (es_derivado)."""
    r = llamar(servidor, "buscar_indicadores", {"texto": "personas"})
    i = r["indicadores"][0]
    assert i["codigo"] == "pob_total" and i["nombre"] == "Personas" and i["unidad"] == "personas"
    assert i["tema"] == "Población" and i["fuente"] and i["calculado"] is False
    con = duckdb.connect(str(base.ruta), read_only=True)
    niveles, periodos = con.execute("select niveles, periodos from indicadores_web where codigo = 'pob_total'").fetchone()
    assert i["niveles"] == list(niveles)
    assert i["periodos"]["cantidad"] == len(periodos) and i["periodos"]["ultimo"] == periodos[-1]
    derivados = dict(con.execute("select codigo, es_derivado from indicadores").fetchall())
    todos = llamar(servidor, "buscar_indicadores", {"limite": 100})["indicadores"]
    assert todos and all(x["calculado"] is bool(derivados[x["codigo"]]) for x in todos)


def test_mcp10_solo_fuentes_activas(base, tmp_path):
    """AC-MCP10 y D-MCP.7: con una fuente «en preparación» en una copia de la base, sus indicadores no aparecen."""
    import shutil
    copia = tmp_path / "observatorio.duckdb"
    shutil.copy(base.ruta, copia)
    with duckdb.connect(str(copia)) as con:
        fuente = con.execute("select fuente_id from indicadores where codigo = 'viviendas_total'").fetchone()[0]
        con.execute("update fuentes set estado = 'en preparación' where id = ?", [fuente])
        activos = {c for (c,) in con.execute("select i.codigo from indicadores i join fuentes f on f.id = i.fuente_id "
                                             "where f.estado = 'activa'").fetchall()}
    s = crear_servidor(Base(copia, "datos-prueba"))
    r = llamar(s, "buscar_indicadores", {"limite": 100})
    # #350: con los datos completos hay miles de activos; la página trae los primeros y el total los cuenta a todos
    assert {i["codigo"] for i in r["indicadores"]} <= activos and r["total"] == len(activos)
    assert r["devueltos"] == len(activos) or r["hay_mas"]
    assert "viviendas_total" not in activos and llamar(s, "buscar_indicadores", {"texto": "viviendas"})["total"] == 0


def test_mcp10_filtra_por_tema_y_nivel(servidor):
    """AC-MCP10: por tema (sin importar tildes) y por nivel: solo los que tienen datos en ese nivel."""
    r = llamar(servidor, "buscar_indicadores", {"tema": "poblacion"})
    # los tres del Censo; con los datos completos, también la población anual del INE (activa desde #441)
    codigos = {i["codigo"] for i in r["indicadores"]}
    assert {"pob_total", "pob_hombres", "pob_mujeres"} <= codigos <= {
        "pob_total", "pob_hombres", "pob_mujeres", "pob_estimada_30jun", "pob_proyectada_30jun"}
    assert r["total"] == len(codigos) and {i["tema"] for i in r["indicadores"]} == {"Población"}
    r = llamar(servidor, "buscar_indicadores", {"nivel": "segmento"})
    assert r["total"] and all("segmento" in i["niveles"] for i in r["indicadores"])
    r = llamar(servidor, "buscar_indicadores", {"texto": "personas", "nivel": "pais"})
    assert all("pais" in i["niveles"] for i in r["indicadores"])
    assert "Temas:" in error_de(servidor, "buscar_indicadores", {"tema": "Astronomía"})


def test_mcp11_limite_por_defecto_20_y_como_mucho_100(servidor):
    """AC-MCP11: cada herramienta con lista acepta `limite` de 1 a 100 (por defecto 20); más de 100 es un error."""
    herramientas = {t.name: t for t in conversar(servidor, lambda c: c.list_tools()).tools}
    for nombre in ("buscar_territorios", "buscar_indicadores"):
        lim = herramientas[nombre].input_schema["properties"]["limite"]
        assert lim["default"] == 20 and lim["maximum"] == 100 and lim["minimum"] == 1
        assert conversar(servidor, lambda c, n=nombre: c.call_tool(n, {"nivel": "segmento", "limite": 101})).is_error
    r = llamar(servidor, "buscar_territorios", {"nivel": "segmento", "limite": 100})
    # #350: con los datos completos, el tope de ~25 kB corta antes de 100 filas, y lo dice
    assert r["devueltos"] == min(100, r["total"]) or (0 < r["devueltos"] < 100 and r["hay_mas"])


def test_mcp11_ningun_resultado_pasa_de_100_filas_ni_25_kb():
    """AC-MCP11 (revisión de #291): el tope se mide sobre el resultado entero —cabecera, totales y la lista anidada—
    como lo manda el SDK, con filas de muchas líneas, para cualquier límite; y entran todas las filas que caben."""
    filas = [{"id": f"INE-2023/segmento/{i:07d}", "nombre": "Segmento " + "x" * 60, "depto": "07",
              "padre": {"id": "INE-2023/seccion/0701", "nombre": "Sección 01"}, "contexto": "Segmento censal · Flores",
              "lista": [f"p{j}" for j in range(8)]} for i in range(300)]
    cabecera = {"release": "datos-prueba", "aviso": "Sin conexión: " + "y" * 200}
    for limite in range(1, 101):
        r = busqueda.paginar(filas, limite, "filas", cabecera)
        tam = len(pydantic_core.to_json(r, indent=2))
        assert tam <= busqueda.MAX_BYTES and r["devueltos"] <= limite, limite
        assert r["total"] == 300 and r["cuantos_mas"] == 300 - r["devueltos"] and r["hay_mas"]
        if r["devueltos"] < limite:  # recortó por tamaño: una fila más ya no entra
            n = r["devueltos"] + 1
            uno_mas = {**r, "devueltos": n, "cuantos_mas": 300 - n, "filas": filas[:n]}
            assert len(pydantic_core.to_json(uno_mas, indent=2)) > busqueda.MAX_BYTES
    assert r["release"] == "datos-prueba" and list(r)[:2] == ["release", "aviso"]
    assert busqueda.paginar(filas[:5], 20, "filas")["hay_mas"] is False


def test_mcp11_las_respuestas_reales_no_pasan_de_25_kb(servidor):
    """AC-MCP11: con cualquier límite, ninguna herramienta devuelve más de ~25 kB ni más de 100 filas (el texto que
    recibe el cliente)."""
    async def todas(c):
        textos = [(await c.call_tool("listar_fuentes", {})).content[0].text]
        for limite in (1, 20, 50, 80, 100):
            for nombre, args in (("buscar_territorios", {"nivel": "segmento"}), ("buscar_territorios", {"texto": "se"}),
                                 ("buscar_indicadores", {})):
                textos.append((await c.call_tool(nombre, {**args, "limite": limite})).content[0].text)
        return textos
    for texto in conversar(servidor, todas):
        assert len(texto.encode()) <= busqueda.MAX_BYTES
        assert json.loads(texto)["devueltos"] <= 100


# ---------------------------------------------------------------- MCP.4a (#292): valores, AC-MCP12…MCP15 y MCP17

def copia_de_base(base, tmp_path, *sentencias) -> Base:
    """Una copia de la base del fixture con cambios (una fuente, un valor estimado…), para probar casos que no trae."""
    import shutil
    copia = tmp_path / "observatorio.duckdb"
    shutil.copy(base.ruta, copia)
    with duckdb.connect(str(copia)) as con:
        for sql in sentencias:
            con.execute(sql)
    return Base(copia, "datos-prueba")


def test_mcp12_cada_valor_trae_unidad_periodo_nivel_marcas_nota_y_cita(servidor, base):
    """AC-MCP12: unidad, período (etiqueta, inicio, fin, tipo), nivel, nombre del territorio, es_estimado, calculado,
    nota y la cita: fuente, archivo, sha256, fecha de proceso y captura_id (los de la captura del valor)."""
    r = llamar(servidor, "obtener_valores", {"indicador": "pob_total", "territorios": ["departamento/07", "INE-2023/seccion/0701"]})
    assert r["release"] == "datos-prueba" and r["sin_dato"] == [] and len(r["valores"]) == 2
    con = duckdb.connect(str(base.ruta), read_only=True)
    nota = con.execute("select nota from indicadores where codigo = 'pob_total'").fetchone()[0]
    assert r["indicador"]["nota"] == nota and r["indicador"]["calculado"] is False
    for v in r["valores"]:
        t = v["territorio"]
        assert t["nombre"] and t["nivel"] in ("departamento", "seccion")
        assert v["unidad"] == "personas" and v["es_estimado"] is False and v["calculado"] is False
        captura, inicio, fin, tipo = con.execute(
            "select captura_id, periodo_inicio, periodo_fin, tipo_periodo from observaciones where indicador = 'pob_total' "
            "and territorio_id = ? and periodo = '2023'", [t["id"]]).fetchone()
        assert v["periodo"] == {"etiqueta": "2023", "inicio": str(inicio), "fin": str(fin), "tipo": tipo}
        archivo, sha, fecha = con.execute("select archivo, sha256, fecha_proceso from capturas where id = ?", [captura]).fetchone()
        c = v["cita"]
        assert (c["captura_id"], c["archivo"], c["sha256"], c["fecha_proceso"]) == (captura, archivo, sha, fecha)
        assert c["fuente"] and c["organismo"] and sha[:12] in c["texto"] and "Período 2023" in c["texto"]
    assert r["valores"][0]["territorio"] == {"id": "INE-2023/departamento/07", "nombre": "Flores", "nivel": "departamento"}


def test_mcp13_un_nivel_que_no_se_publica_dice_por_que_y_donde_si(servidor):
    """AC-MCP13 (§4.4): el Censo no publica la población del país en el fixture: `sin_dato` con «no se publica por
    país» y los otros niveles; ningún valor en su lugar."""
    r = llamar(servidor, "obtener_valores", {"indicador": "pob_total", "territorios": ["pais/UY"]})
    assert r["valores"] == []
    (s,) = r["sin_dato"]
    assert s["territorio"]["id"] == "INE-2023/pais/UY" and s["sin_dato"] is True
    assert s["motivo"] == "no se publica por país"
    assert "departamento" in s["alternativas"]["otros_niveles"] and "pais" not in s["alternativas"]["otros_niveles"]
    assert "valor" not in json.dumps(s)


def test_mcp13_sin_dato_para_el_periodo_ofrece_el_que_lo_contiene_sin_su_valor(base, tmp_path):
    """AC-MCP13: sin el valor de una sección (borrado en una copia), dice «sin dato para 2023» y ofrece el
    departamento que la contiene, sin dar su valor en lugar del de la sección."""
    s = crear_servidor(copia_de_base(base, tmp_path, "delete from observaciones where indicador = 'pob_total' "
                                                     "and territorio_id = 'INE-2023/seccion/0703'"))
    r = llamar(s, "obtener_valores", {"indicador": "pob_total", "territorios": ["seccion/0703"]})
    assert r["valores"] == []
    (sd,) = r["sin_dato"]
    assert sd["motivo"] == "sin dato para 2023"
    contienen = [t["id"] for t in sd["alternativas"]["territorios_que_lo_contienen"]]
    assert "INE-2023/departamento/07" in contienen
    assert all(set(t) == {"id", "nombre", "nivel"} for t in sd["alternativas"]["territorios_que_lo_contienen"])
    assert sd["alternativas"]["periodos_con_dato_en_este_territorio"] == []


def test_mcp13_pertenece_a_cuenta_como_contenedor(base, tmp_path):
    """AC-MCP13: un segmento sin dato (borrado en una copia) ofrece también la localidad a la que pertenece
    (`pertenece_a`), si la localidad tiene dato en ese período."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    seg, loc = con.execute("select origen_id, destino_id from correspondencias where tipo = 'pertenece_a' and destino_id "
                           "in (select territorio_id from observaciones where indicador = 'pob_total') order by 1 limit 1").fetchone()
    con.close()
    s = crear_servidor(copia_de_base(base, tmp_path, f"delete from observaciones where indicador = 'pob_total' "
                                                     f"and territorio_id = '{seg}'"))
    (sd,) = llamar(s, "obtener_valores", {"indicador": "pob_total", "territorios": [seg]})["sin_dato"]
    assert loc in [t["id"] for t in sd["alternativas"]["territorios_que_lo_contienen"]]


MUESTRA_TERRITORIOS = 1000


def muestra(con, indicadores: list[str], territorios: list[str], n_ind: int, donde: str):
    """#350: con los datos completos, todos los indicadores en todos los territorios son millones de llamadas. Si la base
    es grande, una muestra fija: los territorios de `donde` y hasta `n_ind` indicadores publicados (de fuentes activas)
    con valores ahí (pob_total y los calculados con microdatos, siempre). Con el fixture, todo."""
    from observatorio_mcp.busqueda import tiene
    if len(territorios) <= MUESTRA_TERRITORIOS:
        return indicadores, territorios
    territorios = [t for (t,) in con.execute(f"select id from territorios where {donde} order by id").fetchall()]
    con_valor = [c for (c,) in con.execute(
        "select distinct indicador from v_publicadas where territorio_id in (select unnest(?)) order by indicador",
        [territorios]).fetchall()]
    # siempre pob_total y los calculados con microdatos (regla 7 de §4), si la base los tiene
    calculados = {c for (c,) in con.execute(
        "select i.codigo from indicadores i where i.codigo in (select unnest(?)) and "
        + ("coalesce(i.es_calculado, false)" if tiene(con, "indicadores", "es_calculado") else "false"),
        [con_valor]).fetchall()}
    return sorted(set(con_valor[::max(1, len(con_valor) // n_ind)]) | {"pob_total"} | calculados), territorios


def test_mcp14_todo_valor_devuelto_esta_en_observaciones(servidor, base):
    """AC-MCP14 (§4.1): cada valor que devuelve obtener_valores sobre el fixture —todos los indicadores en todos los
    territorios— existe tal cual en `observaciones`; la población de un departamento es la publicada, nunca la suma de
    sus secciones o segmentos."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    publicadas = {(i, t, p): v for i, t, p, v in con.execute(
        "select indicador, territorio_id, periodo, valor from observaciones").fetchall()}
    indicadores = [c for (c,) in con.execute("select codigo from indicadores order by codigo").fetchall()]
    visible = busqueda.geografia_visible_sql(con)  # D-MCP.7: sin las seccionales mientras su fuente no es activa
    territorios = [t for (t,) in con.execute(f"select id from territorios where {visible} order by id").fetchall()]
    indicadores, territorios = muestra(con, indicadores, territorios, 60,
                                       f"(depto = '07' or nivel = 'departamento') and {visible}")
    devueltos = []

    async def todos(c):
        async def pedir(ind, ts):
            r = await c.call_tool("obtener_valores", {"indicador": ind, "territorios": ts})
            if r.is_error and "pasa de 25 kB" in r.content[0].text and len(ts) > 1:  # AC-MCP11: pedir menos (#350)
                await pedir(ind, ts[: len(ts) // 2])
                await pedir(ind, ts[len(ts) // 2:])
                return
            assert not r.is_error, r.content[0].text
            d = json.loads(r.content[0].text)
            devueltos.extend((ind, v["territorio"]["id"], v["periodo"]["etiqueta"], v["valor"]) for v in d["valores"])
            assert len(d["valores"]) + len(d["sin_dato"]) == len(ts)

        for ind in indicadores:
            for i in range(0, len(territorios), 20):
                await pedir(ind, territorios[i:i + 20])
    conversar(servidor, todos)
    assert devueltos
    for ind, t, p, v in devueltos:
        assert publicadas.get((ind, t, p)) == v, (ind, t, p, v)
    flores = {t: v for ind, t, p, v in devueltos if ind == "pob_total"}
    secciones = sum(v for t, v in flores.items() if "/seccion/07" in t)
    assert flores["INE-2023/departamento/07"] == publicadas[("pob_total", "INE-2023/departamento/07", "2023")]
    assert flores["INE-2023/departamento/07"] != secciones  # el INE ubica parte de la población solo por departamento


def test_mcp15_estimados_y_calculados_marcados_con_la_formula(base, tmp_path):
    """AC-MCP15 (§4.2): un valor estimado dice `es_estimado` y un indicador calculado dice `calculado` con su fórmula
    (en una copia del fixture, que no trae ninguno de los dos)."""
    s = crear_servidor(copia_de_base(
        base, tmp_path,
        "update observaciones set es_estimado = true where indicador = 'pob_mujeres' and territorio_id = 'INE-2023/seccion/0701'",
        "update indicadores set es_derivado = true, formula = 'pob_mujeres / pob_total × 100' where codigo = 'pob_mujeres'"))
    r = llamar(s, "obtener_valores", {"indicador": "pob_mujeres", "territorios": ["seccion/0701", "seccion/0702"]})
    marcas = {v["territorio"]["id"]: (v["es_estimado"], v["calculado"], v.get("formula")) for v in r["valores"]}
    assert marcas == {"INE-2023/seccion/0701": (True, True, "pob_mujeres / pob_total × 100"),
                      "INE-2023/seccion/0702": (False, True, "pob_mujeres / pob_total × 100")}
    assert r["indicador"]["calculado"] is True and r["indicador"]["formula"] == "pob_mujeres / pob_total × 100"


def test_mcp17_sin_periodo_usa_el_ultimo_y_lo_dice(base, tmp_path):
    """AC-MCP17: sin período, el último con datos por su fecha de fin (no por la etiqueta), y el resultado dice cuál.
    En una copia con dos períodos más de Flores cuyas etiquetas ordenan al revés que sus fechas."""
    otro = ("insert into observaciones select indicador, territorio_id, '{p}', DATE '{i}', DATE '{f}', tipo_periodo, "
            "valor + {d}, es_estimado, captura_id from observaciones where indicador = 'pob_total' "
            "and territorio_id = 'INE-2023/departamento/07'")
    s = crear_servidor(copia_de_base(base, tmp_path, otro.format(p="Z-antes", i="2011-01-01", f="2011-01-01", d=1),
                                     otro.format(p="A-despues", i="2030-01-01", f="2030-01-01", d=2)))
    r = llamar(s, "obtener_valores", {"indicador": "pob_total", "territorios": ["departamento/07"]})
    assert r["periodo"] == "A-despues" and r["periodo_elegido"] == "el último con datos del indicador"
    assert r["valores"][0]["periodo"]["etiqueta"] == "A-despues"
    r = llamar(s, "obtener_valores", {"indicador": "pob_total", "territorios": ["departamento/07"], "periodo": " 2023 "})
    assert r["periodo"] == "2023" and r["periodo_elegido"] == "el pedido"


@pytest.mark.parametrize("args, herramienta", [
    ({"indicador": "pob_inventada", "territorios": ["departamento/07"]}, "buscar_indicadores"),
    ({"indicador": "pob_total", "territorios": ["departamento/99"]}, "buscar_territorios"),
    ({"indicador": "pob_total", "territorios": ["departamento/07"], "periodo": "1996"}, "buscar_indicadores"),
])
def test_mcp17_lo_desconocido_da_un_error_que_nombra_la_herramienta_de_busqueda(servidor, args, herramienta):
    """AC-MCP17: un período, indicador o territorio desconocido es un error que dice qué herramienta usar."""
    assert herramienta in error_de(servidor, "obtener_valores", args)


def test_mcp11_obtener_valores_no_pasa_de_25_kb_ni_de_20_territorios(servidor, base):
    """AC-MCP11: con 20 territorios (el máximo) la respuesta no pasa de ~25 kB; 21 es un error del esquema."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    ids = [t for (t,) in con.execute("select id from territorios where nivel = 'segmento' order by id limit 21").fetchall()]
    r = conversar(servidor, lambda c: c.call_tool("obtener_valores", {"indicador": "pob_total", "territorios": ids[:20]}))
    assert not r.is_error and len(r.content[0].text.encode()) <= busqueda.MAX_BYTES
    assert error_de(servidor, "obtener_valores", {"indicador": "pob_total", "territorios": ids})


# ---------------------------------------------------------------- MCP.4b (#293): series, AC-MCP16 (y 11, 14, 15, 17)

# Flores con períodos de más: las etiquetas ordenan distinto que las fechas, para probar el orden por fecha.
OTRO_PERIODO = ("insert into observaciones select indicador, territorio_id, '{p}', DATE '{f}', DATE '{f}', tipo_periodo, "
                "valor + {d}, es_estimado, captura_id from observaciones where indicador = '{i}' "
                "and territorio_id = 'INE-2023/departamento/07' and periodo = '2023'")


def test_mcp16_la_serie_viene_en_orden_de_fecha(base, tmp_path):
    """AC-MCP16: los períodos en orden (por fecha, no por etiqueta), en un tramo, cada uno con su captura."""
    s = crear_servidor(copia_de_base(base, tmp_path, OTRO_PERIODO.format(p="Z-2011", f="2011-01-01", d=1, i="pob_total"),
                                     OTRO_PERIODO.format(p="A-2030", f="2030-01-01", d=2, i="pob_total")))
    r = llamar(s, "obtener_serie", {"indicador": "pob_total", "territorio": "departamento/07"})
    (tramo,) = r["tramos"]
    assert [p["periodo"] for p in tramo["puntos"]] == ["Z-2011", "2023", "A-2030"]
    assert (tramo["desde"], tramo["hasta"]) == ("Z-2011", "A-2030") and "corte" not in r
    assert {p["captura_id"] for p in tramo["puntos"]} == {c["captura_id"] for c in r["cita"]["capturas"]}
    assert r["cita"]["fuente"] and "Z-2011 a A-2030" in r["cita"]["texto"] and r["omitidos_anteriores"] == 0


def test_mcp16_con_corte_un_solo_tramo_el_motivo_y_los_otros_indicadores_sin_unir(base, tmp_path):
    """AC-MCP16 con la decisión de #293 (1.a): un indicador con `corte` trae solo su serie, el motivo, el aviso de que no
    es comparable con el otro concepto y los indicadores del mismo cuadro con los años que le faltan, sin unirlos."""
    s = crear_servidor(copia_de_base(
        base, tmp_path,
        "update indicadores_web set cuadro = 'II-9.9.9', corte = 'en 2023 cambia el concepto' where codigo = 'pob_mujeres'",
        "update indicadores_web set cuadro = 'II-9.9.9', periodos = ['2019', '2020'] where codigo = 'pob_hombres'",
        "update indicadores_web set cuadro = 'II-9.9.9' where codigo = 'pob_total'"))  # comparte 2023: no es el otro lado
    r = llamar(s, "obtener_serie", {"indicador": "pob_mujeres", "territorio": "departamento/07"})
    assert r["corte"]["motivo"] == "en 2023 cambia el concepto" and "no son comparables" in r["corte"]["aviso"]
    assert r["corte"]["otros_indicadores_del_cuadro"] == [
        {"codigo": "pob_hombres", "nombre": "Hombres", "periodos": ["2019", "2020"]}]
    (tramo,) = r["tramos"]
    assert [p["periodo"] for p in tramo["puntos"]] == ["2023"]
    assert "pob_hombres" not in json.dumps(tramo)


def test_mcp14_todo_valor_de_una_serie_esta_en_observaciones(servidor, base):
    """AC-MCP14 (§4.1): cada punto de cada serie (todos los indicadores en todos los territorios del fixture) está tal
    cual en `observaciones`; un territorio sin datos no trae puntos de otro."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    publicadas = {(i, t, p): v for i, t, p, v in con.execute(
        "select indicador, territorio_id, periodo, valor from observaciones").fetchall()}
    indicadores = [c for (c,) in con.execute("select codigo from indicadores").fetchall()]
    territorios = [t for (t,) in con.execute("select id from territorios order by id").fetchall()]
    indicadores, territorios = muestra(con, indicadores, territorios, 30,
                                       "nivel = 'departamento' or id = 'INE-2023/seccion/0701' or nivel = 'region'")
    devueltos, sin, omitidos = [], 0, 0

    async def todas(c):
        nonlocal sin, omitidos
        for ind in indicadores:
            for t in territorios:
                r = await c.call_tool("obtener_serie", {"indicador": ind, "territorio": t})
                assert not r.is_error, r.content[0].text
                d = json.loads(r.content[0].text)
                sin += bool(d.get("sin_dato"))
                omitidos += d.get("omitidos_anteriores", 0)  # AC-MCP11: las series largas traen los más recientes
                devueltos.extend((ind, d["territorio"]["id"], p["periodo"], p["valor"]) for tr in d["tramos"] for p in tr["puntos"])
    conversar(servidor, todas)
    assert devueltos and sin
    assert all(publicadas.get((i, t, p)) == v for i, t, p, v in devueltos)
    # cada valor publicado (de fuentes activas) está devuelto u omitido por el tope; nada de más
    en_vista = con.execute("select count(*) from v_publicadas where indicador in (select unnest(?)) "
                           "and territorio_id in (select unnest(?))", [indicadores, territorios]).fetchone()[0]
    assert len(devueltos) + omitidos == en_vista


def test_mcp15_la_serie_marca_estimados_y_calculados(base, tmp_path):
    """AC-MCP15: en la serie, el punto estimado dice `es_estimado` y el indicador calculado, su fórmula."""
    s = crear_servidor(copia_de_base(
        base, tmp_path,
        "update observaciones set es_estimado = true where indicador = 'pob_mujeres' and territorio_id = 'INE-2023/seccion/0701'",
        "update indicadores set es_derivado = true, formula = 'pob_mujeres / pob_total × 100' where codigo = 'pob_mujeres'"))
    r = llamar(s, "obtener_serie", {"indicador": "pob_mujeres", "territorio": "seccion/0701"})
    assert r["indicador"]["calculado"] is True and r["indicador"]["formula"] == "pob_mujeres / pob_total × 100"
    assert [p["es_estimado"] for p in r["tramos"][0]["puntos"]] == [True]


# #348 (regla 7 de §4): los valores calculados con microdatos llevan la etiqueta, el margen de error y el método

METODO = "Media ponderada, Kish. " + "x" * 680  # el método real ronda los 700 caracteres
CALC = ("update indicadores set es_calculado = true where codigo = 'pob_mujeres'",
        "insert into calculos (indicador, territorio_id, periodo, metodo, margen_error_95, cv, n_hogares, efecto_diseno, "
        f"microdatos_sha256) values ('pob_mujeres', 'INE-2023/seccion/0701', '2023', '{METODO}', 123.4, 0.02, 500, 1.3, 'abc')")


def test_mcp_calculados_con_microdatos_llevan_etiqueta_margen_y_metodo(base, tmp_path):
    """#348: en una copia del fixture, `pob_mujeres` como calculado con microdatos y con su fila en `calculos`."""
    from observatorio_mcp.busqueda import ETIQUETA_CALCULO, SITIO
    s = crear_servidor(copia_de_base(base, tmp_path, *CALC))
    r = llamar(s, "obtener_valores", {"indicador": "pob_mujeres", "territorios": ["seccion/0701", "seccion/0702"]})
    ind = r["indicador"]
    assert ind["calculado"] is True and ind["etiqueta_calculo"] == ETIQUETA_CALCULO and "formula" not in ind
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        fuente = con.execute("select fuente_id from indicadores where codigo = 'pob_mujeres'").fetchone()[0]
    assert ind["metodo"] == METODO and ind["metodo_url"] == f"{SITIO}/fuentes/{fuente}"
    v = {x["territorio"]["id"]: x for x in r["valores"]}
    assert v["INE-2023/seccion/0701"]["margen_error_95"] == 123.4 and "metodo" not in v["INE-2023/seccion/0701"]
    assert "margen_error_95" not in v["INE-2023/seccion/0702"]  # sin fila en calculos: sin margen inventado
    serie = llamar(s, "obtener_serie", {"indicador": "pob_mujeres", "territorio": "seccion/0701"})
    assert serie["indicador"]["etiqueta_calculo"] == ETIQUETA_CALCULO and serie["indicador"]["metodo"] == METODO
    punto = serie["tramos"][0]["puntos"][0]
    assert punto["margen_error_95"] == 123.4 and "metodo" not in punto and "formula" not in serie["indicador"]
    fila = next(i for i in llamar(s, "buscar_indicadores", {"texto": "mujeres"})["indicadores"] if i["codigo"] == "pob_mujeres")
    assert fila["calculado"] is True and fila["etiqueta_calculo"] == ETIQUETA_CALCULO


def test_mcp_calculados_con_metodos_distintos_lo_dicen_en_cada_valor(base, tmp_path):
    otro = CALC[1].replace("0701", "0702").replace(METODO, "Otro método").replace("123.4", "50.0")
    s = crear_servidor(copia_de_base(base, tmp_path, *CALC, otro))
    r = llamar(s, "obtener_valores", {"indicador": "pob_mujeres", "territorios": ["seccion/0701", "seccion/0702"]})
    assert "metodo" not in r["indicador"]
    assert {x["metodo"] for x in r["valores"]} == {METODO, "Otro método"}


def test_mcp11_diecinueve_calculados_entran_en_una_respuesta(base, tmp_path):
    """AC-MCP11 con #348: los 19 departamentos de un ingreso calculado en una llamada. En el fixture, 19 secciones y
    segmentos de Flores con su fila en `calculos` y un método del largo real (va una vez, no en cada valor)."""
    from observatorio_mcp.busqueda import MAX_BYTES, bytes_resultado
    con = duckdb.connect(str(base.ruta), read_only=True)
    ids = [t for (t,) in con.execute("select distinct territorio_id from observaciones where indicador = 'pob_mujeres' "
                                     "and periodo = '2023' order by territorio_id limit 19").fetchall()]
    con.close()
    assert len(ids) == 19
    filas = ", ".join(f"('pob_mujeres', '{t}', '2023', '{METODO}', 12345.6, 0.02, 500, 1.3, 'abc')" for t in ids)
    s = crear_servidor(copia_de_base(base, tmp_path, CALC[0], "insert into calculos (indicador, territorio_id, periodo, "
                                     f"metodo, margen_error_95, cv, n_hogares, efecto_diseno, microdatos_sha256) values {filas}"))
    r = llamar(s, "obtener_valores", {"indicador": "pob_mujeres", "territorios": ids})
    assert len(r["valores"]) == 19 and all("margen_error_95" in v for v in r["valores"])
    assert bytes_resultado(r) <= MAX_BYTES


def test_mcp_una_base_sin_calculos_sigue_andando(base, tmp_path):
    """Un release anterior a F3.9b (#335): sin la tabla `calculos` ni `indicadores.es_calculado`."""
    s = crear_servidor(copia_de_base(base, tmp_path, "drop table if exists calculos",
                                     "alter table indicadores drop column es_calculado"))
    r = llamar(s, "obtener_valores", {"indicador": "pob_mujeres", "territorios": ["seccion/0701"]})
    assert r["indicador"]["calculado"] is False and "margen_error_95" not in r["valores"][0]
    serie = llamar(s, "obtener_serie", {"indicador": "pob_mujeres", "territorio": "seccion/0701"})
    assert "margen_error_95" not in serie["tramos"][0]["puntos"][0]
    # sin la columna, `calculado` es solo el de las tasas derivadas (F4.2), y ninguno trae la etiqueta de microdatos
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        derivado = dict(con.execute("select codigo, es_derivado from indicadores").fetchall())
    filas = llamar(s, "buscar_indicadores", {"limite": 100})["indicadores"]
    assert filas and all(i["calculado"] is bool(derivado[i["codigo"]]) and "etiqueta_calculo" not in i for i in filas)


def test_mcp_la_etiqueta_del_calculo_es_la_de_la_app():
    import web
    from observatorio_mcp.busqueda import ETIQUETA_CALCULO
    assert ETIQUETA_CALCULO == web.ETIQUETA_CALCULO


def test_mcp13_serie_sin_datos_dice_por_que_y_donde_si(servidor):
    """AC-MCP13 en la serie: el país no tiene población en el fixture: sin puntos, el motivo y los otros niveles."""
    r = llamar(servidor, "obtener_serie", {"indicador": "pob_total", "territorio": "pais/UY"})
    assert r["tramos"] == [] and r["sin_dato"]["motivo"] == "no se publica por país"
    assert "departamento" in r["sin_dato"]["alternativas"]["otros_niveles"]


@pytest.mark.parametrize("args, texto", [
    ({"indicador": "pob_inventada", "territorio": "departamento/07"}, "buscar_indicadores"),
    ({"indicador": "pob_total", "territorio": "departamento/99"}, "buscar_territorios"),
    ({"indicador": "pob_total", "territorio": "departamento/07", "hasta": "1996"}, "no tiene el período"),
])
def test_mcp17_serie_lo_desconocido_da_un_error_que_dice_que_hacer(servidor, args, texto):
    """AC-MCP17 en la serie: indicador o territorio desconocido nombra la herramienta de búsqueda."""
    assert texto in error_de(servidor, "obtener_serie", args)


def test_mcp11_una_serie_larga_trae_lo_mas_reciente_y_como_pedir_lo_anterior(base, tmp_path):
    """AC-MCP11: una serie que no entra en ~25 kB trae los períodos más recientes que entran y dice cuántos faltan y
    cómo pedirlos (`hasta`); las páginas juntas son la serie entera, en orden y sin repetir."""
    serie = ("insert into observaciones select indicador, territorio_id, 'P' || lpad(i::varchar, 3, '0'), "
             "DATE '1900-01-01' + (i * 30)::integer, DATE '1900-01-01' + (i * 30)::integer,tipo_periodo, valor + i, es_estimado, captura_id "
             "from observaciones, range(300) r(i) where indicador = 'pob_total' and territorio_id = 'INE-2023/departamento/07'")
    s = crear_servidor(copia_de_base(base, tmp_path, serie))
    paginas, args = [], {"indicador": "pob_total", "territorio": "departamento/07"}
    while True:
        r = conversar(s, lambda c, a=dict(args): c.call_tool("obtener_serie", a))
        assert not r.is_error and len(r.content[0].text.encode()) <= busqueda.MAX_BYTES
        d = json.loads(r.content[0].text)
        assert len(d["tramos"][0]["puntos"]) <= valores.MAX_PUNTOS
        paginas.insert(0, [p["periodo"] for p in d["tramos"][0]["puntos"]])
        if not d["omitidos_anteriores"]:
            break
        assert d["como_seguir"].startswith(f"Faltan {d['omitidos_anteriores']} períodos")
        args["hasta"] = d["como_seguir"].split("«")[1].split("»")[0]
    todos = [p for pag in paginas for p in pag]
    assert len(paginas) > 1 and todos == [f"P{i:03d}" for i in range(300)] + ["2023"]


def test_mcp16_lista_todos_los_otros_indicadores_del_cuadro_sin_recortar(base, tmp_path):
    """Revisión de #293: la lista del otro lado del corte no se recorta (antes se cortaba en 10 en orden alfabético y
    dejaba afuera la continuación); entra todo indicador del cuadro con algún año que a este le falta. Con el
    territorio sin datos, el aviso del corte sigue."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    # #350: con los datos completos, 30 (todos los indicadores en un cuadro no entran en 25 kB, ni existe ese cuadro)
    otros = sorted(c for (c,) in con.execute("select codigo from indicadores_web join indicadores i using (codigo) join fuentes f on f.id = i.fuente_id "
                                           "where f.estado = 'activa' and codigo <> 'pob_mujeres'").fetchall())[:30]
    lista = ", ".join(f"'{c}'" for c in otros)
    s = crear_servidor(copia_de_base(
        base, tmp_path,
        f"update indicadores_web set cuadro = 'II-9.9.9', periodos = ['2023', '2024'] where codigo in ({lista})",
        "update indicadores_web set cuadro = 'II-9.9.9', corte = 'en 2024 cambia el concepto' where codigo = 'pob_mujeres'"))
    for territorio in ("departamento/07", "pais/UY"):
        r = llamar(s, "obtener_serie", {"indicador": "pob_mujeres", "territorio": territorio})
        assert [o["codigo"] for o in r["corte"]["otros_indicadores_del_cuadro"]] == otros
    assert r["tramos"] == [] and r["sin_dato"]


# ---------------------------------------------------------------- MCP.5 (#264): comparar y resumen, AC-MCP18…MCP21

def publicadas_de(base, indicador: str, periodo: str, nivel: str) -> dict:
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        return dict(con.execute("select territorio_id, valor from v_publicadas where indicador = ? and periodo = ? "
                                "and nivel = ?", [indicador, periodo, nivel]).fetchall())


def test_mcp18_comparar_ordena_con_puesto_y_los_sin_valor_aparte(base, tmp_path):
    """AC-MCP18: todo territorio del nivel con valor, ordenado y con su puesto (los empates lo comparten); los que no
    tienen valor, aparte."""
    s = crear_servidor(copia_de_base(
        base, tmp_path, "delete from observaciones where indicador = 'pob_total' and territorio_id = 'INE-2023/seccion/0702'",
        "update observaciones set valor = 1000 where indicador = 'pob_total' and territorio_id in "
        "('INE-2023/seccion/0703', 'INE-2023/seccion/0704')"))
    r = llamar(s, "comparar", {"indicador": "pob_total", "nivel": "seccion"})
    pub = publicadas_de(Base(tmp_path / "observatorio.duckdb", ""), "pob_total", r["periodo"], "seccion")
    assert r["periodo"] == "2023" and r["periodo_elegido"] == "el último con datos en este nivel"
    todos = [v for n in range(1, r["paginas"] + 1)  # con los datos completos, 236 secciones: 3 páginas (AC-MCP20)
             for v in llamar(s, "comparar", {"indicador": "pob_total", "nivel": "seccion", "pagina": n})["valores"]]
    assert {v["id"]: v["valor"] for v in todos} == pub and r["con_valor"] == len(pub)
    valores = [v["valor"] for v in todos]
    assert valores == sorted(valores, reverse=True) and todos[0]["puesto"] == 1
    empatados = [v["puesto"] for v in todos if v["valor"] == 1000]
    assert len(empatados) == 2 and len(set(empatados)) == 1
    assert all(v["es_estimado"] is False for v in r["valores"])  # §4.2: marcado en cada valor
    assert [t["id"] for t in r["sin_valor"]["territorios"]] == ["INE-2023/seccion/0702"]
    menor = llamar(s, "comparar", {"indicador": "pob_total", "nivel": "seccion", "orden": "menor"})
    assert [v["valor"] for v in menor["valores"]] == sorted(valores)[:100]
    assert r["cita"]["capturas"] and "Período 2023" in r["cita"]["texto"]


def test_mcp18_dentro_de_un_departamento_o_el_interior(servidor):
    r = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "segmento", "dentro_de": "Flores"})
    assert r["dentro_de"]["id"] == "INE-2023/departamento/07"
    assert r["valores"] and all(v["id"].startswith("INE-2023/segmento/07") for v in r["valores"])
    assert llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "segmento", "dentro_de": "07"})["valores"] == r["valores"]
    interior = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "departamento", "dentro_de": "interior"})
    assert interior["valores"] and "INE-2023/departamento/01" not in {v["id"] for v in interior["valores"]}
    assert "buscar_territorios" in error_de(servidor, "comparar", {"indicador": "pob_total", "nivel": "seccion",
                                                                   "dentro_de": "Atlántida"})
    assert "no dice qué territorios" in error_de(servidor, "comparar", {"indicador": "pob_total", "nivel": "localidad",
                                                                        "dentro_de": "region/interior-5000"})


def test_mcp17_comparar_lo_desconocido_nombra_la_herramienta_de_busqueda(servidor):
    assert "buscar_indicadores" in error_de(servidor, "comparar", {"indicador": "no_existe", "nivel": "seccion"})
    assert "buscar_indicadores" in error_de(servidor, "comparar", {"indicador": "pob_total", "nivel": "seccion",
                                                                   "periodo": "1990"})
    assert "Niveles:" in error_de(servidor, "comparar", {"indicador": "pob_total", "nivel": "planeta"})


def test_mcp19_el_total_solo_si_la_fuente_lo_publica(base, tmp_path, servidor):
    """AC-MCP19 (§4.1): sin la observación del país, no hay total (y se dice que no se calcula); con ella, la publicada,
    aunque no sea la suma de los listados. Nunca un total, un promedio ni una proporción calculados."""
    r = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "departamento"})
    assert r["total_publicado"]["valor"] is None and "no lo calcules" in r["total_publicado"]["nota"]
    s = crear_servidor(copia_de_base(
        base, tmp_path, "insert into observaciones select indicador, 'INE-2023/pais/UY', periodo, periodo_inicio, "
        "periodo_fin, tipo_periodo, 123, es_estimado, captura_id from observaciones where indicador = 'pob_total' "
        "and territorio_id = 'INE-2023/departamento/07'"))
    r = llamar(s, "comparar", {"indicador": "pob_total", "nivel": "departamento"})
    assert r["total_publicado"]["valor"] == 123 and r["total_publicado"]["territorio"]["id"] == "INE-2023/pais/UY"
    assert r["total_publicado"]["es_estimado"] is False  # §4.2: también el total
    flores = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "seccion", "dentro_de": "07"})
    assert flores["total_publicado"]["valor"] == publicadas_de(base, "pob_total", "2023", "departamento")["INE-2023/departamento/07"]
    texto = json.dumps(r)
    assert not any(p in texto for p in ('"suma"', '"promedio"', '"proporcion"', '"media"'))


def test_mcp14_todo_valor_de_comparar_esta_en_observaciones(servidor, base):
    """AC-MCP14 (§4.1) para comparar: en cada nivel, cada valor y su total están tal cual en `observaciones`."""
    con = duckdb.connect(str(base.ruta), read_only=True)
    publicadas = {(i, t, p): v for i, t, p, v in con.execute(
        "select indicador, territorio_id, periodo, valor from observaciones").fetchall()}
    pares = con.execute("select distinct indicador, nivel from v_publicadas order by 1, 2").fetchall()
    con.close()
    pares = pares[:: max(1, len(pares) // 80)]  # #350: con los datos completos, una muestra fija
    for ind, nivel in pares:
        r = llamar(servidor, "comparar", {"indicador": ind, "nivel": nivel})
        for v in r["valores"]:
            assert publicadas.get((ind, v["id"], r["periodo"])) == v["valor"], (ind, v)
        if r["total_publicado"] and r["total_publicado"]["valor"] is not None:
            assert publicadas[(ind, r["total_publicado"]["territorio"]["id"], r["periodo"])] == r["total_publicado"]["valor"]


def test_mcp20_un_nivel_grande_viene_en_paginas(servidor, monkeypatch):
    """AC-MCP20: páginas de 100 con la cantidad total (acá, de 10: el fixture no tiene niveles de más de 100)."""
    assert comparar.POR_PAGINA == 100
    monkeypatch.setattr(comparar, "POR_PAGINA", 10)
    paginas = []
    primera = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "segmento"})
    assert primera["paginas"] == -(-primera["con_valor"] // 10) > 1 and "pagina" in primera["como_seguir"]
    for n in range(1, primera["paginas"] + 1):
        r = llamar(servidor, "comparar", {"indicador": "pob_total", "nivel": "segmento", "pagina": n})
        assert len(r["valores"]) <= 10 and r["pagina"] == n
        paginas.extend(r["valores"])
    assert len(paginas) == primera["con_valor"] == len({v["id"] for v in paginas})
    assert [v["puesto"] for v in paginas] == sorted(v["puesto"] for v in paginas)
    assert "La página va de 1" in error_de(servidor, "comparar", {"indicador": "pob_total", "nivel": "segmento",
                                                                  "pagina": primera["paginas"] + 1})


def test_mcp11_comparar_no_pasa_de_100_filas_ni_25_kb(servidor):
    for nivel in ("segmento", "barrio_mvd", "seccion"):
        r = conversar(servidor, lambda c: c.call_tool("comparar", {"indicador": "pob_total", "nivel": nivel}))
        d = json.loads(r.content[0].text)
        assert len(r.content[0].text.encode()) <= busqueda.MAX_BYTES
        assert len(d["valores"]) <= 100 and len(d["sin_valor"]["territorios"]) <= 100


EDUCACION_EN_FLORES = (
    "insert into indicadores select * replace ('edu_prueba' as codigo, 'Educación' as tema) from indicadores "
    "where codigo = 'pob_total'",
    "insert into observaciones select * replace ('edu_prueba' as indicador) from observaciones "
    "where indicador = 'pob_total' and territorio_id = 'INE-2023/departamento/07'")


def test_mcp21_resumen_de_un_segmento(base, tmp_path):
    """AC-MCP21: padres, temas, lo primero de la ficha (personas y viviendas, el último período), «Educación: datos por
    departamento» debajo del departamento (AC-E28) y el enlace a la ficha."""
    s = crear_servidor(copia_de_base(base, tmp_path, *EDUCACION_EN_FLORES))
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        seg, padre = con.execute("select id, padre_id from territorios where nivel = 'segmento' and depto = '07' "
                                 "order by id limit 1").fetchone()
        pob = con.execute("select valor from observaciones where indicador = 'pob_total' and territorio_id = ?",
                          [seg]).fetchone()[0]
    r = llamar(s, "resumen_territorio", {"territorio": seg})
    assert [p["id"] for p in r["padres"]][-1] == padre and "INE-2023/departamento/07" in [p["id"] for p in r["padres"]]
    assert "Población" in r["temas"] and "Educación" not in r["temas"]
    edu = next(x for x in r["temas_en_otro_nivel"] if x["temas"] == ["Educación"])
    assert edu["texto"] == "Educación: datos por departamento"
    assert edu["territorio"]["id"] == "INE-2023/departamento/07"
    assert edu["enlace"] == f"{busqueda.SITIO}/territorio/departamento/07"
    destacado = {d["indicador"]: d for d in r["destacados"]}
    assert destacado["pob_total"]["valor"] == pob and destacado["pob_total"]["periodo"] == "2023"
    assert destacado["pob_total"]["cita"] and destacado["pob_total"]["captura_id"]
    assert set(destacado) <= set(comparar.DESTACADOS)
    assert r["enlace"] == f"{busqueda.SITIO}/territorio/segmento/{seg.rsplit('/', 1)[1]}"
    # el departamento tiene la educación propia: no la busca más arriba
    depto = llamar(s, "resumen_territorio", {"territorio": "departamento/07"})
    assert "Educación" in depto["temas"] and not any("Educación" in x["temas"] for x in depto["temas_en_otro_nivel"])
    assert "buscar_territorios" in error_de(s, "resumen_territorio", {"territorio": "no/existe"})


# ---------------------------------------------------------------- F5.11 (#315): seccionales del MI, AC-C33…C36

SECC = "MI-2025/seccional_policial/"


def _delito(codigo, nota, derivado, formula, niveles):
    return [f"insert into indicadores by name select '{codigo}' codigo, '{codigo}' nombre, 'x' unidad, 'Seguridad' tema, "
            f"'mi_prueba' fuente_id, '{nota}' nota, {derivado} es_derivado, '{formula}' formula",
            f"insert into indicadores_web by name select '{codigo}' codigo, {niveles} niveles, ['2024', '2025'] periodos"]


def _valor(codigo, territorio, valor, estimado="false"):
    return (f"insert into observaciones by name select '{codigo}' indicador, '{territorio}' territorio_id, '2025' periodo, "
            f"DATE '2025-01-01' periodo_inicio, DATE '2025-12-31' periodo_fin, 'anio' tipo_periodo, {valor} valor, "
            f"{estimado} es_estimado, 'mi_prueba:1' captura_id")


def _seccional(codigo, nombre):
    return (f"insert into territorios by name select '{SECC}{codigo}' id, 'seccional_policial' nivel, '{codigo}' codigo, "
            f"'{nombre}' nombre, '{codigo[:2]}' depto, 'INE-2023/departamento/{codigo[:2]}' padre_id, 'MI-2025' version_geo")


NIVELES_MI = "['barrio_mvd', 'departamento', 'pais', 'seccional_policial']"
# las seccionales, activas (D-MCP.7), y una fuente del MI activa, con un conteo y su tasa, y tres seccionales de Flores que se superponen con la sección 0703
SEGURIDAD = [
    # con los datos completos la base ya trae las 280 seccionales: se parte sin ellas, como en el fixture
    f"delete from correspondencias where origen_id like '{SECC}%' or destino_id like '{SECC}%'",
    f"delete from territorios where id like '{SECC}%'",
    "update fuentes set estado = 'activa' where id = 'mi_seccionales'",
    "insert into fuentes by name select * replace ('mi_prueba' as id, 'Delitos' as nombre, 'activa' as estado) "
    "from fuentes where id = (select min(id) from fuentes)",
    "insert into capturas by name select * replace ('mi_prueba:1' as id, 'mi_prueba' as fuente_id) "
    "from capturas where vigente limit 1",
    *_delito("crim_x", "Agregado por el observatorio a partir de los registros del MI.", "false", "", NIVELES_MI),
    *_delito("crim_x_tasa", "Población: INE, Censo 2023.", "true", "crim_x / población × 100.000", NIVELES_MI),
    _seccional("0701", "Seccional 1 — TRINIDAD"), _seccional("0703", "Seccional 3"), _seccional("0710", "Seccional 10"),
    *[f"insert into correspondencias by name select 'INE-2023/seccion/0703' origen_id, '{SECC}{s}' destino_id, "
      f"'interseca' tipo, {p} peso, 'interseccion_area' metodo" for s, p in (("0703", 0.25), ("0701", 0.7504))],
    _valor("crim_x", "INE-2023/departamento/07", 353), _valor("crim_x", f"{SECC}0701", 41),
    _valor("crim_x_tasa", "INE-2023/departamento/07", 1327.6), _valor("crim_x_tasa", f"{SECC}0701", 900.5, "true")]


@pytest.fixture(scope="module")
def con_seguridad(base, tmp_path_factory):
    return crear_servidor(copia_de_base(base, tmp_path_factory.mktemp("seguridad"), *SEGURIDAD))


def test_c33_las_seccionales_se_buscan_por_nombre_con_su_departamento(con_seguridad):
    """AC-C33: por nombre con el departamento, por nivel y depto, y el id corto con la versión del MI."""
    def ids(**args):
        return [t["id"] for t in llamar(con_seguridad, "buscar_territorios", args)["territorios"]]
    assert ids(texto="Seccional 10 Flores") == [f"{SECC}0710"]
    assert ids(texto="seccional 1 flores") == [f"{SECC}0701"]  # no la 10; y su nombre lleva otra palabra
    assert ids(nivel="seccional_policial", depto="Flores") == [f"{SECC}{c}" for c in ("0701", "0703", "0710")]
    assert ids(texto="3", nivel="seccional_policial", depto="07") == [f"{SECC}0703"]
    assert ids(texto="0701")[0] == "INE-2023/seccion/0701"  # como la app: un código solo es primero la sección censal
    (t,) = llamar(con_seguridad, "buscar_territorios", {"texto": "seccional 10"})["territorios"]
    assert t["contexto"].startswith("Seccional policial · Flores")
    r = llamar(con_seguridad, "obtener_valores", {"indicador": "crim_x", "territorios": ["seccional_policial/0701"]})
    assert r["valores"][0]["territorio"]["id"] == f"{SECC}0701"


def test_mcp10_las_seccionales_no_se_ven_mientras_su_fuente_no_es_activa(base, tmp_path, con_seguridad):
    """D-MCP.7 (#312): con la fuente de las seccionales «en preparación», quedan en el release y no en las respuestas."""
    s = crear_servidor(copia_de_base(
        base, tmp_path, *SEGURIDAD, "update fuentes set estado = 'en preparación' where id = 'mi_seccionales'"))
    assert llamar(s, "buscar_territorios", {"texto": "seccional 10"})["total"] == 0
    assert "No hay el nivel" in error_de(s, "buscar_territorios", {"nivel": "seccional_policial", "depto": "07"})
    assert "No hay el territorio" in error_de(
        s, "obtener_valores", {"indicador": "crim_x", "territorios": [f"{SECC}0701"]})
    assert "seccionales_que_se_superponen" not in llamar(s, "resumen_territorio", {"territorio": "seccion/0703"})
    def flores(x):
        return llamar(x, "buscar_territorios", {"depto": "07", "nivel": "seccion"})["total"]
    assert flores(s) == flores(con_seguridad) > 0  # la geografía del INE no cambia


@pytest.fixture(scope="module")
def con_choques(base, tmp_path_factory):
    """Nombres reales que chocan: seccionales con el nombre de otro departamento o de una localidad."""
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        deptos = {c for (c,) in con.execute("select codigo from territorios where nivel = 'departamento'").fetchall()}
    nuevos = [f"insert into territorios by name select * replace ('INE-2023/departamento/{c}' as id, '{c}' as codigo, "
              f"'{n}' as nombre, '{c}' as depto) from territorios where id = 'INE-2023/departamento/07'"
              for c, n in (("01", "Montevideo"), ("02", "Artigas"), ("13", "Rivera")) if c not in deptos]
    localidad = ("insert into territorios by name select * replace ('INE-2023/localidad/02999' as id, '02999' as codigo, "
                 "'Bernabé Rivera' as nombre) from territorios where nivel = 'localidad' limit 1")
    return crear_servidor(copia_de_base(
        base, tmp_path_factory.mktemp("choques"), *SEGURIDAD, *nuevos, localidad,
        _seccional("0204", "Seccional 4 — BERNABE RIVERA"), _seccional("1304", "Seccional 4"),
        _seccional("0110", "Seccional 10")))


def test_c33_una_seccional_nunca_es_la_de_otro_departamento(con_choques):
    """Revisión de #412: el departamento pedido es el de la seccional, aunque otra lleve ese nombre en el suyo."""
    def ids(**args):
        return [t["id"] for t in llamar(con_choques, "buscar_territorios", args)["territorios"]]
    assert ids(texto="Seccional 4 Rivera") == [f"{SECC}1304"]
    assert ids(texto="seccional 4 artigas") == [f"{SECC}0204"]
    for texto in ("seccional 10 de montevideo", "Seccional 10, Montevideo", "seccional policial 10 montevideo",
                  "seccional nº 10 - montevideo", "seccional 10 en montevideo"):
        assert ids(texto=texto) == [f"{SECC}0110"]
    assert ids(texto="seccional 4 rivera", depto="Artigas") == []
    # un número sin departamento son las de ese número, no los códigos que empiezan igual
    assert ids(texto="10", nivel="seccional_policial") == ids(texto="seccional 10") == [f"{SECC}0110", f"{SECC}0710"]
    # fuera de «seccional N», el orden es el de la app: la localidad antes que la seccional con la misma palabra
    rivera = [i for i in ids(texto="rivera", limite=100) if i.startswith(SECC) or "02999" in i]
    assert rivera[:2] == ["INE-2023/localidad/02999", f"{SECC}0204"]


@pytest.mark.parametrize("herramienta, args", [
    ("obtener_valores", {"territorios": ["seccion/0703"]}), ("obtener_serie", {"territorio": "seccion/0703"})])
def test_c34_un_delito_sin_dato_lista_las_seccionales_que_se_superponen(con_seguridad, herramienta, args):
    """AC-C34 (D14): con su parte del área, sin valores, y nunca entre los que contienen al territorio."""
    sd = llamar(con_seguridad, herramienta, {"indicador": "crim_x", **args})["sin_dato"]
    a = (sd[0] if isinstance(sd, list) else sd)["alternativas"]
    s = a["seccionales_que_se_superponen"]
    assert s["relacion"] == "se superpone, no contiene"
    assert s["seccionales"] == [{"id": f"{SECC}0701", "nombre": "Seccional 1 — TRINIDAD", "porcentaje_del_area": 75.0},
                                {"id": f"{SECC}0703", "nombre": "Seccional 3", "porcentaje_del_area": 25.0}]
    assert [t["id"] for t in a["territorios_que_lo_contienen"]] == ["INE-2023/departamento/07"]
    assert a["otros_niveles"] == ["seccional_policial", "barrio_mvd", "departamento", "pais"]


def test_c34_solo_en_delitos_y_en_el_resumen(con_seguridad):
    """Un indicador que no se publica por seccional no las nombra; el resumen de la sección, sí."""
    (sd,) = llamar(con_seguridad, "obtener_valores", {"indicador": "pob_total", "territorios": ["pais/UY"]})["sin_dato"]
    assert "seccionales_que_se_superponen" not in sd["alternativas"]
    r = llamar(con_seguridad, "resumen_territorio", {"territorio": "seccion/0703"})
    assert [s["id"] for s in r["seccionales_que_se_superponen"]["seccionales"]] == [f"{SECC}0701", f"{SECC}0703"]
    assert not any(t["id"].startswith(SECC) for t in r["padres"] + r["pertenece_a"])
    seg = next(x for x in r["temas_en_otro_nivel"] if x["temas"] == ["Seguridad"])
    assert seg["texto"] == "Seguridad: datos por departamento, seccional policial y barrio"
    assert "seccionales_que_se_superponen" not in llamar(con_seguridad, "resumen_territorio", {"territorio": "departamento/07"})


def test_c34_con_muchos_territorios_recorta_las_superpuestas_y_dice_cuantas(base, tmp_path):
    """AC-MCP11: 20 territorios con muchas seccionales entran en 25 kB; con uno solo vienen todas."""
    muchas = [_seccional(f"07{n}", f"Seccional {n}") for n in range(20, 40)]
    s = crear_servidor(copia_de_base(
        base, tmp_path, *SEGURIDAD, *muchas,
        f"insert into correspondencias by name select t.id origen_id, '{SECC}07' || n destino_id, 'interseca' tipo, "
        "1.0 / n peso, 'x' metodo from territorios t, range(20, 40) r(n) where t.nivel = 'segmento'"))
    with duckdb.connect(str(base.ruta), read_only=True) as con:
        ids = [i for (i,) in con.execute("select id from territorios where nivel = 'segmento' order by id limit 20").fetchall()]
    sd = llamar(s, "obtener_valores", {"indicador": "crim_x", "territorios": ids})["sin_dato"]
    assert len(sd) == 20
    for x in (x["alternativas"]["seccionales_que_se_superponen"] for x in sd):
        assert x["cuantas_mas"] + len(x["seccionales"]) == 20
        assert [i["id"] for i in x["seccionales"]] == [f"{SECC}07{n}" for n in range(20, 20 + len(x["seccionales"]))]
    (sd,) = llamar(s, "obtener_valores", {"indicador": "crim_x", "territorios": ids[:1]})["sin_dato"]
    x = sd["alternativas"]["seccionales_que_se_superponen"]
    assert len(x["seccionales"]) == 20 and "cuantas_mas" not in x


def test_c34_el_orden_de_los_niveles_es_el_del_catalogo():
    import web
    assert busqueda.CATALOGO == [n["id"] for n in web.NIVELES_CATALOGO]
    assert set(busqueda.CATALOGO) == set(busqueda.ORDEN_NIVEL) == set(busqueda.ETIQUETA)
    assert busqueda.niveles_cercanos(["barrio_mvd", "departamento", "pais", "seccional_policial"], "segmento") == [
        "barrio_mvd", "seccional_policial", "departamento", "pais"]


def test_c35_tasas_calculadas_y_conteos_agregados(con_seguridad):
    """AC-C35: la tasa es `calculado` con su fórmula, y estimada en la seccional; el conteo no es calculado."""
    ids = ["departamento/07", "seccional_policial/0701"]
    r = llamar(con_seguridad, "obtener_valores", {"indicador": "crim_x_tasa", "territorios": ids})
    assert [(v["es_estimado"], v["calculado"], v["formula"]) for v in r["valores"]] == [
        (False, True, "crim_x / población × 100.000"), (True, True, "crim_x / población × 100.000")]
    assert "Población: INE" in r["indicador"]["nota"]
    r = llamar(con_seguridad, "obtener_valores", {"indicador": "crim_x", "territorios": ids})
    assert not any(v["calculado"] or v["es_estimado"] for v in r["valores"])
    assert "Agregado por el observatorio" in r["indicador"]["nota"]
    r = llamar(con_seguridad, "buscar_indicadores", {"tema": "seguridad", "limite": 100})
    # con los datos completos, también los delitos reales (activos desde #441) y la victimización (#477); con el fixture, solo los de la prueba
    codigos = {i["codigo"] for i in r["indicadores"]}
    if os.environ.get("OBS_DATOS", "fixture") == "completo":
        assert {"crim_x", "crim_x_tasa"} <= codigos and all(c.startswith(("crim_", "vict_")) for c in codigos)
    else:
        assert codigos == {"crim_x", "crim_x_tasa"}


def test_c36_las_reglas_dicen_de_quien_son_los_limites_y_los_codigos(con_seguridad):
    """AC-C36: las instrucciones y las reglas nombran al MI; ningún texto llama «código INE» a todos los códigos."""
    async def f(c):
        return c.instructions, await c.list_tools(), await c.read_resource("observatorio://reglas")
    instrucciones, herramientas, reglas = conversar(con_seguridad, f)
    assert len(instrucciones.splitlines()) <= 12
    (buscar,) = [t.description for t in herramientas.tools if t.name == "buscar_territorios"]
    for texto in (instrucciones, reglas.contents[0].text, buscar):
        assert "Ministerio del Interior" in texto
    assert "nombre o código INE" not in buscar
