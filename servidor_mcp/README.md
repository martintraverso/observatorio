# Servidor MCP del Observatorio Uruguay

Un servidor [MCP](https://modelcontextprotocol.io) local (stdio) para preguntarle a un LLM por los datos del observatorio: cada número sale de la base del último release de datos, con su fuente, archivo y período.

## Instalar

Hace falta [uv](https://docs.astral.sh/uv/getting-started/installation/), que trae `uvx` y baja Python si no lo
tenés:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh        # macOS y Linux
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows
```

No hay que clonar el repositorio: `uvx` instala el paquete desde GitHub la primera vez y lo deja en su caché. El
comando del servidor es:

```sh
uvx --from "git+https://github.com/martintraverso/observatorio#subdirectory=servidor_mcp" observatorio-mcp
```

Corrido así, en una terminal, se queda esperando un cliente MCP por stdio (se corta con Ctrl+C): no hace falta
dejarlo abierto, el cliente lo arranca solo.

### Claude Code

```sh
claude mcp add observatorio -- uvx --from "git+https://github.com/martintraverso/observatorio#subdirectory=servidor_mcp" observatorio-mcp
```

Con `--scope user` queda para todos tus proyectos; sin él, solo para la carpeta donde lo corriste. `claude mcp list`
muestra si está conectado, y dentro de Claude Code `/mcp` lista sus herramientas.

### Claude Desktop

En *Configuración → Desarrollador → Editar configuración* se abre `claude_desktop_config.json` (en macOS,
`~/Library/Application Support/Claude/`; en Windows, `%APPDATA%\Claude\`). Agregá el servidor y reiniciá Claude Desktop:

```json
{
  "mcpServers": {
    "observatorio": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/martintraverso/observatorio#subdirectory=servidor_mcp", "observatorio-mcp"]
    }
  }
}
```

Si Claude Desktop no encuentra `uvx`, poné la ruta completa (`which uvx` en macOS y Linux, `where uvx` en Windows).

### Otros clientes MCP

Cualquier cliente que arranque servidores **stdio** sirve: el comando es `uvx` y los argumentos, los de arriba. No
necesita claves ni variables de entorno.

### Actualizar

`uvx` reusa el paquete que ya bajó. Para traer la última versión del servidor:
`uvx --refresh --from "git+https://github.com/martintraverso/observatorio#subdirectory=servidor_mcp" observatorio-mcp`.
Los datos se actualizan solos (ver abajo).

### Para probar

Preguntas de ejemplo, con la respuesta esperada: [`docs/investigacion/mcp_preguntas.md`](../docs/investigacion/mcp_preguntas.md).
Por ejemplo: «¿Cuántas personas viven en la sección 3 de Flores?» o «¿Qué departamento tiene la mayor tasa de promoción
en primaria pública?».

## Datos

- La primera vez baja `observatorio.duckdb` (unos 70 MB) del último release (`releases/latest`) a la caché del usuario (`$XDG_CACHE_HOME/observatorio-mcp/`, o `~/.cache/observatorio-mcp/`; también en macOS, y en Windows `%USERPROFILE%\.cache\observatorio-mcp\`), con la etiqueta del release (`release.json`). Para empezar de cero, borrá esa carpeta.
- Después usa esa copia y busca un release más nuevo como mucho una vez cada 24 horas.
- Sin red, usa la copia que tiene y lo dice.
- `OBS_MCP_DB=/ruta/observatorio.duckdb` usa una base local (desarrollo y tests). La base se abre en solo lectura.

## Herramientas

- `listar_fuentes`: las fuentes activas, con su última captura y el texto para citarla.
- `buscar_territorios(texto, nivel?, depto?, limite?)`: el id de un territorio a partir de su nombre o código (del INE; el de las seccionales policiales es del Ministerio del Interior), sin importar tildes ni mayúsculas, ordenado como el buscador de la app. Las secciones y los segmentos se encuentran por código, o por nombre o número si se pide ese nivel dentro de un departamento («sección 3» de Flores es la 0703). Cada departamento tiene su «Seccional 10»: se busca con su nombre («seccional 10 montevideo») o con `depto`.
- `buscar_indicadores(texto, tema?, nivel?, limite?)`: código, nombre, unidad, tema, fuente, niveles y períodos con datos, y si es calculado: con su fórmula, o con `etiqueta_calculo` si lo calculó el observatorio con los microdatos de la ECH.
- `obtener_valores(indicador, territorios, periodo?)`: el valor publicado en hasta 20 territorios, con unidad, período, nivel, si es estimado o calculado (con la fórmula; los calculados con microdatos, con `etiqueta_calculo`, `margen_error_95` en cada valor y el método y su página, `metodo_url`, una vez en el indicador), el margen que publica la propia fuente si lo hay (`margen_error_95`, como en la pobreza del INE) y la cita (fuente, archivo, sha256, fecha de proceso, `captura_id`); la nota del indicador va una vez. Sin período, el último con datos. Si un territorio no tiene dato, `sin_dato` dice el motivo («no se publica por sección censal», «sin dato para 2023») y qué territorios que lo contienen y qué niveles sí lo tienen, sin dar sus valores en su lugar: nunca se suma ni se sustituye. Los niveles van del más cercano al más lejano. En delitos, una sección, un segmento o un barrio sin dato trae también `seccionales_que_se_superponen`, con el porcentaje del área: se superponen, no lo contienen (si la respuesta no entra en 25 kB, las de más área y `cuantas_mas`).
- `obtener_serie(indicador, territorio, hasta?)`: la serie en orden de fecha, con las mismas marcas, cita y `sin_dato`. Si el concepto del indicador cambia entre años (`corte`), trae solo ese indicador en un tramo, con el motivo, el aviso de que no es comparable con el otro concepto y los demás indicadores del mismo cuadro que tienen los años que le faltan, sin unirlos. Una serie de más de 100 períodos o ~25 kB trae los más recientes y dice cómo pedir los anteriores (`hasta`).

- `comparar(indicador, nivel, periodo?, dentro_de?, pagina?, orden?)`: el valor publicado en cada territorio de un nivel, de mayor a menor (o de menor a mayor), con su puesto (los empates lo comparten) y su `margen_error_95`, si lo hay; los territorios sin valor van aparte. `dentro_de` acota a un departamento o a la región del Interior. Los niveles grandes vienen en páginas de 100 con la cantidad total. El total del país, la región o el departamento aparece solo si la fuente lo publica como su propia observación (`total_publicado`); nunca se calcula una suma, un promedio ni una proporción de los listados.
- `resumen_territorio(territorio)`: sus padres, los territorios a los que pertenece, las seccionales policiales que se superponen (en secciones, segmentos y barrios), los temas con datos propios, los que se publican en un nivel que lo contiene («Educación: datos por departamento», «Trabajo: se publica por departamento», con ese territorio y su enlace), lo primero que muestra su ficha (personas y viviendas, el último período, con su cita) y el enlace a su ficha en el sitio.

Cada lista devuelve 20 resultados por defecto y como mucho 100, sin pasar de ~25 kB, y dice cuántos hay en total y cuántos quedaron afuera (`total`, `hay_mas`, `cuantos_mas`).

Recurso: `observatorio://reglas` (las reglas de los datos y un glosario).
