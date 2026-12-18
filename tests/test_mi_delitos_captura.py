"""F5.6a (#365): captura de los originales del MI desde CKAN (AC-C5, AC-C8). Sin red: CKAN y la descarga son falsos."""

import gzip
import hashlib
import json
import sys

import mi_delitos_captura as cap
import pytest

from comun.registro import RAIZ

DS = "ministerio-del-interior-delitos_denunciados_en_el_uruguay"
URL = "https://catalogodatos.gub.uy/dataset/999f/resource/{}/download/{}"
HOMICIDIOS = cap.Recurso(DS, "5ed98add", "Homicidios dolosos consumados")
OTROS = cap.Recurso(DS, "4d76b716", "Denuncias de otros delitos")


def ckan(archivos, last_modified="2026-10-20T18:05:19.057144"):
    """package_show falso: un recurso por (id, nombre de archivo)."""
    return lambda ds: {"resources": [{"id": i, "url": URL.format(i, n), "last_modified": last_modified}
                                     for i, n in archivos]}


def descargas(contenidos, pedidos=None):
    """Descarga falsa en bloques chicos (como en streaming); `pedidos` anota las URL."""
    def bajar(url):
        if pedidos is not None:
            pedidos.append(url)
        datos = contenidos[url.rsplit("/", 1)[1]]
        if isinstance(datos, Exception):
            raise datos
        for i in range(0, len(datos), 7):
            yield datos[i:i + 7]
    return bajar


ARCHIVOS = [("5ed98add", "homicidios_dolosos_consumados.csv"), ("4d76b716", "otros-delitos-2.csv")]
CSV_HOM, CSV_OTROS = b"ID_VICTIMA,FECHA\n1,01.01.2025\n", b"ID_EVENTO;DELITO\n" + b"1;HURTO\n" * 40


def sha(b):
    return hashlib.sha256(b).hexdigest()


def test_ac_c5_url_de_ckan_original_sin_cambios_y_last_modified(tmp_path):
    pedidos = []
    r = cap.capturar(tmp_path, [HOMICIDIOS, OTROS], ckan(ARCHIVOS), descargas({"homicidios_dolosos_consumados.csv": CSV_HOM,
                     "otros-delitos-2.csv": CSV_OTROS}, pedidos), hoy="2026-12-09", umbral=10_000)
    assert (r.nuevas, r.sin_cambios, r.errores) == (2, 0, [])
    # las URL son las de package_show, no armadas a mano
    assert pedidos == [URL.format(i, n) for i, n in ARCHIVOS]
    assert (tmp_path / "mi_delitos" / "homicidios_dolosos_consumados.csv").read_bytes() == CSV_HOM
    reg = json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())
    c = reg["capturas"][0]
    assert c["url"] == pedidos[0] and c["archivo"] == "mi_delitos/homicidios_dolosos_consumados.csv"
    assert c["sha256"] == c["sha256_original"] == sha(CSV_HOM) and c["id"] == f"mi_delitos:{sha(CSV_HOM)[:12]}"
    assert (c["last_modified"], c["descargado"], c["vigente"], c["comprimido"]) == ("2026-10-20T18:05:19.057144",
                                                                                 "2026-12-09", True, False)
    assert reg["ultima_corrida"] == {"fecha": "2026-12-09", "errores": []}
    assert not list((tmp_path / "mi_delitos").glob(".*parcial"))


def test_d10_un_archivo_grande_va_comprimido_con_los_dos_sha256_y_reproducible(tmp_path):
    for d in ("a", "b"):
        cap.capturar(tmp_path / d, [OTROS], ckan(ARCHIVOS[1:]), descargas({"otros-delitos-2.csv": CSV_OTROS}), umbral=100)
    c = json.loads((tmp_path / "a" / "mi_delitos" / "capturas.json").read_text())["capturas"][0]
    gz = tmp_path / "a" / "mi_delitos" / "otros-delitos-2.csv.gz"
    assert c["archivo"] == "mi_delitos/otros-delitos-2.csv.gz" and c["comprimido"] and c["bytes_original"] == len(CSV_OTROS)
    assert gzip.decompress(gz.read_bytes()) == CSV_OTROS
    assert (c["sha256_original"], c["sha256"]) == (sha(CSV_OTROS), sha(gz.read_bytes()))
    assert not (tmp_path / "a" / "mi_delitos" / "otros-delitos-2.csv").exists()
    # gzip sin fecha ni nombre: el mismo original da el mismo comprimido (y el mismo asset en crudos)
    assert gz.read_bytes() == (tmp_path / "b" / "mi_delitos" / "otros-delitos-2.csv.gz").read_bytes()


