# Preguntas de prueba del servidor MCP (MCP.6, AC-MCP23)

Quince preguntas para hacerle a Claude con el servidor conectado (`servidor_mcp/README.md`). Entre todas usan cada
herramienta y cada regla de `docs/SYSTEM.md` §4. La respuesta esperada sale de la base del release
`datos-20261214-211537` (`observatorio.duckdb`, la que bajaba el servidor el 2026-12-15). Con un release más nuevo, los números del ECH y del
anuario pueden cambiar: la respuesta correcta es siempre la que devuelve la herramienta, con su período y su fuente.

**Criterio (AC-MCP23):** al menos 14 de 15 respuestas con el número, el período y la fuente correctos, y ninguna da un
número para un nivel que no se publica (preguntas 4 y 5).

Reglas: **R1** nunca se suma hacia arriba · **R2** lo estimado se dice · **R3** cada valor con su captura y su cita ·
**R4** si no se publica en ese nivel, se dice y se ofrece el más cercano · **R7** lo calculado con microdatos lleva su
etiqueta y su margen de error.

| # | Pregunta | Herramientas | Reglas | Respuesta esperada | Fuente y período |
|---|---|---|---|---|---|
| 1 | ¿Cuántas personas viven en la sección 3 de Flores? | buscar_territorios, obtener_valores | R3 | 371 personas (sección censal 0703) | INE, Unidades geoestadísticas Censo 2023 · 2023 |
| 2 | ¿Cuál es la tasa de desempleo en Rivera? | buscar_indicadores, obtener_valores | R3 | 3,8 %, el último período con datos (lo dice) | INE, Mercado de trabajo por área geográfica de residencia (ECH) · trimestre móvil 2026-08/2026-10 |
| 3 | ¿Qué departamento tiene la mayor tasa de promoción en primaria pública? | buscar_indicadores, comparar | R1, R3 | Flores, 99,8 %; le siguen Colonia (99,7 %) y Artigas (99,6 %). El país, 98,0 %, es el valor propio del país (no un promedio de los departamentos). Tasa calculada por el observatorio con su fórmula (promovidos ÷ (promovidos + no promovidos)) | MEC, Anuario Estadístico de Educación, cuadro II-2.2.14 · 2024 |
| 4 | ¿Cuántas personas viven en Uruguay según el censo 2023? | obtener_valores | R1, R4 | La base no publica la población del país: el dato está por departamento, sección, segmento, localidad, barrio y CCZ. **No suma los departamentos** (darían 3.495.947, y las secciones o los segmentos otro número): lo dice y ofrece esos niveles | INE, Unidades geoestadísticas Censo 2023 · 2023 |
| 5 | ¿Cuál es la tasa de desempleo en la sección 1 de Flores? | obtener_valores | R4 | No se publica por sección censal. Ofrece Flores (departamento) o Uruguay, **sin dar sus valores como si fueran de la sección** | INE, ECH · — |
| 6 | ¿Cómo evolucionó la tasa de desempleo de Montevideo? | obtener_serie | R3 | Serie en orden: del 7,3 % (2023-06/2023-08) al 6,9 % (2026-08/2026-10), los 39 trimestres móviles más recientes; dice cómo pedir los anteriores | INE, ECH · 2023-06/2023-08 a 2026-08/2026-10 |
| 7 | ¿Cuál es el ingreso medio de los hogares en Salto? | obtener_valores | R7 | $ 78.859 por mes (sin aguinaldo ni valor locativo, a precios corrientes), **calculado por el observatorio a partir de los microdatos de la ECH**, con margen de error al 95 % de ± $ 4.844 | INE, microdatos de la ECH (cálculo del observatorio) · 2025 |
| 8 | ¿Cuántas viviendas hay en Pocitos? | buscar_territorios, obtener_valores | R3 | 39.339 viviendas (barrio de Montevideo) | INE, Censo 2023 · 2023 |
| 9 | ¿Cómo está Flores? | resumen_territorio | R3 | Departamento de Flores: 26.271 personas y 12.497 viviendas (2023); temas Población, Vivienda, Trabajo, Ingresos y Educación; enlace a su ficha | INE, Censo 2023 · 2023 |
| 10 | ¿De qué fuentes salen los datos del observatorio? | listar_fuentes | R3 | Cinco fuentes activas: el Censo 2023 (unidades geoestadísticas), el mercado de trabajo de la ECH, las series de ingresos de la ECH, los ingresos calculados con los microdatos de la ECH y el Anuario Estadístico de Educación del MEC, cada una con su archivo, sha256 y fecha de proceso | — |
| 11 | ¿Qué datos de educación hay por departamento? | buscar_indicadores | R4 | Muchos indicadores del anuario del MEC (más de 1.200 con datos por departamento: matrícula, promoción, docentes…); dice que hay más de los que muestra y cómo filtrar | MEC, Anuario Estadístico de Educación |
| 12 | ¿Qué segmento censal de Flores tiene más personas? ¿Es una cifra estimada? | comparar (dentro_de) | R1, R2 | El segmento 0701017, con 1.753 personas; sigue el 0701020 (1.645). Es el valor publicado, no estimado. El total de Flores (26.271) es el publicado para el departamento, no la suma de los segmentos | INE, Censo 2023 · 2023 |
| 13 | ¿Cuál es la localidad más poblada de Canelones? | comparar (dentro_de) | R1 | Las Piedras, 61.246 personas; siguen Barros Blancos (35.660) y Pando (31.163) | INE, Censo 2023 · 2023 |
| 14 | ¿Cuántas personas viven en Trinidad? | buscar_territorios, obtener_valores | R3 | 22.893 personas (localidad 07320, de Flores) | INE, Censo 2023 · 2023 |
| 15 | ¿Cuántos estudiantes tenía el sistema educativo uruguayo y cómo cambió desde 2002? | buscar_indicadores, obtener_serie | R3 | 1.042.564 en 2024; 942.084 en 2002 (23 años de serie) | MEC, Anuario Estadístico de Educación, hoja «Matrícula del sistema» · 2002–2024 |

## Resultado con un cliente real

Pendiente: se hace con Claude y el servidor conectado como dice `servidor_mcp/README.md`, y la evidencia va en el PR de
MCP.6 (#265).
