# Releasing py-pdftools

1. Set the new version in `pyproject.toml` and `src/py_pdftools/__init__.py`,
   then in the spec, with a changelog entry (and in `firefox/manifest.json`
   only if the extension changed since its version was last raised: it keeps
   its own version, see step 2):

   ```bash
   rpmdev-bumpspec -n 0.2.0 -c "What changed" \
       -u "Nicolas Vaughan <nicolasvaughan@proton.me>" packaging/py-pdftools.spec
   ```

   `tests/test_packaging.py` fails while the versions differ.

2. Commit, then publish:

   ```bash
   uv run python tools/release.py --notes-file NOTES.md
   ```

   This runs the tests; makes the wheel, the source package, the ZIP of the
   source, the AppImage, the Debian package, only with `--flatpak` the Flatpak
   (`tools/bundle-flatpak.py`, which needs flatpak-builder and the SDK: `flatpak
   install --user flathub org.freedesktop.Sdk//26.08`; releases after 1.65.2 have
   none), the Firefox extension signed by
   Mozilla (`tools/amo.py`: sent to addons.mozilla.org as an unlisted version,
   with the API keys kept in the keyring; `--no-firefox` leaves it out), only
   when its version is that of the release: unchanged, it is not sent again, and
   the notes say which release has the latest; changed since its version was
   raised, without a new one, it stops before starting, and names the files) and
   the signed RPM (always now; `--no-rpm` leaves it out); signs every file (`FILE.asc`), with
   `SHA256SUMS` and its signature, and checks each signature with only the
   public key that is published (`tools/sign_release.py`); sends the signed
   source RPM to Copr (project nivaca/py-pdftools) and waits for its builds,
   which run the tests again on each Fedora: if they fail, it stops there,
   before anything reaches GitHub; then tags `vVERSION`, a signed tag,
   and checks it (`git tag -v`); pushes to GitHub (`origin`); and attaches
   the files to the release on GitHub. `--dry-run` only shows the commands.
   Everything but the RPM is made in `build/release/`, not in `dist/`, and
   deleted at the end, once published: only the RPM (in `build/rpm/` and its
   copy in `dist/`), the source package, the ZIP and the signed Firefox
   extension (`.xpi`) are kept in `dist/`, the newest of each.

