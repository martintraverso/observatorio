"""Valores con las reglas de datos (MCP.4a, AC-MCP12…MCP15 y MCP17). Cada valor sale tal cual de `v_publicadas` (solo
fuentes activas): nunca se suma, se promedia ni se sustituye por el de otro territorio o nivel (§4.1). Si no hay dato,
se dice por qué y qué territorios y niveles sí lo tienen (§4.4), sin dar sus valores en lugar del pedido."""

from __future__ import annotations

import duckdb
from mcp.server.mcpserver.exceptions import ToolError

from .busqueda import (
    ETIQUETA,
    ETIQUETA_CALCULO,
    MAX_BYTES,
    SITIO,
    bytes_resultado,
    es_calculado_sql,
    niveles_cercanos,
    tiene,
)

MAX_TERRITORIOS = 20
MAX_PUNTOS = 100  # AC-MCP11: filas por respuesta


def texto_cita(organismo: str, fuente: str, archivo: str | None, sha256: str | None, fecha, periodo: str | None = None) -> str:
    """«INE, Censo 2023. Archivo X (sha256 abc…), procesado el 2026-11-30. Período 2023.» (la de `listar_fuentes`)."""
    texto = f"{organismo}, {fuente}."
    if archivo:
        texto += f" Archivo {archivo} (sha256 {(sha256 or '')[:12]}…), procesado el {str(fecha)[:10]}."
    return texto + (f" Período {periodo}." if periodo else "")


# AC-I29 y AC-PB21: la regla de todos los calculados con microdatos
REGLA_CV = "un valor calculado con un coeficiente de variación mayor al 15 % no se publica"


def solo_pais(ind: dict) -> str:
    """AC-VI23: el final del motivo si la fuente publica solo el país (la victimización). Que un indicador tenga solo ese
    nivel no alcanza: en algunos cuadros del MEC es una apertura («Montevideo», «Resto del país»), no el total."""
    return ": la fuente publica solo el total del país" if list(ind["niveles_fuente"] or []) == ["pais"] else ""


