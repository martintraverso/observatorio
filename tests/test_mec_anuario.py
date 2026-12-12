"""F4.3a (#179): parser del anuario del MEC (AC-E8–E12, E14, E15; AC-E13 con D7)."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import mec_anuario as mec
import pytest
import yaml

from comun.xlsx import _hojas

RAIZ = Path(__file__).resolve().parents[1]
REG = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))
FIX = RAIZ / "tests" / "fixtures" / "mec_anuario"
MANUAL = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario" / "mapeo_manual.yml").read_text(encoding="utf-8"))
XLSX = {a: (FIX / f"{a}.xlsx").read_bytes() for a in (2024, 2023)}


def cuadro(cod, anio=2024, xlsx=None, mapeo=None):
    e = REG["cuadros"][cod]
    return mec.parsear_cuadro(xlsx or XLSX[anio], cod, anio, mapeo if mapeo is not None else e["mapeo"][anio],
                              e["tipos"][anio], (e.get("categorias_segundas") or {}).get(anio, ()),
                              e.get("secciones_por_institucion"), e.get("solo_filas") or (),
                              e.get("filas_de_establecimiento"), e.get("rotulos_de_fila"), e.get("grupos_por_fila") or (),
                              bool(e.get("solo_enteros")), (e.get("filas_sin_rotulo") or {}).get(anio))  # como la carga


def valor(c, indicador, territorio):
    d = c.datos
    fila = d[(d.indicador == indicador) & (d.territorio_id == mec.tid(*territorio.split("/")))]
    assert len(fila) == 1, (indicador, territorio)
    return fila.valor.iloc[0]


def cambiar(xlsx: bytes, archivo_de, cambio) -> bytes:
    """Copia del xlsx con un archivo interno cambiado (`archivo_de(zip)` dice cuál; `cambio(texto)` lo cambia)."""
    entrada = zipfile.ZipFile(io.BytesIO(xlsx))
    destino = archivo_de(entrada)
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for i in entrada.infolist():
            datos = entrada.read(i.filename)
            if i.filename == destino:
                datos = cambio(datos.decode("utf-8")).encode("utf-8")
            z.writestr(i, datos)
    return salida.getvalue()


def hoja_xml(cod):
    return lambda z: next(ruta for nombre, ruta in _hojas(z).items() if nombre.strip() == cod)


def celda_texto(ref, texto):
    """Reemplaza el valor de la celda `ref` por un texto en línea."""
    def f(xml):
        nuevo, n = re.subn(rf'<c r="{ref}"[^>]*?(/>|>.*?</c>)', f'<c r="{ref}" t="inlineStr"><is><t>{texto}</t></is></c>', xml, count=1)
        assert n == 1, ref
        return nuevo
    return f


# ---------------------------------------------------------------- todos los cuadros de la ola 1

@pytest.mark.parametrize("anio", [2024, 2023])
def test_cada_cuadro_de_la_ola_1_se_lee_con_su_mapeo(anio):
    """Las rutas del archivo coinciden con las del registro columna por columna (AC-E9) y cada fila de un cuadro
    tipo A es un territorio conocido (AC-E8)."""
    leidos = 0
    for cod, e in REG["cuadros"].items():
        if e["ola"] != 1 or anio not in e["anios"] or e["mapeo"].get(anio) is None:
            continue
        c = cuadro(cod, anio)
        todo_omitido = all(m.get("omitir") for m in e["mapeo"][anio])  # II-2.3.2 2024: datos de 2022, ya cargados (D4)
        assert len(c.datos) or todo_omitido or any("total en 0" in a for a in c.avisos), cod  # II-2.2.18 2023: todo «s/d»
        # los promedios publicados (#225, `no_aditivos`) no son conteos: el resto, enteros (AC-E11)
        na = (MANUAL.get("no_aditivos") or {}).get(cod)
        conteos = c.datos[~c.datos.indicador.str.contains(na["patron"])] if na else c.datos
        # #173: las horas docentes son una medida, no un conteo de personas: II-6.3.1 las publica con decimales
        for u in (MANUAL.get("unidades") or {}).get(cod, []):
            if u["unidad"] == "horas docentes":
                conteos = conteos[~conteos.indicador.str.contains(u["patron"])]
        assert conteos.valor.map(lambda v: float(v).is_integer()).all(), cod  # la columna puede ser float si hay promedios
        leidos += 1
    assert leidos >= 50


# ---------------------------------------------------------------- AC-E15: valores de control

def test_ac_e15_ii_2_2_1_2024():
    c = cuadro("II-2.2.1")
    pre = "edu_ii_2_2_1_forma_de_administracion_"
    assert valor(c, "edu_ii_2_2_1_total", "pais/UY") == 284944
    assert valor(c, pre + "publica_total", "pais/UY") == 237385
    assert valor(c, pre + "privada_total", "pais/UY") == 47559
    assert valor(c, pre + "publica_sexo_v", "pais/UY") == 122200
    assert valor(c, pre + "publica_sexo_m", "pais/UY") == 115185
    assert valor(c, "edu_ii_2_2_1_total", "departamento/01") == 102182
    assert valor(c, "edu_ii_2_2_1_total", "region/interior") == 182762
    assert valor(c, "edu_ii_2_2_1_total", "departamento/02") == 7209  # Artigas
    assert valor(c, "edu_ii_2_2_1_total", "departamento/03") == 48638  # Canelones


def test_ac_e15_ii_2_2_1_2023():
    c = cuadro("II-2.2.1", 2023)
    pre = "edu_ii_2_2_1_forma_de_administracion_total_"
    assert valor(c, "edu_ii_2_2_1_total", "pais/UY") == 287805
    assert valor(c, pre + "varon", "pais/UY") == 147955
    assert valor(c, pre + "mujer", "pais/UY") == 139655


def test_ac_e15_ii_2_2_13_2024():
    c = cuadro("II-2.2.13")
    pre = "edu_ii_2_2_13_rendimiento_escolar_"
    assert valor(c, pre + "promovidos_total", "pais/UY") == 232567
    assert valor(c, pre + "no_promovidos_total", "pais/UY") == 4818
    assert valor(c, pre + "promovidos_total", "departamento/01") == 71109
    assert valor(c, pre + "no_promovidos_total", "departamento/01") == 2616


def test_ac_e15_y_e14_serie_nacional_2024():
    s = mec.parsear_serie_matricula(XLSX[2024])
    s24 = s[s.periodo == "2024"].set_index("ruta").valor
    assert s24["TOTAL SISTEMA"] == 1042564
    assert s24["Total Educación Primaria/Primaria Común"] == 284944
    # AC-E14: país, un valor por año, nivel y forma de administración
    assert set(s.territorio_id) == {mec.PAIS}
    assert not s.duplicated(["indicador", "periodo"]).any()
    assert {"2002", "2024"} <= set(s.periodo) and set(s.tipo_periodo) == {"anio"}
    assert s24["Total Educación Primaria/Primaria Común/Común pública"] == 237385
    assert "Total Educación Media/Total Educación Media Básica/Total Media Básica General/Pública" in s24.index


@pytest.mark.parametrize("anio", [2024, 2023])
def test_394_la_serie_nacional_rehace_la_jerarquia_de_la_hoja(anio):
    """#394 (AC-E14): las filas de la columna A con sangría (DGETP, CFE, CIEP…) cuelgan de la última fila sin sangría;
    la universitaria y la formación en educación quedan bajo «Total Educación Terciaria», y cada total es la suma de
    lo que abre."""
    s = mec.parsear_serie_matricula(XLSX[anio])
    ter = "Total Educación Terciaria"
    if anio == 2024:
        s24 = s[s.periodo == "2024"].set_index("ruta").valor
        assert s24[f"{ter}/Total Educación Universitaria"] == 190627
        assert s24[f"{ter}/Formación en Educación"] == 27761
        assert s24[f"{ter}/Formación en Educación/Publica/Consejo de Formación en Educación (CFE)"] == 27574
        assert s24[f"{ter}/Terciaria No Universitaria/Terciaria No Universitaria Pública/DGETP"] == 16839
        s02 = s[s.periodo == "2002"].set_index("ruta").valor
        assert s02[f"{ter}/Formación en Educación/Privada/Centro de Inv. y Experim. Pedagógica (CIEP)"] == 125
    # solo los niveles (y el total del sistema) quedan en la raíz
    raices = ("TOTAL SISTEMA", "Total Edu. en la Primera Infancia e Inicial", "Total Educación Primaria",
              "Total Educación Media", "Total Edu. Técnica (s/cont. educativa)", ter)
    assert all(r in raices or r.startswith(tuple(f"{x}/" for x in raices[1:])) for r in s.ruta)
    # cada fila es la suma de sus hijas directas, en los años en que todas tienen dato
    rutas = set(s.ruta) - {raices[4]}  # su «/» no es un nivel
    directas = {p: {r for r in rutas if r.startswith(f"{p}/") and "/" not in r[len(p) + 1:]} for p in rutas}
    sumas = 0
    for periodo, g in s.groupby("periodo"):
        v = g.set_index("ruta").valor
        for padre, hijas in directas.items():
            # la fuente: desde 2021, pública + privada de terciaria no universitaria pasa su total (2024: 17.585 + 386
            # contra 17.800); se guarda como se publica
            if padre == f"{ter}/Terciaria No Universitaria" and periodo >= "2021":
                continue
            if padre in v.index and hijas and hijas <= set(v.index):
                assert sum(v[h] for h in hijas) == pytest.approx(v[padre]), (periodo, padre)
                sumas += 1
    assert sumas > 100
    ter_hijas = sum(s[(s.periodo == str(anio)) & s.ruta.isin([f"{ter}/Terciaria No Universitaria",
                    f"{ter}/Formación en Educación", f"{ter}/Total Educación Universitaria"])].valor)
    assert ter_hijas == s[(s.periodo == str(anio)) & (s.ruta == ter)].valor.iloc[0]


# ---------------------------------------------------------------- AC-E8: territorios

def test_ac_e8_filas_a_territorios():
    c = cuadro("II-2.2.1")
    t = set(c.datos.territorio_id)
    assert len(t) == 21  # país, Montevideo, Resto del país y 18 departamentos
    assert {mec.PAIS, mec.INTERIOR, mec.tid("departamento", "01"), mec.tid("departamento", "19")} <= t
    assert mec.territorio_de_fila("  RÍO   negro ") == mec.tid("departamento", "12")
    assert mec.territorio_de_fila("TOTAL DEL PAÍS") == mec.PAIS


def test_ac_e8_una_fila_desconocida_hace_fallar():
    x = cambiar(XLSX[2024], hoja_xml("II-2.2.1"), celda_texto("A12", "Artigaz"))
    with pytest.raises(mec.ErrorAnuario, match="Artigaz"):
        cuadro("II-2.2.1", xlsx=x)


# ---------------------------------------------------------------- AC-E9: encabezados y mapeo

def test_ac_e9_una_columna_que_no_esta_en_el_mapeo_hace_fallar():
    mapeo = [m for m in REG["cuadros"]["II-2.2.1"]["mapeo"][2024] if m["col"] != "H"]
    with pytest.raises(mec.ErrorAnuario, match="no está en el mapeo"):
        cuadro("II-2.2.1", mapeo=mapeo)


def test_ac_e9_una_ruta_distinta_hace_fallar():
    mapeo = [dict(m) for m in REG["cuadros"]["II-2.2.1"]["mapeo"][2024]]
    mapeo[1]["ruta"] = "OTRA COSA"
    with pytest.raises(mec.ErrorAnuario, match="OTRA COSA"):
        cuadro("II-2.2.1", mapeo=mapeo)


def test_ac_e9_una_columna_mapeada_que_falta_en_el_archivo_hace_fallar():
    mapeo = [*REG["cuadros"]["II-2.2.1"]["mapeo"][2024], {"col": "Z", "ruta": "X", "id": "edu_x"}]
    with pytest.raises(mec.ErrorAnuario, match="no tiene"):
        cuadro("II-2.2.1", mapeo=mapeo)


# ---------------------------------------------------------------- AC-E10: año

def test_ac_e10_periodo_anual_del_titulo():
    d = cuadro("II-2.2.1").datos
    assert set(d.periodo) == {"2024"} and set(d.tipo_periodo) == {"anio"}
    assert str(d.periodo_inicio.iloc[0]) == "2024-01-01" and str(d.periodo_fin.iloc[0]) == "2024-12-31"


def test_ac_e10_un_titulo_de_otro_anio_hace_fallar():
    e = REG["cuadros"]["II-2.2.1"]
    with pytest.raises(mec.ErrorAnuario, match="AC-E10"):
        mec.parsear_cuadro(XLSX[2024], "II-2.2.1", 2023, e["mapeo"][2024], "A")


def test_d4_una_columna_de_otro_anio_va_con_su_anio_real():
    mapeo = [dict(m) for m in REG["cuadros"]["II-2.2.1"]["mapeo"][2024]]
    for m in mapeo:
        if "privada" in m["id"]:
            m["anio"] = 2022
    d = cuadro("II-2.2.1", mapeo=mapeo).datos
    assert set(d[d.indicador.str.contains("privada")].periodo) == {"2022"}
    assert set(d[~d.indicador.str.contains("privada")].periodo) == {"2024"}


# ---------------------------------------------------------------- AC-E11: valores

def test_ac_e11_lo_que_no_es_dato_no_crea_fila_y_se_cuenta():
    x = cambiar(XLSX[2024], hoja_xml("II-2.2.1"), celda_texto("B12", "-"))
    c = cuadro("II-2.2.1", xlsx=x)
    assert c.sin_dato == cuadro("II-2.2.1").sin_dato + 1
    d = c.datos
    assert d[(d.indicador == "edu_ii_2_2_1_total") & (d.territorio_id == mec.tid("departamento", "02"))].empty


def test_ac_e11_un_texto_que_no_es_numero_ni_falta_de_dato_hace_fallar():
    x = cambiar(XLSX[2024], hoja_xml("II-2.2.1"), celda_texto("B12", "siete mil"))
    with pytest.raises(mec.ErrorAnuario, match="siete mil"):
        cuadro("II-2.2.1", xlsx=x)


def test_ac_e11_numeros_guardados_como_texto_se_leen_como_enteros():
    mapeo = [{k: v for k, v in m.items() if k != "omitir"} for m in REG["cuadros"]["II-2.3.2"]["mapeo"][2024]]
    c = cuadro("II-2.3.2", mapeo=mapeo)  # II-2.3.2 guarda «7466» como texto (en el registro va omitido: es de 2022)
    assert len(c.datos) > 0
    assert c.datos.valor.map(lambda v: isinstance(v, int)).all()
    assert c.avisos and "título no dice el año" in c.avisos[0]


# ---------------------------------------------------------------- AC-E12: pie

def test_ac_e12_fuente_y_notas_van_al_pie_y_no_a_los_datos():
    c = cuadro("II-2.2.1")
    assert c.codigo == "II-2.2.1"
    assert any(p.startswith("Fuente:") for p in c.pie)
    assert "Nota: Pública no incluye JICI." in c.pie
    assert not c.datos.celda.str.match(r"^[A-Z]+3[0-9]$").any()  # filas 30–32: pie


def test_ac_e12_notas_que_siguen_sin_rotulo_tambien_van_al_pie():
    c = cuadro("II-3.1.2")
    assert any(p.startswith("2- Dentro de la cantidad de establecimientos") for p in c.pie)


# ---------------------------------------------------------------- AC-E13 y D7

def test_ac_e13_el_sexo_de_2023_y_2024_no_comparten_indicador():
    pre = "edu_ii_2_2_1_forma_de_administracion_total_"
    d23, d24 = cuadro("II-2.2.1", 2023).datos, cuadro("II-2.2.1").datos
    assert {pre + "varon", pre + "mujer"} <= set(d23.indicador)
    assert not set(d24.indicador) & {pre + "varon", pre + "mujer"}  # 2024: solo pública, no se carga (D7)


# ---------------------------------------------------------------- tipo B

def test_tipo_b_con_la_categoria_en_el_indicador_y_los_totales_que_nombran_territorio():
    """II-3.2.1: «TOTAL DEL PAÍS», «TOTAL MONTEVIDEO» y «TOTAL RESTO DEL PAÍS» agrupan las mismas categorías; cada
    grupo va a su territorio (mantenedor, #180) con los mismos indicadores."""
    d = cuadro("II-3.2.1").datos
    assert set(d.territorio_id) == {mec.PAIS, mec.tid("departamento", "01"), mec.INTERIOR}
    por_t = d.groupby("territorio_id").indicador.agg(set)
    assert por_t[mec.PAIS] == por_t[mec.tid("departamento", "01")] == por_t[mec.INTERIOR]
    assert any(i.endswith("__diurna") for i in d.indicador) and any(i.endswith("__total") for i in d.indicador)
    assert not d.duplicated(["indicador", "territorio_id", "periodo"]).any()
    total = d[d.indicador.str.endswith("__total")].set_index("territorio_id").groupby(level=0).valor.first()
    assert total[mec.PAIS] == total[mec.tid("departamento", "01")] + total[mec.INTERIOR]  # 129.652 = 47.781 + 81.871


# ---------------------------------------------------------------- filas sin datos (revisión del PR #181)

def test_una_fila_de_territorio_con_todo_s_d_se_cuenta_y_no_se_ignora():
    c = cuadro("II-2.2.18", 2023)  # Montevideo, Resto del país y los 19 departamentos: todo «s/d»
    n = len(REG["cuadros"]["II-2.2.18"]["mapeo"][2023])
    assert c.sin_dato >= 20 * n


def test_un_total_en_0_sin_ningun_territorio_con_dato_no_se_carga():
    c = cuadro("II-2.2.18", 2023)  # el TOTAL suma celdas «s/d»: 0 en todas las columnas
    assert c.datos.empty
    assert any("total en 0" in a for a in c.avisos)


def todas_las_columnas(xlsx, cod, fila, texto, rotulo=None):
    cols = [m["col"] for m in REG["cuadros"][cod]["mapeo"][2024]]
    for col in cols:
        xlsx = cambiar(xlsx, hoja_xml(cod), celda_texto(f"{col}{fila}", texto))
    if rotulo:
        xlsx = cambiar(xlsx, hoja_xml(cod), celda_texto(f"A{fila}", rotulo))
    return xlsx, len(cols)


def test_un_departamento_con_todo_guiones_se_cuenta():
    x, n = todas_las_columnas(XLSX[2024], "II-2.2.1", 12, "-")  # Artigas
    c = cuadro("II-2.2.1", xlsx=x)
    assert c.sin_dato == cuadro("II-2.2.1").sin_dato + n - 2  # menos las 2 columnas con omitir (D7)
    assert mec.tid("departamento", "02") not in set(c.datos.territorio_id)


@pytest.mark.parametrize("texto", ["s/d", "siete mil"])
def test_una_fila_desconocida_sin_numeros_igual_hace_fallar(texto):
    x, _ = todas_las_columnas(XLSX[2024], "II-2.2.1", 12, texto, rotulo="Artigaz")
    with pytest.raises(mec.ErrorAnuario):
        cuadro("II-2.2.1", xlsx=x)


def test_tipo_b_el_total_general_no_abre_grupo():
    d = cuadro("II-3.2.7").datos
    categorias = {i.split("__")[-1] for i in d.indicador}
    assert not any(c.startswith("total_") and "anos" in c for c in categorias), sorted(categorias)[:5]


def test_serie_cuenta_lo_que_no_es_dato():
    assert mec.parsear_serie_matricula(XLSX[2024]).attrs["sin_dato"] > 0  # «S/D» y «n/c»


def test_ac_e8_rotulos_con_llamada_de_nota():
    assert mec.territorio_de_fila("Colonia*") == mec.tid("departamento", "05")
    assert mec.territorio_de_fila("Salto (1)") == mec.tid("departamento", "15")
    assert mec.territorio_de_fila("Total 2023") is None


def test_224_despues_del_pie_ninguna_fila_es_un_dato():
    """#224 (II-2.2.6 y II-2.2.8 de 2020): después de «Fuente:», una fila con números está fuera del cuadro (se cuenta y
    no se lee) y una de texto, en cualquier columna, sigue el pie."""
    celdas = {
        (3, 1): "Cuadro Nº II-2.2.6",
        (5, 1): "ESTUDIANTES MATRICULADOS EN EDUCACIÓN PRIMARIA PRIVADA SEGÚN DEPARTAMENTO (Todo el país, 2020)",
        (6, 1): "DEPARTAMENTO", (6, 2): "TOTAL",
        (8, 1): "TOTAL DEL PAÍS", (8, 2): 50762,
        (9, 1): "MONTEVIDEO", (9, 2): 30979,
        (10, 1): "Fuente: Procesamiento propio — DGEIP",
        (11, 2): "Primaria Privada: se carece de datos desagregados",  # la nota sigue en la columna B
        (40, 1): "30025", (40, 2): 2163,  # restos fuera del cuadro
    }
    e = mec.estructura(celdas, [], "II-2.2.6")
    assert [r for r, _ in e.filas] == [8, 9]
    assert e.fuera == 1
    assert any("se carece de datos desagregados" in p for p in e.pie)


def test_224_dos_filas_casi_iguales_son_dos_categorias():
    """#224 (mantenedor): II-1.3.5 de 2024 publica «…por el mec» y «…por el MEC» con valores distintos: son dos
    categorías, nada se suma, y el aviso lo dice. El registro dice cuál lleva __2 («…por el mec»): «…por el MEC»,
    la única fila de 2020–2023, conserva su id y su serie (AC-E13), sin depender del orden de las filas."""
    x = (FIX / "2024.xlsx").read_bytes()
    reg = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))
    e = reg["cuadros"]["II-1.3.5"]
    assert e["categorias_segundas"][2024] == ["Otros cursos no reconocidos por el mec"]
    c = mec.parsear_cuadro(x, "II-1.3.5", 2024, e["mapeo"][2024], e["tipos"][2024], e["categorias_segundas"][2024])
    base = "edu_ii_1_3_5_funcion_total__otros_cursos_no_reconocidos_por_el_mec"
    total = c.datos[c.datos.indicador.isin([base, base + "__2"])].set_index("indicador").valor
    assert total.to_dict() == {base: 206, base + "__2": 15}
    assert c.categorias[base] == "Otros cursos no reconocidos por el MEC"
    assert any("casi igual" in a for a in c.avisos)
    # sin la regla del registro, por el orden de las filas el id de la serie quedaría con la otra categoría
    sin_regla = mec.parsear_cuadro(x, "II-1.3.5", 2024, e["mapeo"][2024], e["tipos"][2024])
    assert sin_regla.datos[sin_regla.datos.indicador == base].valor.iloc[0] == 15


