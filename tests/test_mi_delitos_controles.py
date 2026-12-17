"""F5.7 (#311): controles de los delitos del MI (AC-C17 a AC-C21) y su sección del reporte (AC-C22)."""

import mi_delitos as md
import mi_delitos_cargar as mc
import mi_delitos_controles as ctl
import pandas as pd
import pytest
import yaml
from mi_delitos_tasas import codigo_tasa
from test_mi_delitos import FIX, completo, conteos, conteos_completos  # noqa: F401 (fixtures)
from test_mi_delitos_cargar import HOM, OTROS, capturar, censo, correr, entorno, obs_mi  # noqa: F401 (fixtures)

from comun.capturas import Historial
from comun.registro import RAIZ

MVD = "INE-2023/departamento/01"


def fallas(obs, restos):
    return {f["control"][:6]: f["detalle"] for f in ctl.controles(obs, restos).fallas}


def con_cambio(obs, indicador, territorio, periodo, mas):
    o = obs.copy()
    fila = (o.indicador == indicador) & (o.territorio_id == territorio) & (o.periodo == periodo)
    assert fila.sum() == 1, (indicador, territorio, periodo)
    o.loc[fila, "valor"] += mas
    return o


def test_el_fixture_pasa_los_controles(conteos):  # noqa: F811
    c = ctl.controles(conteos.obs, conteos.restos)
    assert not c.fallas, c.fallas
    assert [x["control"][:6] for x in c.lista] == ["AC-C17", "AC-C18", "AC-C19", "AC-C20", "AC-C20"]


# AC-C17: las víctimas en cárceles cierran la suma del país; sin ellas, no
def test_ac_c17_departamentos_mas_carceles_dan_el_pais(conteos):  # noqa: F811
    r = conteos.restos
    carceles = r[r.nivel == "departamento"]
    assert set(carceles.tipo) == {md.CARCELES} and set(carceles.indicador) == {"crim_homicidios"}
    assert set(fallas(conteos.obs, r[r.nivel != "departamento"])) == {"AC-C17"}
    # en los demás delitos no hay filas sin departamento: una diferencia falla aunque haya restos
    otra = carceles.head(1).assign(indicador="crim_hurtos", anio=2024)
    o = con_cambio(conteos.obs, "crim_hurtos", md.PAIS, "2024", int(otra.n.iloc[0]))
    assert "crim_hurtos 2024" in fallas(o, pd.concat([r, otra]))["AC-C17"]


# AC-C18
def test_ac_c18_seccionales_mas_filas_sin_seccional_dan_el_departamento(conteos):  # noqa: F811
    r = conteos.restos
    assert set(fallas(conteos.obs, r[r.nivel != "seccional_policial"])) == {"AC-C18"}
    f = fallas(con_cambio(conteos.obs, "crim_rapinas", "MI-2025/seccional_policial/0110", "2024", 1), r)
    assert set(f) == {"AC-C18"} and f"crim_rapinas 2024 {MVD}" in f["AC-C18"] and "1 no cierran" in f["AC-C18"]


# AC-C19
def test_ac_c19_barrios_mas_sin_clasificar_dan_montevideo(conteos):  # noqa: F811
    barrio = next(t for t in conteos.obs.territorio_id if "/barrio_mvd/" in t)
    assert set(fallas(con_cambio(conteos.obs, "crim_hurtos", barrio, "2025", 1), conteos.restos)) == {"AC-C19"}
    sin_clasificar = conteos.restos[conteos.restos.nivel == "barrio_mvd"]
    assert set(sin_clasificar.tipo) <= {"SIN CLASIFICAR"} and "crim_homicidios" not in set(sin_clasificar.indicador)


# AC-C20
def test_ac_c20_falta_un_anio_o_hay_un_negativo(conteos):  # noqa: F811
    o = conteos.obs
    florida = "INE-2023/departamento/08"
    sin_uno = o[~((o.indicador == "crim_abigeatos") & (o.territorio_id == florida) & (o.periodo == "2016"))]
    assert fallas(sin_uno, conteos.restos)["AC-C20"] == f"faltan 1: crim_abigeatos 2016 {florida}"
    assert "crim_lesiones: sin valores" in fallas(o[o.indicador != "crim_lesiones"], conteos.restos)["AC-C20"]
    # una tasa negativa, infinita o vacía
    tasa = o[(o.indicador == "crim_hurtos") & (o.territorio_id == MVD)].assign(indicador=codigo_tasa("crim_hurtos"))
    for malo in (-1.0, float("inf"), float("nan")):
        tasas = tasa.assign(valor=[malo, *[1.0] * (len(tasa) - 1)])
        assert set(fallas(pd.concat([o, tasas]), conteos.restos)) == {"AC-C20"}
    assert not fallas(pd.concat([o, tasa.assign(valor=0.0)]), conteos.restos)


# AC-C21
def test_ac_c21_solo_advierte_las_diferencias_de_mas_de_1_por_ciento():
    obs = pd.DataFrame([(i, md.PAIS, a, v) for i, a, v in [
        ("crim_homicidios", "2024", 383.0), ("crim_homicidios", "2025", 376.0), ("crim_hurtos", "2024", 99.0),
        ("crim_violencia_domestica", "2025", 40_733.0)]], columns=["indicador", "territorio_id", "periodo", "valor"])
    cifras = [{"fuente": "AECA", "valores": {
        "crim_homicidios": {2024: 383, 2025: 371, 2030: 1}, "crim_hurtos": {2024: 100},
        "violencia_domestica_y_asociados": {2025: 43_445}}}]
    r = ctl.comparar_oficiales(obs, cifras)
    assert [(f["indicador"], f["anio"], f["advierte"], f["referencia"]) for f in r] == [
        ("crim_homicidios", 2024, False, False), ("crim_homicidios", 2025, True, False),
        ("crim_hurtos", 2024, False, False),  # 1 % justo no es más de 1 %
        ("crim_violencia_domestica", 2025, False, True)]  # concepto más amplio: referencia, sin advertencia
    assert ctl.advertencias_oficiales(r) == ["crim_homicidios 2025, país: 376 y la cifra oficial es 371 (+1,3 %; AECA)"]
    with pytest.raises(ValueError, match="crim_otro"):
        ctl.comparar_oficiales(obs, [{"fuente": "x", "valores": {"crim_otro": {2024: 1}}}])


