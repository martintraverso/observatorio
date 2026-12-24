# Observatorio Uruguay — Plan F5: Crime by department, seccional policial and barrio (MI open data)

Read `docs/SYSTEM.md` (§4 data rules, §8 the app) and `docs/ACCEPTANCE_CRITERIA_criminalidad.md` (AC-C1…C36, decisions D1–D14) first. The dynamic level criteria (AC-N*, M11) and the M12 readability rules (`docs/ACCEPTANCE_CRITERIA_UI_educacion.md`, skill `revisar-ui`) also apply. One story per PR, and each PR lists its AC-C IDs. Stories are compatible with `/tomar-tarea` and `/trabajar`.

## Context and decisions (to be copied into `docs/SYSTEM.md` in F5.2)

**Sources.** All are official MI datasets on catalogodatos.gub.uy (Licencia DAG):

| Dataset | Content |
|---|---|
| `ministerio-del-interior-delitos_denunciados_en_el_uruguay` | Microdata from the SGSP, updated every quarter. On 2026-10-20 it covered 01/01/2013–30/09/2026. **Homicidios dolosos consumados**: one row per victim, CSV `,`, 1,7 MB. **Denuncias de otros delitos**: one row per event, CSV `;`, 383 MB, 2,55 M rows (hurto, violencia doméstica, rapiña, lesiones, abigeato). |
| `tic-ministerio-del-interior-seccionales-policiales` | 280 polygons (KML, or SHP inside a .rar), updated 2025-01-17. |

**Control.** The Anuario AECA 2025 (PDF, 2026-04-13) and the MI preliminary reports. They are used to compare, never loaded.

