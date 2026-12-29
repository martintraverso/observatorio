# Observatorio Uruguay — Acceptance Criteria: Readable Education (M12)

Source: maintainer review of the live site on 2026-11-26 (screenshots of the map's indicator list, the side panel for Paysandú and the Educación section of a department ficha). Proposed design: canvas "Observatorio Uruguay — Mejora visual Educación (mapa y ficha)" (claude.ai, may not be reachable from Claude Code; **this file is the source of truth**). Same conventions as `ACCEPTANCE_CRITERIA_UI.md`: **[auto]** = Playwright/unit test, **[manual]** = checked by hand with before/after screenshots in the PR, at the four viewports (1440×900, 1024×768, 768×1024, 390×844).

Maintainer decisions taken in the review (2026-11-26):

- **D-M12.1** The map's indicator list shows only what can be drawn. Indicators without a drawable level stay in the rest of the system (fichas, catálogo de educación, CSV, `/datos`); they are only hidden on the map.
- **D-M12.2** Breakdowns (administración, área, sexo, grado…) are not list items: the list shows one item per concept and the breakdown is chosen with "Ver por" filters.
- **D-M12.3** The side panel's "Otros datos" becomes "Más de <tema> en <territorio>": up to 3 sibling indicators of the same topic that are on the map.
- **D-M12.4** The per-table mini charts of the ficha (#211) are replaced by figure cards (value + change vs. previous year + national total); the chart, with axes, goes inside the table's detail. Supersedes the #211 decision.

---

## 1. Findings

Severity as in `ACCEPTANCE_CRITERIA_UI.md` (A broken or misleading · B clearly wrong/awkward · C polish).

| ID | Sev. | Finding | Where |
|---|---|---|---|
| V-26 | A | **The Educación indicator list is endless and mostly dead.** Every calculated rate goes to the list (`mapa = es_derivado`, #213), including breakdowns that only exist for the country total. They show "MEC · sin datos en el mapa" and selecting one leaves the map empty. | `/`, left panel |
| V-27 | B | **Breakdown names are unreadable list items.** "Tasa de promoción en educación primaria común — forma de administración · privada* · área demográfica · urbana · sexo · mujer; cuarto": 6 lines per item, one item per combination, near-duplicates differ only in the last word. | `/`, left panel |
| V-28 | A | **"Otros datos" in the side panel overflows and is irrelevant.** It shows the first 3 observations of the territory as they come (`slice(0, 3)`), with the raw MEC table title and category path (≈ 8 lines each). The value column is pushed out of the 330 px panel → horizontal scrollbar; the unit is cut ("establec"). The rows are from another education level than the selected indicator. | `/`, right panel, 1440 and 1024 |
| V-29 | B | The main value's title is truncated on one line ("Tasa de promoción en educación primaria com") and the panel says "Total del país: en la ficha de Uruguay" instead of showing the number. | `/`, right panel |
| V-30 | B | **Ficha mini charts mislead and add noise.** 160×36 px line with no axes and no scale: 2.125 → 2.112 (−0.6 %) reads as a steep fall. Every row repeats title (raw MEC title), value, chart, year range, full source and "Detalle y notas…" — 6 text blocks per number. | ficha, Educación |
| V-31 | C | The same source sentence ("Fuente: MEC, Anuario Estadístico de Educación 2024, cuadro II-x.y.z") is repeated on every row of the section. | ficha, Educación |

---

## 2. Acceptance criteria

### Data contract (pipeline → app)

- **AC-V33** [auto] *(V-26)* `indicadores.json` marks an indicator `mapa: true` only if it has at least one drawable level in `niveles_mapa` (≥ 2 territories, AC-N6) **or** it is published by region and goes to the regional comparison (AC-I20). A test over the full catalogue fails if any `mapa: true` indicator has neither.
- **AC-V34** [auto] *(V-27)* Every `mapa: true` indicator has `nombre_corto` (≤ 48 characters, Spanish, no table code, no "/" or "·" path, no "*"), `familia` (the code of the indicator it breaks down; itself for a total) and `apertura`: a list of `{dimension, valor}` pairs in readable Spanish (`[{"dimension": "Área", "valor": "Rural"}]`; `[]` for a total). Names come from a reviewed registry for map indicators, not from string surgery on the MEC title; an indicator missing from the registry fails the build.
- **AC-V35** [auto] *(V-27)* Within a `familia`, `(dimension, valor)` combinations are unique, and the total (`apertura = []`) exists whenever any breakdown is `mapa: true`.

### Map — indicator list (left panel)

- **AC-V36** [auto] *(V-26, D-M12.1)* The list never shows an item whose detail line would say "sin datos en el mapa". Checked for every topic and education level with the full catalogue. The string "sin datos en el mapa" is not rendered anywhere on `/`.
- **AC-V37** [auto] *(V-27, D-M12.2)* The list shows one item per `familia` (the total), labelled with `nombre_corto`. At 1440×900, with Educación → Primaria, the whole list fits without scrolling the left panel, and no item takes more than 2 lines of name + 1 detail line.
- **AC-V38** [auto] *(D-M12.2)* When the selected `familia` has breakdowns on the map, a "Ver por" block shows one segmented control per `dimension`, with "Todas/Todos" first, then only the values that exist for that familia **and** have data at the current level and period. Choosing a value draws that breakdown; choosing "Todas" returns to the total. Dimensions with a single available value are not shown. The URL keeps the chosen breakdown (`?indicador=<codigo del corte>`), and opening that URL restores both the familia and the filters.
- **AC-V39** [auto] *(D-M12.2)* A combination that does not exist (e.g. Sexo for private primary, which the MEC does not publish by sex since 2024) is never offered; changing one filter that makes the other impossible resets the other to "Todas" and announces it in the existing polite live region.
- **AC-V40** [manual] The item's detail line says unit and finest level ("% · por departamento"); the organismo appears once, in the legend's source line, not on every item. Filters use the existing tokens (`--primario`, `--borde`, `--radio-s`), targets ≥ 44 px tall on mobile (≥ 40 px allowed inside the desktop panel), and work with the keyboard as radio groups.
- **AC-V41** [auto] *(D-M12.1)* When a topic/education level has indicators hidden from the map, an **info** message (AC-V22 style) under the list says so in one sentence and links to `/educacion` (for Educación) or to the ficha de Uruguay (other topics; Pobreza links to Montevideo too, #485). It never lists the hidden indicators.
- **AC-V42** [auto] The mobile `<select>` (≤ 900 px) uses the same items (`nombre_corto`, one per familia) and the "Ver por" block appears in the bottom sheet under it.

### Map — side panel (right panel)

- **AC-V43** [auto] *(V-29)* The main value's title is the indicator's `nombre_corto` plus its breakdown ("Promoción en primaria pública, área rural") and the year; it wraps (max 2 lines), never truncated with clipping. `scrollWidth ≤ clientWidth` for every element of the panel at 330 px and in the mobile bottom sheet at 390.
- **AC-V44** [auto] *(V-29)* When the source publishes the national total for that period, the panel shows it next to the territory as two labelled horizontal bars (same scale, `--azul-5` territory, `--azul-3` país) with the numbers written, plus one line with the change vs. the previous period ("+0,2 puntos respecto a 2023"; "13 menos que en 2023" for counts). When it does not, the existing AC-V11 short line stays.
- **AC-V45** [auto] *(V-28, D-M12.3)* "Otros datos" is replaced by "Más de <tema> en <territorio>": up to 3 indicators with `mapa: true`, same topic, same source (`fuente_id`, #345), same period, with a value in this territory, other than the selected one; breakdowns of the selected familia first, then other familias of the same education level. Never more than 3, never from another topic, education level or source, never an indicator without map data. If there is none, the block is not rendered.
- **AC-V46** [auto] *(V-28)* Each row is a link/button (≥ 44 px) laid out as a grid (`minmax(0,1fr) auto`): name wraps, value and unit stay on one line in their own column, no horizontal scroll at 330 px. With a unit longer than «por 100.000 habitantes» («pesos corrientes por mes»), the row stacks: the name takes the full width (≤ 2 lines, R3) and the value with its unit goes below it (#345). Activating it selects that indicator on the map (same as choosing it in the list, AC-N7 rules apply) and keeps the territory selected.
- **AC-V47** [manual] *(V-31)* Year and source appear once, in one line at the foot of the block ("Todo de 2024 · Fuente: MEC, Anuario Estadístico de Educación").

### Ficha — Educación section

- *(Replaced by M14: `ACCEPTANCE_CRITERIA_ficha_educacion.md`, AC-V54…AC-V66.)* **AC-V48** [manual] *(V-30, D-M12.4)* Each education level shows its tables as **figure cards** in a grid (3 columns ≥ 1024 px, 2 at 768, 1 at 390): short title (≤ 2 lines, `nombre_corto` of the table's main indicator), value in the KPI style (Space Grotesk, ≥ 28 px), unit, change vs. previous year **in words** ("▲ 0,9 puntos más que en 2023", "▼ 13 menos que en 2023", "sin cambios desde 2023"; the arrow is `aria-hidden`), and the national total ("País: 16,7 %") when published. "calculado" marks derived values. Without a previous year, the change line says "primer año con datos".
- **AC-V49** [auto] *(V-30)* No chart narrower than 280 px or without axes is rendered in the ficha. The `.mini-serie` component is removed; `geometriaMiniSerie` is deleted or reused only by the detail chart.
- **AC-V50** [auto] *(V-30)* The table's detail ("Evolución y detalle", collapsed by default, `aria-expanded`) holds: a line chart with axes following AC-V20 (round ticks, ≥ 4 year labels, the y axis may start above 0 and then says so in the caption), values written at the first and last point, AC-E30 breaks as separate series, an `aria-label` with every value; then the breakdowns as a table (rows = breakdown, columns = last two years); then the table's notes.
- **AC-V51** [manual] *(V-31)* The source is written once per education section: "Fuente de esta sección: MEC, Anuario Estadístico de Educación <años> (cuadros …)" plus the explanation of "calculado" and the link to `/educacion`. Each detail keeps its table code. **Amends AC-E29**: the source moves from each value to the section foot; unit, year, notes and "calculado" stay next to the value.
- **AC-V52** [auto] The Flores ficha's Educación section (fixture) is at least 40 % shorter at 1440 than before M12, with every detail collapsed.

### Regression safety

- **AC-V53** [auto] AC-V31 baselines are updated (PR labelled `visual`) for: Mapa with Educación selected and a department selected; Ficha departamento scrolled to Educación. AC-V32, AC-N1…N13, AC-E1…E33 and AC-I20 still pass.
