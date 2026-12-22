"""Parser del Anuario Estadístico de Educación del MEC (F4.3a, #179).

Lee los cuadros tal como se publican, sin red, guiado por el registro `fuentes/mec_anuario_educacion.yml`:

- `estructura(celdas, combinadas, hoja)`: código, título, año del título, rutas de encabezado por columna (las
  filas combinadas aplanadas, p. ej. «FORMA DE ADMINISTRACIÓN/PÚBLICA/SEXO/V»), filas y pie. Es el mismo algoritmo
  con el que `scripts/inventario_mec.py` escribe el registro: las rutas del parser y las del registro coinciden por
  construcción, y un test lo comprueba sobre los fixtures.
- `parsear_cuadro(xlsx, codigo, anio, mapeo, tipo)`: los valores de un cuadro, con el mapeo por columna del registro
  (`[{col, ruta, id, omitir?, anio?}]`). Falla (`ErrorAnuario`) ante una fila desconocida en un cuadro tipo A, una
  columna con datos que el mapeo no tiene, una columna mapeada cuya ruta no está en el archivo o un año de título
  distinto del del archivo (AC-E8–E10).
- `parsear_serie_matricula(xlsx)`: la hoja «MATRÍCULA DEL SISTEMA 2002-<año>» en `pais/UY` × año (AC-E14).

Valores (AC-E11): conteos enteros como se publican (también los guardados como texto, II-2.3.2). «-», «…», «s/d»,
«n/c» y las celdas vacías no son datos: no generan fila y se cuentan. Pie (AC-E12): las filas «Fuente:» y «Nota:»
quedan en el resultado, ligadas al código del cuadro, y nunca se leen como datos.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

import pandas as pd
from territorios_2023 import NOMBRES_DEPTO, tid

from comun.periodos import anio as periodo_anio
from comun.xlsx import leer_hoja, nombres_de_hojas, sangrias

PAIS = tid("pais", "UY")
INTERIOR = tid("region", "interior")
FILAS_PAIS = {"total", "total del pais", "total pais"}  # «TOTAL DEL PAÍS» en 30 cuadros-año (F4.1); «TOTAL PAÍS» en II-7.1.x (#241)
SERIE = "MATRÍCULA DEL SISTEMA"
NO_DATO = re.compile(r"^\s*(-+|…|\.\.\.|\.|s/d|n/c|s/i|na\.)?\s*\**\s*$", re.I)  # «n/c *»: con llamada de nota; «na.»: no aplica (II-7.2.4, #268)


class ErrorAnuario(ValueError):
    """El cuadro no coincide con su mapeo o con lo que se espera: la corrida falla en vez de cargar datos dudosos."""


def plegar(t) -> str:
    t = "".join(c for c in unicodedata.normalize("NFKD", str(t)) if not unicodedata.combining(c))
    return " ".join(t.lower().split())


def slug(t) -> str:
    return re.sub(r"[^a-z0-9]+", "_", plegar(t)).strip("_")


def letra(columna: int) -> str:
    s = ""
    while columna:
        columna, r = divmod(columna - 1, 26)
        s = chr(65 + r) + s
    return s


def numero(v):
    """Valor numérico de una celda; los números guardados como texto («7466», II-2.3.2) también cuentan. Un float
    entero (así guarda el xlsx los conteos), o a menos de 1e-6 de serlo, queda como int."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float):
        # F4.9d1 (#458): los .xlsm de 2017–2019 guardan conteos calculados con ruido de punto flotante
        # (1993.0000000000002): a menos de 1e-6 de un entero, es ese entero
        if v.is_integer() or (math.isfinite(v) and abs(v - round(v)) <= 1e-6):
            return int(round(v))
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, str) and re.fullmatch(r"\s*\d+(\.\d+)?\s*", v):
        return float(v) if "." in v else int(v)
    # #255: un conteo como texto con separador de miles y llamada de nota («229.839*», II-7.2.1 de 2024). Solo con la
    # llamada: sin ella, «7.466» podría ser un decimal. Antes una celda así frenaba la carga, así que no cambia nada cargado.
    if isinstance(v, str) and (m := re.fullmatch(r"\s*(\d{1,3}(?:\.\d{3})+)\s*\*+\s*", v)):
        return int(m.group(1).replace(".", ""))
    return None


def _valor(v):
    """Celda como la ve el algoritmo de encabezados: textos tal cual, números enteros como int."""
    return numero(v) if isinstance(v, float) else v


DEPARTAMENTOS = {plegar(n): tid("departamento", c) for c, n in NOMBRES_DEPTO.items()}


def territorio_de_fila(rotulo: str) -> str | None:
    """Rótulo de fila de un cuadro tipo A → territorio (AC-E8); None si no es un territorio conocido. Una llamada
    de nota al final («Colonia*», «Salto (1)», II-3.1.1 2020) no es parte del nombre; un número suelto sí
    (así «Total 2023» no pasa por el país)."""
    p = re.sub(r"\s*(\*+|\(\d+\))$", "", plegar(rotulo))
    if p in FILAS_PAIS:
        return PAIS
    if p == "resto del pais":
        return INTERIOR
    return DEPARTAMENTOS.get(p)


