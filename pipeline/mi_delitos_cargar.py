"""F5.6b (#366): carga de los conteos de delitos del MI (F5.5) en el pipeline.

Lee las capturas vigentes de `<crudo>/mi_delitos/capturas.json` (las arma `mi_delitos_captura.py`): un archivo de
homicidios y uno de otros delitos. Cada conteo lleva el `captura_id` del archivo del que salió. Escribe lo de la fuente
en `<salida>/fuentes/mi_delitos/` y arma las tablas compartidas con `comun.salida.combinar`.

- **Revisiones (AC-C7):** el MI revisa años anteriores, así que un archivo nuevo (otro sha256) es una captura vigente
  que reemplaza los valores de **todos** los años de sus indicadores. Las capturas anteriores quedan en `capturas`, no
  vigentes. El reporte dice, por indicador y año, cuántos valores cambiaron y el cambio más grande.
- **Seccionales:** los conteos por seccional van a los códigos de la capa del MI (`mi_seccionales.py`, que corre
  antes). Sin esa capa en `territorios.parquet`, la carga frena: los conteos por seccional se perderían sin aviso.
- **Tasas (F5.6c, #367):** cada conteo suma su `<indicador>_tasa` por 100.000 (`mi_delitos_tasas.py`), con la población
  ya cargada. Sin esa población (`ine_poblacion.py` corre antes), la carga frena.
- **Controles (F5.7, #311):** sumas, años completos y valores ≥ 0 (`mi_delitos_controles.py`) se miran antes de
  publicar: si uno falla, la carga frena y queda lo anterior. Las diferencias con las cifras oficiales son advertencias.
- **Sin cambios:** si las capturas, las seccionales, los indicadores y las tasas (o sea, la población) son los publicados,
  no se vuelven a contar los archivos (el de otros delitos pesa 383 MB).

Uso:
  python pipeline/mi_delitos_cargar.py datos/crudo/mi_delitos [--salida datos/salida] [--forzar]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import mi_delitos_controles as ctl
import mi_delitos_tasas as tasas
import numpy as np
import pandas as pd
from mi_delitos import FUENTE_ID, INDICADORES, VERSION_GEO_MI, Archivo, barrios_ine, contar_archivo, indicadores
from mi_delitos_captura import leer_registro, sha256_archivo
from mi_delitos_controles import num as _num

from comun.capturas import Historial, ahora, nueva_captura
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import carpeta_fuente, combinar, escribir_fuente

ARCHIVOS = {"Homicidios dolosos consumados": True, "Denuncias de otros delitos": False}  # nombre → homicidios
CLAVE = ["indicador", "territorio_id", "periodo"]
MARCA, FIN = "<!-- mi_delitos -->", "<!-- /mi_delitos -->"
PREFIJO_SECC = f"{VERSION_GEO_MI}/seccional_policial/"

class ErrorCarga(ValueError):
    pass


def vigentes(crudo: Path) -> dict[str, dict]:
    """La captura vigente de cada uno de los dos archivos, con su sha256 comprobado."""
    registro = leer_registro(crudo)["capturas"]
    elegidas = {}
    for nombre in ARCHIVOS:
        v = [c for c in registro if c["nombre"] == nombre and c["vigente"]]
        if len(v) != 1:
            raise ErrorCarga(f"«{nombre}»: {len(v)} capturas vigentes en {crudo / 'mi_delitos' / 'capturas.json'}")
        path = crudo / v[0]["archivo"]
        if not path.exists() or sha256_archivo(path) != v[0]["sha256"]:
            raise ErrorCarga(f"{path}: falta o su sha256 no es el del registro")
        elegidas[nombre] = v[0]
    return elegidas


def seccionales(salida: Path) -> set[str]:
    """Los CODIGOSECC de la capa cargada por mi_seccionales.py."""
    t = pd.read_parquet(salida / "territorios.parquet", columns=["id"])
    codigos = {i.removeprefix(PREFIJO_SECC) for i in t.id if i.startswith(PREFIJO_SECC)}
    if not codigos:
        raise ErrorCarga(f"No hay seccionales ({VERSION_GEO_MI}) en territorios.parquet: correr antes "
                         "pipeline/mi_seccionales.py")
    return codigos


def anteriores(salida: Path) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """Lo último publicado de la fuente, según las tablas compartidas."""
    if not ((salida / "capturas.parquet").exists() and (salida / "observaciones.parquet").exists()):
        return None, None
    cap = pd.read_parquet(salida / "capturas.parquet")
    cap = cap[cap.fuente_id == FUENTE_ID]
    if cap.empty:
        return None, None
    obs = pd.read_parquet(salida / "observaciones.parquet")
    return obs[obs.captura_id.isin(cap.id)], cap


def revisiones(antes: pd.DataFrame | None, ahora_: pd.DataFrame) -> pd.DataFrame:
    """AC-C7: por indicador y año, cuántos valores cambiaron y el cambio más grande (territorio, antes, ahora)."""
    columnas = ["indicador", "periodo", "cambiaron", "territorio_id", "antes", "ahora"]
    if antes is None or antes.empty:
        return pd.DataFrame(columns=columnas)
    m = ahora_[[*CLAVE, "valor"]].merge(antes[[*CLAVE, "valor"]], on=CLAVE, suffixes=("", "_antes"))
    m = m[~np.isclose(m.valor, m.valor_antes, rtol=1e-9, atol=0)].assign(dif=lambda d: (d.valor - d.valor_antes).abs())
    if m.empty:
        return pd.DataFrame(columns=columnas)
    mayor = m.sort_values(["dif", "territorio_id"], ascending=[False, True]).groupby(["indicador", "periodo"]).head(1)
    n = m.groupby(["indicador", "periodo"]).size().rename("cambiaron").reset_index()
    r = n.merge(mayor[["indicador", "periodo", "territorio_id", "valor_antes", "valor"]], on=["indicador", "periodo"])
    return r.rename(columns={"valor_antes": "antes", "valor": "ahora"})[columnas].sort_values(
        ["indicador", "periodo"]).reset_index(drop=True)


def anios_agregados(antes: pd.DataFrame | None, obs: pd.DataFrame) -> dict[str, list[str]]:
    """AC-C23: los años que ninguna carga anterior tenía, con sus indicadores (los dos archivos se actualizan por
    separado). En la primera carga no hay nada «agregado»."""
    agregados: dict[str, list[str]] = {}
    for ind in INDICADORES if antes is not None and not antes.empty else ():
        for anio in sorted(set(obs[obs.indicador == ind].periodo) - set(antes[antes.indicador == ind].periodo)):
            agregados.setdefault(anio, []).append(ind)
    return agregados


def tasas_que_entran_y_salen(antes: pd.DataFrame | None, ahora_: pd.DataFrame) -> tuple[int, int]:
    """Cuántas tasas aparecen y cuántas dejan de calcularse (p. ej. una población que cruza los 1.000 habitantes)."""
    if antes is None or antes.empty:
        return 0, 0
    claves = [set(d[d.indicador.str.endswith("_tasa")][CLAVE].itertuples(index=False, name=None))
              for d in (antes, ahora_)]
    return len(claves[1] - claves[0]), len(claves[0] - claves[1])


def publicar(salida: Path, fuentes: dict, obs: pd.DataFrame, capturas: list[dict]) -> None:
    """Escribe la carpeta de la fuente y arma las tablas compartidas; si no encajan, deja la carpeta como estaba."""
    d = carpeta_fuente(salida, FUENTE_ID)
    antes = {p.name: p.read_bytes() for p in d.glob("*.parquet")} if d.exists() else {}
    escribir_fuente(salida, FUENTE_ID, obs, capturas,
                    pd.concat([indicadores(), tasas.indicadores()], ignore_index=True))
    try:
        combinar(salida, fuentes)
    except Exception:
        for p in d.glob("*.parquet"):
            if p.name in antes:
                p.write_bytes(antes[p.name])
            else:
                p.unlink()
        if not antes:
            d.rmdir()
        raise


def tasas_al_dia(publicadas: pd.DataFrame, pob: pd.DataFrame) -> bool:
    """Las tasas publicadas son las que dan hoy sus conteos con esta población."""
    es_tasa = publicadas.indicador.isin([tasas.codigo_tasa(c) for c in INDICADORES])
    hoy, _ = tasas.calcular(publicadas[~es_tasa], pob)
    m = hoy[[*CLAVE, "valor"]].merge(publicadas.loc[es_tasa, [*CLAVE, "valor"]], on=CLAVE, how="outer",
                                     suffixes=("", "_antes"))
    return bool(np.isclose(m.valor, m.valor_antes, rtol=1e-9, atol=0).all())


def cargar(crudo: Path, salida: Path, fuentes: dict, forzar: bool = False) -> dict:
    crudo, salida = Path(crudo), Path(salida)
    elegidas = vigentes(crudo)
    secc = seccionales(salida)
    pob = tasas.poblacion(salida)
    obs_prev, cap_prev = anteriores(salida)
    registro = [c for c in leer_registro(crudo)["capturas"] if c["nombre"] in ARCHIVOS]
    publicadas = set() if cap_prev is None else set(zip(cap_prev.id, cap_prev.vigente))
    secc_prev = set() if obs_prev is None else {
        i.removeprefix(PREFIJO_SECC) for i in obs_prev.territorio_id.unique() if i.startswith(PREFIJO_SECC)}
    resumen = {"capturas": {n: c["id"] for n, c in elegidas.items()}}
    mismos = publicadas == {(c["id"], c["vigente"]) for c in registro} and secc_prev == secc
    # un indicador nuevo del catálogo (p. ej. #416) entra sin esperar otro archivo del MI
    nuevos = sorted(set(indicadores().codigo) - (set() if obs_prev is None else set(obs_prev.indicador)))
    if not forzar and mismos and not nuevos and tasas_al_dia(obs_prev, pob):
        return {**resumen, "resultado": "sin cambios", "_procesadas": []}

    barrios = barrios_ine()
    partes, anios, advertencias, sin_secc, sin_barrio, restos, descartados = [], {}, [], {}, {}, [], {}
    for nombre, c in elegidas.items():
        lm = dt.datetime.fromisoformat(c["last_modified"])
        conteos = contar_archivo(Archivo(crudo / c["archivo"], lm), ARCHIVOS[nombre], secc, barrios)
        partes.append(conteos.obs.assign(captura_id=c["id"]))
        anios[nombre] = conteos.anios
        restos.append(conteos.restos)
        descartados[nombre] = conteos.descartados
        advertencias += conteos.advertencias
        for k, v in conteos.sin_seccional.items():
            sin_secc[k] = sin_secc.get(k, 0) + v
        sin_barrio.update(conteos.sin_barrio)
    conteos_ = pd.concat(partes, ignore_index=True)
    calculadas, sin_tasa = tasas.calcular(conteos_, pob)
    obs = pd.concat([conteos_, calculadas], ignore_index=True)
    if obs.duplicated(CLAVE).any():
        raise ErrorCarga("Valores repetidos para el mismo indicador, territorio y período")
    nivel = set(obs.territorio_id.str.split("/").str[1])
    fuera = sorted(nivel - set(fuentes[FUENTE_ID]["niveles_publicados"]))
    if fuera:
        raise ErrorCarga(f"Observaciones en niveles que la fuente no publica: {fuera}")
    c = ctl.controles(obs, pd.concat(restos, ignore_index=True))
    if c.fallas:
        raise ErrorCarga("No pasa los controles: " + " · ".join(f"{f['control']} — {f['detalle']}" for f in c.fallas))
    oficiales = ctl.comparar_oficiales(obs, fuentes[FUENTE_ID].get("cifras_oficiales") or [])
    advertencias += ctl.advertencias_oficiales(oficiales)
    advertencias += ctl.advertencias_de_anios(obs_prev, obs)

    hoy = ahora()
    fecha_prev = {} if cap_prev is None else dict(zip(cap_prev.id, cap_prev.fecha_proceso))
    procesadas = [c["id"] for c in elegidas.values()]
    capturas = [nueva_captura(FUENTE_ID, c["archivo"], c["sha256"], hoy if c["id"] in procesadas
                              else fecha_prev.get(c["id"], hoy), url=c["url"], descargado=c.get("descargado"),
                              vigente=c["vigente"]) for c in registro]
    cambios = revisiones(obs_prev, obs)
    entran, salen = tasas_que_entran_y_salen(obs_prev, obs)
    publicar(salida, fuentes, obs, capturas)
    return {**resumen, "resultado": "reprocesado" if forzar or mismos else "nuevo", "observaciones": len(obs),
            "valores_revisados": int(cambios.cambiaron.sum()) if not cambios.empty else 0,
            "anios_agregados": anios_agregados(obs_prev, obs),
            "_procesadas": [c for c in capturas if c["id"] in procesadas], "_elegidas": elegidas, "_anios": anios,
            "_cambios": cambios, "_primera": obs_prev is None or obs_prev.empty, "_advertencias": advertencias,
            "_sin_seccional": sin_secc, "_sin_barrio": sin_barrio, "_tasas": len(calculadas), "_sin_tasa": sin_tasa,
            "_tasas_entran": entran, "_tasas_salen": salen, "_descartados": descartados,
            "_controles": c, "_oficiales": oficiales, "_ultimos": ctl.ultimos_valores(obs),
            "_detalle": "" if forzar or not mismos else f"mismas capturas: indicadores nuevos {', '.join(nuevos)}" if nuevos
            else "mismas capturas: cambió la población de las tasas"}


def seccion_reporte(r: dict) -> list[str]:
    lineas = ["## Seguridad: delitos denunciados (MI)", "",
              "| Archivo | last_modified | Captura | Años cargados | Años salteados (incompletos o anteriores a 2013) |", "|---|---|---|---|---|"]
    for nombre, c in r["_elegidas"].items():
        a = r["_anios"][nombre]
        fuera = "; ".join(f"{x} ({_num(n)} filas)" for x, n in sorted(r["_descartados"][nombre].items()))
        lineas.append(f"| {nombre} | {c['last_modified']} | `{c['id']}` | {f'{a[0]}–{a[-1]}' if a else '—'} | "
                      f"{fuera or 'ninguno'} |")
    agregados = "; ".join(f"{a} ({', '.join(i)})" for a, i in sorted(r["anios_agregados"].items()))
    lineas += ["", f"Años agregados en esta carga: {agregados or 'ninguno'}."]
    lineas += ["", "### Advertencias", "", *([f"- {a}" for a in r["_advertencias"]] or ["- Ninguna."]),
               "", *r["_ultimos"], "", *ctl.seccion_controles(r["_controles"], r["_oficiales"])]
    cambios = r["_cambios"]
    lineas += ["", "### Revisiones (AC-C7)", ""]
    if r["_primera"]:
        lineas.append("Primera carga: no hay valores anteriores con qué comparar.")
    elif cambios.empty:
        lineas.append("Ningún valor ya publicado cambió.")
    else:
        lineas += ["| Indicador | Año | Valores que cambiaron | Cambio más grande |", "|---|---|---|---|"]
        dec = {tasas.codigo_tasa(c): 1 for c in INDICADORES}  # las tasas, con un decimal
        lineas += [f"| {f.indicador} | {f.periodo} | {f.cambiaron} | {f.territorio_id}: "
                   f"{_num(f.antes, dec.get(f.indicador, 0))} → {_num(f.ahora, dec.get(f.indicador, 0))} |"
                   for f in cambios.itertuples()]
    lineas += ["", "### Tasas por 100.000 habitantes", "", f"{_num(r['_tasas'])} tasas calculadas."]
    if r["_tasas_entran"] or r["_tasas_salen"]:
        lineas.append(f"Respecto de lo publicado: {_num(r['_tasas_entran'])} tasas nuevas y {_num(r['_tasas_salen'])} "
                      "que ya no se calculan.")
    if r["_sin_tasa"]:
        lineas += ["", f"Sin tasa, con menos de {_num(tasas.POBLACION_MINIMA)} habitantes: " + "; ".join(
            f"{t} ({_num(p)})" for t, p in sorted(r["_sin_tasa"].items())) + "."]
    if r["_sin_seccional"]:
        lineas += ["", "Filas sin seccional, por tipo: " + "; ".join(
            f"{k}: {_num(v)}" for k, v in sorted(r["_sin_seccional"].items())) + "."]
    if r["_sin_barrio"]:
        lineas += ["", "Filas de Montevideo sin barrio: " + "; ".join(
            f"{k}: {_num(v)}" for k, v in sorted(r["_sin_barrio"].items())) + "."]
    return lineas


def escribir_reporte(salida: Path, seccion: list[str]) -> None:
    path = salida / "reporte_validacion.md"
    if not path.exists():
        return
    bloque = "\n".join([MARCA, *seccion, FIN])
    texto = path.read_text(encoding="utf-8")
    if MARCA in texto and FIN in texto:
        texto = texto[:texto.index(MARCA)] + bloque + texto[texto.index(FIN) + len(FIN):]
    else:
        texto = texto.rstrip("\n") + "\n\n" + bloque + "\n"
    path.write_text(texto, encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path, help="carpeta mi_delitos de los originales (con capturas.json)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="contar de nuevo aunque las capturas no hayan cambiado")
    args = ap.parse_args(argv)
    args.salida.mkdir(parents=True, exist_ok=True)
    historial = Historial(args.salida)
    crudo = args.entrada.parent
    try:
        r = cargar(crudo, args.salida, cargar_fuentes(args.fuentes), args.forzar)
    except Exception as e:
        for c in (c for c in leer_registro(crudo)["capturas"] if c["nombre"] in ARCHIVOS and c["vigente"]):
            historial.agregar(nueva_captura(FUENTE_ID, c["archivo"], c["sha256"], ahora()), "error",
                              f"{type(e).__name__}: {e}")
        raise
    if r["resultado"] == "sin cambios":
        for c in vigentes(crudo).values():
            historial.agregar(nueva_captura(FUENTE_ID, c["archivo"], c["sha256"], ahora()), "sin cambios",
                              "mismas capturas, seccionales y población que lo publicado")
    else:
        for c in r["_procesadas"]:
            historial.agregar({**c, "fecha_proceso": ahora()}, r["resultado"], r["_detalle"])
        escribir_reporte(args.salida, seccion_reporte(r))
    print(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
