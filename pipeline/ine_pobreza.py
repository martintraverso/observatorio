"""F6.3a (#463): los cuadros de los informes anuales de pobreza del INE (LP 2017), AC-PB5…AC-PB10.

`parsear_informe(html_bytes, anio, anios)` es una función pura, sin red, con la biblioteca estándar. Busca cada
cuadro por su título (`<caption>`), no por su número, que cambia entre 2024 y 2025 (AC-PB8).

Encabezados:
- los de las columnas están en `<thead>`, a veces en dos filas con `colspan` («Interior» arriba, «Total» y sus dos
  áreas abajo);
- las regiones salen de `columnas` del registro (AC-PB5).

El margen al 95 % aparece de tres formas (AC-PB7):
- entre paréntesis en la celda («17,3 (0,9)»);
- en una columna «Margen de error al 95%»;
- en otro cuadro del mismo informe («Estimación puntual y márgenes de error al 95%, según región»).

Un mismo valor que aparece en dos cuadros tiene que coincidir. Un valor sin margen publicado queda sin margen.

`vigentes(informes)` junta los informes con las reglas de D-PB.2 y AC-PB9. `lineas_del_informe` lee las líneas
mensuales, que son solo un control de la planilla (D-PB.4). La captura y la carga: `ine_pobreza_captura.py` e
`ine_pobreza_cargar.py` (#479).
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import yaml
from territorios_2023 import tid

from comun.periodos import COLUMNAS_PERIODO
from comun.periodos import anio as periodo_anio
from comun.periodos import mes as periodo_mes

RAIZ = Path(__file__).resolve().parents[1]
REGISTRO = RAIZ / "fuentes" / "ine_ech_pobreza.yml"
COLUMNAS = ["indicador", "territorio_id", *COLUMNAS_PERIODO, "valor", "margen_error_95", "dimension", "categoria",
            "es_estimado", "cuadro", "informe"]
CLAVE = ["indicador", "territorio_id", "periodo", "dimension", "categoria"]
PAIS = "pais/UY"
INTERIOR = "region/interior"  # «Interior» solo (sin áreas debajo, o como grupo de la serie): el registro lo deja acá
FILAS = {  # etiqueta de fila → indicador
    "Personas bajo la LP": "pobreza_personas", "Hogares bajo la LP": "pobreza_hogares",
    "Personas bajo la LI": "indigencia_personas", "Hogares bajo la LI": "indigencia_hogares",
}
DIMENSIONES = {"edad": "Grupo de edad", "ascendencia": "Ascendencia étnico-racial",
               "sexo": "Sexo del referente del hogar"}
# título (sin «Cuadro N:», en minúsculas) → tipo de cuadro. El orden importa: el primero que coincide.
TIPOS = [
    ("ignorar", r"^valor de la línea de pobreza del hogar"),
    ("ignorar", r"^líneas de pobreza e indigencia per cápita"),  # solo control: lineas_del_informe (D-PB.4)
    ("serie", r"^evolución comparada de la (pobreza|indigencia) según metodologías 2006 y 2017"),
    ("margen", r"^incidencia de la pobreza en (los hogares|las personas) \(%\)\. estimación puntual y márgenes de "
               r"error al 95%, según región"),
    ("sexo", r"^incidencia de la pobreza en los hogares, .*según sexo del referente"),
    ("edad", r"^incidencia de la pobreza en (las )?personas, según grupos de edades"),
    ("ascendencia", r"^incidencia de la pobreza en (las )?personas, según ascendencia étnico-racial"),
    ("region", r"^incidencia de la (pobreza|indigencia|indigencia y de la pobreza) en (personas y hogares|los hogares|"
               r"personas), por región"),
    ("resumen", r"^incidencia de la (pobreza y de la indigencia|indigencia y de la pobreza) \(%\)\. total país"),
]
REQUERIDOS = {"resumen", "region", "edad", "ascendencia", "sexo", "margen"}
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Setiembre", "Octubre", "Noviembre",
         "Diciembre"]
LINEAS = {"CBA (LI)": "linea_indigencia", "LP inquilinos": "linea_pobreza_inquilinos",
          "LP no inquilinos": "linea_pobreza_no_inquilinos"}  # la CBNA no se carga ni se controla
NUMERO = re.compile(r"^(\d+(?:,\d+)?)(?: \((\d+(?:,\d+)?)\))?$")


class ErrorInforme(ValueError):
    pass


class Resultado(NamedTuple):
    observaciones: pd.DataFrame
    advertencias: list[str]


class _Cuadro(NamedTuple):
    titulo: str
    encabezado: list[list[str]]
    filas: list[list[str]]


class _Tablas(HTMLParser):
    """Título, filas del `<thead>` y del `<tbody>` (con los `colspan` expandidos) de cada tabla; sin el `<tfoot>`."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cuadros: list[_Cuadro] = []
        self._parte, self._fila, self._celda, self._span, self._titulo = None, None, None, 1, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.cuadros.append(_Cuadro("", [], []))
        elif tag == "caption":
            self._titulo = []
        elif tag in ("thead", "tbody", "tfoot"):
            self._parte = tag
        elif tag == "tr" and self._parte in ("thead", "tbody"):
            self._fila = []
        elif tag in ("td", "th") and self._fila is not None:
            self._celda = []
            if "rowspan" in dict(attrs):  # los fixtures no lo usan: correría los encabezados
                raise ErrorInforme("Celda con rowspan: el parser no la maneja")
            span = dict(attrs).get("colspan") or "1"
            self._span = int(span) if span.isdigit() else 1

    def handle_endtag(self, tag):
        if tag == "caption" and self._titulo is not None:
            self.cuadros[-1] = self.cuadros[-1]._replace(titulo=" ".join("".join(self._titulo).split()))
            self._titulo = None
        elif tag in ("td", "th") and self._celda is not None:
            self._fila.extend([" ".join("".join(self._celda).split())] * self._span)
            self._celda = None
        elif tag == "tr" and self._fila is not None:
            (self.cuadros[-1].encabezado if self._parte == "thead" else self.cuadros[-1].filas).append(self._fila)
            self._fila = None
        elif tag in ("thead", "tbody", "tfoot"):
            self._parte = None

    def handle_data(self, data):
        for destino in (self._celda, self._titulo):
            if destino is not None:
                destino.append(data)