def _sin_llamada(rotulo: str) -> str:
    """Rótulo comparable: sin tildes ni mayúsculas y sin llamada de nota al final («UdelaR *», «Universidad de la
    Empresa**», #241)."""
    return re.sub(r"\s*(\*+|\(\d+\))$", "", plegar(rotulo))


def departamento_al_comienzo(rotulo: str) -> str | None:
    """#173 (mantenedor): un rótulo «departamento ciudad» («Cerro Largo Melo», «Artigas Artigas», II-6.2.1) → el
    departamento por el comienzo del rótulo (el nombre más largo que calza palabra por palabra); None si no empieza
    con un departamento."""
    palabras = plegar(rotulo).split()
    for n in range(len(palabras) - 1, 0, -1):
        if (t := DEPARTAMENTOS.get(" ".join(palabras[:n]))):
            return t
    return None


# ---------------------------------------------------------------- estructura de un cuadro

def es_titulo(v: str, titulo: str) -> bool:
    t = " ".join(v.split())
    return t == " ".join(titulo.split()) or bool(re.search(r"\(Todo el pa[ií]s", t)) or len(t) > 120


def completar_grupos(combinadas, hdr: dict, desde: int, hasta: int, max_col: int) -> list[str]:
    """Celdas vacías de encabezado bajo un grupo combinado más angosto que sus columnas. Dos casos, según el rótulo
    propio de la columna (el primero que tiene más abajo):
    - un total («TOTAL») abre el grupo de su **derecha**: en II-2.2.13, E8 «TOTAL» es el total de NO PROMOVIDOS
      (F7:G7); en II-4.2.2, H10 «TOTAL» es el de BACHILLERATO FIGARI (I8:J8);
    - otro rótulo cierra el grupo de su **izquierda**: en II-1.1.1 de 2020, «PÚBLICA» está en C7:F7 pero G8
      («Jardines de Tiempo Completo») también es pública (D+E+F+G = «Total Público»).
    Solo grupos de más de una columna que no sean ellos mismos un total, sin encadenar, y con el mismo padre en la
    fila de arriba. Hay casos que esta regla etiqueta mal: se mapean a mano en el registro (D5, F4.3b). Devuelve las
    celdas completadas."""
    por_fin = {(f1, c2): (f1, c1) for f1, c1, f2, c2 in combinadas if c2 > c1}
    por_inicio = {(f1, c1): (f1, c1) for f1, c1, f2, c2 in combinadas if c2 > c1}
    originales = dict(hdr)
    hechas = []
    for r in range(desde, hasta + 1):
        for c in range(2, max_col + 1):
            if originales.get((r, c)) is not None:
                continue
            propio = next((originales[(x, c)] for x in range(r + 1, hasta + 1) if originales.get((x, c)) is not None), None)
            if propio is None:
                continue
            vecino = c + 1 if plegar(propio).startswith("total") else c - 1
            m = (por_inicio if vecino > c else por_fin).get((r, vecino))
            if m is None or plegar(originales.get(m, "total")).startswith("total"):
                continue
            if r > desde and originales.get((r - 1, c)) != originales.get((r - 1, vecino)):
                continue
            hdr[(r, c)] = originales[m]
            lado = "derecha" if vecino > c else "izquierda"
            hechas.append(f"{letra(c)}{r} ← «{' '.join(str(hdr[(r, c)]).split())}» ({lado})")
    return hechas


@dataclass
class Estructura:
    codigo: str
    hoja: str
    titulo: str
    anio_titulo: int | None
    encabezado_sup: str
    sin_datos: bool = False
    rutas: dict[int, str] = field(default_factory=dict)  # columna → ruta
    filas: list[tuple[int, str]] = field(default_factory=list)  # (fila, rótulo) de los datos
    pie: list[str] = field(default_factory=list)
    heredadas: list[str] = field(default_factory=list)
    fuera: int = 0  # F4.8a1 (#224): filas con números después del pie («Fuente:»), fuera del cuadro: no son datos
    sangradas: set[int] = field(default_factory=set)  # #173: filas cuyo rótulo empieza con espacios (establecimientos)


