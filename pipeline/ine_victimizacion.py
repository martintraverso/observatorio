"""F5.y3 (#473): los cuadros de los informes de victimización de la ECH (INE), AC-VI5…AC-VI10.

`parsear_informe(html_bytes, clave)` es una función pura, sin red. `clave` es la del informe en el registro
(«2024-S2», «2025»). Los cuadros se buscan por su título (`cuadro` del registro), no por su número.

Cada celda se lee por sus etiquetas: las de su columna (una o dos filas de `<thead>`) y la de su fila. Una etiqueta
dice el período, a quién (hogares, personas), el delito, la medida o la categoría; según el informe, cada una puede
estar en la columna o en la fila. Una etiqueta que no se conoce frena el informe.

- **Período (AC-VI6):** el de la etiqueta («S1 2025», «Primer semestre 2025», «Año 2025», «2025»); si el cuadro no
  trae ninguno, el del informe, que tiene que estar en el título.
- **Margen (AC-VI7):** entre paréntesis («23,9 (2,9)») o en su columna («Margen de error al 95%»). Las llamadas a
  notas no llevan coma («(2)»), los márgenes sí. Todo valor tiene un decimal: «45,01» es «45,0» con una llamada pegada.
- **Título:** si dice algo más que lo que dicen hoy los informes, el informe no se carga.
- **Ámbito y unidad:** solo los cuadros que dicen «Total país» (D-VI.1), y la unidad escrita tiene que ser la del registro.
- **Sumas (AC-VI8):** no se cargan los totales de eventos ni el «Total 100,0» de la percepción. Los de eventos quedan
  en `totales`, cada uno con la suma de sus partes en el mismo informe, para el control AC-VI15.

`vigentes(informes)` junta los informes: vale el publicado más tarde (D-VI.3). La captura y la carga:
`ine_victimizacion_captura.py` e `ine_victimizacion_cargar.py` (#474).
"""

from __future__ import annotations

import re
from functools import reduce
from typing import NamedTuple

import pandas as pd
import yaml
from ine_pobreza import RAIZ, ErrorInforme, Resultado, _Tablas
from territorios_2023 import tid

from comun.periodos import COLUMNAS_PERIODO, Periodo
from comun.periodos import anio as periodo_anio
from comun.periodos import semestre as periodo_semestre

REGISTRO = RAIZ / "fuentes" / "ine_ech_victimizacion.yml"
PAIS = tid("pais", "UY")
CLAVE = ["indicador", "territorio_id", "periodo", "dimension", "categoria"]
COLUMNAS = ["indicador", "territorio_id", *COLUMNAS_PERIODO, "valor", "margen_error_95", "dimension", "categoria",
            "es_estimado", "cuadro", "informe"]
SIN_VIOLENCIA = {"2024-S2"}  # las preguntas sobre violencia se agregaron en el primer semestre de 2025 (Cuadro 6b)
# etiqueta sin llamadas ni unidad, en minúsculas → (qué dice, valor)
ETIQUETAS = [
    ("margen", None, r"margen de error al 95%(?: (?:hogares|personas))?"),
    ("unidad", "hogares", r"(?:eventos en )?hogares"),
    ("unidad", "personas", r"(?:eventos a las )?personas"),
    ("suma", None, r"total(?: de eventos)?"),
    ("delito", "Robos", r"robos"),
    ("delito", "Estafas", r"estafas?"),
    ("delito", "", r"total robos y estafas"),  # un porcentaje que publica el INE, no una suma (D-VI.4)
    ("medida", "vict_reportados", r"reportes(?: a la policía)?"),
    ("medida", "vict_denunciados", r"denuncias(?: formales)?"),
    ("proporcion", None, r"% de los robos"),  # proporción de otros valores (D-VI.4)
    ("nada", None, r"|porcentaje|en miles"),
]
SEMESTRES = {"primer semestre": 1, "s1": 1, "segundo semestre": 2, "s2": 2}
PERIODO = re.compile(r"(?:(primer semestre|segundo semestre|s1|s2|año) )?(20\d{2})")
NUMERO = re.compile(r"(\d+,\d)(?: ?\((\d+,\d)\))?(?: ?\(\d\))*")
# lo que un título puede decir además del texto de `cuadro`; cualquier otra cosa («Total país urbano») frena el informe
TITULO = re.compile(r"\(en miles\)|\(\d\)|porcentaje de personas según(?: su)?|de los hogares y las personas|según tipo"
                    r"|(?:valores )?promedios? mensual(?:es)?(?: del)?|valores promedio|(?:datos|valores) semestrales"
                    r"|(?:primer|segundo) semestre 20\d{2}(?: y (?:primer|segundo) semestre 20\d{2})?|año 20\d{2}|total país|[.,]")
