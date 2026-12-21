# Observatorio Uruguay — Acceptance Criteria: Crime (F5)

**Scope.** Yearly crime counts and rates from the Ministerio del Interior open data, *Delitos denunciados en el Uruguay* (AECA). Territories:
- país and departamento;
- the new level `seccional_policial`;
- barrio of Montevideo.

This file goes with `docs/PLAN_criminalidad.md`.

**Conventions.** Same as `docs/ACCEPTANCE_CRITERIA.md`:
- **[auto]** = automated test;
- **[manual]** = checked by hand, with evidence in the PR.

The general criteria (AC-P*, AC-T*, AC-W*, AC-G*), the visual criteria (AC-V*) and the dynamic level criteria (`docs/ACCEPTANCE_CRITERIA_niveles.md`, AC-N*) still apply.

**Sources.** Use only official MI URLs on catalogodatos.gub.uy:
- dataset `ministerio-del-interior-delitos_denunciados_en_el_uruguay`;
- dataset `tic-ministerio-del-interior-seccionales-policiales`.

The Anuario AECA (PDF) is used only as a control.

**Decisions taken by the maintainer on 2026-11-23:**
- **D1 — Yearly data only.**
  - Records are grouped by calendar year of the event date.
  - Month, quarter, semester, weekday and hour are never stored or shown.
  - Only complete years are published.
- **D2 — Rates per 100.000 inhabitants are shown.** They are computed by the observatory.
- **D3 — New level `seccional_policial`.** Its geometry comes from the MI layer.
- **D4 — Population for rates** (proposed on 2026-11-23 and taken as accepted):

  | Level | Population used |
  |---|---|
  | país and departamento | INE yearly projections |
  | barrio | Censo 2023 population |
  | seccional | Censo 2023 population estimated from the segments (marked `es_estimado`) |

