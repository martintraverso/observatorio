# Observatorio Uruguay — Plan F3: Income by region (ECH)

Read `docs/SYSTEM.md` (data rules §4) and `docs/ACCEPTANCE_CRITERIA_ingresos.md` (AC-I1…I25) first. One story per PR; list the AC-I IDs in each PR. Stories are compatible with `/tomar-tarea` and `/trabajar`.

## Context and decisions (to be copied into `docs/SYSTEM.md` in F3.2)

**New level `region`** (decided by the maintainer on 2026-11-19): 3 territories without geometry — `INE-2023/region/interior` ("Interior del país"), `INE-2023/region/interior-5000` ("Interior: localidades de 5.000 o más habitantes"), `INE-2023/region/interior-menores` ("Interior: localidades pequeñas y zonas rurales"); parent `pais/UY`. They are the areas in which INE publishes ECH income series. `geometry` and `area_km2` are NULL; they are never drawn on the map and are skipped by geometry checks and exports, but appear in search, fichas and downloads. Relations in `correspondencias` (relation only, nothing is summed): `interior-5000` and `interior-menores` → `interior`; the 18 departments other than 01 → `interior`; `interior` → `pais`. Montevideo is `departamento/01`; total país is `pais/UY`.

**Income rules:** values stored exactly as published (full precision); the price base is part of the indicator (current pesos and pesos of January 2005 are different indicators; the observatory never deflates or converts); quarterly rows are `tipo_periodo = trimestre`, yearly totals `anio`; a changed file is a new capture whose values replace earlier ones for the same period (`vigente`), with a change summary in the report.

**No department income:** INE publishes no current official income or poverty figure by department (its 2025 poverty report has tables only by region; the department map is an image). MIDES publishes department series to 2023, but its income series looks mislabelled (values not consistent with current pesos) and its poverty series uses INE's 2006 method. Department income, if ever added, must be computed from ECH microdata and labelled "calculado por el observatorio" (F3.9, rule 7, approved on 2026-12-06).

## Goal

Goal: INE's official income series for total país, Montevideo and the Interior (and its split by locality size), quarterly since 2016, in the database and in the app. Criteria: `docs/ACCEPTANCE_CRITERIA_ingresos.md` (AC-I1…I25). Decided by the maintainer on 2026-11-19: add the level `region` (no geometry).

**Order:** F3.1–F3.6 (data) can start now; F3.7 (app) after F3.4. Do not start F3.9 without the maintainer.

**Sources (official INE only):**
- Page: https://www.gub.uy/instituto-nacional-estadistica/datos-y-estadisticas/estadisticas/series-historicas-ech-ingresos-personas-hogares
- Files: `https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/SERIES%20Y%20OTROS/ECH/Series%20hist%C3%B3ricas/Ingresos%20de%20las%20personas%20y%20los%20hogares/<archivo>.xlsx` (ECHING07…ECHING14, ECHINGRESOS2, ECHINGRESOS3, ECHINGRESOS_4, _6, _7, _8, _9). Some links on the page point to the folder `Ingresos%202024/` instead; take the URL from the page, do not assume.
- Note on the 2025 income concept: `https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/SERIES%20Y%20OTROS/ECH/Series%20hist%C3%B3ricas/Ingresos%202024/Nota%20aclaratoria%20a%20series.pdf`
- Quarterly reports "Ingresos de los hogares y de las personas" on the INE site (find the latest from the INE publications list; read it for the headline variant and the YDA change).

Findings from the research (2026-11-19, files read directly): one sheet per file; title in rows 1–3; two-row header ("Interior" split in Total / 5.000 o más / pequeñas y rurales); a year row before each block; rows "Enero - Marzo/16" … and "Total 2016"; full-precision numbers; footnotes at the end ("sujetas a revisión", "(1) Cifras actualizadas a noviembre 2026"). Medians link: 404.

