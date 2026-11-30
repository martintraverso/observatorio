# Servidor MCP del Observatorio Uruguay

Un servidor [MCP](https://modelcontextprotocol.io) local (stdio) para preguntarle a un LLM por los datos del observatorio: cada número sale de la base del último release de datos, con su fuente, archivo y período.

## Instalar

```sh
uvx --from "git+https://github.com/martintraverso/observatorio#subdirectory=servidor_mcp" observatorio-mcp
```

En Claude Desktop o Claude Code, como servidor stdio con el comando `observatorio-mcp`.

## Datos

- La primera vez baja `observatorio.duckdb` del último release (`releases/latest`) a la caché del usuario (`$XDG_CACHE_HOME/observatorio-mcp/`, o `~/.cache/observatorio-mcp/`), con la etiqueta del release.
- Después usa esa copia y busca un release más nuevo como mucho una vez cada 24 horas.
- Sin red, usa la copia que tiene y lo dice.
- `OBS_MCP_DB=/ruta/observatorio.duckdb` usa una base local (desarrollo y tests). La base se abre en solo lectura.