def test_ac_c21_las_cifras_del_registro_son_de_indicadores_que_existen(conteos):  # noqa: F811
    cifras = yaml.safe_load((RAIZ / "fuentes" / "mi_delitos.yml").read_text(encoding="utf-8"))["cifras_oficiales"]
    r = ctl.comparar_oficiales(conteos.obs, cifras)
    assert {f["indicador"] for f in r} == set(md.INDICADORES)


# AC-C22
def test_ac_c22_el_reporte_tiene_todo(entorno):  # noqa: F811
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    texto = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    seccion = texto[texto.index(mc.MARCA):texto.index(mc.FIN)]
    assert "## Seguridad: delitos denunciados (MI)" in seccion
    assert f"| {HOM} | 2026-10-19T19:03:01 |" in seccion and f"| {OTROS} | 2026-10-20T18:05:19 |" in seccion
    assert "| 2013–2025 | 2026 (12 filas) |" in seccion and "| 2013–2025 | 2026 (73 filas) |" in seccion
    for parte in ("Filas sin seccional, por tipo: ", "CENTROS CARCELARIOS: ", "### Revisiones (AC-C7)", "### Advertencias",
                  "### Cifras oficiales, país (AC-C21)", "| AC-C17 Departamentos (+ cárceles en homicidios) = país | OK |"):
        assert parte in seccion, parte
    assert "FALLA" not in seccion and "y la cifra oficial es 383" in seccion  # el fixture tiene muy pocos homicidios
    o, _ = obs_mi(salida)
    o = o.set_index(["indicador", "territorio_id", "periodo"]).valor
    n, m = o["crim_homicidios", md.PAIS, "2025"], o["crim_homicidios", MVD, "2025"]
    t, u = o["crim_homicidios_tasa", md.PAIS, "2025"], o["crim_homicidios_tasa", MVD, "2025"]
    assert (f"| Homicidios dolosos consumados | 2025 | {ctl.num(n)} | {ctl.num(t, 1)} | {ctl.num(m)} | "
            f"{ctl.num(u, 1)} |") in seccion


def test_un_control_que_falla_frena_y_conserva_lo_publicado(entorno, monkeypatch):  # noqa: F811
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    antes = (salida / "observaciones.parquet").read_bytes()
    reporte = (salida / "reporte_validacion.md").read_bytes()
    contar = mc.contar_archivo

    def sin_restos(*a, **k):
        c = contar(*a, **k)
        c.restos = c.restos.iloc[:0]
        return c
    monkeypatch.setattr(mc, "contar_archivo", sin_restos)
    with pytest.raises(mc.ErrorCarga, match="AC-C17.*AC-C18"):
        correr(crudo, salida, "--forzar")
    assert (salida / "observaciones.parquet").read_bytes() == antes
    assert (salida / "reporte_validacion.md").read_bytes() == reporte
    ultima = Historial(salida).leer().iloc[-1]
    assert ultima.resultado == "error" and "AC-C17" in ultima.detalle


# los dos archivos se actualizan por separado: alcanza con que uno deje de traer un año
@pytest.mark.parametrize("nombre, archivo, pierde, conserva", [
    (HOM, "homicidios_dolosos_consumados.csv", "crim_homicidios", "crim_hurtos"),
    (OTROS, "otros-delitos-2.csv", "crim_hurtos", "crim_homicidios")])
def test_avisa_si_un_anio_publicado_deja_de_venir(entorno, nombre, archivo, pierde, conserva):  # noqa: F811
    crudo, salida = entorno
    assert correr(crudo, salida) == 0
    lineas = (FIX / archivo).read_text(encoding="utf-8-sig").splitlines(keepends=True)
    corto = "".join(x for x in lineas if ".2025" not in x and ".2026" not in x)
    capturar(crudo, nombre, FIX / archivo, "2026-12-01T10:00:00", corto)
    assert correr(crudo, salida) == 0
    anios = obs_mi(salida)[0].groupby("indicador").periodo.max()
    assert anios[pierde] < "2025" and anios[conserva] == "2025"
    texto = (salida / "reporte_validacion.md").read_text(encoding="utf-8")
    aviso = "años publicados antes que el archivo ya no trae completos: "
    assert f"{pierde}: {aviso}" in texto and f"{conserva}: {aviso}" not in texto


def test_avisa_si_un_delito_da_0_en_todo_el_pais(conteos):  # noqa: F811
    o = conteos.obs
    aviso = "crim_hurtos: 0 en todo el país en 2024; puede faltar en el archivo"
    o = o[o.periodo == "2024"]  # el fixture, recortado, tiene otros años sin hurtos
    assert aviso not in ctl.advertencias_de_anios(None, o)
    o = o.assign(valor=o.valor.where((o.indicador != "crim_hurtos") | (o.periodo != "2024"), 0))
    assert aviso in ctl.advertencias_de_anios(None, o)


# Los mismos controles sobre el archivo completo (captura del 2026-10-20)
def test_el_archivo_completo_pasa_los_controles(conteos_completos):  # noqa: F811
    assert not ctl.controles(conteos_completos.obs, conteos_completos.restos).fallas