UNIDAD = re.compile(r"\((%|miles)\)|(?<=\d{4}) (%)|^(porcentaje|en miles)\b")


class Informe(NamedTuple):
    observaciones: pd.DataFrame
    advertencias: list[str]
    totales: list[dict]  # informe, cuadro, periodo, de (qué suma), publicado, suma, partes


class _Tipo(NamedTuple):
    titulo: str  # texto del título, en minúsculas
    indicadores: dict[str, dict]


def registro() -> dict:
    return yaml.safe_load(REGISTRO.read_text(encoding="utf-8"))


def _tipos(indicadores: list[dict]) -> list[_Tipo]:
    tipos: dict[str, dict] = {}
    for i in indicadores:
        tipos.setdefault(i["cuadro"].lower(), {})[i["id"]] = i
    return [_Tipo(t, inds) for t, inds in tipos.items()]


def periodo_de(texto: str, clave: str, periodos: list[str]) -> Periodo | None:
    """El período de una etiqueta, leído con su informe (AC-VI6); None si la etiqueta no es un período."""
    if not (m := PERIODO.fullmatch(texto.lower())):
        return None
    tipo, a = m[1], int(m[2])
    if tipo in SEMESTRES:
        p = periodo_semestre(a, SEMESTRES[tipo])
    elif tipo == "año" or "-S" not in clave:
        p = periodo_anio(a)
    else:  # un año solo, en un informe semestral: el semestre de ese año que trae el informe
        candidatos = [x for x in periodos if x.startswith(f"{a}-")]
        if len(candidatos) > 1:
            raise ErrorInforme(f"informe {clave}: «{texto}» es ambiguo, el informe trae varios semestres de {a}")
        if not candidatos:
            raise ErrorInforme(f"informe {clave}: período inesperado «{texto}»")
        p = periodo_semestre(a, int(candidatos[0][-1]))
    if p.etiqueta not in periodos:
        raise ErrorInforme(f"informe {clave}: período inesperado «{texto}» (el registro dice {', '.join(periodos)})")
    return p


def _numero(celda: str, donde: str) -> tuple[float, float | None] | None:
    if celda in ("", ".."):
        return None  # sin dato, nunca 0 (AC-VI8)
    if not (m := NUMERO.fullmatch(celda)):
        raise ErrorInforme(f"{donde}: valor no numérico «{celda}»")
    return float(m[1].replace(",", ".")), float(m[2].replace(",", ".")) if m[2] else None


def _etiqueta(texto: str, clave: str, periodos: list[str], categorias: dict[str, str], donde: str) -> dict:
    """Lo que dice una etiqueta de fila o de columna: {"periodo": …}, {"unidad": …}, {"delito": …}…"""
    t = re.sub(r"\(\d\)", "", texto).lower()  # llamadas a notas
    escrita = {"en": "miles" if "miles" in m[0] else "%"} if (m := UNIDAD.search(t)) else {}
    t = " ".join(re.sub(r"\((?:%|miles)\)|(?<=\d{4}) %|[()]", " ", t).split())
    return escrita | _significado(t, texto, clave, periodos, categorias, donde)


def _significado(t: str, texto: str, clave: str, periodos: list[str], categorias: dict[str, str], donde: str) -> dict:
    if p := periodo_de(t, clave, periodos):
        return {"periodo": p}
    if t in categorias:
        return {"categoria": categorias[t]}
    for que, valor, patron in ETIQUETAS:
        if re.fullmatch(patron, t):
            if que == "margen":
                unidad = t.split()[-1]
                return {"margen": True, **({"unidad": unidad} if unidad in ("hogares", "personas") else {})}
            return {} if que == "nada" else {que: valor if valor is not None else True}
    raise ErrorInforme(f"{donde}: encabezado desconocido «{texto}»")


