"""Familia y apertura de cada indicador de educación (M14.3a, #378; D-M14.7 a D-M14.9, AC-V61).

Cada indicador del anuario del MEC tiene su ruta en el encabezado del cuadro («FORMA DE ADMINISTRACIÓN/PÚBLICA/
Inicial en Escuelas/RURAL/SEXO/M»). Con reglas sobre esa ruta, más un registro por cuadro donde las reglas no
alcanzan (`fuentes/mapa/aperturas_mec.yml`), cada indicador recibe:

- `familia`: el código del total de su medida en el cuadro, o el de su primera apertura si el MEC no publica total
  (en ese caso todos los de la familia llevan `sin_total: true`, D-M14.8: nunca se suma un total);
- `apertura`: `[{dimension, valor}]`, `[]` para el total. Varias dimensiones se cruzan («Administración: Pública ·
  Sexo: Mujeres»), como en el mapa (M12.1b; respuesta 2 en #378);
- `medida`: el nombre de lo que mide su familia («Promovidos», «Tasa de promoción»; vacío si es la del cuadro), y
  `forma` si es otra forma del encabezado (otro año) o `aparte: true` si la columna quedó aparte (M14.5, #361);
- `detalle: true` cuando la «Oferta» (los segmentos sin encabezado) baja más de un nivel: la apertura lleva la ruta
  entera («Inicial en Escuelas › Rural») y «Ver por» ofrece solo el primer nivel (D-M14.9; respuesta 1 en #378).

Reglas:
- un encabezado conocido seguido de su valor es un par (dimension, valor); «TOTAL…» como valor no agrega par;
- un segmento que empieza con «TOTAL»/«Total» es el total de lo que viene antes: no agrega par, salvo que lo que
  sigue a «TOTAL» sea un valor conocido («TOTAL PRIVADOS», «TOTAL PLAN 94»): entonces es esa apertura, no un total
  (#379, respuesta 1);
- «RENDIMIENTO ESCOLAR/<medida>» o «RENDIMIENTO/<medida>» separa familias (una por medida: «Promovidos» y «No
  promovidos» son dos);
- una tasa calculada por el observatorio (`es_derivado`) es su propia medida;
- un segmento que el registro nombra entero en `valores` gana sobre la regla «TOTAL…» («Total Universidades»: «Oferta:
  Universidades»), y un valor de «Oferta» puede traer su jerarquía con « › » (#380, respuesta 1);
- en una fila con «/» («UDELAR/Ingresados Grado»), la parte que el registro lista en `medidas` es la medida (#380, 2);
- un indicador sin cuadro (la serie nacional de matrícula, AC-V66) es su propia familia (#380, respuesta 4);
- los demás segmentos son la «Oferta».

El registro, por cuadro, puede: nombrar dimensiones propias (`dimensiones: {ENCABEZADO: Dimensión}`, o una lista
de dimensiones que el encabezado abre en orden), nombrar valores propios (`valores: {TEXTO: "Dimensión: Valor"}`,
p. ej. «PLAN 94»: «Plan: 1994»; #379, respuesta 2), atar un total a su medida (`totales: {ruta: SEGMENTO}`, p. ej.
«TOTAL DOCENTES»: «PERSONAL DOCENTE»; #379, respuesta 3), decir qué
segmentos son medidas (`medidas: [SEGMENTO, …]`), la dimensión de las filas (`fila: Edad`), la fila que es el total del cuadro (`fila_total`; #380, 3.a), qué rutas forman
otra familia por ser otra forma del encabezado (`grupos: {prefijo de ruta: nombre}`, p. ej. el de un solo año) y qué rutas quedan aparte, en su propia familia,
porque no se sabe qué miden o repiten otra columna (`aparte: {ruta o patrón de código: motivo}`; por código, la
familia aparte conserva la apertura de la ruta). Nunca se descarta una columna: una
repetida da «aperturas repetidas» hasta que el registro la deja aparte con su motivo.
"""

from __future__ import annotations

import re
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

from comun.registro import RAIZ

REGISTRO = RAIZ / "fuentes" / "mapa" / "aperturas_mec.yml"

