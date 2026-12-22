# Pobreza del INE: informes anuales 2016–2025, líneas y microdatos (F6.1, #431)

Investigación del 2026-12-21. Los archivos se bajaron y se leyeron directamente; las URL salen de las páginas del INE
(`gub.uy/instituto-nacional-estadistica`), no se armaron. Fixtures: `tests/fixtures/ine_pobreza/`, recortados con
`scripts/recortar_fixtures_ine_pobreza.py` (tests: `tests/test_ine_pobreza_fixtures.py`).

## Hallazgo principal: el método 2017 empieza en el informe 2024

- Los informes de **2016 a 2023** publican la pobreza con la **línea de 2006**. Sus cifras son las de la columna «LP 2006» de la
  serie comparada del informe 2024. Por ejemplo, para hogares y personas bajo la LP, 2021 da 7,5 y 10,6, y 2023 da 7,0 y 10,1.
  Esos valores no se cargan (`docs/PLAN_pobreza.md`: «Only the LP 2017 method»).
- El informe **2024** es el primero con la **línea de 2017**. Su Cuadro 1 da 13,4 de hogares y 17,3 de personas bajo la LP.
  Además, los **Cuadros 7 y 8** traen la serie **2015–2024 recalculada con las dos metodologías**: LI y LP, hogares y
  personas, total del país, Montevideo e Interior. Esa serie no tiene márgenes de error ni aperturas.
- El informe **2025** trae solo la línea de 2017, y repite 2024 en su Cuadro 1.

Con lo publicado, la serie LP 2017 puede arrancar en **2015**, con la serie comparada (país, Montevideo e Interior, sin
margen), o en **2024**, con los informes completos (cuadros por región, aperturas y margen). Es la pregunta 1 del PR.

## Inventario

| Año | Página del INE | Archivo | Formato | Publicación | sha256 del archivo | Método | Cuadros | Margen 95 % |
|---|---|---|---|---|---|---|---|---|
| 2016 | [estimacion-pobreza-metodo-del-ingreso-2016](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-2016) | [PDF](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/PDF/ECH/Pobreza/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20M%C3%A9todo%20del%20Ingreso%202016.pdf) | PDF (692 KB) | la página dice 12/03/2016 (no puede ser la del informe) | `9b6ec87420e16a95f6204859211bce3231c03cc8220719f7ccf9e67e9f9fef7e` | 2006 | ≥ 20 (lectura aproximada del PDF) | sin verificar |
| 2017 | [estimacion-pobreza-metodo-del-ingreso-2017](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-2017) | [PDF](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/PDF/ECH/Pobreza/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20M%C3%A9todo%20del%20Ingreso%202017.pdf) | PDF (1,4 MB, 61 páginas) | 30/04/2018 | `ac8afdae7b0a5d4ff3f8f46aff889563be21afdbf147a09dca66d5627bad75fb` | 2006 | ≥ 20 (lectura aproximada del PDF) | sin verificar |
| 2018 | **no aparece** en las páginas del tema Pobreza del INE (se recorrieron las 6) | — | — | — | — | (2006) | — | — |
| 2019 | [estimacion-pobreza-metodo-del-ingreso-2019](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-2019) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20m%C3%A9todo%20del%20ingreso%202019.html) | HTML (2,6 MB), 8 tablas | 20/03/2020 | `3f58ad638a70520cc4ad4dbdb6c0adddb40bd2f0044693452dc731696c4f8eeb` | 2006 | 1–10, sin títulos en la tabla; compara 2018 y 2019 | sí |
| 2020 | [estimacion-pobreza-partir-del-metodo-ingreso-2020](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-partir-del-metodo-ingreso-2020) | [PDF](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/PDF/ECH/Pobreza/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20M%C3%A9todo%20del%20Ingreso%202020.pdf) | PDF (512 KB, 14 páginas) | 25/03/2021 | `11a51e026279da1b8450047b2f25feee5ae31889b96bbe0c5502885b38fd7265` | 2006; ECH telefónica desde abril de 2020 | 1–6 (lectura aproximada del PDF) | sin verificar |
| 2021 | [estimacion-pobreza-metodo-del-ingreso-ano-2021](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2021) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20m%C3%A9todo%20del%20ingreso%202021.html) | HTML (4,7 MB), 14 tablas | 30/03/2022 | `33a14cf79af845d6f559264eff479920d648a1fadf39e741439cfa40f13c0337` | 2006 | 1–10 | Cuadros 9–10; el Cuadro 1, no |
| 2022 | [estimacion-pobreza-metodo-del-ingreso-ano-2022](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2022) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/2022/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20m%C3%A9todo%20del%20ingreso%202022.html) | HTML (4,7 MB), 14 tablas | 27/03/2023 | `2480ba8fdb0025d3ea8570c93d565a363d2eae86580310cf00bbf3380c99ec69` | 2006 | 1–10 | sí |
| 2023 | [estimacion-pobreza-metodo-del-ingreso-ano-2023](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2023) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/2023/Estimaci%C3%B3n%20de%20la%20pobreza%20por%20el%20m%C3%A9todo%20del%20ingreso%20anual%202023.html) | HTML (4,7 MB), 14 tablas | 01/04/2024 | `0831ed86965222db529ba0caeb04a2c8ebc6ac841ef13aa481c72ca75d482a48` | 2006 | 1–10 | sí |
| 2024 | [estimacion-pobreza-metodo-del-ingreso-ano-2024](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2024) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/2024/Estimacion%20de%20la%20pobreza%20por%20el%20metodo%20de%20ingreso%20anual%202024.html) | HTML (4,8 MB), 12 tablas | 09/05/2025 | `70e8ebe333770c3ae18be6bab3c90c889639f724edfc6e1aaf14c1a5b2198141` | **2017**, con la comparación 2006 | 1–12 | sí |
| 2025 | [estimacion-pobreza-metodo-del-ingreso-ano-2025](https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2025) | [HTML](https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/2025/Informe%20pobreza%20Anual-2025.html) | HTML (4,8 MB), 10 tablas | 20/04/2026 | `ffeda08d045057e52073caf344461047164a522d1e11e91376234bcce9b69629` | **2017** | 1–10 | sí |