### F3.1 — Explore and save fixtures (spike, time-boxed)
1. Download every xlsx linked on the page; record code, title, URL, HTTP status and sha256.
2. Save 3 small fixtures in `tests/fixtures/ech_ingresos/` (ECHING07, ECHING09, ECHINGRESOS2). If a file is large, cut it with a script that keeps the original layout.
3. Confirm from INE material: monthly vs. other reference period ("por mes"), the headline variant INE uses in its quarterly report, and whether the 2016– series were recomputed with YDA or are comparable across 2025. Write it down; do not assume.
4. Write `fuentes/ine_ech_ingresos_series.yml` (AC-I18), with `estado: en preparación` and `cargar: true`.

Done when: fixtures committed; registry written; open questions listed in the PR.

### F3.2 — Region level
Add `region` with its 3 territories and relations (AC-I1, AC-I2); exempt it from geometry checks and exports; include it in the search index (AC-I3). Copy the "Context and decisions" section above into `docs/SYSTEM.md` (§3 territorial model, §5 data model, §9 sources) in the same PR.

### F3.3 — Parser
`pipeline/ech_ingresos.py` with a pure function `parsear_serie(xlsx_bytes, codigo) -> DataFrame` (no network): column → territory (AC-I7), row → period (AC-I8), indicator per file (AC-I9), full precision (AC-I10). Golden tests (AC-I11).

### F3.4 — Capture and load
Download step reading URLs from the registry (AC-I4), errors reported but not fatal (AC-I5), revisions as new captures with a change summary (AC-I6), load through `pipeline/comun/`.

### F3.5 — Quality checks and report
AC-I12…I17 as pipeline checks; income section in `reporte_validacion.md` (files, status, periods, changes, latest values per territory).

### F3.6 — Automation
Weekly data workflow includes the income source (AC-I19). PRs that change workflows wait for the maintainer.

### F3.7 — App
Map notice + regional comparison (AC-I20); series in país, Montevideo and region fichas with variant and price-base selectors (AC-I21); links from other fichas (AC-I22); region ficha layout (AC-I23); labels and notes (AC-I24); CSV (AC-I25). Follow the M10 criteria (message styles, collapsible notes, chart ticks).

### F3.8 — Optional: more tables
Mean income of recipients by income source (ECHINGRESOS_4, _6–_9) and of the employed (total país); medians when INE fixes the link. Only if the maintainer asks.

### F3.9 — Income by department, computed from ECH microdata
**Decided by the maintainer on 2026-11-21:** compute department income from the ECH **annual** microdata, with survey weights and margins of error, labelled "calculado por el observatorio". Criteria AC-I26…AC-I33 and the data rule in `docs/SYSTEM.md` §4 (rule 7) were approved by the maintainer on 2026-12-06, after the F3.9a spike.

Findings of the spike (2026-11-21, INE microdata catalogue, edition 2025, `https://www4.ine.gub.uy/anda/index.php/catalog/779`):
- **Design supports it.** The annual sample has the 19 departments as estimation domains ("Cobertura geográfica: Anualmente … 4. Departamentos").
- **Variables.** Annual base (implantation file) with `dpto`, annual weight `W_ANO`, household income `YDA` / `YDA_SVL` (the concept INE uses since 2025), `HT13` (valor locativo), household and person ids (`ID`, `nper`). The headline variant (sin aguinaldo, sin valor locativo) has to be reproduced from these; to confirm against INE's own figures (AC-I28).
- **No design variables in the public base.** No stratum or primary sampling unit (UPM) appear in the DDI metadata, so design-based variances (Taylor linearisation) cannot be computed exactly. Margins of error have to be approximated (open question 2).
- **Terms of use.** The microdata "no serán redistribuidos … sin el consentimiento escrito del INE", are for aggregated information only, and "una copia electrónica de todos los informes y publicaciones … serán enviados al productor". They cannot go to the public release `crudos` (open question 1).
- **Access.** Downloading requires logging in to the catalogue (open question 3).
- **Years.** Annual editions 2016–2025 exist; the income concept changed in 2025 (YDA) and the 2016– series were recomputed by INE only in its published tables, not necessarily in older microdata (to check; AC-I30).