DIMENSIONES = {
    "FORMA DE ADMINISTRACIÓN": "Administración", "ADMINISTRACIÓN": "Administración", "SEXO": "Sexo",
    "ÁREA DEMOGRÁFICA": "Área", "ÁREA": "Área", "TIPO DE EDUCACIÓN": "Tipo de educación", "GRADO": "Grado",
    "EDAD": "Edad", "E D A D": "Edad", "AÑOS": "Edad", "MODALIDAD": "Modalidad", "NIVEL": "Nivel",
    "CATEGORÍA": "Categoría", "DISCAPACIDAD": "Discapacidad", "FUNCIÓN": "Función",
    "NIVEL EDUCATIVO ALCANZADO": "Nivel educativo alcanzado",
}
MEDIDAS = {"RENDIMIENTO ESCOLAR", "RENDIMIENTO"}  # «RENDIMIENTO/Promovido» en II-3 y II-4 (#379)
VALORES = {"M": "Mujeres", "MUJER": "Mujeres", "MUJERES": "Mujeres", "V": "Varones", "VARÓN": "Varones",
           "VARONES": "Varones", "H": "Varones", "HOMBRE": "Varones", "HOMBRES": "Varones"}
ORDINALES = {"primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4, "quinto": 5, "sexto": 6,
             "séptimo": 7, "octavo": 8, "noveno": 9}
SEPARADOR_OFERTA = " › "
# segmentos sin encabezado que son una medida (una familia cada una), como en II-2.2.12 «PROMOVIDOS/Sexo/Mujer»
MEDIDAS_SUELTAS = {"PROMOVIDOS", "NO PROMOVIDOS"}
# valores que dicen su dimensión aunque el MEC no ponga el encabezado
VALOR_DIMENSION = {"PÚBLICA": "Administración", "PÚBLICO": "Administración", "PRIVADA": "Administración",
                   "PRIVADO": "Administración", "MUJER": "Sexo", "MUJERES": "Sexo", "VARÓN": "Sexo", "VARONES": "Sexo",
                   "RURAL": "Área", "URBANA": "Área",
                   # #379: los subtotales «TOTAL PRIVADOS», «TOTAL LICEOS PÚBLICOS» (II-3.1.1, II-4.1.1)
                   "PÚBLICOS": "Administración", "PRIVADOS": "Administración",
                   "LICEOS PÚBLICOS": "Administración", "LICEOS PRIVADOS": "Administración"}
# el valor de esos subtotales, como lo escribe el resto del anuario (y el mapa)
VALOR_CANONICO = {"PÚBLICOS": "Pública", "PRIVADOS": "Privada", "LICEOS PÚBLICOS": "Pública",
                  "LICEOS PRIVADOS": "Privada"}


def es_total(seg: str) -> bool:
    return bool(re.match(r"^total\b", seg.strip(), re.IGNORECASE))


def valor(seg: str, dimension: str = "") -> str:
    """«PÚBLICA» → «Pública», «M» → «Mujeres», «1°» → «1.º» (como el mapa); un texto con minúsculas queda igual."""
    s = seg.strip().rstrip("*").strip()
    if s.upper() in VALORES:
        return VALORES[s.upper()]
    if dimension == "Grado" and (m := re.match(r"^(\d+)\s*(°|º|o|ero|do|to|vo|no|er)?\.?$", s, re.IGNORECASE)):
        return f"{m.group(1)}.º"
    if dimension == "Grado" and s.lower() in ORDINALES:
        return f"{ORDINALES[s.lower()]}.º"
    return s[:1] + s[1:].lower() if s.isupper() else s


def _clave(seg: str) -> str:
    """El segmento para comparar: sin espacios de más, sin el «*» de nota ni el punto final, en mayúsculas."""
    return " ".join(seg.strip().rstrip("*.").split()).upper()


def _par(conocido: tuple[str, str | None], clave: str, espera: list[str]) -> dict:
    """El par de un valor conocido; si el encabezado esperaba esa dimensión, la consume."""
    d, v = conocido
    if espera and espera[0] == d:
        espera.pop(0)
    return {"dimension": d, "valor": v if v is not None else valor(clave, d)}


def leer_registro(path: Path) -> dict:
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def fila_de(nombre: str, ruta: str) -> str:
    """La categoría de la fila (la «segunda» del cuadro, p. ej. la edad), que el nombre trae después de la ruta:
    «<título>: <ruta> — <fila>». «» si el cuadro no tiene filas."""
    resto = (nombre or "").split(": ", 1)[-1]
    return resto[len(ruta) + 3:].strip() if ruta and resto.startswith(f"{ruta} — ") else ""


