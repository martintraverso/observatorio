"""F6.5a (#466): pobreza por departamento calculada en local con los microdatos de la ECH (AC-PB18…AC-PB21, AC-PB23).

Los microdatos no se versionan: los tests usan una base sintética y el archivo agregado de `fuentes/calculados/`.
"""

import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
_spec = importlib.util.spec_from_file_location("ech_microdatos_pobreza_calcular",
                                               RAIZ / "scripts" / "ech_microdatos_pobreza_calcular.py")
calc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(calc)
import recortar_fixtures_ine_pobreza as recortar  # noqa: E402

AGREGADO = RAIZ / "fuentes" / "calculados" / "ech_pobreza_departamentos_2025.csv"
META = {"url": "https://ejemplo/catalog/779", "sha256": "ab" * 32, "bajada": "2026-12-23"}


def base_sintetica(n_por_dpto: dict[int, int], prob: float = 0.2, semilla: int = 1) -> pd.DataFrame:
    """Personas como en la base del INE: un hogar por `ID`, `nper` = 1 el primero, marcas coherentes."""
    rng = np.random.default_rng(semilla)
    filas, hid = [], 0
    for dpto, n in n_por_dpto.items():
        for _ in range(n):
            hid += 1
            lp, li = 30000.0, 6000.0
            y = lp * (0.8 if rng.random() < prob else 1.5)
            if rng.random() < prob / 4:
                y = li * 0.5
            w = int(rng.integers(20, 60))
            for nper in range(1, int(rng.integers(1, 5)) + 1):
                filas.append({"ID": hid, "nper": nper, "dpto": dpto, "region": {1: 1, 2: 2}.get(dpto, 3), "W_ANO": w,
                              "YDA_SVL": y, "lp_17": lp, "li_17": li, "pobre17": int(y < lp), "indig17": int(y < li)})
    return pd.DataFrame(filas)


def test_ac_pb18_las_marcas_del_ine_se_recalculan_y_tienen_que_coincidir():
    p = base_sintetica({1: 50, 2: 50})
    h = calc.hogares(p)
    assert len(h) == p.ID.nunique() and (h.personas == p.groupby("ID").size()).all()
    roto = p.copy()
    roto.loc[roto.nper == 1, "pobre17"] = 1 - roto.loc[roto.nper == 1, "pobre17"]
    with pytest.raises(calc.MetodoDistinto, match="pobre17"):
        calc.hogares(roto)
    peso = p.copy()
    peso.loc[peso.nper == 2, "W_ANO"] += 1
    with pytest.raises(calc.MetodoDistinto, match="W_ANO"):
        calc.hogares(peso)


def test_ac_pb18_personas_es_la_media_de_las_personas_y_hogares_la_de_los_hogares():
    p = base_sintetica({1: 80})
    h = calc.hogares(p)
    personas = 100 * (p.pobre17 * p.W_ANO).sum() / p.W_ANO.sum()
    hogares = 100 * (h.pobre17 * h.W_ANO).sum() / h.W_ANO.sum()
    assert calc.incidencia(h, "pobreza", "personas")["valor"] == pytest.approx(personas)
    assert calc.incidencia(h, "pobreza", "hogares")["valor"] == pytest.approx(hogares)
    assert calc.incidencia(h, "pobreza", "hogares")["n_hogares"] == 80


def test_ac_pb19_publicados_son_los_cuadros_9_y_10_del_informe_2025():
    ts = recortar.tablas((RAIZ / "tests" / "fixtures" / "ine_pobreza" / "informe_pobreza_2025.html").read_bytes())
    margenes = [t for t in ts if t and t[0] == ["Región", "Estimación", "Margen de error al 95%"]]
    assert len(margenes) == 2  # Cuadro 9 (hogares) y Cuadro 10 (personas), en ese orden
    for unidad, t in zip(("hogares", "personas"), margenes):
        valores = [tuple(float(x.replace(",", ".")) for x in f[1:]) for f in t[1:6]]
        assert list(calc.PUBLICADOS[2025][unidad].values()) == valores


