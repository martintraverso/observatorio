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
import pytest
from mcp import StdioServerParameters
from mcp.client import Client
from observatorio_mcp import datos
from observatorio_mcp.datos import Base, ErrorDatos, obtener_base
from observatorio_mcp.servidor import crear_servidor

RAIZ = Path(__file__).resolve().parents[1]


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
    assert {t.name for t in herramientas.tools} == {"listar_fuentes"}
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
    assert anyio.run(correr) == ["listar_fuentes"]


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
