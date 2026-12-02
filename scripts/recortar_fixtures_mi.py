"""Recorta fixtures chicos de los originales del Ministerio del Interior (F5.1, #304).

    python scripts/recortar_fixtures_mi.py --homicidios <homicidios_dolosos_consumados.csv> \
        --otros <otros-delitos-2.csv> --kml <seccionalespoliciales-kml.kml> --salida tests/fixtures/mi_delitos

Las filas elegidas se copian byte a byte (mismas columnas, separadores, comillas, BOM y fin de línea) y en el orden
del original. Los CSV se recorren línea por línea, así que el de 383 MB nunca se carga entero (el KML, de 23 MB, sí).

Qué se guarda:
- 6 seccionales del KML (una de Tacuarembó, que el MI escribe «TACUEREMBO») y, de cada delito, año y seccional
  elegida, hasta FILAS_POR_GRUPO filas de 2013, 2024, 2025 y 2026 (2026 está incompleto: prueba AC-C10);
- los casos borde: CENTROS CARCELARIOS (homicidios), PREFECTURA, POLICÍA MARÍTIMA, SIN CLASIFICAR, SIN DATO,
  NO CORRESPONDE, Paysandú 13 (seccional suprimida, sin polígono), barrio SIN CLASIFICAR, tentativas y un
  departamento sin seccional elegida (Flores).
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from collections import Counter
from pathlib import Path

# CODIGOSECC del KML → (departamento como lo escriben los CSV, número de seccional).
SECCIONALES = {
    "0110": ("MONTEVIDEO", 10),
    "0116": ("MONTEVIDEO", 16),
    "0328": ("CANELONES", 28),
    "1001": ("MALDONADO", 1),
    "1101": ("PAYSANDU", 1),
    "1801": ("TACUAREMBO", 1),
}
ANIOS = {"2013", "2024", "2025", "2026"}
FILAS_POR_GRUPO = 3
FILAS_POR_CASO = 3


def _casos_borde(fila: dict, depto: str) -> list[str]:
    """Etiquetas de caso borde de una fila (una fila puede servir para varios)."""
    juris = fila["JURISDICCION"]
    casos = []
    if depto == "CENTROS CARCELARIOS":
        casos.append("carcel")
    if not juris.startswith("SECCIONAL "):
        casos.append(f"juris:{juris}")
    if depto == "PAYSANDU" and juris == "SECCIONAL 13":
        casos.append("paysandu13")
    if depto == "TREINTA Y TRES" and juris == "SECCIONAL 11":
        casos.append("tyt11")
    if fila.get("BARRIO_MONTEVIDEO") == "SIN CLASIFICAR":
        casos.append("barrio_sin_clasificar")
    if fila.get("TENTATIVA") == "SI":
        casos.append(f"tentativa:{fila.get('DELITO')}")
    if depto == "FLORES":
        casos.append(f"flores:{fila.get('DELITO', 'HOMICIDIO')}")
    return casos


def recortar_csv(origen: Path, destino: Path, sep: str, col_depto: str) -> Counter:
    """Copia la cabecera y las filas elegidas, sin tocar sus bytes. Devuelve cuántas filas hay por motivo."""
    elegidas_por_seccional = {v: k for k, v in SECCIONALES.items()}
    cuenta: Counter = Counter()
    with origen.open("rb") as f, destino.open("wb") as out:
        cabecera = f.readline()
        out.write(cabecera)
        texto = cabecera.decode("utf-8-sig")
        columnas = next(csv.reader([texto], delimiter=sep))
        for linea in f:
            valores = next(csv.reader(io.StringIO(linea.decode("utf-8")), delimiter=sep))
            fila = dict(zip(columnas, valores, strict=True))
            depto, juris, anio = fila[col_depto], fila["JURISDICCION"], fila["AÑO"]
            motivos = []
            m = re.fullmatch(r"SECCIONAL (\d+)", juris)
            if anio in ANIOS and m and (depto, int(m.group(1))) in elegidas_por_seccional:
                motivos.append(f"grupo:{fila.get('DELITO', 'HOMICIDIO')}:{anio}:{depto}:{m.group(1)}")
            motivos += [f"caso:{c}" for c in _casos_borde(fila, depto)]
            tope = {m: FILAS_POR_GRUPO if m.startswith("grupo:") else FILAS_POR_CASO for m in motivos}
            if any(cuenta[mo] < tope[mo] for mo in motivos):
                out.write(linea)
                for mo in motivos:
                    cuenta[mo] += 1
                cuenta["filas"] += 1
    return cuenta


def recortar_kml(origen: Path, destino: Path) -> list[str]:
    """Deja solo los Placemark de SECCIONALES; el resto del documento queda igual."""
    texto = origen.read_bytes().decode("utf-8")
    partes = re.split(r"(<Placemark\b.*?</Placemark>)", texto, flags=re.S)
    guardadas, salida = [], []
    for p in partes:
        if p.startswith("<Placemark"):
            m = re.search(r"<td>CODIGOSECC</td>\s*<td>([^<]*)</td>", p)
            if not m or m.group(1) not in SECCIONALES:
                continue
            guardadas.append(m.group(1))
        salida.append(p)
    # El blanco entre Placemark borrados queda: no cambia el contenido del KML.
    destino.write_bytes("".join(salida).encode("utf-8"))
    return guardadas


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--homicidios", type=Path, required=True)
    p.add_argument("--otros", type=Path, required=True)
    p.add_argument("--kml", type=Path, required=True)
    p.add_argument("--salida", type=Path, default=Path("tests/fixtures/mi_delitos"))
    a = p.parse_args()
    a.salida.mkdir(parents=True, exist_ok=True)
    h = recortar_csv(a.homicidios, a.salida / a.homicidios.name, ",", "DEPARTAMENTO")
    o = recortar_csv(a.otros, a.salida / a.otros.name, ";", "DEPTO")
    k = recortar_kml(a.kml, a.salida / a.kml.name)
    print(f"homicidios: {h['filas']} filas · otros delitos: {o['filas']} filas · seccionales: {sorted(k)}")


if __name__ == "__main__":
    main()
