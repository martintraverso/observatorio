# Anuarios del MEC 2015–2019 frente a los de 2020+ (F4.9a, #426)

Spike para decidir #176: ¿vale la pena cargar los anuarios 2015–2019? Leído el 2026-12-21. No cambia datos, pipeline ni
CI. Las tablas de abajo las escribe `scripts/mec_anuario_2015_2019_spike.py`, que baja cada `.rar` desde su página,
lo extrae y lee los cuadros con la misma función que el inventario de 2020+ (`scripts/inventario_mec.py`, que usa la
estructura del parser). Los cuadros de la ola 1 se comparan con el mapeo de 2020 de `fuentes/mec_anuario_educacion.yml`.

## Lo que se encontró

**Descarga y extracción**
- Cada año tiene su página (`…/datos/anuario-estadistico-educacion-<año>`) con un solo enlace «Descargar» a un `.rar`.
  Los cinco responden HTTP 200. La carpeta de subida (`files/2019-12/`, `files/2020-01/`, `files/2021-08/`) y el
  nombre cambian, así que la URL hay que tomarla de la página, como en 2020+. 2018 y 2019 son «Actualización agosto
  2021».
- 2015 es RAR 5 y 2016–2019 son RAR 4. `bsdtar -xf` (bsdtar 3.5.3, libarchive 3.7.4, macOS) extrae los cinco sin
  errores. No hizo falta `unrar` ni `7z`.
- Cada `.rar` trae un solo `.xlsm` (un xlsx con macros). `pipeline/comun/xlsx.py` lo lee igual que un `.xlsx`, sin
  cambios.

**Estructura**
- Mismo esquema que 2020+: una hoja por cuadro con código `II-n.n.n`, separadores por nivel y «PRESENTACION».
  2018 y 2019 traen también la hoja «MATRÍCULA DEL SISTEMA 2002-<año>».
- La matrícula del país 2015–2019 **ya está cargada**: sale de la serie nacional 2002–2024 del anuario 2024 (F4.3).
- «RESTO DEL PAÍS» está en casi todos los cuadros por departamento, como en 2020+. «Interior» no aparece como fila.

**Diferencias que impiden cargar con el mapeo de 2020 tal cual**
1. **El sexo cambia de rótulo, y «M» cambia de significado.**
   - 2015–2016 usan «M/F»: «M» es masculino.
   - 2017+ usan «V/M» o «VARÓN/MUJER»: «M» es mujer.
   - Un mapeo por rótulo que no mire el año invierte los sexos. Por eso el script resuelve «M» cuadro por cuadro.
2. **El año del título.**
   - 2015–2016 dicen «… . AÑO 2015.»; 2017+ dicen «(Todo el país, 2019)».
   - El parser saca `anio_titulo` del paréntesis, y no lo encuentra en 96 de 99 cuadros de 2015 ni en 96 de
     100 de 2016. La regla D4
     (`datos_de_otro_anio`) depende de ese año.
3. **Los consejos de ANEP.**
   - Hasta 2019 son CEIP, CES y CETP; desde 2020, DGEIP, DGES y DGETP (Ley 19.889).
   - Cambian los títulos y algunas rutas, por ejemplo «CEIP- PÚBLICOS». El significado es el mismo.
4. **Mismo código, otro cuadro.**
   - En terciaria (II-7.2.x) y no formal (II-8.x) la numeración se corrió.
   - Ejemplos: el II-7.2.3 de 2019 es «programas de grado de institutos universitarios» y el de 2020 es otro;
     el II-3.2.8 de 2019 es «por tipo de curso según sectores», no «por forma de administración».
   - El código solo no alcanza para identificar el cuadro. Hay que comparar también el título (umbral `PARECIDO`
     del script).
5. **Columnas que se agregan, se quitan o se reagrupan.** Por ejemplo, nuevos tipos de jardín en II-1.1.1 y
   II-1.2.2, o un nivel «Educación Inicial/INICIAL» de más en II-1.2.1 de 2017.
6. Seis códigos están solo en 2015–2019 (II-7.2.9–11 y II-8.1.8–10). Ninguno es de la ola 1.

**Cuánto se parece.** De las 970 columnas del mapeo de 2020 de la ola 1 (solo cuadros que ya están en 2020), las que
se encuentran cada año con las equivalencias de sexo y de consejo:

| 2015 | 2016 | 2017 | 2018 | 2019 |
|---:|---:|---:|---:|---:|
| 64 % | 75 % | 86 % | 88 % | 97 % |

Detalle por cuadro y año en «Cuadros de la ola 1 frente a 2020». Los cuadros de 2019 que faltan son los 11 que
empiezan en 2021 o después.

## Opciones para el mantenedor (#176)

**A. Cortar en 2020.**
- No se carga nada más. La matrícula del país ya llega a 2002.
- Costo cero.
- Las fichas y los mapas por departamento siguen empezando en 2020.

**B. Cargar solo algunos cuadros, 2017–2019 (recomendada).**
- Se cargan los cuadros de la ola 1 que coinciden o que solo cambian de rótulo:
  - por año: 54 en 2017, 55 en 2018 y 69 en 2019;
  - en los tres años: 51 (de II-1.2.3 a II-6.3.3), de inicial, primaria, media, terciaria no universitaria y
    formación en educación.
- Se usa una tabla de equivalencias por año (sexo, consejos) en el registro.
- Para esos cuadros, la serie por departamento empieza en 2017 en vez de 2020.
- 2015–2016 quedan afuera: «M» con otro significado, el año del título con otro formato y menos columnas en común
  (64 % y 75 %, frente a 86–97 % en 2017–2019).

**C. Cargar todo, 2015–2019.**
- Mapeo por año de cada cuadro: unas 1.100 columnas × 5 años, revisando a mano lo que «cambia».
- Hay que adaptar el parser:
  - el año del título de 2015–2016;
  - el sexo por año;
  - la identificación del cuadro por título y no solo por código.
- Es el trabajo más grande y el que más riesgo tiene de mezclar conceptos (AC-E13).

**Herramienta de extracción para B o C**
- Hay que extraer el `.rar` en el pipeline. `bsdtar` (libarchive) abre RAR 4 y RAR 5.
- En el runner Ubuntu de GitHub viene en el paquete `libarchive-tools`. No verifiqué si ya está instalado, porque el
  spike no toca el CI. Si no está, son un `apt-get install` en `datos.yml` y la aprobación del mantenedor para cambiar
  el workflow.
- Alternativa sin el workflow: la biblioteca Python `libarchive-c`, que necesita la libarchive del sistema.
- El `captura_id` sería el del `.rar` (archivo + sha256), con el nombre del `.xlsm` como miembro.

<!-- Desde acá lo escribe scripts/mec_anuario_2015_2019_spike.py: no editar a mano. -->

Generado el 2026-12-21. Solo para decidir #176: no hay parser, registro ni fixtures. Los cuadros se leen con la misma función que el inventario de 2020+ (`scripts/inventario_mec.py`), y la ola 1 se compara con el mapeo de 2020 de `fuentes/mec_anuario_educacion.yml`.

## Archivos

