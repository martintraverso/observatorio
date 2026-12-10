# Delitos del Ministerio del Interior: relevamiento (F5.1, #304)

Relevado el 2026-12-02 sobre la versión publicada el 2026-10-20 (datos al 30/09/2026). Registro: `fuentes/mi_delitos.yml`
y las dos fuentes de población `fuentes/ine_poblacion_estimaciones_rev2025.yml` y `fuentes/ine_poblacion_proyecciones_rev2025.yml` (#308). Plan: `docs/PLAN_criminalidad.md`; criterios: `docs/ACCEPTANCE_CRITERIA_criminalidad.md`.

## Acceso

| Desde | catalogodatos.gub.uy (API y descargas) | gub.uy / www5.ine.gub.uy (población) |
|---|---|---|
| Máquina del mantenedor | 200 | 200 |
| Runner de GitHub Actions (CI, 2026-12-02) | 200: `package_show` de los dos datasets y el CSV de homicidios | 200: las dos páginas y los dos xlsx de departamentos |

Comprobado con un test temporal (`tests/test_sonda_runner_304.py`) que corrió en el job «lint-tests» del CI ([corrida 46875474332](https://github.com/martintraverso/observatorio/actions/runs/46875474332)): 7 de 7 pasaron, sin saltear. Se borró antes del PR.

## Archivos

| Recurso | Formato | Tamaño | `last_modified` | sha256 (2026-12-02) |
|---|---|---:|---|---|
| Homicidios dolosos consumados | CSV `,`, comillas, UTF-8 sin BOM | 1.668.050 | 2026-10-19 | — (ver registro de capturas en F5.6) |
| Denuncias de otros delitos | CSV `;`, sin comillas, UTF-8 con BOM | 383.200.773 | 2026-10-20 | `25da4ba4fcdd0ecbf96a626d90f5950118261cff1c47f5d10d1c6e47b6a17d8f` |
| Seccionales policiales | KML, MultiPolygon con Z | 23.306.208 | 2025-01-17 | — |

- **Homicidios:** 4.679 víctimas, FECHA del 01/01/2013 al 27/09/2026. La seccional está en `JURISDICCION` («SECCIONAL n», «SIN DATO», «NO CORRESPONDE»); no hay columna de barrio.
- **Otros delitos:** 2.552.910 hechos, del 01/01/2013 al 30/09/2026. DELITO: HURTO 1.585.364, VIOLENCIA DOMÉSTICA 489.495, RAPIÑA 303.779, LESIONES 154.871, ABIGEATO 19.401. TENTATIVA = SI en todos los delitos (hurto 70.468, rapiña 24.308…).
- **AÑO coincide con el año de FECHA en todas las filas** de los dos archivos (0 diferencias).
- **Comprimido (D10):** el CSV de 383.200.773 bytes ocupa 28.328.859 con `gzip -6` y 26.014.018 con `gzip -9` (unas 14 veces menos). Una versión por trimestre son ~110 MB por año en `crudos`, contra ~1,5 GB sin comprimir.
- **Memoria:** contar el CSV de 383 MB con duckdb (`read_csv`, `memory_limit = 900MB`) tuvo un pico de 616 MB en la máquina del mantenedor (AC-C6 pide < 1 GB en el runner; se mide en F5.5).

## Valores de control (AC-C13) contra el archivo completo

Todos coinciden con el plan:

| Indicador | Territorio | 2024 | 2025 |
|---|---|---:|---:|
| Homicidios | País | 383 | 376 |
| | Montevideo | 233 | 211 |
| | Centros carcelarios | 16 | |
| Rapiñas | País | 17.492 | 15.656 |
| | Montevideo / Canelones / Flores | 14.093 / 1.912 / 8 | |
| Hurtos | País | 109.425 | |
| Violencia doméstica | País | | 40.733 |
| Lesiones | País | | 11.700 |
| Abigeatos | País | | 977 |

## Cifras oficiales (AC-C21): datos abiertos contra Anuario AECA 2025, Tabla 1.1

| Indicador | 2015 | 2020 | 2024 | 2025 |
|---|---|---|---|---|
| Homicidios | 293 = 293 | 343 / 341 | 383 = 383 | 376 / 371 (+1,3 %) |
| Lesiones | = | = | 11.825 / 11.821 | 11.700 / 11.689 |
| Rapiñas | = | = | 17.492 / 17.490 | = |
| Hurtos | = | = | 109.425 / 109.413 | 102.841 / 100.337 (+2,5 %) |
| Abigeatos | = | = | 869 / 867 | 977 / 970 |
| Violencia doméstica | 31.379 / 36.024 | 36.458 / 39.816 | 40.297 / 43.027 | 40.733 / 43.445 |

Formato: datos abiertos / AECA; «=» es igual. El AECA cerró sus datos el 23/01/2026, los datos abiertos son posteriores (el MI revisa). «Violencia doméstica y asociados» del AECA es un concepto más amplio: no es comparable uno a uno. El AECA usa población INE revisión 2013 para sus tasas.

## Seccionales (KML)

- 280 polígonos, todos válidos, con coordenada Z (se descarta).
- Atributos: FID, NOMBRE (26 no vacíos), DEPARTAMEN, SECCION, NPUERTA, NOMBRE_1 (182 no vacíos), CODIGODPTO, CODIGOSECC.
- `CODIGOSECC` es único y siempre `CODIGODPTO` (2 dígitos) + SECCION (2 dígitos).
- **`CODIGODPTO` es el código INE del departamento en los 19 casos** (Montevideo 01 … Treinta y Tres 19). D12 se mantiene: el padre se busca por nombre y el código queda como control.
- «TACUEREMBO» en DEPARTAMEN (16 seccionales).
- **Área total:** 174.521 km² en LAEA (la proyección de `territorios_2023.py`); la unión mide 174.520,7 km², así que casi no hay superposición. Está dentro de 175.300 ± 2 % (AC-C2). Los 19 departamentos INE miden 176.026 km².

## Cruce de los delitos con las seccionales

- Otros delitos sin polígono: solo Paysandú 13 (147 hechos) y Treinta y Tres 11 (76), las dos suprimidas. Sin seccional: PREFECTURA 8.160, SIN CLASIFICAR 1.244, POLICÍA MARÍTIMA 10.
- Homicidios: CENTROS CARCELARIOS trae «SECCIONAL n» en `JURISDICCION` (la de la cárcel). Por AC-C12 esas filas van solo a país. Fuera de cárceles: SIN DATO 3 (Colonia 2, Treinta y Tres 1), Paysandú 13 y Treinta y Tres 11 (1 cada una).
- Hechos con polígono: 99,86 % (2013), 99,60 % (2016), 99,49 % (2020), 99,34 % (2025).
- Todas las seccionales del KML tienen delitos.

## Barrios

`BARRIO_MONTEVIDEO` tiene 62 barrios más «SIN CLASIFICAR» (4.900 hechos); fuera de Montevideo dice «NO CORRESPONDE». En `fuentes/mi_barrios_ine2023.csv`, 61 coinciden exactamente (sin tildes ni mayúsculas) con un `barrio_mvd` del INE 2023. «VILLA GARCIA, MANGA RURAL» (MI) es «Villa Garcia, Manga Rur.» (INE 2023, código 1000061), el único barrio INE con población sin nombre exacto: lo confirmó el mantenedor en #304. El código 1000000 («N/a») no tiene población ni barrio del MI.

## Población (INE revisión 2025)

- Estimaciones 1996–2023 (A.1.2) y proyecciones 2024–2045 (B.1.2): una hoja por departamento más «Uruguay», años en la fila 5, «Ambos sexos» en la fila 6, al 30 de junio.
- Los 19 departamentos suman la hoja Uruguay en todos los años (diferencia 0).
- 2023: 3.496.400 frente a 3.499.451 del Censo 2023 (−0,09 %, dentro del 2 % del plan).
- Paysandú 2023 viene como «2023*»: «Cifras revisadas al 11/09/2025».
- Valores con decimales: se guardan como se publican (F5.4).

## Fixtures

`scripts/recortar_fixtures_mi.py` corta `tests/fixtures/mi_delitos/` copiando las filas byte a byte (55 homicidios, 348 otros delitos, 6 seccionales: Montevideo 10 y 16, Canelones 28, Maldonado 1, Paysandú 1, Tacuarembó 1). Cubren 2013, 2024, 2025 y 2026 (incompleto), cárceles, PREFECTURA, POLICÍA MARÍTIMA, SIN CLASIFICAR, SIN DATO, NO CORRESPONDE, Paysandú 13, 13 barrios más SIN CLASIFICAR, tentativas y Flores (sin seccional elegida).