def columnas_registro() -> dict[str, str]:
    """Región del informe → territorio, de `columnas` del registro (AC-PB5)."""
    return yaml.safe_load(REGISTRO.read_text(encoding="utf-8"))["columnas"]


def _tipo(titulo: str) -> tuple[str, str]:
    t = re.sub(r"^cuadro [^:]+: ", "", titulo.lower())
    for tipo, patron in TIPOS:
        if re.search(patron, t):
            return tipo, t
    raise ErrorInforme(f"Cuadro desconocido: «{titulo}»")


def _numero(celda: str, donde: str) -> tuple[float, float | None]:
    if not (m := NUMERO.match(celda)):
        raise ErrorInforme(f"{donde}: valor no numérico «{celda}»")
    v, margen = (float(x.replace(",", ".")) if x else None for x in m.groups())
    return v, margen


def _region(columnas: dict[str, str], arriba: str, abajo: str = "", donde: str = "") -> str:
    """Territorio de un encabezado de columna (o de una fila), con las dos filas del `<thead>` si las hay."""
    for nombre in (f"{arriba} / {abajo}" if abajo else None, abajo or arriba):
        if nombre and nombre in columnas:
            return tid(*columnas[nombre].split("/"))
    if not abajo and arriba == "Interior":
        return tid(*INTERIOR.split("/"))
    raise ErrorInforme(f"{donde}: región desconocida «{' / '.join(x for x in (arriba, abajo) if x)}»")


def _anio_titulo(titulo: str, donde: str) -> int:
    anios = re.findall(r"\b(?:19|20)\d{2}\b", titulo)
    if not anios:
        raise ErrorInforme(f"{donde}: el título no dice el año")
    return int(anios[-1])