def test_224_d4_en_la_ola_2():
    """#224: D4 vale en la ola 2. II-1.3.2 de 2023 y 2024 repite 2022 («último año disponible»): no se vuelve a
    cargar. II-2.2.12: lo privado de 2022 es copia de 2021 (datos de 2020) y no se carga; 2023 difiere y queda."""
    reg = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))["cuadros"]
    for anio in (2023, 2024):
        assert all(x.get("omitir") for x in reg["II-1.3.2"]["mapeo"][anio])
    privadas = lambda a: [x for x in reg["II-2.2.12"]["mapeo"][a] if "privad" in x["id"]]  # noqa: E731
    assert all(x.get("anio") == 2020 for x in privadas(2021))
    assert all(x.get("omitir") for x in privadas(2022))
    assert not any(x.get("omitir") or x.get("anio") for x in privadas(2023))


def test_229_una_segunda_que_no_aparece_frena():
    """#229: si el rótulo de `categorias_segundas` no está en el archivo, la carga frena en vez de dejar que el orden
    de las filas decida."""
    x = (FIX / "2024.xlsx").read_bytes()
    e = yaml.safe_load((RAIZ / "fuentes" / "mec_anuario_educacion.yml").read_text(encoding="utf-8"))["cuadros"]["II-1.3.5"]
    with pytest.raises(mec.ErrorAnuario, match="categorias_segundas sin fila"):
        mec.parsear_cuadro(x, "II-1.3.5", 2024, e["mapeo"][2024], e["tipos"][2024], ["Una fila que no existe"])