**Population.** INE revisión 2025 (Censo 2023 base), at 30 June of each year:
- **2013–2023:** "Estimaciones intercensales de población 1996–2023" (https://www.gub.uy/instituto-nacional-estadistica/estimaciones2025).
- **2024 onwards:** "Proyecciones de población revisión 2025" (https://www.gub.uy/instituto-nacional-estadistica/proyeccionesrev2025), with departments for 2024–2045.

Both series come from the same revision, so the 2013–2025 rates are consistent. AECA still uses revisión 2013, so our rates can differ from theirs; this is said in the app.

**Maintainer decisions (2026-11-23):**
- **D1 — Yearly data only.**
  - Records are grouped by calendar year of FECHA.
  - Only complete years are loaded: 2013–2025 today. 2026 enters when the file reaches 31/12/2026.
  - Month, quarter, semester, weekday and hour are ignored.
- **D2 — Rates per 100.000 inhabitants are shown.** They are derived: `es_derivado = true` with a `formula`.
- **D3 — New level `seccional_policial`.**
  - Geometry from the MI layer, `version_geo = MI-2025`.
  - In the M11 catalogue it goes between municipio and sección (`en_mapa = true`, `ambito = pais`, `dentro_de = [pais, departamento]`).
- **D4 — Population for the rates.**

  | Level | Population used | Flags |
  |---|---|---|
  | país and departamento | INE for the same year | |
  | barrio | Censo 2023 `POB_TOT_23` | |
  | seccional | Censo 2023, estimated from the segments by intersected area | `es_estimado` |

  - No rate where the population is under 1.000.
  - Taken as accepted on 2026-12-01, when the maintainer asked for this plan; it can be changed in the epic.

**Maintainer decisions (2026-12-01), after checking this plan against the code** (D5–D14 in the criteria file):
- **D5:** counts are published values (`es_derivado = false`, note "agregado por el observatorio"); only rates are derived.
- **D6:** the seccionales come from their own geography script, run after the Censo one.
- **D7:** ids keep `MI-2025/`; the app and the MCP server read each level's `version_geo` from `niveles.json`.
- **D8:** on the map each crime's family is its rate, and the count is the breakdown `{"Medida": "Cantidad"}`.
- **D9:** the yearly population (`pob_estimada_30jun`, `pob_proyectada_30jun`, #308) stays off the map.
- **D10:** raw files over 100 MB go to `crudos` as `.csv.gz`, with both sha256 values.
- **D11:** `last_modified` goes in `datos/crudo/mi_delitos/capturas.json`.
- **D12:** a seccional's parent is matched by department name; a differing `CODIGODPTO` is a warning.
- **D13:** seccionales frame like secciones; the department ficha gets a "Seccionales" tab.
- **D14:** the MCP server lists overlapping seccionales (with the share of area) and never treats them as containers.

**What the code does today** (checked on 2026-12-01; the stories below account for it):
- Only `pipeline/territorios_2023.py` writes `territorios.parquet` and `correspondencias.parquet`, and it rewrites them whole. `comun/salida.combinar` does not merge territories from other sources.
- The app builds territory ids as `INE-2023/<nivel>/<codigo>` (`Mapa.svelte`, `routes/+page.svelte`), and the ficha route returns 404 for a level missing from `NOMBRE_NIVEL` (`app/src/lib/datos.ts`). Level lists are also fixed in `busqueda.ts`, `fuentes.ts`, `ficha/logica.ts`, `fichas/+page.server.ts` and the ficha page. AC-N13 holds for the selector only.
- The app search reads any 4-digit number as a sección censal, and `CODIGOSECC` is also 4 digits.
- `correspondencias` has only `tipo = pertenece_a` (peso 1). There is no area-intersection code; areas are measured in LAEA (`PROYECCION_AREAS` in `territorios_2023.py`).
- Downloading lives in `pipeline/ech_ingresos_captura.capturar`: xlsx only, whole file in memory, 100 MB cap. `comun/capturas.py` only builds capture rows. CKAN is not used anywhere.
- There is no yearly population indicator. Every non-education indicator is `mapa: true` unless listed in `fuera_del_mapa`.
- The topic default indicator is `INDICADOR_POR_DEFECTO` in `app/src/lib/mapa/estado.ts`; `indicadores.yml` has no `familia` field (the family is the parent key).
- `pipeline/web.py` lists the per-level download levels by hand and labels every non-derived level "geometría completa del INE"; the map attribution names INE only.
- There is no `slow` pytest marker. Tests gated on `OBS_DATOS=completo` already run in the data workflow.
- The MCP server (`servidor_mcp/`) has `listar_fuentes`, `buscar_territorios`, `buscar_indicadores`, `obtener_valores`, `obtener_serie`, `comparar` and `resumen_territorio` (MCP.5, #264). It completes short ids only with `INE-2023/`, has fixed level labels and name-search levels, and reads only `pertenece_a` correspondences.

**Rules from the research** (`fuentes/05-criminalidad.md` in the claude.ai project):

*Counting*
- Rapiña counts **include attempts**, as the official figures do. Homicides count victims; every other crime counts events.
- MI revises past years in every update. A new file replaces all years, and the report says what changed (AC-C7).

*Prisons*
- In homicides, DEPARTAMENTO can be "CENTROS CARCELARIOS" (210 rows; 16 in 2024).
- These rows count for país only: no department and no seccional.

*Seccionales*
- 99,3 % of the 2025 events match a polygon.
- The rows that do not match stay in their department only:
  - PREFECTURA and POLICÍA MARÍTIMA;
  - SIN CLASIFICAR and SIN DATO;
  - two seccionales abolished around 2016: Paysandú 13 and Treinta y Tres 11.
- The source writes "TACUEREMBO" for Tacuarembó.

*Barrios*
- BARRIO_MONTEVIDEO uses the 62 INE 2011 barrios plus "SIN CLASIFICAR".
- The match to our `barrio_mvd` (INE 2023, 63 polygons) goes through a reviewed table, `fuentes/mi_barrios_ine2023.csv`.
- Homicides have no barrio.

*File size*
- The 383 MB CSV cannot be a test fixture. Unit tests use a small fixture cut by a script.
- The AC-C13 golden values are checked against the full raw file in the data workflow, and in a test marked `slow`.

**Control values (capture of 2026-10-20):**
- **Homicidios:** país 383 (2024) / 376 (2025); Montevideo 233 / 211; prisons 16 (2024).
- **Rapiñas:** país 17.492 (2024) / 15.656 (2025). By department in 2024: Montevideo 14.093, Canelones 1.912, Flores 8.
- **Other crimes, país:** hurtos 109.425 (2024); violencia doméstica 40.733 (2025); lesiones 11.700 (2025); abigeatos 977 (2025).

## Goal

The topic "Seguridad" shows, by year from 2013 to the last complete year:
- **counts and rates per 100.000** of homicides, rapiñas, hurtos, violencia doméstica, lesiones and abigeatos;
- **by** país, departamento and seccional policial, and by barrio of Montevideo (all crimes except homicides);
- **in** the map, the fichas, the CSV downloads and the MCP server.

**Order:**
- F5.1 first.
- F5.2, F5.3, F5.4 and F5.5 after F5.1, in parallel.
- F5.3b after F5.3.
- F5.6 after F5.3, F5.4 and F5.5.
- F5.7 after F5.6.
- F5.8 after F5.7.
- F5.9 after F5.3b and F5.6 (M11 is already merged).
- F5.10 after F5.9.
- F5.11 after F5.3b and F5.6. Its `resumen_territorio` part waits for MCP.5 (#264).

## Stories

### F5.1 — Explore, fixtures and registry (spike, time-boxed)
Criteria: AC-C5 (registry part); open questions in the PR.

**Access**
1. From a GitHub Actions runner, check that catalogodatos.gub.uy and the INE population files can be downloaded. The workspace that did the research was blocked; CI may not be. If CI is blocked, stop and ask.

**Registry**
2. Write `fuentes/mi_delitos.yml` with `estado: en preparación`:
   - the CKAN `package_show` ids of both datasets, with resource ids, formats, `last_modified` and sizes;
   - license and citation;
   - the list of official national figures used for AC-C21: AECA 2025 and the preliminary reports, with their source URLs.

**Checks on the real files**
- Whether `CODIGODPTO` equals the INE department code (Montevideo = 01) for every seccional (D12).
- The total area of the 280 polygons, to confirm or correct the 175.300 km² of AC-C2 (the 19 INE departments measure 176.026 km²).
- The size of the compressed CSV (D10).

**Fixtures**
3. Commit a script that cuts small fixtures from the real files into `tests/fixtures/mi_delitos/`. The cut must keep:
   - every column and the original separators and encoding;
   - rows from 2025 and 2026, so the incomplete-year rule can be tested;
   - "CENTROS CARCELARIOS";
   - PREFECTURA, POLICÍA MARÍTIMA and SIN CLASIFICAR;
   - Paysandú 13;
   - at least 3 barrios plus "SIN CLASIFICAR";
   - a TENTATIVA = SI row.

   Also cut a reduced KML with about 6 seccionales, including one in Tacuarembó.

**Barrio mapping**
4. Write `fuentes/mi_barrios_ine2023.csv`: MI barrio name → INE 2023 `barrio_mvd` code. Use the names, the INE codificador de barrios and the 2011–2023 correspondence table (it is not in the repo yet). List in the PR every name that is not an exact match, and every INE 2023 barrio with no MI name. INE 2023 has 63 codes, but `1000000` ("N/a", 0,24 km²) has no population, so the comparison is 62 vs 62.

**Population sources**
5. Inventory the INE files: the intercensal estimates by department and year (2013–2023) and the projections by department (2024–2045). Record URLs, sheet names, layout and the population at 30 June. Add them to the registry as a second source.

Done when the registry, fixtures, scripts and barrio table are committed, and the PR lists open questions: unmatched barrios, CI access, population file layout, department codes and total area.

### F5.2 — Crime rules in SYSTEM.md and the catalogue
Criteria: none of their own (documentation); prepares AC-C1, AC-C14.
- Copy "Context and decisions" into `docs/SYSTEM.md`:
  - §3: the `seccional_policial` level, its id `MI-2025/seccional_policial/<CODIGOSECC>` and its parent rule (D12);
  - §4: counts grouped by the observatory from MI records are published values (D5); prisons, unmatched rows, revisions, complete years;
  - §5: the new `correspondencias.tipo = interseca` with `peso` (never read as containment), and the second geography (D6);
  - §9: the sources.
- This PR touches `docs/SYSTEM.md` §4, so it waits for the maintainer.
- Add the `seccional_policial` entry to `NIVELES_CATALOGO` in `pipeline/web.py`, with `en_mapa: False` until F5.3 ships the layer. The M11 comment already reserves its place between municipio and sección.

### F5.3 — The `seccional_policial` level
Criteria: AC-C1, AC-C2, AC-C3, AC-C4, AC-C4b.
- New module `pipeline/mi_seccionales.py`, its own geography script (D6):
  - reads the KML from the raw capture;
  - parses the attributes from each placemark's description table: DEPARTAMEN, SECCION, CODIGODPTO, CODIGOSECC, NOMBRE_1;
  - fixes "TACUEREMBO";
  - builds the territories with id, name and parent as in AC-C1 (parent by name, D12), and `version_geo = MI-2025`;
  - adds its rows to `territorios.parquet` and `correspondencias.parquet` after the Censo script. `pipeline/correr.py` runs it again whenever the Censo geography was rewritten, so the seccionales never disappear (AC-C4b). The Censo's expected-level check (`pipeline/esperado/ine_2023_completo.yml`) and its report table look only at `version_geo = INE-2023`.
- **Geometry:**
  - make it valid;
  - add it to `GRUPOS_COBERTURA` and `GEOJSON`, with the tolerance of `seccion`, so it is simplified with `coverage_simplify`;
  - add it to `PMTILES_MINZOOM` at 0;
  - set `en_mapa: True` in the catalogue.
- **Checks:**
  - total area 175.300 km² ± 2 %;
  - *(warning only)* seccionales with less than 95 % of their area inside the parent INE department.
- **Correspondences:** `correspondencias` seccional ↔ segmento, `tipo = interseca`, `peso` = the share of the segment's area that lies inside the seccional (AC-C4). Compute it in an equal-area projection, as `territorios_2023.py` does for areas (`PROYECCION_AREAS`). Also seccional ↔ sección and seccional ↔ barrio, for the MCP overlaps (D14).
- **Export (`pipeline/web.py`):**
  - `niveles.json` gets a `version_geo` for every level (D7);
  - the per-level downloads include `seccional_policial`, described as MI geometry;
  - the map attribution adds "Seccionales: Ministerio del Interior";
  - update the fixed level lists in tests (`tests/test_web.py`, the id regex in `tests/test_territorios.py`).
- The search index and the fichas JSON come from the existing exporters. The app needs F5.3b before the level can be shown.

### F5.3b — App without a fixed INE-2023 prefix
Criteria: AC-C30, AC-C31, AC-N13.
- Build territory ids from the level's `version_geo` in `niveles.json`: `Mapa.svelte` (painting and selection), `routes/+page.svelte`, the side panel. URLs stay `nivel/codigo`.
- Add `seccional_policial` ("Seccional policial") to `NOMBRE_NIVEL`, the `Nivel` type and `esNivel` (`app/src/lib/datos.ts`), so its ficha and panel load.
- Search (`app/src/lib/busqueda.ts`): seccionales by name ("Seccional 10 Montevideo"); a bare 4-digit number stays a sección censal.
- Labels: "Código MI" or "Código INE" by level (ficha header, panel, citation).
- `fuentes.ts` (`FINURA`), `fichas/+page.server.ts`, the downloads page and the ficha's "Dentro del departamento", which gets a "Seccionales" tab (D13).
- Framing: like Sección (D13); no change expected, check it.
- Test with a fixture seccional (AC-C30). Run `revisar-ui`.

### F5.4 — Yearly population by department (INE revisión 2025)
Criteria: AC-C14 (population input).
- **Two sources, two indicators** (maintainer's answer in #308): `ine_poblacion_estimaciones_rev2025` and `ine_poblacion_proyecciones_rev2025`, each with its own `archivo_original` (fetched by `scripts/conseguir_originales.py` from `crudos` or `url_descarga`; no workflow change), `estado: en preparación` and `cargar: true`.
- New module `pipeline/ine_poblacion.py`, used by both sources, keeping the raw files unchanged:
  - `pob_estimada_30jun` from the intercensal estimates, every published year (1996–2023);
  - `pob_proyectada_30jun` from the projections, only up to the current year: future years enter as they arrive;
  - personas, `tema = Población`, `tipo_periodo = anio`, for país and the 19 departments, stored as published (with decimals).
- **Checks:**
  - the departments add up to país ± 1 per year;
  - 2023 is close to the Censo 2023 total (3.499.451), with a warning if it differs by more than 2 %.
- Both indicators go in `fuera_del_mapa` of `fuentes/mapa/indicadores.yml` (D9): it is seen in fichas, CSV and MCP, not on the map. Without that entry `web.py` stops.

### F5.5 — Parser and yearly grouping
Criteria: AC-C6, AC-C9, AC-C10, AC-C11, AC-C12, AC-C13.
- New module `pipeline/mi_delitos.py` with pure functions over the raw files, using duckdb with `read_csv` streaming. They return yearly counts by indicator × territory:
  - homicides: separator `,`;
  - other crimes: separator `;`.
- **Rules:**
  - **Year:** from FECHA (`DD.MM.AAAA`), checked against AÑO.
  - **Complete years only:** AC-C10.
  - **Indicators:** the six of AC-C11; *denuncias* counts include attempts.
  - **Territories:** AC-C12. Department names are matched in normalized form; seccionales are matched by (DEPTO, number) to the F5.3 codes; barrios through `fuentes/mi_barrios_ine2023.csv`. An unknown department or barrio name fails the run.
  - **Unmatched rows** are counted by type, for the report.
- **Zeros:** a department with no cases in a year gets 0, not a missing value (AC-C20).
- **Counts** are published values: `es_derivado = false`, with the note "agregado por el observatorio a partir de los registros del MI" (D5).
- **Tests:**
  - unit tests on the F5.1 fixtures;
  - AC-C13 golden values on the full file, in a test gated on `OBS_DATOS=completo` (it runs in the data workflow with no workflow change);
  - peak memory under 1 GB on the full file (AC-C6), measured in that same test.

### F5.6 — Capture, load and rates
Criteria: AC-C5, AC-C7, AC-C8, AC-C14, AC-C15, AC-C16.
- **Capture:** a new downloader, since `ech_ingresos_captura.capturar` only takes xlsx, holds the file in memory and stops at 100 MB.
  - Resource URLs come from CKAN `package_show` and are never built by hand.
  - Downloads are streamed to disk.
  - Each raw file is saved in `datos/crudo/mi_delitos/` and uploaded to `crudos` with `scripts/crudos_carpeta.py`. Files over 100 MB go compressed (`.csv.gz`) with the sha256 of the original and of the compressed file (D10).
  - `last_modified` goes in `datos/crudo/mi_delitos/capturas.json` (D11).
  - Capture rows use `pipeline/comun/capturas.py` (`nueva_captura`, `Historial`).
- **Revisions:** a changed file makes a new `vigente` capture that replaces all years; the report summarizes the revisions (AC-C7).
- **Errors:** a download error is not fatal, and the last good capture stays (AC-C8).
- **Rates:** `<indicador>_tasa` per 100.000, `es_derivado = true`, with `formula` and population source.
  - País and departamento use F5.4 for the same year: `pob_estimada_30jun` up to 2023, `pob_proyectada_30jun` from 2024. The país homicide rate includes prisons; department rates do not.
  - Barrio uses `POB_TOT_23`.
  - Seccional uses Σ(segment `POB_TOT_23` × `peso`), with `es_estimado = true`.
  - No rate under 1.000 inhabitants.
- **Test:** país homicide rate 2025 = 376 / population 2025 × 100.000, on the fixture (AC-C16).

### F5.7 — Quality checks and report
Criteria: AC-C17 … AC-C22.

**Checks**
- **Sums:**
  - departments (+ prisons for homicides) = país;
  - seccionales + unmatched rows = department;
  - barrios + SIN CLASIFICAR = Montevideo.
- **Values:**
  - counts and rates are ≥ 0;
  - every department has every complete year since 2013.
- **Official figures** *(warning only)*: país values compared with the registry list (AC-C21), listing differences over 1 %.

**Report**
- `reporte_validacion.md` gets a "Seguridad" section (AC-C22).

### F5.8 — Automation
Criteria: AC-C23.
- The weekly data workflow checks CKAN `metadata_modified` for both datasets and downloads only on change.
- A newly complete year is loaded with no human step, and the report says which year was added.
- A change in the seccionales layer (new `version_geo`) is **not** loaded automatically: the run opens an issue labelled `necesita-humano`.
- PRs that change workflows wait for the maintainer.

### F5.9 — Map: topic "Seguridad"
Criteria: AC-C24, AC-C28 (map part).
- **Topic:** add "Seguridad" to `TEMAS` in `app/src/lib/mapa/estado.ts` and to `ORDEN_TEMAS` in `pipeline/web.py`, in the same position in both. Also update the topic lists in `app/e2e/fichas.e2e.ts`.
- **Indicator registry:** add the six crimes to `fuentes/mapa/indicadores.yml` (M12 contract, AC-V34/AC-V35). The family key is the rate (`<indicador>_tasa`) with its `nombre_corto`; the count is its breakdown with `apertura: {"Medida": "Cantidad"}` (D8).
- **Default indicator:** the homicide rate, in `INDICADOR_POR_DEFECTO` (`app/src/lib/mapa/estado.ts`), not in the YAML.
- **Levels:** they come from M11 with no selector change.
  - Homicides: Departamento · Seccional.
  - The other crimes: Departamento · Seccional · Barrio.
- **Panel:** in "Más de Seguridad en <territorio>" (D-M12.3), the other crimes' rates for the same territory and year. The panel shows at most 3 rows, with the count of the same crime first; that limit is kept.
- **Review:** run the `revisar-ui` skill before the PR. Screenshots at 1440 and 390: the map at departamento, at seccional (whole country) and at barrio.

### F5.10 — Fichas, labels and downloads
Criteria: AC-C25, AC-C26, AC-C27, AC-C28 (fichas), AC-C29, AC-C32.
- **Section:** add a "Seguridad" section to `app/src/lib/ficha/logica.ts` (`{ id: 'seguridad', titulo: 'Seguridad', temas: ['Seguridad'] }`) for país, departamento, seccional and barrio.
  - It follows D-M12.4: cards with the value, the written change from the previous year and the país total, then the detail chart and table. Those cards existed only for education (`EducacionFicha.svelte`, replaced in M14.4a, #371, by one chart with selects); reuse `cambioCuadro` and `GraficoCuadro.svelte` and write the six-crime table (AC-C25) as new code.
  - The país ficha shows homicides in prisons as a separate line.
  - "Más datos en los niveles que contienen" lists every parent value of period `2023`; limit it to census values so crime does not appear there (AC-C32).
  - The seccional ficha links to its department.
- **Labels and notes** as in AC-C26, with the source once per section. They are written in plain language and checked with `revisar-ui`.
- **Other levels:** section, segment, locality and CCZ fichas show the AC-C27 message and link to their department. Today the text is generic ("<tema>: se publica por <nivel>") with a special case for Educación (`textoEnPadre` in `logica.ts`); Seguridad needs its own case, and the e2e test in `fichas.e2e.ts` changes with it.
- **Downloads:** CSV rows carry `tipo_periodo`, unit, `es_derivado` and `es_estimado` (AC-C29). Those columns already exist in `COLUMNAS_CSV` (`pipeline/web.py`, `app/src/lib/csv.ts`); add the test.

### F5.11 — MCP server: seccionales and overlaps
Criteria: AC-C33, AC-C34, AC-C35, AC-C36.
- **New level** (`servidor_mcp/observatorio_mcp/busqueda.py`, `valores.py`, `servidor.py`):
  - `ETIQUETA` "Seccional policial", `ORDEN_NIVEL` and `POR_NOMBRE`, so "Seccional 10 Montevideo" is found by name;
  - a short id is completed with the level's `version_geo`, not with `INE-2023/`;
  - descriptions, instructions and `observatorio://reglas` stop calling every code an INE code (AC-C36).
- **Overlaps (D14):** when a crime indicator has no value for a sección, segmento or barrio, `sin_dato` adds `seccionales_que_se_superponen`: each with id, name and share of area from `correspondencias` (`interseca`), labelled "se superpone, no contiene". Nothing is summed or apportioned, and overlaps never go into `territorios_que_lo_contienen`.
- **`otros_niveles`** ordered from the nearest level to the coarsest, using the level catalogue, instead of alphabetically.
- **Flags:** rates `calculado` with formula, seccional rates `es_estimado`, counts not `calculado`, and the population source in the note (AC-C35).
- **`resumen_territorio`** (MCP.5, #264): when it is built, it lists the overlapping seccionales the same way. If MCP.5 is merged first, this story adds them; otherwise MCP.5 includes them.
- Point (lat, lon) → territory stays out of scope (as in `docs/PLAN_mcp.md`).

## Out of scope (a later decision)
- Crimes that only exist in the Anuario AECA PDF (estafas, delitos sexuales, extorsiones…).
- The ECH victimization module (INE, from 2024): its own plan since 2026-12-24, `docs/PLAN_victimizacion.md` (#425).
- Breakdowns by victim type, weapon or place.
- Historical seccional boundaries.