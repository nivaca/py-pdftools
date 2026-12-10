"""install/install.py, el instalador desde el código fuente (Linux y macOS): las carpetas que elige, los enlaces
de las órdenes, la entrada del menú y sus iconos, la aplicación de macOS y lo que quita, todo en una carpeta
personal hecha para la prueba. No hace el entorno ni llama a pip: eso lo prueba installers.yml."""

from __future__ import annotations

import importlib.util
import os
import plistlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (ROOT / "install" / "install.py").is_file(), reason="the installers are not here")


@pytest.fixture
def installer(tmp_path, monkeypatch):
    """The module install.py, with a home folder of the test's own."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))  # (no update-desktop-database, no iconutil)
    (tmp_path / "home").mkdir()
    spec = importlib.util.spec_from_file_location("installer", ROOT / "install" / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_places(installer, tmp_path, monkeypatch):
    home = tmp_path / "home"
    where = installer.places("linux")
    assert where["venv"] == home / ".local/share/py-pdftools/venv"
    assert where["applications"] == home / ".local/share/applications"
    assert where["bin"] == home / ".local/bin"
    # ~/bin, when it exists; XDG_DATA_HOME, unless empty
    (home / "bin").mkdir()
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    where = installer.places("linux")
    assert where["bin"] == home / "bin" and where["venv"] == tmp_path / "data/py-pdftools/venv"
    monkeypatch.setenv("XDG_DATA_HOME", "")
    assert installer.places("linux")["data"] == home / ".local/share/py-pdftools"
    mac = installer.places("macos")
    assert mac["venv"] == home / "Library/Application Support/py-pdftools/venv"
    assert mac["app"] == home / "Applications/py-pdftools.app"


def test_good_python(installer, tmp_path):
    assert installer.good_python(sys.executable)
    assert not installer.good_python(str(tmp_path / "none"))


def test_links(installer, tmp_path, capsys):
    where = installer.places("linux")
    installer.link_command("py-pdftools", where)
    link = where["bin"] / "py-pdftools"
    assert os.readlink(link) == str(where["venv"] / "bin/py-pdftools")
    assert "is not on your PATH" in capsys.readouterr().out
    # a link elsewhere is replaced; a file is left alone
    gui = where["bin"] / "py-pdftools-gui"
    gui.symlink_to("/elsewhere")
    installer.link_command("py-pdftools-gui", where)
    assert os.readlink(gui) == str(where["venv"] / "bin/py-pdftools-gui")
    assert "which pointed to /elsewhere" in capsys.readouterr().out
    gui.unlink()
    gui.write_text("mine")
    installer.link_command("py-pdftools-gui", where)
    assert gui.read_text() == "mine" and "is not a link" in capsys.readouterr().err


def test_menu_and_uninstall(installer, tmp_path, capsys):
    where = installer.places("linux")
    for command in installer.COMMANDS:
        installer.link_command(command, where)
    installer.menu_linux(where)
    entry = (where["applications"] / "py-pdftools.desktop").read_text()
    assert f'\nExec="{where["venv"]}/bin/py-pdftools-gui" %f\n' in entry
    assert entry.count("Exec=") == (ROOT / "packaging/py-pdftools.desktop").read_text().count("Exec=")
    icon = where["hicolor"] / "48x48/apps/py-pdftools.png"
    assert icon.read_bytes() == (installer.ICONS / "48x48/apps/py-pdftools.png").read_bytes()
    # a file of the user's own in ~/.local/bin stays; the settings are not touched
    (where["bin"] / "other").write_text("x")
    (where["venv"] / "bin").mkdir(parents=True)
    installer.uninstall()
    out = capsys.readouterr().out
    assert not (where["bin"] / "py-pdftools").is_symlink() and not where["venv"].exists()
    assert not where["data"].exists() and (where["bin"] / "other").exists()
    assert not (where["applications"] / "py-pdftools.desktop").exists() and not icon.exists()
    assert "its icons" in out and "The settings were kept" in out


def test_uninstall_leaves_what_is_not_its_own(installer, capsys):
    where = installer.places("linux")
    where["bin"].mkdir(parents=True)
    (where["bin"] / "py-pdftools").symlink_to("/elsewhere/py-pdftools")
    where["applications"].mkdir(parents=True)
    (where["applications"] / "py-pdftools.desktop").write_text("[Desktop Entry]\nExec=py-pdftools-gui %f\n")
    installer.uninstall()
    assert (where["bin"] / "py-pdftools").is_symlink()
    assert (where["applications"] / "py-pdftools.desktop").exists()
    assert "its icons" not in capsys.readouterr().out


def test_app_macos(installer):
    where = installer.places("macos")
    installer.app_macos(where, version="1.2.3")
    app = where["app"]
    starter = app / "Contents/MacOS/py-pdftools"
    assert starter.stat().st_mode & 0o777 == 0o755
    assert starter.read_text() == f'#!/bin/sh\nexec "{where["venv"]}/bin/python" -m py_pdftools.gui "$@"\n'
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleShortVersionString"] == "1.2.3" and info["CFBundleExecutable"] == "py-pdftools"
    # every size of the .icns has its PNG among the icons
    for _name, size in installer.ICONSET:
        assert (installer.ICONS / f"{size}x{size}/apps/py-pdftools.png").is_file()


def test_options(installer, capsys):
    with pytest.raises(SystemExit, match="unknown option: --unisntall"):
        installer.main(["--unisntall"])
    with pytest.raises(SystemExit, match="needs Python 3.14 or later"):
        installer.install("/nonexistent/python")


def test_exec_is_escaped(installer, tmp_path, monkeypatch):
    """A path with quotes, $, ` , backslashes or % goes into Exec= escaped as the Desktop Entry spec asks, and
    reads back as the same path; uninstall still knows the entry as its own."""
    import re

    home = tmp_path / 'h"o$m`e\\x %u'
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    where = installer.places("linux")
    line = installer.exec_line(where["venv"])
    assert line.startswith('Exec="') and line.endswith('" %f')
    # lo que haría un lector del archivo: el escape de las cadenas, luego las comillas y %%
    value = line.removeprefix("Exec=")
    unescaped = re.sub(r"\\(.)", r"\1", value)  # (\\ -> \, the string rule)
    quoted = re.match(r'"((?:[^"\\]|\\.)*)"', unescaped).group(1)
    argument = re.sub(r'\\([\\"`$])', r"\1", quoted).replace("%%", "%")
    assert argument == str(where["venv"] / "bin/py-pdftools-gui")
    assert value.count("%%") == 1 and "%u" not in value.replace("%%", "")
    # (an ordinary path is written as before)
    assert installer.exec_line(Path("/home/a/venv")) == 'Exec="/home/a/venv/bin/py-pdftools-gui" %f'
    with pytest.raises(SystemExit, match="control character"):
        installer.exec_line(Path("/home/a\nb/venv"))
    installer.menu_linux(where)
    entry = where["applications"] / "py-pdftools.desktop"
    assert f"\n{line}\n" in entry.read_text()
    installer.uninstall()
    assert not entry.exists()


def test_uninstall_on_macos_leaves_another_app(installer, monkeypatch, capsys):
    """On macOS, uninstall and install leave alone a py-pdftools.app whose starter doesn't run this
    environment (the one of the disk image, copied into ~/Applications); this one's own is removed."""
    monkeypatch.setattr(installer, "system", lambda: "macos")
    where = installer.places("macos")
    app = where["app"]
    starter = app / "Contents/MacOS/py-pdftools"
    starter.parent.mkdir(parents=True)
    starter.write_text('#!/bin/sh\nexec "$here/python/bin/python3" -m py_pdftools.gui "$@"\n')
    installer.uninstall()
    assert starter.exists()
    installer.app_macos(where, version="1.2.3")
    assert "is not the one of this environment" in capsys.readouterr().err
    assert starter.read_text().startswith('#!/bin/sh\nexec "$here')
    # the one this made goes
    import shutil

    shutil.rmtree(app)
    installer.app_macos(where, version="1.2.3")
    assert installer.app_is_ours(app, where["venv"])
    installer.app_macos(where, version="1.2.4")  # (an update replaces it)
    assert plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleVersion"] == "1.2.4"
    installer.uninstall()
    assert not app.exists()