# ---------------------------------------------------------------- #172: terciaria no universitaria (II-5)

def test_172_ii_5_1_1_totales_de_territorio_y_la_dgetp_por_departamento_aparte():
    """#172 (mantenedor): II-5.1.1 carga país, Montevideo e Interior como totales; los departamentos del Interior son
    solo la DGETP y van como la categoría `__dgetp` (otro id, AC-E13); las instituciones de Montevideo y el
    Gastronómico no se cargan."""
    e = REG["cuadros"]["II-5.1.1"]
    c = mec.parsear_cuadro(XLSX[2024], "II-5.1.1", 2024, e["mapeo"][2024], "A", (), e["secciones_por_institucion"])
    d = c.datos.assign(t=c.datos.territorio_id.str.replace("INE-2023/", ""))
    base = d[~d.indicador.str.contains("__")]
    assert set(base.t) == {"pais/UY", "departamento/01", "region/interior"}
    dgetp = d[d.indicador.str.endswith("__dgetp")]
    assert set(dgetp.t) == {f"departamento/{i:02d}" for i in range(2, 20)}
    v = dgetp.set_index(["indicador", "t"]).valor
    assert v[("edu_ii_5_1_1_total_matricula__dgetp", "departamento/02")] == 292  # Artigas, la DGETP
    assert v[("edu_ii_5_1_1_total_matricula__dgetp", "departamento/10")] == 783  # Maldonado: la DGETP, no el Gastronómico
    assert set(d.indicador.str.split("__").str[1].dropna()) == {"dgetp"}
    # sin la regla, el cuadro frena: «ESCUELA NAVAL» no es un territorio (AC-E8)
    with pytest.raises(mec.ErrorAnuario, match="fila desconocida"):
        mec.parsear_cuadro(XLSX[2024], "II-5.1.1", 2024, e["mapeo"][2024], "A")