def _juntar(a: dict, b: dict, donde: str) -> dict:
    if choque := [k for k in a.keys() & b.keys() if a[k] != b[k]]:
        raise ErrorInforme(f"{donde}: dos encabezados de una celda se contradicen: {[(a[k], b[k]) for k in choque]}")
    return a | b


def _indicador(tipo: _Tipo, e: dict, donde: str) -> tuple[str, str]:
    """(indicador, categoría) de una celda, según sus etiquetas y los indicadores del cuadro."""
    if "unidad" in e and ("medida" in e or "categoria" in e):  # el INE los publica para el total
        raise ErrorInforme(f"{donde}: un cuadro que no se abre por hogares y personas dice «{e['unidad']}»")
    if "medida" in e:
        ind, cat = e["medida"], e.get("delito")
    elif "categoria" in e:
        ind, cat = next(iter(tipo.indicadores)), e["categoria"]
    else:
        ind, cat = next((i for i in tipo.indicadores if i.endswith(f"_{e.get('unidad')}")), None), e.get("delito", "")
        if ind == "vict_robos_hogares":
            if cat != "Robos":  # el INE no las releva: «..»
                raise ErrorInforme(f"{donde}: hay un valor de estafas de hogares, y el registro no lo espera")
            cat = ""
    if ind not in tipo.indicadores or cat is None:
        raise ErrorInforme(f"{donde}: no se sabe de qué indicador es la celda ({e})")
    return ind, cat


def _cuadro(c, tipo: _Tipo, clave: str, periodos: list[str], totales: list[dict]):
    """Las celdas de un cuadro: (indicador, período, categoría, valor, margen); valor None en una celda de margen.
    Agrega a `totales` los totales de eventos, con la suma de sus partes."""
    nombre = f"informe {clave}, {c.titulo.split(':')[0]}"
    categorias = {x.lower(): x for i in tipo.indicadores.values() for a in i.get("aperturas", [])
                  if a["dimension"] == "Percepción" for x in a["categorias"]}

    def leer(texto):
        return _etiqueta(texto, clave, periodos, categorias, nombre)

    if not c.encabezado:
        raise ErrorInforme(f"{nombre}: cuadro sin encabezado")
    texto = re.sub(r"^cuadro \w+: ", "", c.titulo.lower()).replace(tipo.titulo, "")
    if sobra := " ".join(TITULO.sub(" ", texto).split()):
        raise ErrorInforme(f"{nombre}: el título dice algo que el parser no conoce: «{sobra}»")
    if len(anchos := {len(f) for f in [*c.encabezado, *c.filas]}) > 1:
        raise ErrorInforme(f"{nombre}: filas con distinta cantidad de celdas {sorted(anchos)}")
    en_titulo = {"miles"} if "(en miles)" in c.titulo.lower() else set()
    columnas = [reduce(lambda a, b: _juntar(a, b, nombre), (leer(f[j]) for f in c.encabezado))
                for j in range(1, len(c.encabezado[0]))]
    filas = [(leer(f[0]), f) for f in c.filas]
    del_informe = None
    if not any("periodo" in e for e in [*columnas, *(e for e, _ in filas)]):
        # sin período en los encabezados, es el del informe, y el título lo confirma
        if not _dice(c.titulo, clave):
            raise ErrorInforme(f"{nombre}: el título no dice el período del informe")
        del_informe = _periodo_clave(clave)
    unico = {e["periodo"] for e in columnas if "periodo" in e}
    leidos = {e["periodo"].etiqueta for e in [*columnas, *(e for e, _ in filas)] if "periodo" in e}
    if leidos and (otros := _nombrados(c.titulo) - leidos):
        raise ErrorInforme(f"{nombre}: el título nombra {sorted(otros)} y el cuadro no trae ese período")
    eventos = all(i["unidad"].startswith("miles") for i in tipo.indicadores.values())
    partes, sumas = [], []
    for fila, f in filas:
        for j, col in enumerate(columnas, start=1):
            e = _juntar(col, fila, nombre)
            if "proporcion" in e or ("suma" in e and (not eventos or "margen" in e)):
                continue
            if "suma" in e and not NUMERO.fullmatch(f[j]):
                n = (None, None)  # un total vacío o ilegible no frena el informe: lo informa el control
            elif (n := _numero(f[j], nombre)) is None:
                continue
            # la columna del margen no repite el período de la columna de al lado (Cuadro 4 del anual)
            periodo = e.get("periodo") or del_informe or (next(iter(unico)) if len(unico) == 1 else None)
            if "suma" in e:  # sin período no tiene partes: si trae un número, lo informa el control
                sumas.append((periodo, e, n[0]))
                continue
            if periodo is None:
                raise ErrorInforme(f"{nombre}: una celda sin período («{f[0]}», columna {j})")
            ind, cat = _indicador(tipo, e, nombre)
            if "margen" not in e:
                partes.append((periodo, e, n[0]))
            unidad = "miles" if tipo.indicadores[ind]["unidad"].startswith("miles") else "%"
            if escritas := (en_titulo | ({e["en"]} if "en" in e else set())) - {unidad}:
                raise ErrorInforme(f"{nombre}: la unidad es {sorted(escritas)} y el registro dice «{unidad}» ({ind})")
            if ("margen" in e or n[1] is not None) and not tipo.indicadores[ind].get("margen"):
                raise ErrorInforme(f"{nombre}: «{f[j]}» trae un margen y el registro no espera margen en {ind}")
            yield (ind, periodo, cat, None, n[0]) if "margen" in e else (ind, periodo, cat, *n)
    for periodo, e, publicado in sumas:
        # el total de una fila o columna suma las celdas con sus mismas etiquetas: «Personas», los robos y las estafas
        de = {k: e[k] for k in ("unidad", "delito") if k in e}
        x = [v for p, o, v in partes if p == periodo and all(o.get(k) == y for k, y in de.items())]
        if publicado is None and not x:
            continue  # un total vacío de celdas vacías
        totales.append({"informe": clave, "cuadro": c.titulo.split(":")[0], "periodo": periodo.etiqueta if periodo else "sin período",
                        "de": " ".join(de.values()) or "todos", "publicado": publicado, "suma": round(sum(x), 1),
                        "partes": len(x)})


