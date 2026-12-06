"""F3.9a (#159): cálculo con los microdatos de la ECH comparado con el INE (AC-I28, AC-I30).

Los microdatos no se versionan (AC-I31): los tests usan una base sintética. El último test corre con la base real
solo si el mantenedor la bajó a `datos/crudo/ech_microdatos/`.
"""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ech_microdatos_spike", RAIZ / "scripts" / "ech_microdatos_spike.py")
spike = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spike)

BASE_REAL = RAIZ / "datos" / "crudo" / "ech_microdatos" / "ECH_2025_implantacion.csv"
OBSERVACIONES = RAIZ / "datos" / "salida" / "observaciones.parquet"


def personas() -> pd.DataFrame:
    # Hogar 1 (Montevideo, enero): dos personas, una cobra 1.000 de aguinaldo.
    # Hogar 2 (Canelones, abril): una persona, 500 de aguinaldo de la ocupación secundaria.
    # Hogar 3 (Montevideo, julio) y hogar 4 (Salto, octubre): sin aguinaldo.
    filas = [
        (1, 1, 1, 1, 2, 11000, 10, 40, 1000, 0),
        (1, 2, 1, 1, 2, 11000, 10, 40, 0, None),
        (2, 1, 3, 4, 1, 5500, 30, 120, 0, 500),
        (3, 1, 1, 7, 3, 9000, 20, 80, 0, 0),
        (4, 1, 15, 10, 2, 4000, 40, 160, None, 0),
    ]
    return pd.DataFrame(filas, columns=spike.COLUMNAS)


def test_hogares_resta_el_aguinaldo_de_todos_sus_integrantes():
    h = spike.hogares(personas()).set_index("ID")
    assert len(h) == 4
    assert h.loc[1, "y"] == 10000 and h.loc[2, "y"] == 5000 and h.loc[3, "y"] == 9000
    assert h["trimestre"].tolist() == [1, 2, 3, 4]


def test_medias_por_hogar_y_per_capita():
    h = spike.hogares(personas())
    hogar, pc = spike.media(h, "W_ANO")
    total = 10000 * 10 + 5000 * 30 + 9000 * 20 + 4000 * 40
    assert hogar == pytest.approx(total / 100)
    assert pc == pytest.approx(total / (2 * 10 + 1 * 30 + 3 * 20 + 2 * 40))
    # Por trimestres: un hogar por trimestre, así que el promedio es el de los cuatro ingresos.
    assert spike.media_trimestral(h)[0] == pytest.approx((10000 + 5000 + 9000 + 4000) / 4)


def publicados(factor: float) -> dict:
    h = spike.hogares(personas())
    valores = {}
    for t, x in spike.recortes(h).items():
        hogar, pc = spike.media(x, "W_ANO")
        valores[(t, "hogar")], valores[(t, "pc")] = hogar * factor, pc * factor
    return valores


def test_ac_i28_aprueba_dentro_de_1_por_ciento():
    comparacion = spike.comparar(spike.hogares(personas()), publicados(1.009))
    assert set(comparacion["territorio"]) == {"pais", "montevideo", "interior"}
    assert spike.aprobado(comparacion)


def test_ac_i28_fuera_de_1_por_ciento_el_anio_no_se_carga():
    assert not spike.aprobado(spike.comparar(spike.hogares(personas()), publicados(1.02)))


def test_ac_i28_solo_controla_pais_y_montevideo():
    valores = publicados(1.0)
    valores[("interior", "hogar")] *= 1.05
    assert spike.aprobado(spike.comparar(spike.hogares(personas()), valores))


def test_ac_i28_montevideo_fuera_alcanza_para_no_cargar():
    valores = publicados(1.0)
    valores[("montevideo", "pc")] *= 1.02
    assert not spike.aprobado(spike.comparar(spike.hogares(personas()), valores))


def test_ac_i30_rechaza_anios_anteriores_al_yda():
    with pytest.raises(spike.ConceptoDistinto, match="anterior a 2025"):
        spike.verificar_concepto(spike.COLUMNAS + ["YDA"], 2024)


def test_ac_i30_rechaza_bases_sin_el_ingreso_disponible_ajustado(tmp_path):
    base = tmp_path / "ech.csv"
    personas().drop(columns="YDA_SVL").assign(HT11=1).to_csv(base, index=False)
    with pytest.raises(spike.ConceptoDistinto, match="YDA"):
        spike.leer_base(base, 2025)


def test_ac_i30_acepta_la_base_2025(tmp_path):
    base = tmp_path / "ech.csv"
    personas().assign(YDA=0).to_csv(base, index=False)
    assert len(spike.leer_base(base, 2025)) == 5


def test_precision_por_departamento_sin_ingresos():
    p = spike.precision_por_departamento(spike.hogares(personas().assign(dpto=1)))
    assert p.columns.tolist() == ["dpto", "hogares", "personas", "kish", "cv_mas"]
    assert p["hogares"].tolist() == [4] and p["personas"].tolist() == [8]
    assert p["kish"].iloc[0] == pytest.approx(4 * (10**2 + 30**2 + 20**2 + 40**2) / 100**2)


@pytest.mark.skipif(
    not (BASE_REAL.exists() and OBSERVACIONES.exists()), reason="microdatos de la ECH no bajados (no se versionan)"
)
def test_base_real_2025_reproduce_al_ine():
    publicados_ine, _ = spike.publicados_ine(OBSERVACIONES, 2025)
    comparacion = spike.comparar(spike.hogares(spike.leer_base(BASE_REAL, 2025)), publicados_ine)
    assert spike.aprobado(comparacion)
    assert (comparacion["dif_trimestral"].abs() < 0.002).all()
