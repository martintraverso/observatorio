# Observatorio Uruguay — Acceptance Criteria: Poverty (F6)

Scope: INE's poverty incidence by region (annual reports, LP 2017 method), the observatory's department estimate from the ECH microdata (rule 7), and the poverty lines. Companion of `docs/PLAN_pobreza.md`. Same conventions as `docs/ACCEPTANCE_CRITERIA.md`: **[auto]** = automated test, **[manual]** = checked by hand with evidence in the PR. All general criteria (AC-P*, AC-T*, AC-W*, AC-G*), the visual criteria (AC-V*) and the income criteria for computed values (AC-I26…AC-I33) still apply.

Territories: `pais/UY`, `departamento/01` (Montevideo), the `region` level (`interior`, `interior-5000`, `interior-menores`) and, for computed values only, the 19 departments.

**Registry and capture**
- **AC-PB1** [manual] `fuentes/ine_ech_pobreza.yml` documents:
  - the INE pages;
  - one entry per annual report: URL taken from the INE page (never built), format, publication date and sha256;
  - the lines file;
  - license and citation as INE publishes them.

  Maintainer notes go in `notas_internas` (never rendered, AC-V19).
- **AC-PB2** [auto] The capture downloads only the URLs in the registry. A report that is no longer at its URL is reported, not guessed.
- **AC-PB3** [auto] A failed download is reported in the summary and does not stop the other sources.
- **AC-PB4** [auto] A report whose sha256 changed is a new capture. Its values replace the earlier ones for the same year (`vigente`), and the report lists what changed.

**Parser (published tables)**
- **AC-PB5** [auto] The columns «Total país», «Montevideo», «Interior / Total», «Loc 5000 hab o +» and «Loc menos 5000 hab y rural» go to `pais/UY`, `departamento/01`, `region/interior`, `region/interior-5000` and `region/interior-menores`. A column name not in this list stops the parser.
- **AC-PB6** [auto] There is one indicator per measure: poverty or extreme poverty, persons or households, in percent. The country breakdowns are breakdowns of the persons (or households) indicator: age group, ethnic-racial ancestry, sex of the head. The yearly rows are `tipo_periodo = anio`.
- **AC-PB7** [auto] A value with its margin in parentheses («17,3 (0,9)») stores the value and `margen_error_95` apart. A value whose margin is published in another table of the same report takes it from there. A value without a published margin has none: the observatory never invents one.
- **AC-PB8** [auto] Tables are found by their title («Incidencia de la pobreza en personas y hogares, por región»…), not by their position. A report without an expected table is reported and that year is not loaded.
- **AC-PB9** [auto] Only LP 2017 figures are loaded.
  - The comparison tables with LP 2006 are ignored, except Cuadros 7 and 8 of the 2024 report (D-PB.2).
  - From those two, only the LP 2017 column is loaded, for 2015–2023: país, Montevideo and Interior, without margin. Their capture is the 2024 report.
  - Where the 2025 report republishes 2024 (Cuadro 1, país), that value and its margin are the ones in force. The other 2024 values come from the 2024 report.
- **AC-PB10** [auto] Golden test on the 2025 fixture:
  - persons under the LP: país 16,6 (± 0,7), Montevideo 18,7 (± 1,3), Interior 15,3 (± 0,9);
  - households under the LP: país 13,2 (± 0,5);
  - persons under the LI: país 1,7 (± 0,2).

