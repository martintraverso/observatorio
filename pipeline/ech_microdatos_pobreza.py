"""F6.5b (#467): pobreza por departamento calculada por el observatorio con los microdatos de la ECH (AC-PB17…PB24).

Lee los archivos agregados `fuentes/calculados/ech_pobreza_departamentos_<año>.csv`, que el mantenedor genera en local
con `scripts/ech_microdatos_pobreza_calcular.py` (F6.5a, #466), con el cargador de los ingresos calculados
(`ech_microdatos.cargar`, F3.9b2). Así cada valor es `es_calculado` y lleva su método, su margen y su muestra en
`calculos`.

Control contra el Mapa 1 del informe del INE (AC-PB22). El registro trae la clase de cada departamento, transcripta
a mano de la imagen:
- un valor de hogares en otra clase es advertencia;
- a dos clases o más, el año no se carga.

Las clases nunca se cargan como valores.

Uso: python pipeline/ech_microdatos_pobreza.py fuentes/calculados [--salida datos/salida] [--fuentes fuentes/]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd
from ech_microdatos import Calculo, ErrorCalculados, cargar

from comun.registro import RAIZ, cargar_fuentes

FUENTE_ID = "ine_ech_microdatos_pobreza"
PATRON = re.compile(r"ech_pobreza_departamentos_(\d{4})\.csv")
INDICADORES = {
    "pobreza_personas_calc": "Personas bajo la línea de pobreza, calculado por el observatorio",
    "pobreza_hogares_calc": "Hogares bajo la línea de pobreza, calculado por el observatorio",
    "indigencia_personas_calc": "Personas bajo la línea de indigencia, calculado por el observatorio",
    "indigencia_hogares_calc": "Hogares bajo la línea de indigencia, calculado por el observatorio",
}
MAPA_INDICADOR = "pobreza_hogares_calc"  # el Mapa 1 es la incidencia en los hogares


def clase(valor: float, clases: list[dict]) -> int:
    """Número de clase (1 = la más baja) de un porcentaje, con los límites de la leyenda (un decimal, como el INE)."""
    v = round(valor, 1)
    for i, c in enumerate(clases, start=1):
        if v <= c["hasta"]:
            return i
    return len(clases) + 1  # por encima de la última: dos clases lejos de la penúltima, se frena


def control_mapa(obs: pd.DataFrame, fuentes: dict) -> list[str]:
    """AC-PB22: cada valor de hogares contra la clase transcripta del Mapa 1. Advertencias; frena a dos clases."""
    mapa = fuentes[FUENTE_ID].get("mapa", {})
    advertencias, lejos = [], []
    for anio, g in obs[obs.indicador == MAPA_INDICADOR].groupby("periodo"):
        if (m := mapa.get(int(anio))) is None:
            advertencias.append(f"{anio}: el registro no trae el Mapa 1; no se controla (AC-PB22)")
            continue
        for r in g.itertuples():
            codigo = r.territorio_id.rsplit("/", 1)[1]
            if codigo not in m["departamentos"]:
                raise ErrorCalculados(f"{anio}: el Mapa 1 del registro no trae el departamento {codigo}")
            esperada, calculada = m["departamentos"][codigo], clase(r.valor, m["clases"])
            if calculada != esperada:
                texto = (f"{anio} {r.territorio_id}: {r.valor:.1f} % cae en la clase {calculada}, el Mapa 1 del INE "
                         f"la pone en la {esperada}")
                (lejos if abs(calculada - esperada) >= 2 else advertencias).append(texto)
    if lejos:
        raise ErrorCalculados("a dos clases del Mapa 1, el año no se carga (AC-PB22): " + "; ".join(lejos))
    return advertencias


POBREZA = Calculo(FUENTE_ID, PATRON, INDICADORES, "%", "Pobreza", control_mapa)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path, help="carpeta con los archivos agregados (fuentes/calculados)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="procesar aunque los archivos no hayan cambiado")
    args = ap.parse_args(argv)
    r = cargar(args.carpeta, args.salida, cargar_fuentes(args.fuentes), args.forzar, POBREZA)
    print(json.dumps(r, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