def test_sin_cambios_no_vuelve_a_guardar_y_un_cambio_es_una_captura_nueva(tmp_path):
    lista, contenidos = [HOMICIDIOS], {"homicidios_dolosos_consumados.csv": CSV_HOM}
    cap.capturar(tmp_path, lista, ckan(ARCHIVOS[:1]), descargas(contenidos))
    r = cap.capturar(tmp_path, lista, ckan(ARCHIVOS[:1]), descargas(contenidos))
    assert (r.nuevas, r.sin_cambios) == (0, 1)
    nuevo = CSV_HOM + b"2,02.01.2025\n"
    r = cap.capturar(tmp_path, lista, ckan(ARCHIVOS[:1]), descargas({"homicidios_dolosos_consumados.csv": nuevo}))
    caps = json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())["capturas"]
    assert r.nuevas == 1 and [c["vigente"] for c in caps] == [False, True]
    # nunca se pisa un original: el nuevo lleva su sha256 en el nombre
    assert (tmp_path / "mi_delitos" / "homicidios_dolosos_consumados.csv").read_bytes() == CSV_HOM
    assert (tmp_path / caps[1]["archivo"]).read_bytes() == nuevo
    assert caps[1]["archivo"] == f"mi_delitos/homicidios_dolosos_consumados.{sha(nuevo)[:12]}.csv"


def test_ac_c8_un_recurso_que_falla_se_informa_y_queda_la_ultima_captura_buena(tmp_path):
    cap.capturar(tmp_path, [HOMICIDIOS, OTROS], ckan(ARCHIVOS), descargas({"homicidios_dolosos_consumados.csv": CSV_HOM,
                 "otros-delitos-2.csv": CSV_OTROS}))
    r = cap.capturar(tmp_path, [HOMICIDIOS, OTROS], ckan(ARCHIVOS), descargas({
        "homicidios_dolosos_consumados.csv": TimeoutError("sin respuesta"), "otros-delitos-2.csv": CSV_OTROS}))
    assert r.sin_cambios == 1 and r.errores == [{"recurso": "5ed98add", "nombre": "Homicidios dolosos consumados",
                                                 "error": "TimeoutError: sin respuesta"}]
    reg = json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())
    assert [c["vigente"] for c in reg["capturas"]] == [True, True]
    assert reg["ultima_corrida"]["errores"] == r.errores
    assert not list((tmp_path / "mi_delitos").glob(".*parcial"))


@pytest.mark.parametrize("paquete, error", [
    (lambda ds: (_ for _ in ()).throw(OSError("CKAN caído")), "package_show de"),
    (lambda ds: {"resources": []}, "ya no está en el dataset"),
    (lambda ds: {"resources": [{"id": "5ed98add", "url": "https://otro.sitio/h.csv"}]}, "solo se admiten URLs"),
])
def test_ac_c8_errores_de_ckan_tampoco_frenan(tmp_path, paquete, error):
    r = cap.capturar(tmp_path, [HOMICIDIOS], paquete, descargas({}))
    assert r.nuevas == 0 and error in r.errores[0]["error"]


def test_un_original_alterado_frena_antes_de_bajar_nada(tmp_path):
    cap.capturar(tmp_path, [HOMICIDIOS], ckan(ARCHIVOS[:1]), descargas({"homicidios_dolosos_consumados.csv": CSV_HOM}))
    (tmp_path / "mi_delitos" / "homicidios_dolosos_consumados.csv").write_bytes(b"otra cosa")
    with pytest.raises(cap.ErrorCaptura, match="no coincide"):
        cap.capturar(tmp_path, [HOMICIDIOS], ckan(ARCHIVOS[:1]), descargas({}))


def test_ac_c5_se_capturan_delitos_metadatos_y_la_capa_de_seccionales():
    nombres = {r.nombre for r in cap.recursos()}
    assert {"Homicidios dolosos consumados", "Denuncias de otros delitos", "Metadatos de homicidios dolosos consumados",
            "Metadatos de denuncias de otros delitos", "Seccionales Policiales"} == nombres


def test_ac_c8_una_descarga_cortada_antes_de_content_length_no_es_captura(tmp_path, monkeypatch):
    """Revisión de #377: http.client no avisa el corte (read devuelve b""); `bajar` compara con Content-Length."""
    import http.server
    import threading

    class Corta(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "1000000")
            self.end_headers()
            self.wfile.write(b"x" * 5000)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Corta)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/"
    try:
        cap.capturar(tmp_path, [HOMICIDIOS], ckan(ARCHIVOS[:1]), descargas({"homicidios_dolosos_consumados.csv": CSV_HOM}))
        monkeypatch.setattr(cap, "DOMINIOS", (base,))
        paquete = lambda ds: {"resources": [{"id": "5ed98add", "url": base + "homicidios_dolosos_consumados.csv"}]}  # noqa: E731
        r = cap.capturar(tmp_path, [HOMICIDIOS], paquete)
    finally:
        srv.shutdown()
    assert r.nuevas == 0 and "descarga incompleta: 5000 de 1000000 bytes" in r.errores[0]["error"]
    caps = json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())["capturas"]
    assert len(caps) == 1 and caps[0]["vigente"]  # sigue la última buena
    assert not list((tmp_path / "mi_delitos").glob(".*parcial"))


