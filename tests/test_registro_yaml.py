"""El lector de YAML en C da lo mismo que el de Python: el pipeline lo usa porque el registro del MEC pesa 1 MB."""

import yaml

from comun.registro import LECTOR, RAIZ, leer_yaml


def test_el_lector_en_c_da_lo_mismo_que_el_de_python_en_todos_los_registros():
    archivos = sorted([*(RAIZ / "fuentes").rglob("*.yml"), *(RAIZ / "tests" / "fixtures").rglob("*.yml")])
    assert len(archivos) > 10
    for p in archivos:
        assert leer_yaml(p) == yaml.safe_load(p.read_text(encoding="utf-8")), p


def test_se_usa_el_lector_en_c_si_esta():
    """Si pyyaml se instala sin libyaml, todo sigue andando, pero el pipeline tarda 8 veces más en leer los registros."""
    assert LECTOR is getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    assert hasattr(yaml, "CSafeLoader"), "pyyaml sin libyaml: los tests van a tardar mucho más"