def _periodo_clave(clave: str) -> Periodo:
    a, _, n = clave.partition("-S")
    return periodo_semestre(int(a), int(n)) if n else periodo_anio(int(a))


def _nombrados(titulo: str) -> set[str]:
    """Los períodos que nombra un título: «2025-S1», «2025»."""
    return {f"{a}-S{SEMESTRES[s]}" if s in SEMESTRES else a
            for s, a in re.findall(r"(primer semestre|segundo semestre|año) (20\d{2})", titulo.lower())}


def _dice(titulo: str, clave: str) -> bool:
    """El título nombra el período del informe, y ningún otro."""
    a, _, n = clave.partition("-S")
    t = titulo.lower()
    if not n:
        return f"año {a}" in t and "semestre" not in t
    return re.findall(r"(\w+) semestre", t) == ["primer" if n == "1" else "segundo"] and f"semestre {a}" in t


def parsear_informe(html: bytes, clave: str, reg: dict | None = None) -> Informe:
    """Las observaciones de un informe, de todos los períodos que trae (los del registro)."""
    reg = registro() if reg is None else reg
    informe, donde = reg["informes"][clave], f"informe {clave}"
    periodos, tipos = informe["periodos"], _tipos(reg["indicadores"])
    p = _Tablas()
    try:
        p.feed(html.decode("utf-8"))
    except UnicodeDecodeError as e:
        raise ErrorInforme(f"{donde}: no está en UTF-8: {e}") from e
    celdas: dict[tuple, dict] = {}
    advertencias, totales = [], []
    for c in p.cuadros:
        if not c.titulo:
            continue
        tipo = next((t for t in tipos if t.titulo in c.titulo.lower() and "total país" in c.titulo.lower()), None)
        if tipo is None:
            advertencias.append(f"{donde}: cuadro sin leer «{c.titulo}»")
            continue
        antes = len(totales)
        for ind, periodo, cat, valor, margen in _cuadro(c, tipo, clave, periodos, totales):
            fila = celdas.setdefault((ind, periodo, cat), {"cuadro": c.titulo.split(":")[0]})
            for campo, x in (("valor", valor), ("margen_error_95", margen)):
                if x is not None and fila.setdefault(campo, x) != x:
                    raise ErrorInforme(f"{donde}: {ind} {periodo.etiqueta} {cat} trae dos valores: {fila[campo]} y {x}")
        if "cantidad de eventos" in tipo.titulo and len(totales) == antes:
            advertencias.append(f"{donde}: «{c.titulo.split(':')[0]}» no trae totales para comparar (AC-VI15)")
    dimension = {i["id"]: a["dimension"] for i in reg["indicadores"] for a in i.get("aperturas", [])}
    df = pd.DataFrame([{"indicador": ind, "territorio_id": PAIS, **periodo.columnas(), "margen_error_95": None, **f,
                        "dimension": dimension[ind] if cat else "", "categoria": cat, "es_estimado": False,
                        "informe": clave}
                       for (ind, periodo, cat), f in celdas.items()], columns=COLUMNAS)
    df["margen_error_95"] = df.margen_error_95.astype("float64")
    _completo(df, reg, clave)
    return Informe(df, advertencias, totales)