def analizar(ruta: str, derivado: str | None, reg: dict, fila: str = "") -> tuple[str, list[dict], bool]:
    """(medida, apertura, detalle) de una ruta. `derivado`: el nombre de la tasa calculada (su medida), o None.
    `fila`: la categoría de la fila; su dimensión la nombra el registro (`fila: Edad`).
    Los encabezados esperan su valor en orden: «FORMA DE ADMINISTRACIÓN/TIPO DE EDUCACIÓN/PÚBLICA/Común» cruza
    Administración: Pública y Tipo de educación: Común; un «TOTAL» consume el encabezado que espera."""
    dims = {**DIMENSIONES, **(reg.get("dimensiones") or {})}
    medidas = MEDIDAS | {_clave(m) for m in reg.get("medidas") or []}
    # valores conocidos: {TEXTO: (dimensión, valor)}, los de siempre y los del registro («PLAN 94»: «Plan: 1994»)
    conocidos = {k: (d, VALOR_CANONICO.get(k)) for k, d in VALOR_DIMENSION.items()}
    del_registro = {_clave(k): tuple(v.split(": ", 1)) for k, v in (reg.get("valores") or {}).items()}
    conocidos |= del_registro
    grupo = next((g for pre, g in (reg.get("grupos") or {}).items() if (ruta or "").startswith(pre)), "")
    # «Educador/a auxiliar», «Maestra/o»: la «/» del valor no separa segmentos
    ruta = re.sub(r"(?<=[a-záéíóúñ])/(?=(?:a|o|as|os)\b)", "\u2215", ruta or "")
    segs = [s.replace("\u2215", "/") for s in ruta.split("/") if s.strip()]
    pares, oferta, espera, medida, lugar = [], [], [], "", None
    if total_de := (reg.get("totales") or {}).get(ruta.replace("\u2215", "/")):
        medida, segs = valor(total_de), []  # «TOTAL DOCENTES» es el total de la medida «Personal docente»
    i = 0
    while i < len(segs):
        seg, clave = segs[i], _clave(segs[i])
        resto = _clave(re.sub(r"^total\b", "", seg.strip(), flags=re.IGNORECASE)) if es_total(seg) else ""
        if clave in MEDIDAS and i + 1 < len(segs):  # «RENDIMIENTO ESCOLAR/PROMOVIDOS»
            # «No Promovido» y «No promovido» son la misma medida
            medida = "" if es_total(segs[i + 1]) else valor(segs[i + 1]).capitalize()
            i += 2
            continue
        if clave in medidas or clave in MEDIDAS_SUELTAS:  # el segmento mismo es la medida
            medida = valor(seg)
        elif es_total(seg) and clave in del_registro:
            # «Total Universidades»: el registro nombra el segmento entero y gana sobre la regla «TOTAL…» (#380, 1.a)
            if del_registro[clave][0] == "Oferta" and del_registro[clave][1]:
                lugar = len(pares) if lugar is None else lugar
                oferta.append(del_registro[clave][1])
            elif del_registro[clave][0] != "Oferta":
                pares.append(_par(del_registro[clave], clave, espera))
        elif clave in dims and clave not in DIMENSIONES:  # del registro, aunque empiece con «TOTAL» («TOTAL POR SEXO»)
            espera.extend([dims[clave]] if isinstance(dims[clave], str) else dims[clave])
        elif clave == "T" and espera and espera[0] == "Sexo":  # «SEXO/T»: el total de sexo
            espera.pop(0)
        elif es_total(seg) and (sexo := seg.strip().split(maxsplit=1)[-1].upper()) in VALORES:
            pares.append({"dimension": "Sexo", "valor": VALORES[sexo]})  # «TOTAL MUJERES»: no es un total
        elif es_total(seg) and resto in conocidos and conocidos[resto][0] not in {"Oferta", *(p["dimension"] for p in pares)}:
            # «TOTAL PRIVADOS», «TOTAL PLAN 94»: esa apertura (#379); «PÚBLICA/Total Público» sí es el total de lo anterior
            pares.append(_par(conocidos[resto], resto, espera))
        elif es_total(seg):
            if espera:
                espera.pop(0)
        elif clave in dims:
            espera.extend([dims[clave]] if isinstance(dims[clave], str) else dims[clave])
        elif clave in del_registro and del_registro[clave][0] == "Oferta":
            # el registro dice que es «Oferta» aunque un encabezado espere su valor (un encabezado corrido del MEC)
            if del_registro[clave][1]:  # «Oferta: » vacío: un nivel que agrupa todo el cuadro, no suma a la oferta
                lugar = len(pares) if lugar is None else lugar
                oferta.append(del_registro[clave][1])
            if espera and espera[0] == "Oferta":
                espera.pop(0)
        elif clave in conocidos and (not espera or espera[0] == conocidos[clave][0] or clave in del_registro):
            # «PRIVADA*/SEXO/Mujer», «TOTAL/Pública»: un valor conocido, con su encabezado o sin él
            pares.append(_par(conocidos[clave], clave, espera))
        elif espera:
            d = espera.pop(0)
            pares.append({"dimension": d, "valor": valor(seg, d)})
        else:
            lugar = len(pares) if lugar is None else lugar  # la «Oferta» va donde aparece en la ruta
            oferta.append(valor(seg))
        i += 1
    oferta = SEPARADOR_OFERTA.join(o for o in oferta if o)
    if oferta:
        pares.insert(lugar if lugar is not None else 0, {"dimension": "Oferta", "valor": oferta})
    # «UDELAR/Ingresados Grado»: la parte de la fila que el registro lista en `medidas` es la medida (#380, 2.a)
    del_reg_medidas = {_clave(m) for m in reg.get("medidas") or []}
    if fila and "/" in fila and (en_fila := [p for p in fila.split("/") if _clave(p) in del_reg_medidas]):
        medida = " · ".join(x for x in (medida, valor(en_fila[0])) if x)
        fila = "/".join(p for p in fila.split("/") if p not in en_fila)
    if fila and reg.get("fila_total") and _clave(fila) == _clave(reg["fila_total"]):
        fila = ""  # «CENFORES - INAU»: la fila que es el total del cuadro (#380, 3.a)
    if fila and _clave(fila) in del_registro:  # una fila que el registro nombra («MEDIA BÁSICA PÚBLICA»)
        pares.append(_par(del_registro[_clave(fila)], _clave(fila), []))
    elif fila and not es_total(fila):
        dimension = reg.get("fila") or "Fila"
        pares.append({"dimension": dimension, "valor": valor(fila, dimension)})
    if derivado:
        medida = f"calculado:{derivado}"
    return f"{medida} · {grupo}" if grupo else medida, pares, SEPARADOR_OFERTA in oferta


