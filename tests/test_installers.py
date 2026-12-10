"""Los instaladores de Windows (Inno Setup) y de macOS (una imagen de disco con py-pdftools.app) tienen lo que
deben, aunque solo se hacen en su sistema (.github/workflows/installers.yml); la carpeta de cada uno se arma en
cualquier sistema con --stage-only, que aquí no se prueba (descarga cientos de MB)."""

from __future__ import annotations

import importlib.util
import plistlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / "packaging" / "installer"


def tool(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_windows_installer_script():
    iss = (INSTALLER / "py-pdftools.iss").read_text(encoding="utf-8")
    # (the AppId never changes: so Windows knows each version as the same program)
    assert "AppId={{C2BDCF32-2C91-4BE6-A40D-97138BBCA219}" in iss
    assert "PrivilegesRequired=lowest" in iss and "MinVersion=10.0" in iss
    assert '"compiler:Languages\\Spanish.isl"' in iss
    assert '"-s -m py_pdftools.gui"' in iss and "uninsdeletekey" in iss
    # PDFs in Open with, with a type of its own, taking no one's default program
    assert '#define ProgId "py-pdftools.pdf"' in iss
    assert "Software\\Classes\\.pdf\\OpenWithProgids" in iss and "uninsdeletevalue" in iss
    assert "slowdown" not in iss.lower()
    for define in ("AppVersion", "FileVersion", "SourceDir", "OutputDir", "OutputName"):
        assert f"/D{define}=" in (ROOT / "tools" / "bundle-installer.py").read_text(), define


def test_installer_tool():
    bundle = tool("bundle-installer")
    assert set(bundle.TRIPLES.values()) == set(bundle.PBS_SHA256)
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in bundle.PBS_SHA256.values())
    assert bundle.PYTHON_MINOR == "3.14"
    assert set(bundle.TRIPLES) == {("windows", "x64"), ("macos", "arm64")}  # (no Intel Mac: see MACOS_MINIMUM)
    assert bundle.name("windows", "x64") == f"py-pdftools-{bundle.VERSION}-windows-x64-setup.exe"
    assert bundle.name("macos", "arm64") == f"py-pdftools-{bundle.VERSION}-macos-arm64.dmg"
    plist = bundle.info_plist()
    assert plist["LSMinimumSystemVersion"] == "15.0" and plist["CFBundleExecutable"] == "py-pdftools"
    kinds = plist["CFBundleDocumentTypes"][0]
    assert kinds["CFBundleTypeExtensions"] == ["pdf"] and kinds["LSHandlerRank"] == "Alternate"
    plistlib.dumps(plist)  # (it is written without errors)
    assert "-m py_pdftools.gui" in bundle.MACOS_LAUNCHER
    compile((INSTALLER / "check.py").read_text(), "check.py", "exec")
    assert "slowdown" not in (ROOT / "tools" / "bundle-installer.py").read_text().lower()
    # (written in build/installers, not dist/, which keeps only the RPM, the ZIP and the .tar.gz)
    assert bundle.OUTPUT == ROOT / "build" / "installers"
    workflow = (ROOT / ".github" / "workflows" / "installers.yml").read_text()
    assert "dist/" not in workflow and "dist\\" not in workflow and "path: build/installers/*.exe" in workflow


def test_workflow_only_by_hand():
    """The installers are made only when the workflow is started by hand, kept as artifacts of the run: nothing
    adds them to a release, signs them or starts them from release.py."""
    release = (ROOT / "tools" / "release.py").read_text()
    workflow = (ROOT / ".github" / "workflows" / "installers.yml").read_text()
    assert "--system windows" in workflow and "--system macos --arch arm64" in workflow
    # (los dos trabajos de los instaladores, solo a mano; ninguno con una etiqueta)
    assert workflow.count("if: github.event_name == 'workflow_dispatch'  #") == 2
    assert "refs/tags/" not in workflow and "tags:" not in workflow
    # (ni subida a una versión, ni SignPath, ni permiso de escribir)
    for gone in ("gh release upload", "contents: write", "signpath", "SIGNPATH"):
        assert gone not in workflow
    assert "permissions:\n  contents: read\n" in workflow
    assert "--installers" not in release and "installers.yml" not in release
    # (y las pruebas en Windows y macOS solo a mano: un push o el lunes, solo Linux)
    assert "  windows:\n    # (Windows solo a mano, como macOS)\n    if: github.event_name == 'workflow_dispatch'\n" in workflow
    assert "          - ${{ github.event_name == 'workflow_dispatch' }}" in workflow


def test_the_installers_install_the_locked_versions(tmp_path, monkeypatch):
    """On its own system (pip) and with --stage-only (uv), the installer takes the versions of uv.lock with their
    sums (all systems' files: the markers and the wheels' tags choose), then the program, adding nothing."""
    bundle = tool("bundle-installer")
    calls, asked = [], []

    class Lock:
        @staticmethod
        def locked_requirements(folder, extras):
            asked.append(tuple(extras))
            return folder / "requirements.txt"

    monkeypatch.setattr(bundle, "_appimage_tool", lambda: Lock)
    monkeypatch.setattr(bundle, "prune", lambda site, system: None)
    monkeypatch.setattr(bundle.subprocess, "run", lambda command, **kw: calls.append(command))
    whl = tmp_path / "wheel" / "py_pdftools-1-py3-none-any.whl"
    for native in (True, False):
        calls.clear()
        bundle.install_packages(tmp_path / "python", "windows", "x64", whl, native)
        first, second = calls
        assert first[-3:] == ["--require-hashes", "-r", str(tmp_path / "wheel" / "lock" / "requirements.txt")]
        assert second[-1] == str(whl) and "--no-deps" in first and "--no-deps" in second
        assert "--only-binary" in first and "--only-binary" in second
    assert asked == [("signatures", "pdfium", "spelling")] * 2


def test_the_workflow_pins_what_it_runs():
    """installers.yml runs actions by the commit of a tag (named beside it), and pytest and Inno Setup in fixed
    versions (pytest, that of uv.lock)."""
    import tomllib

    workflow = (ROOT / ".github" / "workflows" / "installers.yml").read_text()
    uses = re.findall(r"uses: (\S+)(.*)", workflow)
    assert uses
    for action, comment in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", action) and re.fullmatch(r"  # v[\d.]+", comment), action
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    pytest_version = next(p["version"] for p in lock["package"] if p["name"] == "pytest")
    installs = re.findall(r"pip install --quiet (\S+)", workflow)
    assert installs and all(i == f"pytest=={pytest_version}" for i in installs)
    assert re.search(r"choco install innosetup --version [\d.]+ ", workflow)