@pytest.mark.parametrize("cod", ["II-5.2.1", "II-5.2.2", "II-5.3.1", "II-5.3.2"])
def test_172_por_institucion_solo_el_total_y_las_instituciones(cod):
    """#172 (mantenedor): en los cuadros por institución se cargan el TOTAL y las filas de institución (`solo_filas`);
    no las carreras, años ni niveles de formación que cuelgan de ellas (y se repiten: chocarían)."""
    e = REG["cuadros"][cod]
    for anio in (2023, 2024):
        c = mec.parsear_cuadro(XLSX[anio], cod, anio, e["mapeo"][anio], e["tipos"][anio], (), None, e["solo_filas"])
        cats = set(c.datos.indicador.str.split("__").str[1])
        assert cats and all(k == "total" or any(k.startswith(mec.slug(x)) for x in e["solo_filas"]) for k in cats), (anio, cats)
        assert not any(k.startswith(("sin_formacion", "con_formacion", "curso_de", "tecnicatura")) for k in cats)


# ---------------------------------------------------------------- #173: formación en educación (II-6)

TERRITORIOS_A = {"pais/UY", "region/interior", *(f"departamento/{i:02d}" for i in range(1, 20))}


def territorios(c):
    return set(c.datos.territorio_id.str.replace("INE-2023/", ""))


@pytest.mark.parametrize("cod", ["II-6.1.1", "II-6.2.1", "II-6.3.1"])
def test_173_los_establecimientos_no_se_cargan_y_los_departamentos_si(cod):
    """#173 (mantenedor, 1.a y 3.a): en los cuadros A con establecimientos se cargan país, Montevideo, Interior y los
    18 departamentos; las filas de instituto o establecimiento no. Sin la regla, el cuadro frena (AC-E8)."""
    e = REG["cuadros"][cod]
    for anio in (2023, 2024):
        c = cuadro(cod, anio)
        assert territorios(c) == TERRITORIOS_A, (anio, territorios(c) ^ TERRITORIOS_A)
        assert not c.datos.indicador.str.contains("__").any()
        with pytest.raises(mec.ErrorAnuario, match="fila desconocida"):
            mec.parsear_cuadro(XLSX[anio], cod, anio, e["mapeo"][anio], e["tipos"][anio])


def test_173_ii_6_2_1_el_departamento_y_no_su_establecimiento_del_mismo_nombre():
    """#173: en II-6.2.1, «Canelones» sangrado (el IFD) está bajo el departamento Canelones; se carga el departamento
    (3.444 matriculados en 2024, no los 844 del IFD), y «Cerro Largo Melo» va a Cerro Largo."""
    c = cuadro("II-6.2.1", 2024)
    assert valor(c, "edu_ii_6_2_1_total_matr", "departamento/03") == 3444
    assert valor(c, "edu_ii_6_2_1_total_matr", "departamento/04") == 928
    assert valor(c, "edu_ii_6_2_1_total_matr", "departamento/01") == 10092
    assert REG["cuadros"]["II-6.2.1"]["tipos"][2024] == "A" and REG["cuadros"]["II-6.2.1"]["unidad"] == "estudiantes"


def test_173_departamento_al_comienzo_del_rotulo():
    assert mec.departamento_al_comienzo("Cerro Largo Melo") == mec.tid("departamento", "04")
    assert mec.departamento_al_comienzo("Treinta y Tres Treinta y Tres") == mec.tid("departamento", "19")
    assert mec.departamento_al_comienzo("Río Negro Fray Bentos") == mec.tid("departamento", "12")
    assert mec.departamento_al_comienzo("Cerp Norte") is None
    assert mec.departamento_al_comienzo("Salto") is None  # un nombre solo lo resuelve territorio_de_fila


def test_173_ii_6_2_2_solo_la_institucion():
    """#173: II-6.2.2 publica la institución (INAU – CENFORES) y su carrera con los mismos valores: solo la institución."""
    for anio in (2023, 2024):
        cats = set(cuadro("II-6.2.2", anio).datos.indicador.str.split("__").str[1])
        assert cats == {"inau_cenfores"}, (anio, cats)


def test_173_las_horas_de_ii_6_3_1_se_guardan_con_sus_decimales():
    """#173: II-6.3.1 publica las horas con decimales (medias horas); se guardan tal cual y suman como en el archivo."""
    c = cuadro("II-6.3.1", 2024)
    assert valor(c, "edu_ii_6_3_1_cantidad_de_horas", "pais/UY") == 13838.9
    assert valor(c, "edu_ii_6_3_1_cantidad_de_horas", "departamento/01") == 4576.5


@pytest.mark.parametrize("cod", ["II-6.2.1", "II-6.3.1"])
def test_173_una_fila_sangrada_que_no_esta_en_la_lista_frena(cod):
    """#173 (revisión): los establecimientos se saltean por nombre; una fila sangrada desconocida (un establecimiento
    nuevo, un subtotal) no se descarta en silencio: frena (AC-E8)."""
    e = REG["cuadros"][cod]
    regla = dict(e["filas_de_establecimiento"])
    quitado = regla["sangradas"][-1]
    regla["sangradas"] = regla["sangradas"][:-1]
    with pytest.raises(mec.ErrorAnuario, match=f"fila desconocida «{quitado}»"):
        mec.parsear_cuadro(XLSX[2024], cod, 2024, e["mapeo"][2024], "A", (), None, (), regla)


# ---------------------------------------------------------------- #241: universitaria por departamento (II-7.1.x)

