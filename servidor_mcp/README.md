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

## Herramientas

- `listar_fuentes`: las fuentes activas, con su última captura y el texto para citarla.
- `buscar_territorios(texto, nivel?, depto?, limite?)`: el id de un territorio a partir de su nombre o código INE, sin importar tildes ni mayúsculas, ordenado como el buscador de la app. Las secciones y los segmentos se encuentran por código, o por nombre o número si se pide ese nivel dentro de un departamento («sección 3» de Flores es la 0703).
- `buscar_indicadores(texto, tema?, nivel?, limite?)`: código, nombre, unidad, tema, fuente, niveles y períodos con datos, y si es calculado: con su fórmula, o con `etiqueta_calculo` si lo calculó el observatorio con los microdatos de la ECH.
- `obtener_valores(indicador, territorios, periodo?)`: el valor publicado en hasta 20 territorios, con unidad, período, nivel, si es estimado o calculado (con la fórmula; los calculados con microdatos, con `etiqueta_calculo`, `margen_error_95` en cada valor y el método y su página, `metodo_url`, una vez en el indicador) y la cita (fuente, archivo, sha256, fecha de proceso, `captura_id`); la nota del indicador va una vez. Sin período, el último con datos. Si un territorio no tiene dato, `sin_dato` dice el motivo («no se publica por sección censal», «sin dato para 2023») y qué territorios que lo contienen y qué niveles sí lo tienen, sin dar sus valores en su lugar: nunca se suma ni se sustituye.
- `obtener_serie(indicador, territorio, hasta?)`: la serie en orden de fecha, con las mismas marcas, cita y `sin_dato`. Si el concepto del indicador cambia entre años (`corte`), trae solo ese indicador en un tramo, con el motivo, el aviso de que no es comparable con el otro concepto y los demás indicadores del mismo cuadro que tienen los años que le faltan, sin unirlos. Una serie de más de 100 períodos o ~25 kB trae los más recientes y dice cómo pedir los anteriores (`hasta`).

- `comparar(indicador, nivel, periodo?, dentro_de?, pagina?, orden?)`: el valor publicado en cada territorio de un nivel, de mayor a menor (o de menor a mayor), con su puesto (los empates lo comparten); los territorios sin valor van aparte. `dentro_de` acota a un departamento o a la región del Interior. Los niveles grandes vienen en páginas de 100 con la cantidad total. El total del país, la región o el departamento aparece solo si la fuente lo publica como su propia observación (`total_publicado`); nunca se calcula una suma, un promedio ni una proporción de los listados.
- `resumen_territorio(territorio)`: sus padres, los territorios a los que pertenece, los temas con datos propios, los que se publican en un nivel que lo contiene («Educación: datos por departamento», «Trabajo: se publica por departamento», con ese territorio y su enlace), lo primero que muestra su ficha (personas y viviendas, el último período, con su cita) y el enlace a su ficha en el sitio.

Cada lista devuelve 20 resultados por defecto y como mucho 100, sin pasar de ~25 kB, y dice cuántos hay en total y cuántos quedaron afuera (`total`, `hay_mas`, `cuantos_mas`).

Recurso: `observatorio://reglas` (las reglas de los datos y un glosario).