def _cuadro(c: _Cuadro, tipo: str, titulo: str, columnas: dict[str, str]):
    """Las observaciones de un cuadro: (indicador, territorio, año, valor, margen, dimensión, categoría)."""
    nombre = c.titulo.split(":")[0]
    unidad = "hogares" if "hogares" in titulo else "personas"
    medida = "indigencia" if titulo.startswith("evolución comparada de la indigencia") else "pobreza"
    enc = c.encabezado
    if tipo == "serie":
        # dos filas de encabezado: unidad (Hogares, Personas) y método (LP 2006, LP 2017); filas de grupo (región)
        territorio = None
        for f in c.filas:
            if len(set(f)) == 1:
                territorio = _region(columnas, f[0], donde=nombre)
                continue
            if territorio is None:
                raise ErrorInforme(f"{nombre}: fila «{f[0]}» antes de la primera región")
            for j in range(1, len(f)):
                if enc[1][j].endswith(" 2017"):  # la LP 2006 nunca se carga (AC-PB9)
                    v, _ = _numero(f[j], nombre)
                    yield f"{medida}_{enc[0][j].lower()}", territorio, int(f[0]), v, None, "", ""
        return
    if tipo in ("region", "sexo"):
        regiones = {j: _region(columnas, enc[0][j], enc[1][j] if len(enc) > 1 else "", nombre)
                    for j in range(1, len(enc[0]))}
        anio = _anio_titulo(c.titulo, nombre)
        for f in c.filas:
            indicador, dim, cat = (FILAS.get(f[0]), "", "") if tipo == "region" else (
                "pobreza_hogares", DIMENSIONES["sexo"], f[0])
            if indicador is None:
                raise ErrorInforme(f"{nombre}: fila desconocida «{f[0]}»")
            for j, territorio in regiones.items():
                v, margen = _numero(f[j], nombre)
                yield indicador, territorio, anio, v, margen, dim, cat
        return
    # resumen, edad, ascendencia y margen: filas por indicador, categoría o región; columnas «Estimación» y
    # «Margen de error al 95%», o una columna por año con el margen entre paréntesis
    cab = enc[-1]
    if len(enc) == 2 and all(re.fullmatch(r"(?:19|20)\d{2}", x) for x in enc[0][1:]):
        anios = {j: int(enc[0][j]) for j in range(1, len(cab))}
        col_margen = None
    else:
        anios = {cab.index("Estimación"): _anio_titulo(c.titulo, nombre)}
        col_margen = cab.index("Margen de error al 95%") if "Margen de error al 95%" in cab else None
    for f in c.filas:
        indicador, territorio, dim, cat = f"pobreza_{unidad}", tid(*PAIS.split("/")), "", ""
        if tipo == "resumen":
            if (indicador := FILAS.get(f[0])) is None:
                raise ErrorInforme(f"{nombre}: fila desconocida «{f[0]}»")
        elif tipo == "margen":
            territorio = _region(columnas, f[0], donde=nombre)
        elif f[0] != "Total":  # la fila «Total» es el país sin apertura
            dim, cat = DIMENSIONES[tipo], f[0]
        for j, anio in anios.items():
            v, margen = _numero(f[j], nombre)
            if col_margen is not None:
                margen, _ = _numero(f[col_margen], nombre)
            yield indicador, territorio, anio, v, margen, dim, cat


def parsear_informe(html: bytes, anio: int, anios: list[int], columnas: dict[str, str] | None = None) -> Resultado:
    """Las observaciones LP 2017 de un informe anual, de los años `anios` (los del registro, D-PB.2)."""
    columnas = columnas_registro() if columnas is None else columnas
    p = _Tablas()
    try:
        p.feed(html.decode("utf-8"))
    except UnicodeDecodeError as e:
        raise ErrorInforme(f"El informe {anio} no está en UTF-8: {e}") from e
    filas, tipos, advertencias = [], set(), []
    for c in p.cuadros:
        if not c.titulo:
            continue
        tipo, titulo = _tipo(c.titulo)
        tipos.add(tipo)
        if tipo == "ignorar":
            continue
        for ind, territorio, a, v, margen, dim, cat in _cuadro(c, tipo, titulo, columnas):
            filas.append({"indicador": ind, "territorio_id": territorio, **periodo_anio(a).columnas(), "valor": v,
                          "margen_error_95": margen, "dimension": dim, "categoria": cat, "es_estimado": False,
                          "cuadro": c.titulo.split(":")[0], "informe": anio})
    con_serie = min(anios) < anio - 1  # la serie comparada solo vale en el informe que la trae (D-PB.2)
    requeridos = REQUERIDOS | ({"serie"} if con_serie else set())
    if faltan := sorted(requeridos - tipos):
        raise ErrorInforme(f"Al informe {anio} le faltan cuadros: {', '.join(faltan)}")
    df = pd.DataFrame(filas, columns=COLUMNAS)
    anteriores = df.periodo.astype(int) < anio
    # sin serie, de un año anterior solo vale el país (el Cuadro 1 de 2025 republica 2024)
    df = df[df.periodo.astype(int).isin(anios) & (~anteriores | con_serie | (df.territorio_id == tid("pais", "UY")))]
    _completo(df, anio, anios, con_serie, columnas)
    return Resultado(_unir(df, advertencias, f"informe {anio}"), advertencias)


def _completo(df: pd.DataFrame, anio: int, anios: list[int], con_serie: bool, columnas: dict[str, str]) -> None:
    """Cada cuadro esperado dejó sus valores (AC-PB8): un cuadro que falta de un par (pobreza e indigencia, hogares y
    personas, Cuadros 7 y 8) no deja pasar el informe con valores o márgenes de menos."""
    regiones = {tid(*v.split("/")) for v in columnas.values()}
    previos = {tid(*x.split("/")) for x in (PAIS, "departamento/01", INTERIOR)} if con_serie else {tid(*PAIS.split("/"))}
    esperados = {(i, t, str(a)) for i in FILAS.values() for a in anios
                 for t in (regiones if a == anio else previos)}
    sin = df[df.dimension == ""]
    hay = set(zip(sin.indicador, sin.territorio_id, sin.periodo))
    con_margen = set(zip(*[sin.dropna(subset=["margen_error_95"])[c] for c in ("indicador", "territorio_id", "periodo")]))
    margenes = {(i, t, str(anio)) for i in ("pobreza_personas", "pobreza_hogares") for t in regiones}
    if falta := sorted(esperados - hay) or sorted(margenes - con_margen):
        raise ErrorInforme(f"Al informe {anio} le faltan valores o márgenes (¿falta un cuadro?): {falta[:4]}")
    if not set(df.dimension) >= set(DIMENSIONES.values()):
        raise ErrorInforme(f"Al informe {anio} le faltan aperturas: {sorted(set(DIMENSIONES.values()) - set(df.dimension))}")


