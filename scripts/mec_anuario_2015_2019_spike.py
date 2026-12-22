"""F4.9a (#426): ¿los anuarios del MEC 2015–2019 tienen el formato de 2020+? Spike, solo para decidir (#176).

Herramienta de exploración: no corre en el pipeline ni en CI, y no escribe registro, parser ni fixtures. Por cada año:
1. lee la página del anuario en gub.uy y toma el enlace «Descargar» (un `.rar`);
2. lo baja a `<dir>/<año>.rar` (por defecto, una carpeta temporal) y registra URL, estado HTTP, bytes y sha256;
3. lo extrae con `bsdtar` (libarchive), que viene en macOS y en Ubuntu, y anota si no abre;
4. lee cada hoja con código de cuadro con la misma función que el inventario de 2020+ (`scripts/inventario_mec.py`,
   que usa la estructura del parser), y compara los cuadros de la ola 1 con el mapeo de 2020 del registro
   (`fuentes/mec_anuario_educacion.yml`): mismas rutas de encabezado, mismo tipo (A/B/C) y «Resto del país».

Escribe `docs/investigacion/mec_anuario_2015_2019.md` desde la línea MARCA: lo que está antes (las conclusiones, escritas a
mano) se conserva.

Uso: python scripts/mec_anuario_2015_2019_spike.py [--dir CARPETA]
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("inventario_mec", RAIZ / "scripts" / "inventario_mec.py")
inv = importlib.util.module_from_spec(_spec)
sys.modules["inventario_mec"] = inv
_spec.loader.exec_module(inv)

ANIOS = [2015, 2016, 2017, 2018, 2019]
REGISTRO = RAIZ / "fuentes" / "mec_anuario_educacion.yml"
SALIDA = RAIZ / "docs" / "investigacion" / "mec_anuario_2015_2019.md"
MARCA = "<!-- Desde acá lo escribe scripts/mec_anuario_2015_2019_spike.py: no editar a mano. -->"
DESCARGA = re.compile(r"""<a class="Download"[^>]*aria-label="([^"]*)"[^>]*href=(["'])([^"']+)\2""")


def pedir(url: str) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": inv.AGENTE})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status, r.read()


def bajar(anio: int, d: Path) -> dict:
    pagina = inv.PAGINA_ANIO.format(anio=anio)
    _, html = pedir(pagina)
    enlaces = DESCARGA.findall(html.decode("utf-8", errors="replace"))
    if len(enlaces) != 1:
        raise SystemExit(f"{anio}: {len(enlaces)} enlaces «Descargar» en {pagina}")
    etiqueta, _, url = enlaces[0]
    estado, datos = pedir(url)
    (d / f"{anio}.rar").write_bytes(datos)
    return {"pagina": pagina, "url": url, "etiqueta": etiqueta, "estado": estado, "bytes": len(datos),
            "sha256": hashlib.sha256(datos).hexdigest(), "formato": _formato(datos)}


def _formato(datos: bytes) -> str:
    if datos.startswith(b"Rar!\x1a\x07\x01\x00"):
        return "RAR 5"
    if datos.startswith(b"Rar!\x1a\x07\x00"):
        return "RAR 4"
    return "otro"


def extraer(anio: int, d: Path) -> dict:
    destino = d / str(anio)
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir()
    r = subprocess.run(["bsdtar", "-xf", str(d / f"{anio}.rar"), "-C", str(destino)], capture_output=True, text=True)
    archivos = sorted(p for p in destino.rglob("*") if p.is_file())
    return {"ok": r.returncode == 0, "error": r.stderr.strip(), "archivos": archivos}


def cuadros(xlsx: bytes) -> tuple[list[str], dict[str, dict]]:
    hojas = inv.nombres_de_hojas(xlsx)
    res = {}
    for h in hojas:
        if inv.CODIGO_HOJA.match(h):
            c = inv.cuadro(xlsx, h)
            if c:
                res[c["codigo"]] = c
    return hojas, res


# Rótulos que cambiaron de nombre sin cambiar de significado: el sexo (V, VARÓN, VARONES, MASCULINO…) y los consejos
# de ANEP, que la Ley 19.889 (2020) pasó a direcciones generales (CEIP → DGEIP, CES → DGES, CETP → DGETP).
# «M» depende del cuadro: junto a «F» es masculino (2015–2016), junto a «V» es mujer (2017+). Lo resuelve `normalizar`.
SEXO = {"v": "hombres", "varon": "hombres", "varones": "hombres", "masculino": "hombres", "hombre": "hombres",
        "f": "mujeres", "mujer": "mujeres", "femenino": "mujeres"}
CONSEJOS = {"ceip": "dgeip", "ces": "dges", "cetp": "dgetp"}


def normalizar(rutas: list[str]) -> list[str]:
    """Las rutas de un cuadro con mayúsculas, tildes y espacios igualados, y los sinónimos de SEXO y CONSEJOS."""
    segs = [[" ".join(inv.plegar(s).replace("e d a d", "edad").split()) for s in r.split("/")] for r in rutas]
    con_f = any(s == "f" or s.endswith(" f") for r in segs for s in r)
    sexo = {**SEXO, "m": "hombres" if con_f else "mujeres"}
    res = []
    for r in segs:
        partes = []
        for s in r:
            s = re.sub(r"\b(ceip|ces|cetp)\b", lambda m: CONSEJOS[m.group(1)], s)
            palabras = s.split()
            if palabras and palabras[-1] in sexo and (len(palabras) == 1 or palabras[0] in ("total", "sexo")):
                palabras[-1] = sexo[palabras[-1]]
            partes.append(" ".join(palabras))
        res.append("/".join(partes))
    return res


PARECIDO = 0.8  # títulos con al menos 80 % de las palabras en el mismo orden: el mismo cuadro con otra redacción


def titulo_igual(a: str, b: str) -> bool:
    """Mismo título (o casi: PARECIDO), sin el año («(Todo el país, 2019)» o «. AÑO 2015.»), la puntuación, los artículos, el nombre del
    consejo de ANEP (CETP → DGETP…) ni «alumnos» por «estudiantes» (2015–2018)."""
    def n(x: str) -> str:
        x = re.sub(r"\((todo el pais)?[^)]*?\d{4}[^)]*\)|\(todo el pais\)|\bano \d{4}\b", " ", inv.plegar(x))
        x = re.sub(r"\balumnos\b", "estudiantes", x)
        x = re.sub(r"\b(ceip|ces|cetp)\b", lambda m: CONSEJOS[m.group(1)], x)
        x = re.sub(r"\b(el|la|los|las|del|de)\b", " ", x)
        return re.sub(r"[^a-z0-9 ]", " ", x).split()
    return difflib.SequenceMatcher(None, n(a), n(b)).ratio() >= PARECIDO


def referencia(reg: dict) -> int | None:
    """El primer año de 2020+ con mapeo en el registro (2020, salvo cuadros que empiezan después)."""
    return next((a for a in sorted(reg.get("mapeo") or {}) if reg["mapeo"][a]), None)


def cobertura(c: dict | None, reg: dict) -> tuple[int, int]:
    """(columnas del mapeo de referencia que están en el cuadro, columnas del mapeo), con rutas normalizadas."""
    ref = referencia(reg)
    if ref is None:
        return 0, 0
    rutas = normalizar([m["ruta"] for m in reg["mapeo"][ref]])
    if c is None or c.get("sin_datos"):
        return 0, len(rutas)
    estan = set(normalizar(c["rutas"]))
    return sum(r in estan for r in rutas), len(rutas)


def comparar(c: dict | None, reg: dict) -> str:
    """Cuadro de la ola 1 de un año 2015–2019 frente al mapeo del primer año de 2020+ del registro."""
    if c is None:
        return "falta" if 2020 in reg.get("anios", []) else "falta (empieza en " + str(min(reg["anios"])) + ")"
    if c.get("sin_datos"):
        return "sin datos"
    ref = referencia(reg)
    if ref is None:
        return "sin mapeo en el registro"
    rutas_2020 = [m["ruta"] for m in reg["mapeo"][ref]]
    tipo_2020 = reg["tipos"][ref]
    cambios = []
    if not titulo_igual(c["titulo"], reg["titulo"]):
        cambios.append(f"otro título: «{c['titulo'][:90]}»")
    if c["tipo"] != tipo_2020:
        cambios.append(f"tipo {c['tipo']} ({ref}: {tipo_2020})")
    if c["rutas"] != rutas_2020:
        faltan = [r for r in rutas_2020 if r not in c["rutas"]]
        sobran = [r for r in c["rutas"] if r not in rutas_2020]
        if not faltan and not sobran:
            cambios.append("mismas rutas en otro orden")
        if faltan:
            cambios.append(f"{len(faltan)} rutas de {ref} no están (p. ej. «{faltan[0]}»)")
        if sobran:
            cambios.append(f"{len(sobran)} rutas nuevas (p. ej. «{sobran[0]}»)")
    if not cambios:
        return "coincide"
    mismo = c["tipo"] == tipo_2020 and titulo_igual(c["titulo"], reg["titulo"])
    if mismo and normalizar(c["rutas"]) == normalizar(rutas_2020):
        return "rótulos: " + "; ".join(cambios)
    if mismo and set(normalizar(rutas_2020)) <= set(normalizar(c["rutas"])):
        return "agrega: " + "; ".join(cambios)
    return "cambia: " + "; ".join(cambios)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=Path(tempfile.gettempdir()) / "mec_anuario_2015_2019",
                    help="dónde bajar y extraer los .rar (no se versionan)")
    args = ap.parse_args(argv)
    args.dir.mkdir(parents=True, exist_ok=True)
    reg = yaml.safe_load(REGISTRO.read_text(encoding="utf-8"))
    archivos, extraidos, por_anio = {}, {}, {}
    for a in ANIOS:
        archivos[a] = bajar(a, args.dir)
        extraidos[a] = extraer(a, args.dir)
        libros = [p for p in extraidos[a]["archivos"] if p.suffix.lower() in (".xlsx", ".xlsm")]
        if len(libros) == 1:
            por_anio[a] = cuadros(libros[0].read_bytes())
        print(a, archivos[a]["formato"], "extraído" if extraidos[a]["ok"] else "NO ABRE",
              len(por_anio.get(a, ([], {}))[1]), "cuadros", file=sys.stderr)
    escribir(reg, archivos, extraidos, por_anio)
    print(SALIDA)
    return 0


def _orden(c: str) -> tuple[int, ...]:
    return tuple(int(x) for x in c[3:].split("."))


def escribir(reg: dict, archivos: dict, extraidos: dict, por_anio: dict) -> None:
    rc = reg["cuadros"]
    ola1 = sorted((c for c, v in rc.items() if v.get("ola") == 1), key=_orden)
    todos = sorted({*rc, *(c for _, cs in por_anio.values() for c in cs)}, key=_orden)
    actual = SALIDA.read_text(encoding="utf-8") if SALIDA.exists() else ""
    previo = actual.split(MARCA)[0] if MARCA in actual else "# Anuarios del MEC 2015–2019 frente a los de 2020+ (F4.9a, #426)\n\n"
    L = [previo.rstrip("\n"), "", MARCA, "",
         f"Generado el {dt.date.today().isoformat()}. "
         "Solo para decidir #176: no hay parser, registro ni fixtures. Los cuadros se leen con la misma función que el "
         "inventario de 2020+ (`scripts/inventario_mec.py`), y la ola 1 se compara con el mapeo de 2020 de "
         "`fuentes/mec_anuario_educacion.yml`.", "", "## Archivos", "",
         "| Año | Página | Descarga (etiqueta del MEC) | HTTP | Bytes | sha256 | Formato | Extracción | Contenido |",
         "|---|---|---|---|---:|---|---|---|---|"]
    for a in ANIOS:
        f, e = archivos[a], extraidos[a]
        cont = ", ".join(f"`{p.name}` ({p.stat().st_size:,} bytes)" for p in e["archivos"]) or "—"
        ext = "`bsdtar -xf`: ok" if e["ok"] else f"no abre con bsdtar: {e['error'][:80]}"
        L.append(f"| {a} | [página]({f['pagina']}) | [{f['etiqueta']}]({f['url']}) | {f['estado']} | {f['bytes']:,} | "
                 f"`{f['sha256']}` | {f['formato']} | {ext} | {cont} |")
    sin_anio = {a: sum(1 for x in cs.values() if x.get("anio_titulo") is None) for a, (_, cs) in por_anio.items()}
    L += ["", "Cuadros cuyo título no trae el año entre paréntesis («(…, 2019)», que lee el parser como `anio_titulo`): "
          + ", ".join(f"{a}: {n} de {len(por_anio[a][1])}" for a, n in sorted(sin_anio.items())) + "."]
    L += ["", "Hojas por año: " + ", ".join(f"{a}: {len(h)} ({len(cs)} cuadros con código)"
                                           for a, (h, cs) in sorted(por_anio.items())) + ".", ""]
    # códigos × años
    L += ["## Códigos × años (2015–2024)", "",
          "«✓» está ese año; «∅» la hoja está pero sin datos numéricos; «·» no está. 2020–2024 salen del registro.", "",
          "| Código | Ola | " + " | ".join(str(a) for a in range(2015, 2025)) + " |",
          "|---|---|" + "---|" * 10]
    for c in todos:
        celdas = []
        for a in ANIOS:
            x = por_anio.get(a, ([], {}))[1].get(c)
            celdas.append("·" if x is None else "∅" if x.get("sin_datos") else "✓")
        anios_reg = (rc.get(c) or {}).get("anios") or []
        celdas += ["✓" if a in anios_reg else "·" for a in range(2020, 2025)]
        ola = (rc.get(c) or {}).get("ola", "—")
        L.append(f"| {c} | {ola} | " + " | ".join(celdas) + " |")
    presentes = {a: len(cs) for a, (_, cs) in por_anio.items()}
    solo_viejos = [c for c in todos if c not in rc]
    L += ["", f"Cuadros por año: {', '.join(f'{a}: {n}' for a, n in sorted(presentes.items()))}. "
          f"Códigos de 2015–2019 que no están en 2020+: {', '.join(solo_viejos) or 'ninguno'}.", ""]
    # ola 1
    L += ["## Cuadros de la ola 1 frente a 2020", "",
          "«coincide»: mismas rutas de encabezado (en el mismo orden) y mismo tipo que el mapeo de 2020 del registro.", "",
          "«rótulos»: las mismas columnas, con otro nombre para el sexo o para el consejo de ANEP (ver `SEXO` y `CONSEJOS` en el "
          "script); se mapean con una tabla de equivalencias. «agrega»: están todas las columnas de 2020 (con esas "
          "equivalencias) y además otras. «cambia»: otro título (menos del 80 % de las palabras en común: mismo código, otro cuadro), falta alguna columna de 2020, o "
          "cambió el tipo (A/B/C; la clasificación es automática, por los rótulos de fila). Las primeras diferencias van en la celda.", "",
          "| Código | " + " | ".join(str(a) for a in ANIOS) + " |",
          "|---|" + "---|" * len(ANIOS)]
    resumen = {a: {"coincide": 0, "rótulos": 0, "agrega": 0, "cambia": 0, "falta": 0, "posterior": 0} for a in ANIOS}
    cubre = {a: [0, 0] for a in ANIOS}
    for c in ola1:
        fila = []
        for a in ANIOS:
            x = por_anio.get(a, ([], {}))[1].get(c)
            r = comparar(x, rc[c])
            fila.append(r)
            clase = r.split(":")[0]
            resumen[a][clase if clase in ("coincide", "rótulos", "agrega", "cambia")
                       else "posterior" if r.startswith("falta (") else "falta"] += 1
            if 2020 in rc[c].get("anios", []):  # solo los cuadros que ya están en 2020
                si, de = cobertura(x, rc[c])
                cubre[a][0] += si
                cubre[a][1] += de
        ref = referencia(rc[c])
        L.append(f"| {c}{'' if ref == 2020 else f' (frente a {ref})'} | " + " | ".join(fila) + " |")
    L += ["", "**Resumen de la ola 1** (" + str(len(ola1)) + " cuadros):", ""]
    L += [f"- {a}: {v['coincide']} coinciden, {v['rótulos']} solo cambian rótulos, {v['agrega']} agregan columnas, "
          f"{v['cambia']} cambian, {v['falta']} faltan o no tienen datos, {v['posterior']} empiezan después de 2020. Columnas del mapeo de 2020 que están: "
          f"{cubre[a][0]:,} de {cubre[a][1]:,} ({100 * cubre[a][0] / cubre[a][1]:.0f} %)." for a, v in resumen.items()]
    # Resto del país / Interior en los cuadros por departamento (tipo A)
    L += ["", "## «Resto del país» en los cuadros por departamento", "",
          "Cuadros de tipo A (filas por departamento) de cada año, y cuántos traen la fila «RESTO DEL PAÍS»; "
          "«Interior» como rótulo de fila, si aparece.", "", "| Año | Cuadros A | Con «Resto del país» | Con «Interior» |",
          "|---|---:|---:|---:|"]
    for a in ANIOS:
        cs = [x for x in por_anio.get(a, ([], {}))[1].values() if x.get("tipo") == "A"]
        interior = sum(any(inv.plegar(r).startswith("interior") for r in x["rotulos"]) for x in cs)
        L.append(f"| {a} | {len(cs)} | {sum(bool(x.get('resto')) for x in cs)} | {interior} |")
    SALIDA.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