def test_una_compresion_cortada_no_deja_un_gz_a_medias(tmp_path, monkeypatch):
    def corta(f, gz, n):
        gz.write(f.read(10))
        raise KeyboardInterrupt
    monkeypatch.setattr(cap.shutil, "copyfileobj", corta)
    with pytest.raises(KeyboardInterrupt):
        cap.capturar(tmp_path, [OTROS], ckan(ARCHIVOS[1:]), descargas({"otros-delitos-2.csv": CSV_OTROS}), umbral=100)
    assert [p.name for p in (tmp_path / "mi_delitos").iterdir()] == ["capturas.json"]


def test_a_b_a_b_la_captura_anterior_vuelve_a_ser_vigente_sin_copias_ni_ids_repetidos(tmp_path):
    a, b = CSV_HOM, CSV_HOM + b"2,02.01.2025\n"
    for i, datos in enumerate([a, b, a, b]):
        r = cap.capturar(tmp_path, [HOMICIDIOS], ckan(ARCHIVOS[:1]), descargas({"homicidios_dolosos_consumados.csv": datos}))
        assert r.errores == [] and (r.nuevas, r.revertidas) == ((1, 0) if i < 2 else (0, 1))
    caps = json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())["capturas"]
    assert len(caps) == 2 and len({c["id"] for c in caps}) == 2
    assert [c["vigente"] for c in caps] == [False, True] and caps[1]["sha256_original"] == sha(b)
    assert len(list((tmp_path / "mi_delitos").glob("homicidios*"))) == 2


# F5.8 (#312, AC-C23)
def test_ac_c23_solo_baja_si_cambio_metadata_modified(tmp_path):
    def con(modificado, archivos=ARCHIVOS):
        return lambda ds: {**ckan(archivos)(ds), "metadata_modified": modificado}

    def corrida(paquete, contenidos):
        pedidos = []
        return cap.capturar(tmp_path, [HOMICIDIOS, OTROS], paquete, descargas(contenidos, pedidos)), len(pedidos)

    def anotado():
        return json.loads((tmp_path / "mi_delitos" / "capturas.json").read_text())["metadata_modified"]

    datos = {"homicidios_dolosos_consumados.csv": CSV_HOM, "otros-delitos-2.csv": CSV_OTROS}
    # un recurso que falla no se anota: la corrida siguiente lo intenta de nuevo, y solo a él
    r, n = corrida(con("2026-10-20"), {**datos, "otros-delitos-2.csv": TimeoutError("sin respuesta")})
    assert (r.nuevas, len(r.errores), n) == (1, 1, 2) and anotado() == {HOMICIDIOS.id: "2026-10-20"}
    r, n = corrida(con("2026-10-20"), {"otros-delitos-2.csv": TimeoutError("sin respuesta")})
    assert (r.sin_bajar, len(r.errores), n) == (1, 1, 1)
    r, n = corrida(con("2026-10-20"), datos)
    assert (r.nuevas, r.sin_bajar, n) == (1, 1, 1) and anotado() == {x.id: "2026-10-20" for x in (HOMICIDIOS, OTROS)}
    # lo anotado cuenta como cambio del registro: se sube a «crudos» y la corrida siguiente del workflow lo encuentra
    datos_registro = (tmp_path / "mi_delitos" / "capturas.json").read_bytes()
    sys.path.insert(0, str(RAIZ / "scripts"))
    import crudos_carpeta

    assert crudos_carpeta.contenido(datos_registro)["metadata_modified"] == anotado()
    # el mismo metadata_modified: no se baja nada
    r, n = corrida(con("2026-10-20"), {})
    assert (r.nuevas, r.sin_cambios, r.sin_bajar, r.errores, n) == (0, 0, 2, [], 0)
    # cambió: se baja; lo que es igual no es otra captura
    r, n = corrida(con("2027-01-15"), {**datos, "otros-delitos-2.csv": CSV_OTROS + b"2;HURTO\n"})
    assert (r.nuevas, r.sin_cambios, n) == (1, 1, 2) and set(anotado().values()) == {"2027-01-15"}
    # sin metadata_modified en la respuesta, se baja como siempre
    r, n = corrida(ckan(ARCHIVOS), {**datos, "otros-delitos-2.csv": CSV_OTROS + b"2;HURTO\n"})
    assert (r.sin_cambios, n) == (2, 2)


def test_ac_c23_un_recurso_agregado_o_sin_captura_vigente_se_baja_igual(tmp_path):
    """El dataset no cambió, pero un recurso sin captura vigente se baja aunque esté anotado."""
    def paquete(ds):
        return {**ckan(ARCHIVOS)(ds), "metadata_modified": "2026-10-20"}
    datos = {"homicidios_dolosos_consumados.csv": CSV_HOM, "otros-delitos-2.csv": CSV_OTROS}
    cap.capturar(tmp_path, [HOMICIDIOS], paquete, descargas(datos))
    p = tmp_path / "mi_delitos" / "capturas.json"
    reg = json.loads(p.read_text())
    reg["metadata_modified"][OTROS.id] = "2026-10-20"
    p.write_text(json.dumps(reg))
    r = cap.capturar(tmp_path, [HOMICIDIOS, OTROS], paquete, descargas(datos))
    assert (r.nuevas, r.sin_bajar, r.errores) == (1, 1, [])