Los PDF se leyeron descomprimiendo su texto, sin un lector de PDF: el número
de cuadros es aproximado, y no se relevaron sus regiones porque usan el método 2006 y no se cargan. Las «tablas» de
los HTML son las de primer nivel fuera de `<script>`: los de 2024 y 2025 traen además copias dentro de scripts. Los HTML pesan ~4,7 MB porque traen los gráficos, los mapas y las fuentes
tipográficas embebidos; las tablas ocupan ~30 KB. Los informes semestrales («Primer semestre…») están fuera de alcance.

## Cuadros de los informes con el método 2017

| Contenido | 2024 | 2025 |
|---|---|---|
| Resumen del país (hogares y personas, LI y LP), con margen | Cuadro 1 (2024, «Estimación \| Margen») | Cuadro 1 (2024 y 2025, margen entre paréntesis: `16,6 (0,7)`) |
| Por región: Montevideo, Interior, localidades de 5.000 o más, menores y rurales | Cuadro 2 (hogares, LI y LP) y Cuadro 4 (personas, LI y LP) | Cuadro 2 (LP, personas y hogares) y Cuadro 6 (LI, personas y hogares) |
| Hogares según sexo del referente, país, Montevideo e Interior | Cuadro 3 | Cuadro 5 |
| Personas por grupo de edad, con margen | Cuadro 5 | Cuadro 3 |
| Personas por ascendencia étnico-racial, con margen | Cuadro 6 | Cuadro 4 |
| Serie comparada 2006/2017, 2015–2024 | Cuadros 7 (LI) y 8 (LP) | — |
| Línea del hogar por tamaño y tenencia, enero | Cuadro 9 | Cuadro 7 |
| Líneas per cápita por mes y tenencia | Cuadro 10 | Cuadro 8 |
| Hogares y personas por región, con margen | Cuadros 11 y 12 | **Cuadros 9 y 10** |
| Mapa 1 (hogares por departamento) y Mapa 2 (municipios de Montevideo), imágenes por clases | sí | sí |

**Cambios entre 2024 y 2025**, que el lector tiene que manejar buscando los cuadros por título y no por número:
- Cambian los números: el cuadro de margen por región es el 11–12 en 2024 y el 9–10 en 2025, y lo mismo pasa con las
  aperturas.
- Las tablas por región se agrupan distinto. En 2024 hay una tabla para hogares y otra para personas, cada una con LI y
  LP. En 2025 hay una tabla para la LP y otra para la LI, cada una con personas y hogares.
- Cambia el encabezado de región: «Tot país», «Tot interior» en 2024 y «Total país», «Interior / Total» en 2025.
- El margen va en una columna «Margen de error al 95%» en 2024 y entre paréntesis en el Cuadro 1 de 2025.
- Hay una inconsistencia en 2024: el margen de personas bajo la LP del país es 0,9 en el Cuadro 1 y 1,0 en el
  Cuadro 12. El informe 2025 repite 0,9.

## Líneas: `CBA_LP_LI M2017.xls`

