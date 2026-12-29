"""F6.3b2 (#479): carga de los informes de pobreza del INE y de las líneas per cápita en las tablas del observatorio.

Lee las capturas vigentes de `<crudo>/ine_pobreza/` (`ine_pobreza_captura.py`), las parsea (`ine_pobreza.py`,
`ine_pobreza_lineas.py`) y le pone a cada valor el `captura_id` de su archivo:
- donde el informe posterior republica un año, vale el posterior (AC-PB9);
- cada apertura (edad, ascendencia, sexo del referente) es un indicador, con el código que dice `aperturas` en el
  registro. Una categoría que no está ahí frena la carga;
- los márgenes que publica el INE van en `margenes`, con la captura de su valor (AC-PB7, #478);
- un informe o una planilla que no se puede leer se informa y no se carga; lo demás, sí (AC-PB8). Si ese archivo ya
  tenía valores publicados, la carga frena y lo publicado no cambia;
- las líneas mensuales del informe son solo un control de la planilla (D-PB.4): una diferencia es advertencia.

Los controles de calidad (`ine_pobreza_controles.py`, AC-PB13…PB15) corren antes de publicar: una falla no publica nada.

Uso: python pipeline/ine_pobreza_cargar.py datos/crudo/ine_pobreza [--salida datos/salida] [--fuentes fuentes/] [--forzar]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from ech_ingresos_captura import leer_completo, verificar
from ech_ingresos_cargar import _num, anteriores, escribir_reporte, publicar
from ine_pobreza import lineas_del_informe, parsear_informe, vigentes
from ine_pobreza_captura import CARPETA, FUENTE_ID, INFORME, LINEAS, archivos
from ine_pobreza_controles import controles, ultimos_valores
from ine_pobreza_lineas import parsear_lineas

from comun.capturas import Historial, ahora, nueva_captura
from comun.registro import RAIZ, cargar_fuentes
from comun.salida import COLUMNAS_MARGEN, COLUMNAS_OBSERVACION, leer_compartida

CLAVE = ["indicador", "territorio_id", "periodo"]
TOLERANCIA_LINEAS = 1.0  # pesos: el informe redondea a la unidad (D-PB.4)
MARCAS = ("<!-- ine_pobreza -->", "<!-- /ine_pobreza -->")
MAX_CAMBIOS = 20  # los que se listan en el reporte
NOTA_INCIDENCIA = ("Estimación de la pobreza por el método del ingreso (INE, Encuesta Continua de Hogares), con la "
                   "línea de pobreza de 2017.")
NOTA_LINEAS = "Líneas per cápita que publica el INE, por mes, con la metodología de 2017."


class ErrorCarga(ValueError):
    pass


def aperturas(fuente: dict) -> dict[tuple[str, str, str], str]:
    """(indicador, dimensión, categoría del INE) → código, de `aperturas` del registro."""
    return {(i["id"], a["dimension"], cat): codigo for i in fuente["indicadores"] for a in i.get("aperturas", [])
            for cat, codigo in a["categorias"].items()}


def indicadores(fuente: dict, codigos: set[str]) -> pd.DataFrame:
    """El catálogo de lo que se carga: cada medida y cada una de sus aperturas."""
    filas = []
    for i in fuente["indicadores"]:
        lineas = i["id"].startswith("linea_")
        comun = {"unidad": i["unidad"], "tema": "Pobreza", "fuente_id": FUENTE_ID,
                 "nota": NOTA_LINEAS if lineas else NOTA_INCIDENCIA}
        origen = "Planilla de líneas de pobreza e indigencia" if lineas else "Informe anual de pobreza"
        filas.append({"codigo": i["id"], "nombre": i["nombre"], "columna_origen": origen, **comun})
        filas += [{"codigo": codigo, "nombre": f"{i['nombre']} · {a['dimension']}: {cat}",
                   "columna_origen": f"{origen} · {a['dimension']}: {cat}", **comun}
                  for a in i.get("aperturas", []) for cat, codigo in a["categorias"].items()]
    df = pd.DataFrame(filas)
    return df[df.codigo.isin(codigos)].reset_index(drop=True)


def control_lineas(informes: dict[int, pd.DataFrame], planilla: pd.DataFrame) -> list[str]:
    """D-PB.4: cada línea mensual de los informes contra la planilla (el mes ya corrido). Solo advertencias."""
    avisos = []
    for anio, l_ in sorted(informes.items()):
        m = l_.merge(planilla[[*CLAVE, "valor"]], on=CLAVE, how="left", suffixes=("", "_planilla"))
        for r in m.itertuples():
            donde = f"informe {anio}: {r.indicador} {r.territorio_id} {r.periodo}"
            if pd.isna(r.valor_planilla):
                avisos.append(f"{donde}: la planilla no trae ese mes")
            elif abs(r.valor - r.valor_planilla) > TOLERANCIA_LINEAS:
                avisos.append(f"{donde}: el informe dice {_num(r.valor)} y la planilla, {_num(r.valor_planilla, 2)}")
    return avisos


def comparar(antes: pd.DataFrame | None, ahora_: pd.DataFrame) -> dict:
    """Qué cambió respecto de lo publicado, en valores o márgenes (AC-PB4). Las dos tablas traen `valor` y
    `margen_error_95`."""
    if antes is None or antes.empty:
        return {"cambiaron": [], "nuevos": len(ahora_), "quitados": 0}
    columnas = [*CLAVE, "valor", "margen_error_95"]
    m = antes[columnas].merge(ahora_[columnas], on=CLAVE, how="outer", suffixes=("_antes", "_ahora"), indicator=True)
    ambos = m[m._merge == "both"]
    # un margen que falta de los dos lados (NaN) no es un cambio
    igual = ((ambos.valor_antes == ambos.valor_ahora)
             & (ambos.margen_error_95_antes.fillna(-1) == ambos.margen_error_95_ahora.fillna(-1)))
    return {"cambiaron": ambos[~igual].drop(columns="_merge").to_dict("records"),
            "nuevos": int((m._merge == "right_only").sum()), "quitados": int((m._merge == "left_only").sum())}


def con_margen(obs: pd.DataFrame, margenes: pd.DataFrame | None) -> pd.DataFrame:
    if margenes is None:
        return obs.assign(margen_error_95=float("nan"))
    return obs.merge(margenes[[*CLAVE, "captura_id", "margen_error_95"]], on=[*CLAVE, "captura_id"], how="left")


def _error(e: Exception) -> str:
    """El mensaje de los errores propios; el tipo y el mensaje de cualquier otro (`IndexError: …`)."""
    return str(e) if type(e).__name__.startswith("Error") else f"{type(e).__name__}: {e}"


def leer_informes(crudo: Path, capturas: dict[str, dict], fuente: dict):
    """Las observaciones en vigor de los informes que se pueden leer, sus líneas mensuales (control), las
    advertencias y {código: error} de los que no."""
    informes, lineas, avisos, errores = {}, {}, [], {}
    for codigo, c in capturas.items():
        if not codigo.startswith(INFORME):
            continue
        anio, html = int(codigo.removeprefix(INFORME)), (crudo / c["archivo"]).read_bytes()
        if anio not in fuente["informes"]:
            raise ErrorCarga(f"{codigo} está capturado y no está en el registro")
        try:
            r = parsear_informe(html, anio, fuente["informes"][anio]["anios"], fuente["columnas"])
        except Exception as e:  # noqa: BLE001 — un archivo dañado o con otra forma es un error de ese archivo (AC-PB8)
            errores[codigo] = _error(e)
            continue
        informes[anio] = r.observaciones
        avisos += r.advertencias
        try:
            lineas[anio] = lineas_del_informe(html, anio)
        except Exception as e:  # noqa: BLE001 — es solo un control: nunca frena (D-PB.4)
            avisos.append(f"informe {anio}: sin control de las líneas ({_error(e)})")
    if not informes:
        return pd.DataFrame(), lineas, avisos, errores
    v = vigentes(informes)
    codigos = aperturas(fuente)
    obs, sin_codigo = v.observaciones, set()

    def codigo_de(r):
        if not r.dimension:
            return r.indicador
        if (clave := (r.indicador, r.dimension, r.categoria)) not in codigos:
            sin_codigo.add(clave)
        return codigos.get(clave)
    obs = obs.assign(indicador=[codigo_de(r) for r in obs.itertuples()],
                     captura_id=[capturas[f"{INFORME}{a}"]["id"] for a in obs.informe])
    if sin_codigo:
        raise ErrorCarga(f"Aperturas que no están en el registro: {sorted(sin_codigo)}")
    return obs, lineas, avisos + v.advertencias, errores


def cargar(crudo: Path, salida: Path, fuentes: dict, forzar: bool = False) -> dict:
    crudo, salida, fuente = Path(crudo), Path(salida), fuentes[FUENTE_ID]
    contenido = leer_completo(crudo, CARPETA)
    registro = contenido["capturas"]
    if not registro:
        raise ErrorCarga(f"No hay capturas en {crudo / CARPETA / 'capturas.json'}")
    for c in registro:
        verificar(crudo, c)
    vigente = {c["codigo"]: c for c in registro if c["vigente"]}
    obs_prev, cap_prev = anteriores(salida, FUENTE_ID)
    base = {"capturas": len(registro), "vigentes": len(vigente), "_registro": registro,
            "errores_captura": len((contenido.get("ultima_corrida") or {}).get("errores", [])),
            "_ultima": contenido.get("ultima_corrida") or {}}
    if (not forzar and cap_prev is not None
            and sorted(zip(cap_prev.id, cap_prev.vigente)) == sorted((c["id"], c["vigente"]) for c in registro)):
        previas = con_margen(obs_prev, leer_compartida(salida, "margenes"))
        return {**base, "resultado": "sin cambios", "parseadas": 0, "observaciones": len(obs_prev), "_obs": previas,
                "_controles": controles(previas)}

    obs, del_informe, avisos, errores = leer_informes(crudo, vigente, fuente)
    partes = [obs] if len(obs) else []
    if LINEAS in vigente:
        try:
            planilla = parsear_lineas((crudo / vigente[LINEAS]["archivo"]).read_bytes())
        except Exception as e:  # noqa: BLE001 — como los informes (AC-PB8)
            errores[LINEAS] = _error(e)
        else:
            partes.append(planilla.assign(captura_id=vigente[LINEAS]["id"], margen_error_95=float("nan")))
            avisos += control_lineas(del_informe, planilla)
    avisos += [f"{a.codigo}: está en el registro de la fuente y no tiene captura" for a in archivos(fuente)
               if a.codigo not in vigente]
    if LINEAS not in vigente or LINEAS in errores:
        avisos.append("sin control de las líneas de los informes: no hay planilla para comparar")
    # AC-PB8: lo que no se puede leer no se carga, pero tampoco borra lo que ese archivo ya tenía publicado
    publicadas = set() if obs_prev is None else set(obs_prev.captura_id)
    if perdidas := sorted(publicadas - {c["id"] for c in registro}):
        raise ErrorCarga(f"Capturas con valores publicados que ya no están en {CARPETA}/capturas.json: {perdidas}")
    if (perderia := sorted(k for k in errores if any(c["codigo"] == k and c["id"] in publicadas for c in registro))):
        raise ErrorCarga("No se pueden leer y ya tenían valores publicados, que no cambian: "
                         + "; ".join(f"{k}: {errores[k]}" for k in perderia))
    if not partes:
        raise ErrorCarga(f"Ningún archivo se pudo leer: {errores}")
    obs = pd.concat([p[[*COLUMNAS_OBSERVACION, "margen_error_95"]] for p in partes], ignore_index=True)
    if obs.duplicated(CLAVE).any():
        raise ErrorCarga(f"Valores repetidos: {obs[obs.duplicated(CLAVE)][CLAVE].head(3).to_dict('records')}")
    if fuera := sorted(set(obs.territorio_id.str.split("/").str[1]) - set(fuente["niveles_publicados"])):
        raise ErrorCarga(f"Observaciones en niveles que la fuente no publica: {fuera}")  # AC-P5

    revision = controles(obs)
    if revision.fallas:
        raise ErrorCarga("Controles de calidad con falla: " + "; ".join(
            f"{f['control']} ({f['detalle']})" for f in revision.fallas))
    cambios = comparar(None if obs_prev is None else con_margen(obs_prev, leer_compartida(salida, "margenes")), obs)
    hoy = ahora()
    fecha_prev = {} if cap_prev is None else dict(zip(cap_prev.id, cap_prev.fecha_proceso))
    capturas = [nueva_captura(FUENTE_ID, c["archivo"], c["sha256"],
                              hoy if c["vigente"] else fecha_prev.get(c["id"], hoy),  # las viejas no se releyeron
                              url=c["url"], descargado=c["descargado"], vigente=c["vigente"]) for c in registro]
    margenes = obs.dropna(subset=["margen_error_95"])[COLUMNAS_MARGEN]
    publicar(salida, fuentes, obs[COLUMNAS_OBSERVACION], capturas, FUENTE_ID,
             indicadores(fuente, set(obs.indicador)), margenes)
    return {**base, "resultado": "reprocesado" if forzar else "nuevo", "parseadas": len(vigente) - len(errores),
            "observaciones": len(obs), "margenes": len(margenes), "_obs": obs, "_cambios": cambios,
            "_avisos": avisos, "_errores": errores, "_capturas": capturas, "_controles": revision}


def _valor(v: float, margen: float) -> str:
    # incidencias con un decimal, como el INE; líneas, con dos
    texto = _num(v, 1 if v == round(v, 1) else 2)
    return texto if pd.isna(margen) else f"{texto} (± {_num(margen, 1)})"


def seccion_reporte(r: dict) -> list[str]:
    obs, vigente = r["_obs"], [c for c in r["_registro"] if c["vigente"]]
    lineas = ["## Pobreza (ECH)", "", "| Archivo | Estado | Capturado | sha256 | Valores en vigor | Períodos |",
              "|---|---|---|---|---:|---|"]
    calidad = ["", "### Controles de la pobreza (AC-PB13…AC-PB15)", "", *r["_controles"].tabla_md(), *ultimos_valores(obs)]
    vacios = []
    for c in vigente:
        o = obs[obs.captura_id == c["id"]]
        if o.empty:
            vacios.append(c["codigo"])
        rango = f"{o.periodo.min()} a {o.periodo.max()}" if len(o) else "—"
        lineas.append(f"| {c['codigo']} | {'cargado' if len(o) else 'sin cargar'} | {c['descargado']} | `{c['sha256'][:12]}` | {len(o)} | {rango} |")
    fallas = r["_ultima"].get("errores", [])
    lineas += ["", f"Última captura: {r['_ultima'].get('fecha', '—')}. "
               + ("Archivos con error (no se actualizaron; si ya tenían una captura, siguen sus valores):" if fallas
                  else "Ningún archivo con error.")]
    lineas += [f"- **{e['codigo']}**: {e['error']} ({e['url']})" for e in fallas]
    if r["_ultima"].get("revertidas"):
        lineas += ["", "Volvieron a una versión ya capturada (el INE retiró una revisión): "
                   + ", ".join(r["_ultima"]["revertidas"]) + "."]
    if vacios:
        lineas += ["", f"Capturados sin valores cargados: {', '.join(vacios)}."]
    if r["resultado"] == "sin cambios":
        return [*lineas, "", "Sin capturas nuevas: no se volvió a cargar.", *calidad]
    lineas += [f"- **{k}** no se cargó: {e}" for k, e in r["_errores"].items()]
    cambios = r["_cambios"]
    n = len(cambios["cambiaron"])
    lineas += ["", f"Cambios: {n} {'valor o margen cambió' if n == 1 else 'valores o márgenes cambiaron'} respecto de lo "
               f"publicado. Valores nuevos: {cambios['nuevos']}. Valores que ya no vienen: {cambios['quitados']}."]
    lineas += [f"- `{x['indicador']}`, {x['territorio_id']}, {x['periodo']}: "
               f"{_valor(x['valor_antes'], x['margen_error_95_antes'])} → "
               f"{_valor(x['valor_ahora'], x['margen_error_95_ahora'])}" for x in cambios["cambiaron"][:MAX_CAMBIOS]]
    if n > MAX_CAMBIOS:
        lineas.append(f"- y {n - MAX_CAMBIOS} más")
    lineas += ["", f"Advertencias (no frenan la carga): {len(r['_avisos'])}.", *[f"- {a}" for a in r["_avisos"]]]
    return lineas + calidad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path, help="carpeta ine_pobreza de los originales (con capturas.json)")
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
