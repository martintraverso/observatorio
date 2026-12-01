"""Valores con las reglas de datos (MCP.4a, AC-MCP12…MCP15 y MCP17). Cada valor sale tal cual de `v_publicadas` (solo
fuentes activas): nunca se suma, se promedia ni se sustituye por el de otro territorio o nivel (§4.1). Si no hay dato,
se dice por qué y qué territorios y niveles sí lo tienen (§4.4), sin dar sus valores en lugar del pedido."""

from __future__ import annotations

import duckdb
from mcp.server.mcpserver.exceptions import ToolError

from .busqueda import ETIQUETA

MAX_TERRITORIOS = 20


def texto_cita(organismo: str, fuente: str, archivo: str | None, sha256: str | None, fecha, periodo: str | None = None) -> str:
    """«INE, Censo 2023. Archivo X (sha256 abc…), procesado el 2026-11-30. Período 2023.» (la de `listar_fuentes`)."""
    texto = f"{organismo}, {fuente}."
    if archivo:
        texto += f" Archivo {archivo} (sha256 {(sha256 or '')[:12]}…), procesado el {str(fecha)[:10]}."
    return texto + (f" Período {periodo}." if periodo else "")


class Valores:
    def __init__(self, con: duckdb.DuckDBPyConnection, territorios: dict[str, dict]):
        self.con = con
        self.territorios = territorios  # id -> {nivel, nombre, padre_id, …} (de Busqueda)
        cols = ["codigo", "nombre", "unidad", "nota", "es_derivado", "formula", "niveles", "periodos"]
        self.indicadores = {f[0]: dict(zip(cols, f)) for f in con.execute("""
            select i.codigo, i.nombre, i.unidad, i.nota, i.es_derivado, i.formula, w.niveles, w.periodos
            from indicadores i join fuentes f on f.id = i.fuente_id and f.estado = 'activa'
            left join indicadores_web w on w.codigo = i.codigo""").fetchall()}
        self.pertenece_a: dict[str, list[str]] = {}
        for origen, destino in con.execute("select origen_id, destino_id from correspondencias "
                                           "where tipo = 'pertenece_a' order by destino_id").fetchall():
            self.pertenece_a.setdefault(origen, []).append(destino)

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
        if f"INE-2023/{t}" in self.territorios:
            return f"INE-2023/{t}"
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

        filas = cur.execute("""
            select v.territorio_id, v.valor, v.periodo, v.periodo_inicio, v.periodo_fin, v.tipo_periodo, v.es_estimado,
                   v.captura_id, c.archivo, c.sha256, c.fecha_proceso, f.nombre, f.organismo
            from v_publicadas v join capturas c on c.id = v.captura_id join fuentes f on f.id = v.fuente_id
            where v.indicador = ? and v.periodo = ? and v.territorio_id in (select unnest(?))""",
                            [indicador, periodo, ids]).fetchall()
        por_territorio = {f[0]: f for f in filas}
        calculado = bool(ind["es_derivado"])
        valores, sin_dato = [], []
        for id_ in ids:
            if id_ not in por_territorio:
                sin_dato.append(self._sin_dato(cur, ind, id_, periodo))
                continue
            (_, valor, per, inicio, fin, tipo, estimado, captura, archivo, sha, fecha, fuente, organismo) = por_territorio[id_]
            v = {"territorio": self._ref(id_), "valor": valor, "unidad": ind["unidad"],
                 "periodo": {"etiqueta": per, "inicio": str(inicio), "fin": str(fin), "tipo": tipo},
                 "es_estimado": bool(estimado), "calculado": calculado}
            if calculado:
                v["formula"] = ind["formula"]
            v["cita"] = {"fuente": fuente, "organismo": organismo, "archivo": archivo, "sha256": sha,
                         "fecha_proceso": fecha, "captura_id": captura,
                         "texto": texto_cita(organismo, fuente, archivo, sha, fecha, per)}
            valores.append(v)
        # la nota es del indicador y vale para todos sus valores: va una vez (llega a 1 800 caracteres; repetida en 20
        # valores pasaría los 25 kB de AC-MCP11)
        return {"indicador": {"codigo": indicador, "nombre": ind["nombre"], "unidad": ind["unidad"],
                              "calculado": calculado, **({"formula": ind["formula"]} if calculado else {}),
                              "nota": ind["nota"] or None},
                "periodo": periodo, "periodo_elegido": elegido, "valores": valores, "sin_dato": sin_dato}

    def _sin_dato(self, cur, ind: dict, id_: str, periodo: str) -> dict:
        """§4.4: por qué no hay y dónde sí hay (territorios que lo contienen, otros niveles), sin sus valores."""
        nivel = self.territorios[id_]["nivel"]
        niveles = list(ind["niveles"] or [])
        etiqueta = ETIQUETA.get(nivel, nivel)
        if ind["niveles"] is not None and nivel not in niveles:  # sin metadatos de niveles no se afirma que no se publica
            motivo = f"no se publica por {etiqueta if etiqueta.isupper() else etiqueta.lower()}"
        else:
            motivo = f"sin dato para {periodo}"
        contenedores = self._contenedores(id_)
        con_dato = {t for (t,) in cur.execute(
            "select distinct territorio_id from v_publicadas where indicador = ? and periodo = ? "
            "and territorio_id in (select unnest(?))", [ind["codigo"], periodo, contenedores or [""]]).fetchall()}
        propios = [p for (p,) in cur.execute(
            "select periodo from v_publicadas where indicador = ? and territorio_id = ? order by periodo_fin desc, "
            "periodo desc limit 5", [ind["codigo"], id_]).fetchall()]
        return {"territorio": self._ref(id_), "sin_dato": True, "motivo": motivo,
                "alternativas": {"territorios_que_lo_contienen": [self._ref(t) for t in contenedores if t in con_dato],
                                 "otros_niveles": [n for n in niveles if n != nivel],
                                 "periodos_con_dato_en_este_territorio": propios}}
