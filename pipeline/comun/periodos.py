"""Períodos de las observaciones (F2.2, SYSTEM.md §5).

Cada observación tiene `periodo` (etiqueta para mostrar), `periodo_inicio` y `periodo_fin` (fechas) y
`tipo_periodo`. Las encuestas refieren a trimestres móviles, no a años: un informe de setiembre de 2026
es el trimestre julio–setiembre (AC-L10).
"""

from __future__ import annotations

import calendar
import datetime as dt
from typing import NamedTuple

TIPOS_PERIODO = ("censo", "mes", "trimestre_movil", "trimestre", "semestre", "anio")
COLUMNAS_PERIODO = ["periodo", "periodo_inicio", "periodo_fin", "tipo_periodo"]


class Periodo(NamedTuple):
    etiqueta: str
    inicio: dt.date
    fin: dt.date
    tipo: str

    def columnas(self) -> dict:
        """Las columnas de `observaciones` para este período."""
        return {"periodo": self.etiqueta, "periodo_inicio": self.inicio, "periodo_fin": self.fin,
                "tipo_periodo": self.tipo}


def _ultimo_dia(anio: int, mes: int) -> dt.date:
    return dt.date(anio, mes, calendar.monthrange(anio, mes)[1])


def censo(anio: int) -> Periodo:
    """Censo: una fecha de referencia convencional (1 de enero del año), etiqueta = el año."""
    d = dt.date(anio, 1, 1)
    return Periodo(str(anio), d, d, "censo")


def trimestre_movil(anio_fin: int, mes_fin: int) -> Periodo:
    """Los tres meses que terminan en `mes_fin` de `anio_fin`: (2026, 9) -> 2026-07-01 … 2026-09-30."""
    if not 1 <= mes_fin <= 12:
        raise ValueError(f"Mes inválido: {mes_fin}")
    anio_ini, mes_ini = (anio_fin, mes_fin - 2) if mes_fin > 2 else (anio_fin - 1, mes_fin + 10)
    inicio = dt.date(anio_ini, mes_ini, 1)
    return Periodo(f"{anio_ini}-{mes_ini:02d}/{anio_fin}-{mes_fin:02d}", inicio, _ultimo_dia(anio_fin, mes_fin),
                   "trimestre_movil")


def mes(anio_: int, mes_: int) -> Periodo:
    """Mes calendario (F6.4, #434): (2024, 12) -> 2024-12-01 … 2024-12-31, etiqueta «2024-12»."""
    if not 1 <= mes_ <= 12:
        raise ValueError(f"Mes inválido: {mes_}")
    return Periodo(f"{anio_}-{mes_:02d}", dt.date(anio_, mes_, 1), _ultimo_dia(anio_, mes_), "mes")


def trimestre(anio_: int, n: int) -> Periodo:
    """Trimestre calendario n (1–4) de un año: (2016, 1) -> 2016-01-01 … 2016-03-31, etiqueta «2016-T1»."""
    if not 1 <= n <= 4:
        raise ValueError(f"Trimestre inválido: {n}")
    return Periodo(f"{anio_}-T{n}", dt.date(anio_, 3 * n - 2, 1), _ultimo_dia(anio_, 3 * n), "trimestre")


def anio(anio_: int) -> Periodo:
    """Año calendario: 2016-01-01 … 2016-12-31, etiqueta «2016»."""
    return Periodo(str(anio_), dt.date(anio_, 1, 1), dt.date(anio_, 12, 31), "anio")


def semestre(anio_: int, n: int) -> Periodo:
    """Semestre calendario n (1–2) de un año (F5.y3, #473): (2024, 2) -> 2024-07-01 … 2024-12-31, «2024-S2»."""
    if n not in (1, 2):
        raise ValueError(f"Semestre inválido: {n}")
    return Periodo(f"{anio_}-S{n}", dt.date(anio_, 6 * n - 5, 1), _ultimo_dia(anio_, 6 * n), "semestre")