def estructura(celdas: dict[tuple[int, int], object], combinadas, hoja: str) -> Estructura | None:
    """Estructura de un cuadro a partir de sus celdas ({(fila, col): valor}, sin vacías) y celdas combinadas."""
    if not celdas:
        return None
    cod = fila_cod = None
    for (r, c), v in sorted(celdas.items()):
        if isinstance(v, str) and (m := re.search(r"Cuadro\s*(?:N[ºo°]\s*)?(II-\s*[\d.]+)", v)):
            cod, fila_cod = re.sub(r"\s+", "", m.group(1)).strip("."), r
            break
    nombre = hoja.strip()
    if not cod:  # sin «Cuadro …» en la hoja (II-8.4.1, II-8.4.3): el código es el nombre de la hoja
        cod, fila_cod = nombre, min(r for r, _ in celdas)
    elif cod != nombre:
        cod = nombre
    textos = [v for (r, c), v in sorted(celdas.items()) if r > fila_cod and isinstance(v, str)
              and not re.match(r"\s*(Notas?\b|Fuente)", v)]  # #255: «Notariado» es una carrera
    # título: el que dice el año («…, 2024)»); si ninguno lo dice (II-2.3.2), el primer texto largo
    titulo = next((v for v in textos if re.search(r"\(.*\d{4}\)", v)), None) or next((v for v in textos if len(v) > 40), "")
    fila_tit = next((r for (r, c), v in sorted(celdas.items()) if v == titulo), fila_cod)
    anios_tit = re.findall(r"(\d{4})\)", titulo)
    sup = " ".join(str(v) for (r, c), v in sorted(celdas.items()) if r < fila_cod and isinstance(v, str))
    e = Estructura(cod, hoja, " ".join(titulo.split()), int(anios_tit[-1]) if anios_tit else None, sup)
    filas = sorted({r for r, _ in celdas})
    desde = next((r for r in filas if r > fila_tit and isinstance(celdas.get((r, 1)), str)
                  and any(numero(celdas.get((r, c))) is not None for c in range(2, 60))), None)
    if desde is None:
        e.sin_datos = True
        e.pie = [" ".join(str(v).split()) for (r, c), v in sorted(celdas.items()) if isinstance(v, str) and re.match(r"\s*Notas?\b", v)]
        return e
    hdr = {}
    for f1, c1, f2, c2 in combinadas:
        v = celdas.get((f1, c1))
        if v is not None:
            for r in range(max(f1, fila_tit + 1), min(f2, desde - 1) + 1):
                for c in range(c1, c2 + 1):
                    hdr[(r, c)] = v
    for (r, c), v in celdas.items():
        if fila_tit < r < desde:
            hdr.setdefault((r, c), v)
    num_cols = [c for (r, c), v in celdas.items() if r >= desde and numero(v) is not None]
    max_col = max(num_cols) if num_cols else 1
    e.heredadas = completar_grupos(combinadas, hdr, fila_tit + 1, desde - 1, max_col)
    for c in range(2, max_col + 1):
        partes = []
        for r in range(fila_tit + 1, desde):
            v = hdr.get((r, c))
            n = numero(v)
            if v is None or (n is not None and n > 30) or (isinstance(v, str) and es_titulo(v, titulo)):
                continue  # conteos que se cuelan (II-3.2.8: 146, 190) y el título (II-2.2.16) no son rutas;
                # números chicos sí lo son: edades y grados (II-1.2.2: AÑOS/3, 4, 5, 6)
            if not partes or partes[-1] != " ".join(str(v).split()):
                partes.append(" ".join(str(v).split()))
        e.rutas[c] = "/".join(partes) or f"columna {c}"
    despues_de_fuente = False
    for r in [x for x in filas if x >= desde]:
        a = celdas.get((r, 1))
        if isinstance(a, str) and re.match(r"\s*(Fuente|Notas?\b|\(\d|\*)", a):  # #255: no «Notariado»
            e.pie.append(" ".join(a.split()))
            despues_de_fuente = despues_de_fuente or bool(re.match(r"\s*Fuente", a))
            continue
        if a is None and not any((r, c) in celdas for c in range(2, max_col + 1)):
            continue
        # Después del pie («Fuente:»), ninguna fila es un dato: una con números está fuera del cuadro (II-2.2.6 de 2020
        # trae restos más abajo) y una de texto sigue la nota.
        if despues_de_fuente:
            if any(numero(celdas.get((r, c))) is not None for c in range(1, max_col + 1)):
                e.fuera += 1
            else:  # texto en cualquier columna (II-2.2.8 de 2020 sigue la nota en la columna B): parte del pie
                e.pie.append(" ".join(" ".join(str(celdas[(r, c)]).split()) for c in range(1, max_col + 1) if (r, c) in celdas))
            continue
        e.filas.append((r, " ".join(str(a).split()) if a is not None else ""))
        if isinstance(a, str) and a[:1].isspace():
            e.sangradas.add(r)
    return e


def celdas_de(xlsx: bytes, hoja: str, sin_rotulo: dict | None = None):
    """Celdas de la hoja. `sin_rotulo` (#327, registro `filas_sin_rotulo`): {fila: rótulo} para una fila de datos que el
    archivo publica sin rótulo (II-8.4.4 2024: el total); sin él, la fila se leería como parte del encabezado."""
    filas, combinadas = leer_hoja(xlsx, hoja)
    celdas = {(r, c): _valor(v) for r, cols in filas.items() for c, v in cols.items()}
    for r, rotulo in (sin_rotulo or {}).items():
        if celdas.get((int(r), 1)) is not None:
            raise ErrorAnuario(f"{hoja.strip()}: la fila {r} de `filas_sin_rotulo` ya tiene rótulo")
        if not any(numero(v) is not None for (f, _), v in celdas.items() if f == int(r)):
            raise ErrorAnuario(f"{hoja.strip()}: la fila {r} de `filas_sin_rotulo` no tiene datos")
        celdas[(int(r), 1)] = rotulo
    return celdas, combinadas


def hoja_del_cuadro(xlsx: bytes, codigo: str) -> str:
    for h in nombres_de_hojas(xlsx):
        if h.strip() == codigo:
            return h
    raise ErrorAnuario(f"El archivo no tiene la hoja del cuadro {codigo}")