| Año | Página | Descarga (etiqueta del MEC) | HTTP | Bytes | sha256 | Formato | Extracción | Contenido |
|---|---|---|---|---:|---|---|---|---|
| 2015 | [página](https://www.gub.uy/ministerio-educacion-cultura/datos-y-estadisticas/datos/anuario-estadistico-educacion-2015) | [Descargar: Anuario 2015 (.rar 3.99 MB)](https://www.gub.uy/ministerio-educacion-cultura/sites/ministerio-educacion-cultura/files/2019-12/Anuario%202015.rar) | 200 | 4,188,142 | `5bbac88cd7bc98e6d36a1d53ff15a47de950e1da95e7f36040a802e32235f100` | RAR 5 | `bsdtar -xf`: ok | `anuario-2015.xlsm` (7,042,213 bytes) |
| 2016 | [página](https://www.gub.uy/ministerio-educacion-cultura/datos-y-estadisticas/datos/anuario-estadistico-educacion-2016) | [Descargar: Anuario Estadístico de Educación 2016 (.rar 4.16 MB)](https://www.gub.uy/ministerio-educacion-cultura/sites/ministerio-educacion-cultura/files/2020-01/Anuario%202016.rar) | 200 | 4,356,923 | `16e6b7108779d2cd6cf792bab0bc18b9e32ad15a0912ff519f4924ae16b8ed74` | RAR 4 | `bsdtar -xf`: ok | `anuario-2016.xlsm` (7,168,494 bytes) |
| 2017 | [página](https://www.gub.uy/ministerio-educacion-cultura/datos-y-estadisticas/datos/anuario-estadistico-educacion-2017) | [Descargar: Anuario Estadístico de Educación 2017 (.rar 2.36 MB)](https://www.gub.uy/ministerio-educacion-cultura/sites/ministerio-educacion-cultura/files/2020-01/Anuario%202017.rar) | 200 | 2,472,779 | `cc89eb2d115dba28f568c1abd465ab7586b0b471aa7c56eb128252d0628495b4` | RAR 4 | `bsdtar -xf`: ok | `anuario-2017.xlsm` (5,248,276 bytes) |
| 2018 | [página](https://www.gub.uy/ministerio-educacion-cultura/datos-y-estadisticas/datos/anuario-estadistico-educacion-2018) | [Descargar: Anuario Estadístico de Educación 2018 - Actualización agosto 2021 (.rar 2.44 MB)](https://www.gub.uy/ministerio-educacion-cultura/sites/ministerio-educacion-cultura/files/2021-08/Anuario%20Estad%C3%ADstico%20de%20Educaci%C3%B3n%202018_0.rar) | 200 | 2,554,698 | `229c0033fbe66f7b9fede43fa28f9fd48db3a7cacb68f3f0c3a18d46cf0cd3c8` | RAR 4 | `bsdtar -xf`: ok | `Anuario Estadístico de Educación 2018.xlsm` (5,922,471 bytes) |
| 2019 | [página](https://www.gub.uy/ministerio-educacion-cultura/datos-y-estadisticas/datos/anuario-estadistico-educacion-2019) | [Descargar: Anuario Estadístico de Educación 2019 (Actualización agosto 2021) (.rar 3.77 MB)](https://www.gub.uy/ministerio-educacion-cultura/sites/ministerio-educacion-cultura/files/2021-08/Anuario%20Estad%C3%ADstico%20de%20Educaci%C3%B3n%202019.rar) | 200 | 3,952,681 | `0870d16ef4cebc8788335f683f81a141981bc6b99ffe0aa90c451bd2543e0014` | RAR 4 | `bsdtar -xf`: ok | `Anuario Estadístico de Educación 2019.xlsm` (6,325,909 bytes) |

Cuadros cuyo título no trae el año entre paréntesis («(…, 2019)», que lee el parser como `anio_titulo`): 2015: 96 de 99, 2016: 96 de 100, 2017: 5 de 99, 2018: 4 de 101, 2019: 2 de 99.

Hojas por año: 2015: 115 (99 cuadros con código), 2016: 116 (100 cuadros con código), 2017: 115 (99 cuadros con código), 2018: 118 (101 cuadros con código), 2019: 113 (99 cuadros con código).

## Códigos × años (2015–2024)

«✓» está ese año; «∅» la hoja está pero sin datos numéricos; «·» no está. 2020–2024 salen del registro.

| Código | Ola | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| II-1.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.1.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.5 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.2.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.3.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.3.4 | 1 | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-1.3.5 | 1 | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.1.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.1.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.1.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.5 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.8 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.9 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.10 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.11 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.12 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.13 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.14 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.15 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.16 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.17 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.2.18 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-2.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.1.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.5 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.8 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.2.9 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-3.2.10 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-3.2.11 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-3.2.12 | 1 | · | · | · | · | · | · | · | · | · | ✓ |
| II-3.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-3.4.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.5 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.8 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.9 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.10 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.11 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.2.12 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-4.2.13 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-4.2.14 | 1 | · | · | · | · | · | · | ✓ | ✓ | ✓ | ✓ |
| II-4.2.15 | 1 | · | · | · | · | · | · | · | · | · | ✓ |
| II-4.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-4.4.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-5.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-5.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-5.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-5.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-5.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.2.3 | 1 | · | · | · | · | · | · | · | · | ✓ | ✓ |
| II-6.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.3.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-6.3.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.1.2 | 1 | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.1 | 1 | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.5 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.8 | 2 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-7.2.9 | — | ✓ | ✓ | · | · | · | · | · | · | · | · |
| II-7.2.10 | — | ✓ | ✓ | · | · | · | · | · | · | · | · |
| II-7.2.11 | — | ✓ | ✓ | · | · | · | · | · | · | · | · |
| II-7.3.1 | 1 | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.3 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.4 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.5 | 1 | · | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.6 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.7 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.1.8 | — | ∅ | ∅ | ✓ | ✓ | · | · | · | · | · | · |
| II-8.1.9 | — | ✓ | ✓ | ✓ | ✓ | · | · | · | · | · | · |
| II-8.1.10 | — | ✓ | ✓ | ✓ | ✓ | · | · | · | · | · | · |
| II-8.2.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.3.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.4.1 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.4.2 | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| II-8.4.3 | 1 | · | ✓ | · | · | · | · | · | · | ✓ | ✓ |
| II-8.4.4 | 1 | · | · | · | · | · | · | · | · | · | ✓ |

Cuadros por año: 2015: 99, 2016: 100, 2017: 99, 2018: 101, 2019: 99. Códigos de 2015–2019 que no están en 2020+: II-7.2.9, II-7.2.10, II-7.2.11, II-8.1.8, II-8.1.9, II-8.1.10.

## Cuadros de la ola 1 frente a 2020

«coincide»: mismas rutas de encabezado (en el mismo orden) y mismo tipo que el mapeo de 2020 del registro.

«rótulos»: las mismas columnas, con otro nombre para el sexo o para el consejo de ANEP (ver `SEXO` y `CONSEJOS` en el script); se mapean con una tabla de equivalencias. «agrega»: están todas las columnas de 2020 (con esas equivalencias) y además otras. «cambia»: otro título (menos del 80 % de las palabras en común: mismo código, otro cuadro), falta alguna columna de 2020, o cambió el tipo (A/B/C; la clasificación es automática, por los rótulos de fila). Las primeras diferencias van en la celda.

| Código | 2015 | 2016 | 2017 | 2018 | 2019 |
|---|---|---|---|---|---|
| II-1.1.1 | cambia: 1 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Jardines de Tiempo Completo y Común»); 2 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/JICI») | cambia: 1 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Jardines de Tiempo Completo y Común»); 2 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/JICI») | cambia: 1 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Jardines de Tiempo Completo y Común»); 2 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/JICI») | agrega: 1 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/JICI») | agrega: 1 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/JICI») |
| II-1.1.2 | cambia: 2 rutas de 2020 no están (p. ej. «Centro de Primera Infancia (Supervisados por MEC)»); 3 rutas nuevas (p. ej. «CAIF») | cambia: 2 rutas de 2020 no están (p. ej. «Centro de Primera Infancia (Supervisados por MEC)»); 3 rutas nuevas (p. ej. «CAIF») | cambia: 2 rutas de 2020 no están (p. ej. «Centro de Primera Infancia (Supervisados por MEC)»); 3 rutas nuevas (p. ej. «CAIF») | coincide | coincide |
| II-1.2.1 | cambia: 35 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/SEXO/VARÓN»); 14 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/SEXO/M») | cambia: 20 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/SEXO/VARÓN»); 22 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/SEXO/M») | cambia: 2 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Educación Inicial/JARDÍN DE JORNADA COMÚN Y COMPLETA/SEXO/V»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Educación Inicial/INICIAL/SEXO/V») | agrega: 2 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Educación Inicial/JARDÍN DE CICLO INICIAL/SEXO/V») | agrega: 2 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/Educación Inicial/JARDÍN DE CICLO INICIAL/SEXO/V») |
| II-1.2.2 | cambia: 73 rutas de 2020 no están (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/JARDÍN DE JORNADA COMÚN Y COMPLETA/AÑOS/<= 2»); 19 rutas nuevas (p. ej. «PÚBLICA/Inicial en Escuelas*/AÑOS/3») | cambia: 4 rutas de 2020 no están (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/JARDÍN DE JORNADA COMÚN Y COMPLETA/AÑOS/<= 2»); 8 rutas nuevas (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/INICIAL/AÑOS/<= 2») | cambia: 4 rutas de 2020 no están (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/JARDÍN DE JORNADA COMÚN Y COMPLETA/AÑOS/<= 2»); 8 rutas nuevas (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/INICIAL/AÑOS/<= 2») | agrega: 4 rutas nuevas (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/JARDÍN DE CICLO INICIAL/AÑOS/<= 2») | agrega: 4 rutas nuevas (p. ej. «PÚBLICA/EDUCACIÓN DE INICIAL/JARDÍN DE CICLO INICIAL/AÑOS/<= 2») |
| II-1.2.3 | coincide | coincide | coincide | coincide | coincide |
| II-1.2.4 | cambia: 5 rutas de 2020 no están (p. ej. «TOTAL/SEXO/VARÓN»); 5 rutas nuevas (p. ej. «TOTAL/SEXO/M») | rótulos: 4 rutas de 2020 no están (p. ej. «TOTAL/SEXO/VARÓN»); 4 rutas nuevas (p. ej. «TOTAL/SEXO/M») | coincide | coincide | coincide |
| II-1.2.5 | cambia: 15 rutas de 2020 no están (p. ej. «TOTAL»); 6 rutas nuevas (p. ej. «columna 2») | cambia: 15 rutas de 2020 no están (p. ej. «TOTAL»); 7 rutas nuevas (p. ej. «columna 2») | rótulos: 4 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/DGEIP- PÚBLICOS/SEXO/V»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/CEIP- PÚBLICOS/SEXO/V») | rótulos: 4 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/DGEIP- PÚBLICOS/SEXO/V»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/CEIP- PÚBLICOS/SEXO/V») | rótulos: 4 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/DGEIP- PÚBLICOS/SEXO/V»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/CEIP- PÚBLICOS/SEXO/V») |
| II-1.2.6 | cambia: 4 rutas de 2020 no están (p. ej. «NIVEL/Educación Inicial/ÁREA DEMOGRÁFICA/RURAL»); 2 rutas nuevas (p. ej. «ÁREA DEMOGRÁFICA/URBANA») | coincide | coincide | coincide | coincide |
| II-1.2.7 | cambia: 1 rutas de 2020 no están (p. ej. «E D A D/Mayor de 6 años») | cambia: 1 rutas de 2020 no están (p. ej. «E D A D/Mayor de 6 años») | cambia: 1 rutas de 2020 no están (p. ej. «E D A D/Mayor de 6 años») | cambia: 1 rutas de 2020 no están (p. ej. «E D A D/Mayor de 6 años») | cambia: 1 rutas de 2020 no están (p. ej. «E D A D/Mayor de 6 años») |
| II-1.3.1 | coincide | coincide | coincide | coincide | coincide |
| II-1.3.2 | coincide | coincide | coincide | coincide | coincide |
| II-1.3.3 | cambia: 2 rutas de 2020 no están (p. ej. «FUNCIÓN/Profesores especiales»); 2 rutas nuevas (p. ej. «Profesores especiales») | cambia: 2 rutas de 2020 no están (p. ej. «FUNCIÓN/Profesores especiales»); 2 rutas nuevas (p. ej. «Profesores especiales») | cambia: 2 rutas de 2020 no están (p. ej. «FUNCIÓN/Profesores especiales»); 2 rutas nuevas (p. ej. «Profesores especiales») | coincide | coincide |
| II-1.3.4 | falta | falta | falta | coincide | coincide |
| II-1.3.5 | falta | falta | falta | cambia: otro título: «PERSONAL DE DOCENIA DIRECTA EN EDUCACIÓN EN LA PRIMERA INFANCIA PRIVADA SUPERVISADA POR EL» | cambia: otro título: «PERSONAL DE DOCENIA DIRECTA EN EDUCACIÓN EN LA PRIMERA INFANCIA PRIVADA SUPERVISADA POR EL» |
| II-2.1.1 | coincide | coincide | coincide | coincide | coincide |
| II-2.1.2 | cambia: 9 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/Aprender H. de Práctica»); 3 rutas nuevas (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/De Práctica») | cambia: 9 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/Aprender H. de Práctica»); 3 rutas nuevas (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/De Práctica») | cambia: 1 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/RURAL/CATEGORÍA/Tiempo Extendido») | cambia: 1 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/RURAL/CATEGORÍA/Tiempo Extendido») | coincide |
| II-2.1.3 | coincide | coincide | coincide | coincide | coincide |
| II-2.1.4 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.1 | rótulos: 4 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/VARÓN»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/M») | rótulos: 4 rutas de 2020 no están (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/VARÓN»); 4 rutas nuevas (p. ej. «FORMA DE ADMINISTRACIÓN/TOTAL/M») | coincide | coincide | coincide |
| II-2.2.2 | rótulos: 5 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 5 rutas nuevas (p. ej. «TOTAL SEXO/M») | rótulos: 5 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 5 rutas nuevas (p. ej. «TOTAL SEXO/M») | coincide | coincide | coincide |
| II-2.2.3 | cambia: 7 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/Aprender H. de Práctica»); 2 rutas nuevas (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/De Práctica») | cambia: 4 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/Aprender H. de Práctica»); 3 rutas nuevas (p. ej. «ÁREA DEMOGRÁFICA/URBANA/CATEGORÍA/De Práctica») | cambia: 1 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/RURAL/CATEGORÍA/Tiempo Extendido») | cambia: 1 rutas de 2020 no están (p. ej. «ÁREA DEMOGRÁFICA/RURAL/CATEGORÍA/Tiempo Extendido») | coincide |
| II-2.2.4 | cambia: 4 rutas de 2020 no están (p. ej. «DISCAPACIDAD/Motriz») | coincide | agrega: 1 rutas nuevas (p. ej. «DISCAPACIDAD/Común») | agrega: 1 rutas nuevas (p. ej. «DISCAPACIDAD/Común») | coincide |
| II-2.2.5 | cambia: 24 rutas de 2020 no están (p. ej. «TOTAL MUJERES»); 22 rutas nuevas (p. ej. «TOTAL MASCULINO») | rótulos: 23 rutas de 2020 no están (p. ej. «TOTAL MUJERES»); 23 rutas nuevas (p. ej. «TOTAL FEMENINO») | coincide | coincide | coincide |
| II-2.2.6 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.7 (frente a 2023) | cambia: 35 rutas de 2023 no están (p. ej. «TOTAL VARONES»); 23 rutas nuevas (p. ej. «TOTAL MASCULINO») | cambia: 35 rutas de 2023 no están (p. ej. «TOTAL VARONES»); 23 rutas nuevas (p. ej. «TOTAL MASCULINO») | cambia: 14 rutas de 2023 no están (p. ej. «EDAD/Menos de 2 años/SEXO/V»); 2 rutas nuevas (p. ej. «EDAD/Menos de 3 años/SEXO/V») | cambia: 14 rutas de 2023 no están (p. ej. «EDAD/Menos de 2 años/SEXO/V»); 2 rutas nuevas (p. ej. «EDAD/Menos de 3 años/SEXO/V») | cambia: 14 rutas de 2023 no están (p. ej. «EDAD/Menos de 2 años/SEXO/V»); 2 rutas nuevas (p. ej. «EDAD/Menos de 3 años/SEXO/V») |
| II-2.2.8 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.9 | rótulos: 8 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 8 rutas nuevas (p. ej. «TOTAL SEXO/M») | rótulos: 8 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 8 rutas nuevas (p. ej. «TOTAL SEXO/M») | coincide | coincide | coincide |
| II-2.2.10 | rótulos: 8 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 8 rutas nuevas (p. ej. «TOTAL SEXO/M») | rótulos: 8 rutas de 2020 no están (p. ej. «TOTAL SEXO/VARÓN»); 8 rutas nuevas (p. ej. «TOTAL SEXO/M») | coincide | coincide | coincide |
| II-2.2.11 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.12 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.13 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.14 | rótulos: 4 rutas de 2020 no están (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/Varón»); 4 rutas nuevas (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/M») | rótulos: 4 rutas de 2020 no están (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/Varón»); 4 rutas nuevas (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/M») | coincide | coincide | coincide |
| II-2.2.15 | rótulos: 2 rutas de 2020 no están (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/V»); 2 rutas nuevas (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/F») | rótulos: 2 rutas de 2020 no están (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/V»); 2 rutas nuevas (p. ej. «RENDIMIENTO ESCOLAR/PROMOVIDOS/SEXO/F») | coincide | coincide | coincide |
| II-2.2.16 | coincide | coincide | coincide | coincide | coincide |
| II-2.2.17 | agrega: 6 rutas de 2020 no están (p. ej. «PÚBLICA/Total»); 5 rutas nuevas (p. ej. «PÚBLICA/TOTAL») | agrega: 6 rutas de 2020 no están (p. ej. «PÚBLICA/Total»); 5 rutas nuevas (p. ej. «PÚBLICA/TOTAL») | coincide | coincide | coincide |
| II-2.2.18 | coincide | coincide | coincide | coincide | coincide |
| II-2.3.1 | cambia: 3 rutas de 2020 no están (p. ej. «TIPO DE EDUCACIÓN/TOTAL»); 8 rutas nuevas (p. ej. «TIPO DE DESEMPEÑO DOCENTE/TOTAL») | cambia: 3 rutas de 2020 no están (p. ej. «TIPO DE EDUCACIÓN/TOTAL»); 8 rutas nuevas (p. ej. «TIPO DE DESEMPEÑO DOCENTE/TOTAL») | cambia: 3 rutas de 2020 no están (p. ej. «TIPO DE EDUCACIÓN/TOTAL»); 8 rutas nuevas (p. ej. «TIPO DE DESEMPEÑO DOCENTE/TOTAL») | cambia: 3 rutas de 2020 no están (p. ej. «TIPO DE EDUCACIÓN/TOTAL»); 8 rutas nuevas (p. ej. «TIPO DE DESEMPEÑO DOCENTE/TOTAL») | coincide |
| II-2.3.2 | coincide | coincide | coincide | coincide | coincide |
| II-3.1.1 | cambia: 10 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico»); 10 rutas nuevas (p. ej. «MODALIDAD/CES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico») | rótulos: 10 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico»); 10 rutas nuevas (p. ej. «MODALIDAD/CES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico») | rótulos: 10 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico»); 10 rutas nuevas (p. ej. «MODALIDAD/CES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico») | rótulos: 10 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico»); 10 rutas nuevas (p. ej. «MODALIDAD/CES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico») | rótulos: 10 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico»); 10 rutas nuevas (p. ej. «MODALIDAD/CES/FORMA DE ADMINISTRACIÓN/LICEOS PÚBLICOS/Diurnos Oficiales/Ciclo Básico») |
| II-3.1.2 | rótulos: 4 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/LICEOS PÚBLICOS»); 4 rutas nuevas (p. ej. «MODALIDAD/CES/LICEOS PÚBLICOS») | rótulos: 4 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/LICEOS PÚBLICOS»); 4 rutas nuevas (p. ej. «MODALIDAD/CES/LICEOS PÚBLICOS») | rótulos: 4 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/LICEOS PÚBLICOS»); 4 rutas nuevas (p. ej. «MODALIDAD/CES/LICEOS PÚBLICOS») | rótulos: 4 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/LICEOS PÚBLICOS»); 4 rutas nuevas (p. ej. «MODALIDAD/CES/LICEOS PÚBLICOS») | rótulos: 4 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/LICEOS PÚBLICOS»); 4 rutas nuevas (p. ej. «MODALIDAD/CES/LICEOS PÚBLICOS») |
| II-3.2.1 | coincide | coincide | coincide | coincide | coincide |
| II-3.2.2 | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA POR TIPO DE CURSO SE»; 10 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA/Sexo/V»); 8 rutas nuevas (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/Articulación Ed.Media Básica/Sexo/M») | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA POR TIPO DE CURSO SE»; 10 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA/Sexo/V»); 12 rutas nuevas (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/Articulación Ed.Media Básica/Sexo/M») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA POR TIPO DE CURS»; 10 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA/Sexo/V»); 12 rutas nuevas (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/Vinculación INTERCICLOS/Sexo/V») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA POR TIPO DE CURS»; 10 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA/Sexo/V»); 12 rutas nuevas (p. ej. «EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA/Vinculación INTERCICLOS/Sexo/V») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA TECNOLÓGICA POR TIPO DE CURS» |
| II-3.2.3 | cambia: 5 rutas de 2020 no están (p. ej. «TOTAL»); 5 rutas nuevas (p. ej. «TOTAL/T») | cambia: 5 rutas de 2020 no están (p. ej. «TOTAL»); 5 rutas nuevas (p. ej. «TOTAL/T») | coincide | coincide | coincide |
| II-3.2.4 | coincide | coincide | coincide | coincide | coincide |
| II-3.2.5 | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/PRIMERO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/PRIMERO/SEXO/Mujeres») | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/PRIMERO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/PRIMERO/SEXO/Mujeres») | coincide | coincide | coincide |
| II-3.2.6 | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/PRIMERO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/PRIMERO/SEXO/Mujeres») | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/PRIMERO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/PRIMERO/SEXO/Mujeres») | coincide | coincide | coincide |
| II-3.2.7 | cambia: 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA»); 4 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media Básica») | cambia: 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media Básica») | cambia: 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media Básica») | cambia: 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACIÓN EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media Básica») | coincide |
| II-3.2.8 | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA POR TIPO DE CURSO SEGÚN SECTORES»; tipo B (2020: C); 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACION EDUCACIÓN MEDIA BÁSICA»); 4 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media») | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA POR TIPO DE CURSO SEGÚN SECTORES»; tipo B (2020: C); 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACION EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA POR TIPO DE CURSO SEGÚN SECT»; tipo B (2020: C); 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACION EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Vinculación INTERCICLOS») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA POR TIPO DE CURSO SEGÚN SECT»; tipo B (2020: C); 5 rutas de 2020 no están (p. ej. «TIPO DE CURSO/ARTICULACION EDUCACIÓN MEDIA BÁSICA»); 6 rutas nuevas (p. ej. «TIPO DE CURSO/Articulación Educación Media Básica») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA BÁSICA POR TIPO DE CURSO SEGÚN SECT»; tipo B (2020: C) |
| II-3.2.9 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-3.2.10 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-3.2.11 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-3.2.12 (frente a 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) |
| II-3.3.1 | coincide | coincide | coincide | coincide | coincide |
| II-3.3.2 | cambia: tipo B (2020: C); 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: tipo B (2020: C); 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: tipo B (2020: C); 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: tipo B (2020: C); 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») |
| II-3.4.1 | coincide | coincide | coincide | coincide | coincide |
| II-4.1.1 | rótulos: 11 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/TOTAL LICEOS PÚBLICOS»); 11 rutas nuevas (p. ej. «MODALIDAD/CES/TOTAL LICEOS PÚBLICOS») | rótulos: 11 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/TOTAL LICEOS PÚBLICOS»); 11 rutas nuevas (p. ej. «MODALIDAD/CES/TOTAL LICEOS PÚBLICOS») | rótulos: 11 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/TOTAL LICEOS PÚBLICOS»); 11 rutas nuevas (p. ej. «MODALIDAD/CES/TOTAL LICEOS PÚBLICOS») | rótulos: 11 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/TOTAL LICEOS PÚBLICOS»); 11 rutas nuevas (p. ej. «MODALIDAD/CES/TOTAL LICEOS PÚBLICOS») | rótulos: 11 rutas de 2020 no están (p. ej. «MODALIDAD/DGES/TOTAL LICEOS PÚBLICOS»); 11 rutas nuevas (p. ej. «MODALIDAD/CES/TOTAL LICEOS PÚBLICOS») |
| II-4.2.1 | coincide | coincide | coincide | coincide | coincide |
| II-4.2.2 | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CURSO »; 22 rutas de 2020 no están (p. ej. «TOTAL/MUJER»); 26 rutas nuevas (p. ej. «TOTAL/F») | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CURSO »; 22 rutas de 2020 no están (p. ej. «TOTAL/MUJER»); 26 rutas nuevas (p. ej. «TOTAL/F») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU»; 21 rutas de 2020 no están (p. ej. «TOTAL/VARON»); 22 rutas nuevas (p. ej. «TOTAL/VARÓN») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU»; 20 rutas de 2020 no están (p. ej. «BACHILLERATO FIGARI/Sexo/M»); 21 rutas nuevas (p. ej. «Tipo de curso/EDUACIÓN VEDIA SUPERIOR TECONOLOGICA/TOTAL») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU» |
| II-4.2.3 | cambia: 7 rutas de 2020 no están (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 9 rutas nuevas (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Articulación EMS») | cambia: 7 rutas de 2020 no están (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 9 rutas nuevas (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Bachillerato Profesional Trayectos») | cambia: 7 rutas de 2020 no están (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 7 rutas nuevas (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Curso Técnico») | cambia: 7 rutas de 2020 no están (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 7 rutas nuevas (p. ej. «TIPO DE CURSO/EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Curso Técnico») | coincide |
| II-4.2.4 | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CURSO »; 7 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 9 rutas nuevas (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Articulación EMS») | cambia: otro título: «ALUMNOS MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CURSO »; 7 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 9 rutas nuevas (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO PROFESIONAL TRAYECTOS») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU»; 7 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 7 rutas nuevas (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Curso Técnico») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU»; 7 rutas de 2020 no están (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/BACHILLERATO FIGARI»); 7 rutas nuevas (p. ej. «EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA/Bachillerato Figari») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EL CETP EN EDUCACIÓN MEDIA SUPERIOR TECNOLÓGICA POR TIPO DE CU» |
| II-4.2.5 | coincide | coincide | coincide | coincide | coincide |
| II-4.2.6 | cambia: 3 rutas de 2020 no están (p. ej. «ORIENTACIÓN PLAN / 94/2º H»); 7 rutas nuevas (p. ej. «ORIENTACIÓN PLAN / 94/2º H/ANUAL») | coincide | coincide | coincide | coincide |
| II-4.2.7 | coincide | coincide | coincide | coincide | coincide |
| II-4.2.8 | cambia: 6 rutas de 2020 no están (p. ej. «SEXTO GRADO/O P C I Ó N P L A N / 94/3º DER»); 13 rutas nuevas (p. ej. «SEXTO GRADO/O P C I Ó N P L A N / 94/3º DER/ANUAL») | coincide | coincide | agrega: 1 rutas nuevas (p. ej. «SEXTO GRADO/O P C I Ó N P L A N / 94/Sin especificar») | coincide |
| II-4.2.9 | coincide | coincide | coincide | coincide | coincide |
| II-4.2.10 | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/CUARTO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/CUARTO/SEXO/Mujeres») | rótulos: 6 rutas de 2020 no están (p. ej. «GRADO/CUARTO/SEXO/Mujer»); 6 rutas nuevas (p. ej. «GRADO/CUARTO/SEXO/Mujeres») | coincide | coincide | coincide |
| II-4.2.11 | coincide | coincide | coincide | coincide | coincide |
| II-4.2.12 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-4.2.13 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-4.2.14 (frente a 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) | falta (empieza en 2021) |
| II-4.2.15 (frente a 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) |
| II-4.3.1 | coincide | coincide | coincide | coincide | coincide |
| II-4.3.2 | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») | cambia: 2 rutas de 2020 no están (p. ej. «SEXO/Mujeres») |
| II-4.4.1 | coincide | coincide | coincide | coincide | coincide |
| II-5.1.1 | cambia: 6 rutas de 2020 no están (p. ej. «TOTAL MATRÍCULA»); 6 rutas nuevas (p. ej. «TOTAL») | cambia: 6 rutas de 2020 no están (p. ej. «TOTAL MATRÍCULA»); 6 rutas nuevas (p. ej. «TOTAL») | cambia: 4 rutas de 2020 no están (p. ej. «TOTAL MATRÍCULA»); 4 rutas nuevas (p. ej. «TOTAL») | cambia: 4 rutas de 2020 no están (p. ej. «TOTAL MATRÍCULA»); 2 rutas nuevas (p. ej. «TOTAL») | cambia: 4 rutas de 2020 no están (p. ej. «TOTAL MATRÍCULA»); 2 rutas nuevas (p. ej. «TOTAL») |
| II-5.2.1 | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | coincide | coincide | coincide |
| II-5.2.2 | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | coincide | coincide | coincide |
| II-5.3.1 | rótulos: 3 rutas de 2020 no están (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/V»); 3 rutas nuevas (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/F») | rótulos: 3 rutas de 2020 no están (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/V»); 3 rutas nuevas (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/F») | coincide | coincide | coincide |
| II-5.3.2 | cambia: tipo B (2020: C); 3 rutas de 2020 no están (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/V»); 3 rutas nuevas (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/F») | cambia: tipo B (2020: C); 3 rutas de 2020 no están (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/V»); 3 rutas nuevas (p. ej. «HORAS SEMANALES/20 horas o menos/SEXO/F») | cambia: tipo B (2020: C) | cambia: tipo B (2020: C) | coincide |
| II-6.1.1 | coincide | coincide | coincide | cambia: 1 rutas de 2020 no están (p. ej. «DOCENTES»); 1 rutas nuevas (p. ej. «DOCENTES*») | coincide |
| II-6.2.1 | cambia: tipo C (2020: A); 3 rutas nuevas (p. ej. «CARRERA/Asistente técnico en Primera Infancia/Ingr.») | cambia: tipo C (2020: A); 3 rutas nuevas (p. ej. «CARRERA/Asistente técnico en Primera Infancia/Ingr.») | cambia: tipo C (2020: A); 3 rutas nuevas (p. ej. «CARRERA/Asistente técnico en Primera Infancia/Ingr.») | cambia: tipo C (2020: A); 3 rutas nuevas (p. ej. «CARRERA/Asistente técnico en Primera Infancia/Ingr.») | cambia: tipo C (2020: A); 3 rutas nuevas (p. ej. «CARRERA/Asistente técnico en Primera Infancia/Ingr.») |
| II-6.2.2 | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | rótulos: 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | coincide | coincide | coincide |
| II-6.2.3 (frente a 2023) | falta (empieza en 2023) | falta (empieza en 2023) | falta (empieza en 2023) | falta (empieza en 2023) | falta (empieza en 2023) |
| II-6.3.1 | coincide | coincide | coincide | coincide | coincide |
| II-6.3.2 | coincide | coincide | coincide | coincide | coincide |
| II-6.3.3 | coincide | coincide | coincide | coincide | coincide |
| II-7.1.1 | cambia: tipo C (2020: A); 3 rutas de 2020 no están (p. ej. «INGRESO/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESO/SEXO/F») | cambia: tipo C (2020: A); 3 rutas de 2020 no están (p. ej. «INGRESO/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESO/SEXO/F») | cambia: tipo C (2020: A) | coincide | cambia: tipo C (2020: A) |
| II-7.1.2 | falta | falta | cambia: tipo C (2020: A) | cambia: tipo C (2020: A) | cambia: tipo C (2020: A) |
| II-7.2.1 | falta | falta | cambia: otro título: «UNIVERSIDADES PÚBLICAS: ESTUDIANTES INGRESADOS A CARRERAS 2017 Y EGRESADOS PRELIMINARES 20»; 2 rutas de 2020 no están (p. ej. «EGRESADOS (UdelaR datos preliminares)/SEXO/V»); 3 rutas nuevas (p. ej. «EGRESADOS (datos preliminares) (3)/SEXO/V») | cambia: otro título: «UNIVERSIDADES PÚBLICAS: ESTUDIANTES INGRESADOS A CARRERAS 2018 Y EGRESADOS PRELIMINARES 20»; 2 rutas de 2020 no están (p. ej. «EGRESADOS (UdelaR datos preliminares)/SEXO/V»); 4 rutas nuevas (p. ej. «TOTAL (3)») | cambia: otro título: «UNIVERSIDADES PÚBLICAS: ESTUDIANTES INGRESADOS A CARRERAS 2019 Y EGRESADOS PRELIMINARES 20»; 2 rutas de 2020 no están (p. ej. «EGRESADOS (UdelaR datos preliminares)/SEXO/V»); 2 rutas nuevas (p. ej. «EGRESADOS (UdelaR datos preliminares) (1)/SEXO/V») |
| II-7.2.2 | cambia: otro título: «Contador Público (Plan 2012)»; 31 rutas de 2020 no están (p. ej. «TOTAL»); 6 rutas nuevas (p. ej. «columna 2») | cambia: otro título: «Contador Público (Plan 2012)»; 31 rutas de 2020 no están (p. ej. «TOTAL»); 6 rutas nuevas (p. ej. «columna 2») | coincide | cambia: tipo A (2020: C) | cambia: tipo A (2020: C) |
| II-7.2.3 | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO EN UNIVERSIDADES PRIVAD»; 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 25 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO EN UNIVERSIDADES PRIVAD»; 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 25 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO DE INSTITUTOS UNIVE» | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO DE INSTITUTOS UNIVE» | coincide |
| II-7.2.4 | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO DE INSTITUTOS UNIVERSIT»; 5 rutas de 2020 no están (p. ej. «ORIGEN DE LOS ESTUDIANTES/Total Uruguay»); 6 rutas nuevas (p. ej. «INGRESADOS/SEXO/M») | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE GRADO DE INSTITUTOS UNIVERSIT»; 5 rutas de 2020 no están (p. ej. «ORIGEN DE LOS ESTUDIANTES/Total Uruguay»); 6 rutas nuevas (p. ej. «INGRESADOS/SEXO/M») | cambia: otro título: «ESTUDIANTES INGRESADOS Y MATRICULADOS DE GRADO EN UNIVERSIDADES E INSTITUTOS UNIVERSITARIO» | cambia: otro título: «ESTUDIANTES INGRESADOS Y MATRICULADOS DE GRADO EN UNIVERSIDADES E INSTITUTOS UNIVERSITARIO» | cambia: otro título: «ESTUDIANTES INGRESADOS Y MATRICULADOS DE GRADO Y POSGRADO EN UNIVERSIDADES E INSTITUTOS UN» |
| II-7.2.5 | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO POR SEXO SEGÚN INST»; 6 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 5 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO POR SEXO SEGÚN INST»; 6 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 5 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ESTUDIANTES INGRESADOS 2017 Y EGRESADOS PRELIMINARES 2017 EN PROGRAMAS DE POSTGRADO DE LA »; 5 rutas de 2020 no están (p. ej. «columna 5»); 2 rutas nuevas (p. ej. «EGRESADOS (datos preliminares)/SEXO/V») | cambia: otro título: «ESTUDIANTES INGRESADOS 2018 Y EGRESADOS PRELIMINARES 2018 EN PROGRAMAS DE POSTGRADO DE LA »; 5 rutas de 2020 no están (p. ej. «columna 5»); 2 rutas nuevas (p. ej. «EGRESADOS (datos preliminares)/SEXO/V») | cambia: otro título: «UNIVERSIDADES PÚBLICAS: ESTUDIANTES INGRESADOS 2019 Y EGRESADOS PRELIMINARES 2019 EN PROGR» |
| II-7.2.6 | cambia: otro título: «ALUMNOS INGRESADOS 2015 Y EGRESADOS PRELIMINARES 2015 EN PROGRAMAS DE POSTGRADO DE LA UNIV»; 5 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ALUMNOS INGRESADOS 2016 Y EGRESADOS PRELIMINARES 2016 EN PROGRAMAS DE POSTGRADO DE LA UNIV»; 5 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE UNIVERSIDADE» | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE UNIVERSIDADE» | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE UNIVERSIDADE» |
| II-7.2.7 | cambia: otro título: «ALUMNOS INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE UNIVERSIDADES PR»; 3 rutas de 2020 no están (p. ej. «INGRESADOS/SEXO/V»); 3 rutas nuevas (p. ej. «INGRESADOS/SEXO/F») | cambia: otro título: «Maestría en Marketing (plan 2016)»; 9 rutas de 2020 no están (p. ej. «TOTAL»); 9 rutas nuevas (p. ej. «columna 2») | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE INSTITUTOS U» | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE INSTITUTOS U» | cambia: otro título: «ESTUDIANTES INGRESADOS, MATRICULADOS Y EGRESADOS EN PROGRAMAS DE POSTGRADO DE INSTITUTOS U» |
| II-7.3.1 | falta | falta | cambia: otro título: «PERSONAL DOCENTE Y NO DOCENTE DE INSTITUCIONES UNIVERSITARIAS PÚBLICAS Y PRIVADAS EXPRESAD» | cambia: otro título: «PERSONAL DOCENTE Y NO DOCENTE DE INSTITUCIONES UNIVERSITARIAS PÚBLICAS Y PRIVADAS EXPRESAD» | cambia: otro título: «PERSONAL DOCENTE Y NO DOCENTE DE INSTITUCIONES UNIVERSITARIAS PÚBLICAS Y PRIVADAS EXPRESAD» |
| II-8.1.1 | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN PRIMARIA POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. AÑ»; tipo A (2020: B); 10 rutas de 2020 no están (p. ej. «TOTAL/Total»); 9 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN PRIMARIA POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. AÑ»; tipo A (2020: B); 10 rutas de 2020 no están (p. ej. «TOTAL/Total»); 9 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN PRIMARIA POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO»; tipo A (2020: B); 10 rutas de 2020 no están (p. ej. «TOTAL/Total»); 9 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN PRIMARIA POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO»; tipo A (2020: B); 10 rutas de 2020 no están (p. ej. «TOTAL/Total»); 9 rutas nuevas (p. ej. «TOTAL») | coincide |
| II-8.1.2 | cambia: otro título: «ALUMNOS MATRICULADOS EN TALLERES POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. AÑO 2014.»; tipo A (2020: B); 9 rutas de 2020 no están (p. ej. «14 años»); 2 rutas nuevas (p. ej. «TALLERES/M») | cambia: otro título: «ALUMNOS MATRICULADOS EN TALLERES POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. AÑO 2016 *.»; tipo A (2020: B); 9 rutas de 2020 no están (p. ej. «14 años»); 2 rutas nuevas (p. ej. «TALLERES/M») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN TALLERES POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. (Todo el»; tipo A (2020: B); 9 rutas de 2020 no están (p. ej. «14 años»); 2 rutas nuevas (p. ej. «TALLERES/V») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN TALLERES POR SEXO SEGÚN GRANDES ÁREAS Y DEPARTAMENTO. (Todo el»; tipo A (2020: B); 9 rutas de 2020 no están (p. ej. «14 años»); 2 rutas nuevas (p. ej. «TALLERES/V») | coincide |
| II-8.1.3 | cambia: otro título: «CANTIDAD DE PRUEBAS DE ACREDITACIÓN SEGÚN SEXO, GRANDES ÁREAS Y DEPARTAMENTOS. AÑO 2014.»; 1 rutas de 2020 no están (p. ej. «Total»); 3 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «CANTIDAD DE PRUEBAS DE ACREDITACIÓN SEGÚN SEXO, GRANDES ÁREAS Y DEPARTAMENTOS. AÑO 2016*.»; 1 rutas de 2020 no están (p. ej. «Total»); 3 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «CANTIDAD DE PRUEBAS DE ACREDITACIÓN SEGÚN SEXO, GRANDES ÁREAS Y DEPARTAMENTOS (Todo el paí»; 1 rutas de 2020 no están (p. ej. «Total»); 3 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «CANTIDAD DE PRUEBAS DE ACREDITACIÓN SEGÚN SEXO, GRANDES ÁREAS Y DEPARTAMENTOS (Todo el paí»; 1 rutas de 2020 no están (p. ej. «Total»); 3 rutas nuevas (p. ej. «TOTAL») | coincide |
| II-8.1.4 | cambia: otro título: «ALUMNOS MATRICULADOS EN CURSOS DE EDUCACIÓN TÉCNICA PARA JÓVENES Y ADULTOS POR GRANDES ÁRE»; tipo C (2020: B); 1 rutas de 2020 no están (p. ej. «Total»); 10 rutas nuevas (p. ej. «TOTAL/Total») | cambia: otro título: «ALUMNOS MATRICULADOS EN CURSOS DE EDUCACIÓN TÉCNICA PARA JÓVENES Y ADULTOS POR GRANDES ÁRE»; 1 rutas de 2020 no están (p. ej. «Total»); 10 rutas nuevas (p. ej. «TOTAL/Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN CURSOS DE EDUCACIÓN TÉCNICA PARA JÓVENES Y ADULTOS POR GRANDES»; 1 rutas de 2020 no están (p. ej. «Total»); 10 rutas nuevas (p. ej. «TOTAL/Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN CURSOS DE EDUCACIÓN TÉCNICA PARA JÓVENES Y ADULTOS POR GRANDES»; 1 rutas de 2020 no están (p. ej. «Total»); 10 rutas nuevas (p. ej. «TOTAL/Total») | coincide |
| II-8.1.5 | falta | falta | falta | falta | cambia: tipo B (2020: A) |
| II-8.1.6 | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN TÉCNICA EN NIVEL DE FORMACION PROFESIONAL. AÑO 2015.»; 6 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN TÉCNICA EN NIVEL DE FORMACIÓN PROFESIONAL. AÑO 2016.»; 6 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN TÉCNICA EN NIVEL DE FORMACIÓN PROFESIONAL (Todo el p»; 6 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN TÉCNICA EN NIVEL DE FORMACIÓN PROFESIONAL (Todo el p»; 6 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: tipo B (2020: A) |
| II-8.1.7 | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN TÉCNICA POR TIPO DE CURSO SEGÚN ÁREAS Y SECTORES DE ESTU»; tipo B (2020: C); 9 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ALUMNOS MATRICULADOS EN EDUCACIÓN TÉCNICA POR TIPO DE CURSO SEGÚN ÁREAS Y SECTORES DE ESTU»; tipo B (2020: C); 9 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN TÉCNICA POR TIPO DE CURSO SEGÚN ÁREAS Y SECTORES DE »; tipo B (2020: C); 9 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | cambia: otro título: «ESTUDIANTES MATRICULADOS EN EDUCACIÓN TÉCNICA POR TIPO DE CURSO SEGÚN ÁREAS Y SECTORES DE »; tipo B (2020: C); 9 rutas de 2020 no están (p. ej. «TOTAL»); 1 rutas nuevas (p. ej. «Total») | coincide |
| II-8.2.1 | cambia: tipo B (2020: A); 2 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/V»); 6 rutas nuevas (p. ej. «DOCENTES/TITULADOS/SEXO/M») | cambia: tipo B (2020: A); 2 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/V»); 6 rutas nuevas (p. ej. «DOCENTES/TITULADOS/SEXO/M») | cambia: tipo B (2020: A); 2 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/V»); 6 rutas nuevas (p. ej. «DOCENTES/TITULADOS/SEXO/V») | cambia: tipo B (2020: A); 2 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/V»); 6 rutas nuevas (p. ej. «DOCENTES/TITULADOS/SEXO/V») | cambia: tipo B (2020: A); 2 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/V»); 6 rutas nuevas (p. ej. «DOCENTES/TITULADOS/SEXO/V») |
| II-8.3.1 | cambia: otro título: «CANTIDAD DE CURSOS, DE HORAS Y DE ALUMNOS MATRICULADOS SEGÚN TIPO DE CURSO Y ÁREA DE FORMA»; 4 rutas de 2020 no están (p. ej. «ESTUDIANTES MATRICULADOS/SEXO/V»); 4 rutas nuevas (p. ej. «ALUMNOS MATRICULADOS/SEXO/M») | cambia: otro título: «CANTIDAD DE CURSOS, DE HORAS Y DE ALUMNOS MATRICULADOS SEGÚN TIPO DE CURSO Y ÁREA DE FORMA»; 4 rutas de 2020 no están (p. ej. «ESTUDIANTES MATRICULADOS/SEXO/V»); 4 rutas nuevas (p. ej. «ALUMNOS MATRICULADOS/SEXO/M») | cambia: otro título: «CANTIDAD DE CURSOS, DE HORAS Y DE ESTUDIANTES MATRICULADOS SEGÚN TIPO DE CURSO Y ÁREA DE F» | cambia: otro título: «CANTIDAD DE CURSOS, DE HORAS Y DE ESTUDIANTES MATRICULADOS SEGÚN TIPO DE CURSO Y ÁREA DE F» | cambia: otro título: «CANTIDAD DE CURSOS, DE HORAS Y DE ESTUDIANTES MATRICULADOS SEGÚN TIPO DE CURSO Y ÁREA DE F» |
| II-8.4.1 | cambia: otro título: «MATRÍCULA Y PERSONAL DOCENTE DEL RELEVAMIENTO DE INSTITUCIONES DE FORMACIÓN TÉCNICO-PROFES»; 2 rutas de 2020 no están (p. ej. «MATRÍCULA/SEXO/SD») | cambia: otro título: «MATRÍCULA Y PERSONAL DOCENTE DEL RELEVAMIENTO DE INSTITUCIONES DE FORMACIÓN TÉCNICO-PROFES»; 2 rutas de 2020 no están (p. ej. «MATRÍCULA/SEXO/SD») | cambia: otro título: «MATRÍCULA Y PERSONAL DOCENTE DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN EN E»; 1 rutas de 2020 no están (p. ej. «DOCENTES/SEXO/SD») | cambia: otro título: «MATRÍCULA Y PERSONAL DOCENTE DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN EN E» | cambia: otro título: «MATRÍCULA Y PERSONAL DOCENTE DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN EN E» |
| II-8.4.2 | cambia: otro título: «INGRESADOS, MATRÍCULA Y EGRESADOS DEL RELEVAMIENTO DE INSTITUCIONES DE FORMACIÓN TÉCNICO-P»; 1 rutas de 2020 no están (p. ej. «MATRÍCULA/SEXO/SD»); 6 rutas nuevas (p. ej. «INGRESO/TOTAL») | cambia: otro título: «INGRESADOS, MATRÍCULA Y EGRESADOS DEL RELEVAMIENTO DE INSTITUCIONES DE FORMACIÓN TÉCNICO-P»; 1 rutas de 2020 no están (p. ej. «MATRÍCULA/SEXO/SD»); 6 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «INGRESADOS, MATRÍCULA Y EGRESADOS DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN»; 8 rutas nuevas (p. ej. «TOTAL») | cambia: otro título: «MATRÍCULA DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN EN EDUCACIÓN NO FORMAL » | cambia: otro título: «MATRÍCULA DEL RELEVAMIENTO DE INSTITUCIONES DE OFERTA DE FORMACIÓN EN EDUCACIÓN NO FORMAL » |
| II-8.4.3 (frente a 2023) | falta (empieza en 2023) | cambia: otro título: «DOCENTES POR TIPO DE FORMACIÓN, FORMA DE ADMINISTRACIÓN Y POR ÁREA DE CONOCIMIENTO. AÑO 20»; tipo B (2023: C); 3 rutas de 2023 no están (p. ej. «MATRÍCULA/SEXO/V»); 13 rutas nuevas (p. ej. «columna 2») | falta (empieza en 2023) | falta (empieza en 2023) | falta (empieza en 2023) |
| II-8.4.4 (frente a 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) | falta (empieza en 2024) |

**Resumen de la ola 1** (109 cuadros):

- 2015: 29 coinciden, 15 solo cambian rótulos, 1 agregan columnas, 47 cambian, 6 faltan o no tienen datos, 11 empiezan después de 2020. Columnas del mapeo de 2020 que están: 616 de 970 (64 %).
- 2016: 33 coinciden, 18 solo cambian rótulos, 1 agregan columnas, 41 cambian, 6 faltan o no tienen datos, 10 empiezan después de 2020. Columnas del mapeo de 2020 que están: 731 de 970 (75 %).
- 2017: 50 coinciden, 4 solo cambian rótulos, 1 agregan columnas, 40 cambian, 3 faltan o no tienen datos, 11 empiezan después de 2020. Columnas del mapeo de 2020 que están: 837 de 970 (86 %).
- 2018: 51 coinciden, 4 solo cambian rótulos, 5 agregan columnas, 37 cambian, 1 faltan o no tienen datos, 11 empiezan después de 2020. Columnas del mapeo de 2020 que están: 857 de 970 (88 %).
- 2019: 65 coinciden, 4 solo cambian rótulos, 3 agregan columnas, 26 cambian, 0 faltan o no tienen datos, 11 empiezan después de 2020. Columnas del mapeo de 2020 que están: 943 de 970 (97 %).

## «Resto del país» en los cuadros por departamento

Cuadros de tipo A (filas por departamento) de cada año, y cuántos traen la fila «RESTO DEL PAÍS»; «Interior» como rótulo de fila, si aparece.

| Año | Cuadros A | Con «Resto del país» | Con «Interior» |
|---|---:|---:|---:|
| 2015 | 55 | 54 | 0 |
| 2016 | 55 | 54 | 0 |
| 2017 | 56 | 54 | 0 |
| 2018 | 58 | 56 | 0 |
| 2019 | 53 | 52 | 0 |
