"""Servidor MCP del Observatorio Uruguay (MCP.2, AC-MCP3…MCP7): stdio, la base del release en solo lectura,
herramientas curadas (sin SQL, D-MCP.3), nombres y textos en español (D-MCP.4) y solo fuentes activas (D-MCP.7)."""

from __future__ import annotations

import sys
from typing import Annotated

import duckdb
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from .busqueda import LIMITE, LIMITE_MAX, MAX_BYTES, Busqueda, bytes_resultado, paginar
from .comparar import POR_PAGINA, Comparar
from .datos import Base, ErrorDatos, obtener_base
from .valores import MAX_TERRITORIOS, Valores, texto_cita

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

Los límites y los códigos de los territorios son del INE (Censo 2023), salvo los de las **seccionales policiales**, que
son del Ministerio del Interior (MI): sus ids empiezan con `MI-2025/` y su código no es un código INE.

Solo se muestran las fuentes activas: las que están «en preparación» quedan en el release pero no se publican.

## Glosario
- **Captura**: un archivo de la fuente, con su sha256 y su fecha de proceso.
- **Indicador calculado** (`calculado`): lo calcula el observatorio. A partir de valores publicados (una tasa, un
  porcentaje), con su fórmula; o a partir de los microdatos de la ECH (ingresos y pobreza por departamento), con la etiqueta
  `etiqueta_calculo`, y cada valor con su margen de error al 95 % (`margen_error_95`) y su método. Al citarlo, decí
  que lo calculó el observatorio y da el margen; para País, Montevideo y el Interior, la referencia es la cifra del INE.
- **Margen de error** (`margen_error_95`): al 95 %, en la unidad del valor. En un indicador que no es calculado, lo
  publica la propia fuente (la pobreza del INE), y solo para algunos valores: si falta, no lo estimes.
- **Período**: el año, el trimestre o el trimestre móvil al que se refiere el valor; en el Censo, 2023.
- **Nivel**: país, región, departamento, municipio, seccional policial, sección, barrio, segmento, localidad…
- **Se superpone** (`seccionales_que_se_superponen`): la seccional policial comparte una parte del área de una sección,
  un segmento o un barrio, pero no lo contiene. El porcentaje es de área, no de población ni de delitos: no sirve para
  sumar ni repartir valores.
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
        f"Niveles: {', '.join(niveles)}. Los límites y códigos son del INE, salvo los de las seccionales "
        "policiales, del Ministerio del Interior (MI). Usá solo las herramientas; no hay SQL.",
        "Reglas (no negociables):",
        "1. Cada valor está al nivel en que lo publica la fuente: nunca sumes territorios para armar un nivel superior.",
        "2. Un valor repartido hacia abajo es una estimación (es_estimado) y hay que decirlo.",
        "3. Cada valor tiene su captura: archivo de la fuente, sha256 y fecha de proceso.",
        "4. Si un indicador no existe en un nivel, decilo y ofrecé el nivel más cercano que lo tenga; no inventes ni sustituyas.",
        "Si las herramientas no tienen un dato, no lo completes con cifras de memoria ni de otras fuentes: decí que no está.",
        "Citá cada número con su fuente y su período (las herramientas devuelven el texto en «cita»); el período es el que "
        "trae cada valor, no el año de hoy ni el de la fuente.",
        "Más detalle en el recurso observatorio://reglas.",
    ])


