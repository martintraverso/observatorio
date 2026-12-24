# Observatorio Uruguay — Acceptance Criteria: Victimization (F5.y)

Scope: INE's victimization tables from the ECH (country total, by half-year and year). Companion of `docs/PLAN_victimizacion.md`. Same conventions as `docs/ACCEPTANCE_CRITERIA.md`: **[auto]** = automated test, **[manual]** = checked by hand with evidence in the PR. All general criteria (AC-P*, AC-T*, AC-W*, AC-G*) and the visual criteria (AC-V*) still apply.

Territory: `pais/UY` only (D-VI.1).

**Registry and capture**
- **AC-VI1** [manual] `fuentes/ine_ech_victimizacion.yml` documents:
  - the INE pages;
  - one entry per report: URL taken from its page (never built), format, publication date, sha256 and the periods it brings;
  - the indicator catalogue (D-VI.4);
  - license and citation as INE publishes them.

  Maintainer notes go in `notas_internas` (never rendered, AC-V19).
- **AC-VI2** [auto] The capture downloads only the URLs in the registry. A report that is no longer at its URL is reported, not guessed.
- **AC-VI3** [auto] A failed download is reported in the summary and does not stop the other sources.
- **AC-VI4** [auto] A report whose sha256 changed is a new capture; the report lists what changed.

**Parser**
- **AC-VI5** [auto] Tables are found by their `<caption>` text, whatever their number. A report without one of its expected tables is not loaded.
- **AC-VI6** [auto] Each column is a period: a half-year («Segundo semestre 2024», «S1 2025», «2025» and «2024» in the 2025-S1 report) or a year («Año 2025»). An unknown column header stops the parser.
- **AC-VI7** [auto] Margins in parentheses («23,9 (2,9)») and in their own columns (2024-S2) are both read into `margen_error_95`. A value without a published margin has none. Note marks such as «(2)» are not part of the value.
- **AC-VI8** [auto] Event «Total» rows are not loaded; percentage totals of reported and denounced events are (D-VI.4). «..» or an empty cell is no value, never 0.
- **AC-VI9** [auto] `vigentes(informes)`: a period republished by a later report takes that report's value and margin; a change is a warning (D-VI.3).
- **AC-VI10** [auto] Golden values from the fixtures, e.g. year 2025: prevalence of households 4,0 (± 0,3) and of persons 2,8 (± 0,3); robos against households 23,9 (± 2,9) thousand per month; 2024-S2: households 5,2 (± 0,5).

**Load**
- **AC-VI11** [auto] Every value is at `pais/UY` with the `captura_id` of its report; the half-years with `tipo_periodo = semestre` and the years with `anio`.
- **AC-VI12** [auto] Published margins are in `margenes`, with the `captura_id` of their value (#478).
- **AC-VI13** [auto] An unchanged report is not parsed again (AC-P8).

**Checks and automation**
- **AC-VI14** [auto] The four night-safety categories add up to 100 per period (rounding tolerance); otherwise a warning.
- **AC-VI15** [auto] Robos + estafas equal the published total, and households + persons equal the total of events (rounding tolerance); otherwise a warning.
- **AC-VI16** [auto] Reported ≥ denounced, for each type and period; otherwise the report is not loaded.
- **AC-VI17** [auto] The weekly data workflow lists a report it finds on INE's topic page that is not in the registry. It never loads it.

**App, downloads and MCP**
- **AC-VI18** [auto] The país ficha has a Seguridad block with the latest period: prevalence with its margin, events by type, % reported and denounced, and night safety; the change against the previous period is written.
- **AC-VI19** [auto] The half-year series opens on demand, with the AC-V20 axis rules.
- **AC-VI20** [auto] The source is written once at the foot of the block, with INE's warning that these figures are not directly comparable with MI's reported crimes.
- **AC-VI21** [auto] The map's Seguridad topic does not offer these indicators (R1 of `/revisar-ui`); the department fichas do not show them.
- **AC-VI22** [auto] The CSV carries the period, the published margin and the capture.
- **AC-VI23** [auto] The MCP server returns them at `pais`, with their margin; for a department it returns `sin_dato`, saying INE publishes only the country total.

**Activation**
- **AC-VI24** [manual] The source is `activa` with `cargar: true`; with the full data, the país ficha and the downloads show it.