# ---------------------------------------------------------------- valores de un cuadro

@dataclass
class Cuadro:
    codigo: str
    anio: int
    titulo: str
    datos: pd.DataFrame
    pie: list[str]
    sin_dato: int  # celdas mapeadas que no son datos («-», «…», «s/d», vacías): AC-E11
    avisos: list[str]
    sin_dato_claves: list = field(default_factory=list)  # (indicador, territorio, período) publicados sin dato
    categorias: dict = field(default_factory=dict)  # #213: indicador con «__» → rótulo de la fila tal como lo escribe el archivo


COLUMNAS = ["indicador", "territorio_id", "periodo", "periodo_inicio", "periodo_fin", "tipo_periodo", "valor",
            "codigo_cuadro", "celda"]


def parsear_cuadro(xlsx: bytes, codigo: str, anio: int, mapeo: list[dict], tipo: str,
                   segundas: list[str] | tuple = (), secciones: dict | None = None,
                   solo_filas: list[str] | tuple = (), establecimientos: dict | None = None,
                   rotulos: dict | None = None, grupos: list[str] | tuple = (), solo_enteros: bool = False,
                   sin_rotulo: dict | None = None) -> Cuadro:
    """Valores del cuadro `codigo` del anuario `anio`, con el mapeo por columna del registro.

    Tipo A: cada fila es un territorio (AC-E8). Tipo B y C: cada fila es una categoría que pasa a ser parte del
    indicador (`<id>__<categoría>`) y el valor va a `pais/UY` (D1), salvo bajo una fila «TOTAL MONTEVIDEO» o «TOTAL
    RESTO DEL PAÍS», que las lleva a ese territorio (la fila del total es la categoría `total`). Una entrada del mapeo con `anio` (D4: el pie
    declara que esa columna es de otro año) se guarda con ese período.

    `establecimientos` (#173, mantenedor): en un cuadro A, las filas de establecimiento entre los territorios no se
    cargan, por nombre: las de `sangradas` si el rótulo está sangrado, y las de `nombres` en cualquier caso.
    `categorias` (#241): filas que son una categoría del territorio de arriba (PÚBLICO/PRIVADO → `__publico`). Con `ciudad_en_rotulo`, una fila
    «departamento ciudad» va al departamento. Cualquier otra fila desconocida sigue frenando (AC-E8)."""
    celdas, combinadas = celdas_de(xlsx, hoja_del_cuadro(xlsx, codigo), sin_rotulo)
    e = estructura(celdas, combinadas, codigo)
    if e is None or e.sin_datos:
        raise ErrorAnuario(f"{codigo} {anio}: el cuadro no tiene datos")
    avisos = []
    if e.anio_titulo is None:
        avisos.append(f"{codigo} {anio}: el título no dice el año; se usa el del archivo")
    elif e.anio_titulo != anio:
        raise ErrorAnuario(f"{codigo} {anio}: el título dice {e.anio_titulo} (AC-E10)")
    por_col = {m["col"]: m for m in mapeo}
    for c, ruta in e.rutas.items():
        hay_datos = any(numero(celdas.get((r, c))) is not None for r, _ in e.filas)
        m = por_col.get(letra(c))
        if m is None:
            if hay_datos:
                raise ErrorAnuario(f"{codigo} {anio}: la columna {letra(c)} «{ruta}» no está en el mapeo (AC-E9)")
            continue
        if m["ruta"] != ruta:
            raise ErrorAnuario(f"{codigo} {anio}: el mapeo dice «{m['ruta']}» en {letra(c)} y el archivo «{ruta}» (AC-E9)")
    columnas = {_col(m["col"]) for m in mapeo}
    if faltan := sorted(columnas - set(e.rutas)):
        raise ErrorAnuario(f"{codigo} {anio}: columnas mapeadas que el archivo no tiene: {[letra(c) for c in faltan]} (AC-E9)")
    filas, sin_dato, pie, ignoradas, claves_sd, categorias = [], 0, list(e.pie), 0, [], {}
    rotulo_de_sufijo: dict[str, str] = {}  # #224: dos filas con otro rótulo y el mismo nombre normalizado
    avisos_casi_iguales: list[str] = []
    cols_mapeadas = [_col(m["col"]) for m in mapeo]
    grupo, territorio_grupo = "", PAIS
    # #172 (mantenedor): un cuadro A con secciones por institución (II-5.1.1). Las filas de `reinicia` son totales de
    # territorio; una fila que no es un territorio abre una sección y no se carga. En una sección de `secciones`, los
    # departamentos van como esa categoría (`__dgetp`, otro id: AC-E13); en cualquier otra, no se cargan.
    seccion, sufijo_seccion, salteadas = None, "", 0
    reinicia = {plegar(x) for x in (secciones or {}).get("reinicia", [])}
    est = establecimientos if tipo == "A" else None
    nombres_est = {_sin_llamada(x) for x in (est or {}).get("nombres", [])}
    sangradas_est = {_sin_llamada(x) for x in (est or {}).get("sangradas", [])}
    exactas_est = {x.strip() for x in (est or {}).get("exactas", [])}  # #299: tal cual («Montevideo» ≠ «MONTEVIDEO»)
    # #241 (mantenedor): filas de categoría del territorio de arriba (PÚBLICO/PRIVADO bajo TOTAL PAÍS, MONTEVIDEO y RESTO
    # DEL PAÍS, II-7.1.x); bajo una fila salteada (una carrera compartida, «MONTEVIDEO Y RESTO DEL PAÍS») no se cargan
    categorias_est = {_sin_llamada(x) for x in (est or {}).get("categorias", [])}
    # filas salteadas que traen su propio PÚBLICO/PRIVADO (que tampoco se carga); bajo cualquier otra cosa, frena
    con_categorias = {_sin_llamada(x) for x in (est or {}).get("con_categorias", [])}
    territorio_arriba = None  # país, Montevideo o Interior; "saltear" bajo una fila de `con_categorias`
    # #255: rótulos que el registro declara iguales a otro («TOTAL UDELAR» 2020–2023 = «UdelaR» 2024): la fila se lee
    # con el rótulo canónico, así su categoría conserva el id entre años (AC-E13) y un «TOTAL …» que no es el total
    # del cuadro no abre un grupo. Se comparan sin tildes, mayúsculas ni llamadas «*».
    canon = {_sin_llamada(k): v for k, v in (rotulos or {}).items()}
    nombres_grupo = {_sin_llamada(g) for g in grupos}
    if nombres_grupo and tipo != "A" and e.filas:
        # #268: la fila de la primera institución está justo encima de la primera fila con datos (UDELAR en II-7.2.4)
        arriba = celdas.get((e.filas[0][0] - 1, 1)) or celdas.get((e.filas[0][0] - 2, 1))
        if isinstance(arriba, str) and _sin_llamada(arriba) in nombres_grupo:
            grupo, territorio_grupo = re.sub(r"\s*\*+$", "", arriba.strip()), PAIS
    for r, rotulo in e.filas:
        rotulo = canon.get(_sin_llamada(rotulo), rotulo)
        # #173 (revisión): por nombre; la sangría solo distingue un establecimiento que se llama como su departamento.
        # Una fila sangrada que no está en la lista sigue su camino y, si no es un territorio, frena (AC-E8).
        if est and ((r in e.sangradas and _sin_llamada(rotulo) in sangradas_est) or _sin_llamada(rotulo) in nombres_est
                    or (rotulo.strip() in exactas_est
                        # #299 (revisión): una fila sin rótulo se saltea solo si no trae más que ceros
                        and (rotulo.strip() or all(celdas.get((r, c)) in (None, 0) for c in cols_mapeadas)))):
            salteadas += 1  # #173: un establecimiento (II-6.2.1: «Canelones» sangrado bajo el departamento Canelones)
            if _sin_llamada(rotulo) in con_categorias:
                territorio_arriba = "saltear"
            elif territorio_arriba != "saltear":
                territorio_arriba = None
            continue
        vacia = all(celdas.get((r, c)) is None for c in cols_mapeadas)
        # #268: en un cuadro C, una fila sin valores con el nombre de una institución de `grupos` abre su grupo: las filas
        # que siguen («Ingresados Grado», «Matrícula Grado»…) se repiten bajo cada institución y van como «inst/medida»
        if nombres_grupo and tipo != "A" and vacia and _sin_llamada(rotulo) in nombres_grupo:
            grupo, territorio_grupo = re.sub(r"\s*\*+$", "", rotulo.strip()), PAIS
            continue
        territorio = territorio_de_fila(rotulo) if tipo == "A" else None
        sufijo_cat = ""
        if est and territorio is None and _sin_llamada(rotulo) in categorias_est:
            if territorio_arriba == "saltear":
                salteadas += 1
                continue
            if territorio_arriba is None:  # bajo un departamento o una institución: no se sabe de qué es (AC-E8)
                raise ErrorAnuario(f"{codigo} {anio}: «{rotulo}» no está bajo el país, Montevideo ni el Interior (AC-E8)")
            territorio, sufijo_cat = territorio_arriba, f"__{slug(_sin_llamada(rotulo))}"
        elif territorio is not None:
            territorio_arriba = territorio if territorio in (PAIS, tid("departamento", "01"), INTERIOR) else None
        if territorio is None and est and est.get("ciudad_en_rotulo"):
            territorio = departamento_al_comienzo(rotulo)
        if secciones and tipo == "A" and not (vacia and territorio is None):
            if plegar(rotulo) in reinicia:
                seccion, sufijo_seccion = None, ""
            elif territorio is None:
                seccion = plegar(rotulo)
                cat = (secciones.get("secciones") or {}).get(seccion)
                sufijo_seccion = f"__{cat}" if cat else ""
                salteadas += 1
                continue
            elif seccion is not None and not sufijo_seccion:
                salteadas += 1  # un departamento de otra institución (II-5.1.1: el Gastronómico en Maldonado)
                continue
        if vacia and territorio is None:
            # fila sin nada en las columnas mapeadas y que no es un territorio: continuación de una nota («2- Dentro
            # de …», «Los datos refieren …») o restos fuera del cuadro (II-2.3.1: números sueltos en la columna A)
            # #298: un rótulo todo en mayúsculas es el título de un grupo de filas («PERIODISMO Y COMUNICACIÓN» en
            # II-8.1.4), no una nota
            if len(rotulo) >= 20 and numero(rotulo) is None and rotulo != rotulo.upper():
                pie.append(rotulo)
            else:
                ignoradas += 1
            continue
        # una fila con algo en las columnas mapeadas (aunque sea «s/d») es una fila de datos: se valida entera
        es_total = tipo != "A" and (plegar(rotulo) in FILAS_PAIS or plegar(rotulo).startswith("total "))
        # #172 (mantenedor): en los cuadros por institución, solo el TOTAL y las filas de institución (`solo_filas`,
        # por el comienzo del rótulo); las carreras, años y niveles de formación que cuelgan de ellas no se cargan
        # #256: un rótulo que termina en «$» se compara entero («UCU$» no alcanza a «UCU BUSSINESS SCHOOL», que es de la UCU)
        if solo_filas and tipo != "A" and not es_total and not any(
            plegar(rotulo) == plegar(x[:-1]) if x.endswith("$") else plegar(rotulo).startswith(plegar(x)) for x in solo_filas
        ):
            salteadas += 1
            continue
        if es_total:
            # B/C: una fila «TOTAL …» abre un grupo. Si nombra un territorio, las filas del grupo van a ese territorio
            # (mantenedor, #180): «TOTAL DEL PAÍS» → país, «TOTAL MONTEVIDEO» → departamento/01, «TOTAL RESTO DEL
            # PAÍS» → region/interior (= TOTAL − MONTEVIDEO). Si no, el grupo pasa a ser parte de la categoría.
            nombrado = PAIS if plegar(rotulo) in FILAS_PAIS else territorio_de_fila(rotulo.split(None, 1)[1])
            grupo, territorio_grupo = ("", nombrado) if nombrado else (rotulo, PAIS)
        if tipo == "A":
            if territorio is None:
                raise ErrorAnuario(f"{codigo} {anio}: fila desconocida «{rotulo}» (AC-E8)")
            sufijo = sufijo_cat or (sufijo_seccion if secciones else "")
            if sufijo_cat:
                for m in mapeo:
                    categorias[m["id"] + sufijo] = rotulo
            elif sufijo:
                for m in mapeo:
                    categorias[m["id"] + sufijo] = sufijo[2:].upper()
        else:
            categoria = "total" if es_total and not grupo else (rotulo if not grupo or rotulo == grupo else f"{grupo}/{rotulo}")
            territorio, sufijo = territorio_grupo, f"__{slug(categoria) or 'sin_rotulo'}"
            # #224 (mantenedor): II-1.3.5 de 2024 publica «…por el mec» y «…por el MEC» con valores distintos. Son dos
            # categorías: la segunda lleva __2 (y así), con su rótulo; nunca se suman. Dos filas idénticas siguen
            # siendo un error (valores repetidos).
            base, k = sufijo, 1
            if categoria in segundas:  # el registro dice cuál de las dos lleva __2 (no el orden de las filas)
                sufijo, k = f"{base}__2", 2
            while sufijo in rotulo_de_sufijo and rotulo_de_sufijo[sufijo] != categoria:
                k += 1
                sufijo = f"{base}__{k}"
            if k > 1:
                avisos_casi_iguales.append(f"«{categoria}» (fila {r}) se carga como {sufijo}: el archivo publica otra fila "
                                           f"casi igual" + (f", «{rotulo_de_sufijo[base]}»" if base in rotulo_de_sufijo else ""))
            rotulo_de_sufijo.setdefault(sufijo, categoria)
            for m in mapeo:
                categorias[m["id"] + sufijo] = categoria
        for m in mapeo:
            if m.get("omitir"):
                continue  # repite otra columna que ya se carga (D7)
            c = _col(m["col"])
            v = numero(celdas.get((r, c)))
            if solo_enteros and isinstance(v, float) and abs(v - round(v)) < 1e-6:
                v = int(round(v))  # #268 (revisión): error de coma flotante de una fórmula (40892.00000000001 = 40.892)
            if solo_enteros and isinstance(v, float):  # numero() ya deja como int un float entero
                # #268 (mantenedor): un conteo con decimales es un reparto estimado (la UdelaR en II-7.2.4), no un dato
                avisos.append(f"{codigo} {anio}: {letra(c)}{r} = {v!r} no es un entero: no se carga")
                sin_dato += 1
                claves_sd.append((m["id"] + sufijo, territorio, str(m.get("anio", anio))))
                continue
            if v is None:
                bruto = celdas.get((r, c))
                if bruto is not None and not (isinstance(bruto, str) and NO_DATO.match(bruto)):
                    raise ErrorAnuario(f"{codigo} {anio}: valor no numérico {bruto!r} en {letra(c)}{r}")
                sin_dato += 1
                claves_sd.append((m["id"] + sufijo, territorio, str(m.get("anio", anio))))
                continue
            per = periodo_anio(int(m.get("anio", anio))).columnas()
            filas.append({"indicador": m["id"] + sufijo, "territorio_id": territorio, **per, "valor": v,
                          "codigo_cuadro": codigo, "celda": f"{letra(c)}{r}"})
    datos = pd.DataFrame(filas, columns=COLUMNAS)
    if tipo == "A" and len(datos):
        # II-2.2.18 de 2023: todos los territorios «s/d» y el TOTAL en 0. El 0 es una fórmula que suma celdas sin
        # dato, no un cero publicado: se cuenta como falta de dato y no se carga.
        por_ind = datos.groupby("indicador").territorio_id.agg(set)
        falsos = [i for i, t in por_ind.items() if t == {PAIS} and (datos.loc[datos.indicador == i, "valor"] == 0).all()]
        if falsos:
            sin_dato += len(falsos)
            claves_sd += [(i, PAIS, str(anio)) for i in falsos]
            avisos.append(f"{codigo} {anio}: total en 0 sin ningún territorio con dato, no se carga: {falsos[:3]}")
            datos = datos[~datos.indicador.isin(falsos)].reset_index(drop=True)
    repetidas = datos.duplicated(["indicador", "territorio_id", "periodo"], keep=False)
    if repetidas.any():
        raise ErrorAnuario(f"{codigo} {anio}: valores repetidos para un mismo indicador y territorio: "
                           f"{datos.loc[repetidas, 'celda'].tolist()[:6]}")
    if ignoradas:
        avisos.append(f"{codigo} {anio}: {ignoradas} filas sin datos ignoradas")
    if salteadas:
        avisos.append(f"{codigo} {anio}: {salteadas} filas de institución, carrera o establecimiento no se cargan (regla del registro)")
    avisos += [f"{codigo} {anio}: {a}" for a in avisos_casi_iguales]
    # #229: una «segunda» del registro que no aparece en el archivo (una errata, o el archivo cambió) frena la carga:
    # sin ella, el orden de las filas volvería a decidir qué categoría conserva el id de la serie (AC-E13)
    faltan = [s for s in segundas if s not in rotulo_de_sufijo.values()]
    if faltan:
        raise ErrorAnuario(f"{codigo} {anio}: categorias_segundas sin fila en el archivo: {faltan}")
    if e.fuera:
        avisos.append(f"{codigo} {anio}: {e.fuera} filas con números después del pie («Fuente:»), fuera del cuadro, ignoradas")
    return Cuadro(codigo, anio, e.titulo, datos, pie, sin_dato, avisos, claves_sd, categorias)