def crear_servidor(base: Base) -> MCPServer:
    con = duckdb.connect(str(base.ruta), read_only=True)  # AC-MCP6: solo lectura
    servidor = MCPServer("observatorio-uruguay", title="Observatorio Uruguay", instructions=instrucciones(con, base))

    def cabecera() -> dict:
        """Cada resultado dice de qué release salen los datos (AC-MCP5) y, sin red, que es la copia guardada."""
        return {"release": base.release, **({"aviso": base.nota} if base.nota else {})}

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
            cita = texto_cita(organismo, nombre, archivo, sha, fecha)
            fuentes.append({"id": id_, "nombre": nombre, "organismo": organismo, "licencia": licencia, "pagina": pagina,
                            "frecuencia": frecuencia,
                            "ultima_captura": {"archivo": archivo, "sha256": sha, "fecha_proceso": fecha} if archivo else None,
                            "cita": cita})
        return paginar(fuentes, LIMITE_MAX, "fuentes", cabecera())

    busqueda = Busqueda(con)

    @servidor.tool(description=(
        "Busca territorios de Uruguay por nombre o código (del INE; el de las seccionales policiales es del Ministerio del Interior), sin importar tildes ni mayúsculas, y devuelve su id "
        "para pedir valores. Cada resultado trae id, nivel, código, nombre, departamento (depto), padre y contexto. "
        "Filtros opcionales: nivel (" + ", ".join(busqueda.niveles) + ") y depto (código INE de dos cifras o nombre). "
        "Las secciones y los segmentos se encuentran por código, o por nombre si se pide ese nivel. Sin texto, con "
        "nivel o depto, lista los territorios. Devuelve como mucho 100 y dice cuántos más hay (hay_mas, cuantos_mas)."))
    def buscar_territorios(texto: Annotated[str, Field(description="Nombre o código, p. ej. «paysandu», «0701» o «seccional 10 montevideo».")] = "",
                           nivel: Annotated[str | None, Field(description="Solo este nivel.")] = None,
                           depto: Annotated[str | None, Field(description="Solo dentro de este departamento.")] = None,
                           limite: Limite = LIMITE) -> dict:
        return busqueda.buscar_territorios(texto, nivel, depto, limite, cabecera())

    @servidor.tool(description=(
        "Busca indicadores (población, viviendas, trabajo, ingresos, educación, seguridad…) por palabras del nombre o por "
        "código. Cada resultado trae código, nombre, unidad, tema, fuente, los niveles y los períodos con datos y si es "
        "calculado por el observatorio (con su fórmula, o con la etiqueta de los calculados con microdatos). Filtros opcionales: tema (" + ", ".join(busqueda.temas) + ") "
        "y nivel (solo indicadores con datos en ese nivel). Devuelve como mucho 100 y dice cuántos más hay."))
    def buscar_indicadores(texto: Annotated[str, Field(description="Palabras del nombre o el código, p. ej. «desempleo».")] = "",
                           tema: Annotated[str | None, Field(description="Solo este tema.")] = None,
                           nivel: Annotated[str | None, Field(description="Solo con datos en este nivel.")] = None,
                           limite: Limite = LIMITE) -> dict:
        return busqueda.buscar_indicadores(texto, tema, nivel, limite, cabecera())

    valores = Valores(con, busqueda.por_id)

    @servidor.tool(description=(
        "Devuelve el valor publicado de un indicador en uno o más territorios (hasta " + str(MAX_TERRITORIOS) + "), "
        "con unidad, período, nivel, si es estimado o calculado (con la fórmula, o con la etiqueta, el margen de error y el método de los calculados con microdatos), el margen de error si lo publica la fuente, la nota del indicador y la cita (fuente, archivo, "
        "sha256, fecha de proceso, captura_id). Sin período, usa el último con datos y lo dice. Si un territorio no "
        "tiene dato, lo dice en sin_dato con el motivo y los territorios que lo contienen y los niveles que sí lo "
        "tienen: nunca sumes ni sustituyas, pedí el valor de la alternativa si hace falta. En delitos también dice qué "
        "seccionales policiales se superponen con el territorio: no lo contienen (cuantas_mas: las que no entraron; "
        "vienen todas si pedís menos territorios). Los ids salen de "
        "buscar_indicadores y buscar_territorios."))
    def obtener_valores(indicador: Annotated[str, Field(description="Código del indicador (de buscar_indicadores).")],
                        territorios: Annotated[list[str], Field(min_length=1, max_length=MAX_TERRITORIOS,
                                                                description="Ids de territorio (de buscar_territorios).")],
                        periodo: Annotated[str | None, Field(description="Período, p. ej. «2023»; sin él, el último.")] = None
                        ) -> dict:
        resultado = valores.recortar_superpuestas({**cabecera(), **valores.obtener(indicador, territorios, periodo)})
        if bytes_resultado(resultado) > MAX_BYTES:  # AC-MCP11
            raise ToolError(f"La respuesta pasa de {MAX_BYTES // 1000} kB: pedí menos territorios por llamada.")
        return resultado

    @servidor.tool(description=(
        "Devuelve la serie de un indicador en un territorio, con los períodos en orden: valor, período, si es estimado "
        "o calculado (con la fórmula, o con la etiqueta, el margen de error y el método), el margen de error si lo publica la fuente y la cita de cada valor. Si el concepto del indicador cambia entre años, lo dice en "
        "«corte» con el motivo y los indicadores del mismo cuadro que tienen los otros años: no son comparables, no los "
        "unas. Si el territorio no tiene datos, sin_dato dice por qué y dónde sí. Una serie larga trae los períodos más "
        "recientes y dice cómo pedir los anteriores (hasta). Los ids salen de buscar_indicadores y "
        "buscar_territorios."))
    def obtener_serie(indicador: Annotated[str, Field(description="Código del indicador (de buscar_indicadores).")],
                      territorio: Annotated[str, Field(description="Id del territorio (de buscar_territorios).")],
                      hasta: Annotated[str | None, Field(description="Solo hasta este período, para pedir la parte "
                                                                      "anterior de una serie larga.")] = None) -> dict:
        return valores.serie(indicador, territorio, hasta, cabecera())

    comparar_ = Comparar(busqueda, valores)

    @servidor.tool(description=(
        "Compara un indicador entre todos los territorios de un nivel (p. ej. los 19 departamentos), de mayor a menor, "
        "con su puesto y su margen de error, si lo hay; los territorios sin valor van aparte. dentro_de acota a un departamento (id, código o nombre) o "
        "a la región del Interior. Los niveles grandes (segmento, localidad, sección) vienen en páginas de "
        + str(POR_PAGINA) + " (pagina) con la cantidad total. Solo muestra el total del país o del departamento si la "
        "fuente lo publica: nunca sumes, promedies ni calcules proporciones con los valores listados. Sin período, usa el "
        "último con datos en ese nivel y lo dice. Los ids salen de buscar_indicadores y buscar_territorios."))
    def comparar(indicador: Annotated[str, Field(description="Código del indicador (de buscar_indicadores).")],
                 nivel: Annotated[str, Field(description="Nivel a comparar, p. ej. «departamento».")],
                 periodo: Annotated[str | None, Field(description="Período; sin él, el último con datos.")] = None,
                 dentro_de: Annotated[str | None, Field(description="Solo dentro de este departamento o del Interior.")] = None,
                 pagina: Annotated[int, Field(ge=1, description="Página (de " + str(POR_PAGINA) + "), desde 1.")] = 1,
                 orden: Annotated[str, Field(description="«mayor» (de mayor a menor, por defecto) o «menor».")] = "mayor"
                 ) -> dict:
        return comparar_.comparar(indicador, nivel, periodo, dentro_de, pagina, orden, cabecera())

    @servidor.tool(description=(
        "Resumen de un territorio: sus padres (departamento, país…), los territorios a los que pertenece, los temas con "
        "datos propios, los temas que se publican en un nivel que lo contiene (p. ej. «Educación: datos por "
        "departamento», con ese territorio y su enlace), las seccionales policiales que se superponen con una sección, un "
        "segmento o un barrio (no lo contienen), lo primero que muestra su ficha (personas y viviendas, el "
        "último período, con su cita) y el enlace a su ficha en el sitio. El id sale de buscar_territorios."))
    def resumen_territorio(territorio: Annotated[str, Field(description="Id del territorio (de buscar_territorios).")]
                           ) -> dict:
        return comparar_.resumen(territorio, cabecera())

    servidor._conexion, servidor._busqueda = con, busqueda  # para los tests (AC-MCP6: solo lectura)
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