Decisions of the maintainer (2026-11-21):
1. **Storage:** the microdata are not kept in the repository or in releases; each run downloads them and keeps only URL, sha256 and download date.
2. **Margin of error:** an **approximation**, stated as such: simple-random-sample variance with the annual weights, inflated by a design effect that is written down with its source (e.g. derived from INE's published coefficients of variation). If INE later provides the design variables or replicate weights, the method is replaced. **Design effect (maintainer, 2026-12-06, after F3.9a):** Kish's design effect from the annual weights of each department, `n·Σw² / (Σw)²` with `W_ANO` (median 1.32 in 2025), source «calculado con los pesos `W_ANO` de la base anual de la ECH». It is a lower bound (the public base has no PSU), and the method notes say so.
3. **Download:** manual capture by the maintainer once a year (the catalogue requires a login).
4. **Copy to INE:** the maintainer sends it once the department figures are published.

Result of F3.9a (#159, 2026-12-06, ECH 2025 annual base; details in `docs/investigacion/ech_microdatos.md`, generated by `scripts/ech_microdatos_spike.py`):
- **Method reproduced.** Headline variant = `YDA_SVL` minus the household's aguinaldo (`g126_5` + `g134_5`); per cápita divides by `HT19`. INE's annual value is the mean of its four quarters, each with `W_TRI`: computed that way, total país, Montevideo and the Interior are within +0.1 % (Q1 2025 matches exactly).
- **AC-I28 passes with `W_ANO`** (the department method): total país −0.47 % (households) / −0.42 % (per cápita), Montevideo −0.80 % / −0.65 %.
- **AC-I30:** only 2025 onwards and bases with `YDA`/`YDA_SVL`; earlier years are rejected.
- **Sample:** 298 (Flores) to 9,015 (Montevideo) households per department. The base has no PSU; the design effect proposed for F3.9b is Kish's from the weights (median 1.32), a lower bound to confirm with the maintainer. The highest simple-random-sample CV of a department household mean is 3.9 %, so a 15 % threshold (AC-I29) would need a design effect of about 15.

Decisions of the maintainer (2026-12-06, #160): the computed values reach the published data through an aggregated file in the repo (`fuentes/calculados/`), loaded in CI by a pipeline source; method, margin, CV and households go in a new table `calculos` plus `indicadores.es_calculado` (`observaciones` does not change); a value with CV > 15 % is not published; only INE's two headline indicators are computed (`ing_hogar_medio_sagu_svl_calc`, `ing_pc_medio_sagu_svl_calc`). F3.9b is split into #334 (local computation), #335 (pipeline source and `calculos`) and #336 (CSV).

**Yearly procedure (F3.9b1, #334).** Download the year's annual base (implantation file) from INE's microdata catalogue to `datos/crudo/ech_microdatos/` (ignored by git), run the full pipeline so that `datos/salida/observaciones.parquet` has INE's annual ECHING10/14, then `python scripts/ech_microdatos_calcular.py datos/crudo/ech_microdatos/ECH_<año>_implantacion.csv --anio <año> --bajada <fecha> --url <catálogo>`. It writes `fuentes/calculados/ech_ingresos_departamentos_<año>.csv` (value, 95 % margin, CV, households, design effect, method, and the microdata URL, sha256 and download date) only if AC-I28 and AC-I30 pass, and leaves out values with CV > 15 % (AC-I29). The file goes in a PR. 2025: 38 values (19 departments × 2), highest CV 5.1 %.

Stories once approved: F3.9a spike with one year (reproduce INE's published Montevideo/Interior figures from microdata, AC-I28); F3.9b computation and storage (AC-I26, I27, I29–I31); F3.9c app (AC-I32, I33).
