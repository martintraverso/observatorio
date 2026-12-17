# Observatorio Uruguay — Acceptance Criteria: Educación in the ficha, one chart (M14)

Plan: `docs/PLAN_ficha_educacion.md`. IDs follow `ACCEPTANCE_CRITERIA.md`: **[auto]** = automated test (Playwright or pytest), **[manual]** = checked by hand with screenshots in the PR. These criteria **replace AC-V48** (the card grid) and change how AC-V50 and AC-V52 are tested (M14.6); everything else in `ACCEPTANCE_CRITERIA_UI_educacion.md` still applies.

## 1. Finding

- **V-34** The Educación section of a ficha is a grid of one card per MEC table: 59 in Flores, 65 in Montevideo, 102 in the country. Each evolution lives in a folded detail with its own small chart, so comparing years means opening tables one by one. «Trabajo e ingresos» shows the same kind of data as one large chart with a selector.

## 2. Acceptance criteria

### Data contract (pipeline → app)

- **AC-V58 (data)** [auto] `educacion.json → pais` has, for each indicator of the ficha that the MEC publishes for the country, every published year (`{"2020": …, "2024": …}`), copied from the country's own observations (never a sum, §4.1). The country ficha has no `pais`.
- **AC-V61 (data)** [auto] Every education indicator in `educacion.json → indicadores` has `familia` (the code of its total, or of its first breakdown when the MEC publishes no total) and `apertura` (`[{dimension, valor}]`, `[]` for the total). A table has one family per measure (e.g. «Promovidos» and «No promovidos» are two families). Every family has exactly one total, or every indicator of it carries `sin_total: true` when the MEC publishes none (D-M14.8; never for a family with map indicators, AC-V35); no indicator is in two families and no breakdown repeats in a family. Breakdowns come from the rules and `fuentes/mapa/aperturas_mec.yml` (D-M14.7); «Oferta» has only its first level (D-M14.9). The map's 59 indicators keep the values of `fuentes/mapa/indicadores.yml`.
- **AC-V62** [auto] Weight: the Flores, Montevideo and Interior `educacion.json` grow at most 25 % with M14.1; the country ficha's does not grow (it has no `pais`).

### Ficha — Educación section

- **AC-V54** [auto] *(D-M14.1, D-M14.2)* The section shows **one chart** and two selects with a visible `<label>`: «Nivel» (the education levels with data in that ficha, in the anuario's order) and «Cuadro» (only the tables of the chosen level that have data, with their short title, ≤ 48 characters, R3). There is no card grid (`li.cuadro` is gone). The «Cuadro» select never offers a table without values (R1).
- **AC-V55** [auto] Changing «Nivel» selects the first table of the new level and announces «Cuadro: <título corto>» in the page's existing `aria-live` region; both selects work with the keyboard and have ≥ 44 px touch targets (R9).
- **AC-V56** [auto] The chart uses the section's content width (never narrower than 280 px) and is at least 320 px tall at ≥ 1024 px and 220 px at 390 px. It follows AC-V20: round ticks, every period labelled when there are ≤ 5, the same decimals for territory and country, the first and last values written, an `aria-label` with the series, and a note when the axis does not start at 0. With a single year it shows the figure (no chart, R6).
- **AC-V57** [auto] *(D-M14.2)* Above the chart, one summary line for the chosen table: short title and year, the figure with its unit, the change against the previous year **in words** («0,9 puntos más que en 2023»), the country total when published, and «calculado» for derived rates (F4.2). The source is written once, at the foot of the section (AC-V51).
- **AC-V58** [auto] *(D-M14.4)* When the MEC publishes the country total for the chosen indicator, the chart draws the territory as a solid line and the country as a dashed line, with a legend («<territorio>», «Total del país»). Not on the country ficha. Years where only one of the two has a value show only that point. *(Maintainer, #372, 2026-12-10)* Only when both read on one axis: a percentage, rate or average («alumnos por grupo»). For a count (students, teachers…) the country is hundreds of times the territory, so the chart shows only the territory and the country stays in the summary line (AC-V57).
- **AC-V59** [auto] *(AC-E13)* A table whose concept changes between years (`cortes`) draws separate segments that are never joined, with the cut explained under the chart, as `GraficoCuadro` does today.
- **AC-V60** [auto] «Detalle del cuadro <código>» (folded, `aria-expanded`) below the chart holds: the MEC title and table code, the breakdown table of the last two years, the notes, and the chart's series as a table (accessible equivalent). Opening it on the country ficha (II-2.2.12) keeps the section working (as AC-V50).
- **AC-V61** [auto] *(D-M14.3)* With breakdown data: a «Ver por» control per dimension of the chosen table, offering only the values with data (R2); a dimension with one value is not shown; choosing a value redraws the chart (and the country line, if published for that breakdown) and the summary line; changing table goes back to the total, or, in a table without a published total (D-M14.8), to its first breakdown or measure; never a sum.
- **AC-V63** [manual] Screenshots at 1440, 1024, 768 and 390 of the Flores and country fichas (Primaria selected, a table with country line, a table with a concept cut, «Ver por» open), the `/revisar-ui` checklist R1–R10 in the PR, and the AC-V31 baselines updated (`visual`).
- **AC-V64** [auto] With the full data, the Educación section of Flores at 1440 px with the detail folded is at most 900 px tall (today's grid is several screens), and nothing in it overflows horizontally at any of the four viewports (AC-V5).

### Deep link (D-M14.6)

- **AC-V65** [auto] `#educacion?cuadro=<código>` opens the ficha with that table chosen (and its level); choosing a table updates the fragment without adding history entries; an unknown code falls back to the first table. In the map's panel, «Ver en la ficha» for an education indicator links to its table.

### Country ficha (D-M14.5)

- **AC-V66** [auto] In the country ficha, «Nivel» starts with «Sistema educativo» and «Cuadro» with «Matrícula»: the national enrolment series 2002–2024, total of the system first (as `ordenSerieEducacion` today), in the same chart. There is no second education chart in the section.