**Poverty lines**
- **AC-PB11** [auto] `CBA_LP_LI M2017.xls` loads the monthly per-capita poverty line (CBT of renters and of non-renters) and extreme-poverty line (CBA) for Montevideo and the Interior, by the month of the XLS (D-PB.4), in current pesos (`tipo_periodo = mes`), exactly as published.
- **AC-PB12** [auto] Golden test on the XLS fixture: December 2024, Montevideo:
  - LI 6.309,49;
  - LP 14.583,84 for non-renters and 23.702,72 for renters.

  These are the values of January 2025 in Cuadro 8 of the 2025 report. The report is one month later than the XLS (D-PB.4), and the test checks that shift.
  Rewritten 2026-12-21 (#431): the earlier text used the report's month.

**Quality checks**
- **AC-PB13** [auto] Every incidence is between 0 and 100, and each extreme-poverty value is ≤ the poverty value for the same territory, year and unit.
- **AC-PB14** [auto] For the same year and indicator, the país value lies between Montevideo and the Interior (the same check as averages in AC-E18). Nothing is summed.
- **AC-PB15** [auto] Every published margin is > 0 and smaller than its value, except values under 1 %.
- **AC-PB16** [manual] `reporte_validacion.md` has a poverty section: reports, status, years, changes and the latest values per territory.

**Department values computed from the microdata (rule 7)**
- **AC-PB17** [auto] Department values are computed only from INE's annual ECH microdata, with the annual weight. They are stored as their own indicators (e.g. `pobreza_personas_calc`), never mixed with the published ones (AC-I26). They belong to the sibling source `ine_ech_microdatos_pobreza`, not to `ine_ech_microdatos` (income) nor to `ine_ech_pobreza` (maintainer, 2026-12-22, #432).
- **AC-PB18** [auto] The method reproduces INE's: the same income concept, the same household poverty line (by region, size and tenure, as in Cuadro 7) and the same unit (persons or households), as found in F6.5 (moved from F6.1, #431). It is written in the source registry.
- **AC-PB19** [auto] Check against INE: with the same microdata and method, the computed país, Montevideo and Interior for that year fall inside INE's published 95 % margin (Cuadros 9 and 10). Otherwise the year is not loaded.
- **AC-PB20** [auto] Every computed value is flagged `es_calculado = true`. It names its method and carries its margin of error (95 %, the approximation of AC-I27) and the unweighted number of households.
- **AC-PB21** [auto] A department value whose coefficient of variation exceeds 15 % (as AC-I29) is not published. Extreme poverty by department is published only where it passes this threshold.
- **AC-PB22** [auto] Check against INE's department map: the registry transcribes, by hand and from the image, the class of each department in Mapa 1. A computed household value in another class is a warning in the report. If it is two classes away, the year is not loaded. These classes are never loaded as values. The transcription goes in the registry of `ine_ech_microdatos_pobreza`. Confirmed by the maintainer on 2026-12-22 (#432).
- **AC-PB23** [auto] The microdata are never stored in the repository or in public releases (AC-I31). Each capture keeps the URL, the sha256 and the download date.
- **AC-PB24** [auto] CSV rows of computed values include `es_calculado`, the method and the margin of error (AC-I33).

**Automation**
- **AC-PB25** [auto] The weekly data workflow captures the source. A new annual report is detected from the INE publications page and listed in the summary; it is never loaded without its URL in the registry.

**App**
- **AC-PB26** [manual] The map has a poverty topic. The list offers persons and households under the poverty line (≤ 8 items, R10). By department it draws the computed values, with the label «calculado por el observatorio a partir de los microdatos de la ECH (INE)», the margin of error and a link to the method (AC-I32). By region it shows the regional comparison as in AC-I20.
- **AC-PB27** [manual] Fichas:
  - País: the four incidences with their margin, plus the breakdowns by age, ancestry and sex of the head.
  - Montevideo and the regions: the incidences and the poverty lines.
  - A department: the computed values, with INE's Interior as reference. Montevideo shows INE's published figure, not a computed one.
- **AC-PB28** [auto] «Más de» and every list keep published and computed values apart (AC-V45). A computed value is never shown without its label.
- **AC-PB29** [auto] The MCP server returns poverty with its margin and, for computed values, `es_calculado` and the method. It never fills a department from the Interior or the reverse.
- **AC-PB30** [manual] The source is `estado: activa` only after F6.3–F6.7 are merged and the maintainer agrees.
