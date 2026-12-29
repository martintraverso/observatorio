"""Comparar territorios y resumen de un territorio (MCP.5, AC-MCP18…MCP21). Como en `valores.py`, cada valor sale tal
cual de `v_publicadas`: no se suma, no se promedia ni se calcula una proporción con los territorios listados (§4.1).
Un total aparece solo si la fuente lo publica como su propia observación (el del país, la región o el departamento)."""

from __future__ import annotations

from mcp.server.mcpserver.exceptions import ToolError

from .busqueda import ETIQUETA, LIMITE_MAX, MAX_BYTES, SITIO, Busqueda, bytes_resultado, niveles_cercanos, plegar
from .valores import REGLA_CV, Valores, solo_pais, texto_cita

# AC-MCP20: un nivel con más de 100 territorios se pagina de a 100 (o se acota con dentro_de)
POR_PAGINA = LIMITE_MAX
INTERIOR = "INE-2023/region/interior"  # todos los departamentos salvo Montevideo (como la app, AC-I23)
# las secciones de la ficha y sus temas, en su orden (app/src/lib/ficha/logica.ts, SECCIONES_FICHA)
SECCIONES_FICHA = [["Población"], ["Vivienda", "Hogares"], ["Trabajo", "Ingresos"], ["Pobreza"], ["Educación"],
                   ["Seguridad"]]
# lo primero que muestra la ficha: las cifras de su cabecera que son observaciones (personas y viviendas); la densidad
# y la superficie no son observaciones publicadas (AC-MCP14)
DESTACADOS = ["pob_total", "viviendas_total"]


def enlace_ficha(t: dict) -> str:
    return f"{SITIO}/territorio/{t['nivel']}/{t['codigo']}"


def texto_en_padre(temas: list[str], nivel_padre: str) -> str:
    """Igual que `textoEnPadre` de la app (AC-E28, AC-V24)."""
    if temas == ["Educación"] and nivel_padre == "departamento":
        return "Educación: datos por departamento"
    if temas == ["Seguridad"] and nivel_padre == "departamento":  # AC-C27
        return "Seguridad: datos por departamento, seccional policial y barrio"
    if temas == ["Pobreza"] and nivel_padre == "departamento":  # #485: el INE no publica la de cada departamento
        return "Pobreza: se publica para Montevideo"
    return f"{' e '.join(temas)}: se publica por {ETIQUETA.get(nivel_padre, nivel_padre).lower()}"