# M14.5 (#361): nombres para personas de las medidas que el MEC abrevia (II-6.2.1); «Total» es la medida del cuadro
MEDIDA_LEGIBLE = {"Egr.": "Egresados", "Ingr.": "Ingresados", "Matr.": "Matriculados", "Total": ""}


def medida_legible(medida: str) -> str:
    """La medida de una familia para el control «Medida» de la ficha (R3): «Tasa de promoción», «% en privada»,
    «Promovidos»; vacía si es la del cuadro (la app la nombra por su unidad)."""
    if medida.startswith("calculado:"):
        medida = medida.removeprefix("calculado:").split(": ")[-1]
        return re.sub(r"^(Tasa de promoción) en .*", r"\1", medida)
    return MEDIDA_LEGIBLE.get(medida, medida)


def familias(filas: list[dict], registro: dict, con_medida: bool = False) -> tuple[dict[str, dict], list[str]]:
    """{código: {familia, apertura, [sin_total], [detalle]}} de los indicadores del MEC y los errores de AC-V61.
    `filas`: {codigo, cuadro, ruta, es_derivado, nombre, formula}, en el orden del catálogo. Una tasa calculada no
    tiene ruta propia: toma la apertura de su numerador (el primer indicador de su fórmula) y su medida es su nombre
    («Tasa de promoción en educación primaria común»). `con_medida` suma `medida`, `forma` y `aparte` (M14.5)."""
    origen = {f["codigo"]: (f.get("ruta") or "", fila_de(f.get("nombre") or "", f.get("ruta") or "")) for f in filas}
    grupos: dict[tuple[str, str], list[tuple[str, list[dict], bool]]] = defaultdict(list)
    sin_fila, sin_cuadro = set(), []
    salida: dict[str, dict] = {}
    for f in filas:
        if not f.get("cuadro"):  # la serie nacional de matrícula (hoja sin cuadro, AC-V66): cada nivel, su familia (#380)
            if f["codigo"].startswith("edu_serie_"):
                salida[f["codigo"]] = {"familia": f["codigo"], "apertura": [], **({"medida": ""} if con_medida else {})}
            else:  # otra columna sin cuadro no pasa sin control (AC-V61)
                sin_cuadro.append(f"{f['codigo']}: sin cuadro y no es de la serie de matrícula")
            continue
        reg = registro.get(f["cuadro"]) or {}
        (ruta, fila), derivado = origen[f["codigo"]], None
        if f.get("es_derivado") in (True, "True", "true"):
            # «Tasa de promoción … pública — área demográfica · rural» y su total «… pública (por área demográfica)»
            # o «… pública (2021–2023)» (el período lo separa la forma del encabezado, `grupos`: #379)
            derivado = re.sub(r"\s*\((?:por [^)]*|\d{4}(?:–\d{4})?)\)$", "",
                              (f.get("nombre") or f["codigo"]).split(" — ")[0])
            numerador = re.search(r"\bedu_\w+", f.get("formula") or "")
            ruta, fila = origen.get(numerador.group(0) if numerador else "", (ruta, fila))
        aparte = reg.get("aparte") or {}
        # una columna sin explicar: su propia familia, nunca una apertura. Por ruta, o por código (patrón con «*»)
        # cuando la ruta es la de otra serie («TOTAL» sin privados, de 2020–2022: #379)
        por_codigo = next((k for k in aparte if k.startswith("edu_") and fnmatchcase(f["codigo"], k)), None)
        if ruta in aparte or por_codigo:
            # conserva su fila (la edad), y la apertura de su ruta si es otra serie con una ruta bien leída
            _, apertura, _ = analizar(ruta if por_codigo else "", None, reg, fila)
            grupos[(f["cuadro"], f"aparte:{por_codigo or ruta}")].append((f["codigo"], apertura, False))
            continue
        if fila and not reg.get("fila"):
            sin_fila.add(f["cuadro"])
        medida, apertura, detalle = analizar(ruta, derivado, reg, fila)
        grupos[(f["cuadro"], medida)].append((f["codigo"], apertura, detalle))
    errores = sin_cuadro + [f"{c}: tiene filas y falta `fila` (su dimensión) en el registro" for c in sorted(sin_fila)]
    for (cuadro, medida), ind in grupos.items():
        # un par que tienen todos los de la medida no es una apertura: es la medida («% en privada» viene de la columna
        # PRIVADA y es su propia familia, como en el mapa)
        comunes = [p for p in ind[0][1] if all(p in a for _, a, _ in ind)]
        ind = [(c, [p for p in a if p not in comunes], d) for c, a, d in ind]
        totales = [c for c, a, _ in ind if not a]
        claves = [tuple((p["dimension"], p["valor"]) for p in a) for _, a, _ in ind]
        repetidas = sorted({k for k in claves if claves.count(k) > 1})
        if len(totales) > 1:
            errores.append(f"{cuadro} {medida or '(total)'}: {len(totales)} totales ({', '.join(totales[:3])})")
        if repetidas:
            errores.append(f"{cuadro} {medida or '(total)'}: aperturas repetidas {repetidas[:2]}")
        # un mismo valor como «Oferta» y como otra dimensión: la regla leyó mal un segmento
        oferta = {v for a, _ in [(a, 0) for _, a, _ in ind] for p in a if p["dimension"] == "Oferta"
                  for v in p["valor"].split(SEPARADOR_OFERTA)}
        if choques := sorted({p["valor"] for _, a, _ in ind for p in a if p["dimension"] != "Oferta"} & oferta):
            errores.append(f"{cuadro} {medida or '(total)'}: {choques[:3]} como «Oferta» y como otra dimensión")
        familia = totales[0] if totales else ind[0][0]
        aparte = medida.startswith("aparte:")
        # la forma del encabezado (`grupos`, p. ej. «encabezado de 2020») va aparte del nombre de la medida
        forma = "" if aparte else next((g for g in ((registro.get(cuadro) or {}).get("grupos") or {}).values()
                                        if medida.endswith(f" · {g}")), "")
        nombre = "" if aparte else medida_legible(medida.removesuffix(f" · {forma}") if forma else medida)
        for codigo, apertura, detalle in ind:
            e = {"familia": familia, "apertura": apertura}
            if con_medida:
                e |= {"medida": nombre} | ({"forma": forma} if forma else {}) | ({"aparte": True} if aparte else {})
            if not totales:
                e["sin_total"] = True
            if detalle:
                e["detalle"] = True
            salida[codigo] = e
    return salida, errores
