"""Tests of the packaging: the versions agree, and the files that make the
RPM and the AppImage are sound."""

from __future__ import annotations

import os
import inspect
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from py_pdftools import __version__

ROOT = Path(__file__).resolve().parent.parent


def spec_field(name: str) -> str:
    m = re.search(rf"^{name}:\s*(\S+)", (ROOT / "packaging/py-pdftools.spec").read_text(), re.M)
    return m.group(1) if m else ""


def test_versions_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == __version__
    assert spec_field("Version") == __version__, "bump the spec: rpmdev-bumpspec -n VERSION"


def test_spec_changelog_has_this_version():
    changelog = (ROOT / "packaging/py-pdftools.spec").read_text().split("%changelog", 1)[1]
    first = next(line for line in changelog.splitlines() if line.startswith("*"))
    assert first.rstrip().endswith(f"- {__version__}-{spec_field('Release').split('%')[0]}")


@pytest.mark.skipif(not shutil.which("desktop-file-validate"), reason="desktop-file-utils not installed")
def test_desktop_file():
    r = subprocess.run(["desktop-file-validate", str(ROOT / "packaging/py-pdftools.desktop")],
                       capture_output=True, text=True)
    assert r.stdout + r.stderr == ""


def test_scripts_parse():
    assert subprocess.run(["bash", "-n", str(ROOT / "packaging/build-rpm.sh")]).returncode == 0
    for tool in ("release.py", "bundle-appimage.py", "bundle-deb.py", "bundle-flatpak.py"):
        compile((ROOT / "tools" / tool).read_text(), tool, "exec")


