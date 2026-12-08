# Ingresos con los microdatos de la ECH 2025: comparación con el INE (F3.9a, #159)

Generado por `scripts/ech_microdatos_spike.py`; no editar a mano. Solo resultados agregados: los microdatos
no se guardan en el repositorio ni en los releases (AC-I31, condiciones de uso del INE).

## Base

- Archivo: `ECH_2025_implantacion.csv` (base anual de implantación), 23.544 hogares y 55.395 personas según `HT19`.
- Origen: catálogo de microdatos del INE, https://www4.ine.gub.uy/anda/index.php/catalog/779 (requiere iniciar sesión). Bajada a mano por el mantenedor el 2026-12-06.
- sha256: `45ff6454b80607a320e5d2b1dcb9fcac7286664ce87e086839cf6f6512a346b9`.
- Valores publicados: ECHING10 y ECHING14, año 2025 (capturas `ine_ech_ingresos_series:30a02d757ee9`, `ine_ech_ingresos_series:40ac0f2bc9f2`).

## Variables

| Qué | Variable | Nota |
|---|---|---|
| Hogar, persona | `ID`, `nper` | La fila `nper = 1` trae las variables del hogar. |
| Ingreso del hogar sin valor locativo | `YDA_SVL` | Ingreso disponible ajustado (YDA), el concepto del INE desde 2025. `YDA − YDA_SVL = HT13` (valor locativo) en todos los hogares, salvo redondeo (≤ 0,1). |
| Aguinaldo | `g126_5`, `g134_5` | Aguinaldo de la ocupación principal y de la secundaria; se suman en el hogar y se restan para la variante «sin aguinaldo». |
| Personas del hogar | `HT19` | Denominador del per cápita. |
| Peso anual | `W_ANO` | El de los 19 departamentos como dominios de estimación. |
| Peso trimestral | `W_TRI` | Con `mes`, para reproducir los trimestres del INE. |

## Comparación con el INE (AC-I28)

Dos cálculos. **Con `W_ANO`**, el método que se usaría por departamento: es el que decide si el año se carga (total del país y Montevideo dentro de ±1 %). **Por trimestres**, como publica el INE el año (promedio de los cuatro trimestres, cada uno con `W_TRI`): muestra que las variables y la variante son las mismas que las del INE.

| Medida | Territorio | INE | Con `W_ANO` | Dif. | Por trimestres | Dif. |
|---|---|---:|---:|---:|---:|---:|
| Ingreso medio de los hogares | Total del país | 92.040 | 91.608 | -0,47 % | 92.084 | +0,05 % |
| Ingreso medio per cápita | Total del país | 32.632 | 32.494 | -0,42 % | 32.647 | +0,05 % |
| Ingreso medio de los hogares | Montevideo | 110.869 | 109.986 | -0,80 % | 110.896 | +0,02 % |
| Ingreso medio per cápita | Montevideo | 40.964 | 40.697 | -0,65 % | 40.974 | +0,02 % |
| Ingreso medio de los hogares | Interior | 79.377 | 79.236 | -0,18 % | 79.432 | +0,07 % |
| Ingreso medio per cápita | Interior | 27.398 | 27.344 | -0,20 % | 27.417 | +0,07 % |

Pesos corrientes por mes, sin aguinaldo y sin valor locativo. Resultado: **aprobado** — el año se puede cargar.

Con `W_ANO` los valores quedan algo por debajo (Montevideo, −0,8 %). El INE calcula el año como promedio de trimestres y cada trimestre con su propio peso, así que los dos estimadores no son idénticos aunque las variables sí lo sean.

## Concepto de ingreso (AC-I30)

Solo se calculan años desde 2025 y bases que traen `YDA` y `YDA_SVL`. No se comprobó si las bases anteriores traen el YDA recalculado: el script las rechaza igual, para que no se mezclen conceptos.

## Muestra y precisión por departamento

Hogares y personas de la muestra (sin ponderar), efecto de diseño de Kish por la variación de los pesos (`n·Σw² / (Σw)²`) y coeficiente de variación del ingreso medio de los hogares con muestreo simple. No se muestran los ingresos por departamento.

| Departamento | Hogares | Personas (`HT19`) | Kish | CV con muestreo simple |
|---:|---:|---:|---:|---:|
| 01 | 9.015 | 21.063 | 1,12 | 1,0 % |
| 02 | 516 | 1.278 | 1,51 | 2,9 % |
| 03 | 2.998 | 7.367 | 1,19 | 1,6 % |
| 04 | 657 | 1.585 | 1,18 | 3,0 % |
| 05 | 849 | 1.845 | 1,29 | 2,2 % |
| 06 | 543 | 1.281 | 1,39 | 2,9 % |
| 07 | 298 | 600 | 1,75 | 3,9 % |
| 08 | 542 | 1.194 | 1,38 | 3,1 % |
| 09 | 511 | 1.117 | 1,50 | 2,8 % |
| 10 | 1.701 | 3.893 | 1,29 | 1,7 % |
| 11 | 868 | 2.140 | 1,32 | 2,4 % |
| 12 | 514 | 1.241 | 1,39 | 3,0 % |
| 13 | 734 | 1.808 | 1,36 | 2,8 % |
| 14 | 743 | 1.590 | 1,26 | 3,0 % |
| 15 | 765 | 2.016 | 1,23 | 2,8 % |
| 16 | 709 | 1.687 | 1,32 | 2,2 % |
| 17 | 544 | 1.318 | 1,20 | 3,3 % |
| 18 | 635 | 1.494 | 1,29 | 3,1 % |
| 19 | 402 | 878 | 1,33 | 3,7 % |

## Efecto de diseño: propuesta (a confirmar en F3.9b)

La base pública no trae la unidad primaria de muestreo. Trae `ESTRED13` (que no está anidado en `dpto`) y `secc` (sección censal), pero no la UPM, así que no se puede calcular la varianza del diseño. En la exploración, con `secc` como conglomerado los efectos de diseño salen inestables (de 0,4 a más de 100), porque hay pocas secciones por departamento (mediana 8): no sirven.

- **Propuesta:** efecto de diseño = Kish por departamento (tabla de arriba, mediana 1,32), con la fuente «calculado con los pesos `W_ANO` de la base anual». Es un piso: no incluye el efecto de los conglomerados.
- **Mejor fuente, si existe:** coeficientes de variación o efectos de diseño publicados por el INE para la ECH 2025 (documentación del catálogo 779). No se pudieron consultar desde el entorno del agente.
- **Sensibilidad:** el CV con muestreo simple más alto es 3,9 %. Para superar un umbral de 15 % (AC-I29) haría falta un efecto de diseño de 15. Con cualquier efecto de diseño razonable (1 a 5), todos los departamentos quedan por debajo.

Generado el 2026-12-06.