@pytest.mark.parametrize("cod", ["II-7.1.1", "II-7.1.2"])
def test_241_territorios_y_publico_privado_sin_instituciones(cod):
    """#241 (mantenedor, 1.a y 2.a): se cargan país, Montevideo, Interior y los departamentos publicados; PÚBLICO y
    PRIVADO como categorías de país, Montevideo e Interior. Ni instituciones ni carreras compartidas («Maldonado-Rivera»,
    «MONTEVIDEO Y RESTO DEL PAÍS»). Sin la lista de nombres, la primera institución frena (AC-E8)."""
    e = REG["cuadros"][cod]
    for anio in (2023, 2024):
        c = cuadro(cod, anio)
        d = c.datos.assign(t=c.datos.territorio_id.str.replace("INE-2023/", ""))
        cat = d[d.indicador.str.contains("__")]
        assert set(cat.indicador.str.split("__").str[1]) == {"publico", "privado"}
        assert set(cat.t) == {"pais/UY", "departamento/01", "region/interior"}, anio
        assert {"pais/UY", "departamento/01", "region/interior"} <= set(d[~d.indicador.str.contains("__")].t)
        sin_nombres = {k: v for k, v in e["filas_de_establecimiento"].items() if k != "nombres"}
        with pytest.raises(mec.ErrorAnuario, match="fila desconocida"):
            mec.parsear_cuadro(XLSX[anio], cod, anio, e["mapeo"][anio], "A", (), None, (), sin_nombres)


def test_241_ii_7_1_1_2024_valores():
    """#241: valores del archivo 2024. Durazno es el total publicado (282, solo UTEC), aunque debajo traiga UdelaR 29."""
    c = cuadro("II-7.1.1", 2024)
    assert valor(c, "edu_ii_7_1_1_ingreso_total", "pais/UY") == 47229
    assert valor(c, "edu_ii_7_1_1_ingreso_total__privado", "departamento/01") == 5192
    assert valor(c, "edu_ii_7_1_1_ingreso_total__publico", "region/interior") == 7261
    assert valor(c, "edu_ii_7_1_1_ingreso_total", "departamento/06") == 282
    assert mec.territorio_de_fila("TOTAL PAÍS") == mec.PAIS


def test_241_publico_privado_fuera_de_lugar_frena():
    """#241 (revisión): PÚBLICO/PRIVADO solo cuelgan del país, Montevideo o el Interior. Bajo una fila salteada que no
    trae los suyos (sin `con_categorias`, el PÚBLICO de «MONTEVIDEO Y RESTO DEL PAÍS» de 2024) frena (AC-E8)."""
    e = REG["cuadros"]["II-7.1.1"]
    regla = {k: v for k, v in e["filas_de_establecimiento"].items() if k != "con_categorias"}
    with pytest.raises(mec.ErrorAnuario, match="no está bajo el país, Montevideo ni el Interior"):
        mec.parsear_cuadro(XLSX[2024], "II-7.1.1", 2024, e["mapeo"][2024], "A", (), None, (), regla)


def test_255_un_conteo_como_texto_con_llamada_se_lee_con_separador_de_miles():
    """#255: «229.839*» (II-7.2.1 de 2024) es 229.839 con una llamada de nota. Sin la llamada, «7.466» sigue siendo
    decimal; y una celda así antes frenaba la carga, así que no cambia nada ya cargado."""
    assert mec.numero("229.839*") == 229839 and mec.numero("1.226.659 **") == 1226659
    assert mec.numero("7.466") == 7.466 and mec.numero("1.2*") is None and mec.numero("229.83*") is None


def test_255_grado_por_institucion_con_el_mismo_id_entre_anios():
    """#255 (mantenedor en #242): en II-7.2.1–3 se cargan el TOTAL y las instituciones, a nivel país. «TOTAL UDELAR»
    (2023) y «UdelaR» (2024) son la misma categoría (`rotulos_de_fila`, AC-E13), y «TOTAL UNIVERSIDADES PÚBLICAS» es el
    total del cuadro: no abre un grupo. Servicios, departamentos y carreras no se cargan (AC-E20: solo el país)."""
    for anio, udelar, total in ((2023, 227903, 230825), (2024, 226659, 229839)):
        c = cuadro("II-7.2.1", anio)
        assert set(c.datos.territorio_id) == {mec.PAIS}
        assert {i.split("__")[1] for i in c.datos.indicador} == {"total", "udelar", "utec"}, anio
        assert valor(c, "edu_ii_7_2_1_matricula_total__udelar", "pais/UY") == udelar  # 2024: «226.659*»
        assert valor(c, "edu_ii_7_2_1_matricula_total__total", "pais/UY") == total
    c = cuadro("II-7.2.2", 2024)
    assert {i.split("__")[1] for i in c.datos.indicador} == {"total", "ucu", "universidad_ort_uruguay", "universidad_de_montevideo",
                                                             "universidad_de_la_empresa", "universidad_claeh"}
    assert not any("columna" in i for i in c.datos.indicador)  # AB, AE, AF: números sueltos fuera del cuadro (omitir)
    c = cuadro("II-7.2.3", 2023)
    assert valor(c, "edu_ii_7_2_3_ingreso_total__total", "pais/UY") == 346


def test_255_sin_la_regla_de_rotulos_total_udelar_abre_un_grupo():
    """#255: sin `rotulos_de_fila`, «TOTAL UDELAR» abre un grupo y la UdelaR de 2023 no tendría el id de la de 2024."""
    e = REG["cuadros"]["II-7.2.1"]
    c = mec.parsear_cuadro(XLSX[2023], "II-7.2.1", 2023, e["mapeo"][2023], "C", (), None, ["TOTAL UDELAR", "UNIVERSIDAD TEC"])
    assert "edu_ii_7_2_1_matricula_total__udelar" not in set(c.datos.indicador)


def test_255_la_carrera_notariado_no_es_una_nota():
    """#255 (revisión): una fila que empieza con «Nota» de «Notariado» (una carrera de II-7.2.1 y II-7.2.2) no es el pie
    del cuadro: no llega a las notas (AC-E12). «Nota:» y «Notas UdelaR:» siguen siéndolo."""
    for cod in ("II-7.2.1", "II-7.2.2"):
        c = cuadro(cod, 2024)
        assert not any(p.startswith("Notariado") for p in c.pie), cod
    assert any(p.startswith("Notas UdelaR") for p in cuadro("II-7.2.1", 2024).pie)


def test_268_origen_por_institucion_y_medida_a_nivel_pais():
    """#268: en II-7.2.4 las filas «Ingresados Grado»… se repiten bajo cada institución: la categoría es «institución/
    medida» (`grupos_por_fila`; la primera, UDELAR, está encima de la primera fila con datos). El origen (Montevideo,
    Interior…) son columnas: todo va al país (AC-E20), nunca a un departamento. «na.» (no aplica) no es un dato."""
    c = cuadro("II-7.2.4", 2024)
    assert set(c.datos.territorio_id) == {mec.PAIS}
    assert valor(c, "edu_ii_7_2_4_total__ucu_ingresados_grado", "pais/UY") == 1694
    assert valor(c, "edu_ii_7_2_4_origen_de_los_estudiantes_montevideo__ucu_ingresados_grado", "pais/UY") == 1010
    assert valor(c, "edu_ii_7_2_4_total__udelar_ingresados_grado", "pais/UY") == 39821
    assert mec.NO_DATO.match("na.") and not mec.NO_DATO.match("na")


