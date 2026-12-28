"""F6.4 (#434): las líneas de pobreza e indigencia per cápita del INE (`CBA_LP_LI M2017.xls`, AC-PB11, AC-PB12).

`parsear_lineas(xls_bytes)` es una función pura, sin red. Lee la hoja `CBA_CBNA_CBT` por sus encabezados, no por su
posición:
- la fila «Mes y año» nombra las regiones (Montevideo, Interior);
- la de abajo, las canastas (CBA, CBNA, CBT);
- la siguiente, la tenencia (inquilinos, no inquilinos).

Cada mes de la planilla (una celda de fecha de Excel) es un período `mes`, con el mes de la planilla y no el del
informe, que va un mes después (D-PB.4). Los valores se guardan sin redondear, en pesos corrientes, tal como se
publican. La CBNA (la parte no alimentaria) no se carga: la línea de pobreza es la CBT.

La captura y la carga van con las de los informes (`ine_pobreza_captura.py`, `ine_pobreza_cargar.py`, #479): la fuente
tiene un solo script.
"""

from __future__ import annotations

import re

import pandas as pd
import xlrd
from territorios_2023 import tid

from comun.periodos import COLUMNAS_PERIODO, mes

HOJA = "CBA_CBNA_CBT"
# región de la planilla → territorio (los mismos de AC-PB5)
REGIONES = {"Montevideo": tid("departamento", "01"), "Interior": tid("region", "interior")}
# (canasta, tenencia) → indicador del registro. Sin tenencia: la CBA, igual para los dos.
INDICADORES = {
    ("CBA", ""): "linea_indigencia",
    ("CBT", "inquilinos"): "linea_pobreza_inquilinos",
    ("CBT", "no inquilinos"): "linea_pobreza_no_inquilinos",
}
CANASTAS = {"CBA", "CBNA", "CBT"}
COLUMNAS = ["indicador", "territorio_id", *COLUMNAS_PERIODO, "valor", "es_estimado"]


class ErrorLineas(ValueError):
    pass


def _texto(v) -> str:
    return re.sub(r"\s+", " ", str(v)).strip()


def _columnas(hoja: xlrd.sheet.Sheet, fila: int) -> dict[int, str]:
    """Columna → indicador, con los tres encabezados que empiezan en `fila` («Mes y año»)."""
    region, salida = None, {}
    for c in range(1, hoja.ncols):
        if (r := _texto(hoja.cell_value(fila, c))):
            if r not in REGIONES:
                raise ErrorLineas(f"Región desconocida en la planilla de líneas: «{r}» (columna {c + 1})")
            region = r
        canasta = re.sub(r"\s*\(\d+\)$", "", _texto(hoja.cell_value(fila + 1, c)))
        if not canasta:
            continue
        if canasta not in CANASTAS or region is None:
            raise ErrorLineas(f"Columna desconocida en la planilla de líneas: «{canasta}» (columna {c + 1})")
        tenencia = _texto(hoja.cell_value(fila + 2, c)).lower()
        if canasta != "CBNA":
            if (canasta, tenencia) not in INDICADORES:
                raise ErrorLineas(f"Columna desconocida en la planilla de líneas: «{canasta} {tenencia}» (columna {c + 1})")
            salida[c] = (INDICADORES[(canasta, tenencia)], REGIONES[region])
    if sorted(salida.values()) != sorted((i, t) for i in INDICADORES.values() for t in REGIONES.values()):
        raise ErrorLineas(f"La planilla de líneas no trae las {len(INDICADORES) * len(REGIONES)} columnas esperadas")
    return salida


def parsear_lineas(xls: bytes) -> pd.DataFrame:
    """Las líneas per cápita mensuales de Montevideo y el Interior, por el mes de la planilla (AC-PB11)."""
    try:
        libro = xlrd.open_workbook(file_contents=xls)
    except (xlrd.XLRDError, ValueError) as e:
        raise ErrorLineas(f"No se pudo leer la planilla de líneas: {e}") from e
    if HOJA not in libro.sheet_names():
        raise ErrorLineas(f"La planilla de líneas no tiene la hoja {HOJA} (tiene {libro.sheet_names()})")
    return leer_hoja(libro.sheet_by_name(HOJA), libro.datemode)


def leer_hoja(hoja, datemode: int) -> pd.DataFrame:
    """`parsear_lineas` sobre una hoja ya abierta (o una que imita la de xlrd: `nrows`, `ncols`, `cell`,
    `cell_value`)."""
    fila = next((r for r in range(hoja.nrows) if _texto(hoja.cell_value(r, 0)) == "Mes y año"), None)
    if fila is None:
        raise ErrorLineas(f"La hoja {HOJA} no tiene la fila «Mes y año»")
    columnas = _columnas(hoja, fila)
    filas = []
    for r in range(fila + 3, hoja.nrows):
        if hoja.cell(r, 0).ctype != xlrd.XL_CELL_DATE:
            # una fila de notas no trae números; un mes escrito como texto («Ene-25») sí, y no se pierde en silencio
            if any(hoja.cell(r, c).ctype == xlrd.XL_CELL_NUMBER for c in columnas):
                raise ErrorLineas(f"Fila {r + 1} con valores y sin fecha: «{hoja.cell_value(r, 0)}»")
            continue
        fecha = xlrd.xldate_as_datetime(hoja.cell_value(r, 0), datemode)
        periodo = mes(fecha.year, fecha.month).columnas()
        for c, (indicador, territorio) in columnas.items():
            v = hoja.cell(r, c)
            if v.ctype != xlrd.XL_CELL_NUMBER:
                raise ErrorLineas(f"Valor no numérico en {fecha:%Y-%m}, columna {c + 1}: «{v.value}»")
            filas.append({"indicador": indicador, "territorio_id": territorio, **periodo, "valor": float(v.value),
                          "es_estimado": False})
    if not filas:
        raise ErrorLineas(f"La hoja {HOJA} no tiene meses")
    df = pd.DataFrame(filas, columns=COLUMNAS)
    if df.duplicated(["indicador", "territorio_id", "periodo"]).any():
        raise ErrorLineas("La planilla de líneas repite un mes")
    meses = sorted({(d.year, d.month) for d in df.periodo_inicio})
    seguidos = [(a + (m == 12), m % 12 + 1) for a, m in meses[:-1]]
    if (hueco := next((s for s, sig in zip(seguidos, meses[1:]) if s != sig), None)):
        raise ErrorLineas(f"A la planilla de líneas le falta el mes {hueco[0]}-{hueco[1]:02d}")
    return df
