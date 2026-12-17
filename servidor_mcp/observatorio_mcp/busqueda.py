"""Búsqueda de territorios e indicadores (MCP.3, AC-MCP8…MCP11). Funciones puras sobre listas cargadas una vez de la
base del release: el servidor las envuelve como herramientas. El plegado y el orden de territorios son los de la app
(`app/src/lib/busqueda.ts`)."""

from __future__ import annotations

import re
import unicodedata

import duckdb
import pydantic_core
from mcp.server.mcpserver.exceptions import ToolError  # el mensaje llega al LLM; un error cualquiera, no

LIMITE = 20  # filas por defecto en una lista (AC-MCP11)
LIMITE_MAX = 100
MAX_BYTES = 25_000  # ~25 kB de texto por resultado (AC-MCP11)

# F3.9 (regla 7 de §4, #348): los valores que el observatorio calcula con microdatos llevan esta etiqueta, su
# margen de error y su método dondequiera que se muestren.
ETIQUETA_CALCULO = "calculado por el observatorio a partir de los microdatos de la ECH (INE)"
# la página de la fuente explica el método (la app enlaza la misma, AC-I32)
SITIO = "https://martintraverso.github.io/observatorio"


def tiene(con: duckdb.DuckDBPyConnection, tabla: str, columna: str | None = None) -> bool:
    """Si la base tiene la tabla (o su columna): las de releases anteriores a F3.9b (#335) no traen `calculos` ni
    `indicadores.es_calculado`."""
    if columna is None:
        return bool(con.execute("select count(*) from information_schema.tables where table_name = ?",
                                [tabla]).fetchone()[0])
    return bool(con.execute("select count(*) from information_schema.columns where table_name = ? and column_name = ?",
                            [tabla, columna]).fetchone()[0])


def es_calculado_sql(con: duckdb.DuckDBPyConnection) -> str:
    return "coalesce(i.es_calculado, false)" if tiene(con, "indicadores", "es_calculado") else "false"


def geografia_visible_sql(con: duckdb.DuckDBPyConnection) -> str:
    """D-MCP.7, como `territorios_visibles` de pipeline/web.py: sin los territorios de una geografía cuya fuente no es
    activa (las seccionales del MI, mientras su fuente está «en preparación»)."""
    if not tiene(con, "fuentes", "version_geo"):
        return "true"
    return ("version_geo not in (select version_geo from fuentes where version_geo is not null "
            "group by version_geo having not bool_or(estado = 'activa'))")


ETIQUETA = {"pais": "País", "departamento": "Departamento", "seccion": "Sección censal", "segmento": "Segmento censal",
            "localidad": "Localidad", "barrio_mvd": "Barrio", "municipio_mvd": "Municipio", "ccz_mvd": "CCZ",
            "area_especial": "Área especial", "region": "Región", "seccional_policial": "Seccional policial"}
# Como la app: secciones y segmentos se buscan por código («Sección 05» se repite en cada departamento), salvo que se
# pida ese nivel. A diferencia de la app, el país y los municipios de Montevideo también se buscan por nombre.
POR_NOMBRE = {"pais", "departamento", "region", "localidad", "barrio_mvd", "municipio_mvd", "ccz_mvd",
              "seccional_policial"}
ORDEN_NIVEL = ["pais", "departamento", "region", "localidad", "barrio_mvd", "municipio_mvd", "ccz_mvd", "seccion",
               "seccional_policial", "segmento", "area_especial"]
# Del más grueso al más fino: el orden del catálogo de niveles (NIVELES_CATALOGO de pipeline/web.py; un test los compara)
CATALOGO = ["pais", "region", "departamento", "municipio_mvd", "seccional_policial", "seccion", "barrio_mvd", "segmento",
            "localidad", "ccz_mvd", "area_especial"]
NIVEL_POR_LARGO = {2: "departamento", 4: "seccion", 5: "localidad", 7: "segmento"}