**Decisions taken by the maintainer on 2026-12-01** (review of this file against the code):
- **D5 — Counts are published values.** MI publishes records; the observatory groups them by year and territory. Counts are loaded with `es_derivado = false` and the note "agregado por el observatorio". Only rates are `es_derivado = true`. The rule goes into `docs/SYSTEM.md` §4.
- **D6 — Own geography script.** `pipeline/mi_seccionales.py` runs after the Censo script and adds its territories and correspondences. Whenever the Censo geography is rewritten, the seccionales are added again.
- **D7 — Ids keep `MI-2025/`.** The app and the MCP server stop assuming `INE-2023/`: the level catalogue (`niveles.json`) carries each level's `version_geo`, and ids are built from it. URLs stay `nivel/codigo`.
- **D8 — Map: count as a breakdown.** In `fuentes/mapa/indicadores.yml` each crime's family is its rate; the count is the breakdown `{"Medida": "Cantidad"}`.
- **D9 — Yearly population off the map.** `pob_estimada_30jun` and `pob_proyectada_30jun` (two sources, one per INE file: maintainer's answer in #308) go in `fuera_del_mapa`; they are seen in fichas, CSV and MCP.
- **D10 — Raw CSV compressed.** Large MI files are kept in `crudos` as `.csv.gz`, with the sha256 of the original file and of the compressed one; decompressing gives the original byte for byte.
- **D11 — `last_modified` in the folder registry.** It goes in `datos/crudo/mi_delitos/capturas.json` and in the report; the `capturas` table does not change.
- **D12 — Seccional parent by name.** The parent department is matched by the normalized DEPARTAMEN name; a `CODIGODPTO` that differs from the INE code is a warning.
- **D13 — Framing and fichas.** The seccional level frames like Sección (the selected department, or the country with no selection). The department ficha gets a "Seccionales" tab in "Dentro del departamento".
- **D14 — MCP: overlaps, not containers.** The MCP server lists the seccionales that overlap a sección, segmento or barrio (with the share of area), says they overlap and do not contain it, and never sums them.

**Territory: seccional policial**
- **AC-C1** [auto] Level `seccional_policial` has the 280 polygons of the MI layer:
  - `version_geo = MI-2025`;
  - id `MI-2025/seccional_policial/<CODIGOSECC>` (e.g. `1711`);
  - name "Seccional <SECCION>", plus " — <NOMBRE_1>" when NOMBRE_1 is not empty;
  - parent `INE-2023/departamento/<código INE>`, matched by the normalized DEPARTAMEN name (D12). If `CODIGODPTO` differs from that code, the report lists it as a warning.

  The source's misspelling "TACUEREMBO" is mapped to Tacuarembó. Ids are unique.
- **AC-C2** [auto] Geometries are valid and simplified with `coverage_simplify`, with no gaps or overlaps between neighbours.
  - Their total area is 175.300 km² ± 2 % (to be confirmed with the real KML in F5.1; the 19 INE departments measure 176.026 km²).
  - *(warning only)* A seccional that has less than 95 % of its area inside its parent INE department is listed in the report.
- **AC-C3** [auto] The level is exported like the INE levels:
  - PMTiles layer `seccional_policial`;
  - an entry in `niveles.json` with `version_geo = MI-2025` (D7);
  - entries in `territorios_index.json` with bbox, so search finds "Seccional 10 Montevideo" by name;
  - a ficha at `/territorio/seccional_policial/<codigo>`;
  - its own per-level downloads (`territorios_seccional_policial.*`), described as MI geometry;
  - the map attribution names MI when the layer is shown.
- **AC-C4** [auto] `correspondencias` has, for every seccional, the INE 2023 segments it intersects:
  - `tipo = interseca` (a new type: today only `pertenece_a` exists; `interseca` is never read as containment);
  - `peso` = the share of the segment's area that lies inside the seccional;
  - `metodo = interseccion_area`.

  For each segment, the weights add up to 1 ± 0,01, except for segments that fall partly outside the layer (coast, Prefectura).
- **AC-C4b** [auto] Reprocessing the Censo geography (`territorios_2023.py`) and then the run leaves the seccionales and their correspondences in place (D6). The Censo checks of expected levels only look at `version_geo = INE-2023`.

**Capture**
- **AC-C5** [auto] Each run reads the resource URLs from the CKAN API (`package_show`); URLs are never built by hand. The registry is `fuentes/mi_delitos.yml`. Each of these is saved unchanged in `datos/crudo/mi_delitos/` and in the release `crudos`, with its URL, sha256, download date and the resource `last_modified`:
  - homicides CSV;
  - other crimes CSV;
  - seccionales KML;
  - metadata JSONs.

  Files over 100 MB are stored compressed (`.csv.gz`) with both sha256 values (D10). `last_modified` goes in `datos/crudo/mi_delitos/capturas.json` (D11). Downloads are streamed to disk, never held whole in memory.
- **AC-C6** [auto] The 383 MB CSV is read by streaming (duckdb or pyarrow), with peak memory under 1 GB, in the CI runner.
- **AC-C7** [auto] A changed file (different sha256) is a new capture marked `vigente`. It replaces the earlier values of **every** year, because MI revises past years. The report lists, by indicator and year, how many values changed and the largest change.
- **AC-C8** [auto] A resource that fails to download is reported and does not fail the run. Values from the last good capture stay `vigente`.

**Aggregation (D1)**
- **AC-C9** [auto] The year comes from FECHA (`DD.MM.AAAA`). If it differs from AÑO in any row, that is a warning, with the number of rows. Stored rows have `tipo_periodo = anio`, from `AAAA-01-01` to `AAAA-12-31`, label `AAAA`. No row with a shorter period exists for crime.
- **AC-C10** [auto] A year is loaded only if it is complete: the file holds events dated in a later year, or the latest FECHA is on or after `AAAA-12-01` and the resource `last_modified` is after `AAAA-12-31`. Test: the fixture from 2026-10-20 (data to 30/09/2026) loads 2013–2025 and no 2026 value.
- **AC-C11** [auto] Indicators (counts):

  | Indicator | Unit |
  |---|---|
  | `crim_homicidios` | víctimas |
  | `crim_rapinas` | denuncias |
  | `crim_hurtos` | denuncias |
  | `crim_violencia_domestica` | denuncias |
  | `crim_lesiones` | denuncias |
  | `crim_abigeatos` | denuncias |

  The *denuncias* counts include attempts (TENTATIVA = SI), as in the official figures. Counts have `es_derivado = false` and the note "agregado por el observatorio a partir de los registros del MI" (D5).
- **AC-C12** [auto] Territory assignment:

  | Territory | What goes there |
  |---|---|
  | `pais/UY` | every row, including DEPARTAMENTO = "CENTROS CARCELARIOS" |
  | `departamento` | rows matched by normalized name; "CENTROS CARCELARIOS" goes to **no** department |
  | `seccional_policial` | rows whose DEPTO and "SECCIONAL n" match a polygon |
  | `barrio_mvd` | rows whose BARRIO_MONTEVIDEO matches an INE 2023 barrio (other crimes only; homicides have no barrio). INE 2023 has 63 barrio codes, but `1000000` ("N/a") has no population and gets no crime values |

  - **Rows not matched to a seccional** stay only in their department and are counted in the report: PREFECTURA, POLICÍA MARÍTIMA, SIN CLASIFICAR, SIN DATO, and seccionales missing from the layer (e.g. Paysandú 13, Treinta y Tres 11).
  - **Barrio matching** goes through a mapping table `fuentes/mi_barrios_ine2023.csv` (MI barrio name → INE 2023 barrio code). An unknown name fails the run. "SIN CLASIFICAR" stays only in Montevideo.
- **AC-C13** [auto] Golden tests on the capture of 2026-10-20 (values are tied to that capture, since MI revises them). They need the full file, so they run with `OBS_DATOS=completo` (the data workflow already runs those tests; no workflow change):

  | Indicator | Territory | 2024 | 2025 |
  |---|---|---:|---:|
  | Homicidios | País | 383 | 376 |
  | | Montevideo | 233 | 211 |
  | | Centros carcelarios (in país only) | 16 | |
  | Rapiñas | País | 17.492 | 15.656 |
  | | Montevideo | 14.093 | |
  | | Canelones | 1.912 | |
  | | Flores | 8 | |
  | Hurtos | País | 109.425 | |
  | Violencia doméstica | País | | 40.733 |
  | Lesiones | País | | 11.700 |
  | Abigeatos | País | | 977 |

**Rates (D2, D4)**
- **AC-C14** [auto] For each count indicator there is a derived `<indicador>_tasa` = count / population × 100.000.
  - Stored at full precision; the app shows 1 decimal.
  - Each has `es_derivado = true`, its `formula` and the population source in the indicator metadata.
  - Population: país and departamento use the INE projections (revisión 2025) for the same year; if they are not loaded yet, F5 loads them.
  - The país homicide rate uses all victims, prisons included. Department rates leave prisons out.
- **AC-C15** [auto] Small-area rates use Censo 2023 population for every year:
  - **Barrio:** the barrio's `POB_TOT_23`.
  - **Seccional:** Σ(segment `POB_TOT_23` × `peso` from AC-C4), marked `es_estimado = true`.
  - A territory with a population under 1.000 gets no rate; the app shows the count with the note "población muy chica para calcular una tasa".
- **AC-C16** [auto] Test: país homicide rate 2025 = 376 / (INE projection 2025) × 100.000, computed from the fixture. A seccional with no population has no rate.

**Data quality checks** (failures stop the run unless marked as a warning)
- **AC-C17** [auto] For every indicator and year:
  - homicides: the 19 departments plus "CENTROS CARCELARIOS" add up to país;
  - other crimes: the 19 departments add up to país.
- **AC-C18** [auto] In each department, the seccionales plus the unmatched rows (AC-C12) add up to the department, for every indicator and year.
- **AC-C19** [auto] In Montevideo, the barrios plus "SIN CLASIFICAR" add up to Montevideo, for every indicator except homicides.
- **AC-C20** [auto] Every department has a value for every indicator and every complete year from 2013. A year with no cases is stored as 0, not left missing. Counts and rates are ≥ 0.
- **AC-C21** [auto] *(warning only)* País counts are compared with the official figures listed in the registry (Anuario AECA, preliminary reports), and differences over 1 % are listed.
- **AC-C22** [auto] `reporte_validacion.md` has a crime section with:
  - files and their `last_modified`;
  - years loaded, and years skipped as incomplete;
  - unmatched rows by type;
  - revisions (AC-C7);
  - warnings;
  - the latest país and Montevideo values.

**Automation**
- **AC-C23** [auto] The weekly data workflow checks `metadata_modified` in CKAN and downloads only when it changed. A newly complete year is loaded without a human step, because yearly grouping is mechanical. The report says which year was added.

**App**
- **AC-C24** [manual] The map has the topic "Seguridad".
  - The default indicator is the homicide rate per 100.000, by department, for the latest complete year (`INDICADOR_POR_DEFECTO` in `app/src/lib/mapa/estado.ts`).
  - Each crime is one item (its rate); "Ver por" offers Medida: Tasa | Cantidad (D8).
  - At seccional level the map frames like Sección (D13).
  - Levels follow AC-N: homicides by departamento and seccional; the other crimes by departamento, seccional and barrio.
- **AC-C25** [manual] País, department, seccional and barrio fichas have a "Seguridad" section:
  - a yearly series from 2013 (line chart) of counts and rates;
  - a table of the six crimes for the latest year, with the change from the previous year.

  *(Maintainer decision, 2026-12-21, #441: the latest-year table is collapsed behind "Ver todos los delitos de <año> y las notas", so that the Tacuarembó ficha fits AC-V18.)*

  The país ficha also shows homicides in prisons as a separate line. The seccional ficha names its department and links to it.
- **AC-C26** [manual] Labels and notes next to the values (*maintainer decision, 2026-12-21, #441*: the notes go in the same collapsed block as the AC-C25 table; the "calculado"/"estimado" label and the source line stay visible):
  - "Homicidios dolosos consumados (víctimas)";
  - "Denuncias (incluye tentativas)";
  - "Fuente: Ministerio del Interior (AECA), datos abiertos · agregado por el observatorio";
  - for rates, "calculado por el observatorio con población INE <proyección | Censo 2023>", plus "estimada" for seccionales;
  - "Las tasas pueden diferir de las del Ministerio del Interior (que usa otra estimación de población)";
  - in seccional fichas, a note on changing boundaries and abolished seccionales;
  - a note that figures are revised in each update.
- **AC-C27** [auto] Section, segment, locality and CCZ fichas say "Seguridad: datos por departamento, seccional policial y barrio" and link to their department (AC-V24 pattern).
- **AC-C28** [auto] No month, quarter, weekday or hour appears anywhere in the app for crime.
- **AC-C29** [auto] CSV downloads include crime rows with `tipo_periodo`, unit, `es_derivado` and `es_estimado`.
- **AC-C30** [auto] *(D7)* The app has no fixed `INE-2023/` prefix: map painting, selection and the side panel work for a `MI-2025/seccional_policial/<codigo>` territory. The level name, the search (by name; a bare 4-digit number stays a sección censal), the breadcrumb, the sources' "nivel más detallado" and the downloads page know the new level. Codes are labelled "Código MI" or "Código INE" by level. Test with a fixture seccional.
- **AC-C31** [auto] The department ficha has a "Seccionales" tab in "Dentro del departamento", linking to each seccional ficha (D13).
- **AC-C32** [auto] "Más datos en los niveles que contienen este territorio" lists only census values; crime values of a parent do not appear there.

**MCP server**
- **AC-C33** [auto] `buscar_territorios` finds "Seccional 10 Montevideo" by name and filters by `nivel = seccional_policial` and `depto`. Results label the level "Seccional policial". A short id `seccional_policial/<codigo>` is completed with the level's `version_geo`, not with `INE-2023/`.
- **AC-C34** [auto] *(D14)* When a crime indicator has no value for a sección, segmento or barrio, `sin_dato` lists the seccionales that overlap it from `correspondencias` (`interseca`), each with the share of area, labelled "se superpone, no contiene", with no value summed or apportioned. They are never listed as containers. `otros_niveles` is ordered from the nearest level to the coarsest.
- **AC-C35** [auto] Crime rates come out as `calculado` with their formula; seccional rates with `es_estimado = true`; counts with `calculado = false` and the "agregado por el observatorio" note; "Seguridad" is among the topics of `buscar_indicadores`.
- **AC-C36** [auto] The server's instructions and the `observatorio://reglas` resource name MI as a source of geometry (seccionales) and do not describe every code as an INE code.