def test_268_un_conteo_con_decimales_no_se_carga_en_un_cuadro_solo_enteros():
    """#268 (mantenedor en #243): la matrícula de grado de la UdelaR de 2024 dice 226.658,659 (y su origen viene con
    decimales todos los años): con `solo_enteros` no se carga, cuenta como sin dato y deja un aviso."""
    c = cuadro("II-7.2.4", 2024)
    assert "edu_ii_7_2_4_total__udelar_matricula_grado" not in set(c.datos.indicador)
    assert ("edu_ii_7_2_4_total__udelar_matricula_grado", mec.PAIS, "2024") in c.sin_dato_claves
    assert any("no es un entero" in a for a in c.avisos)
    # los enteros de las demás instituciones se cargan. (La tolerancia a un error de coma flotante, 2021:
    # 40892.00000000001 = 40.892, no está en los fixtures 2023–2024: la prueba la carga completa.)
    assert valor(cuadro("II-7.2.4", 2023), "edu_ii_7_2_4_total__ucu_ingresados_grado", "pais/UY") > 0


def test_269_la_serie_por_institucion_de_ii_7_2_8():
    """#269 (mantenedor en #243): II-7.2.8 en `pais/UY` × año lectivo, una fila por institución; «n/c» y «nc.» no son
    datos (AC-E11); los pies van aparte (AC-E12); el último año del título tiene que ser el del archivo (AC-E10)."""
    d = mec.parsear_serie_instituciones(XLSX[2024], 2024)
    assert set(d.territorio_id) == {mec.PAIS} and not d.duplicated(["indicador", "periodo"]).any()
    v = d.set_index(["indicador", "periodo"]).valor
    assert v["edu_ii_7_2_8_matricula__udelar", "2024"] == 226659 and v["edu_ii_7_2_8_matricula__univ_ort_uruguay", "2000"] == 3445
    assert ("edu_ii_7_2_8_matricula__escuela_naval", "2024") not in v.index  # «n/c»
    assert ("edu_ii_7_2_8_matricula__escuela_de_guerra_naval", "2023") not in v.index  # «nc.»
    assert ("escuela_de_guerra_naval", "2023") in d.attrs["no_corresponde"] and ("univ_claeh", "2000") in d.attrs["no_corresponde"]
    assert any(p.startswith("UdelaR: Hasta el 2017") for p in d.attrs["pie"])
    with pytest.raises(mec.ErrorAnuario, match="AC-E10"):
        mec.parsear_serie_instituciones(XLSX[2024], 2023)


def test_256_posgrado_por_institucion_con_el_mismo_id_entre_anios():
    """#256 (mantenedor en #242): en II-7.2.5–7 se cargan el TOTAL y las instituciones, a nivel país; servicios,
    departamentos y carreras no (AC-E20). «UCU$» no alcanza a la «UCU BUSSINESS SCHOOL», que es de la UCU. En II-7.2.7
    los nombres que cambian entre años se leen con el de 2024 (AC-E13: un id por institución)."""
    for anio in (2023, 2024):
        c = cuadro("II-7.2.5", anio)
        assert set(c.datos.territorio_id) == {mec.PAIS}
        assert {i.split("__")[1] for i in c.datos.indicador} == {"total", "udelar", "utec"}, anio
    c = cuadro("II-7.2.5", 2024)
    assert valor(c, "edu_ii_7_2_5_ingreso_total__total", "pais/UY") == 2783
    assert valor(c, "edu_ii_7_2_5_matricula_total__utec", "pais/UY") == 356  # la columna E, sin rótulo en el archivo
    c = cuadro("II-7.2.6", 2024)
    assert {i.split("__")[1] for i in c.datos.indicador} == {"total", "ucu", "universidad_ort_uruguay", "universidad_de_montevideo",
                                                             "universidad_de_la_empresa", "universidad_claeh"}
    assert valor(c, "edu_ii_7_2_6_matricula_total__ucu", "pais/UY") == 1441
    c = cuadro("II-7.2.7", 2024)
    assert {i.split("__")[1] for i in c.datos.indicador} == {
        "total", "apu_instituto_universitario_de_postgrado_en_psicoanalisis_iupp",
        "instituto_universitario_centro_de_estudio_y_diagnostico_de_las_disgnancias_del_uruguay_iuceddu",
        "centro_de_altos_estudios_nacionales_calen", "instituto_de_perfeccionamiento_y_estudios_superiores_ipes", "flacso",
        "inst_univ_francisco_de_asis", "centro_uno", "inst_univ_asociacion_cristiana_de_jovenes", "cediiap", "imes",
        "escuela_de_guerra_naval", "audepp"}
    for cod in ("II-7.2.6", "II-7.2.7"):
        assert set(cuadro(cod, 2024).datos.territorio_id) == {mec.PAIS}, cod
    assert valor(c, "edu_ii_7_2_7_matricula_total__total", "pais/UY") == 407
    assert valor(c, "edu_ii_7_2_7_ingreso_total__flacso", "pais/UY") == 110
    instituciones_2023 = {i.split("__")[1] for i in cuadro("II-7.2.7", 2023).datos.indicador}
    assert "apu_instituto_universitario_de_postgrado_en_psicoanalisis_iupp" in instituciones_2023


def test_256_un_rotulo_con_signo_pesos_se_compara_entero():
    """#256: «UCU$» en `solo_filas` toma solo la fila «UCU»; sin el «$», «UCU BUSSINESS SCHOOL» sería otra categoría."""
    e = REG["cuadros"]["II-7.2.6"]
    c = mec.parsear_cuadro(XLSX[2024], "II-7.2.6", 2024, e["mapeo"][2024], "C", (), None, ["UCU"])
    assert "edu_ii_7_2_6_ingreso_total__ucu_bussiness_school" in set(c.datos.indicador)
    c = mec.parsear_cuadro(XLSX[2024], "II-7.2.6", 2024, e["mapeo"][2024], "C", (), None, ["UCU$"])
    assert "edu_ii_7_2_6_ingreso_total__ucu_bussiness_school" not in set(c.datos.indicador)
    assert "edu_ii_7_2_6_ingreso_total__ucu" in set(c.datos.indicador)


def test_257_personal_universitario_por_institucion():
    """#257 (mantenedor en #242): en II-7.3.1 se cargan el TOTAL y cada institución, por carga horaria y sexo, a nivel
    país. Las filas de función y los subtotales por sector no se cargan: «Total Personal Docente» y los «TOTAL …» de
    sector no abren un grupo (`rotulos_de_fila`), y «TOTAL UDELAR DOCENTE Y NO DOCENTE*» es la UdelaR."""
    c = cuadro("II-7.3.1", 2024)
    assert set(c.datos.territorio_id) == {mec.PAIS}
    cats = {i.split("__")[1] for i in c.datos.indicador}
    assert "udelar" in cats and "flacso" in cats and "ucu" in cats
    assert not any(x.startswith(("personal", "subtotal", "docente", "no_desagregable")) for x in cats)
    assert valor(c, "edu_ii_7_3_1_carga_horaria_semanal_total__udelar", "pais/UY") == 18056
    assert valor(c, "edu_ii_7_3_1_carga_horaria_semanal_19_y_sexo_m__ucu", "pais/UY") == 1154
    c = cuadro("II-7.3.1", 2023)
    assert "total" not in {i.split("__")[1] for i in c.datos.indicador}  # 2023 y 2024 no publican el total del cuadro


def test_283_el_total_de_2024_de_ii_2_2_17_no_sigue_la_serie_del_total():
    """#283: el TOTAL de 2024 (solo la pública, 39.727) queda en `…_solo_publica_total`; el de 2023 (con la privada de
    2020, 47.053) sigue en `…_total`. Así la serie del TOTAL no muestra una caída que es un cambio de alcance."""
    c = cuadro("II-2.2.17", 2024)
    assert valor(c, "edu_ii_2_2_17_solo_publica_total", "pais/UY") == 39727 == valor(c, "edu_ii_2_2_17_publica_total", "pais/UY")
    assert "edu_ii_2_2_17_total" not in set(c.datos.indicador)
    assert valor(cuadro("II-2.2.17", 2023), "edu_ii_2_2_17_total", "pais/UY") == 47053


# ---------------------------------------------------------------- #298: educación técnica para jóvenes y adultos (II-8.1.1–4)

