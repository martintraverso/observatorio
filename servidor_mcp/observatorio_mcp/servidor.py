"""Servidor MCP del Observatorio Uruguay (MCP.2, AC-MCP3…MCP7): stdio, la base del release en solo lectura,
herramientas curadas (sin SQL, D-MCP.3), nombres y textos en español (D-MCP.4) y solo fuentes activas (D-MCP.7)."""

from __future__ import annotations

import sys
from typing import Annotated

import duckdb
from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .busqueda import LIMITE, LIMITE_MAX, Busqueda, paginar
from .datos import Base, ErrorDatos, obtener_base

Limite = Annotated[int, Field(ge=1, le=LIMITE_MAX, description=f"Cuántos resultados devolver (por defecto {LIMITE}, "
                                                               f"como mucho {LIMITE_MAX}).")]

REGLAS = """# Reglas de los datos del Observatorio Uruguay

1. **Cada valor está al nivel en que lo publica la fuente.** Nunca se suman territorios para armar un nivel superior:
   en el Censo 2023 los departamentos suman 3.495.947 personas y las secciones o segmentos 3.338.018, porque el INE
   ubica parte de la población solo por localidad o departamento.
2. **Un valor repartido hacia abajo es una estimación** (`es_estimado`) y se dice así.
3. **Cada valor tiene su captura**: el archivo de la fuente, su sha256 y la fecha en que se procesó.
4. **Si un indicador no existe en un nivel, se dice** y se ofrece el nivel más cercano que lo tiene; nunca se inventa
   ni se sustituye en silencio.

Solo se muestran las fuentes activas: las que están «en preparación» quedan en el release pero no se publican.

## Glosario
- **Captura**: un archivo de la fuente, con su sha256 y su fecha de proceso.
- **Indicador calculado** (`calculado`): lo calcula el observatorio a partir de valores publicados (una tasa, un
  porcentaje), con su fórmula.
- **Período**: el año, el trimestre o el trimestre móvil al que se refiere el valor; en el Censo, 2023.
- **Nivel**: país, región, departamento, municipio, sección, barrio, segmento, localidad…
"""


def _resumen(con: duckdb.DuckDBPyConnection) -> tuple[list[str], str, list[str]]:
    fuentes = [r[0] for r in con.execute("select nombre from fuentes where estado = 'activa' order by nombre").fetchall()]
    desde, hasta = con.execute("select min(year(cast(periodo_inicio as date))), max(year(cast(periodo_fin as date))) "
                               "from v_publicadas").fetchone()
    niveles = [r[0] for r in con.execute("select distinct nivel from v_publicadas order by nivel").fetchall()]
    return fuentes, f"{desde}–{hasta}", niveles


def instrucciones(con: duckdb.DuckDBPyConnection, base: Base) -> str:
    """AC-MCP4: qué son los datos, las cuatro reglas de §4 y cómo citar, en no más de 12 líneas."""
    fuentes, anios, niveles = _resumen(con)
    return "\n".join([
        f"Datos públicos de Uruguay del Observatorio Uruguay (release {base.release}), {anios}: {'; '.join(fuentes)}.",
        f"Niveles: {', '.join(niveles)}. Usá solo las herramientas; no hay SQL.",
        "Reglas (no negociables):",
        "1. Cada valor está al nivel en que lo publica la fuente: nunca sumes territorios para armar un nivel superior.",
        "2. Un valor repartido hacia abajo es una estimación (es_estimado) y hay que decirlo.",
        "3. Cada valor tiene su captura: archivo de la fuente, sha256 y fecha de proceso.",
        "4. Si un indicador no existe en un nivel, decilo y ofrecé el nivel más cercano que lo tenga; no inventes ni sustituyas.",
        "Citá cada número con su fuente y su período (las herramientas devuelven el texto en «cita»).",
        "Más detalle en el recurso observatorio://reglas.",
    ])