- Página: https://www.gub.uy/instituto-nacional-estadistica/datos-y-estadisticas/estadisticas/pobreza
- Archivo: https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/SERIES%20Y%20OTROS/ECH/Series%20hist%C3%B3ricas/Pobreza/CBA_LP_LI%20M2017.xls
- Bajado el 2026-12-21. Pesa 64.512 bytes, sha256 `7e62f0ae8b20251b8898611436bac5380b24481794227ea6bfe411b9c7c47fd9`.
  El servidor da `Last-Modified` 2026-12-02.
- Tiene una hoja, `CBA_CBNA_CBT`, titulada «Líneas de pobreza e indigencia per cápita - Metodología 2017. En pesos
  uruguayos».
  - Va por mes, de **enero 2016 a noviembre 2026** (131 meses). La fecha es una celda de fecha de Excel.
  - Montevideo e Interior tienen cinco columnas cada uno:
    - CBA: la línea de indigencia;
    - CBNA de inquilinos y de no inquilinos;
    - CBT de inquilinos y de no inquilinos: la línea de pobreza de un hogar unipersonal.
  - Los valores no están redondeados (por ejemplo, 3135,517102948).
  - Notas: desde noviembre 2022 se construyen con el IPC base octubre 2022.
- **La línea de pobreza depende de la tenencia** (inquilino o no). El plan habla de «las líneas per cápita de Montevideo
  e Interior»: hay que elegir cuáles se muestran (pregunta 3).
- **Las líneas del informe van un mes corridas respecto del XLS.** El mes *m* del Cuadro 8 del informe es el mes *m − 1*
  del XLS. Por ejemplo, la CBA de Montevideo de enero de 2025 en el informe es 6.309, la de diciembre de 2024 en el XLS.
  La de febrero de 2025 en el informe es 6.356, la de enero de 2025 en el XLS. Pasa igual en 2024. Probablemente el
  informe pone el mes de la entrevista, en el que se declara el ingreso del mes anterior. No se sabe cuál de las dos
  fechas usar (pregunta 4). Lo fija `test_lineas_del_informe_2025_van_un_mes_despues_que_el_xls`.
- **El informe no siempre coincide con el XLS.**
  - En el Cuadro 10 de 2024, la CBNA de inquilinos del Interior difiere del XLS en unos 9 pesos los 12 meses (13.118
    contra 13.109). Ahí el informe no cumple CBA + CBNA = CBT, y el XLS sí.
  - En 2025, el Cuadro 7 (hogar de 1 persona, Montevideo, inquilinos: 23.446) no coincide con enero del Cuadro 8
    (23.703); la columna de no inquilinos sí coincide.
  - Si el informe se usa como control de las líneas, tiene que tolerar esto.

## Microdatos

No se pudo reproducir país, Montevideo e Interior 2025 contra los Cuadros 9 y 10 (paso 4 del plan y AC-PB19): **los
microdatos no están en esta máquina**. no existe `datos/crudo/ech_microdatos/` y no hay ningún `ECH_2025_implantacion.csv`
en el disco. Se bajan a mano del catálogo del INE (https://www4.ine.gub.uy/anda/index.php/catalog/779, con sesión; ver
`docs/investigacion/ech_microdatos.md`). Queda pendiente hasta que el mantenedor los vuelva a poner en
`datos/crudo/ech_microdatos/`. También queda pendiente identificar en los microdatos las variables de pobreza (línea del
hogar, concepto de ingreso, un indicador tipo `pobre`).

Los valores contra los que comparar, del Cuadro 9 (hogares) y el Cuadro 10 (personas) de 2025, son:
- total del país: 13,2 ± 0,5 y 16,6 ± 0,7;
- Montevideo: 14,1 ± 0,9 y 18,7 ± 1,3;
- Interior: 12,5 ± 0,7 y 15,3 ± 0,9.

Los fija `test_2025_cuadros_9_y_10_con_margen`.

## Qué haría falta para leer cada formato

- **HTML 2024 y 2025 (método 2017):** se leen con la biblioteca estándar (`html.parser`). El `pandas.read_html` del
  proyecto necesita `lxml`, que no está instalado. Los cuadros se buscan por el título que los precede. AC-PB5 se va a
  tener que ampliar con los encabezados de los fixtures: «Tot país», «Tot interior», «Total interior», «Loc. 5000 hab.
  o más» y «Loc. menos de 5000 hab. y rural».
- **Serie comparada 2015–2024 (Cuadros 7 y 8 de 2024):** el mismo lector. Son filas de años agrupadas por región, con
  una fila de título («Total país», «Montevideo», «Interior»). Se toma solo la columna 2017.
- **HTML 2019–2023 y PDF 2016, 2017 y 2020:** usan el método 2006 y no se cargan. Si alguna vez hicieran falta, los PDF
  necesitarían un lector de PDF, una dependencia nueva.
- **XLS de las líneas:** `xlrd`, que ya está en `requirements.txt`.
