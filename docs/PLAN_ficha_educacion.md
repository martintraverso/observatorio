# Observatorio Uruguay — Plan M14: Educación in the ficha, one chart

Read `docs/ACCEPTANCE_CRITERIA_ficha_educacion.md` first (criteria AC-V54…AC-V66), then `docs/ACCEPTANCE_CRITERIA_UI_educacion.md` (M12, whose AC-V48 card grid this plan replaces) and the skill `.claude/skills/revisar-ui` (rules R1–R10). One story per PR; list the AC IDs in each PR and attach before/after screenshots at the four viewports (1440×900, 1024×768, 768×1024, 390×844).

GitHub: épica «M14 — Educación en la ficha, con un gráfico», milestone M14, label `app` (+ `pipeline` for M14.1–M14.3, `visual` on PRs that update baselines).

## Goal

The Educación section of a ficha works like «Trabajo e ingresos»: **one large chart** and selectors to choose what it shows, instead of one card per MEC table (59 cards in Flores, 102 in the country ficha).

## Maintainer decisions (2026-12-09)

| ID | Decision |
|---|---|
| D-M14.1 | **Two selects**: «Nivel» (education level: Inicial, Primaria, Media…, at most ~8) and «Cuadro» (the tables of that level). Each list stays short (R10). |
| D-M14.2 | The figure cards are **replaced**. Above the chart, one summary line for the chosen table: short title, figure, unit, year, change in words and the country total. Breakdowns and notes stay folded below the chart. |
| D-M14.3 | The chart draws the table's **total** (except where the MEC publishes none: D-M14.8). A «Ver por» filter (as on the map) switches it to one breakdown at a time; only existing combinations are offered (R1, R2). |
| D-M14.4 | **Country comparison**: the territory as a solid line and the country total as a dashed line, when the MEC publishes it for that table; not on the country's own ficha. |
| D-M14.5 | The country ficha's national enrolment series 2002–2024 (today a separate chart, F4.7b3) becomes the **first entry of the same chart**: «Nivel» = «Sistema educativo», «Cuadro» = «Matrícula». The separate chart goes away. |
| D-M14.6 | The chosen table lives **in the URL fragment** (`#educacion?cuadro=II-2.2.13`): a table can be linked, and the map's «Ver en la ficha» can open it (AC-V65). |
| D-M14.7 | *(spike M14.2, #358)* Breakdowns come from **rules over the MEC header routes plus a per-table registry** (`fuentes/mapa/aperturas_mec.yml`, 3–8 lines per table: the measure of each segment, the dimension of headerless segments, the total of each measure, repeated columns to ignore), reviewed in the M14.3 PR. Rules alone cover 48 of 109 tables (39 % of indicators). A repeated column is dropped only if its values are equal every year; otherwise the validation report says so. |
| D-M14.8 | *(#358)* Where the MEC publishes **no total** (43 tables, e.g. II-2.2.8 only «Pública» and «Privada»; II-2.2.12 «Promovidos» and «No promovidos»), the chart opens on the first breakdown or measure, and «Ver por» (or a «Medida» control) switches to the others, one at a time. Never a sum (§4). |
| D-M14.9 | *(#358)* Headerless breakdowns by kind of centre or course («Educación inicial → Jardín común», «DGES → Liceos públicos → Diurnos → Ciclo básico») are offered as **«Ver por: Oferta» with the first level only**; finer levels stay in the folded table. |

## What exists (verify before editing)

- `app/src/lib/ficha/logica.ts` → `cuadrosEducacion()` already groups the observations by level → group → table, with the summary value (`principal`), the previous year, the country value of the summary (`pais`), the series by concept (`tramos`, cut by AC-E13 `cortes`), the breakdown table of the last two years (`tabla`) and the notes.
- `GraficoCuadro.svelte` draws a line chart with axes (AC-V20) for a table's series; `SerieFicha.svelte` is the Trabajo pattern (select + chart + accessible table) and has the country line.
- `fichas/<nivel>/<codigo>/educacion.json` (lazy, #227) carries `indicadores` with `cuadro`, `grupo` and `columna_origen` (the route in the MEC header, e.g. `RENDIMIENTO ESCOLAR/PROMOVIDOS/ÁREA DEMOGRÁFICA/Rural`), but **no `apertura`**: only the 59 map indicators have it (`fuentes/mapa/indicadores.yml`).
- `educacion.json → pais` holds the country value of **the latest year only** (`{"2024": 31.0}`): the dashed line needs the whole country series.
- Series are short: 1 to 5 years per table (2020–2024). The country ficha's `educacion.json` weighs 15.5 MB (#354).

---

## M14.1 — Country series in `educacion.json` (pipeline)

1. `pipeline/web.py`: `pais` carries, for each indicator the ficha has, **every year** the MEC publishes for the country (same indicator code, the country's own published value, never a sum: §4).
2. Measure the weight before/after for Flores, Montevideo, the Interior and the country; budget in AC-V62.

Done when: AC-V58 data part, AC-V62.

## M14.2 — Spike: breakdowns from the MEC header (decision for the maintainer)

A column route mixes **measures** (`PROMOVIDOS` / `NO PROMOVIDOS`, `MATRÍCULA` / `EGRESO`) and **breakdowns** (`ÁREA DEMOGRÁFICA/Rural`, `PÚBLICA` / `PRIVADA`, sex, grade). «Ver por» needs, for every table, which route segments are breakdown dimensions and which indicator is the total.

1. Classify the routes of all tables in a ficha with rules (header group names that are dimensions: ÁREA, FORMA DE ADMINISTRACIÓN, SEXO, GRADO…; `TOTAL` as the total) and list what the rules cannot decide.
2. Report: coverage (tables and indicators classified automatically), the doubtful ones, and a proposal: automatic rules + a manual registry for the rest (like `fuentes/mapa/indicadores.yml`, which already has `familia` and `apertura` for 59 indicators).

Done when: the report is on the issue and the maintainer chose the approach. No app change.

## M14.3 — Breakdown metadata for every education indicator (pipeline)

With the spike's decisions (D-M14.7–D-M14.9, #358): every education indicator in the ficha carries `familia` (the code of its total, or of its first breakdown when the MEC publishes no total) and `apertura` (`[{dimension, valor}]`, `[]` for the total), with the same contract as the map (M12.1b). One family per measure. Every indicator of a family without a published total carries `sin_total: true` (D-M14.8); never a family with map indicators (AC-V35). The map registry stays the source for its 59 indicators; the rest come from the rules and `fuentes/mapa/aperturas_mec.yml` (D-M14.7). «Oferta» keeps only its first level (D-M14.9). Test: every family has exactly one total or `sin_total`; no indicator in two families; no repeated breakdown in a family.

Done when: AC-V54 data part, AC-V61 data part.

## M14.4 — The section: two selects and one chart (app)

Can start before M14.1–M14.3 with the data that exists (no country line until M14.1 is merged, no «Ver por» until M14.3).

1. New component (e.g. `EducacionGrafico.svelte`) replacing `EducacionFicha.svelte`'s card grid: «Nivel» and «Cuadro» selects (real `<select>` with `<label>`), the summary line, the chart, and «Detalle del cuadro» folded below (breakdown table + notes + the series as a table, the chart's accessible equivalent).
2. The chart uses the section's full width and a fixed aspect (AC-V56); it reuses the axes of `GraficoCuadro` (ticks, labels, decimals, first/last values, cuts as separate segments).
3. Changing «Nivel» selects the first table of that level and announces it in the existing `aria-live` region (R9).
4. With M14.1 merged: the country's dashed line and its legend (AC-V58).
5. D-M14.5: the national enrolment series (today `SerieFicha` with `ordenSerieEducacion`, only in the country ficha) is the first entry, «Sistema educativo → Matrícula», with its years 2002–2024 in the same chart.
6. D-M14.6: `#educacion?cuadro=<código>` (AC-V65); the map's panel links to the ficha with the table it shows.

Done when: AC-V54…AC-V60, AC-V63…AC-V66.

## M14.5 — «Ver por» in the chart (app)

With M14.3 merged: a «Ver por» segmented control per dimension, as on the map (only existing combinations in the chosen table and year range; a dimension with one value is not shown; changing table resets to the total, or to the first breakdown or measure in a table without a published total, D-M14.8).

Done when: AC-V61.

## M14.6 — Tests and baselines

- Rewrite the e2e that assume cards (`fichas.e2e.ts`: AC-V48, AC-V50 «Evolución y detalle»; `calidad.visual.ts`: AC-V52, AC-V53) for the new section; keep what they protect (no chart without axes, the detail of II-2.2.12 in the country ficha, the section's height).
- AC-V31 baselines (`visual` label): ficha departamento, ficha país, the Educación captures of AC-V53.
- Run `/revisar-ui` with the full data (R10: Flores and the country ficha) and paste the checklist in the PR.

Done when: AC-V63.

## Related

- **#354** (the country ficha's `educacion.json` is 15.5 MB): with one table at a time on screen, the section could load one table's data when it is chosen. Not part of M14 unless the country series (M14.1) pushes the weight over AC-V62; then split `educacion.json` per table in M14.1.

## Order

M14.1 and M14.2 in parallel → M14.4 (can start right away) → M14.3 → M14.5 → M14.6 (each UI PR updates its own tests; M14.6 closes what is left).