class Comparar:
    def __init__(self, busqueda: Busqueda, valores: Valores):
        self.busqueda, self.valores, self.con = busqueda, valores, valores.con
        self.tema = {i["codigo"]: i["tema"] for i in busqueda.indicadores}
        self.calculado_micro = {c for c, i in valores.indicadores.items() if i["es_calculado"]}

    # ------------------------------------------------------------------ comparar (AC-MCP18…MCP20)

    def _dentro_de(self, dentro_de: str | None) -> tuple[dict | None, set[str] | None]:
        """El departamento (id, código o nombre) o la región del Interior, y los ids de lo que contiene."""
        if not dentro_de:
            return None, None
        d = dentro_de.strip()
        por_id = self.busqueda.por_id
        t = por_id.get(d) or por_id.get(f"INE-2023/{d}") or por_id.get(f"INE-2023/region/{plegar(d)}")
        if t is None:
            try:
                t = self.busqueda.deptos[self.busqueda._depto(d)]
            except ToolError:
                raise ToolError(f"No hay el departamento o la región «{dentro_de}». Buscalo con buscar_territorios "
                                "(nivel departamento o region) y usá su id.") from None
        if t["nivel"] == "departamento":
            return t, {i for i, x in por_id.items() if x["depto"] == t["depto"] and i != t["id"]}
        if t["nivel"] == "pais":
            raise ToolError("Para todo el país, no pases dentro_de.")
        if t["id"] == INTERIOR:
            return t, {i for i, x in por_id.items() if x["depto"] and x["depto"] != "01" and x["nivel"] != "region"}
        raise ToolError(f"dentro_de acepta un departamento o la región del Interior; «{t['nombre']}» ({t['nivel']}) no: "
                        "la base no dice qué territorios la forman.")

    def comparar(self, indicador: str, nivel: str, periodo: str | None = None, dentro_de: str | None = None,
                 pagina: int = 1, orden: str = "mayor", cabecera: dict | None = None) -> dict:
        ind = self.valores._indicador(indicador)
        nivel = self.busqueda._nivel(nivel)
        if nivel is None:
            raise ToolError("Pasá un nivel (p. ej. departamento). Los niveles de un indicador están en buscar_indicadores.")
        if orden not in ("mayor", "menor"):
            raise ToolError("orden es «mayor» (de mayor a menor, por defecto) o «menor».")
        contenedor, adentro = self._dentro_de(dentro_de)
        territorios = [t for t in self.busqueda.territorios if t["nivel"] == nivel and (adentro is None or t["id"] in adentro)]
        if not territorios:
            raise ToolError(f"No hay territorios de nivel {nivel} dentro de {contenedor['nombre']}.")
        ids = [t["id"] for t in territorios]
        cur = self.con.cursor()
        periodos = [p for (p,) in cur.execute(
            "select periodo from v_publicadas where indicador = ? and territorio_id in (select unnest(?)) "
            "group by periodo order by max(periodo_fin), periodo", [indicador, ids]).fetchall()]
        resultado = {**(cabecera or {}), "indicador": self.valores._cabecera_indicador(indicador, ind),
                     "nivel": nivel, **({"dentro_de": self.valores._ref(contenedor["id"])} if contenedor else {})}
        if not periodos:  # §4.4: se dice, con los niveles que sí lo tienen
            return {**resultado, "valores": [], "motivo": f"no se publica por {ETIQUETA.get(nivel, nivel).lower()}"
                    + (f" dentro de {contenedor['nombre']}" if contenedor else "") + solo_pais(ind["niveles"]),
                    "otros_niveles": niveles_cercanos(ind["niveles"], nivel)}
        periodo = periodo.strip() if periodo else None
        if periodo is None:
            periodo, elegido = periodos[-1], "el último con datos en este nivel"
        elif periodo not in periodos:
            raise ToolError(f"El indicador «{indicador}» no tiene el período «{periodo}» en este nivel. Tiene: "
                            f"{', '.join(periodos[-6:])}. Los períodos de cada indicador están en buscar_indicadores.")
        else:
            elegido = "el pedido"
        filas = cur.execute(f"""
            select v.territorio_id, v.valor, v.es_estimado, v.captura_id, c.archivo, c.sha256, c.fecha_proceso, f.nombre,
                   f.organismo, {self.valores._margen}
            from v_publicadas v join capturas c on c.id = v.captura_id join fuentes f on f.id = v.fuente_id
            {self.valores._con_margen}
            where v.indicador = ? and v.periodo = ? and v.territorio_id in (select unnest(?))""",
                            [indicador, periodo, ids]).fetchall()
        filas = [f for f in filas if f[1] is not None]  # una observación sin valor no entra en el orden: va con los sin valor
        if not filas:
            return {**resultado, "periodo": periodo, "valores": [], "motivo": f"sin valores para {periodo}",
                    "sin_valor": {"cantidad": len(territorios)}}
        signo = -1 if orden == "mayor" else 1
        filas.sort(key=lambda f: (signo * f[1], self.busqueda.por_id[f[0]]["_n"], f[0]))  # el id: páginas estables
        con_valor = {f[0] for f in filas}
        varias_capturas = len({f[3] for f in filas}) > 1
        metodos = {f[10] for f in filas if f[10]}  # #348: el método va una vez si es uno solo; si no, en cada valor
        resultado["indicador"] = self.valores._cabecera_indicador(indicador, ind, [{"metodo": m} for m in metodos])
        lista, puesto = [], 0
        for n, (id_, valor, estimado, captura, *_, margen, metodo) in enumerate(filas):
            if n == 0 or valor != filas[n - 1][1]:
                puesto = n + 1  # los empates comparten puesto (1, 2, 2, 4)
            t = self.busqueda.por_id[id_]
            lista.append({"puesto": puesto, "id": id_, "nombre": t["nombre"], "valor": valor, "es_estimado": bool(estimado),
                          **({"margen_error_95": margen} if margen is not None else {}),
                          **({"metodo": metodo} if len(metodos) > 1 and metodo else {}),
                          **({"captura_id": captura} if varias_capturas else {})})
        paginas = max(1, -(-len(lista) // POR_PAGINA))
        if not 1 <= pagina <= paginas:
            raise ToolError(f"La página va de 1 a {paginas}.")
        capturas = {}
        for _, _, _, captura, archivo, sha, fecha, fuente, organismo, *_ in filas:
            capturas.setdefault(captura, {"captura_id": captura, "archivo": archivo, "sha256": sha, "fecha_proceso": fecha})
        _, _, _, _, archivo, sha, fecha, fuente, organismo, *_ = filas[0]
        sin_valor = [{"id": t["id"], "nombre": t["nombre"]} for t in territorios if t["id"] not in con_valor]
        resultado.update({
            "periodo": periodo, "periodo_elegido": elegido, "orden": f"de {orden} a {'menor' if orden == 'mayor' else 'mayor'}",
            "total_publicado": self._total(cur, indicador, periodo, contenedor),
            "con_valor": len(lista), "pagina": pagina, "paginas": paginas,
            **({"como_seguir": f"Hay {paginas} páginas de {POR_PAGINA}: pedí las otras con pagina, o acotá con dentro_de "
                               "(un departamento)."} if paginas > 1 else {}),
            "valores": lista[(pagina - 1) * POR_PAGINA: pagina * POR_PAGINA],
            "cita": {"fuente": fuente, "organismo": organismo, "capturas": list(capturas.values()),
                     "texto": texto_cita(organismo, fuente, archivo, sha, fecha, periodo)},
            "sin_valor": {"cantidad": len(sin_valor), "territorios": sin_valor}})
        # AC-MCP11: los territorios sin valor que entran en ~25 kB (dice cuántos quedaron afuera)
        n = min(len(sin_valor), POR_PAGINA)
        while n and bytes_resultado(resultado | {"sin_valor": {"cantidad": len(sin_valor), "territorios": sin_valor[:n]}}) > MAX_BYTES:
            n //= 2
        resultado["sin_valor"] = {"cantidad": len(sin_valor), "territorios": sin_valor[:n],
                                  **({"cuantos_mas": len(sin_valor) - n} if n < len(sin_valor) else {}),
                                  **({"motivo": REGLA_CV} if sin_valor and ind["es_calculado"] else {})}
        if bytes_resultado(resultado) > MAX_BYTES:  # AC-MCP11
            raise ToolError(f"La respuesta pasa de {MAX_BYTES // 1000} kB: acotá con dentro_de (un departamento).")
        return resultado

    def _total(self, cur, indicador: str, periodo: str, contenedor: dict | None) -> dict | None:
        """AC-MCP19: el valor que la fuente publica para el país (o el departamento o región de dentro_de), si lo
        publica como su propia observación. Nunca la suma, el promedio ni una proporción de los listados."""
        id_ = contenedor["id"] if contenedor else "INE-2023/pais/UY"
        fila = cur.execute(f"""select v.valor, v.es_estimado, {self.valores._margen}
                               from v_publicadas v {self.valores._con_margen}
                               where v.indicador = ? and v.periodo = ? and v.territorio_id = ?""",
                           [indicador, periodo, id_]).fetchone()
        if id_ not in self.busqueda.por_id:
            return None
        if fila is None:
            return {"territorio": self.valores._ref(id_), "valor": None,
                    "nota": "La fuente no publica este indicador para este territorio en este período: no lo calcules "
                            "sumando ni promediando los territorios listados (regla 1)."}
        ind = self.valores.indicadores[indicador]
        if ind["es_derivado"] or ind["es_calculado"]:
            nota = ("Es el valor de este territorio, calculado por el observatorio como el de cada territorio (ver "
                    "«indicador»); no sale de los territorios listados.")
        else:
            nota = ("Lo publica la fuente como su propia observación; no es la suma de los territorios listados, que "
                    "puede no coincidir (regla 1).")
        return {"territorio": self.valores._ref(id_), "valor": fila[0], "es_estimado": bool(fila[1]),
                **({"margen_error_95": fila[2]} if fila[2] is not None else {}), "nota": nota}

    # ------------------------------------------------------------------ resumen_territorio (AC-MCP21)

    def resumen(self, territorio: str, cabecera: dict | None = None) -> dict:
        id_ = self.valores._territorio(territorio)
        t = self.busqueda.por_id[id_]
        padres, p = [], self.busqueda.por_id.get(t["padre_id"])
        while p:
            padres.insert(0, p)
            p = self.busqueda.por_id.get(p["padre_id"])
        cur = self.con.cursor()

        def temas_de(tid: str, sin_calculados: bool = False) -> set[str]:
            return {self.tema.get(c) for (c,) in cur.execute(
                "select distinct indicador from v_publicadas where territorio_id = ?", [tid]).fetchall()
                    if not (sin_calculados and c in self.calculado_micro)} - {None}

        propios = temas_de(id_)
        # AC-V24 y AC-E28, como `datosEnPadre` de la app: por sección de la ficha sin datos propios, el nivel más
        # cercano que la contiene y sí publica esos temas (un calculado por el observatorio no es «se publica»)
        en_otro_nivel = []
        for temas in SECCIONES_FICHA:
            faltan = [x for x in temas if x not in propios]
            if len(faltan) < len(temas):
                continue
            for padre in reversed(padres):
                if con := [x for x in faltan if x in temas_de(padre["id"], sin_calculados=True)]:
                    en_otro_nivel.append({"temas": con, "texto": texto_en_padre(con, padre["nivel"]),
                                          "territorio": self.valores._ref(padre["id"]), "enlace": enlace_ficha(padre)})
                    break
        destacados = []
        for codigo in DESTACADOS:  # lo primero de la ficha, con su último período
            if codigo in self.valores.indicadores:
                try:
                    v = self.valores.obtener(codigo, [id_])
                except ToolError:
                    continue
                for x in (x for x in v["valores"] if x["valor"] is not None):
                    destacados.append({"indicador": codigo, "nombre": v["indicador"]["nombre"], "valor": x["valor"],
                                       "unidad": x["unidad"], "periodo": x["periodo"]["etiqueta"],
                                       "es_estimado": x["es_estimado"], "calculado": x["calculado"],
                                       "cita": x["cita"]["texto"], "captura_id": x["cita"]["captura_id"]})
        return {**(cabecera or {}), "territorio": {**self.valores._ref(id_), "codigo": t["codigo"]},
                "padres": [self.valores._ref(x["id"]) for x in padres],
                "pertenece_a": [self.valores._ref(x) for x in self.valores.pertenece_a.get(id_, [])
                                if x in self.busqueda.por_id and x not in {p["id"] for p in padres}],
                **({"seccionales_que_se_superponen": s} if (s := self.valores.seccionales_superpuestas(id_)) else {}),
                "temas": sorted(propios), "temas_en_otro_nivel": en_otro_nivel, "destacados": destacados,
                "enlace": enlace_ficha(t),
                "como_seguir": "Los demás indicadores: buscar_indicadores (con nivel) y obtener_valores con este id."}