def _col(letras: str) -> int:
    n = 0
    for ch in letras:
        n = n * 26 + ord(ch) - 64
    return n


# ---------------------------------------------------------------- serie nacional

NIVEL_ADMIN = {"publica", "privada"}


def _rotulo_serie(t: str) -> str:
    """Sin espacios de más ni la llamada de nota final («Común pública 2», «Privada3», «(CIEP) 10»)."""
    return re.sub(r"(?<=[^\d\s])\s*\d{1,2}$", "", " ".join(str(t).split()))


def parsear_serie_matricula(xlsx: bytes) -> pd.DataFrame:
    """La hoja «MATRÍCULA DEL SISTEMA 2002-<año>» en `pais/UY` × año (AC-E14): una fila por año, nivel y forma de
    administración. El rótulo puede estar en la columna 1, 2 o 3 (columna = nivel); «Pública» y «Privada» desglosan
    la fila anterior. Un rótulo con sangría de celda (en la columna 1: DGETP, CFE, CIEP…) abre la última fila sin
    sangría (#394). El indicador es `edu_serie_<ruta>` (p. ej. `edu_serie_total_educacion_primaria_primaria_comun`)."""
    hoja = next((h for h in nombres_de_hojas(xlsx) if h.strip().startswith(SERIE)), None)
    if hoja is None:
        raise ErrorAnuario("El archivo no tiene la hoja de la serie nacional")
    filas, _ = leer_hoja(xlsx, hoja)
    sangria = sangrias(xlsx, hoja)
    fila_anios = next((r for r in sorted(filas) if sum(1 for v in filas[r].values()
                       if isinstance(v, float) and 2000 <= v <= 2100 and v.is_integer()) >= 5), None)
    if fila_anios is None:
        raise ErrorAnuario("La serie nacional no tiene la fila de años")
    anios = {c: int(v) for c, v in filas[fila_anios].items() if isinstance(v, float) and 2000 <= v <= 2100}
    ruta: dict[int, str] = {}
    ultima = padre = None
    salida = []
    sin_dato = 0
    for r in sorted(x for x in filas if x > fila_anios):
        rot = next(((c, v) for c, v in sorted(filas[r].items()) if c <= 3 and isinstance(v, str) and v.strip()), None)
        valores = {c: numero(v) for c, v in filas[r].items() if c in anios}
        if rot is None or not any(v is not None for v in valores.values()):
            continue
        nivel, texto = rot[0], _rotulo_serie(rot[1])
        if sangria.get((r, nivel)) and padre is not None:
            camino = f"{padre}/{texto}"  # #394: abre la última fila sin sangría
        elif plegar(texto) in NIVEL_ADMIN and ultima is not None:
            camino = padre = f"{ultima}/{texto}"
        else:
            ruta = {k: v for k, v in ruta.items() if k < nivel}
            ruta[nivel] = texto
            camino = ultima = padre = "/".join(ruta[k] for k in sorted(ruta))
        for c, v in valores.items():
            if v is None:
                bruto = filas[r].get(c)
                if bruto is not None and not (isinstance(bruto, str) and NO_DATO.match(bruto)):
                    raise ErrorAnuario(f"Serie nacional: valor no numérico {bruto!r} en {letra(c)}{r}")
                sin_dato += 1
            else:
                salida.append({"indicador": f"edu_serie_{slug(camino)}", "territorio_id": PAIS, **periodo_anio(anios[c]).columnas(),
                               "valor": v, "codigo_cuadro": SERIE, "celda": f"{letra(c)}{r}", "ruta": camino})
    datos = pd.DataFrame(salida)
    if datos.duplicated(["indicador", "periodo"]).any():
        raise ErrorAnuario("La serie nacional repite un indicador y año")
    datos.attrs["sin_dato"] = sin_dato  # «S/D», «n/c» (AC-E11)
    return datos


