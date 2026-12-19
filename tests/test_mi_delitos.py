"""F5.5 (#309): conteos anuales de delitos del MI (AC-C6, AC-C9–AC-C13, AC-C20)."""

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

import mi_delitos as md
import pandas as pd
import pytest

from comun.registro import RAIZ

FIX = RAIZ / "tests" / "fixtures" / "mi_delitos"
LM = dt.datetime(2026, 10, 20, 18, 5)  # last_modified de la captura del 2026-10-20 (datos al 30/09/2026)
HOM = md.Archivo(FIX / "homicidios_dolosos_consumados.csv", dt.datetime(2026, 10, 19, 19, 3))
OTROS = md.Archivo(FIX / "otros-delitos-2.csv", LM)
SECC = md.codigos_de_seccional((FIX / "seccionalespoliciales-kml.kml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def conteos():
    return md.contar(HOM, OTROS, SECC)


def valor(obs, indicador, territorio, anio):
    s = obs[(obs.indicador == indicador) & (obs.territorio_id == territorio) & (obs.periodo == str(anio))].valor
    assert len(s) == 1, (indicador, territorio, anio, len(s))
    return s.iloc[0]


def csv_de(tmp_path, original, filtro=None, cambio=None):
    """Copia de un fixture con algunas filas cambiadas o quitadas (texto, para no tocar el formato)."""
    lineas = original.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    cuerpo = [cambio(x) if cambio else x for x in lineas[1:] if not filtro or filtro(x)]
    destino = tmp_path / original.name
    destino.write_text(lineas[0] + "".join(cuerpo), encoding="utf-8")
    return destino


def test_codigos_de_la_capa_del_fixture():
    assert SECC == {"0110", "0116", "0328", "1001", "1101", "1801"}


# AC-C10
def test_solo_anios_completos(conteos):
    assert conteos.anios == list(range(2013, 2026))
    assert set(conteos.obs.periodo) <= {str(a) for a in range(2013, 2026)} and "2026" not in set(conteos.obs.periodo)


@pytest.mark.parametrize("ultima, lm, ultimo_cargado", [
    (dt.date(2025, 12, 31), dt.datetime(2026, 1, 15), 2025),   # cerró diciembre y se publicó después
    (dt.date(2025, 12, 31), dt.datetime(2025, 12, 31, 23), 2024),  # publicado el mismo 31/12: todavía no
    (dt.date(2025, 11, 30), dt.datetime(2026, 2, 1), 2024),    # le falta diciembre
])
def test_regla_del_anio_completo(ultima, lm, ultimo_cargado):
    assert md.anios_completos(2013, ultima, lm)[-1] == ultimo_cargado
    assert md.anios_completos(1900, ultima, lm)[0] == 2013  # una fecha errónea no agrega años


# AC-C9
def test_periodos_anuales(conteos):
    o = conteos.obs
    assert set(o.tipo_periodo) == {"anio"} and not o.es_estimado.any()
    fila = o[o.periodo == "2024"].iloc[0]
    assert (fila.periodo_inicio, fila.periodo_fin) == (dt.date(2024, 1, 1), dt.date(2024, 12, 31))
    assert conteos.advertencias == []


def test_anio_distinto_de_fecha_es_advertencia(tmp_path):
    cambiado = csv_de(tmp_path, OTROS.path, cambio=lambda x: x.replace(";01.01.2013;2013;", ";01.01.2013;2014;"))
    c = md.contar_archivo(md.Archivo(cambiado, LM), False, SECC, md.barrios_ine())
    assert len(c.advertencias) == 1 and "filas con AÑO distinto" in c.advertencias[0]


# AC-C11
def test_indicadores_y_tentativas(conteos):
    ind = md.indicadores()
    assert list(ind.codigo) == [*md.INDICADORES, md.HOMICIDIOS_CARCELES] and not ind.es_derivado.any()
    assert ind.nota.str.startswith(md.NOTA).all() and "agregado por el observatorio a partir de los registros del mi" in md.NOTA.lower()
    assert dict(zip(ind.codigo, ind.unidad))["crim_homicidios"] == "víctimas"
    filas = pd.read_csv(OTROS.path, sep=";", encoding="utf-8-sig", dtype=str)
    filas = filas[filas["AÑO"].astype(int) <= 2025]
    o = conteos.obs
    for delito, codigo in md.POR_DELITO.items():
        esperado = (filas.DELITO == delito).sum()  # con tentativas (TENTATIVA = SI)
        assert o[(o.indicador == codigo) & (o.territorio_id == md.PAIS)].valor.sum() == esperado, delito


def test_un_delito_desconocido_frena(tmp_path):
    cambiado = csv_de(tmp_path, OTROS.path, cambio=lambda x: x.replace(";ABIGEATO;", ";ESTAFA;"))
    with pytest.raises(md.ErrorDelitos, match="ESTAFA"):
        md.contar_archivo(md.Archivo(cambiado, LM), False, SECC, md.barrios_ine())


# AC-C12
def test_pais_incluye_carceles_y_ningun_departamento_las_tiene(conteos):
    o = conteos.obs
    h = pd.read_csv(HOM.path, dtype=str)
    h = h[h["AÑO"].astype(int) <= 2025]
    for anio in (2021, 2024, 2025):
        total = (h["AÑO"] == str(anio)).sum()
        carceles = ((h["AÑO"] == str(anio)) & (h.DEPARTAMENTO == md.CARCELES)).sum()
        assert valor(o, "crim_homicidios", md.PAIS, anio) == total
        deptos = o[(o.indicador == "crim_homicidios") & o.territorio_id.str.contains("/departamento/")
                   & (o.periodo == str(anio))].valor.sum()
        assert deptos == total - carceles
        assert valor(o, md.HOMICIDIOS_CARCELES, md.PAIS, anio) == carceles
    assert conteos.sin_seccional[md.CARCELES] > 0


def test_ac_c25_los_homicidios_en_carceles_son_un_valor_propio_del_pais(conteos):
    """#416: contados de sus filas, solo en el país, todos los años (0 donde no hay filas)."""
    o = conteos.obs[conteos.obs.indicador == md.HOMICIDIOS_CARCELES].set_index("periodo")
    assert set(o.territorio_id) == {md.PAIS} and o.index.is_unique and not o.es_estimado.any()
    h = pd.read_csv(HOM.path, dtype=str)
    filas = h[h.DEPARTAMENTO == md.CARCELES]["AÑO"].value_counts()
    homicidios = conteos.obs[conteos.obs.indicador == "crim_homicidios"]
    assert sorted(o.index) == sorted(homicidios.periodo.unique())
    assert {a: int(v) for a, v in o.valor.items()} == {a: int(filas.get(a, 0)) for a in o.index}
    assert o.valor.sum() > 0 and (o.valor == 0).any()


def test_seccionales_por_departamento_y_numero(conteos):
    o = conteos.obs
    filas = pd.read_csv(OTROS.path, sep=";", encoding="utf-8-sig", dtype=str)
    esperado = ((filas.DEPTO == "MONTEVIDEO") & (filas.JURISDICCION == "SECCIONAL 10") & (filas["AÑO"] == "2025")
                & (filas.DELITO == "RAPIÑA")).sum()
    assert valor(o, "crim_rapinas", "MI-2025/seccional_policial/0110", 2025) == esperado
    # «SECCIONAL 1» es otra seccional en cada departamento: la clave es el par (departamento, número)
    for depto, codigo in (("MALDONADO", "1001"), ("PAYSANDU", "1101"), ("TACUAREMBO", "1801")):
        n = ((filas.DEPTO == depto) & (filas.JURISDICCION == "SECCIONAL 1") & (filas["AÑO"].astype(int) <= 2025)).sum()
        assert o[(o.territorio_id == f"MI-2025/seccional_policial/{codigo}")
                 & (o.indicador != "crim_homicidios")].valor.sum() == n > 0, depto
    secc = set(o[o.territorio_id.str.contains("seccional_policial")].territorio_id)
    assert secc == {f"MI-2025/seccional_policial/{c}" for c in SECC}


def test_filas_sin_seccional_se_cuentan_por_tipo(conteos):
    s = conteos.sin_seccional
    for tipo in ("PREFECTURA", "POLICÍA MARÍTIMA", "SIN CLASIFICAR", "SIN DATO", "seccional sin polígono (PAYSANDU 13)"):
        assert s.get(tipo, 0) > 0, tipo
    # Esas filas igual quedan en su departamento
    filas = pd.read_csv(OTROS.path, sep=";", encoding="utf-8-sig", dtype=str)
    pay = ((filas.DEPTO == "PAYSANDU") & (filas["AÑO"].astype(int) <= 2025)).sum()
    o = conteos.obs
    assert o[(o.territorio_id == "INE-2023/departamento/11") & (o.indicador != "crim_homicidios")].valor.sum() == pay


def test_barrios_de_montevideo(conteos):
    o = conteos.obs
    b = o[o.territorio_id.str.contains("/barrio_mvd/")]
    assert "crim_homicidios" not in set(b.indicador)  # homicidios no tiene barrio
    assert b.territorio_id.nunique() == 62 and "INE-2023/barrio_mvd/1000000" not in set(b.territorio_id)
    filas = pd.read_csv(OTROS.path, sep=";", encoding="utf-8-sig", dtype=str)
    mvd = filas[(filas.DEPTO == "MONTEVIDEO") & (filas["AÑO"].astype(int) <= 2025)]
    assert b.valor.sum() == (mvd.BARRIO_MONTEVIDEO != "SIN CLASIFICAR").sum()
    assert conteos.sin_barrio == {"SIN CLASIFICAR": (mvd.BARRIO_MONTEVIDEO == "SIN CLASIFICAR").sum()}


def test_un_barrio_o_departamento_desconocido_frena(tmp_path):
    # Aunque el nombre aparezca solo en el año incompleto (2026)
    cambiado = csv_de(tmp_path, OTROS.path, cambio=lambda x: x.replace(";POCITOS", ";NUEVO") if ".2026;" in x else x)
    with pytest.raises(md.ErrorDelitos, match="NUEVO"):
        md.contar_archivo(md.Archivo(cambiado, LM), False, SECC, md.barrios_ine())
    cambiado = csv_de(tmp_path, OTROS.path, cambio=lambda x: x.replace(";POCITOS", ";POCITOS NUEVO"))
    with pytest.raises(md.ErrorDelitos, match="POCITOS NUEVO"):
        md.contar_archivo(md.Archivo(cambiado, LM), False, SECC, md.barrios_ine())
    cambiado = csv_de(tmp_path, HOM.path, cambio=lambda x: x.replace('"FLORES"', '"FLORESTA"'))
    with pytest.raises(md.ErrorDelitos, match="FLORESTA"):
        md.contar_archivo(md.Archivo(cambiado, LM), True, SECC, md.barrios_ine())


# AC-C20
def test_cada_departamento_tiene_valor_cada_anio_y_cero_si_no_hay_casos(conteos):
    o = conteos.obs
    d = o[o.territorio_id.str.contains("/departamento/")]
    assert len(d) == len(md.INDICADORES) * 19 * len(conteos.anios)
    assert valor(o, "crim_abigeatos", "INE-2023/departamento/08", 2013) == 0  # Florida: no está en el fixture
    assert (o.valor >= 0).all()


# AC-C13 y AC-C6: archivo completo (captura del 2026-10-20)
MI_CRUDO = Path(os.environ.get("OBS_MI_CRUDO", RAIZ / "datos" / "crudo" / "mi_delitos"))
COMPLETO = os.environ.get("OBS_DATOS") == "completo"


def original(nombre):
    for p in (MI_CRUDO / nombre, MI_CRUDO / f"{nombre}.gz"):
        if p.exists():
            return p
    pytest.skip(f"Falta {nombre} en {MI_CRUDO} (lo baja F5.6; o definir OBS_MI_CRUDO)")


@pytest.fixture(scope="module")
def completo():
    if not COMPLETO:
        pytest.skip("corre con OBS_DATOS=completo")
    h, o = original("homicidios_dolosos_consumados.csv"), original("otros-delitos-2.csv")
    import yaml
    reg = yaml.safe_load((RAIZ / "fuentes" / "mi_delitos.yml").read_text(encoding="utf-8"))
    secc = md.codigos_de_seccional(original("seccionalespoliciales-kml.kml").read_text(encoding="utf-8"))
    lm = {r["nombre"]: dt.datetime.fromisoformat(r["last_modified"])
          for d in reg["ckan"].values() for r in d["recursos"]}
    return h, o, secc, lm


@pytest.mark.parametrize("indicador, territorio, anio, esperado", [
    ("crim_homicidios", md.PAIS, 2024, 383), ("crim_homicidios", md.PAIS, 2025, 376),
    ("crim_homicidios", "INE-2023/departamento/01", 2024, 233),
    ("crim_homicidios", "INE-2023/departamento/01", 2025, 211),
    ("crim_rapinas", md.PAIS, 2024, 17_492), ("crim_rapinas", md.PAIS, 2025, 15_656),
    ("crim_rapinas", "INE-2023/departamento/01", 2024, 14_093),
    ("crim_rapinas", "INE-2023/departamento/03", 2024, 1_912),
    ("crim_rapinas", "INE-2023/departamento/07", 2024, 8),
    ("crim_hurtos", md.PAIS, 2024, 109_425), ("crim_violencia_domestica", md.PAIS, 2025, 40_733),
    ("crim_lesiones", md.PAIS, 2025, 11_700), ("crim_abigeatos", md.PAIS, 2025, 977),
])
def test_valores_de_control_del_archivo_completo(completo, conteos_completos, indicador, territorio, anio, esperado):
    assert valor(conteos_completos.obs, indicador, territorio, anio) == esperado


@pytest.fixture(scope="module")
def conteos_completos(completo):
    h, o, secc, lm = completo
    return md.contar(md.Archivo(h, lm["Homicidios dolosos consumados"]),
                     md.Archivo(o, lm["Denuncias de otros delitos"]), secc)


def test_carceles_2024_solo_en_pais(conteos_completos):
    o = conteos_completos.obs
    deptos = o[(o.indicador == "crim_homicidios") & o.territorio_id.str.contains("/departamento/")
               & (o.periodo == "2024")].valor.sum()
    assert valor(o, "crim_homicidios", md.PAIS, 2024) - deptos == 16 == valor(o, md.HOMICIDIOS_CARCELES, md.PAIS, 2024)
    assert conteos_completos.anios == list(range(2013, 2026))


# El pico de memoria (MB) del proceso hijo, que este código imprime al final. En Linux, `ru_maxrss` sobrevive al
# `exec`: el hijo de pytest heredaba el RSS de pytest (4,3 GB en datos.yml, #440). `VmHWM` es solo del proceso.
# En macOS no hay /proc y `ru_maxrss` viene en bytes, no en KB.
IMPRIMIR_PICO_MB = """
import resource, sys
if sys.platform.startswith("linux"):
    kb = next(int(l.split()[1]) for l in open("/proc/self/status") if l.startswith("VmHWM:"))
    print(kb / 1024)
else:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(rss / 1024 ** 2 if sys.platform == "darwin" else rss / 1024)
"""


def pico_mb(codigo: str) -> float:
    """Corre `codigo` en un proceso nuevo y devuelve su pico de memoria en MB."""
    r = subprocess.run([sys.executable, "-c", codigo + IMPRIMIR_PICO_MB], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr
    return float(r.stdout.split()[-1])


def test_440_el_pico_es_del_proceso_hijo_y_no_de_pytest():
    """#440: con el proceso de pytest ocupando 300 MB, un hijo que no hace nada mide mucho menos que eso."""
    lastre = bytearray(300 * 1024 ** 2)
    lastre[::4096] = b"\x01" * len(range(0, len(lastre), 4096))  # tocar cada página para que cuente en el RSS
    assert pico_mb("pass") < 150
    del lastre


def test_memoria_menor_a_1_gb_con_el_archivo_completo(completo):
    """AC-C6: el pico de memoria (RSS máximo) de un proceso que cuenta los dos archivos."""
    h, o, secc, lm = completo
    codigo = (f"import datetime as dt, pathlib, sys; sys.path.insert(0, {str(RAIZ / 'pipeline')!r}); "
              f"import mi_delitos as md; "
              f"md.contar(md.Archivo(pathlib.Path({str(h)!r}), dt.datetime(2026, 10, 19)), "
              f"md.Archivo(pathlib.Path({str(o)!r}), dt.datetime(2026, 10, 20)), {set(secc)!r})")
    pico = pico_mb(codigo)
    assert pico < 1024, f"pico de memoria {pico:.0f} MB"
