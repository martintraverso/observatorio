# Victimización de la ECH (INE): qué se publica (spike F5.y1, #462)

Relevamiento del 2026-12-23, para decidir el alcance de #425. La pregunta es cuál de tres caminos seguir: cargar los cuadros publicados, calcular con los microdatos, o no cargar nada.

## Resumen
- El INE agregó en julio de 2024 un **capítulo de victimización** a la Encuesta Continua de Hogares (ECH). Publica un informe por semestre y, desde 2025, también uno anual.
- **Todos los cuadros son del total del país.** Los valores son promedios mensuales del semestre o del año. La prevalencia y los eventos por tipo traen el margen de error al 95 %.
- **Montevideo y el Interior** (localidades de 5.000 o más, y menores y rurales) aparecen solo en el informe anual 2025, y no en cuadros: algunas cifras están en el texto y otras en gráficos, que son imágenes. Ese informe trae además un mapa de la percepción de inseguridad por barrio de Montevideo, también como imagen.
- **No hay cifras por departamento** en ningún informe.
- **La base pública de 2025 no trae el capítulo.** La base anual 2025 (`ECH_2025_implantacion.csv`, 516 columnas, la que el mantenedor bajó el 2026-12-23) no tiene ninguna variable `v…`, que es como los informes nombran las preguntas del capítulo («pregunta v1_1», «v.3.1»). Tampoco hay columnas con nombres de victimización. Ninguno de los informes menciona microdatos del capítulo. **La base 2024**, cuyo segundo semestre ya tiene el capítulo, **no se revisó**: no está en esta máquina. Hay que confirmarla con su diccionario de variables en el catálogo del INE antes de descartar la regla 7 para 2024.
- La base 2025 no está en el repositorio ni en `datos/crudo/ech_microdatos/`: el mantenedor la bajó a su máquina el 2026-12-23 (#435) y se leyó desde ahí, solo sus encabezados.

## Publicaciones
Las páginas de cada publicación no tienen archivos para bajar: el informe es un HTML en www5.ine.gub.uy, como los de pobreza, con las tablas en `<table>` y el título en `<caption>`. El sha256 es el de los archivos bajados el 2026-12-23.

| Informe | Publicado | Página | Archivo (HTML) | sha256 |
|---|---|---|---|---|
| Segundo semestre 2024 | 13/02/2025 | [página](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/percepcion-seguridad-victimizacion-segundo-semestre-2024) | `…/HTML/ECH/Vitimizacion/2024/Victimizacion 2sem 2024.html` | `579e1d52…` |
| Primer semestre 2025 | 13/10/2025 | [página](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/percepcion-seguridad-victimizacion-primer-semestre-2025) | `…/2025/Informe-Victimización-S1-2025.html` | `3b59943f…` |
| Año 2025 (y segundo semestre 2025) | 20/03/2026 | [página](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/percepcion-seguridad-victimizacion-ano-2025) | `…/2025/Informe-Victimización-Anual-2025.html` | `8574e72d…` |
| Primer semestre 2026 | 04/12/2026 | [página](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/informe-sobre-percepcion-seguridad-victimizacion-primer-semestre-2026) | `…/2026/Informe_Victimizacion_S1_2026.html` | `591d8309…` |

La carpeta de todos los archivos es `https://www5.ine.gub.uy/documents/DemografíayEESS/HTML/ECH/Vitimizacion/`, con «Vitimizacion» escrito así por el INE. El nombre del archivo cambia de un informe a otro: hay que tomarlo de cada página y nunca armarlo.

El catálogo del INE tiene además la **Encuesta Nacional de Victimización** (ENV, con el Ministerio del Interior, ediciones 2017 y 2025–2026). Es otra encuesta y no se relevó acá.

## Cuadros (los mismos cuatro en cada informe; el anual trae ocho)
| Cuadro | Qué mide | Margen | Ejemplo (año 2025, total país) |
|---|---|---|---|
| Percepción de seguridad al caminar solo por el barrio de noche | % de personas muy seguras, seguras, inseguras y muy inseguras | no | inseguro/a 34,1 · muy inseguro/a 5,9 |
| Eventos de victimización por mes, según tipo | miles de eventos: robos y estafas, a hogares y a personas | sí: entre paréntesis desde 2025; en 2024-S2, en columnas aparte («Margen de error al 95% (hogares)») | robos 40,3 (hogares 23,9 ± 2,9; personas 16,4 ± 2,5) |
| Eventos reportados y denunciados a la policía | % de los eventos | no | reportados 39,7 · denuncias 31,8 |
| Prevalencia mensual de victimización | % de hogares y de personas de 14 años o más con al menos un evento en el mes | sí | hogares 4,0 ± 0,3 · personas 2,8 ± 0,3 |

- **Anual 2025:** suma el Cuadro 2b, de eventos con violencia, y repite los cuatro cuadros por semestre (5 a 8).
- **Republicación:** los informes repiten los semestres anteriores. El de 2025-S1 trae dos columnas (2025-S1 y 2024-S2) y el de 2026-S1, los cuatro semestres desde 2024-S2.

## Lo que encaja con el observatorio
- **Nivel:** solo país (`pais/UY`). El mapa no tiene nada que pintar y las fichas de departamento tampoco. Sirve para la ficha del país y para las descargas.
- **Período:** semestre (`tipo_periodo = semestre`, que ya está en `TIPOS_PERIODO`) y año desde 2025. Un mismo semestre se republica en los informes siguientes: hay que decidir cuál vale, igual que con la pobreza (D-PB.2).
- **Relación con los delitos denunciados del MI** (fuente activa, por seccional): son medidas distintas, y el INE avisa que no se comparan directo. Juntas permiten mostrar cuánto no se denuncia, pero solo para el país.
- **Cálculo con microdatos (regla 7):** hoy no es posible, porque la base pública 2025 no trae el capítulo (2024, sin revisar). Habría que pedirle al INE la base del capítulo y sus pesos (difusion@ine.gub.uy). Aunque la dieran, con una prevalencia del 3–5 % y unos 23.500 hogares por año, Montevideo y quizás Canelones quedarían por debajo del 15 % de CV, pero los departamentos chicos no, como pasó con la indigencia en F6.5a.