class Valores:
    def __init__(self, con: duckdb.DuckDBPyConnection, territorios: dict[str, dict]):
        self.con = con
        self.territorios = territorios  # id -> {nivel, nombre, padre_id, …} (de Busqueda)
        cols = ["codigo", "nombre", "unidad", "nota", "es_derivado", "formula", "niveles", "periodos", "cuadro", "corte",
                "es_calculado", "fuente_id", "niveles_fuente"]
        self.indicadores = {f[0]: dict(zip(cols, f)) for f in con.execute(f"""
            select i.codigo, i.nombre, i.unidad, i.nota, i.es_derivado, i.formula, w.niveles, w.periodos, w.cuadro, w.corte,
                   {es_calculado_sql(con)}, i.fuente_id, f.niveles_publicados
            from indicadores i join fuentes f on f.id = i.fuente_id and f.estado = 'activa'
            left join indicadores_web w on w.codigo = i.codigo""").fetchall()}
        # #348 (regla 7 de §4): margen y método de cada valor calculado con microdatos, de la tabla `calculos`; y el
        # margen que publica la propia fuente, de `margenes` (#486, AC-PB29), solo si es de la captura de ese valor.
        # Un valor nunca tiene los dos (lo asegura `combinar`). Las bases de releases anteriores no traen las tablas.
        calculos, margenes = tiene(con, "calculos"), tiene(con, "margenes")
        self._con_margen = " ".join([
            *(["left join calculos k on k.indicador = v.indicador and k.territorio_id = v.territorio_id "
               "and k.periodo = v.periodo"] if calculos else []),
            *(["left join margenes m on m.indicador = v.indicador and m.territorio_id = v.territorio_id "
               "and m.periodo = v.periodo and m.captura_id = v.captura_id"] if margenes else [])])
        self._margen = (f"coalesce({'k.margen_error_95' if calculos else 'null'}, "
                        f"{'m.margen_error_95' if margenes else 'null'}), {'k.metodo' if calculos else 'null'}")
        self.pertenece_a: dict[str, list[str]] = {}
        for origen, destino in con.execute("select origen_id, destino_id from correspondencias "
                                           "where tipo = 'pertenece_a' order by destino_id").fetchall():
            self.pertenece_a.setdefault(origen, []).append(destino)

        # AC-C34 (D14): las seccionales que se superponen con cada sección, segmento o barrio, de mayor a menor parte de
        # su área. Una superposición no es pertenencia: nunca entra en `pertenece_a` ni en los contenedores.
        self.superpuestas: dict[str, list[tuple[str, float]]] = {}
        for origen, destino, peso in con.execute("select origen_id, destino_id, peso from correspondencias "
                                                 "where tipo = 'interseca' order by peso desc, destino_id").fetchall():
            if destino in territorios:
                self.superpuestas.setdefault(origen, []).append((destino, peso))
        # «seccional_policial/0110» sin la versión: la de la geometría de su nivel (MI-2025), no siempre INE-2023
        self.version = {t["nivel"]: id_.split("/", 1)[0] for id_, t in sorted(territorios.items())}

    def seccionales_superpuestas(self, id_: str) -> dict | None:
        if not (partes := self.superpuestas.get(id_)):
            return None
        return {"relacion": "se superpone, no contiene",  # corta: se repite por territorio; la regla está en observatorio://reglas
                "seccionales": [{"id": s, "nombre": self.territorios[s]["nombre"],
                                 "porcentaje_del_area": round(peso * 100, 1)} for s, peso in partes]}

    @staticmethod
    def recortar_superpuestas(resultado: dict) -> dict:
        """AC-MCP11: si la respuesta pasa de ~25 kB, deja en cada territorio las seccionales con más área (las mismas
        para todos: 5, 4… o ninguna) y dice cuántas quedaron afuera. Pidiendo menos territorios vienen todas."""
        listas = [s["alternativas"]["seccionales_que_se_superponen"] for s in resultado["sin_dato"]
                  if "seccionales_que_se_superponen" in s["alternativas"]]
        todas = [x["seccionales"] for x in listas]
        for n in range(5, -1, -1):
            if not listas or bytes_resultado(resultado) <= MAX_BYTES:
                break
            for x, lista in zip(listas, todas):
                x["seccionales"] = lista[:n]
                if len(lista) > n:
                    x["cuantas_mas"] = len(lista) - n
        return resultado

    # ------------------------------------------------------------------ validación (AC-MCP17)

    def _indicador(self, codigo: str) -> dict:
        if codigo not in self.indicadores:
            raise ToolError(f"No hay el indicador «{codigo}». Buscalo con buscar_indicadores y usá su código.")
        return self.indicadores[codigo]

    def _territorio(self, id_: str) -> str:
        """Acepta el id completo («INE-2023/departamento/11») o sin la versión («departamento/11»)."""
        t = id_.strip()
        if t in self.territorios:
            return t
        if (completo := f"{self.version.get(t.split('/')[0], 'INE-2023')}/{t}") in self.territorios:
            return completo
        raise ToolError(f"No hay el territorio «{id_}». Buscalo con buscar_territorios y usá su id.")

    def _contenedores(self, id_: str) -> list[str]:
        """Los territorios que contienen a `id_`: su cadena de padres y los de `pertenece_a` (con sus padres)."""
        vistos, pendientes = [], [id_]
        while pendientes:
            t = pendientes.pop(0)
            for otro in [self.territorios[t]["padre_id"], *self.pertenece_a.get(t, [])]:
                if otro and otro in self.territorios and otro not in vistos and otro != id_:
                    vistos.append(otro)
                    pendientes.append(otro)
        return vistos

    def _ref(self, id_: str) -> dict:
        t = self.territorios[id_]
        return {"id": id_, "nombre": t["nombre"], "nivel": t["nivel"]}

    # ------------------------------------------------------------------ obtener_valores

    def obtener(self, indicador: str, territorios: list[str], periodo: str | None = None) -> dict:
        ind = self._indicador(indicador)
        if not territorios:
            raise ToolError("Pasá al menos un territorio (su id, de buscar_territorios).")
        if len(territorios) > MAX_TERRITORIOS:
            raise ToolError(f"Como mucho {MAX_TERRITORIOS} territorios por llamada; para todo un nivel, usá comparar.")
        ids = list(dict.fromkeys(self._territorio(t) for t in territorios))
        cur = self.con.cursor()  # un cursor por llamada: el SDK corre las herramientas síncronas en hilos
        periodos = cur.execute("select periodo, max(periodo_fin) fin from v_publicadas where indicador = ? "
                               "group by periodo order by fin, periodo", [indicador]).fetchall()
        if not periodos:
            raise ToolError(f"El indicador «{indicador}» no tiene valores publicados.")
        nombres = [p for p, _ in periodos]
        periodo = periodo.strip() if periodo else None
        if periodo is None:
            periodo, elegido = nombres[-1], "el último con datos del indicador"
        elif periodo not in nombres:
            muestra = ", ".join(nombres) if len(nombres) <= 6 else f"{', '.join(nombres[:3])} … {', '.join(nombres[-3:])}"
            raise ToolError(f"El indicador «{indicador}» no tiene el período «{periodo}». Tiene {len(nombres)}: {muestra}. "
                            "Los períodos de cada indicador están en buscar_indicadores.")
        else:
            elegido = "el pedido"

        filas = cur.execute(f"""
            select v.territorio_id, v.valor, v.periodo, v.periodo_inicio, v.periodo_fin, v.tipo_periodo, v.es_estimado,
                   v.captura_id, c.archivo, c.sha256, c.fecha_proceso, f.nombre, f.organismo, {self._margen}
            from v_publicadas v join capturas c on c.id = v.captura_id join fuentes f on f.id = v.fuente_id
            {self._con_margen}
            where v.indicador = ? and v.periodo = ? and v.territorio_id in (select unnest(?))""",
                            [indicador, periodo, ids]).fetchall()
        por_territorio = {f[0]: f for f in filas}
        calculado = bool(ind["es_derivado"] or ind["es_calculado"])
        valores, sin_dato = [], []
        for id_ in ids:
            if id_ not in por_territorio:
                sin_dato.append(self._sin_dato(cur, ind, id_, periodo))
                continue
            (_, valor, per, inicio, fin, tipo, estimado, captura, archivo, sha, fecha, fuente, organismo, margen,
             metodo) = por_territorio[id_]
            v = {"territorio": self._ref(id_), "valor": valor, "unidad": ind["unidad"],
                 "periodo": {"etiqueta": per, "inicio": str(inicio), "fin": str(fin), "tipo": tipo},
                 "es_estimado": bool(estimado), "calculado": calculado}
            if ind["es_derivado"]:
                v["formula"] = ind["formula"]
            v.update(self._con_su_margen(margen, metodo))
            v["cita"] = {"fuente": fuente, "organismo": organismo, "archivo": archivo, "sha256": sha,
                         "fecha_proceso": fecha, "captura_id": captura,
                         "texto": texto_cita(organismo, fuente, archivo, sha, fecha, per)}
            valores.append(v)
        # la nota es del indicador y vale para todos sus valores: va una vez (llega a 1 800 caracteres; repetida en 20
        # valores pasaría los 25 kB de AC-MCP11)
        return {"indicador": self._cabecera_indicador(indicador, ind, valores),
                "periodo": periodo, "periodo_elegido": elegido, "valores": valores, "sin_dato": sin_dato}

    @staticmethod
    def _con_su_margen(margen: float | None, metodo: str | None) -> dict:
        """El margen, si lo hay, y el método, que solo tienen los calculados con microdatos."""
        return {**({"margen_error_95": margen} if margen is not None else {}), **({"metodo": metodo} if metodo else {})}

    @staticmethod
    def _cabecera_indicador(codigo: str, ind: dict, valores: list[dict] | None = None) -> dict:
        """El indicador, una vez: `calculado` si lo calculó el observatorio (fórmula sobre valores publicados, F4.2, o
        microdatos con su etiqueta, F3.9 y #348). La nota vale para todos sus valores.

        #348: el método de los calculados con microdatos (~700 caracteres) va una vez, acá, si es el mismo para todos
        los `valores` (se saca de cada uno); repetido en 19 departamentos pasaría los 25 kB de AC-MCP11."""
        cab = {"codigo": codigo, "nombre": ind["nombre"], "unidad": ind["unidad"],
               "calculado": bool(ind["es_derivado"] or ind["es_calculado"]),
               **({"formula": ind["formula"]} if ind["es_derivado"] else {})}
        if ind["es_calculado"]:
            cab["etiqueta_calculo"] = ETIQUETA_CALCULO
            cab["metodo_url"] = f"{SITIO}/fuentes/{ind['fuente_id']}"
            metodos = {v["metodo"] for v in valores or [] if "metodo" in v}
            if len(metodos) == 1:
                cab["metodo"] = metodos.pop()
                for v in valores:
                    v.pop("metodo", None)
        cab["nota"] = ind["nota"] or None
        return cab

    def _sin_dato(self, cur, ind: dict, id_: str, periodo: str, motivo_periodo: str | None = None) -> dict:
        """§4.4: por qué no hay y dónde sí hay (territorios que lo contienen, otros niveles), sin sus valores."""
        nivel = self.territorios[id_]["nivel"]
        niveles = list(ind["niveles"] or [])
        etiqueta = ETIQUETA.get(nivel, nivel)
        if ind["niveles"] is not None and nivel not in niveles:  # sin metadatos de niveles no se afirma que no se publica
            motivo = f"no se publica por {etiqueta if etiqueta.isupper() else etiqueta.lower()}{solo_pais(ind)}"
        else:
            motivo = motivo_periodo or f"sin dato para {periodo}"
            if ind["es_calculado"] and nivel in niveles:  # sin metadatos de niveles, la razón podría ser otra
                motivo += f" ({REGLA_CV})"
        contenedores = self._contenedores(id_)
        con_dato = {t for (t,) in cur.execute(
            "select distinct territorio_id from v_publicadas where indicador = ? and periodo = ? "
            "and territorio_id in (select unnest(?))", [ind["codigo"], periodo, contenedores or [""]]).fetchall()}
        propios = [p for (p,) in cur.execute(
            "select periodo from v_publicadas where indicador = ? and territorio_id = ? order by periodo_fin desc, "
            "periodo desc limit 5", [ind["codigo"], id_]).fetchall()]
        superpuestas = self.seccionales_superpuestas(id_) if "seccional_policial" in niveles else None
        return {"territorio": self._ref(id_), "sin_dato": True, "motivo": motivo,
                "alternativas": {"territorios_que_lo_contienen": [self._ref(t) for t in contenedores if t in con_dato],
                                 "otros_niveles": niveles_cercanos(niveles, nivel),
                                 "periodos_con_dato_en_este_territorio": propios,
                                 **({"seccionales_que_se_superponen": superpuestas} if superpuestas else {})}}

    # ------------------------------------------------------------------ obtener_serie (MCP.4b, #293)

    def _otro_concepto(self, codigo: str) -> list[dict]:
        """Decisión del mantenedor en #293 (1.a): los demás indicadores del mismo cuadro que tienen años que a este le
        faltan (candidatos al otro lado del corte). Se listan todos, sin recortar; nunca se unen a la serie."""
        ind = self.indicadores[codigo]
        propios = set(ind["periodos"] or [])
        return [{"codigo": c, "nombre": o["nombre"], "periodos": list(o["periodos"])}
                for c, o in sorted(self.indicadores.items())
                if c != codigo and o["cuadro"] and o["cuadro"] == ind["cuadro"] and set(o["periodos"] or []) - propios]

    def serie(self, indicador: str, territorio: str, hasta: str | None = None, cabecera: dict | None = None) -> dict:
        ind, id_ = self._indicador(indicador), self._territorio(territorio)
        cur = self.con.cursor()
        filas = cur.execute(f"""
            select v.valor, v.periodo, v.periodo_inicio, v.periodo_fin, v.tipo_periodo, v.es_estimado, v.captura_id,
                   c.archivo, c.sha256, c.fecha_proceso, f.nombre, f.organismo, {self._margen}
            from v_publicadas v join capturas c on c.id = v.captura_id join fuentes f on f.id = v.fuente_id
            {self._con_margen}
            where v.indicador = ? and v.territorio_id = ? order by v.periodo_fin, v.periodo_inicio, v.periodo""",
                            [indicador, id_]).fetchall()
        hasta = hasta.strip() if hasta else None
        if hasta:
            etiquetas = [f[1] for f in filas]
            if hasta not in etiquetas:
                raise ToolError(f"La serie de «{indicador}» en este territorio no tiene el período «{hasta}».")
            filas = filas[: etiquetas.index(hasta) + 1]
        resultado = {**(cabecera or {}),
                     "indicador": self._cabecera_indicador(indicador, ind),  # el método se completa en armar()
                     "territorio": self._ref(id_)}
        if ind["corte"]:  # AC-MCP16 con la decisión de #293 (1.a): un solo tramo, el motivo y el aviso (también sin datos)
            resultado["corte"] = {
                "motivo": ind["corte"],
                "aviso": "El concepto de este indicador cambia entre años (AC-E13): sus valores no son comparables con "
                         "los del otro concepto. La serie trae solo este indicador; no la unas con otros.",
                "otros_indicadores_del_cuadro": self._otro_concepto(indicador)}
        if not filas:
            ultimo = cur.execute("select periodo from v_publicadas where indicador = ? order by periodo_fin desc, "
                                 "periodo desc limit 1", [indicador]).fetchone()
            if not ultimo:
                raise ToolError(f"El indicador «{indicador}» no tiene valores publicados.")
            return {**resultado, "tramos": [],
                    "sin_dato": self._sin_dato(cur, ind, id_, ultimo[0], "sin datos en este territorio")}
        fuente, organismo = filas[0][10], filas[0][11]

        def armar(desde: int) -> dict:
            """La serie desde el punto `desde`. La fuente va una vez y cada archivo (captura) una vez: cada punto dice
            su captura_id (la serie mensual del INE tiene un archivo por mes)."""
            capturas, puntos = {}, []
            for valor, per, inicio, fin, tipo, estimado, captura, archivo, sha, fecha, _, _, margen, metodo in filas[desde:]:
                capturas.setdefault(captura, {"captura_id": captura, "archivo": archivo, "sha256": sha,
                                              "fecha_proceso": fecha})
                puntos.append({"periodo": per, "inicio": str(inicio), "fin": str(fin), "tipo": tipo, "valor": valor,
                               "es_estimado": bool(estimado), "captura_id": captura,
                               **self._con_su_margen(margen, metodo)})
            ultima = capturas[puntos[-1]["captura_id"]]
            r = {**resultado, "indicador": self._cabecera_indicador(indicador, ind, puntos),
                 "tramos": [{"desde": puntos[0]["periodo"], "hasta": puntos[-1]["periodo"], "puntos": puntos}],
                 "omitidos_anteriores": desde,
                 "cita": {"fuente": fuente, "organismo": organismo, "capturas": list(capturas.values()),
                          "texto": texto_cita(organismo, fuente, ultima["archivo"], ultima["sha256"], ultima["fecha_proceso"],
                                              f"{puntos[0]['periodo']} a {puntos[-1]['periodo']}")}}
            if desde:
                r["como_seguir"] = f"Faltan {desde} períodos anteriores: pedilos con hasta=«{filas[desde - 1][1]}»."
            return r

        # AC-MCP11: hasta MAX_PUNTOS y ~25 kB: los períodos más recientes que entran (y cómo pedir los anteriores)
        minimo = max(0, len(filas) - MAX_PUNTOS)
        if bytes_resultado(armar(minimo)) <= MAX_BYTES:
            return armar(minimo)
        bajo, alto = minimo, len(filas) - 1  # entra desde `alto`; buscamos el menor `desde` que entra
        if bytes_resultado(armar(alto)) > MAX_BYTES:
            raise ToolError(f"Un solo período de la serie pasa de {MAX_BYTES // 1000} kB.")
        while alto - bajo > 1:
            medio = (bajo + alto) // 2
            bajo, alto = (bajo, medio) if bytes_resultado(armar(medio)) <= MAX_BYTES else (medio, alto)
        return armar(alto)
