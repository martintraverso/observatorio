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
- **AC-VI6** [auto] Each value gets its period from where the table puts it:
  - a column header («Primer semestre 2025 (%)», «S1 2025», «Año 2025 (%)»);
  - a «Periodo» row («Segundo semestre 2024»; the 2026-S1 report and Cuadros 5–8 of the annual one);
  - or, when the table has neither (2024-S2, Cuadros 1–4 and 2b of the annual), the period of its report.

  A bare «2025» or «2024» is read with its report: in the 2025-S1 report they are 2025-S1 and 2024-S2; in the annual one, «2025» is the year. A period header the parser does not know stops it.
- **AC-VI7** [auto] Margins in parentheses («23,9 (2,9)») and in their own column («Margen de error al 95%», in 2024-S2 and Cuadro 4 of the annual report) are both read into `margen_error_95`. A value without a published margin has none. Note marks such as «(2)», also glued to a margin («5,2 (0,5)(2)»), are not part of the value.
- **AC-VI8** [auto] Event totals that are sums are not loaded: the «Total» rows (robos + estafas) and the «Total» columns (households + persons), also of violent events; nor the «Total 100,0» of night safety. Percentage totals of reported and denounced events are loaded (D-VI.4). «..» (estafas against households: INE asks about them only for persons) or an empty cell is no value, never 0.
- **AC-VI9** [auto] `vigentes(informes)`: a period republished by a later report takes that report's value and margin; a change is a warning (D-VI.3).
- **AC-VI10** [auto] Golden values from the fixtures, e.g. year 2025: prevalence of households 4,0 (± 0,3) and of persons 2,8 (± 0,3); robos against households 23,9 (± 2,9) thousand per month; 2024-S2: households 5,2 (± 0,5).

**Load**
- **AC-VI11** [auto] Every value is at `pais/UY` with the `captura_id` of its report; the half-years with `tipo_periodo = semestre` and the years with `anio`.
- **AC-VI12** [auto] Published margins are in `margenes`, with the `captura_id` of their value (#478).
- **AC-VI13** [auto] An unchanged report is not parsed again (AC-P8).

**Checks and automation**
- **AC-VI14** [auto] The four night-safety categories add up to 100 per period (rounding tolerance); otherwise a warning.
- **AC-VI15** [auto] Robos + estafas equal the published total, and households + persons equal the total of events (rounding tolerance); otherwise a warning.
- **AC-VI16** [auto] Reported ≥ denounced, for each type and period; otherwise a warning, like the other checks.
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
