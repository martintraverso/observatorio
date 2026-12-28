# Observatorio Uruguay — Plan F6: Poverty (ECH)

Read `docs/SYSTEM.md` (data rules §4, rule 7) and `docs/ACCEPTANCE_CRITERIA_pobreza.md` (AC-PB1…AC-PB30) first. One story per PR; list the AC-PB IDs in each PR. Stories are compatible with `/tomar-tarea` and `/trabajar`.

## Context and decisions

**Maintainer's decisions (2026-12-19):**
- **D-PB.1 Region published, department computed.** By region (país, Montevideo, Interior, localities of 5,000 or more, small localities and rural areas) the observatory loads what INE publishes, with its margin of error. By department it computes poverty from the ECH microdata (rule 7, like F3.9 income), with its margin and the label «calculado por el observatorio». INE's department map is only a check. The municipalities of Montevideo are not computed (the sample is too small).
- **D-PB.2 Series start decided after a spike.** F6.1 inventories the annual reports 2016–2025 (LP 2017 method). The maintainer then picks the first year. (The spike found LP 2017 only from the 2024 report.)
  - *Decided 2026-12-21 (#431), after the spike (`docs/investigacion/ine_pobreza.md`):* the series starts in **2015**.
  - 2015–2023 come from the comparison series of the 2024 report, Cuadros 7 and 8:
    - only the LP 2017 column;
    - LI and LP, persons and households, país, Montevideo and Interior;
    - no margin and no breakdowns.
    - Their capture is the 2024 report: years loaded from another year's report, like the D4 exception of education.
  - 2024–2025 come from the full reports. Where the 2025 report republishes 2024 (its Cuadro 1, país), that value and its margin are the ones in force. Montevideo, the Interior and the breakdowns of 2024 come from the 2024 report.
  - The reports 2016–2023 (LP 2006 method) are not captured: the registry has only the 2024 and 2025 reports.
- **D-PB.3 Content.** Incidence of poverty and extreme poverty (indigencia), for persons and households. Also the country-only breakdowns of the report (age group, ethnic-racial ancestry, sex of the household head, the last one also by region) in the país ficha and downloads, and the per-capita poverty and extreme-poverty lines in pesos (Montevideo, Interior) in the region fichas.
- **D-PB.4 Poverty lines (decided 2026-12-21, #431).**
  - The region fichas show both tenures, renters and non-renters, as INE publishes them.
  - The lines are stored by the month of the XLS, which is INE's series.
  - The report's table of monthly lines (Cuadro 8 in 2025, Cuadro 10 in 2024) is only a check. Its month *m* is the XLS month *m − 1*. A tolerance is needed: in 2024 the CBNA of renters in the Interior differs by about 9 pesos.
- **D-PB.5 Where the computed values go (decided 2026-12-22, #432).** The department values computed from the microdata (F6.5) get a sibling source, `fuentes/ine_ech_microdatos_pobreza.yml`, «en preparación» until F6.8. `ine_ech_microdatos` (income, active) does not change. The check against INE's Mapa 1 stays as AC-PB22 says: another class is a warning, two classes away stops the year.

**What INE publishes (research of 2026-12-19, files read directly):**
- *Estimación de la pobreza por el método del ingreso. Año 2025* (published 2026-04-20), an HTML report: https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/HTML/ECH/Pobreza/2025/Informe%20pobreza%20Anual-2025.html. It is linked from https://www.gub.uy/instituto-nacional-estadistica/comunicacion/publicaciones/estimacion-pobreza-metodo-del-ingreso-ano-2025. Its tables are HTML (`<table>`):
  - Cuadro 1: persons and households under the poverty line (LP) and the extreme-poverty line (LI), país, 2024 and 2025, with the 95 % margin in parentheses.
  - Cuadros 2 and 6: poverty and extreme poverty, persons and households, by region (país, Montevideo, Interior, localities of 5,000 or more, smaller and rural).
  - Cuadros 3 and 4: persons, by age group and by ancestry, país, with margin.
  - Cuadro 5: households, by sex of the head, país, Montevideo and Interior.
  - Cuadros 7 and 8: the poverty line by household size and tenure; the per-capita lines by month.
  - Cuadros 9 and 10: households and persons by region, with the 95 % margin.
  - **Mapa 1** (households by department) and **Mapa 2** (households by municipality of Montevideo) are PNG images with 3 classes («Hasta 8,9 %», «9,0 % – 14,9 %», «15,0 % – 23,9 %»), without numbers.
- The page https://www.gub.uy/instituto-nacional-estadistica/datos-y-estadisticas/estadisticas/pobreza has only the lines: `CBA_LP_LI M2017.xls` (LP 2017, per capita, Montevideo and Interior, monthly since January 2016) and `CBA_LP_LI M.xls` (LP 2006). It has no incidence series.
- Earlier annual reports: one per year, some HTML and some PDF (2020 is a PDF). F6.1 lists them.
- There are also half-year reports (e.g. «Primer semestre 2025»). They are out of scope: the observatory loads years.
- `docs/PLAN_ingresos.md` notes that MIDES publishes a department poverty series up to 2023 with INE's 2006 method. It is not used.

**Rules for this source:**
- Values stored exactly as published (one decimal, percent). The margin of error INE publishes is stored with its value (`margen_error_95`), as with the computed income.
- Only the LP 2017 method. LP 2006 figures, which INE publishes alongside for comparison, are never loaded.
- A revised report is a new capture whose values replace earlier ones for the same year (`vigente`), with a change summary in the report.
- Poverty is never summed or averaged across territories (§4): the Interior is what INE publishes, never computed from the departments.

## Goal

INE's official poverty incidence by region, yearly, and the observatory's department estimate from the ECH microdata, in the database and the app (map, fichas, downloads, MCP). Criteria: `docs/ACCEPTANCE_CRITERIA_pobreza.md`.

**Order:** F6.1 first. F6.2–F6.4 (published data) after F6.1 and the maintainer's choice of first year. F6.5 (department) needs a year of microdata, captured by hand (AC-I31). F6.7 (app) after F6.3 and F6.5. F6.8 activates the source.

### F6.1 — Explore reports and lines (spike, time-boxed; the microdata step moved to F6.5)
1. List INE's annual poverty reports 2016–2025: URL (taken from the INE pages, never built), format (HTML or PDF), publication date and sha256. For each: which tables, which regions, whether it has margins, and the method (LP 2017; with or without the 2006 comparison).
2. Check that the tables keep the same layout and meaning across years, and list every change.
3. Read `CBA_LP_LI M2017.xls`: sheets, rows, units, last month.
4. ~~With the 2025 microdata: find INE's poverty variables and reproduce país, Montevideo and Interior.~~ Moved to F6.5 (maintainer, 2026-12-21, #431): the microdata were not on the machine.
5. Write `docs/investigacion/ine_pobreza.md` with all of the above, and save fixtures in `tests/fixtures/ine_pobreza/` (the 2025 report and one older report, and the lines file, cut by a committed script if large).

Done when: inventory, fixtures and script committed; the PR lists the options for the first year (with the format each year would need) for the maintainer. (The microdata reproduction is part of F6.5.)

### F6.2 — Rules and registry
1. Copy «Context and decisions» to `docs/SYSTEM.md` (§9 sources and §8 app; §4 does not change: rule 7 already covers computed values).
2. `fuentes/ine_ech_pobreza.yml` (AC-PB1) with `estado: en preparación`, and the indicator catalogue: incidence × {persons, households} × {poverty, extreme poverty}, the country breakdowns and the lines.

*Done in #432 (2026-12-22):* the registry lists the 2024 and 2025 reports, the lines file, the column → territory map of both years and the catalogue (`indicadores`). It has no `cargar` or `script` yet: F6.3 adds them.

### F6.3 — Parser and load of the published tables
`pipeline/ine_pobreza.py`: a pure function `parsear_informe(html_bytes, anio) -> DataFrame` (no network) reading the tables by their titles, not by position (AC-PB5…AC-PB9). It also reads the 2015–2023 LP 2017 series of the 2024 report (D-PB.2). Capture from the registry URLs (AC-PB2…AC-PB4), load through `pipeline/comun/`. Golden tests with the 2025 values (AC-PB10).

*Split in #433 (2026-12-23):* F6.3a (#463) is the parser of the 2024 and 2025 reports (AC-PB5…AC-PB10). F6.3b (#464) is the capture and load of the reports and of the lines of F6.4 (AC-PB2…AC-PB4).

*F6.3a done in #463 (2026-12-23):* `pipeline/ine_pobreza.py`.
- `parsear_informe` finds the tables by their `<caption>`, whatever their number.
- `vigentes` joins the reports: the later report wins, and a change is a warning.
- A value repeated in two tables must match. A margin that differs between tables is a warning: in 2024, persons under the LP for the country is 0.9 in Cuadro 1 and 1.0 in Cuadro 12, and the first table's margin is kept.
- The output carries `margen_error_95`, `dimension` and `categoria`. How the published margin is stored is decided in F6.3b (#464), since `observaciones` has no margin column.

*#464 split (2026-12-24):* the maintainer chose a new table for published margins. F6.3b1 (#478) adds it; F6.3b2 (#479) is the capture and load.

*F6.3b1 done in #478 (2026-12-24):* `margenes(indicador, territorio_id, periodo, margen_error_95, captura_id)`.
- A source writes it with `escribir_fuente(..., margenes=...)`. `combinar` joins it and writes it to the DuckDB. It stops on a margin without its value in the same capture, a repeated or negative margin, or a margin of a computed indicator.
- `web.py` joins these margins with those of `calculos`. The CSV, the fichas and `valores/<nivel>.json` carry them, without a method and without marking the value as computed. The app CSV does the same.
- The release publishes `margenes.parquet`. A release without it still loads, and Actions rebuilds it from the DuckDB.
- *F6.7c done in #486 (2026-12-28):* `obtener_valores`, `obtener_serie` and `comparar` return INE's margin (`margenes`) and the computed one (`calculos`) in `margen_error_95`. A department without INE's figure says so and points to the Interior, without its value; one without a computed value gives the precision rule. The downloads already carried both margins; now a test checks it.

*F6.3b2 done in #479 (2026-12-28):* `pipeline/ine_pobreza_captura.py` and `pipeline/ine_pobreza_cargar.py`.
- **Capture.** The two reports and the lines spreadsheet go to `datos/crudo/ine_pobreza/` (`informe_<año>.html`, `lineas.xls`), only from the registry URLs, with the income capture by sha256.
- **Breakdowns.** Each one is an indicator of its measure (e.g. `pobreza_personas_edad_0_5`), as in education and crime. The registry maps INE's category to the code (`aperturas` → `categorias`), and a category that is not there stops the load.
- **A file that cannot be read** is reported and not loaded; the others are (AC-PB8). If it already had published values, the load stops and they stay as they were.
- **Lines check (D-PB.4).** `lineas_del_informe` reads the report's monthly table, one month shifted, and compares the CBA and both CBT with the spreadsheet. The tolerance is 1 peso, since the report rounds to the unit: the 9-peso difference of 2024 is in the CBNA, which is not loaded. With the real files there are no differences.
- **`cargar: true`.** `scripts/conseguir_originales.py` needs `ine_pobreza` in the release `crudos`: the originals are uploaded before the merge. The weekly capture came with F6.6 (#436).
- **Real load:** 962 values (176 of incidence for 2015–2025, 786 of lines from 2016-01 to 2026-11) and 40 margins.

### F6.4 — Poverty lines
Parser and load of `CBA_LP_LI M2017.xls` (monthly, Montevideo and Interior, both tenures, by the XLS month: D-PB.4; AC-PB11, AC-PB12).

*Done in #434 (2026-12-23):* `pipeline/ine_pobreza_lineas.py` (`parsear_lineas`, a pure function) and the `mes` period in `pipeline/comun/periodos.py`. The CBNA is not loaded, because the poverty line is the CBT. The lines are wired into the source's capture and load in F6.3b (#464), together with the reports, since a source has one script.

### F6.5 — Poverty by department, computed from the microdata
First, with the 2025 microdata (in `datos/crudo/ech_microdatos/`, not committed): find the variables INE uses for poverty (poverty line of the household, income concept, any `pobre`-like flag), reproduce país, Montevideo and Interior for 2025 (persons and households) with `W_ANO`, compare with Cuadros 9 and 10 (AC-PB18, AC-PB19), and add the result to `docs/investigacion/ine_pobreza.md`. This step moved here from F6.1 (#431).

The values go in the sibling source `fuentes/ine_ech_microdatos_pobreza.yml` (D-PB.5), with the method (AC-PB18) and the transcribed Mapa 1 classes (AC-PB22).

Then, in the microdata pipeline (`pipeline/ech_microdatos.py`): poverty incidence of persons and households for the 19 departments, with the same method and checks as F3.9 (AC-PB17…AC-PB24). Extreme poverty only where it passes the precision threshold.

*Split in #435 (2026-12-23):* F6.5a (#466) is the local computation and its aggregate file (AC-PB18, PB19, PB20, PB21, PB23). F6.5b (#467) is the source, the load and the Mapa 1 check (AC-PB17, PB20, PB22, PB24).

*F6.5a done in #466 (2026-12-23):* `scripts/ech_microdatos_pobreza_calcular.py` writes `fuentes/calculados/ech_pobreza_departamentos_2025.csv`. The input is the 2025 base, which the maintainer downloaded on 2026-12-23.
- **Method found:** INE's flags `pobre17` and `indig17` are exactly `YDA_SVL < lp_17` and `YDA_SVL < li_17` for every household. `YDA_SVL` is the household income without imputed rent; `lp_17` and `li_17` are the household's lines. The script recomputes them and stops if they differ.
- **Weights and units:** `W_ANO` is the same for every member of a household. Persons are counted as the members of each household, which gives the same figure as averaging over the person rows.
- **Check against INE:** the country, Montevideo, the Interior and its two areas reproduce Cuadros 9 and 10, for persons and households, to the published decimal (e.g. persons 16.62 vs 16.6, Montevideo 18.68 vs 18.7). They fall inside INE's margin.
- **Precision:** the margin follows AC-I27, and for Montevideo it is 1.04 against INE's 1.3. That is consistent with it being a lower bound, because the public base has no PSU.
- **What gets published:** 31 values pass the CV ≤ 15 % threshold.
  - Extreme poverty passes only for Montevideo.
  - Departments 06, 07, 09 and 16 have no value at all.
  - Department 08 has only households, and 19 has persons and households with CV 14 %.
- The method goes into the source registry in F6.5b (#467), together with the source.

*F6.5b done in #467 (2026-12-23):*
- **Source.** `fuentes/ine_ech_microdatos_pobreza.yml` is `activa` since F6.8 (#438). It has the method (AC-PB18) and, under `mapa`, the class of each department in Mapa 1 of 2025.
- **Mapa 1 transcription.** Done by hand from the image in the 2025 report (sha256 `ffeda08d…`), using the map's geography. The 15 departments with a computed household value fall in their class.
- **Load.** `pipeline/ech_microdatos_pobreza.py` uses the income loader, now parametrized by source (`ech_microdatos.Calculo`). Its control is `control_mapa` (AC-PB22): another class is a warning, written to the capture's history; two classes away, the year is not loaded.

### F6.6 — Quality checks, report and automation
AC-PB13…AC-PB16 as pipeline checks; poverty section in `reporte_validacion.md`; the weekly data workflow includes the source (AC-PB25). A PR that changes workflows waits for the maintainer.

*Done in #436 (2026-12-28):*
- **Checks.** `pipeline/ine_pobreza_controles.py` has AC-PB13…PB15. A failure stops the load and nothing changes, as in income.
- **Report.** The poverty section has, per file, its status and periods, the changes, the checks, and the latest values per territory (incidence with its margin, and the lines of the last month).
- **Weekly run.** `datos.yml` captures the reports and the lines spreadsheet and uploads what is new to `crudos`.
- **New reports.** `pipeline/ine_pobreza_novedades.py` reads the first two pages of INE's Pobreza topic, because the general publications list only shows the last ten of any topic. It names in the run summary a new annual report, or the last one if its page links another file. It never loads them, and half-year reports are left out.

### F6.7 — App
- Map: a topic for poverty. The list offers persons and households under the poverty line. By department they are the computed values; by region, the regional comparison as in Ingresos (AC-I20).
- Fichas: país with the country breakdowns, region with the lines, department with the computed values.
- Downloads and MCP.

The topic name and its place in the topic pills are decided in this story with the maintainer (AC-PB26…AC-PB29). Run `/revisar-ui`.

*Maintainer's answers in #437 (2026-12-28):* its own topic, «Pobreza», after Ingresos; and its own ficha section, «Pobreza», after «Trabajo e ingresos». Split into F6.7a map (#484), F6.7b fichas (#485) and F6.7c MCP and downloads (#486).

*F6.7a done in #484 (2026-12-28):* the topic offers four items, INE's two first. They show the regional comparison, now with the published margin. The two computed ones draw the departments, and a department left out by AC-PB21 says why it has no value. The topic is hidden while it has no indicators, so nothing changes on the site until F6.8. F6.8 also needs `cargar: true` in `fuentes/ine_ech_microdatos_pobreza.yml`, and both sources change to `activa` together (a test checks it, #485).

*F6.7b done in #485 (2026-12-28):* the «Pobreza» section goes after «Trabajo e ingresos», only where there is something to show.
- **País, Montevideo and the regions** show INE's four incidences, the breakdowns and the lines. The series since 2015 is folded.
- **The other departments** show the computed values, with INE's Interior as reference. `web.py` adds that figure as `region.referencias`, only when computed poverty is loaded.
- **A department with no value** says why and names the Interior's figure without taking it.

### F6.8 — Activate the source
*Prepared in #438 (2026-12-28), with the maintainer's OK:* both sources are `activa`. With more than three sources, the ficha's list is collapsed (AC-V18).

`estado: activa` when F6.3–F6.7 are merged and the maintainer agrees (AC-PB30).

## Out of scope
Half-year reports; LP 2006; the municipalities of Montevideo; poverty by department as INE's map classes (an interval is not a value: §4); MIDES series; inequality (Gini) and other distribution indicators, which are a separate decision.
