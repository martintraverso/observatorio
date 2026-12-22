"""F4.9b (#450): captura y extracción de los anuarios 2017–2019 del MEC, publicados en .rar (AC-E34, AC-E35).

Los .rar de prueba se arman acá, en formato RAR 4 sin comprimir (método «store»), que `bsdtar` abre igual que los del
MEC: así los tests no necesitan un .rar real (2,5–4 MB) ni una herramienta que escriba RAR.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
import subprocess
import urllib.error
import zipfile
import zlib
from pathlib import Path

import mec_anuario_captura
import mec_anuario_cargar
import pytest
import yaml
from mec_anuario_captura import ErrorExtraccion, capturar_anuarios, contenido, es_rar, extraer_xlsm
from mec_anuario_novedades import PAGINA, PAGINA_ANIO, archivo_de_pagina, novedades
from test_mec_cargar import FIX, FUENTE, URL, correr, fix, preparar, tablas

from comun.registro import RAIZ
from comun.xlsx import _hojas

XLSM = b"PK\x03\x04 libro de prueba"
FIX_2017 = FIX / "2017.xlsx"


def _bloque(tipo: int, flags: int, cuerpo: bytes = b"") -> bytes:
    resto = struct.pack("<BHH", tipo, flags, 7 + len(cuerpo)) + cuerpo
    return struct.pack("<H", zlib.crc32(resto) & 0xFFFF) + resto


def rar4(archivos: dict[str, bytes]) -> bytes:
    """Un RAR 4 con estos archivos guardados sin comprimir."""
    salida = b"Rar!\x1a\x07\x00" + _bloque(0x73, 0, b"\0" * 6)
    for nombre, datos in archivos.items():
        n = nombre.encode("utf-8")
        cuerpo = struct.pack("<IIBIIBBHI", len(datos), len(datos), 0, zlib.crc32(datos), 0x5A000000, 20, 0x30, len(n),
                             0x20) + n
        salida += _bloque(0x74, 0x8000, cuerpo) + datos
    return salida + _bloque(0x7B, 0x4000)


def sitio(archivos: dict):
    def bajar(url):
        if url not in archivos:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return archivos[url]
    return bajar


# AC-E35
def test_extrae_el_unico_xlsm_sin_cambios():
    rar = rar4({"Anuario Estadístico de Educación 2018.xlsm": XLSM, "léame.txt": b"otra cosa"})
    assert es_rar(rar) and extraer_xlsm(rar, 2018) == XLSM


def test_reconoce_la_firma_de_rar_5():
    """2015 es RAR 5 (docs/investigacion/mec_anuario_2015_2019.md); la firma también se reconoce."""
    assert es_rar(b"Rar!\x1a\x07\x01\x00resto") and not es_rar(fix(2024))


@pytest.mark.parametrize("archivos,cantidad", [({"notas.txt": b"x"}, 0), ({"a.xlsm": XLSM, "b/c.XLSM": XLSM}, 2)])
def test_sin_xlsm_o_con_dos_falla_nombrando_el_anio(archivos, cantidad):
    with pytest.raises(ErrorExtraccion, match=rf"^2017: el \.rar trae {cantidad} archivos \.xlsm; se espera uno"):
        extraer_xlsm(rar4(archivos), 2017)


def test_un_rar_roto_o_sin_bsdtar_falla_nombrando_el_anio(monkeypatch):
    with pytest.raises(ErrorExtraccion, match=r"^2019: bsdtar no pudo abrir el \.rar"):
        extraer_xlsm(b"Rar!\x1a\x07\x00 truncado", 2019)
    monkeypatch.setattr(mec_anuario_captura.shutil, "which", lambda _: None)
    with pytest.raises(ErrorExtraccion, match=r"^2019: falta bsdtar \(paquete libarchive-tools\)"):
        extraer_xlsm(rar4({"a.xlsm": XLSM}), 2019)


@pytest.mark.parametrize("falla", [subprocess.TimeoutExpired(["bsdtar"], 300), PermissionError("no ejecutable")])
def test_un_bsdtar_colgado_o_que_no_se_ejecuta_es_error_del_anio_y_no_frena_la_captura(monkeypatch, tmp_path, falla):
    """AC-E35 + AC-E5: el error no es solo de extraer_xlsm; la captura sigue con los demás años."""
    def correr(*a, **k):
        raise falla
    monkeypatch.setattr(mec_anuario_captura.subprocess, "run", correr)
    with pytest.raises(ErrorExtraccion, match=r"^2017: bsdtar no pudo abrir el \.rar"):
        extraer_xlsm(rar4({"a.xlsm": XLSM}), 2017)
    r = capturar_anuarios(tmp_path, FUENTE, sitio({URL[2017]: rar4({"a.xlsm": XLSM}), URL[2024]: fix(2024)}),
                          hoy="2026-12-22")
    assert r.nuevas == 1 and (tmp_path / "mec_anuario" / "2024.xlsx").exists()
    assert {e["codigo"]: e["error"] for e in r.errores}["2017"].startswith("2017: bsdtar no pudo abrir")


def test_un_enlace_simbolico_xlsm_no_cuenta(tmp_path):
    """Un .rar con un enlace «x.xlsm» a otro archivo no hace leer nada fuera del directorio temporal."""
    import os
    import shutil as sh
    import tarfile

    # bsdtar lee tar igual que rar: alcanza para probar el filtro de enlaces sin escribir un RAR con symlinks
    fuera = tmp_path / "secreto.txt"
    fuera.write_text("no")
    tar = tmp_path / "a.tar"
    with tarfile.open(tar, "w") as tf:
        info = tarfile.TarInfo("x.xlsm")
        info.type, info.linkname = tarfile.SYMTYPE, str(fuera)
        tf.addfile(info)
    assert sh.which("bsdtar") and os.path.exists(tar)
    with pytest.raises(ErrorExtraccion, match="trae 0 archivos"):
        extraer_xlsm(tar.read_bytes(), 2017)


# AC-E34 y AC-E35 en la captura
def test_el_registro_trae_2017_a_2019_en_rar():
    for a in (2017, 2018, 2019):
        assert FUENTE["anuarios"][a]["formato"] == "rar" and URL[a].endswith(".rar"), a
    assert all("formato" not in FUENTE["anuarios"][a] and URL[a].endswith(".xlsx") for a in range(2020, 2025))


def test_la_captura_guarda_el_rar_sin_cambios_y_un_anio_roto_no_frena_a_los_demas(tmp_path):
    # Un xlsx guardado sin comprimir al final del .rar haría que bsdtar lo lea como zip (encuentra el directorio del zip
    # en la cola del archivo). Los .rar del MEC están comprimidos; acá alcanza con un archivo de relleno después.
    rar = rar4({"anuario-2017.xlsm": fix(2023), "relleno.txt": b" " * 70_000})
    r = capturar_anuarios(tmp_path, FUENTE, sitio({URL[2017]: rar, URL[2018]: rar4({"nada.txt": b"x"}),
                                                   URL[2024]: fix(2024)}), hoy="2026-12-22")
    assert (tmp_path / "mec_anuario" / "2017.rar").read_bytes() == rar
    registro = json.loads((tmp_path / "mec_anuario" / "capturas.json").read_text(encoding="utf-8"))
    por_anio = {c["codigo"]: c for c in registro["capturas"]}
    assert set(por_anio) == {"2017", "2024"} and r.nuevas == 2
    c = por_anio["2017"]
    assert c["archivo"] == "mec_anuario/2017.rar" and c["sha256"] == hashlib.sha256(rar).hexdigest()
    assert c["id"] == f"mec_anuario_educacion:{c['sha256'][:12]}"  # el captura_id es el del .rar
    assert not list((tmp_path / "mec_anuario").glob("*.xlsm"))  # el .xlsm no es una captura aparte
    errores = {e["codigo"]: e["error"] for e in r.errores}
    assert errores["2018"].startswith("2018: el .rar trae 0 archivos .xlsm") and "404" in errores["2019"]
    assert contenido(tmp_path, c) == fix(2023)  # la carga lee el .xlsm de adentro


def test_un_archivo_que_no_es_xlsx_ni_rar_sigue_siendo_un_error(tmp_path):
    r = capturar_anuarios(tmp_path, FUENTE, sitio({URL[2024]: b"<html>error</html>"}), hoy="2026-12-22")
    assert {e["codigo"]: e["error"] for e in r.errores}["2024"].startswith("el contenido no es una planilla xlsx")


# Novedades: los años del registro en .rar no se toman por «actualizados»
def test_la_pagina_de_un_anuario_en_rar_enlaza_el_rar_con_comillas_simples():
    html = f"<a class=\"Download\" aria-label=\"Descargar\" href='{URL[2018]}'>Descargar</a>"
    assert archivo_de_pagina(html, 2018) == URL[2018]
    with pytest.raises(ValueError, match="enlaza 2 archivos xlsx o rar"):
        archivo_de_pagina(html + f'<a href="{URL[2024]}">otro</a>', 2018)


def test_novedades_no_avisa_por_los_anios_en_rar(tmp_path):
    anios = (2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024)
    paginas = {PAGINA_ANIO.format(anio=a): f"<a href='{URL[a]}'>Descargar</a>" for a in anios}
    listado = "".join(f'<a href="/x/anuario-estadistico-educacion-{a}">{a}</a>' for a in (2015, *anios))

    def pedir(url):
        return (listado if url == PAGINA else paginas[url]).encode()

    r = novedades(tmp_path, FUENTE, pedir=pedir, bajar=lambda url: pytest.fail(f"no se baja {url}"))
    assert r["actualizados"] == [] and r["nuevos"] == [] and r["errores"] == {}



# Un año capturado sin mapeo no se carga (desde F4.9d1, #458, con un registro sin ese año)
def test_un_anio_capturado_sin_mapeo_no_se_carga(salida, tmp_path, monkeypatch):
    # desde F4.9d1 (#458) 2017 tiene mapeo: el caso se arma con un registro que no lo tiene
    monkeypatch.setattr(mec_anuario_cargar, "anios_con_mapeo", lambda fuente: {2023, 2024})
    crudo, salida = preparar(salida, tmp_path)
    rar = rar4({"anuario-2017.xlsm": fix(2023), "relleno.txt": b" " * 70_000})
    capturar_anuarios(crudo, FUENTE, sitio({URL[2017]: rar, URL[2023]: fix(2023), URL[2024]: fix(2024)}), hoy="2026-12-22")
    assert (crudo / "mec_anuario" / "2017.rar").exists()
    correr(crudo, salida)
    o, c, _ = tablas(salida)
    assert set(c.url) == {URL[2023], URL[2024]}  # la captura de 2017 no llega a la salida, ni sus valores
    id_2017 = f"mec_anuario_educacion:{hashlib.sha256(rar).hexdigest()[:12]}"
    assert id_2017 not in set(o.captura_id)  # 2017 sigue solo en la serie nacional de 2024, como antes
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Capturados sin mapeo en el registro, no se cargan: 2017." in reporte


def fuentes_con_2017_recortado(destino: Path) -> Path:
    """Copia de fuentes/ donde el mapeo de 2017 queda solo en los cuadros que trae el fixture de 2017 (11 hojas)."""
    shutil.copytree(RAIZ / "fuentes", destino)
    hojas = {h.strip() for h in _hojas(zipfile.ZipFile(FIX_2017))}
    ruta = destino / "mec_anuario_educacion.yml"
    reg = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    for cod, e in reg["cuadros"].items():
        if cod not in hojas and 2017 in (e.get("mapeo") or {}):
            e["mapeo"][2017] = None
    ruta.write_text(yaml.safe_dump(reg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return destino


def test_ac_e38_2017_se_carga_desde_el_rar_con_su_captura_id(salida, tmp_path):
    salida_fixture = salida
    """F4.9d1 (#458, AC-E38): los cuadros mapeados de 2017 se cargan del .xlsm dentro del .rar; cada valor lleva el
    captura_id del .rar (sha256 del archivo publicado), y 2023–2024 no cambian."""
    crudo, salida = preparar(salida, tmp_path)
    rar = rar4({"anuario-2017.xlsm": FIX_2017.read_bytes(), "relleno.txt": b" " * 70_000})
    capturar_anuarios(crudo, FUENTE, sitio({URL[2017]: rar, URL[2023]: fix(2023), URL[2024]: fix(2024)}), hoy="2026-12-22")
    fuentes = fuentes_con_2017_recortado(tmp_path / "fuentes")
    correr(crudo, salida, "--fuentes", str(fuentes))
    o, c, _ = tablas(salida)
    id_2017 = f"mec_anuario_educacion:{hashlib.sha256(rar).hexdigest()[:12]}"
    assert set(c.url) == {URL[2017], URL[2023], URL[2024]}
    de_2017 = o[o.captura_id == id_2017]
    assert len(de_2017) > 0 and set(de_2017.periodo) == {"2017"}
    # II-3.1.2 de 2017 lleva los ids de 2020+ (AC-E36): «CES» es la «DGES» de hoy
    assert "edu_ii_3_1_2_modalidad_dges_liceos_publicos" in set(de_2017.indicador)
    # un cuadro sin mapeo en 2017 (II-2.2.8, el pie nombra otro año) no tiene valores de 2017 de esta captura
    assert not de_2017.indicador.str.startswith("edu_ii_2_2_8_").any()
    reporte = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    assert "Capturados sin mapeo" not in reporte
    # 2023–2024 dan lo mismo que una carga sin el .rar de 2017
    crudo_b, salida_b = preparar(salida_fixture, tmp_path / "sin_2017")
    capturar_anuarios(crudo_b, FUENTE, sitio({URL[2023]: fix(2023), URL[2024]: fix(2024)}), hoy="2026-12-22")
    correr(crudo_b, salida_b, "--fuentes", str(fuentes))
    o_b, _, _ = tablas(salida_b)
    clave = ["indicador", "territorio_id", "periodo", "valor", "captura_id"]
    recientes = o[o.periodo.isin(["2023", "2024"])][clave].sort_values(clave).reset_index(drop=True)
    assert recientes.equals(o_b[o_b.periodo.isin(["2023", "2024"])][clave].sort_values(clave).reset_index(drop=True))