def crear_servidor(base: Base) -> MCPServer:
    con = duckdb.connect(str(base.ruta), read_only=True)  # AC-MCP6: solo lectura
    servidor = MCPServer("observatorio-uruguay", title="Observatorio Uruguay", instructions=instrucciones(con, base))

    def envoltorio(datos: dict) -> dict:
        """Cada resultado dice de qué release salen los datos (AC-MCP5) y, sin red, que es la copia guardada."""
        return {"release": base.release, **({"aviso": base.nota} if base.nota else {}), **datos}

    @servidor.resource("observatorio://reglas", name="reglas", title="Reglas de los datos",
                       description="Las reglas de los datos del observatorio y un glosario.", mime_type="text/markdown")
    def reglas() -> str:
        return REGLAS

    @servidor.tool(description="Lista las fuentes activas del observatorio: nombre, organismo, licencia, página, "
                               "frecuencia, la última captura (archivo, sha256, fecha de proceso) y el texto para citarla.")
    def listar_fuentes() -> dict:
        # un cursor por llamada: el SDK corre las herramientas síncronas en hilos
        filas = con.cursor().execute("""
            select f.id, f.nombre, f.organismo, f.licencia, f.pagina, f.frecuencia, c.archivo, c.sha256, c.fecha_proceso
            from fuentes f
            left join (select *, row_number() over (partition by fuente_id order by fecha_proceso desc, archivo desc) n
                       from capturas where vigente) c on c.fuente_id = f.id and c.n = 1
            where f.estado = 'activa' order by f.nombre""").fetchall()
        fuentes = []
        for id_, nombre, organismo, licencia, pagina, frecuencia, archivo, sha, fecha in filas:
            cita = f"{organismo}, {nombre}." + (f" Archivo {archivo} (sha256 {sha[:12]}…), procesado el {str(fecha)[:10]}." if archivo else "")
            fuentes.append({"id": id_, "nombre": nombre, "organismo": organismo, "licencia": licencia, "pagina": pagina,
                            "frecuencia": frecuencia,
                            "ultima_captura": {"archivo": archivo, "sha256": sha, "fecha_proceso": fecha} if archivo else None,
                            "cita": cita})
        return envoltorio(paginar(fuentes, LIMITE_MAX, "fuentes"))

    busqueda = Busqueda(con)

    @servidor.tool(description=(
        "Busca territorios de Uruguay por nombre o código INE, sin importar tildes ni mayúsculas, y devuelve su id "
        "para pedir valores. Cada resultado trae id, nivel, código, nombre, departamento (depto), padre y contexto. "
        "Filtros opcionales: nivel (" + ", ".join(busqueda.niveles) + ") y depto (código INE de dos cifras o nombre). "
        "Las secciones y los segmentos se encuentran por código, o por nombre si se pide ese nivel. Sin texto, con "
        "nivel o depto, lista los territorios. Devuelve como mucho 100 y dice cuántos más hay (hay_mas, cuantos_mas)."))
    def buscar_territorios(texto: Annotated[str, Field(description="Nombre o código INE, p. ej. «paysandu» o «0701».")] = "",
                           nivel: Annotated[str | None, Field(description="Solo este nivel.")] = None,
                           depto: Annotated[str | None, Field(description="Solo dentro de este departamento.")] = None,
                           limite: Limite = LIMITE) -> dict:
        return envoltorio(busqueda.buscar_territorios(texto, nivel, depto, limite))

    @servidor.tool(description=(
        "Busca indicadores (población, viviendas, trabajo, ingresos, educación…) por palabras del nombre o por "
        "código. Cada resultado trae código, nombre, unidad, tema, fuente, los niveles y los períodos con datos y si es "
        "calculado por el observatorio (con su fórmula). Filtros opcionales: tema (" + ", ".join(busqueda.temas) + ") "
        "y nivel (solo indicadores con datos en ese nivel). Devuelve como mucho 100 y dice cuántos más hay."))
    def buscar_indicadores(texto: Annotated[str, Field(description="Palabras del nombre o el código, p. ej. «desempleo».")] = "",
                           tema: Annotated[str | None, Field(description="Solo este tema.")] = None,
                           nivel: Annotated[str | None, Field(description="Solo con datos en este nivel.")] = None,
                           limite: Limite = LIMITE) -> dict:
        return envoltorio(busqueda.buscar_indicadores(texto, tema, nivel, limite))

    servidor._conexion = con  # para los tests (AC-MCP6: solo lectura)
    return servidor


def main() -> int:
    try:
        base = obtener_base()
        servidor = crear_servidor(base)
    except ErrorDatos as e:
        print(f"observatorio-mcp: {e}", file=sys.stderr)
        return 1
    except duckdb.Error as e:  # un archivo que no es una base DuckDB (OBS_MCP_DB mal apuntado, una copia dañada)
        print(f"observatorio-mcp: no se pudo abrir la base {base.ruta}: {e}. Si es la de la caché, borrala para que "
              "se vuelva a bajar; si es OBS_MCP_DB, apuntala a un observatorio.duckdb.", file=sys.stderr)
        return 1
    servidor.run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
