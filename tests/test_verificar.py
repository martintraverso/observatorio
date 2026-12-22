"""scripts/verificar.py: qué pasos corre según los archivos cambiados."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("verificar", RAIZ / "scripts" / "verificar.py")
verificar = importlib.util.module_from_spec(_spec)
sys.modules["verificar"] = verificar  # @dataclass lo busca ahí
_spec.loader.exec_module(verificar)


def nombres(archivos, **kw):
    return [p.nombre for p in verificar.plan(verificar.grupos(archivos), **kw)]


@pytest.mark.parametrize("archivos", [[], ["docs/SYSTEM.md"], ["README.md", "CLAUDE.md"], [".claude/proyecto.json"]])
def test_solo_docs_no_corre_nada(archivos):
    assert nombres(archivos) == []


def test_solo_app_no_rehace_la_web_ni_corre_pytest():
    assert nombres(["app/src/lib/datos.ts"]) == ["app: check", "app: vitest", "app: build", "app: e2e"]
    assert nombres(["app/src/lib/datos.ts"], e2e=False) == ["app: check", "app: vitest", "app: build"]


def test_tests_o_scripts_corren_solo_el_fixture():
    assert nombres(["tests/test_web.py"]) == ["ruff", "pytest (fixture)"]
    assert nombres(["scripts/publicar.py"]) == ["ruff", "pytest (fixture)"]


def test_un_cargador_rehace_la_web_y_corre_los_datos_completos():
    assert nombres(["pipeline/mec_anuario_cargar.py"]) == ["ruff", "pytest (fixture)", "web.py", "pytest (completo)"]
    assert nombres(["fuentes/mec_anuario_educacion.yml"]) == [
        "ruff", "pytest (fixture)", "web.py", "pytest (completo)"]


def test_web_py_cambia_lo_que_lee_la_app():
    n = nombres(["pipeline/web.py"])
    assert n == ["ruff", "pytest (fixture)", "web.py", "pytest (completo)",
                 "app: check", "app: vitest", "app: build", "app: e2e"]


def test_sin_web_py_no_corren_los_pasos_que_la_necesitan(tmp_path, monkeypatch):
    llamadas = []

    def falso(cmd, **kw):
        llamadas.append(cmd)
        return type("R", (), {"returncode": 1 if "pipeline/web.py" in cmd else 0})()

    monkeypatch.setattr(verificar.subprocess, "run", falso)
    pasos = verificar.plan({"datos", "app"})
    r = {n: e for n, e, _ in verificar.correr(pasos, tmp_path)}
    assert r["web.py"] == "FALLA"
    assert r["pytest (completo)"] == r["app: build"] == r["app: e2e"] == "SALTEADO"
    assert len(llamadas) == 1


# #427: en CI, un PR que solo toca la app o los docs no corre pytest (ruff sí, siempre)
@pytest.mark.parametrize("archivos", [
    ["app/src/lib/datos.ts"],
    ["docs/SYSTEM.md", "app/e2e/fichas.e2e.ts"],
    [".claude/skills/tomar-tarea/SKILL.md"],
    ["README.md", "app/README.md", "CLAUDE.md"],
])
def test_ci_saltea_pytest_si_todo_es_app_o_docs(archivos):
    corre, motivo = verificar.ci_corre_pytest(archivos)
    assert corre is False
    assert "no corre pytest" in motivo


@pytest.mark.parametrize("archivos", [
    ["pipeline/web.py"],
    ["tests/test_web.py"],
    ["fuentes/mi_delitos.yml"],
    ["scripts/verificar.py"],
    [".github/workflows/ci.yml"],
    [".github/actions/tippecanoe/action.yml"],
    ["app/src/lib/datos.ts", "pyproject.toml"],
    ["docs/PLAN.md", "otra/ruta/desconocida.txt"],
    ["requirements.txt"],
])
def test_ci_corre_pytest_si_hay_algo_fuera_de_app_y_docs(archivos):
    corre, motivo = verificar.ci_corre_pytest(archivos)
    assert corre is True
    assert motivo


def test_ci_sin_lista_de_archivos_corre_todo():
    # ante la duda (p. ej. un push a main, o git no pudo comparar) corre la suite entera
    assert verificar.ci_corre_pytest([])[0] is True
    assert verificar.ci_corre_pytest(None)[0] is True


def test_ci_escribe_la_decision_para_el_workflow(tmp_path, monkeypatch):
    salida, resumen = tmp_path / "out", tmp_path / "resumen.md"
    monkeypatch.setenv("GITHUB_OUTPUT", str(salida))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumen))
    monkeypatch.setattr(verificar, "cambiados", lambda base: ["app/src/lib/datos.ts", "docs/SYSTEM.md"])
    assert verificar.main(["--ci", "--base", "origin/main"]) == 0
    assert salida.read_text(encoding="utf-8").strip() == "pytest=false"
    assert "no corre pytest" in resumen.read_text(encoding="utf-8")
    monkeypatch.setattr(verificar, "cambiados", lambda base: ["pipeline/web.py"])
    assert verificar.main(["--ci", "--base", "origin/main"]) == 0
    assert salida.read_text(encoding="utf-8").strip().splitlines()[-1] == "pytest=true"


def test_ci_si_git_no_puede_comparar_corre_todo(tmp_path, monkeypatch):
    salida = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(salida))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    def falla(base):
        raise verificar.subprocess.CalledProcessError(128, ["git"])

    monkeypatch.setattr(verificar, "cambiados", falla)
    assert verificar.main(["--ci", "--base", "origin/main"]) == 0
    assert salida.read_text(encoding="utf-8").strip() == "pytest=true"


@pytest.mark.parametrize("commitear", [True, False])
def test_mover_un_archivo_a_app_cuenta_la_ruta_vieja(tmp_path, monkeypatch, commitear):
    # revisión de #445: sin --no-renames, git diff --name-only da solo la ruta nueva y saltearía pytest
    import subprocess

    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    (tmp_path / "pipeline").mkdir()
    (tmp_path / "pipeline" / "web.py").write_text("x = 1\n" * 50)
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("switch", "-q", "-c", "rama")
    (tmp_path / "app").mkdir()
    git("mv", "pipeline/web.py", "app/web.py")
    if commitear:
        git("commit", "-q", "-m", "mover")
    monkeypatch.setattr(verificar, "RAIZ", tmp_path)
    archivos = verificar.cambiados("main")
    assert {"pipeline/web.py", "app/web.py"} <= set(archivos)
    assert verificar.ci_corre_pytest(archivos)[0] is True
