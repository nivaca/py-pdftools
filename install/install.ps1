<#
Installs py-pdftools from this folder of its source, for this user, on
Windows, to run with Python (3.14 or later): no binaries are built.

    install\install.bat                     install, or update
    install\install.bat -Python C:\...\python.exe   with that Python
    install\install.bat -Desktop            also a shortcut on the desktop
    install\install.bat -Uninstall          remove what it installed

(install.bat runs this script, install.ps1, with PowerShell. The options
may also be written as with install.sh: --uninstall, --desktop, --python.)

It makes a virtual environment of its own, %LOCALAPPDATA%\py-pdftools\venv,
and installs py-pdftools in it, with PyMuPDF, pikepdf, reportlab and PySide6 from PyPI (so it
needs internet the first time); then it adds py-pdftools to the Start menu.
Nothing needs to be run as administrator, and nothing is put anywhere
else; the settings (%APPDATA%\py-pdftools) are never touched.

py-pdftools: Copyright (C) 2026 Nicolas Vaughan <nicolasvaughan@proton.me>
SPDX-License-Identifier: GPL-3.0-or-later (see LICENSE)
#>

# (PositionalBinding off: a word that is not one of these options, such as --uninstall written as for
# install.sh, would otherwise be taken as the Python to use, and the script would say Python is missing)
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Python = "",
    [switch]$Desktop,
    [switch]$Uninstall,
    [switch]$Help,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest = @()
)

$ErrorActionPreference = "Stop"

# The options as install.sh writes them (--uninstall, --desktop, --python X, --help); any other word is an error.
for ($i = 0; $i -lt $Rest.Count; $i++) {
    switch ($Rest[$i].ToLowerInvariant()) {
        { $_ -in "--uninstall", "/uninstall" } { $Uninstall = $true; continue }
        { $_ -in "--desktop", "/desktop" } { $Desktop = $true; continue }
        { $_ -in "--help", "-h", "/?", "/help" } { $Help = $true; continue }
        { $_ -in "--python", "/python" } {
            if ($i + 1 -ge $Rest.Count) {
                Write-Host "install.ps1: --python needs the path of a python.exe" -ForegroundColor Red
                exit 1
            }
            $i++
            $Python = $Rest[$i]
            continue
        }
        default {
            Write-Host "install.ps1: unknown option: $($Rest[$i]) (see install\install.bat -Help)" -ForegroundColor Red
            exit 1
        }
    }
}
$Name = "py-pdftools"
$Root = Split-Path -Parent $PSScriptRoot
$Data = Join-Path $env:LOCALAPPDATA $Name
$Venv = Join-Path $Data "venv"
$Icon = Join-Path $Data "$Name.ico"
$StartMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "$Name.lnk"
$OnDesktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "$Name.lnk"

function Say($text) { Write-Host "==> $text" }

function Fail($text) {
    Write-Host "install.ps1: $text" -ForegroundColor Red
    exit 1
}

# ----------------------------------------------------------------- Python

# The full path of a Python 3.14 or later with venv and pip, run as COMMAND (an array:
# the program and its arguments, such as "py", "-3.14"), or $null.
function Test-Python([string[]]$command) {
    $program = $command[0]
    $arguments = @()
    if ($command.Count -gt 1) { $arguments = $command[1..($command.Count - 1)] }
    try {
        $out = & $program @arguments -c "import sys, venv, ensurepip; print(sys.executable) if sys.version_info >= (3, 14) else None" 2>$null
    } catch {
        return $null
    }
    if ($LASTEXITCODE -eq 0 -and $out) { return ($out | Select-Object -Last 1).Trim() }
    return $null
}

# 3.14 first, the version py-pdftools is tested with (a newer one may still lack the wheels of a library); a
# newer one only when there is no 3.14.
function Find-Python {
    $candidates = @(@("py", "-3.14"), @("py", "-3.15"), @("py", "-3.16"), @("python"), @("python3"))
    foreach ($candidate in $candidates) {
        if (Get-Command $candidate[0] -ErrorAction SilentlyContinue) {
            $found = Test-Python $candidate
            if ($found) { return $found }
        }
    }
    return $null
}

function No-Python {
    Write-Host "install.ps1: py-pdftools needs Python 3.14 or later." -ForegroundColor Red
    Write-Host "  Install it from https://www.python.org/downloads/windows/ (the Python install"
    Write-Host "  manager, or the installer of 3.14), and run this again; or give it with -Python."
    exit 1
}

# ----------------------------------------------------------------- installing