def test_298_ii_8_1_1_el_sexo_de_2024_se_carga_invertido():
    """#298 (mantenedor, opción c): en 2024 el archivo rotula «Mujer | Varón» al revés. Ascensos M. Mercante: 95, de
    los que el archivo rotula 90 «Mujer»; en 2023 los 55 son varones con los rótulos bien puestos."""
    c24, c23 = cuadro("II-8.1.1", 2024), cuadro("II-8.1.1", 2023)
    i = "edu_ii_8_1_1_total_sexo_{}__ascensos_m_mercante"
    assert (valor(c24, i.format("varon"), "pais/UY"), valor(c24, i.format("mujer"), "pais/UY")) == (90, 5)
    assert (valor(c23, i.format("varon"), "pais/UY"), valor(c23, i.format("mujer"), "pais/UY")) == (55, 0)
    m = "edu_ii_8_1_1_grandes_areas_montevideo_sexo_{}__total"
    assert (valor(c24, m.format("v"), "pais/UY"), valor(c24, m.format("m"), "pais/UY")) == (1062, 954)
    reg = {x["col"]: x for x in REG["cuadros"]["II-8.1.1"]["mapeo"][2024]}
    assert all(reg[col]["comprobado"].startswith("renombre a mano") for col in "DEGHJK")


def test_298_ii_8_1_1_la_columna_vacia_bajo_total_no_es_dato():
    """#298: B es un separador vacío bajo «TOTAL»; el total es C (= varones + mujeres) y no hay celdas «sin dato»."""
    for anio in (2023, 2024):
        c = cuadro("II-8.1.1", anio)
        assert c.sin_dato == 0 and not c.datos.indicador.str.startswith("edu_ii_8_1_1_total_total").any()
        d = c.datos.set_index("indicador").valor
        for cat in ("total", "capacitacion_profesional_inicial", "proyectos"):
            assert d[f"edu_ii_8_1_1_total_sexo_total__{cat}"] == d[f"edu_ii_8_1_1_total_sexo_varon__{cat}"] + d[f"edu_ii_8_1_1_total_sexo_mujer__{cat}"]
    assert valor(cuadro("II-8.1.1", 2024), "edu_ii_8_1_1_total_sexo_total__total", "pais/UY") == 3291


def test_298_ii_8_1_2_las_edades_de_2020_escritas_distinto_van_al_mismo_id():
    """#298 (AC-E13): «18años», «19años» y «30 años y más» de 2020 son las mismas edades que 2021–2024; «20 a 24 años»
    es otro tramo y queda aparte."""
    m = REG["cuadros"]["II-8.1.2"]["mapeo"]
    ids = {a: {x["id"] for x in m[a]} for a in (2020, 2021, 2024)}
    for edad in ("18_anos", "19_anos", "30_y_mas_anos"):
        assert all(f"edu_ii_8_1_2_{edad}" in ids[a] for a in ids)
    assert "edu_ii_8_1_2_20_a_24_anos" in ids[2020] and "edu_ii_8_1_2_20_a_24_anos" not in ids[2021] | ids[2024]
    assert "edu_ii_8_1_2_30_anos_y_mas" not in ids[2020] | ids[2021] | ids[2024]


def test_298_ii_8_1_3_por_departamento():
    """#298 (AC-E8, AC-E11): tipo A, país, Montevideo, Interior y departamentos. Treinta y Tres 2024 está vacío: no se
    carga y cuenta como sin dato."""
    c = cuadro("II-8.1.3", 2024)
    assert c.sin_dato == 1 and len(c.datos) == 20
    assert valor(c, "edu_ii_8_1_3_total", "pais/UY") == 3291 and valor(c, "edu_ii_8_1_3_total", "region/interior") == 1275
    assert valor(c, "edu_ii_8_1_3_total", "departamento/01") == 2016
    assert not (c.datos.territorio_id == mec.tid("departamento", "19")).any()
    d = c.datos[c.datos.territorio_id.str.contains("/departamento/") & (c.datos.territorio_id != mec.tid("departamento", "01"))]
    assert d.valor.sum() == 1275  # los departamentos del Interior suman el Interior


def test_298_ii_8_1_4_los_titulos_de_grupo_no_son_datos_ni_notas():
    """#298 (AC-E12, AC-E19): las filas de grupo («INDUSTRIA», «PERIODISMO Y COMUNICACIÓN») no son categorías ni van al
    pie; los sectores suman el TOTAL."""
    for anio in (2023, 2024):
        c = cuadro("II-8.1.4", anio)
        assert not any("COMUNICACIÓN" in p and not p.startswith("Nota") for p in c.pie), c.pie
        assert any(p.startswith("Nota: El presente cuadro") for p in c.pie)
        d = c.datos.set_index("indicador").valor
        assert not any(k.endswith(("__industria", "__periodismo_y_comunicacion", "__servicios")) for k in d.index)
        assert d.drop("edu_ii_8_1_4_total__total").sum() == d["edu_ii_8_1_4_total__total"]


# ---------------------------------------------------------------- #299: CECAP (II-8.1.5, II-8.1.6, II-8.2.1)

def test_299_cecap_solo_los_territorios():
    """#299 (mantenedor): país, Montevideo, Interior y departamentos (AC-E8, AC-E20); ni centros ni edades. La fila
    «Montevideo» (centro) no es el departamento: MONTEVIDEO = 471, el centro 393. «Cerro Largo (Melo)» es Cerro Largo."""
    c = cuadro("II-8.1.5", 2023)
    i = "edu_ii_8_1_5_ingresados_{}"
    assert valor(c, i.format("total"), "pais/UY") == 1552 == valor(c, i.format("sexo_v"), "pais/UY") + 652  # AC-E19
    assert valor(c, i.format("total"), "departamento/01") == 471 and valor(c, i.format("total"), "region/interior") == 1081
    assert valor(c, i.format("total"), "departamento/03") == 253
    assert (c.datos.territorio_id == mec.tid("departamento", "04")).any()  # Cerro Largo (Melo)
    assert c.datos.territorio_id.str.split("/").str[1].isin(["pais", "departamento", "region"]).all()
    assert c.datos.groupby(["indicador", "territorio_id"]).size().max() == 1
    d = c.datos[(c.datos.indicador == i.format("total")) & c.datos.territorio_id.str.contains("/departamento/")
                & (c.datos.territorio_id != mec.tid("departamento", "01"))]
    assert d.valor.sum() == 1081  # los departamentos del Interior suman el Interior (AC-E17)
    # Las tres «TOTAL» son de INGRESADOS, MATRICULADOS y EGRESADOS (repetidas: derecha)
    assert valor(c, "edu_ii_8_1_5_matriculados_total", "pais/UY") == 4083
    assert valor(c, "edu_ii_8_1_5_egresados_total", "pais/UY") == 522


def test_299_ii_8_1_6_filas_separadoras_y_definiciones():
    """#299: las filas sin rótulo con ceros entre departamentos no son datos; las definiciones van al pie (AC-E12)."""
    for anio in (2023, 2024):
        c = cuadro("II-8.1.6", anio)
        assert c.datos.groupby(["indicador", "territorio_id"]).size().max() == 1
        assert any(p.startswith("Desvinculados: Todos los individuos") for p in c.pie)
    c = cuadro("II-8.1.6", 2023)
    assert valor(c, "edu_ii_8_1_6_desvinculados_total", "pais/UY") == 592
    assert valor(c, "edu_ii_8_1_6_egreso_anticipado_total", "departamento/01") == 32


