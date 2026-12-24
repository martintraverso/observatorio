"""F3.9b2 (#335): ingresos por departamento calculados por el observatorio con los microdatos de la ECH.

Lee los archivos agregados de `fuentes/calculados/` (`ech_ingresos_departamentos_<año>.csv`), que el mantenedor
genera en local una vez por año con `scripts/ech_microdatos_calcular.py` (F3.9b1, #334): los microdatos nunca
llegan a CI ni a los releases (AC-I31). Cada archivo es una captura: su sha256 es el del archivo agregado, y la
captura guarda la URL y la fecha de bajada de los microdatos; el sha256 de los microdatos va en `calculos`.

Guarda (regla 7 de `docs/SYSTEM.md` §4; decisiones del mantenedor del 2026-12-06):
- `ing_hogar_medio_sagu_svl_calc` e `ing_pc_medio_sagu_svl_calc` por departamento y año, indicadores propios con
  `es_calculado = true`, nunca mezclados con los publicados por el INE (AC-I26);
- en `calculos`, por valor: método, margen de error al 95 %, CV, hogares y efecto de diseño (AC-I27).

Uso: python pipeline/ech_microdatos.py fuentes/calculados [--salida datos/salida] [--fuentes fuentes/] [--forzar]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Callable, NamedTuple

import pandas as pd

from comun.capturas import Historial, ahora, nueva_captura, tabla_capturas
from comun.huella import sha256_archivo
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import COLUMNAS_CALCULO, carpeta_fuente, combinar, escribir_fuente, reconstruir_carpetas

FUENTE_ID = "ine_ech_microdatos"
PATRON = re.compile(r"ech_ingresos_departamentos_(\d{4})\.csv")
CV_MAXIMO = 0.15  # AC-I29: el script local ya los deja afuera; acá se controla
ETIQUETA = "Calculado por el observatorio a partir de los microdatos de la ECH (INE)."
INDICADORES = {
    "ing_hogar_medio_sagu_svl_calc": "Ingreso medio de los hogares (sin aguinaldo, sin valor locativo, a precios "
    "corrientes), calculado por el observatorio",
    "ing_pc_medio_sagu_svl_calc": "Ingreso medio per cápita de los hogares (sin aguinaldo, sin valor locativo, a "
    "precios corrientes), calculado por el observatorio",
}


class Calculo(NamedTuple):
    """Una fuente de valores calculados con los microdatos (regla 7): los ingresos (F3.9b2) o la pobreza (F6.5b)."""
    fuente_id: str
    patron: re.Pattern
    indicadores: dict[str, str]  # código → nombre
    unidad: str
    tema: str
    # (observaciones, fuentes) → advertencias; frena con ErrorCalculados (p. ej. el Mapa 1 de la pobreza, AC-PB22)
    control: Callable[[pd.DataFrame, dict], list[str]] | None = None


INGRESOS = Calculo(FUENTE_ID, PATRON, INDICADORES, "pesos corrientes por mes", "Ingresos")
COLUMNAS_ARCHIVO = ["indicador", "territorio_id", "periodo", "valor", "margen_error_95", "cv", "n_hogares",
                    "efecto_diseno", "metodo", "microdatos_url", "microdatos_sha256", "microdatos_bajada"]


class ErrorCalculados(ValueError):
    pass


def leer_archivo(path: Path, cfg: Calculo = INGRESOS) -> pd.DataFrame:
    anio = cfg.patron.fullmatch(path.name).group(1)
    a = pd.read_csv(path, dtype={"periodo": str})
    errores = []
    if a.columns.tolist() != COLUMNAS_ARCHIVO:
        raise ErrorCalculados(f"{path.name}: columnas {a.columns.tolist()}, se esperaban {COLUMNAS_ARCHIVO}")
    if set(a.indicador) - set(cfg.indicadores):
        errores.append(f"indicadores desconocidos {sorted(set(a.indicador) - set(cfg.indicadores))}")
    if not a.territorio_id.str.fullmatch(r"INE-2023/departamento/\d{2}").all():
        errores.append("solo se calculan departamentos (AC-I26)")
    if (a.periodo != anio).any():
        errores.append(f"el período tiene que ser {anio}, el año del archivo")
    if a.duplicated(["indicador", "territorio_id"]).any():
        errores.append("valores repetidos")
    numeros = a[["valor", "margen_error_95", "cv", "n_hogares", "efecto_diseno"]]
    if numeros.isna().any().any() or numeros.le(0).any().any() or (a.cv > CV_MAXIMO).any():
        errores.append("CV mayor a 15 %, o valores, márgenes, CV, hogares o efectos de diseño vacíos o no positivos "
                       "(AC-I27, AC-I29)")
    procedencia = ["microdatos_url", "microdatos_sha256", "microdatos_bajada"]
    if a[["metodo", *procedencia]].isna().any().any() or (a[procedencia].nunique() != 1).any():
        errores.append("falta el método, o la procedencia de los microdatos no es una sola (AC-I27, AC-I31)")
    if errores:
        raise ErrorCalculados(f"{path.name}: " + "; ".join(errores))
    return a


def tablas(archivos: dict[Path, pd.DataFrame], cfg: Calculo = INGRESOS) -> tuple[pd.DataFrame, list[dict], pd.DataFrame]:
    obs, capturas, calc = [], [], []
    for path, a in archivos.items():
        meta = a.iloc[0]
        cap = nueva_captura(cfg.fuente_id, path.name, sha256_archivo(path), ahora(), url=meta.microdatos_url,
                            descargado=meta.microdatos_bajada)
        capturas.append(cap)
        anio = a.periodo.iloc[0]
        obs.append(a.assign(periodo_inicio=pd.Timestamp(f"{anio}-01-01").date(),
                            periodo_fin=pd.Timestamp(f"{anio}-12-31").date(), tipo_periodo="anio",
                            es_estimado=False, captura_id=cap["id"]))
        calc.append(a[COLUMNAS_CALCULO])
    return pd.concat(obs, ignore_index=True), capturas, pd.concat(calc, ignore_index=True)


def indicadores(cfg: Calculo = INGRESOS) -> pd.DataFrame:
    return pd.DataFrame([{"codigo": c, "nombre": n, "unidad": cfg.unidad, "tema": cfg.tema,
                          "columna_origen": "valor", "fuente_id": cfg.fuente_id, "nota": ETIQUETA,
                          "es_derivado": False, "formula": "", "es_calculado": True}
                         for c, n in cfg.indicadores.items()])


DEPARTAMENTOS = 19  # los del Censo 2023


def cargar(carpeta: Path, salida: Path, fuentes: dict, forzar: bool = False, cfg: Calculo = INGRESOS) -> dict:
    paths = sorted(p for p in carpeta.iterdir() if cfg.patron.fullmatch(p.name))
    if not paths:
        raise ErrorCalculados(f"no hay archivos {cfg.patron.pattern} en {carpeta}")
    obs, capturas, calc = tablas({p: leer_archivo(p, cfg) for p in paths}, cfg)
    advertencias = cfg.control(obs, fuentes) if cfg.control else []
    territorios = pd.read_parquet(salida / "territorios.parquet", columns=["id", "nivel"])
    faltan = set(obs.territorio_id) - set(territorios.id)
    if faltan:
        detalle = f"la geografía no tiene {len(faltan)} departamentos (p. ej. {sorted(faltan)[0]})"
        # Una geografía parcial (el fixture del Censo del CI, con 4 departamentos) no puede recibir los 19: se omite,
        # esté o no activa (#344). Con la geografía completa, un departamento que falta es un error.
        parcial = territorios.nivel.eq("departamento").sum() < DEPARTAMENTOS
        if parcial or fuentes[cfg.fuente_id].get("estado") != "activa":
            return {"resultado": "omitida", "fuente": cfg.fuente_id, "detalle": detalle}
        raise ErrorCalculados(detalle)
    # En Actions se bajan solo las tablas compartidas y el DuckDB: sin esto la carpeta de la fuente no existe y
    # cada corrida semanal daría «reprocesado» (y un release sin cambios).
    reconstruir_carpetas(salida)
    historial = Historial(salida)
    fuente_id = cfg.fuente_id
    hechas = set(historial.leer().query("fuente_id == @fuente_id and resultado in ('nuevo', 'reprocesado')").sha256)
    shas = {c["sha256"] for c in capturas}
    if not forzar and shas <= hechas and (carpeta_fuente(salida, fuente_id) / "calculos.parquet").exists():
        return {"resultado": "sin cambios", "fuente": fuente_id, "observaciones": len(obs)}
    resultado = "reprocesado" if shas <= hechas else "nuevo"
    escribir_fuente(salida, fuente_id, obs, tabla_capturas(capturas), indicadores(cfg), calc)
    combinar(salida, fuentes)
    for c in capturas:
        historial.agregar(c, resultado, f"advertencias: {'; '.join(advertencias)}" if advertencias else "")
    return {"resultado": resultado, "fuente": fuente_id, "observaciones": len(obs),
            "periodos": sorted(set(obs.periodo)), "advertencias": advertencias}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path, help="carpeta con los archivos agregados (fuentes/calculados)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="procesar aunque los archivos no hayan cambiado")
    args = ap.parse_args(argv)
    r = cargar(args.carpeta, args.salida, cargar_fuentes(args.fuentes), args.forzar)
    print(json.dumps(r, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
