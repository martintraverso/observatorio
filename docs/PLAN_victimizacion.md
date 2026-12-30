# Observatorio Uruguay — Plan F5.y: Victimization (ECH)

Read `docs/SYSTEM.md` (data rules §4) and `docs/ACCEPTANCE_CRITERIA_victimizacion.md` (AC-VI1…AC-VI24) first. One story per PR; list the AC-VI IDs in each PR. Stories are compatible with `/tomar-tarea` and `/trabajar`. Epic: #425.

## Context and decisions

**What INE publishes** (spike F5.y1, #462; `docs/investigacion/ine_victimizacion.md`): since July 2024 the ECH has a victimization chapter. INE publishes one HTML report per half-year and, from 2025, one per year. Every table is the **country total**. Values are monthly averages of the period. Prevalence and events by type carry the 95 % margin. Montevideo and the Interior appear only in the text and images of the 2025 annual report. No department figures. The public 2025 microdata have no victimization variables.

**Maintainer's decisions (2026-12-24, #425):**
- **D-VI.1 Country tables only.** The observatory loads the country tables as INE publishes them, with their 95 % margin, at `pais/UY`. No map, no department or region values. Nothing is summed or apportioned to other levels (§4). The figures that INE gives only in text or images (Montevideo, Interior, the barrio map) are not loaded.
- **D-VI.2 Half-years and years.** `tipo_periodo = semestre` from 2024-S2 and `tipo_periodo = anio` from 2025.
- **D-VI.3 The latest report wins.** Reports republish earlier half-years (2026-S1 brings the four since 2024-S2). A republished value is the one in force from the latest report, as in D-PB.2. A change between reports is a warning in the report, never silent.
- **Published margins** go in the `margenes` table (decision of 2026-12-24, #464; built in F6.3b1, #478).

**Rules for this source (F5.y2, #472):**
- **D-VI.4 Content** (`fuentes/ine_ech_victimizacion.yml`, `indicadores`):
  - prevalence in households and in persons aged 14 or more, with margin;
  - events per month, with margin: robos against households, and robos and estafas against persons (INE asks about estafas only for persons; the households cell is «..»);
  - violent events per month, households and persons (Cuadros 2b and 6b of the annual report; only the counts, not «% de los robos», which is a share of other values);
  - % of events reported and formally denounced to the police, total and by type;
  - persons by how safe they feel walking alone in their barrio at night (four categories).
  - Event totals that are sums are not loaded: the «Total» rows (robos + estafas) and columns (households + persons). They are only a check (F5.y5). Neither is the «Total 100,0» of night safety. A total that is a percentage INE publishes (reported and denounced, «Total (robos y estafas)») is loaded as the family total.
- Values stored exactly as published (one decimal). «..» or an empty cell is no value, never 0.
- The margin comes in two layouts: in its own column («Margen de error al 95% (hogares)»: 2024-S2 and Cuadro 4 of the annual report) or in parentheses («23,9 (2,9)»: the rest since 2025). A value without a published margin has none.
- The period is in a column header, in a «Periodo» row or, if the table has neither, it is the report's (AC-VI6).
- Tables are found by their `<caption>` text, not by number. A missing expected table stops the report.
- The app says, once, that these figures are not directly comparable with MI's reported crimes (INE's own warning).

**Out of scope:** department or region values (they need microdata with the chapter, rule 7; the 2024 public base was not reviewed); the Encuesta Nacional de Victimización (ENV, INE and MI), another survey.

## Goal

INE's victimization tables for the country, by half-year and year, in the database, the país ficha, the downloads and the MCP server. Criteria: `docs/ACCEPTANCE_CRITERIA_victimizacion.md`.

## Stories

### F5.y1 — Spike (#462)
*Done 2026-12-23:* `docs/investigacion/ine_victimizacion.md`.

### F5.y2 — Rules, registry and fixtures (#472)
`fuentes/ine_ech_victimizacion.yml` (AC-VI1), this plan, the criteria, the cut fixtures of the four reports (`tests/fixtures/ine_victimizacion/`, cut with `scripts/recortar_fixtures_ine_victimizacion.py`) and the source in `docs/SYSTEM.md` §9 and §8.

*Done in #472 (2026-12-24).* The shared cut (`recortar_fixtures_ine_pobreza.recortar`) also drops `<link>` stylesheets embedded as `data:text/css`, which kept the 2024-S2 fixture at 500 KB.

### F5.y3 — Parser (#473)
`pipeline/ine_victimizacion.py`: a pure function over the HTML, modelled on `pipeline/ine_pobreza.py` (AC-VI5…AC-VI10).

*Done in #473 (2026-12-29).* Each cell is read by its labels (column headers and row), so the same code reads the four layouts; an unknown label, a period outside the registry, a unit that is not the registry's, a value without exactly one decimal (a glued note mark) or a missing value or margin stops the report. A table that is not in the catalogue, or whose title does not say «Total país», is not read and is a warning. `vigentes` orders the reports by `publicado`: the 2025 annual came out after 2025-S1. The violence questions start in 2025-S1, so 2024-S2 has no violent events. `comun/periodos.py` gains `semestre`.

### F5.y4 — Capture and load (#474)
Capture from the registry URLs and load through `pipeline/comun/`, with the margins in `margenes` (AC-VI2…AC-VI4, AC-VI11…AC-VI13).

*Done in #474 (2026-12-29).* `ine_victimizacion_captura.py` and `ine_victimizacion_cargar.py`, on the capture and publishing code of income and poverty. Each breakdown is an indicator with its code in the registry (`aperturas` → `categorias`), as in poverty. `cargar: true`: the originals live in the `crudos` release; the weekly capture is F5.y5. The parser also stops on a table title with text it does not know (follow-up of the #494 review).

### F5.y5 — Checks, report and automation (#475)
AC-VI14…AC-VI17.

*Done in #475 (2026-12-29).* `ine_victimizacion_controles.py`: every check is a warning in the report, it never stops the load. The parser keeps the published event totals (`totales`) only to compare them with their parts in the same report. `ine_victimizacion_novedades.py` reads INE's topic page each week and lists in the run summary a report that is not in the registry, or one whose page links another file.

### F5.y6 — País ficha, downloads and MCP (#476)
AC-VI18…AC-VI23. Reviewed with `/revisar-ui`.

*Done in #476 (2026-12-29).* `Victimizacion.svelte`, a separate block under MI's crimes in the país ficha: only the latest half-year, the change against the previous one, and the half-year series on demand in one chart (`GraficoCuadro`). Yearly values and violent events are only in the CSV. The map needs no rule: indicators published only at `pais` never reach its list. The MCP server says «la fuente publica solo el total del país» only when the source's `niveles_publicados` is `[pais]`: some country-only MEC indicators are a breakdown («Montevideo»), not the total. The foot carries INE's warning that half-years are hard to compare (seasonality). Not visible until F5.y7 (#477).

### F5.y7 — Activate the source (#477)
AC-VI24.

*Prepared in #477 (2026-12-30).* The source is `activa`. Its values reach the site with the first data run after the merge.