# The icon of the shortcuts: an .ico made of the PNG icons (an .ico may hold PNGs as they are).
$MakeIcon = @'
import struct, sys
from pathlib import Path
icons, target = Path(sys.argv[1]), Path(sys.argv[2])
pngs = [(icons / f"{s}x{s}" / "apps" / "py-pdftools.png").read_bytes() for s in (16, 24, 32, 48, 64, 128, 256)]
sizes = (16, 24, 32, 48, 64, 128, 256)
head = struct.pack("<HHH", 0, 1, len(pngs))
offset = 6 + 16 * len(pngs)
entries = b""
for size, png in zip(sizes, pngs):
    entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
    offset += len(png)
target.write_bytes(head + entries + b"".join(pngs))
'@

function New-Shortcut([string]$path) {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($path)
    # (pythonw: no console window; -m py_pdftools.gui: the window)
    $link.TargetPath = Join-Path $Venv "Scripts\pythonw.exe"
    $link.Arguments = "-m py_pdftools.gui"
    $link.WorkingDirectory = $HOME
    $link.IconLocation = "$Icon,0"
    $link.Description = "Edit PDF documents"
    $link.Save()
}

function Install-PyPdftools {
    if (-not ((Test-Path (Join-Path $Root "pyproject.toml")) -and (Test-Path (Join-Path $Root "src\py_pdftools")))) {
        Fail "run it from the folder of py-pdftools's source (cloned, or the zip unpacked)"
    }
    if ($Python) {
        $found = Test-Python @($Python)
        if (-not $found) {
            Fail "$Python, given with -Python, is not a Python 3.14 or later with venv and pip"
        }
    } else {
        $found = Find-Python
        if (-not $found) { No-Python }
    }
    $version = & $found -c "import sys; print(sys.version.split()[0])"
    Say "Python: $found ($version)"
    Say "Making the environment: $Venv"
    New-Item -ItemType Directory -Force -Path $Data | Out-Null
    & $found -m venv --clear $Venv
    if ($LASTEXITCODE -ne 0) { Fail "the environment could not be made" }
    $venvPython = Join-Path $Venv "Scripts\python.exe"
    Say "Installing py-pdftools, PyMuPDF, pikepdf, reportlab and PySide6 in it (this takes a while the first time)"
    & $venvPython -m pip install --quiet --upgrade pip
    # --prefer-binary: if the newest version of a library has no wheel yet (lxml 6.2.1 came out without them), the
    # one before it, instead of compiling it, which fails without a compiler and its headers
    & $venvPython -m pip install --quiet --prefer-binary "$Root[signatures,pdfium,spelling]"  # (pyHanko, to sign; pypdfium2, the engine PDFium)
    if ($LASTEXITCODE -ne 0) { Fail "py-pdftools could not be installed (see the messages above)" }
    Say "Checking that it starts"
    & $venvPython -m py_pdftools --version
    if ($LASTEXITCODE -ne 0) { Fail "py-pdftools was installed, but doesn't start" }
    # (from a file: Windows PowerShell would spoil the quotes of a script given with -c)
    $maker = Join-Path $Data "make-icon.py"
    Set-Content -Path $maker -Value $MakeIcon -Encoding ASCII
    & $venvPython $maker (Join-Path $Root "src\py_pdftools\icons\linux\hicolor") $Icon
    Remove-Item -Force $maker
    Say "Installed:"
    New-Shortcut $StartMenu
    Write-Host "  in the Start menu: $StartMenu"
    if ($Desktop) {
        New-Shortcut $OnDesktop
        Write-Host "  on the desktop: $OnDesktop"
    }
    Write-Host "  the commands: $(Join-Path $Venv 'Scripts\py-pdftools.exe') (the command line) and"
    Write-Host "  $(Join-Path $Venv 'Scripts\py-pdftools-gui.exe') (the window)"
    Write-Host ""
    Write-Host "Start it from the Start menu (py-pdftools). To update it, run this again after"
    Write-Host "updating the source; to remove it, install\install.bat -Uninstall."
}

function Uninstall-PyPdftools {
    Say "Removing py-pdftools"
    foreach ($path in @($StartMenu, $OnDesktop, $Icon)) {
        if (Test-Path $path) {
            Remove-Item -Force $path
            Write-Host "  $path"
        }
    }
    if (Test-Path $Venv) {
        Remove-Item -Recurse -Force $Venv
        Write-Host "  $Venv"
    }
    if ((Test-Path $Data) -and -not (Get-ChildItem $Data -Force)) { Remove-Item -Force $Data }
    Write-Host "The settings were kept, in $(Join-Path $env:APPDATA $Name)."
}

if ($Help) {
    Get-Content $PSCommandPath | Select-Object -Skip 1 -First 19
    exit 0
}
if ($Uninstall) { Uninstall-PyPdftools } else { Install-PyPdftools }