def _completo(df: pd.DataFrame, reg: dict, clave: str) -> None:
    """Cada indicador del catálogo tiene su valor (y su margen, si el INE lo publica) en cada período (AC-VI5)."""
    informe = reg["informes"][clave]
    esperados, con_margen = set(), set()
    for i in reg["indicadores"]:
        violencia = "violencia" in i["cuadro"]
        if violencia and not informe.get("con_violencia"):
            continue
        categorias = [x for a in i.get("aperturas", []) for x in a["categorias"]] or [""]
        if i["id"] in ("vict_reportados", "vict_denunciados"):
            categorias.append("")  # el total es un porcentaje publicado (D-VI.4)
        claves = {(i["id"], p, x) for p in informe["periodos"] for x in categorias
                  if not (violencia and p in SIN_VIOLENCIA)}
        esperados |= claves
        con_margen |= claves if i.get("margen") else set()
    campos = ["indicador", "periodo", "categoria"]
    hay = set(df.dropna(subset=["valor"])[campos].itertuples(index=False, name=None))
    margenes = set(df.dropna(subset=["margen_error_95"])[campos].itertuples(index=False, name=None))
    for que, falta in (("valores", esperados - hay), ("márgenes", con_margen - margenes)):
        if falta:
            raise ErrorInforme(f"informe {clave}: faltan {que} (¿falta un cuadro?): {sorted(falta)[:4]}")


def vigentes(informes: dict[str, pd.DataFrame], reg: dict | None = None) -> Resultado:
    """Los valores en vigor (AC-VI9): en un período republicado, vale el informe publicado más tarde, con su margen.
    Un cambio es advertencia."""
    publicado = {c: tuple(reversed(i["publicado"].split("/"))) for c, i in (reg or registro())["informes"].items()}
    todo = pd.concat([informes[c] for c in sorted(informes, key=publicado.__getitem__)], ignore_index=True)
    advertencias = []
    for (ind, _, periodo, _, cat), g in todo.groupby(CLAVE, sort=False):
        for (_, a), (_, b) in zip(g.iloc[:-1].iterrows(), g.iloc[1:].iterrows()):
            if (antes := _escrito(a)) != (ahora := _escrito(b)):
                advertencias.append(f"{ind} {periodo}{f' ({cat})' if cat else ''}: el informe {b.informe} cambia "
                                    f"{antes} por {ahora}")
    df = todo.drop_duplicates(CLAVE, keep="last").sort_values(["indicador", "periodo_inicio", "periodo_fin"], kind="stable")
    return Resultado(df.reset_index(drop=True), advertencias)


def _escrito(fila: pd.Series) -> str:
    return f"{fila.valor}" + ("" if pd.isna(fila.margen_error_95) else f" (± {fila.margen_error_95})")