# F4.8d3b (#269): II-7.2.8, la matrícula universitaria por institución y año lectivo (2000–<año>). Cada anuario vuelve
# a publicar la serie entera: se carga solo del más reciente, como la serie nacional (mantenedor en #243).
SERIE_INSTITUCIONES = "II-7.2.8"
NO_DATO_SERIE = re.compile(r"^\s*n\.?c\.?\s*$", re.I)  # «nc.» (Escuela de Guerra Naval), además de NO_DATO


def parsear_serie_instituciones(xlsx: bytes, anio: int) -> pd.DataFrame:
    """II-7.2.8 en `pais/UY` × año lectivo: una fila por institución (o total) y año. El indicador es
    `edu_ii_7_2_8_matricula__<institución>`; la columna `ruta` lleva el rótulo y `pie`, en `attrs`, las notas. El título
    dice «(Todo el país, 2000 – <año>)»: el último año tiene que ser el del archivo (AC-E10)."""
    hoja = hoja_del_cuadro(xlsx, SERIE_INSTITUCIONES)
    filas, _ = leer_hoja(xlsx, hoja)
    textos = [v for r in sorted(filas) for v in filas[r].values() if isinstance(v, str)]
    titulo = next((t for t in textos if "EVOLUCI" in t.upper()), "")
    m = re.search(r"(\d{4})\s*\)", titulo)
    if not m or int(m.group(1)) != anio:
        raise ErrorAnuario(f"{SERIE_INSTITUCIONES} {anio}: el título no termina en el año del archivo (AC-E10)")
    fila_anios = next((r for r in sorted(filas) if sum(1 for v in filas[r].values()
                       if numero(v) is not None and 2000 <= numero(v) <= 2100) >= 5), None)
    if fila_anios is None:
        raise ErrorAnuario(f"{SERIE_INSTITUCIONES} {anio}: no tiene la fila de años")
    anios = {c: int(numero(v)) for c, v in filas[fila_anios].items() if numero(v) is not None and 2000 <= numero(v) <= 2100}
    salida, pie, sin_dato, no_corresponde = [], [], 0, set()
    for r in sorted(x for x in filas if x > fila_anios):
        rot = filas[r].get(1)
        if not isinstance(rot, str) or not rot.strip():
            continue
        if re.match(r"\s*(Fuentes?|Notas?\b|UdelaR:|\*)", rot):
            pie.append(" ".join(rot.split()))
            continue
        rotulo = re.sub(r"\s*\*+$", "", " ".join(rot.split()))
        for c, a in anios.items():
            bruto = filas[r].get(c)
            v = numero(bruto)
            if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
                no_corresponde.add((slug(rotulo), str(a)))  # celda vacía: la institución no publica ese año (no «s/d»)
                continue
            if v is None:
                if not (isinstance(bruto, str) and (NO_DATO.match(bruto) or NO_DATO_SERIE.match(bruto))):
                    raise ErrorAnuario(f"{SERIE_INSTITUCIONES} {anio}: valor no numérico {bruto!r} en {letra(c)}{r}")
                sin_dato += bruto is not None
                if isinstance(bruto, str) and re.match(r"^\s*(n\.?/?c\.?|na\.)\s*\**\s*$", bruto, re.I):
                    no_corresponde.add((slug(rotulo), str(a)))  # «no corresponde»: cuenta 0 en AC-E19 (no «s/d»)
                continue
            salida.append({"indicador": f"edu_ii_7_2_8_matricula__{slug(rotulo)}", "territorio_id": PAIS,
                           **periodo_anio(a).columnas(), "valor": v, "codigo_cuadro": SERIE_INSTITUCIONES,
                           "celda": f"{letra(c)}{r}", "ruta": rotulo})
    datos = pd.DataFrame(salida)
    if datos.duplicated(["indicador", "periodo"]).any():
        raise ErrorAnuario(f"{SERIE_INSTITUCIONES} {anio}: dos filas con la misma institución")
    datos.attrs.update(sin_dato=sin_dato, pie=pie, no_corresponde=no_corresponde)
    return datos