def niveles_cercanos(niveles: list[str] | None, nivel: str) -> list[str]:
    """AC-C34: los otros niveles del indicador, del más cercano a `nivel` en el catálogo al más lejano; a igual
    distancia, primero el más grueso (el que lo puede contener)."""
    orden = {n: i for i, n in enumerate(CATALOGO)}
    aca = orden.get(nivel, len(orden))
    return sorted((n for n in niveles or [] if n != nivel),
                  key=lambda n: (abs(orden.get(n, len(orden)) - aca), orden.get(n, len(orden)), n))


def plegar(texto: str) -> str:
    """Igual que `plegar` de pipeline/web.py y de la app: minúsculas, sin tildes, espacios simples."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def bytes_resultado(datos: dict) -> int:
    """El largo en bytes del texto que manda el SDK: JSON con sangría de 2 (mcp.server.mcpserver.utilities)."""
    return len(pydantic_core.to_json(datos, fallback=str, indent=2))


def paginar(filas: list[dict], limite: int, clave: str, cabecera: dict | None = None) -> dict:
    """El resultado entero (la cabecera —release, aviso—, los totales y la lista bajo `clave`) con hasta `limite` filas
    (como mucho 100) y no más de MAX_BYTES tal como lo recibe el cliente. Dice cuántas hay y cuántas quedaron afuera."""
    limite = max(1, min(int(limite), LIMITE_MAX))

    def armar(n: int) -> dict:
        mas = len(filas) - min(n, len(filas))
        return {**(cabecera or {}), "total": len(filas), "devueltos": min(n, len(filas)), "hay_mas": mas > 0,
                "cuantos_mas": mas, clave: filas[:n]}

    if bytes_resultado(armar(limite)) <= MAX_BYTES:
        return armar(limite)
    bajo, alto = 1, limite  # la mayor cantidad que entra: entra `bajo`, no entra `alto`
    while alto - bajo > 1:
        medio = (bajo + alto) // 2
        bajo, alto = (medio, alto) if bytes_resultado(armar(medio)) <= MAX_BYTES else (bajo, medio)
    return armar(bajo)


class Busqueda:
    def __init__(self, con: duckdb.DuckDBPyConnection):
        cols = ["id", "nivel", "codigo", "nombre", "depto", "padre_id"]
        self.territorios = [dict(zip(cols, f)) for f in con.execute(
            f"select {', '.join(cols)} from territorios where {geografia_visible_sql(con)} order by id").fetchall()]
        for t in self.territorios:
            t["_n"] = plegar(t["nombre"])
        self.por_id = {t["id"]: t for t in self.territorios}
        for t in self.territorios:  # AC-C33, como la app: cada departamento tiene su «Seccional 10»; va con su nombre
            if t["nivel"] == "seccional_policial" and (padre := self.por_id.get(t["padre_id"])):
                t["_n"] += f" {padre['_n']}"
        orden = {n: i for i, n in enumerate(ORDEN_NIVEL)}
        self.niveles = sorted({t["nivel"] for t in self.territorios}, key=lambda n: (orden.get(n, len(orden)), n))
        self.deptos = {t["depto"]: t for t in self.territorios if t["nivel"] == "departamento"}

        cols = ["codigo", "nombre", "unidad", "tema", "fuente", "es_derivado", "formula", "niveles", "periodos",
                "es_calculado"]
        self.indicadores = [dict(zip(cols, f)) for f in con.execute(f"""
            select i.codigo, i.nombre, i.unidad, i.tema, f.nombre, i.es_derivado, i.formula, w.niveles, w.periodos,
                   {es_calculado_sql(con)}
            from indicadores i join fuentes f on f.id = i.fuente_id and f.estado = 'activa'
            left join indicadores_web w on w.codigo = i.codigo
            order by i.codigo""").fetchall()]
        for i in self.indicadores:
            i["_n"], i["_c"] = plegar(i["nombre"]), plegar(i["codigo"])
            i["_todo"] = f"{i['_n']} {i['_c']} {plegar(i['tema'] or '')}"
        self.temas = sorted({i["tema"] for i in self.indicadores if i["tema"]})

    # ------------------------------------------------------------------ territorios

    def _nivel(self, nivel: str | None) -> str | None:
        if not nivel:
            return None
        n = plegar(nivel).replace(" ", "_")
        if n not in self.niveles:
            raise ToolError(f"No hay el nivel «{nivel}». Niveles: {', '.join(self.niveles)}.")
        return n

    def _depto(self, depto: str | None) -> str | None:
        """Código INE del departamento («07», «7») o su nombre («Flores»)."""
        if not depto:
            return None
        d = depto.strip()
        if d.isdigit() and d.zfill(2) in self.deptos:
            return d.zfill(2)
        por_nombre = {t["_n"]: c for c, t in self.deptos.items()}
        if plegar(d) in por_nombre:
            return por_nombre[plegar(d)]
        raise ToolError(f"No hay el departamento «{depto}». Usá su código INE de dos cifras o su nombre "
                         f"(p. ej. {', '.join(f'{c} {t['nombre']}' for c, t in sorted(self.deptos.items())[:3])}).")

    def contexto(self, t: dict) -> str:
        """Nivel y padres, como la app: «Sección censal · Flores»."""
        partes, p = [ETIQUETA.get(t["nivel"], t["nivel"])], self.por_id.get(t["padre_id"])
        while p:
            partes.append(p["nombre"])
            p = self.por_id.get(p["padre_id"])
        return " · ".join(partes)

    def _puntuar_territorio(self, t: dict, q: str, es_numero: bool, nivel: str | None) -> int | None:
        """Menor es mejor, como la app: 0 código exacto, 1 nombre exacto, 2 empieza igual, 3 una palabra empieza
        igual, 4 contiene, 5 código que empieza igual."""
        if es_numero:
            if t["codigo"] == q:
                return 0
            if t["codigo"].startswith(q) and t["nivel"] != "area_especial":
                return 5
            return None
        if t["nivel"] not in POR_NOMBRE and t["nivel"] != nivel:
            return None
        n = t["_n"]
        if n == q:
            return 1
        if n.startswith(q):
            return 2
        if any(p.startswith(q) for p in re.split(r"[\s,.()-]+", n)):
            return 3
        if q in n:
            return 4
        return None

    def _seccional(self, q: str, nivel: str | None, depto: str | None) -> tuple[int, str | None] | None:
        """AC-C33: «seccional 10 montevideo», «seccional policial 10, de Montevideo», «seccional 10» (o «10», si se pidió
        ese nivel): el número y el departamento. El departamento se compara entero con los 19 nombres, nunca con el
        nombre de la seccional: «Seccional 4 Rivera» no es «Seccional 4 — BERNABE RIVERA», de Artigas."""
        if nivel not in (None, "seccional_policial"):
            return None
        m = re.fullmatch(r"(seccional (?:policial )?)?(?:n[°o]? ?)?(\d{1,2})(?:[ ,—-]+(?:del? |en )?(?:departamento de )?(.+))?", q)
        if not m or not (m.group(1) or nivel):
            return None
        if m.group(3) is None:
            return int(m.group(2)), depto
        suyo = next((c for c, t in self.deptos.items() if t["_n"] == m.group(3)), None)
        return (int(m.group(2)), suyo) if suyo and depto in (None, suyo) else None

    def buscar_territorios(self, texto: str = "", nivel: str | None = None, depto: str | None = None,
                           limite: int = LIMITE, cabecera: dict | None = None) -> dict:
        nivel, depto, q = self._nivel(nivel), self._depto(depto), plegar(texto)
        if not q and not (nivel or depto):
            raise ToolError("Pasá un texto (al menos 2 letras o un código), o un nivel o un departamento para listar.")
        # «sección 3» dentro de un departamento (o «3» si se pidió el nivel sección): el código 0703
        if depto and (m := re.fullmatch(r"seccion\s*(\d{1,2})" if nivel is None else r"(?:seccion\s*)?(\d{1,2})", q)) \
                and nivel in (None, "seccion"):
            q = depto + m.group(1).zfill(2)
        if secc := self._seccional(q, nivel, depto):
            nivel, depto = "seccional_policial", secc[1]
        es_numero = q.isdigit()
        encontrados = []
        for t in self.territorios:
            if (nivel and t["nivel"] != nivel) or (depto and t["depto"] != depto):
                continue
            if secc:
                if int(t["codigo"][2:]) == secc[0]:
                    encontrados.append((0, t))
            elif not q:
                encontrados.append((0, t))
            elif len(q) >= 2:  # como la app: menos de 2 caracteres no busca
                if (p := self._puntuar_territorio(t, q, es_numero, nivel)) is not None:
                    encontrados.append((p, t))
        orden = {n: i for i, n in enumerate(ORDEN_NIVEL)}
        encontrados.sort(key=lambda pt: (pt[0], orden.get(pt[1]["nivel"], len(orden)), len(pt[1]["codigo"]),
                                         # «Seccional 3» antes que «Seccional 10»: las seccionales, por código
                                         pt[1]["codigo"] if pt[1]["nivel"] == "seccional_policial" else pt[1]["_n"],
                                         pt[1]["codigo"]))
        filas = []
        for _, t in encontrados:
            padre = self.por_id.get(t["padre_id"])
            filas.append({"id": t["id"], "nivel": t["nivel"], "codigo": t["codigo"], "nombre": t["nombre"],
                          "depto": t["depto"] or None,
                          "padre": {"id": padre["id"], "nombre": padre["nombre"]} if padre else None,
                          "contexto": self.contexto(t)})
        return paginar(filas, limite, "territorios", cabecera)

    # ------------------------------------------------------------------ indicadores

    def _tema(self, tema: str | None) -> str | None:
        if not tema:
            return None
        por_plegado = {plegar(t): t for t in self.temas}
        if plegar(tema) not in por_plegado:
            raise ToolError(f"No hay el tema «{tema}». Temas: {', '.join(self.temas)}.")
        return por_plegado[plegar(tema)]

    @staticmethod
    def _puntuar_indicador(i: dict, q: str) -> int | None:
        """0 código exacto, 1 nombre exacto, 2 el nombre empieza igual, 3 el nombre contiene el texto, 4 todas las
        palabras están en el nombre, el código o el tema."""
        if i["_c"] == q:
            return 0
        if i["_n"] == q:
            return 1
        if i["_n"].startswith(q):
            return 2
        if q in i["_n"]:
            return 3
        if all(p in i["_todo"] for p in q.split()):
            return 4
        return None

    def buscar_indicadores(self, texto: str = "", tema: str | None = None, nivel: str | None = None,
                           limite: int = LIMITE, cabecera: dict | None = None) -> dict:
        tema, nivel, q = self._tema(tema), self._nivel(nivel), plegar(texto)
        encontrados = []
        for i in self.indicadores:
            if (tema and i["tema"] != tema) or (nivel and nivel not in (i["niveles"] or [])):
                continue
            p = self._puntuar_indicador(i, q) if q else 0
            if p is not None:
                encontrados.append((p, i))
        encontrados.sort(key=lambda pi: (pi[0], len(pi[1]["_n"]), pi[1]["codigo"]))
        filas = []
        for _, i in encontrados:
            periodos = list(i["periodos"] or [])
            fila = {"codigo": i["codigo"], "nombre": i["nombre"], "unidad": i["unidad"], "tema": i["tema"],
                    "fuente": i["fuente"], "niveles": list(i["niveles"] or []),
                    "periodos": {"cantidad": len(periodos), "primero": periodos[0] if periodos else None,
                                 "ultimo": periodos[-1] if periodos else None, "ultimos": periodos[-5:]},
                    "calculado": bool(i["es_derivado"] or i["es_calculado"])}
            if i["es_derivado"] and i["formula"]:
                fila["formula"] = i["formula"]
            if i["es_calculado"]:  # #348: regla 7 de §4
                fila["etiqueta_calculo"] = ETIQUETA_CALCULO
            filas.append(fila)
        return paginar(filas, limite, "indicadores", cabecera)
