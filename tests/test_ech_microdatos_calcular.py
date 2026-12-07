"""F3.9b1 (#334): ingresos por departamento calculados en local y archivo agregado (AC-I26, AC-I29, AC-I31).

Los microdatos no se versionan: los tests usan una base sintética y el archivo agregado de `fuentes/calculados/`.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
_spec = importlib.util.spec_from_file_location("ech_microdatos_calcular", RAIZ / "scripts" / "ech_microdatos_calcular.py")
calc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(calc)

AGREGADO = RAIZ / "fuentes" / "calculados" / "ech_ingresos_departamentos_2025.csv"
META = {"url": "https://ejemplo/catalog/779", "sha256": "ab" * 32, "bajada": "2026-12-06"}


def hogares_sinteticos(n_por_dpto: dict[int, int], semilla: int = 1) -> pd.DataFrame:
    """Hogares ya armados (como `spike.hogares`): `y`, `HT19`, `W_ANO`, `dpto`."""
    rng = np.random.default_rng(semilla)
    filas = []
    for dpto, n in n_por_dpto.items():
        for _ in range(n):
            filas.append({"dpto": dpto, "y": rng.lognormal(11, 0.6), "HT19": int(rng.integers(1, 5)),
                          "W_ANO": int(rng.integers(20, 60))})
    return pd.DataFrame(filas)


def test_estimacion_de_razon_por_hogar_y_per_capita():
    h = pd.DataFrame({"y": [100.0, 200.0, 300.0], "HT19": [1, 2, 3], "W_ANO": [1, 1, 2]})
    hogar = calc.estimar(h, "hogar")
    pc = calc.estimar(h, "pc")
    assert hogar["valor"] == pytest.approx(900 / 4)
    assert pc["valor"] == pytest.approx(900 / 9)
    assert hogar["n_hogares"] == 3 and hogar["kish"] == pytest.approx(3 * 6 / 16)
    # Media por hogar: la varianza de la razón con denominador 1 es la de la media ponderada.
    m = 900 / 4
    s2 = (1 * (100 - m) ** 2 + 1 * (200 - m) ** 2 + 2 * (300 - m) ** 2) / 4 * 3 / 2
    assert hogar["margen_error_95"] == pytest.approx(1.96 * np.sqrt(s2 / 3 * hogar["kish"]))
    assert hogar["cv"] == pytest.approx(np.sqrt(s2 / 3 * hogar["kish"]) / m)


def test_filas_por_departamento_e_indicador_ac_i26():
    filas, excluidos = calc.calcular(hogares_sinteticos({1: 400, 2: 300}), 2025, META)
    assert excluidos.empty
    assert len(filas) == 4
    assert set(filas["indicador"]) == {"ing_hogar_medio_sagu_svl_calc", "ing_pc_medio_sagu_svl_calc"}
    assert set(filas["territorio_id"]) == {"INE-2023/departamento/01", "INE-2023/departamento/02"}
    assert (filas["periodo"] == "2025").all()
    assert (filas["microdatos_sha256"] == META["sha256"]).all()
    assert filas["metodo"].str.contains("W_ANO").all() and filas["metodo"].str.contains("Kish").all()
    pc = filas[filas["indicador"] == "ing_pc_medio_sagu_svl_calc"]["metodo"]
    assert pc.str.contains("Σw·y / Σw·HT19", regex=False).all()


def test_cv_mayor_a_15_por_ciento_no_se_escribe_ac_i29():
    # Un departamento con 3 hogares muy dispersos: su CV supera 15 %.
    h = pd.concat([hogares_sinteticos({1: 400}),
                   pd.DataFrame({"dpto": [7] * 3, "y": [1000.0, 90000.0, 400000.0], "HT19": [1, 1, 1], "W_ANO": [10, 50, 90]})])
    filas, excluidos = calc.calcular(h, 2025, META)
    assert "INE-2023/departamento/07" not in set(filas["territorio_id"])
    assert set(excluidos["territorio_id"]) == {"INE-2023/departamento/07"}
    assert (excluidos["cv"] > calc.CV_MAXIMO).all()


def test_no_escribe_si_no_reproduce_al_ine(tmp_path, monkeypatch):
    monkeypatch.setattr(calc.spike, "leer_base", lambda ruta, anio: pd.DataFrame())
    monkeypatch.setattr(calc.spike, "hogares", lambda p: hogares_sinteticos({1: 50}))
    monkeypatch.setattr(calc.spike, "publicados_ine", lambda obs, anio: ({}, set()))
    monkeypatch.setattr(calc.spike, "comparar", lambda h, pub: pd.DataFrame())
    monkeypatch.setattr(calc.spike, "aprobado", lambda c: False)
    base = tmp_path / "ECH_2025_implantacion.csv"
    base.write_text("x\n1\n")
    salida = tmp_path / "calculados"
    args = [str(base), "--salida", str(salida), "--bajada", "2026-12-06", "--url", "https://ejemplo"]
    assert calc.main(args) == 1
    assert not salida.exists() or not any(salida.iterdir())


def test_archivo_agregado_2025_ac_i26_ac_i29_ac_i31():
    a = pd.read_csv(AGREGADO, dtype={"periodo": str})
    assert a.columns.tolist() == calc.COLUMNAS
    assert len(a) == 38  # 19 departamentos × 2 indicadores, ninguno con CV > 15 %
    assert set(a["territorio_id"]) == {f"INE-2023/departamento/{d:02d}" for d in range(1, 20)}
    assert (a["cv"] <= calc.CV_MAXIMO).all() and (a["margen_error_95"] > 0).all()
    assert (a["n_hogares"] >= 298).all()
    assert a[["microdatos_url", "microdatos_sha256", "microdatos_bajada"]].nunique().tolist() == [1, 1, 1]
    assert a["microdatos_url"].iloc[0].startswith("https://www4.ine.gub.uy/anda/index.php/catalog/779")


def test_microdatos_fuera_del_repo_ac_i31():
    versionados = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    assert "ech_microdatos/" not in versionados
    assert "ECH_2025_implantacion" not in versionados
    ignorado = subprocess.run(["git", "check-ignore", "-q", "datos/crudo/ech_microdatos/ECH_2025_implantacion.csv"],
                              cwd=RAIZ)
    assert ignorado.returncode == 0


def test_no_estima_con_faltantes_ni_un_solo_hogar():
    with pytest.raises(ValueError, match="faltantes"):
        calc.calcular(hogares_sinteticos({1: 10}).assign(y=np.nan), 2025, META)
    with pytest.raises(ValueError, match="menos de 2"):
        calc.calcular(hogares_sinteticos({1: 1}), 2025, META)
