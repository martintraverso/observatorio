"""F5.4 (#308): población anual por departamento, INE revisión 2025 (insumo de las tasas de delitos, AC-C14).

Dos fuentes del registro usan este script, cada una con su planilla (respuesta del mantenedor en #308):
- `ine_poblacion_estimaciones_rev2025` (A.1.2 Departamentos, 1996–2023) → `pob_estimada_30jun`;
- `ine_poblacion_proyecciones_rev2025` (B.1.2 Departamentos, 2024–2045) → `pob_proyectada_30jun`, solo hasta el
  año en curso: los años futuros entran a medida que llegan.

Cada planilla tiene la hoja «Uruguay» y una por departamento: años en la fila 5 (desde la columna B, alguno con
llamada a nota, p. ej. «2023*») y «Ambos sexos» en la fila 6. Los valores se guardan como se publican (con
decimales). Controles: los 19 departamentos suman la hoja Uruguay (± 1 por año); en las estimaciones, 2023 cerca
del Censo 2023 (advertencia si difiere más de 2 %).

Uso: python pipeline/ine_poblacion.py <planilla.xlsx> [--salida datos/salida] [--fuentes fuentes/] [--forzar]
     [--hoy AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
from territorios_2023 import NOMBRES_DEPTO, tid

from comun.capturas import Historial, ahora, nueva_captura, tabla_capturas
from comun.huella import sha256_archivo
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import carpeta_fuente, combinar, escribir_fuente
from comun.xlsx import leer_hoja, nombres_de_hojas

INDICADORES = {
    "ine_poblacion_estimaciones_rev2025": {
        "codigo": "pob_estimada_30jun", "palabra": "estimada",
        "nombre": "Población estimada al 30 de junio",
        "nota": "Estimación intercensal del INE, revisión 2025 (base Censo 2023).",
    },
    "ine_poblacion_proyecciones_rev2025": {
        "codigo": "pob_proyectada_30jun", "palabra": "proyectada",
        "nombre": "Población proyectada al 30 de junio",
        "nota": "Proyección del INE, revisión 2025 (base Censo 2023). Se cargan los años hasta el año en curso.",
    },
}
CENSO_2023 = 3_499_451
TOLERANCIA_CENSO = 0.02
MARCA_FIN = "<!-- /{} -->"


class ErrorPoblacion(ValueError):
    pass


def plegar(texto: str) -> str:
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower().strip()


def fuente_de(original: Path, fuentes: dict) -> dict:
    """La fuente del registro cuyo `archivo_original` es esta planilla."""
    for f in fuentes.values():
        if f.get("archivo_original") == original.name and f.get("id") in INDICADORES:
            return f
    raise ErrorPoblacion(f"Ninguna fuente de población del registro tiene archivo_original = {original.name}")


def leer_hoja_poblacion(xlsx: bytes, hoja: str, palabra: str) -> dict[int, float]:
    """{año: población de ambos sexos} de una hoja. Falla si el título o la estructura no son los esperados."""
    celdas, _ = leer_hoja(xlsx, hoja)
    titulo = str(celdas.get(1, {}).get(1, ""))
    if f"población {palabra} al 30 de junio" not in titulo.lower():
        raise ErrorPoblacion(f"Hoja {hoja!r}: título inesperado {titulo!r}")
    if celdas.get(6, {}).get(1) != "Ambos sexos":
        raise ErrorPoblacion(f"Hoja {hoja!r}: la fila 6 no es «Ambos sexos»")
    valores = {}
    for col, anio in sorted(celdas.get(5, {}).items()):
        if col == 1:
            continue
        m = re.fullmatch(r"(\d{4})(?:\.0)?\*?", str(anio).strip())
        if not m:
            raise ErrorPoblacion(f"Hoja {hoja!r}: encabezado de año inesperado {anio!r}")
        v = celdas[6].get(col)
        if not isinstance(v, float) or v <= 0:
            raise ErrorPoblacion(f"Hoja {hoja!r}, {m.group(1)}: valor inválido {v!r}")
        valores[int(m.group(1))] = v
    return valores


def leer_planilla(xlsx: bytes, palabra: str) -> dict[str, dict[int, float]]:
    """{territorio_id: {año: valor}}: «Uruguay» → país, cada hoja de departamento por nombre (sin tildes), con los 19
    nombres oficiales del Censo. Una hoja que no es ninguno, o un departamento sin hoja, hace fallar la carga."""
    por_nombre = {plegar(n): tid("departamento", c) for c, n in NOMBRES_DEPTO.items()}
    datos, sin_mapear = {}, []
    for hoja in nombres_de_hojas(xlsx):
        if plegar(hoja) == "uruguay":
            territorio = "INE-2023/pais/UY"
        elif plegar(hoja) in por_nombre:
            territorio = por_nombre[plegar(hoja)]
        else:
            sin_mapear.append(hoja)
            continue
        datos[territorio] = leer_hoja_poblacion(xlsx, hoja, palabra)
    if sin_mapear:
        raise ErrorPoblacion(f"Hojas que no son Uruguay ni un departamento: {sin_mapear}")
    faltan = sorted(set(por_nombre.values()) - set(datos))
    if "INE-2023/pais/UY" not in datos or faltan:
        raise ErrorPoblacion(f"Faltan hojas: {'Uruguay ' if 'INE-2023/pais/UY' not in datos else ''}{faltan}")
    return datos


def controles(datos: dict[str, dict[int, float]], codigo: str) -> tuple[list[str], list[str]]:
    """(errores, advertencias). Los departamentos suman el país ± 1 en cada año; 2023 cerca del Censo."""
    errores, advertencias = [], []
    pais = datos["INE-2023/pais/UY"]
    for anio, total in sorted(pais.items()):
        suma = sum(v[anio] for t, v in datos.items() if t != "INE-2023/pais/UY")
        if abs(suma - total) > 1:
            errores.append(f"{anio}: los departamentos suman {suma:,.0f} y el país {total:,.0f}")
    if codigo == "pob_estimada_30jun" and 2023 in pais:
        dif = pais[2023] / CENSO_2023 - 1
        if abs(dif) > TOLERANCIA_CENSO:
            advertencias.append(f"2023: {pais[2023]:,.0f} difiere {dif:+.1%} del Censo 2023 ({CENSO_2023:,})")
    return errores, advertencias


def observaciones(datos: dict[str, dict[int, float]], codigo: str, captura_id: str, hasta: int | None) -> pd.DataFrame:
    filas = [{"indicador": codigo, "territorio_id": t, "periodo": str(a), "periodo_inicio": f"{a}-01-01",
              "periodo_fin": f"{a}-12-31", "tipo_periodo": "anio", "valor": v, "es_estimado": False,
              "captura_id": captura_id}
             for t, serie in datos.items() for a, v in sorted(serie.items()) if hasta is None or a <= hasta]
    obs = pd.DataFrame(filas)
    for c in ("periodo_inicio", "periodo_fin"):
        obs[c] = pd.to_datetime(obs[c]).dt.date
    return obs


def indicadores(fuente_id: str) -> pd.DataFrame:
    i = INDICADORES[fuente_id]
    return pd.DataFrame([{"codigo": i["codigo"], "nombre": i["nombre"], "unidad": "personas", "tema": "Población",
                          "columna_origen": "Ambos sexos", "fuente_id": fuente_id, "nota": i["nota"],
                          "es_derivado": False, "formula": ""}])


def seccion_reporte(fuente: dict, obs: pd.DataFrame, advertencias: list[str]) -> list[str]:
    pais = obs[obs.territorio_id == "INE-2023/pais/UY"].sort_values("periodo")
    ultimo = pais.iloc[-1]
    return [f"## {fuente['nombre']} ({INDICADORES[fuente['id']]['codigo']})", "",
            f"- Años cargados: {pais.periodo.iloc[0]}–{ultimo.periodo} · país y 19 departamentos.",
            f"- País {ultimo.periodo}: {ultimo.valor:,.0f} personas.".replace(",", "."),
            "- Control: los departamentos suman el país en todos los años (± 1).",
            *[f"- Advertencia: {a}" for a in advertencias]]


def escribir_reporte(salida: Path, fuente_id: str, seccion: list[str]) -> None:
    path = salida / "reporte_validacion.md"
    if not path.exists():
        return
    marca, fin = f"<!-- {fuente_id} -->", MARCA_FIN.format(fuente_id)
    bloque = "\n".join([marca, *seccion, fin])
    texto = path.read_text(encoding="utf-8")
    if marca in texto and fin in texto:
        texto = texto[:texto.index(marca)] + bloque + texto[texto.index(fin) + len(fin):]
    else:
        texto = texto.rstrip("\n") + "\n\n" + bloque + "\n"
    path.write_text(texto, encoding="utf-8")


def cargar(original: Path, salida: Path, fuentes: dict, forzar: bool = False, hoy: dt.date | None = None) -> dict:
    fuente = fuente_de(original, fuentes)
    fid, codigo = fuente["id"], INDICADORES[fuente["id"]]["codigo"]
    hoy = hoy or dt.date.today()
    hasta = hoy.year if codigo == "pob_proyectada_30jun" else None
    sha = sha256_archivo(original)
    captura = nueva_captura(fid, original.name, sha, ahora(), url=fuente.get("url_descarga"))
    historial = Historial(salida)
    previa = historial.ultima_procesada(fid)
    previas = carpeta_fuente(salida, fid) / "observaciones.parquet"
    datos = leer_planilla(original.read_bytes(), INDICADORES[fid]["palabra"])
    errores, advertencias = controles(datos, codigo)
    if errores:
        historial.agregar(captura, "error", "; ".join(errores))
        raise ErrorPoblacion("Controles de población:\n  " + "\n  ".join(errores))
    obs = observaciones(datos, codigo, captura["id"], hasta)
    if (not forzar and previa and previa["sha256"] == sha and previas.exists()
            and set(pd.read_parquet(previas, columns=["periodo"]).periodo) == set(obs.periodo)):
        return {"resultado": "sin cambios", "fuente": fid, "observaciones": len(obs)}
    resultado = "reprocesado" if previa and previa["sha256"] == sha else "nuevo"
    escribir_fuente(salida, fid, obs, tabla_capturas([captura]), indicadores(fid))
    combinar(salida, fuentes)
    historial.agregar(captura, resultado)
    escribir_reporte(salida, fid, seccion_reporte(fuente, obs, advertencias))
    return {"resultado": resultado, "fuente": fid, "observaciones": len(obs),
            "periodos": f"{obs.periodo.min()}–{obs.periodo.max()}", "advertencias": advertencias}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original", type=Path, help="planilla del INE (archivo_original de la fuente)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="procesar aunque la planilla no haya cambiado")
    ap.add_argument("--hoy", type=dt.date.fromisoformat, help="fecha de la corrida (para los tests)")
    args = ap.parse_args(argv)
    r = cargar(args.original, args.salida, cargar_fuentes(args.fuentes), args.forzar, args.hoy)
    print(json.dumps(r, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
