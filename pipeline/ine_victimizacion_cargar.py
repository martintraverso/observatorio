"""F5.y4 (#474): carga de los informes de victimización del INE en las tablas del observatorio (AC-VI4, AC-VI11…13).

Lee las capturas vigentes de `<crudo>/ine_victimizacion/` (`ine_victimizacion_captura.py`), las parsea
(`ine_victimizacion.py`) y le pone a cada valor el `captura_id` de su informe. Como en la pobreza (#479):
- un período republicado toma el valor del informe publicado más tarde (AC-VI9);
- cada apertura (delito, percepción) es un indicador, con el código que dice `aperturas` en el registro;
- los márgenes que publica el INE van en `margenes`, con la captura de su valor (AC-VI12, #478);
- un informe que no se puede leer se informa y no se carga; los demás, sí. Si ese informe ya tenía valores publicados,
  la carga frena y lo publicado no cambia.

Los controles de calidad (`ine_victimizacion_controles.py`, AC-VI14…AC-VI16) son advertencias: van al reporte y no frenan.

Uso: python pipeline/ine_victimizacion_cargar.py datos/crudo/ine_victimizacion [--salida datos/salida]
     [--fuentes fuentes/] [--forzar]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from ech_ingresos_captura import leer_completo, verificar
from ech_ingresos_cargar import anteriores, escribir_reporte, publicar
from ine_pobreza_captura import INFORME
from ine_pobreza_cargar import CLAVE, MAX_CAMBIOS, ErrorCarga, _error, _valor, aperturas, comparar, con_margen
from ine_victimizacion import parsear_informe, vigentes
from ine_victimizacion_captura import CARPETA, FUENTE_ID, archivos
from ine_victimizacion_controles import controles, tabla_md

from comun.capturas import Historial, ahora, nueva_captura
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import COLUMNAS_MARGEN, COLUMNAS_OBSERVACION, leer_compartida

MARCAS = ("<!-- ine_victimizacion -->", "<!-- /ine_victimizacion -->")
NOTA = ("Lo que declaran los hogares y las personas en la Encuesta Continua de Hogares (INE). Promedio mensual del "
        "período. No se compara directo con los delitos denunciados del Ministerio del Interior.")


def indicadores(fuente: dict, codigos: set[str]) -> pd.DataFrame:
    """El catálogo de lo que se carga: cada medida y cada una de sus aperturas."""
    filas = []
    for i in fuente["indicadores"]:
        comun = {"unidad": i["unidad"], "tema": "Seguridad", "fuente_id": FUENTE_ID, "nota": NOTA}
        filas.append({"codigo": i["id"], "nombre": i["nombre"], "columna_origen": i["cuadro"], **comun})
        filas += [{"codigo": codigo, "nombre": f"{i['nombre']} · {a['dimension']}: {cat}",
                   "columna_origen": f"{i['cuadro']} · {cat}", **comun}
                  for a in i.get("aperturas", []) for cat, codigo in a["categorias"].items()]
    df = pd.DataFrame(filas)
    return df[df.codigo.isin(codigos)].reset_index(drop=True)


def leer_informes(crudo: Path, capturas: dict[str, dict], fuente: dict):
    """Las observaciones en vigor de los informes que se pueden leer, las advertencias, los totales que publican
    (AC-VI15) y {código: error} de los que no."""
    informes, avisos, totales, errores = {}, [], [], {}
    for codigo, c in capturas.items():
        clave = codigo.removeprefix(INFORME)
        if clave not in fuente["informes"]:
            raise ErrorCarga(f"{codigo} está capturado y no está en el registro")
        try:
            r = parsear_informe((crudo / c["archivo"]).read_bytes(), clave, fuente)
        except Exception as e:  # noqa: BLE001 — un archivo dañado o con otra forma es un error de ese archivo (AC-VI5)
            errores[codigo] = _error(e)
            continue
        informes[clave] = r.observaciones
        avisos += r.advertencias
        totales += r.totales
    if not informes:
        raise ErrorCarga(f"Ningún informe se pudo leer: {errores}")
    v = vigentes(informes, fuente)
    codigos = aperturas(fuente)
    obs = v.observaciones
    obs = obs.assign(indicador=[codigos[(r.indicador, r.dimension, r.categoria)] if r.dimension else r.indicador
                                for r in obs.itertuples()],
                     captura_id=[capturas[f"{INFORME}{i}"]["id"] for i in obs.informe])
    return obs[[*COLUMNAS_OBSERVACION, "margen_error_95"]], avisos + v.advertencias, totales, errores


def cargar(crudo: Path, salida: Path, fuentes: dict, forzar: bool = False) -> dict:
    crudo, salida, fuente = Path(crudo), Path(salida), fuentes[FUENTE_ID]
    contenido = leer_completo(crudo, CARPETA)
    registro, ultima = contenido["capturas"], contenido.get("ultima_corrida") or {}
    if not registro:
        raise ErrorCarga(f"No hay capturas en {crudo / CARPETA / 'capturas.json'}")
    for c in registro:
        verificar(crudo, c)
    vigente = {c["codigo"]: c for c in registro if c["vigente"]}
    obs_prev, cap_prev = anteriores(salida, FUENTE_ID)
    previas = None if obs_prev is None else con_margen(obs_prev, leer_compartida(salida, "margenes"))
    base = {"capturas": len(registro), "vigentes": len(vigente), "errores_captura": len(ultima.get("errores", [])),
            "_registro": registro, "_ultima": ultima}
    if (not forzar and cap_prev is not None
            and sorted(zip(cap_prev.id, cap_prev.vigente)) == sorted((c["id"], c["vigente"]) for c in registro)):
        return {**base, "resultado": "sin cambios", "parseadas": 0, "observaciones": len(previas), "_obs": previas,
                "_controles": controles(previas)}

    publicadas = set() if obs_prev is None else set(obs_prev.captura_id)
    if perdidas := sorted(publicadas - {c["id"] for c in registro}):
        raise ErrorCarga(f"Capturas con valores publicados que ya no están en {CARPETA}/capturas.json: {perdidas}")
    obs, avisos, totales, errores = leer_informes(crudo, vigente, fuente)
    if perderia := sorted(k for k in errores if any(c["codigo"] == k and c["id"] in publicadas for c in registro)):
        raise ErrorCarga("No se pueden leer y ya tenían valores publicados, que no cambian: "
                         + "; ".join(f"{k}: {errores[k]}" for k in perderia))
    avisos += [f"{a.codigo}: está en el registro de la fuente y no tiene captura" for a in archivos(fuente)
               if a.codigo not in vigente]
    if obs.duplicated(CLAVE).any():
        raise ErrorCarga(f"Valores repetidos: {obs[obs.duplicated(CLAVE)][CLAVE].head(3).to_dict('records')}")
    if fuera := sorted(set(obs.territorio_id.str.split("/").str[1]) - set(fuente["niveles_publicados"])):
        raise ErrorCarga(f"Observaciones en niveles que la fuente no publica: {fuera}")  # AC-P5

    revision = controles(obs, totales)
    avisos += [f"{f['control']}: {f['detalle']}" for f in revision.fallas]
    hoy = ahora()
    fecha_prev = {} if cap_prev is None else dict(zip(cap_prev.id, cap_prev.fecha_proceso))
    capturas = [nueva_captura(FUENTE_ID, c["archivo"], c["sha256"],
                              hoy if c["vigente"] else fecha_prev.get(c["id"], hoy),  # las viejas no se releyeron
                              url=c["url"], descargado=c["descargado"], vigente=c["vigente"]) for c in registro]
    margenes = obs.dropna(subset=["margen_error_95"])[COLUMNAS_MARGEN]
    publicar(salida, fuentes, obs[COLUMNAS_OBSERVACION], capturas, FUENTE_ID,
             indicadores(fuente, set(obs.indicador)), margenes)
    return {**base, "resultado": "reprocesado" if forzar else "nuevo", "parseadas": len(vigente) - len(errores),
            "observaciones": len(obs), "margenes": len(margenes), "_obs": obs, "_cambios": comparar(previas, obs),
            "_avisos": avisos, "_errores": errores, "_capturas": capturas, "_controles": revision}


def seccion_reporte(r: dict) -> list[str]:
    obs, ultima = r["_obs"], r["_ultima"]
    lineas = ["## Victimización (ECH)", "", "| Informe | Estado | Capturado | sha256 | Valores en vigor | Períodos |",
              "|---|---|---|---|---:|---|"]
    for c in (c for c in r["_registro"] if c["vigente"]):
        o = obs[obs.captura_id == c["id"]]
        # sin valores: no se pudo leer (lo dice la corrida que lo intentó) o los republicó todos un informe posterior
        estado = "con valores" if len(o) else "sin cargar" if c["codigo"] in r.get("_errores", {}) else (
            "sin valores en vigor (ilegible o republicado)" if r["resultado"] == "sin cambios" else "republicado")
        lineas.append(f"| {c['codigo'].removeprefix(INFORME)} | {estado} | {c['descargado']} | `{c['sha256'][:12]}` | "
                      f"{len(o)} | {', '.join(sorted(set(o.periodo))) or '—'} |")
    fallas = ultima.get("errores", [])
    lineas += ["", f"Última captura: {ultima.get('fecha', '—')}. "
               + ("Informes con error (no se actualizaron; si ya tenían una captura, siguen sus valores):" if fallas
                  else "Ningún informe con error.")]
    lineas += [f"- **{e['codigo']}**: {e['error']} ({e['url']})" for e in fallas]
    if ultima.get("revertidas"):
        lineas += ["", f"Volvieron a una versión ya capturada: {', '.join(ultima['revertidas'])}."]
    calidad = ["", "### Controles de la victimización (AC-VI14…AC-VI16)", "", *tabla_md(r["_controles"])]
    if r["resultado"] == "sin cambios":
        return [*lineas, "", "Sin capturas nuevas: no se volvió a cargar.", *calidad, "",
                "Los totales que publica el INE (AC-VI15) se comparan al cargar los informes, no en esta corrida."]
    lineas += [f"- **{k}** no se cargó: {e}" for k, e in r["_errores"].items()]
    cambios = r["_cambios"]
    n = len(cambios["cambiaron"])
    lineas += ["", f"Cambios: {n} {'valor o margen cambió' if n == 1 else 'valores o márgenes cambiaron'} respecto de lo "
               f"publicado. Valores nuevos: {cambios['nuevos']}. Valores que ya no vienen: {cambios['quitados']}."]
    lineas += [f"- `{x['indicador']}`, {x['periodo']}: {_valor(x['valor_antes'], x['margen_error_95_antes'])} → "
               f"{_valor(x['valor_ahora'], x['margen_error_95_ahora'])}" for x in cambios["cambiaron"][:MAX_CAMBIOS]]
    if n > MAX_CAMBIOS:
        lineas.append(f"- y {n - MAX_CAMBIOS} más")
    return [*lineas, "", f"Advertencias (no frenan la carga): {len(r['_avisos'])}.", *[f"- {a}" for a in r["_avisos"]],
            *calidad]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path, help="carpeta ine_victimizacion de los originales (con capturas.json)")
    ap.add_argument("--salida", type=Path, default=Path("datos/salida"))
    ap.add_argument("--fuentes", type=Path, default=RAIZ / "fuentes")
    ap.add_argument("--forzar", action="store_true", help="cargar de nuevo aunque las capturas no hayan cambiado")
    args = ap.parse_args(argv)
    args.salida.mkdir(parents=True, exist_ok=True)
    historial, fuentes = Historial(args.salida), cargar_fuentes(args.fuentes)
    try:
        r = cargar(args.entrada.parent, args.salida, fuentes, args.forzar)
    except Exception as e:
        if registro := leer_completo(args.entrada.parent, CARPETA)["capturas"]:
            c = registro[-1]
            historial.agregar(nueva_captura(FUENTE_ID, c["archivo"], c["sha256"], ahora()), "error",
                              f"{type(e).__name__}: {e}")
        raise
    if r["resultado"] == "sin cambios":
        c = next(c for c in reversed(r["_registro"]) if c["vigente"])
        historial.agregar(nueva_captura(FUENTE_ID, c["archivo"], c["sha256"], ahora()), "sin cambios",
                          "ninguna captura nueva")
    for c in r.get("_capturas", []):
        if c["vigente"]:
            historial.agregar(c, r["resultado"])
    escribir_reporte(args.salida, seccion_reporte(r), MARCAS)
    print(json.dumps({**{k: v for k, v in r.items() if not k.startswith("_")},
                      "sin_cargar": r.get("_errores", {}), "advertencias": len(r.get("_avisos", []))},
                     ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
