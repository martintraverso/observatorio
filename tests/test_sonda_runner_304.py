"""TEMPORAL (#304): ¿el runner de CI llega a catalogodatos.gub.uy y a las páginas de población del INE? Se borra
antes del PR; la salida queda como evidencia."""
import os
import urllib.request

import pytest

URLS = [
    "https://catalogodatos.gub.uy/api/3/action/package_show?id=ministerio-del-interior-delitos_denunciados_en_el_uruguay",
    "https://catalogodatos.gub.uy/api/3/action/package_show?id=tic-ministerio-del-interior-seccionales-policiales",
    "https://catalogodatos.gub.uy/dataset/999f2edc-5ef5-4d41-bed7-824a5635ea8d/resource/5ed98add-f127-4377-b529-aa8ad35b77e3/download/homicidios_dolosos_consumados.csv",
    "https://www.gub.uy/instituto-nacional-estadistica/estimaciones2025",
    "https://www.gub.uy/instituto-nacional-estadistica/proyeccionesrev2025",
    "https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/SERIES%20Y%20OTROS/Estimaciones%20y%20proyecciones/"
    "Revisi%C3%B3n%202025/A.1.2%20Departamentos.xlsx",
    "https://www5.ine.gub.uy/documents/Demograf%C3%ADayEESS/SERIES%20Y%20OTROS/Estimaciones%20y%20proyecciones/"
    "Revisi%C3%B3n%202025/B.1.2%20Departamentos%20(100ymas)2024-2045.xlsx",
]


@pytest.mark.skipif(not os.environ.get("CI"), reason="solo en el runner")
@pytest.mark.parametrize("url", URLS)
def test_sonda_runner(url):
    req = urllib.request.Request(url, headers={"User-Agent": "observatorio-uy (sonda)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        datos = r.read(200_000)
    print(f"SONDA {r.status} {len(datos)} {url}")
    assert r.status == 200