def _unir(df: pd.DataFrame, advertencias: list[str], donde: str) -> pd.DataFrame:
    """Una fila por valor: los cuadros que lo repiten tienen que coincidir; el margen sale del primero que lo trae."""
    salida = []
    for clave, g in df.groupby(CLAVE, sort=False):
        if g.valor.nunique() > 1:
            raise ErrorInforme(f"{donde}: {clave} vale distinto según el cuadro: "
                               f"{dict(zip(g.cuadro, g.valor))}")
        fila = g.iloc[0].copy()
        margenes = g.dropna(subset=["margen_error_95"])
        if len(margenes):
            fila["margen_error_95"] = margenes.margen_error_95.iloc[0]
            if margenes.margen_error_95.nunique() > 1:
                advertencias.append(f"{donde}: el margen de {clave} difiere según el cuadro "
                                    f"({dict(zip(margenes.cuadro, margenes.margen_error_95))}); vale el de "
                                    f"{margenes.cuadro.iloc[0]}")
            fila["cuadro"] = margenes.cuadro.iloc[0]
        salida.append(fila)
    return pd.DataFrame(salida, columns=COLUMNAS).reset_index(drop=True)


def vigentes(informes: dict[int, pd.DataFrame]) -> Resultado:
    """Los valores en vigor: donde un informe posterior republica un año (el país de 2024 en el Cuadro 1 de 2025),
    vale el posterior, con su margen (AC-PB9). Una diferencia entre informes es advertencia."""
    advertencias = []
    todo = pd.concat([informes[a] for a in sorted(informes)], ignore_index=True)
    for clave, g in todo.groupby(CLAVE, sort=False):
        if len(g) > 1 and (g.valor.nunique() > 1 or g.margen_error_95.nunique(dropna=False) > 1):
            advertencias.append(f"{clave}: el informe {g.informe.iloc[-1]} cambia "
                                f"{g[['valor', 'margen_error_95']].iloc[0].tolist()} por "
                                f"{g[['valor', 'margen_error_95']].iloc[-1].tolist()}")
    df = todo.drop_duplicates(CLAVE, keep="last").sort_values(["indicador", "territorio_id", "periodo"])
    return Resultado(df.reset_index(drop=True), advertencias)


def lineas_del_informe(html: bytes, anio: int) -> pd.DataFrame:
    """Las líneas per cápita mensuales del informe (Cuadro 10 de 2024, Cuadro 8 de 2025), solo para controlar la
    planilla: el mes *m* del informe es el *m − 1* de la planilla (D-PB.4), y sale ya corrido."""
    p = _Tablas()
    p.feed(html.decode("utf-8"))
    cuadros = [c for c in p.cuadros if re.search(r": líneas de pobreza e indigencia per cápita", c.titulo.lower())]
    if len(cuadros) != 1:
        raise ErrorInforme(f"se esperaba un cuadro de líneas per cápita y hay {len(cuadros)}")
    c = cuadros[0]
    if [f[0] for f in c.filas] != MESES or _anio_titulo(c.titulo, "líneas") != anio:
        raise ErrorInforme(f"el cuadro de líneas no trae los doce meses de {anio}")
    columnas = {j: (LINEAS[x], {"Montevideo": tid("departamento", "01"), "Interior": tid(*INTERIOR.split("/"))}[r])
                for j, (r, x) in enumerate(zip(*c.encabezado)) if x in LINEAS and r in ("Montevideo", "Interior")}
    if len(set(columnas.values())) != 2 * len(LINEAS):
        raise ErrorInforme("el cuadro de líneas no trae las seis columnas esperadas")
    filas = []
    for m, f in enumerate(c.filas, start=1):
        periodo = periodo_mes(anio, m - 1) if m > 1 else periodo_mes(anio - 1, 12)
        for j, (indicador, territorio) in columnas.items():
            if not re.fullmatch(r"\d{1,3}(\.\d{3})*", f[j]):
                raise ErrorInforme(f"el cuadro de líneas trae un valor no numérico: «{f[j]}»")
            filas.append({"indicador": indicador, "territorio_id": territorio, "periodo": periodo.etiqueta,
                          "valor": float(f[j].replace(".", ""))})
    return pd.DataFrame(filas)
