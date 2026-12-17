"""F5.3a (#320): las seccionales policiales del MI como territorios (nivel seccional_policial), con fuente propia.

Segundo script de geografía (D6): corre después del Censo, agrega sus filas a `territorios.parquet` y
`correspondencias.parquet` sin tocar las del Censo, y las vuelve a agregar si el Censo reescribió la geografía
(AC-C4b). Territorios según AC-C1 (padre por nombre, D12); la geometría del KML se guarda válida y sin Z, y
`coverage_simplify` va en la capa de la app (#321). Correspondencias `interseca` (AC-C4, D14): para cada segmento,
sección y barrio INE, `peso` = parte de su área dentro de cada seccional; se descartan astillas de borde menores a
PESO_MINIMO. `interseca` nunca se lee como pertenencia. Controles y advertencias: ver `validar`.

La corrida semanal pasa la carpeta de originales del MI: se carga solo la captura con el sha256 de `capa_aprobada` del
registro, aunque CKAN ya tenga otra (F5.8, AC-C23).

Uso: python pipeline/mi_seccionales.py <seccionales.kml | carpeta mi_delitos> [--salida datos/salida] [--esperado ESPERADO.yml]
     [--fuentes fuentes/] [--forzar]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
import yaml
from territorios_2023 import NOMBRES_DEPTO, PROYECCION_AREAS

from comun.capturas import Historial, ahora, nueva_captura
from comun.controles import Controles
from comun.huella import sha256_archivo
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import COLUMNAS_INDICADOR, COLUMNAS_OBSERVACION, combinar, escribir_fuente

FUENTE_ID = "mi_seccionales"
VERSION_GEO = "MI-2025"
NIVEL = "seccional_policial"
ESPERADO_COMPLETO = RAIZ / "pipeline" / "esperado" / "mi_seccionales_completo.yml"
CORRECCIONES = {"TACUEREMBO": "TACUAREMBO"}  # errata del MI en DEPARTAMEN
DESTINOS = ("segmento", "seccion", "barrio_mvd")  # unidades INE que se cruzan con las seccionales (AC-C4, D14)
PESO_MINIMO = 0.001
DENTRO_MINIMO = 0.95
TOLERANCIA_PESOS = 0.01
ATRIBUTOS = ("DEPARTAMEN", "SECCION", "NOMBRE_1", "CODIGODPTO", "CODIGOSECC")


class ErrorSeccionales(ValueError):
    pass


def plegar(texto: str) -> str:
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().upper().strip()


def capa_aprobada(carpeta: Path, fuente: dict) -> tuple[Path, dict]:
    """El KML aprobado en el registro y su captura (la guarda mi_delitos_captura.py)."""
    sha = fuente["capa_aprobada"]["sha256"]
    registro = json.loads((carpeta / "capturas.json").read_text(encoding="utf-8"))
    c = next((c for c in registro["capturas"] if c["sha256_original"] == sha), None)
    if c is None:
        raise ErrorSeccionales(f"La capa aprobada ({sha[:12]}) no está entre las capturas de {carpeta}")
    return carpeta.parent / c["archivo"], c


def leer_kml(path: Path) -> gpd.GeoDataFrame:
    """Los polígonos con sus atributos (que el MI pone en una tabla HTML dentro de <description>), en 2D."""
    g = gpd.read_file(path)
    attrs = [dict(re.findall(r"<td>([A-Z_0-9]+)</td>\s*<td>([^<]*)</td>", d or "")) for d in g["description"]]
    faltan = [a for a in ATRIBUTOS if any(a not in x for x in attrs)]
    if faltan:
        raise ErrorSeccionales(f"{path.name}: faltan atributos {faltan} en alguna seccional")
    out = gpd.GeoDataFrame(pd.DataFrame(attrs)[list(ATRIBUTOS)], geometry=shapely.force_2d(g.geometry.values),
                           crs=g.crs or 4326).to_crs(4326)
    out["geometry"] = shapely.make_valid(out.geometry.values)
    return out


def construir_territorios(kml: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, list[str]]:
    """AC-C1: id, nombre y padre de cada seccional, y las advertencias de código de departamento."""
    por_nombre = {plegar(n): c for c, n in NOMBRES_DEPTO.items()}
    nombre_depto = kml.DEPARTAMEN.map(lambda d: CORRECCIONES.get(plegar(d), plegar(d)))
    depto = nombre_depto.map(por_nombre)
    if depto.isna().any():
        raise ErrorSeccionales(f"Departamentos desconocidos: {sorted(kml.DEPARTAMEN[depto.isna()].unique())}")
    advertencias = [f"Seccional {c}: CODIGODPTO {cd} y el departamento {d} ({n}) por nombre"
                    for c, cd, d, n in zip(kml.CODIGOSECC, kml.CODIGODPTO, depto, kml.DEPARTAMEN) if cd != d]
    nombre = "Seccional " + kml.SECCION.astype(str).str.strip()
    nombre = nombre.where(kml.NOMBRE_1.str.strip() == "", nombre + " — " + kml.NOMBRE_1.str.strip())
    t = gpd.GeoDataFrame({
        "id": f"{VERSION_GEO}/{NIVEL}/" + kml.CODIGOSECC, "nivel": NIVEL, "codigo": kml.CODIGOSECC,
        "nombre": nombre, "depto": depto, "padre_id": "INE-2023/departamento/" + depto, "version_geo": VERSION_GEO,
    }, geometry=kml.geometry, crs=kml.crs)
    t["area_km2"] = t.geometry.to_crs(PROYECCION_AREAS).area / 1e6
    return t, advertencias


def construir_correspondencias(secc: gpd.GeoDataFrame, ine: gpd.GeoDataFrame) -> pd.DataFrame:
    """AC-C4: para cada unidad INE (segmento, sección, barrio), la parte de su área dentro de cada seccional."""
    s = secc[["id", "geometry"]].to_crs(PROYECCION_AREAS)
    u = ine[ine.nivel.isin(DESTINOS)][["id", "geometry"]].to_crs(PROYECCION_AREAS)
    pares = gpd.sjoin(u, s, predicate="intersects", lsuffix="u", rsuffix="s")
    if pares.empty:
        return pd.DataFrame(columns=["origen_id", "destino_id", "tipo", "peso", "metodo"])
    geo_s = s.set_index("id").geometry
    inter = shapely.intersection(pares.geometry.values, geo_s.loc[pares.id_s].values)
    peso = shapely.area(inter) / shapely.area(pares.geometry.values)
    c = pd.DataFrame({"origen_id": pares.id_u.values, "destino_id": pares.id_s.values, "tipo": "interseca",
                      "peso": peso, "metodo": "interseccion_area"})
    return c[c.peso >= PESO_MINIMO].reset_index(drop=True)


def validar(t: gpd.GeoDataFrame, corr: pd.DataFrame, ine: gpd.GeoDataFrame, esperado: dict,
            advertencias: list[str]) -> Controles:
    c = Controles()
    c.chk(f"{esperado['seccionales']} seccionales", len(t) == esperado["seccionales"], f"{len(t)} en el KML")
    c.chk("IDs únicos", t.id.is_unique, f"{len(t)} seccionales")
    c.chk("Geometrías válidas y no vacías", (t.geometry.is_valid & ~t.geometry.is_empty).all(),
          ", ".join(t.id[~t.geometry.is_valid | t.geometry.is_empty][:5]))
    total, meta, tol = t.area_km2.sum(), esperado["area_km2"], esperado["tolerancia_area"]
    c.chk(f"Área total {meta:,.0f} km² ± {tol:.0%}".replace(",", "."), abs(total / meta - 1) <= tol,
          f"{total:,.0f} km²".replace(",", "."))
    # Advertencias (AC-C1, AC-C2, AC-C4): van al reporte, no frenan
    deptos = ine[ine.nivel == "departamento"].set_index("id").geometry.to_crs(PROYECCION_AREAS)
    tp = t.to_crs(PROYECCION_AREAS)
    for i, padre, g in zip(tp.id, tp.padre_id, tp.geometry):
        if padre in deptos.index:
            dentro = shapely.area(shapely.intersection(g, deptos[padre])) / g.area
            if dentro < DENTRO_MINIMO:
                advertencias.append(f"{i}: {dentro:.1%} de su área dentro de {padre}")
    seg = corr[corr.origen_id.str.contains("/segmento/")].groupby("origen_id").peso.sum().reindex(
        ine.id[ine.nivel == "segmento"], fill_value=0)  # un segmento sin ninguna seccional suma 0
    fuera = seg[(seg - 1).abs() > TOLERANCIA_PESOS]
    if len(fuera):
        advertencias.append(f"{len(fuera)} segmentos con pesos que no suman 1 ± {TOLERANCIA_PESOS} (costa, "
                            f"Prefectura o fuera de la capa), p. ej. {', '.join(fuera.index[:3])}")
    return c


def escribir_reporte(salida: Path, c: Controles, t: gpd.GeoDataFrame, corr: pd.DataFrame,
                     advertencias: list[str]) -> None:
    path = salida / "reporte_validacion.md"
    if not path.exists():
        return
    marca, fin = f"<!-- {FUENTE_ID} -->", f"<!-- /{FUENTE_ID} -->"
    por_nivel = corr.origen_id.str.split("/").str[1].value_counts()
    bloque = "\n".join([
        marca, "## Seccionales policiales (MI)", "",
        f"- {len(t)} seccionales · {t.area_km2.sum():,.0f} km²".replace(",", "."),
        "- Correspondencias `interseca`: " + ", ".join(f"{n} {k}" for k, n in por_nivel.items()), "",
        *c.tabla_md(), "", *[f"- Advertencia: {a}" for a in advertencias], fin])
    texto = path.read_text(encoding="utf-8")
    if marca in texto and fin in texto:
        texto = texto[:texto.index(marca)] + bloque + texto[texto.index(fin) + len(fin):]
    else:
        texto = texto.rstrip("\n") + "\n\n" + bloque + "\n"
    path.write_text(texto, encoding="utf-8")


def vigentes(salida: Path) -> bool:
    """Las seccionales y sus correspondencias siguen en las tablas (el Censo no las reescribió)."""
    t, c = salida / "territorios.parquet", salida / "correspondencias.parquet"
    if not (t.exists() and c.exists()):
        return False
    return (pd.read_parquet(t, columns=["version_geo"]).version_geo.eq(VERSION_GEO).any()
            and pd.read_parquet(c, columns=["destino_id"]).destino_id.str.startswith(f"{VERSION_GEO}/").any())


def procesar(kml_path: Path, salida: Path, esperado: dict, fuentes: dict, captura: dict, resultado: str):
    territorios = gpd.read_parquet(salida / "territorios.parquet")
    ine = territorios[territorios.version_geo != VERSION_GEO]
    t, advertencias = construir_territorios(leer_kml(kml_path))
    corr = construir_correspondencias(t, ine)
    controles = validar(t, corr, ine, esperado, advertencias)
    if controles.fallas:
        return controles, {}
    todos = gpd.GeoDataFrame(pd.concat([ine, t], ignore_index=True), crs=territorios.crs)
    todos.to_parquet(salida / "territorios.parquet", index=False)
    previas = pd.read_parquet(salida / "correspondencias.parquet")
    previas = previas[~previas.destino_id.str.startswith(f"{VERSION_GEO}/")]
    pd.concat([previas, corr], ignore_index=True).to_parquet(salida / "correspondencias.parquet", index=False)
    # La fuente no tiene observaciones: su carpeta guarda la captura del KML
    escribir_fuente(salida, FUENTE_ID, pd.DataFrame(columns=COLUMNAS_OBSERVACION), [captura],
                    pd.DataFrame(columns=COLUMNAS_INDICADOR))
    combinar(salida, fuentes)
    escribir_reporte(salida, controles, t, corr, advertencias)
    return controles, {"resultado": resultado, "seccionales": len(t), "correspondencias": len(corr),
                       "area_km2": round(float(t.area_km2.sum())), "advertencias": len(advertencias)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kml", type=Path, help="capa de seccionales policiales (KML del MI)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--esperado", type=Path, default=ESPERADO_COMPLETO)
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="procesar aunque el KML no haya cambiado")
    args = ap.parse_args(argv)
    fuentes = cargar_fuentes(args.fuentes)
    kml, archivo, url, descargado = args.kml, args.kml.name, fuentes[FUENTE_ID].get("url_descarga"), None
    if kml.is_dir():
        kml, c = capa_aprobada(kml, fuentes[FUENTE_ID])
        archivo, url, descargado = c["archivo"], c["url"], c["descargado"]
    sha = sha256_archivo(kml)
    if args.kml.is_dir() and sha != fuentes[FUENTE_ID]["capa_aprobada"]["sha256"]:
        raise ErrorSeccionales(f"{kml}: su sha256 no es el de la capa aprobada")
    captura = nueva_captura(FUENTE_ID, archivo, sha, ahora(), url=url, descargado=descargado)
    historial = Historial(args.salida)
    previa = historial.ultima_procesada(FUENTE_ID)
    mismo = previa is not None and previa["sha256"] == sha
    if mismo and not args.forzar and vigentes(args.salida):
        historial.agregar(captura, "sin cambios", f"igual a la captura del {previa['fecha_proceso']}")
        print(json.dumps({"resultado": "sin cambios", "captura": captura["id"]}, ensure_ascii=False))
        return 0
    resultado = "reprocesado" if mismo else "nuevo"
    try:
        controles, resumen = procesar(kml, args.salida, yaml.safe_load(args.esperado.read_text(encoding="utf-8")), fuentes, captura,
                                      resultado)
    except Exception as e:
        historial.agregar(captura, "error", f"{type(e).__name__}: {e}")
        raise
    if controles.fallas:
        historial.agregar(captura, "error", "; ".join(c["control"] for c in controles.fallas))
        return controles.informar()
    historial.agregar(captura, resultado)
    print(json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