@pytest.mark.skipif(not shutil.which("rpmspec"), reason="rpm-build not installed")
def test_spec_parses():
    r = subprocess.run(["rpmspec", "-q", "--srpm", "--qf", "%{version}", str(ROOT / "packaging/py-pdftools.spec")],
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == __version__, r.stderr


def pinned_key() -> str:
    m = re.search(r'SIGNING_KEY="\$\{SIGNING_KEY:-([0-9A-F]{40})\}"', (ROOT / "packaging/build-rpm.sh").read_text())
    assert m, "build-rpm.sh must pin the project's signing key"
    return m.group(1)


@pytest.mark.skipif(not shutil.which("gpg"), reason="gpg not installed")
def test_the_shipped_key_is_the_pinned_one(tmp_path):
    r = subprocess.run(["gpg", "--batch", "--with-colons", "--show-keys",
                        str(ROOT / "packaging/RPM-GPG-KEY-py-pdftools")],
                       capture_output=True, text=True, env={"GNUPGHOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    fprs = [line.split(":")[9] for line in r.stdout.splitlines() if line.startswith("fpr:")]
    assert fprs and fprs[0] == pinned_key()


@pytest.mark.skipif(not all(shutil.which(t) for t in ("gpg", "git", "rpmbuild", "rpmspec")),
                    reason="gpg, git or rpm-build not installed")
def test_signing_without_the_key_says_how_to_import_it(tmp_path):
    """--sign uses only the pinned key: with an empty keyring it stops before building."""
    env = {"GNUPGHOME": str(tmp_path), "PATH": "/usr/bin:/bin", "RPMSIGN": "/bin/true"}
    r = subprocess.run(["bash", str(ROOT / "packaging/build-rpm.sh"), "--sign"], capture_output=True, text=True,
                       env=env)
    assert r.returncode == 1
    assert f"no secret key matching {pinned_key()}" in r.stderr and "gpg --import" in r.stderr


@pytest.mark.skipif(not (ROOT / "install").is_dir(), reason="the installers are not here")
def test_installers(tmp_path):
    """The installers parse, explain themselves, and refuse what they can't do."""
    sh = ROOT / "install/install.sh"
    assert subprocess.run(["bash", "-n", str(sh)]).returncode == 0
    # install.sh only finds a Python and runs install.py with it, which does the rest
    py = ROOT / "install/install.py"
    assert os.access(sh, os.X_OK) and os.access(py, os.X_OK)
    assert 'exec "$PYTHON" "$HERE/install.py" "$@"' in sh.read_text()
    r = subprocess.run(["bash", str(sh), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "--uninstall" in r.stdout and "#" not in r.stdout
    r = subprocess.run(["bash", str(sh), "--unisntall"], capture_output=True, text=True,
                       env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]})
    assert r.returncode == 1 and "unknown option: --unisntall" in r.stderr
    r = subprocess.run(["bash", str(sh), "--python"], capture_output=True, text=True)
    assert r.returncode == 1 and "--python needs a Python" in r.stderr
    # with no Python at all on the PATH (only what the starter itself needs)
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("uname", "dirname"):
        (tools / name).symlink_to(shutil.which(name))
    r = subprocess.run(["/bin/bash", str(sh)], capture_output=True, text=True,
                       env={"HOME": str(tmp_path), "PATH": str(tools)})
    assert r.returncode == 1 and "needs Python 3.14 or later" in r.stderr and "uv python install" in r.stderr
    r = subprocess.run(["bash", str(sh), "--python", str(tmp_path / "none")], capture_output=True, text=True,
                       env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 1 and "3.14 or later" in r.stderr
    assert not (tmp_path / ".local").exists()  # (nothing made)
    ps1 = (ROOT / "install/install.ps1").read_text()
    assert "param(" in ps1 and "-m py_pdftools.gui" in ps1 and "LOCALAPPDATA" in ps1
    assert ps1.isascii()  # (Windows PowerShell reads a file without a BOM as ANSI)
    assert "install.ps1" in (ROOT / "install/install.bat").read_text()


def test_the_manual_is_up_to_date():
    """The manual pages are the help of the command line (tools/manpage.py)."""
    import sys

    r = subprocess.run([sys.executable, str(ROOT / "tools/manpage.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(not shutil.which("appstreamcli"), reason="appstream not installed")
def test_metainfo():
    r = subprocess.run(["appstreamcli", "validate", "--no-net", "--pedantic",
                        str(ROOT / "packaging/io.github.nivaca.py-pdftools.metainfo.xml")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_icons():
    """The icons of every size, made from the SVG by tools/icons.py, for the menus, macOS and Windows."""
    icons = ROOT / "src/py_pdftools/icons"
    for n in (16, 22, 24, 32, 48, 64, 96, 128, 192, 256, 512):
        assert (icons / f"linux/hicolor/{n}x{n}/apps/py-pdftools.png").is_file()
    assert (icons / "linux/hicolor/scalable/apps/py-pdftools.svg").read_bytes() == (icons / "py-pdftools.svg").read_bytes()
    assert (icons / "macos/py-pdftools.icns").read_bytes()[:4] == b"icns"
    assert (icons / "windows/py-pdftools.ico").is_file()


@pytest.mark.skipif(shutil.which("bash") is None or __import__("os").name == "nt", reason="AppRun is bash, for Linux")
def test_the_appimage_starts_the_window_or_the_command_line(tmp_path):
    """The AppImage's AppRun: the window with nothing, a file (with a place, too) or --background; any other
    word, a command of the command line (also those added after AppRun was written)."""
    import importlib.util
    import subprocess

    spec = importlib.util.spec_from_file_location("bundle", ROOT / "tools" / "bundle-appimage.py")
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    fake = tmp_path / "python"
    fake.write_text('#!/bin/bash\necho "$2"\n')  # (says which module it was asked to run)
    fake.chmod(0o755)
    apprun = tmp_path / "AppRun"
    apprun.write_text(bundle.APPRUN % {"python": "python", "x11": bundle.X11_FOLDER})
    apprun.chmod(0o755)
    book = tmp_path / "book.pdf"
    book.write_bytes(b"%PDF-1.4\n")

    def module(*args):
        return subprocess.run([str(apprun), *args], capture_output=True, text=True, check=True,
                              env={"PATH": "/usr/bin:/bin"}).stdout.strip()

    assert module() == "py_pdftools.gui"
    assert module(str(book)) == module(f"{book}#page=3") == module("--background") == "py_pdftools.gui"
    for command in ("impose", "combine", "export", "pdf-version", "form", "ocr", "--help"):
        assert module(command, "x") == "py_pdftools", command


def test_keep_in_dist(tmp_path):
    """dist/ keeps the newest source package, ZIP and signed Firefox extension, in place of older ones; anything
    else there stays; a release without the extension still keeps the rest."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    out = tmp_path / "build" / "release"
    out.mkdir(parents=True)
    for made, _ in release.KEPT:
        (tmp_path / made).write_text("new")
    dist = tmp_path / "dist"
    dist.mkdir()
    assert release.keep_in_dist(tmp_path) == 0 and not list(dist.glob("*.xpi"))  # (no extension made: fine)
    (tmp_path / release.XPI).write_text("new")
    (dist / "py-pdftools-firefox-0.0.1.xpi").write_text("old")
    (dist / "py_pdftools-0.0.1.tar.gz").write_text("old")
    (dist / "py-pdftools-0.0.1.zip").write_text("old")
    (dist / "py-pdftools-0.0.1-1.fc45.noarch.rpm").write_text("rpm")
    assert release.keep_in_dist(tmp_path) == 0
    names = sorted(p.name for p in dist.iterdir())
    assert names == sorted(["py-pdftools-0.0.1-1.fc45.noarch.rpm", Path(release.SDIST).name, Path(release.ZIP).name,
                            Path(release.XPI).name])


def test_the_flatpak_starts_the_window_or_the_command_line(tmp_path):
    """The command of the Flatpak does what the AppImage's AppRun does; its manifest names the files it installs."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("bundle_flatpak", ROOT / "tools" / "bundle-flatpak.py")
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    # (un python3 de mentira, primero en el PATH: dice qué módulo se le pidió)
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "python3"
    fake.write_text('#!/bin/bash\necho "$2"\n')
    fake.chmod(0o755)
    launcher = tmp_path / "py-pdftools-run"
    launcher.write_text(bundle.LAUNCHER)
    launcher.chmod(0o755)
    book = tmp_path / "book.pdf"
    book.write_bytes(b"%PDF-1.4\n")

    def module(*args):
        return subprocess.run([str(launcher), *args], capture_output=True, text=True, check=True,
                              env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"}).stdout.strip()

    assert module() == module(str(book)) == module(f"{book}#page=3") == module("--background") == "py_pdftools.gui"
    assert module("--firefox-host", "x") == "py_pdftools.core.bridge"
    for command in ("impose", "combine", "ocr", "--help", "--version"):
        assert module(command, "x") == "py_pdftools", command
    # Manifest: the app id is the metainfo's, and every file it takes from the tree is there
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("")
    made = bundle.manifest(tmp_path / "py_pdftools-0-py3-none-any.whl", launcher, requirements)
    assert made["app-id"] == bundle.APP_ID and (ROOT / "packaging" / f"{bundle.APP_ID}.metainfo.xml").is_file()
    assert f"<id>{bundle.APP_ID}</id>" in (ROOT / "packaging" / f"{bundle.APP_ID}.metainfo.xml").read_text()
    for source in made["modules"][0]["sources"][1:]:
        assert Path(source["path"]).exists(), source
    assert made["command"] == "py-pdftools-run" and "--share=network" in made["finish-args"]
    # (the locked versions, each file checked by its sum; the program after them, adding nothing)
    commands = made["modules"][0]["build-commands"]
    assert "--no-deps --ignore-installed --require-hashes -r requirements.txt" in commands[0]
    assert commands[1].endswith("--no-deps 'py_pdftools-0-py3-none-any.whl'")


def load_tool(name: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_appimage_downloads_are_pinned_and_checked(tmp_path, monkeypatch):
    """The Python, appimagetool and the runtime of the AppImage are fixed files with their SHA-256 (no moving
    "continuous"); the sum is checked on every use: a cached file that changed is downloaded again, and a
    download that is not the file expected stops the build, says how to change the pin, and leaves nothing."""
    import hashlib

    bundle = load_tool("bundle-appimage")
    assert "/continuous/" not in bundle.APPIMAGETOOL and f"/{bundle.APPIMAGETOOL_VERSION}/" in bundle.APPIMAGETOOL
    # (the runtime too: appimagetool would take the one of "continuous", unchecked)
    assert "/continuous/" not in bundle.RUNTIME and f"/{bundle.RUNTIME_VERSION}/" in bundle.RUNTIME
    source_of_bundle = inspect.getsource(bundle.bundle)
    assert "runtime()" in source_of_bundle and '"--runtime-file"' in source_of_bundle
    for digest in (bundle.PYTHON_SHA256, bundle.APPIMAGETOOL_SHA256, bundle.RUNTIME_SHA256):
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert bundle.PYTHON_URL.endswith("/" + bundle.PYTHON_APPIMAGE)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    source = tmp_path / "upstream.AppImage"
    source.write_bytes(b"the real one")
    good = hashlib.sha256(b"the real one").hexdigest()
    cached = bundle.cache_dir() / "tool.AppImage"
    url = source.as_uri()
    # (in the cache, but changed: deleted, downloaded again, checked)
    cached.write_bytes(b"tampered")
    assert bundle.download(url, cached, good, "update it").read_bytes() == b"the real one"
    # (in the cache and right: no download)
    source.unlink()
    assert bundle.download(url, cached, good, "update it") == cached and cached.stat().st_mode & 0o100
    # (upstream made it again: refused, with the way to update the pin)
    source.write_bytes(b"rebuilt")
    cached.write_bytes(b"tampered")
    with pytest.raises(OSError, match="its SHA-256 is .*: it was deleted. If it was made again upstream, update it"):
        bundle.download(url, cached, good, "update it")
    assert not cached.exists() and not list(bundle.cache_dir().glob("*.tmp"))
    source.unlink()
    with pytest.raises(OSError, match="if the file is no longer there, update it"):
        bundle.download(url, cached, good, "update it")


def fake_deb(files: dict, links: dict) -> bytes:
    """A Debian package with FILES {path: bytes} and LINKS {path: target} in its data.tar.xz."""
    import io
    import tarfile

    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as t:
        for path, contents in files.items():
            info = tarfile.TarInfo("./" + path)
            info.size = len(contents)
            t.addfile(info, io.BytesIO(contents))
        for path, target in links.items():
            info = tarfile.TarInfo("./" + path)
            info.type, info.linkname = tarfile.SYMTYPE, target
            t.addfile(info)
    out = b"!<arch>\n"
    for name, body in (("debian-binary", b"2.0\n"), ("data.tar.xz", data.getvalue())):
        out += f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(body):<10}`\n".encode() + body
        out += b"\n" if len(body) % 2 else b""
    return out


def test_the_appimage_carries_the_x11_libraries(tmp_path, monkeypatch):
    """The X11 libraries that Qt needs and many systems lack (libxcb-cursor ...): pinned Debian packages, each
    library under its soname, with the copyright notice of its package; a wrong sum stops the build."""
    import hashlib

    bundle = load_tool("bundle-appimage")
    for rel, digest in bundle.X11_DEBS:
        assert rel.startswith("pool/main/") and re.fullmatch(r"[0-9a-f]{64}", digest)
    assert bundle.X11_HOOK.is_file() and "PY_PDFTOOLS_X11_LIBS" in bundle.APPRUN
    lib = "usr/lib/x86_64-linux-gnu/"
    deb = fake_deb({lib + "libxcb-cursor.so.0.0.0": b"ELF cursor",
                    "usr/share/doc/libxcb-cursor0/copyright": b"MIT notice",
                    "usr/share/doc/libxcb-cursor0/README": b"text"},
                   {lib + "libxcb-cursor.so.0": "libxcb-cursor.so.0.0.0"})
    source = tmp_path / "pool" / "libxcb-cursor0_0.1_amd64.deb"
    source.parent.mkdir()
    source.write_bytes(deb)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(bundle, "DEBIAN", tmp_path.as_uri() + "/")
    monkeypatch.setattr(bundle, "X11_DEBS", (("pool/" + source.name, hashlib.sha256(deb).hexdigest()),))
    out = tmp_path / "libs"
    bundle.x11_libs(out)
    # (el enlace se sigue; del paquete, nada más que su aviso de copyright)
    assert sorted(p.name for p in out.iterdir()) == ["copyright", "libxcb-cursor.so.0"]
    assert (out / "libxcb-cursor.so.0").read_bytes() == b"ELF cursor"
    assert (out / "copyright" / "libxcb-cursor0").read_bytes() == b"MIT notice"
    monkeypatch.setattr(bundle, "X11_DEBS", (("pool/" + source.name, "0" * 64),))
    with pytest.raises(OSError, match="SHA-256"):
        bundle.x11_libs(tmp_path / "other")
    with pytest.raises(OSError, match="not a Debian package"):
        bundle.deb_files(b"not an archive")


def test_the_x11_hook_keeps_the_sitecustomize(tmp_path, monkeypatch):
    """The hook goes after what the Python's sitecustomize.py had; without its folder it loads nothing."""
    import importlib.util

    bundle = load_tool("bundle-appimage")
    monkeypatch.setattr(bundle, "x11_libs", lambda folder: folder.mkdir(parents=True))
    site = tmp_path / "site-packages"
    site.mkdir()
    (site / "sitecustomize.py").write_text("OLD = 1\n")
    bundle.add_x11_libs(tmp_path, site)
    text = (site / "sitecustomize.py").read_text()
    assert text.startswith("OLD = 1\n") and "def _py_pdftools_x11_libs(" in text
    assert (tmp_path / bundle.X11_FOLDER).is_dir()
    monkeypatch.delenv("PY_PDFTOOLS_X11_LIBS", raising=False)
    spec = importlib.util.spec_from_file_location("x11_hook", bundle.X11_HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    assert hook._py_pdftools_x11_libs() == [] == hook._py_pdftools_x11_libs(str(tmp_path / "none"))
    # (the .deb, made from the AppImage, points to them too)
    assert 'PY_PDFTOOLS_X11_LIBS="$APPDIR/opt/x11-libs"' in load_tool("bundle-deb").LAUNCHER


@pytest.mark.skipif(not shutil.which("uv"), reason="uv not installed")
def test_the_bundles_install_the_locked_versions(tmp_path, monkeypatch):
    """The AppImage installs the versions of uv.lock, every one with its sums, and then the program with
    --no-deps; the program itself is not in the list."""
    bundle = load_tool("bundle-appimage")
    path = bundle.locked_requirements(tmp_path)
    lines = [line for line in path.read_text().splitlines() if line and not line.lstrip().startswith("#")]
    names = [line.split("==")[0] for line in lines if not line.startswith(" ")]
    assert {"pymupdf", "pikepdf", "reportlab", "pyside6-essentials", "pyhanko", "pypdfium2", "pyenchant"} <= set(names)
    assert "py-pdftools" not in names
    assert all("==" in line for line in lines if not line.startswith(" "))
    assert all("--hash=sha256:" in line for line in lines if line.startswith(" "))
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    versions = {p["name"]: p["version"] for p in lock["package"]}
    for line in lines:
        if not line.startswith(" "):
            name, version = line.split(";")[0].split(" ")[0].split("==")
            assert versions[name] == version, name
    # pip: first the list, every file checked; then the wheel, adding nothing
    appdir = tmp_path / "appdir"
    python = appdir / "opt/python3.14/bin/python3.14"
    python.parent.mkdir(parents=True)
    python.write_text("")
    (appdir / "opt/python3.14/lib/python3.14/site-packages").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(bundle.subprocess, "run", lambda command, **kw: calls.append(command))
    monkeypatch.setattr(bundle, "ROOT", tmp_path)  # (no icons there: it stops after pip, which is enough here)
    with pytest.raises(FileNotFoundError):
        bundle.make_appdir(appdir, tmp_path / "py_pdftools-1-py3-none-any.whl", path)
    assert calls[0][-3:] == ["--require-hashes", "-r", str(path)] and "--no-deps" in calls[0]
    assert calls[1][-1] == str(tmp_path / "py_pdftools-1-py3-none-any.whl") and "--no-deps" in calls[1]


@pytest.mark.skipif(not all(shutil.which(t) for t in ("rpmbuild", "rpmkeys", "rpmsign", "gpg")),
                    reason="rpm-build, rpm-sign or gpg not installed")
def test_an_unsigned_rpm_does_not_pass_the_check(tmp_path):
    """build-rpm.sh's check of the signed RPMs (verify_rpms, run on its own): an RPM signed by the key passes;
    one with no signature, or signed by another key, stops it (rpm 4 says "digests OK" of an unsigned one, and
    exits 0)."""
    script = (ROOT / "packaging/build-rpm.sh").read_text()
    die = re.search(r"(?m)^die\(\) \{.*\}$", script).group(0)
    verify = re.search(r"(?ms)^verify_rpms\(\) \{.*?^\}$", script).group(0)
    top = tmp_path / "top"
    (top / "SPECS").mkdir(parents=True)
    spec = top / "SPECS/tiny.spec"
    spec.write_text("Name: tiny\nVersion: 1\nRelease: 1\nSummary: tiny\nLicense: GPL-3.0-or-later\n"
                    "BuildArch: noarch\n%description\ntiny\n%install\nmkdir -p %{buildroot}/usr/share/tiny\n"
                    "echo hi > %{buildroot}/usr/share/tiny/x\n%files\n/usr/share/tiny/x\n"
                    "%changelog\n* Thu Dec 10 2026 Test <t@example.org> - 1-1\n- test\n")
    r = subprocess.run(["rpmbuild", "--define", f"_topdir {top}", "-bb", str(spec)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    unsigned = next(top.glob("RPMS/noarch/*.rpm"))
    # (a key made for the test, in a GNUPGHOME of its own; never the user's)
    home = Path(__import__("tempfile").mkdtemp(prefix="rpm-test-", dir="/tmp"))
    home.chmod(0o700)
    env = {"GNUPGHOME": str(home), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    try:
        keys = []
        for name in ("Good", "Other"):
            subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-gen-key", f"{name} <{name}@example.org>",
                            "ed25519", "sign", "never"], env=env, check=True, capture_output=True)
        out = subprocess.run(["gpg", "--batch", "--with-colons", "--list-secret-keys"], env=env, check=True,
                             capture_output=True, text=True).stdout
        keys = [line.split(":")[9] for line in out.splitlines() if line.startswith("fpr")]
        public = tmp_path / "KEY"
        public.write_bytes(subprocess.run(["gpg", "--batch", "--armor", "--export", keys[0]], env=env, check=True,
                                          capture_output=True).stdout)
        signed = {}
        for fpr in keys:
            signed[fpr] = tmp_path / f"{fpr}.rpm"
            shutil.copy(unsigned, signed[fpr])
            subprocess.run(["rpmsign", "--define", f"_gpg_name {fpr}", "--define", f"_gpg_path {home}",
                            "--addsign", str(signed[fpr])], env=env, check=True, capture_output=True)

        def check(rpm: Path):
            return subprocess.run(["bash", "-c", f'set -euo pipefail\n{die}\n{verify}\nverify_rpms "$@"', "x",
                                   str(public), str(rpm)], capture_output=True, text=True, env=env)

        assert check(signed[keys[0]]).returncode == 0
        r = check(unsigned)
        assert r.returncode == 1 and "tiny-1-1.noarch.rpm" in r.stderr
        r = check(signed[keys[1]])
        assert r.returncode == 1 and "does not verify" in r.stderr
    finally:
        subprocess.run(["gpgconf", "--kill", "all"], env=env, capture_output=True)
        shutil.rmtree(home, ignore_errors=True)


def test_the_rpm_ships_the_key_it_was_checked_with():
    """With the project's key, build-rpm.sh puts packaging/'s own key file beside the RPMs (not a new export) and
    checks them with it."""
    script = (ROOT / "packaging/build-rpm.sh").read_text()
    assert 'cp "$DIR/packaging/RPM-GPG-KEY-py-pdftools" "$TOP/RPM-GPG-KEY-py-pdftools"' in script
    assert 'verify_rpms "$TOP/RPM-GPG-KEY-py-pdftools" "${RPMS[@]}"' in script
    assert "_pkgverify_level signature" in script and "' signatures OK$'" in script