def test_ac_pb19_fuera_del_margen_no_se_escribe_nada(tmp_path, monkeypatch):
    p = base_sintetica({1: 60, 2: 60, 3: 60})
    csv = tmp_path / "base.csv"
    p.to_csv(csv, index=False)
    salida = tmp_path / "calculados"
    args = [str(csv), "--anio", "2025", "--bajada", "2026-12-23", "--url", "u", "--salida", str(salida)]
    assert calc.main(args) == 1 and not salida.exists()
    # con los publicados iguales a lo calculado, se escribe
    h = calc.hogares(p)
    iguales = {u: {t: (calc.incidencia(h[f(h)], "pobreza", u)["valor"], 0.1) for t, f in calc.REGIONES.items()}
               for u in calc.UNIDADES}
    monkeypatch.setitem(calc.PUBLICADOS, 2025, iguales)
    assert calc.main(args) == 0 and (salida / "ech_pobreza_departamentos_2025.csv").exists()
    # una región sin hogares en la base no se puede comparar
    with pytest.raises(ValueError, match="no tiene hogares de INE-2023/region/interior-menores"):
        calc.comparar(calc.hogares(base_sintetica({1: 30, 2: 30})), 2025)


def test_ac_pb20_y_ac_pb21_margen_metodo_muestra_y_cv():
    filas, excluidos = calc.calcular(calc.hogares(base_sintetica({1: 400, 2: 30}, semilla=3)), 2025, META)
    todo = pd.concat([filas, excluidos])
    assert set(todo.indicador) == {"pobreza_personas_calc", "pobreza_hogares_calc", "indigencia_personas_calc",
                                   "indigencia_hogares_calc"}
    assert (filas.cv <= calc.CV_MAXIMO).all() and (excluidos.cv > calc.CV_MAXIMO).all() and len(excluidos)
    assert (todo.margen_error_95 > 0).all() and (todo.n_hogares > 0).all()
    assert todo.metodo.str.contains("YDA_SVL").all() and todo.metodo.str.contains("cota inferior").all()


AGREGADO_EXISTE = pytest.mark.skipif(not AGREGADO.exists(), reason="sin el archivo agregado")


@AGREGADO_EXISTE
def test_agregado_2025_cumple_ac_pb20_ac_pb21_ac_pb23():
    d = pd.read_csv(AGREGADO, dtype={"periodo": str})
    assert list(d.columns) == calc.COLUMNAS
    assert d.territorio_id.str.fullmatch(r"INE-2023/departamento/(0[1-9]|1[0-9])").all()
    assert not d.duplicated(["indicador", "territorio_id", "periodo"]).any()
    assert (d.cv <= calc.CV_MAXIMO).all() and (d.margen_error_95 > 0).all() and (d.n_hogares > 0).all()
    # AC-PB23: solo valores agregados, con la URL, el sha256 y la fecha de bajada; nunca microdatos
    assert d.microdatos_sha256.str.fullmatch(r"[0-9a-f]{64}").all() and d.microdatos_bajada.eq("2026-12-23").all()
    assert d.microdatos_url.eq(calc.URL_CATALOGO).all()
    assert not set(calc.LEER) & set(d.columns)
    # Montevideo reproduce el Cuadro 10 (18,7 % de personas)
    mvd = d[(d.indicador == "pobreza_personas_calc") & (d.territorio_id == "INE-2023/departamento/01")]
    assert round(mvd.valor.iloc[0], 1) == 18.7


def test_ac_pb23_los_microdatos_no_entran_al_repositorio():
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    assert re.search(r"^datos/crudo/\*$", ignorados, re.M)
    assert not list((RAIZ / "fuentes").rglob("ECH_*_implantacion*"))
