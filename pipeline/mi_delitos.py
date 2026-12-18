"""F5.5 (#309): conteos anuales de delitos del Ministerio del Interior por indicador × territorio.

Funciones puras sobre los dos CSV de *Delitos denunciados en el Uruguay* (leídos con duckdb en streaming, sin cargar
el archivo de 383 MB en memoria). La captura, la carga y las tasas son de F5.6.

- **Año:** de FECHA (`DD.MM.AAAA`); si difiere de AÑO es advertencia, con la cantidad de filas (AC-C9).
- **Años completos** (AC-C10): un año entra si el archivo tiene hechos de un año posterior, o si la última FECHA es
  desde el 1/12 y el `last_modified` del recurso es posterior al 31/12 de ese año.
- **Indicadores** (AC-C11): homicidios en víctimas; los otros cinco en denuncias, con tentativas.
- **Territorios** (AC-C12): país con todas las filas (cárceles incluidas); departamento por nombre normalizado
  (cárceles en ninguno); seccional por (departamento, número) entre los códigos de la capa; barrio de Montevideo por
  `fuentes/mi_barrios_ine2023.csv` (solo otros delitos). Un departamento o barrio desconocido detiene la corrida.
  Las filas sin seccional o sin barrio se cuentan por tipo, para el reporte.
- **Cárceles** (AC-C25, #416): las víctimas en centros carcelarios, que el país incluye y ningún departamento, son además
  un indicador propio del país, contado de sus filas (no por resta). No tiene tasa ni entra al mapa.
- **Ceros** (AC-C20): cada territorio del nivel lleva un valor por indicador y año cargado; sin casos, 0.
- Los conteos son valores publicados (D5): `es_derivado = false`, con la nota de abajo.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import pandas as pd
from territorios_2023 import NOMBRES_DEPTO, tid

from comun.registro import RAIZ

FUENTE_ID = "mi_delitos"
VERSION_GEO_MI = "MI-2025"
PAIS = "INE-2023/pais/UY"
PRIMER_ANIO = 2013  # AC-C20: series desde 2013 (una fecha errónea anterior no agrega años de ceros)
CARCELES = "CENTROS CARCELARIOS"
NOTA = "Agregado por el observatorio a partir de los registros del MI."
BARRIOS_CSV = RAIZ / "fuentes" / "mi_barrios_ine2023.csv"

# código → (nombre, unidad, DELITO en el archivo de otros delitos; None = archivo de homicidios)
INDICADORES = {
    "crim_homicidios": ("Homicidios dolosos consumados", "víctimas", None),
    "crim_rapinas": ("Rapiñas denunciadas", "denuncias", "RAPIÑA"),
    "crim_hurtos": ("Hurtos denunciados", "denuncias", "HURTO"),
    "crim_violencia_domestica": ("Denuncias de violencia doméstica", "denuncias", "VIOLENCIA DOMÉSTICA"),
    "crim_lesiones": ("Lesiones denunciadas", "denuncias", "LESIONES"),
    "crim_abigeatos": ("Abigeatos denunciados", "denuncias", "ABIGEATO"),
}
# Aparte de INDICADORES: no es otro delito sino una parte de los homicidios del país, sin tasa ni otros niveles
HOMICIDIOS_CARCELES = "crim_homicidios_carceles"
NOTA_CARCELES = (NOTA + " Son las víctimas que el archivo registra en «CENTROS CARCELARIOS»: están incluidas en los homicidios "
                 "del país y en los de ningún departamento.")
POR_DELITO = {d: c for c, (_, _, d) in INDICADORES.items() if d}


class ErrorDelitos(ValueError):
    pass


@dataclass
class Archivo:
    """Un recurso del MI: el CSV (o .csv.gz) y su `last_modified` en CKAN."""
    path: Path
    last_modified: dt.datetime


RESTOS = ["indicador", "anio", "nivel", "padre", "tipo", "n"]


@dataclass
class Conteos:
    obs: pd.DataFrame
    anios: list[int]
    advertencias: list[str] = field(default_factory=list)
    sin_seccional: dict[str, int] = field(default_factory=dict)  # tipo → filas (de los años cargados)
    sin_barrio: dict[str, int] = field(default_factory=dict)
    # Filas que no entran en ningún territorio de `nivel`, con el territorio que las contiene (`padre`), para los
    # controles de sumas (AC-C17 a AC-C19)
    restos: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=RESTOS))
    descartados: dict[int, int] = field(default_factory=dict)  # año del archivo que no se carga → filas


def plegar(texto: str) -> str:
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().upper().strip()


def deptos_por_nombre() -> dict[str, str]:
    return {plegar(n): c for c, n in NOMBRES_DEPTO.items()}


def barrios_ine() -> dict[str, str]:
    """Nombre del barrio en el MI → código de barrio INE 2023."""
    with open(BARRIOS_CSV, encoding="utf-8") as f:
        return {r["barrio_mi"]: r["codigo_ine2023"] for r in csv.DictReader(f)}


def leer(con: duckdb.DuckDBPyConnection, archivo: Path, homicidios: bool) -> str:
    """Crea la vista `filas` (indicador, anio, anio_col, depto, jurisdiccion, barrio, fecha) sobre el CSV."""
    if homicidios:
        sql = f"""SELECT 'crim_homicidios' AS indicador, strptime(FECHA, '%d.%m.%Y')::DATE AS fecha,
                         "AÑO" AS anio_col, DEPARTAMENTO AS depto, JURISDICCION AS jurisdiccion, NULL AS barrio
                  FROM read_csv('{archivo}', delim=',', header=true, all_varchar=true)"""
    else:
        casos = " ".join(f"WHEN '{d}' THEN '{c}'" for d, c in POR_DELITO.items())
        sql = f"""SELECT CASE DELITO {casos} END AS indicador, strptime(FECHA, '%d.%m.%Y')::DATE AS fecha,
                         "AÑO" AS anio_col, DEPTO AS depto, JURISDICCION AS jurisdiccion,
                         BARRIO_MONTEVIDEO AS barrio, DELITO AS delito
                  FROM read_csv('{archivo}', delim=';', header=true, all_varchar=true)"""
        desconocidos = con.sql(f"SELECT DISTINCT delito FROM ({sql}) WHERE indicador IS NULL").fetchall()
        if desconocidos:
            raise ErrorDelitos(f"DELITO desconocido en {archivo.name}: {[d for d, in desconocidos]}")
    con.execute(f"CREATE OR REPLACE TEMP VIEW filas AS SELECT *, year(fecha) AS anio FROM ({sql})")
    return "filas"


def anios_completos(primero: int, ultima_fecha: dt.date, last_modified: dt.datetime) -> list[int]:
    """AC-C10: hasta el último año completo."""
    ultimo = ultima_fecha.year
    completo = ultima_fecha >= dt.date(ultimo, 12, 1) and last_modified.date() > dt.date(ultimo, 12, 31)
    return list(range(max(primero, PRIMER_ANIO), ultimo + 1 if completo else ultimo))


def contar_archivo(archivo: Archivo, homicidios: bool, seccionales: set[str], barrios: dict[str, str]) -> Conteos:
    con = duckdb.connect()
    con.execute("SET memory_limit = '700MB'")
    con.execute("SET preserve_insertion_order = false")
    leer(con, archivo.path, homicidios)
    primero, ultima, dif = con.sql("SELECT min(anio), max(fecha), count(*) FILTER (anio::VARCHAR <> anio_col) "
                                   "FROM filas").fetchall()[0]
    anios = anios_completos(primero, ultima, archivo.last_modified)
    advertencias = [f"{archivo.path.name}: {dif} filas con AÑO distinto del año de FECHA"] if dif else []
    # Una fila por combinación (indicador, año, depto, jurisdicción, barrio): el archivo se recorre una vez. Todos los
    # años, para que un nombre desconocido frene aunque aparezca solo en el año incompleto.
    g = con.sql("SELECT indicador, anio, depto, jurisdiccion, barrio, count(*) AS n FROM filas GROUP BY ALL").df()
    con.close()
    descartados = {int(a): int(n) for a, n in g[~g.anio.isin(anios)].groupby("anio").n.sum().items()}
    if not anios:
        return Conteos(pd.DataFrame(), anios, advertencias, descartados=descartados)
    c = agrupar(g, anios, homicidios, seccionales, barrios, advertencias)
    c.descartados = descartados
    return c


def agrupar(g: pd.DataFrame, anios: list[int], homicidios: bool, seccionales: set[str], barrios: dict[str, str],
            advertencias: list[str]) -> Conteos:
    """De los grupos (indicador, anio, depto, jurisdiccion, barrio, n) a los conteos por territorio."""
    por_nombre = deptos_por_nombre()
    g = g.copy()
    g["depto_cod"] = g.depto.map(lambda d: None if d == CARCELES else por_nombre.get(plegar(d), "?"))
    desconocidos = sorted(g.loc[g.depto_cod == "?", "depto"].unique())
    if desconocidos:
        raise ErrorDelitos(f"Departamentos desconocidos: {desconocidos}")
    if not homicidios:
        mvd = g.depto_cod == "01"
        desconocidos = sorted(set(g.loc[mvd, "barrio"].fillna("(vacío)")) - set(barrios) - {"SIN CLASIFICAR"})
        if desconocidos:
            raise ErrorDelitos(f"Barrios de Montevideo sin correspondencia en {BARRIOS_CSV.name}: {desconocidos}")
    g = g[g.anio.isin(anios)].copy()

    num = g.jurisdiccion.str.extract(r"^SECCIONAL (\d+)$", expand=False)
    codigo = g.depto_cod.fillna("") + num.fillna("").str.zfill(2)
    con_poligono = g.depto_cod.notna() & num.notna() & codigo.isin(seccionales)
    g["seccional"] = codigo.where(con_poligono)
    tipo = g.jurisdiccion.fillna("(vacío)").where(num.isna(), "seccional sin polígono (" + g.depto.astype(str) + " " + num + ")")
    tipo = tipo.where(g.depto_cod.notna(), CARCELES)
    sin_seccional = g[~con_poligono].assign(tipo=tipo).groupby("tipo").n.sum().astype(int).to_dict()
    en_depto = g.depto_cod.notna()
    padre = "INE-2023/departamento/" + g.depto_cod.fillna("")
    restos = [g[~en_depto].assign(nivel="departamento", padre=PAIS, tipo=CARCELES),
              g[en_depto & ~con_poligono].assign(nivel="seccional_policial", padre=padre, tipo=tipo)]

    sin_barrio = {}
    if not homicidios:
        mvd = g.depto_cod == "01"
        g["barrio_cod"] = g.barrio.map(barrios).where(mvd)
        sin_barrio = g[mvd & g.barrio_cod.isna()].groupby("barrio").n.sum().astype(int).to_dict()
        restos.append(g[mvd & g.barrio_cod.isna()].assign(nivel="barrio_mvd", padre=padre, tipo=g.barrio))

    indicadores = sorted(g.indicador.unique()) if homicidios else [c for c in INDICADORES if INDICADORES[c][2]]
    niveles = [(PAIS, None, [PAIS]),
               ("departamento", "depto_cod", [tid("departamento", c) for c in NOMBRES_DEPTO]),
               ("seccional_policial", "seccional", [f"{VERSION_GEO_MI}/seccional_policial/{c}"
                                                    for c in sorted(seccionales)])]
    if not homicidios:
        niveles.append(("barrio_mvd", "barrio_cod", [tid("barrio_mvd", c) for c in sorted(set(barrios.values()))]))
    partes = []
    for nivel, col, universo in niveles:
        if col is None:
            s = g.assign(territorio_id=PAIS)
        else:
            s = g[g[col].notna()]
            prefijo = f"{VERSION_GEO_MI}/{nivel}/" if nivel == "seccional_policial" else f"INE-2023/{nivel}/"
            s = s.assign(territorio_id=prefijo + s[col])
        conteo = s.groupby(["indicador", "territorio_id", "anio"]).n.sum()
        completo = pd.MultiIndex.from_product([indicadores, universo, anios], names=conteo.index.names)
        partes.append(conteo.reindex(completo, fill_value=0))  # AC-C20: sin casos es 0
    if homicidios:  # #416: contadas de sus filas; un año sin ninguna es 0 (AC-C20)
        n = g[g.depto == CARCELES].groupby("anio").n.sum()
        indice = pd.MultiIndex.from_product([[HOMICIDIOS_CARCELES], [PAIS], anios],
                                            names=["indicador", "territorio_id", "anio"])
        partes.append(pd.Series(n.reindex(anios, fill_value=0).to_numpy(), index=indice))
    obs = pd.concat(partes).rename("valor").reset_index()
    r = pd.concat(restos, ignore_index=True).groupby(RESTOS[:-1], as_index=False).n.sum()
    return Conteos(observaciones(obs), anios, advertencias, sin_seccional, sin_barrio, r)


def observaciones(c: pd.DataFrame) -> pd.DataFrame:
    """Forma de `observaciones` (sin `captura_id`, que pone la carga de F5.6). AC-C9: períodos anuales."""
    anio = c.anio.astype(int)
    return pd.DataFrame({
        "indicador": c.indicador, "territorio_id": c.territorio_id, "periodo": anio.astype(str),
        "periodo_inicio": [dt.date(a, 1, 1) for a in anio], "periodo_fin": [dt.date(a, 12, 31) for a in anio],
        "tipo_periodo": "anio", "valor": c.valor.astype(float), "es_estimado": False,
    }).reset_index(drop=True)


def contar(homicidios: Archivo, otros: Archivo, seccionales: set[str],
           barrios: dict[str, str] | None = None) -> Conteos:
    """Conteos de los dos archivos. `seccionales`: los CODIGOSECC de la capa (F5.3)."""
    barrios = barrios_ine() if barrios is None else barrios
    h = contar_archivo(homicidios, True, seccionales, barrios)
    o = contar_archivo(otros, False, seccionales, barrios)
    sin_secc = {k: h.sin_seccional.get(k, 0) + o.sin_seccional.get(k, 0)
                for k in set(h.sin_seccional) | set(o.sin_seccional)}
    return Conteos(pd.concat([h.obs, o.obs], ignore_index=True), sorted(set(h.anios) | set(o.anios)),
                   h.advertencias + o.advertencias, sin_secc, o.sin_barrio,
                   pd.concat([h.restos, o.restos], ignore_index=True))


def indicadores() -> pd.DataFrame:
    return pd.DataFrame([{"codigo": c, "nombre": n, "unidad": u, "tema": "Seguridad",
                          "columna_origen": "DELITO = " + d if d else "una fila por víctima",
                          "fuente_id": FUENTE_ID, "nota": NOTA, "es_derivado": False, "formula": ""}
                         for c, (n, u, d) in INDICADORES.items()]
                        + [{"codigo": HOMICIDIOS_CARCELES, "nombre": "Homicidios dolosos consumados en cárceles",
                            "unidad": "víctimas", "tema": "Seguridad",
                            "columna_origen": f"una fila por víctima, DEPARTAMENTO = {CARCELES}", "fuente_id": FUENTE_ID,
                            "nota": NOTA_CARCELES, "es_derivado": False, "formula": ""}])


def codigos_de_seccional(texto: str) -> set[str]:
    """Los CODIGOSECC de un KML de seccionales (para tests y controles; la capa la arma F5.3)."""
    return set(re.findall(r"CODIGOSECC</td>\s*<td>(\d{4})</td>", texto))
