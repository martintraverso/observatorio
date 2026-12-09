"""Familia y apertura de cada indicador de educación (M14.3a, #378; D-M14.7 a D-M14.9, AC-V61).

Cada indicador del anuario del MEC tiene su ruta en el encabezado del cuadro («FORMA DE ADMINISTRACIÓN/PÚBLICA/
Inicial en Escuelas/RURAL/SEXO/M»). Con reglas sobre esa ruta, más un registro por cuadro donde las reglas no
alcanzan (`fuentes/mapa/aperturas_mec.yml`), cada indicador recibe:

- `familia`: el código del total de su medida en el cuadro, o el de su primera apertura si el MEC no publica total
  (en ese caso todos los de la familia llevan `sin_total: true`, D-M14.8: nunca se suma un total);
- `apertura`: `[{dimension, valor}]`, `[]` para el total. Varias dimensiones se cruzan («Administración: Pública ·
  Sexo: Mujeres»), como en el mapa (M12.1b; respuesta 2 en #378);
- `detalle: true` cuando la «Oferta» (los segmentos sin encabezado) baja más de un nivel: la apertura lleva la ruta
  entera («Inicial en Escuelas › Rural») y «Ver por» ofrece solo el primer nivel (D-M14.9; respuesta 1 en #378).

Reglas:
- un encabezado conocido seguido de su valor es un par (dimension, valor); «TOTAL…» como valor no agrega par;
- un segmento que empieza con «TOTAL»/«Total» es el total de lo que viene antes: no agrega par;
- «RENDIMIENTO ESCOLAR/<medida>» separa familias (una por medida: «Promovidos» y «No promovidos» son dos);
- una tasa calculada por el observatorio (`es_derivado`) es su propia medida;
- los demás segmentos son la «Oferta».

El registro, por cuadro, puede: nombrar dimensiones propias (`dimensiones: {ENCABEZADO: Dimensión}`), decir qué
segmentos son medidas (`medidas: [SEGMENTO, …]`), la dimensión de las filas (`fila: Edad`), qué rutas forman
otra familia por ser otra forma del encabezado (`grupos: {prefijo de ruta: nombre}`, p. ej. el de un solo año) y qué rutas quedan aparte, en su propia familia,
porque no se sabe qué miden o repiten otra columna (`aparte: {ruta: motivo}`). Nunca se descarta una columna: una
repetida da «aperturas repetidas» hasta que el registro la deja aparte con su motivo.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

from comun.registro import RAIZ

REGISTRO = RAIZ / "fuentes" / "mapa" / "aperturas_mec.yml"
# Capítulos del anuario ya revisados (M14.3a: II-1 y II-2; M14.3b, #379: II-3 y II-4; M14.3c, #380: II-5 a II-8). Los
# indicadores de los demás todavía no llevan familia en la ficha (salvo los del mapa, que la traen de su registro).
CUBIERTOS = ("II-1.", "II-2.")

DIMENSIONES = {
    "FORMA DE ADMINISTRACIÓN": "Administración", "ADMINISTRACIÓN": "Administración", "SEXO": "Sexo",
    "ÁREA DEMOGRÁFICA": "Área", "ÁREA": "Área", "TIPO DE EDUCACIÓN": "Tipo de educación", "GRADO": "Grado",
    "EDAD": "Edad", "E D A D": "Edad", "AÑOS": "Edad", "MODALIDAD": "Modalidad", "NIVEL": "Nivel",
    "CATEGORÍA": "Categoría", "DISCAPACIDAD": "Discapacidad", "FUNCIÓN": "Función",
    "NIVEL EDUCATIVO ALCANZADO": "Nivel educativo alcanzado",
}
MEDIDAS = {"RENDIMIENTO ESCOLAR"}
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
                   "RURAL": "Área", "URBANA": "Área"}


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
    medidas = MEDIDAS | set(reg.get("medidas") or [])
    grupo = next((g for pre, g in (reg.get("grupos") or {}).items() if (ruta or "").startswith(pre)), "")
    # «Educador/a auxiliar», «Maestra/o»: la «/» del valor no separa segmentos
    ruta = re.sub(r"(?<=[a-záéíóúñ])/(?=(?:a|o|as|os)\b)", "\u2215", ruta or "")
    segs = [s.replace("\u2215", "/") for s in ruta.split("/") if s.strip()]
    pares, oferta, espera, medida, lugar = [], [], [], "", None
    i = 0
    while i < len(segs):
        seg, clave = segs[i], segs[i].strip().rstrip("*").strip().upper()
        if clave in MEDIDAS and i + 1 < len(segs):  # «RENDIMIENTO ESCOLAR/PROMOVIDOS»
            medida = "" if es_total(segs[i + 1]) else valor(segs[i + 1])
            i += 2
            continue
        if clave in medidas or clave in MEDIDAS_SUELTAS:  # el segmento mismo es la medida
            medida = valor(seg)
        elif es_total(seg) and (sexo := seg.strip().split(maxsplit=1)[-1].upper()) in VALORES:
            pares.append({"dimension": "Sexo", "valor": VALORES[sexo]})  # «TOTAL MUJERES»: no es un total
        elif es_total(seg):
            if espera:
                espera.pop(0)
        elif clave in dims:
            espera.append(dims[clave])
        elif espera:
            d = espera.pop(0)
            pares.append({"dimension": d, "valor": valor(seg, d)})
        elif clave in VALOR_DIMENSION:  # «PRIVADA*/SEXO/Mujer», «TOTAL/Pública»: un valor conocido sin encabezado
            d = VALOR_DIMENSION[clave]
            pares.append({"dimension": d, "valor": valor(seg, d)})
        else:
            lugar = len(pares) if lugar is None else lugar  # la «Oferta» va donde aparece en la ruta
            oferta.append(valor(seg))
        i += 1
    if oferta:
        pares.insert(lugar if lugar is not None else 0, {"dimension": "Oferta", "valor": SEPARADOR_OFERTA.join(oferta)})
    if fila and not es_total(fila):
        dimension = reg.get("fila") or "Fila"
        pares.append({"dimension": dimension, "valor": valor(fila, dimension)})
    if derivado:
        medida = f"calculado:{derivado}"
    return f"{medida} · {grupo}" if grupo else medida, pares, len(oferta) > 1


def familias(filas: list[dict], registro: dict) -> tuple[dict[str, dict], list[str]]:
    """{código: {familia, apertura, [sin_total], [detalle]}} de los indicadores del MEC y los errores de AC-V61.
    `filas`: {codigo, cuadro, ruta, es_derivado, nombre, formula}, en el orden del catálogo. Una tasa calculada no
    tiene ruta propia: toma la apertura de su numerador (el primer indicador de su fórmula) y su medida es su nombre
    («Tasa de promoción en educación primaria común»)."""
    origen = {f["codigo"]: (f.get("ruta") or "", fila_de(f.get("nombre") or "", f.get("ruta") or "")) for f in filas}
    grupos: dict[tuple[str, str], list[tuple[str, list[dict], bool]]] = defaultdict(list)
    sin_fila = set()
    for f in filas:
        reg = registro.get(f["cuadro"]) or {}
        (ruta, fila), derivado = origen[f["codigo"]], None
        if f.get("es_derivado") in (True, "True", "true"):
            # «Tasa de promoción … pública — área demográfica · rural» y su total «… pública (por área demográfica)»
            derivado = re.sub(r"\s*\(por [^)]*\)$", "", (f.get("nombre") or f["codigo"]).split(" — ")[0])
            numerador = re.search(r"\bedu_\w+", f.get("formula") or "")
            ruta, fila = origen.get(numerador.group(0) if numerador else "", (ruta, fila))
        if ruta in (reg.get("aparte") or {}):  # una columna sin explicar: su propia familia, nunca una apertura
            grupos[(f["cuadro"], f"aparte:{ruta}")].append((f["codigo"], [], False))
            continue
        if fila and not reg.get("fila"):
            sin_fila.add(f["cuadro"])
        medida, apertura, detalle = analizar(ruta, derivado, reg, fila)
        grupos[(f["cuadro"], medida)].append((f["codigo"], apertura, detalle))
    salida, errores = {}, [f"{c}: tiene filas y falta `fila` (su dimensión) en el registro" for c in sorted(sin_fila)]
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
        for codigo, apertura, detalle in ind:
            e = {"familia": familia, "apertura": apertura}
            if not totales:
                e["sin_total"] = True
            if detalle:
                e["detalle"] = True
            salida[codigo] = e
    return salida, errores