3. The installers for Windows and macOS are not published: no release
   carries them since December 2026, and `tools/release.py` has no
   `--installers` any more. Whoever needs one builds it on that system,
   from the source (see below and the README). To check that they still
   build, `.github/workflows/installers.yml` can be run by hand ("Run
   workflow") on a branch: it makes them, installs each one, tries it and
   removes it, and keeps them only as artifacts of the run. Nothing signs
   them, neither GPG nor SignPath, whose setup was taken out.

## The installers for Windows and macOS

`tools/bundle-installer.py` makes them, each on its own system:

```
uv run python tools/bundle-installer.py --system windows|macos [--arch x64|arm64] [-o DIR] [--stage-only] [--iscc ISCC]
```

Each carries a Python 3.14 of python-build-standalone, pinned with its
SHA-256 (downloaded once into `~/.cache/py-pdftools-build`), with
py-pdftools and its wheels installed into it (pyHanko included), never
compiled (`--only-binary`), and Qt trimmed as in the AppImage. The one for
Windows needs Inno Setup (`ISCC.exe`, found by itself or given with
`--iscc`); the one for macOS (Apple Silicon only: PyMuPDF and pikepdf
publish nothing for Intel Macs) needs `hdiutil` and `codesign`, which macOS
has. They are written in `build/installers/`, or in the folder of `-o`
(not in `dist/`, which keeps only the RPM, the ZIP, the `.tar.gz` and the `.xpi`).
`packaging/installer/check.py` runs with that Python before the installer
is made and again once it is installed. `--stage-only` lays out the folder
of an installer on any system, to look at it. They are signed by no one
(not with GPG, nor by Microsoft or Apple), so SmartScreen and Gatekeeper
warn the first time; the README and the manuals say what to do, step by step
(uv and Inno Setup on a new Windows, the source of a version, the command),
and how to get one without Windows: `installers.yml` run by hand in a fork
(*Actions > installers > Run workflow*), the `.exe` and the `.dmg` in its
artifacts `installer-windows` and `installer-macos-arm64`.

## What the RPM build needs

```bash
sudo dnf install rpm-build rpm-sign rpmdevtools python3-devel pyproject-rpm-macros \
    python3-uv-build python3-PyMuPDF python3-pikepdf python3-reportlab python3-pyside6 python3-pytest \
    desktop-file-utils /usr/bin/appstreamcli
```

`rpmbuild` checks the build dependencies of the spec, and `%check` runs the
whole test suite on the installed package, so they must be installed here.
It runs it as `tools/test.py` does, each test file in a process of its own,
all at once: about a minute, against eleven one after the other.

## The signing key

The RPMs are signed with the same key as the author's other projects,
`81870643CA221AF90C30554EBE6832CD35994948` (Nicolas Vaughan, RPM signing).
`packaging/build-rpm.sh` pins it, and `--sign` stops if it is not in this
machine's gpg keyring. A copy of the public key is
`packaging/RPM-GPG-KEY-py-pdftools`, published with every release.

The same key signs everything a release publishes: the RPM (inside it), each
file (a detached signature, `FILE.asc`), `SHA256SUMS`, and the tag. A
release stops before publishing anything if one signature does not verify
with the published key. gpg must have the key's passphrase cached when the
release runs in the background (sign anything once first, e.g. `echo test |
gpg --clearsign -u 81870643CA221AF90C30554EBE6832CD35994948 > /dev/null`).

For GitHub to show the tags as "Verified", the public key must be added to
the GitHub account (Settings > SSH and GPG keys), and its e-mail address be
one of the account's verified addresses.

## Copr

The project is https://copr.fedorainfracloud.org/coprs/nivaca/py-pdftools/,
built for fedora-45-x86_64 and fedora-rawhide-x86_64. Each Copr build needs a
higher version-release than the last, so bump the spec first. `copr-cli`
needs an API token in `~/.config/copr` (it expires after 180 days).

## Zenodo

Each release makes in `build/zenodo/` what goes to Zenodo: the tree of the
tag as `py-pdftools-VERSION-source.zip`, made with `git archive`, its signature,
a `SHA256SUMS` of only that file with its signature, and the public key.
`tools/release.py` makes it after the tag (`tools/zenodo.py collect`),
and checks every signature there with only the public key.
The packages of the release (the wheel, the AppImage, the RPM...) stay on
GitHub only; Zenodo keeps the source, manuals included.

At the end of each release, `tools/release.py` sends it to Zenodo and
publishes it (unless `--no-zenodo`; with `--zenodo-draft` it stays a draft;
`tools/zenodo.py upload [--publish]` does the same on its own),
with the metadata of `.zenodo.json`, the version, the date of the tag,
a link to the tag on GitHub, and the whole `README.md` of the tag
as the description, in HTML (headings become bold paragraphs and images are
left out, since Zenodo does not take them). What Zenodo's deposit API does not
take is then set on the draft through its records API: the languages
(`languages` in `.zenodo.json`), the copyright (the year of the tag and the
first creator), the repository on GitHub, the programming language and the
development status (`programming_language`, `development_status`). If Zenodo already has a published
deposit with the same title, the draft is a new version of it, under the
same concept DOI. It is published at the end, with a new DOI, once
all of that is set; a draft left on Zenodo (with `--zenodo-draft`, or
by a failure) is published with `tools/zenodo.py publish`. The token (made at
https://zenodo.org/account/settings/applications/, with deposit:write and
deposit:actions) is kept once in the desktop keyring:

    secret-tool store --label="Zenodo token" service zenodo

`$ZENODO_TOKEN`, if it is set, goes before the keyring.
`tools/zenodo.py check-token` says whether there is one, without showing it.
To try the whole thing first, use `tools/zenodo.py upload --sandbox`, with a
token of sandbox.zenodo.org in the keyring as `service zenodo-sandbox` (or in
`$ZENODO_SANDBOX_TOKEN`); `--dry-run` only shows what would be sent.

## The keys of addons.mozilla.org

Firefox installs only extensions signed by Mozilla. `tools/amo.py` sends the
`.xpi` to addons.mozilla.org through its API, as an unlisted version (not in
the catalogue: it is published with the releases where it changed), waits for the signature
and downloads the signed file. The API keys are made at
https://addons.mozilla.org/developers/addon/api/key/ and kept in the desktop
keyring (KWallet on KDE), never in a file:

```bash
secret-tool store --label="addons.mozilla.org API issuer" service addons.mozilla.org key jwt-issuer
secret-tool store --label="addons.mozilla.org API secret" service addons.mozilla.org key jwt-secret
uv run python tools/amo.py check-keys
```

`$AMO_JWT_ISSUER` and `$AMO_JWT_SECRET` are taken first, if set. A version
that addons.mozilla.org already has (a release run again) is not sent again:
its signed file is downloaded.