def test_299_ii_8_2_1_solo_el_total_de_docentes_y_rio_negro_por_centro_no_se_carga():
    """#299 (mantenedor): el total, y el sexo donde se publica (2020–2022; en 2023–2024 es «s/d»: la serie por sexo
    termina en 2022). Río Negro solo por centro (Fray Bentos, Young), sin total del departamento: no se carga."""
    m = {a: {x["id"] for x in REG["cuadros"]["II-8.2.1"]["mapeo"][a] if not x.get("omitir")} for a in (2022, 2023)}
    assert "edu_ii_8_2_1_docentes_sexo_v" in m[2022] and "edu_ii_8_2_1_docentes_sexo_v" not in m[2023]
    for anio in (2023, 2024):
        c = cuadro("II-8.2.1", anio)
        assert set(c.datos.indicador) == {"edu_ii_8_2_1_total_docentes"}  # 2023–2024: el sexo es «s/d»
        assert not (c.datos.territorio_id == mec.tid("departamento", "12")).any()
    assert valor(cuadro("II-8.2.1", 2023), "edu_ii_8_2_1_total_docentes", "pais/UY") == 344
    h = MANUAL["huecos"]["II-8.2.1"][2023]
    assert "departamento/12" in h["territorios"] and "Fray Bentos" in h["motivo"]


def test_299_un_centro_nuevo_o_una_fila_sin_rotulo_con_datos_frenan():
    """#299 (AC-E8): un centro que no está en el registro frena, y una fila sin rótulo se saltea solo si son ceros."""
    e = REG["cuadros"]["II-8.1.6"]
    est = e["filas_de_establecimiento"]
    sin_centro = {**est, "nombres": [n for n in est["nombres"] if n != "Barros Blancos"]}
    with pytest.raises(mec.ErrorAnuario, match="fila desconocida «Barros Blancos»"):
        mec.parsear_cuadro(XLSX[2023], "II-8.1.6", 2023, e["mapeo"][2023], "A", (), None, (), sin_centro)
    original = mec.celdas_de

    def con_un_numero(xlsx, hoja, sin_rotulo=None):  # la fila separadora 29 (sin rótulo, ceros en B y E) con un 7
        celdas, combinadas = original(xlsx, hoja, sin_rotulo)
        return {**celdas, (29, 2): 7.0}, combinadas
    try:
        mec.celdas_de = con_un_numero
        with pytest.raises(mec.ErrorAnuario, match="fila desconocida «»"):
            cuadro("II-8.1.6", 2023)
    finally:
        mec.celdas_de = original


# ---------------------------------------------------------------- #300: otras instituciones (II-8.1.7, II-8.3.1, II-8.4.1–3)

def test_300_ii_8_1_7_el_total_y_las_instituciones_suman():
    """#300 (mantenedor): el TOTAL y las instituciones, sin los cursos; las instituciones suman el TOTAL (AC-E19). El IPES
    de 2024, con su nombre completo, conserva el id (AC-E13)."""
    c = cuadro("II-8.1.7", 2024)
    d = c.datos.set_index("indicador").valor
    inst = d[d.index.str.startswith("edu_ii_8_1_7_ingresados_total__") & ~d.index.str.endswith("__total")]
    assert d["edu_ii_8_1_7_ingresados_total__total"] == 6488 == inst.sum()
    assert "edu_ii_8_1_7_ingresados_total__ipes" in d.index and "edu_ii_8_1_7_ingresados_total__ucu" in d.index
    assert not any("diploma" in i or "taller" in i for i in d.index)  # los cursos no se cargan
    # 2023: el TOTAL incluye instituciones que no publican el sexo (excepción de AC-E19 con su motivo)
    assert valor(cuadro("II-8.1.7", 2023), "edu_ii_8_1_7_ingresados_total__total", "pais/UY") == 10423
    assert "no publican el sexo" in MANUAL["controles_excepciones"]["AC-E19"]["II-8.1.7"][2023]["motivo"]


def test_300_solo_el_total_de_cada_cuadro():
    """#300 (mantenedor): de II-8.3.1, II-8.4.1–3 solo el total (no las áreas de conocimiento)."""
    for cod, anio, ind, esperado in [("II-8.3.1", 2024, "edu_ii_8_3_1_cursos_cantidad__total", 87),
                                     ("II-8.4.1", 2024, "edu_ii_8_4_1_total__total", 10046),
                                     ("II-8.4.2", 2023, "edu_ii_8_4_2_ingreso_total__total", 353),
                                     ("II-8.4.3", 2024, "edu_ii_8_4_3_total__total", 2762)]:
        c = cuadro(cod, anio)
        assert valor(c, ind, "pais/UY") == esperado
        assert set(c.datos.indicador.str.split("__").str[1]) == {"total"}, cod
    # «SD» (sin dato de sexo) entra en el desglose: V + M + SD = total (AC-E19)
    d = cuadro("II-8.4.3", 2024).datos.set_index("indicador").valor
    assert d["edu_ii_8_4_3_matricula_sexo_v__total"] + d["edu_ii_8_4_3_matricula_sexo_m__total"] \
        + d["edu_ii_8_4_3_matricula_sexo_sd__total"] == d["edu_ii_8_4_3_total__total"]


def test_300_el_relevamiento_2020_2022_es_otro_concepto():
    """#300 (AC-E13): II-8.4.1 y II-8.4.2 de 2020–2022 (relevamiento de educación no formal) van con ids propios, distintos
    de los cursos de 2023–2024; en 2020 «M | F» es varón y mujer."""
    for cod in ("II-8.4.1", "II-8.4.2"):
        m = REG["cuadros"][cod]["mapeo"]
        viejos = {x["id"] for a in (2020, 2021, 2022) for x in m[a]}
        nuevos = {x["id"] for a in (2023, 2024) for x in m[a]}
        assert not viejos & nuevos and all("relevamiento_no_formal" in i for i in viejos)
    m20 = {x["col"]: x["id"] for x in REG["cuadros"]["II-8.4.1"]["mapeo"][2020]}
    assert m20["C"].endswith("matricula_sexo_v") and m20["D"].endswith("matricula_sexo_m")
    assert MANUAL["rotulos_de_fila"]["II-8.4.2"]["MONTEVIDEO"] == "TOTAL MONTEVIDEO"


# ---------------------------------------------------------------- #327: II-8.4.4, la fila del total sin rótulo

def test_327_la_fila_del_total_sin_rotulo_es_dato_y_no_encabezado():
    """#327 (`filas_sin_rotulo`): en II-8.4.4 2024 la fila 9 (el total) no tiene rótulo; sin la regla se lee como parte
    del encabezado («INGRESO/SEXO/V/23»). Con la regla, rutas limpias y solo el total (mantenedor, #300)."""
    e = REG["cuadros"]["II-8.4.4"]
    assert e["filas_sin_rotulo"] == {2024: {9: "TOTAL"}}
    assert {x["ruta"] for x in e["mapeo"][2024]} >= {"INGRESO/SEXO/V", "MATRÍCULA/SEXO/M", "EGRESO/SEXO/M"}
    c = cuadro("II-8.4.4", 2024)
    d = c.datos.set_index("indicador").valor
    assert set(d.index.str.split("__").str[1]) == {"total"}
    assert (d["edu_ii_8_4_4_ingreso_total__total"], d["edu_ii_8_4_4_matricula_total__total"],
            d["edu_ii_8_4_4_egreso_total__total"]) == (78, 210, 20)
    for g, total in (("ingreso", 78), ("matricula", 210), ("egreso", 20)):  # AC-E19
        assert d[f"edu_ii_8_4_4_{g}_sexo_v__total"] + d[f"edu_ii_8_4_4_{g}_sexo_m__total"] == total
    # sin la regla, el encabezado arrastra los números del total
    sin = mec.estructura(*mec.celdas_de(XLSX[2024], mec.hoja_del_cuadro(XLSX[2024], "II-8.4.4")), "II-8.4.4")
    assert any(r.endswith("/23") for r in sin.rutas.values())


def test_327_una_fila_sin_rotulo_que_ya_tiene_rotulo_frena():
    with pytest.raises(mec.ErrorAnuario, match="ya tiene rótulo"):
        mec.celdas_de(XLSX[2024], mec.hoja_del_cuadro(XLSX[2024], "II-8.4.4"), {10: "TOTAL"})
    with pytest.raises(mec.ErrorAnuario, match="no tiene datos"):
        mec.celdas_de(XLSX[2024], mec.hoja_del_cuadro(XLSX[2024], "II-8.4.4"), {3: "TOTAL"})
