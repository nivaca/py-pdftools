#!/usr/bin/env bash
# py-pdftools, which adds annotations to PDF documents.
# Copyright (C) 2026 Nicolas Vaughan <nicolasvaughan@proton.me>
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the
# Free Software Foundation, either version 3 of the License, or (at your
# option) any later version. This program is distributed WITHOUT ANY
# WARRANTY; see the LICENSE file, or <https://www.gnu.org/licenses/>.
#
# Builds py-pdftools's RPM (and source RPM) from this checkout, into
# build/rpm/ — not ~/rpmbuild, so nothing outside the repo is touched. The
# RPM (signed, with --sign) is also copied to dist/, replacing the older RPMs
# there. dist/ keeps only the newest .rpm, .tar.gz and .zip: tools/release.py
# makes the rest of a release in build/release/, copies the source package
# and the ZIP to dist/, and deletes build/release/ once all is published.
#
#   packaging/build-rpm.sh [--sign[=KEY]]
#
# --sign signs both RPMs with OpenPGP, so dnf can check where they came
# from, with the project's signing key, SIGNING_KEY below (the same on all
# the author's machines; a copy of its public key is in
# packaging/RPM-GPG-KEY-py-pdftools). --sign=KEY, or $SIGNING_KEY, names
# another key for an exceptional build. The public key is put next to them as
# build/rpm/RPM-GPG-KEY-py-pdftools (packaging/'s copy; another key is
# exported from gpg), for people to import before installing
# (sudo rpm --import RPM-GPG-KEY-py-pdftools). gpg asks for the key's
# passphrase as usual. Needs rpm-sign; RPMSIGN names another rpmsign.
#
# The source tarball is made from the files git knows about, committed or
# not (ignored files, such as build/ and dist/, are left out), so a change can be
# packaged before it is committed. For a release, build from a clean tree.
#
# Needs rpm-build, plus what the spec builds and checks with:
#   sudo dnf install rpm-build rpm-sign python3-devel pyproject-rpm-macros \
#       python3-uv-build python3-PyMuPDF python3-pyside6 python3-pytest \
#       desktop-file-utils
set -euo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
# The project's signing key (Nicolas Vaughan, RPM signing, ed25519, 2026)
SIGNING_KEY="${SIGNING_KEY:-81870643CA221AF90C30554EBE6832CD35994948}"
SPEC="$DIR/packaging/py-pdftools.spec"
TOP="$DIR/build/rpm"
RPMSIGN="${RPMSIGN:-rpmsign}"

die() { echo "build-rpm: $*" >&2; exit 1; }

# Prove the RPMs the way a user's dnf will: in a keyring of its own, holding
# only KEYFILE, every package must carry a signature that verifies.
#   verify_rpms KEYFILE RPM...
verify_rpms() {
    local keyfile="$1" rpm out
    shift
    keyring="$(mktemp -d)"
    trap 'rm -rf "$keyring"' EXIT
    # (_pkgverify_level signature: un paquete sin firma no pasa)
    local check=(--dbpath "$keyring" --define "_keyring fs"
                 --define "_keyringpath $keyring/pubkeys/"
                 --define "_pkgverify_level signature")
    rpmkeys "${check[@]}" --import "$keyfile" ||
        die "the key $(basename "$keyfile") could not be read"
    for rpm in "$@"; do
        out="$(rpmkeys "${check[@]}" -K "$rpm" 2>&1)" ||
            die "$(basename "$rpm") does not verify with $(basename "$keyfile"): $out"
        # rpm 4 dice "digests OK" de un paquete sin firma, y sale con 0:
        # solo vale "signatures OK"
        grep -q ' signatures OK$' <<<"$out" ||
            die "$(basename "$rpm") is not signed: $out"
    done
}

SIGN=0
KEY=""
for arg in "$@"; do
    case "$arg" in
        --sign) SIGN=1; KEY="$SIGNING_KEY" ;;
        --sign=*) SIGN=1; KEY="${arg#--sign=}"
                  [ -n "$KEY" ] || die "--sign= needs a key" ;;
        -h|--help)  # the comment block after the licence, as help
            awk 'NR > 10 && !/^#/ { exit } NR > 10 { sub(/^# ?/, ""); print }' "$0"
            exit 0 ;;
        *) die "unknown option $arg (try --help)" ;;
    esac
done

for tool in rpmbuild rpmspec git; do
    command -v "$tool" >/dev/null 2>&1 ||
        die "$tool not found (dnf install rpm-build git)"
done

# Signing is checked before building, so a missing tool or key costs
# seconds rather than a whole build.
if [ "$SIGN" = 1 ]; then
    command -v "$RPMSIGN" >/dev/null 2>&1 ||
        die "$RPMSIGN not found (sudo dnf install rpm-sign)"
    command -v gpg >/dev/null 2>&1 || die "gpg not found (sudo dnf install gnupg2)"
    # The fingerprint, whichever way the key was named: unambiguous for
    # rpmsign, and what the exported key file is made from. Revoked,
    # expired, invalid and disabled keys are passed over.
    # (gpg exits non-zero when nothing matches; "|| true" lets the check
    # below say so, where set -e and pipefail would end the script mute.)
    FPR="$(gpg --batch --with-colons --list-secret-keys ${KEY:+"$KEY"} 2>/dev/null |
        awk -F: '$1 == "sec" { want = ($2 !~ /[reid]/) }
                 want && $1 == "fpr" { print $10; exit }' ||
        true)"
    [ -n "$FPR" ] || die "no secret key matching $KEY in gpg: import the signing key on this machine
(gpg --import the exported secret key; see packaging/RELEASING.md)"
    echo "Signing with $(gpg --batch --with-colons --list-keys "$FPR" |
        awk -F: '$1 == "uid" { print $10; exit }') ($FPR)"
fi

VERSION="$(rpmspec -q --srpm --qf '%{version}\n' "$SPEC")"
NAME="py-pdftools-$VERSION"

if [ -n "$(git -C "$DIR" status --porcelain)" ]; then
    echo "note: the tree has uncommitted changes; they go into this build."
fi

rm -rf "$TOP"
mkdir -p "$TOP"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
# Tracked and new files, as they are on disk, under py-pdftools-VERSION/.
LIST="$TOP/files"
(cd "$DIR" && git ls-files -z --cached --others --exclude-standard |
    while IFS= read -r -d '' f; do [ -e "$f" ] && printf '%s\0' "$f"; done) \
    > "$LIST"
# A new file is packed too, so an exported secret key left in the folder
# would go into the source RPM for anyone to download.
secret="$(cd "$DIR" && xargs -0 grep -l -E -- \
    '-----BEGIN ([A-Z]+ )*PRIVATE KEY( BLOCK)?-----' < "$LIST" || true)"
[ -z "$secret" ] || die "refusing to pack a private key: $(echo $secret)
(move it out of the folder, and out of any folder that is synced or
under version control)"
TAR="$TOP/SOURCES/$NAME.tar"
(cd "$DIR" && tar --null -T "$LIST" --transform "s|^|$NAME/|" -cf "$TAR")
rm "$LIST"
gzip -9 "$TAR"

rpmbuild --define "_topdir $TOP" -ba "$SPEC"

mapfile -t RPMS < <(find "$TOP/RPMS" "$TOP/SRPMS" -name '*.rpm' | sort)

if [ "$SIGN" = 1 ]; then
    # rpm looks for gpg's keys in ~/.gnupg unless told otherwise.
    "$RPMSIGN" --define "_gpg_name $FPR" \
        ${GNUPGHOME:+--define "_gpg_path $GNUPGHOME"} --addsign "${RPMS[@]}"
    # The key published with the RPMs must be the project's, the one in
    # packaging/ (unless another was asked for): that very file is put next
    # to them and the check below uses it, so what users import is what
    # was proved.
    if [ "$KEY" = "$SIGNING_KEY" ] && [ -f "$DIR/packaging/RPM-GPG-KEY-py-pdftools" ]; then
        shipped="$(gpg --batch --with-colons --show-keys "$DIR/packaging/RPM-GPG-KEY-py-pdftools" |
            awk -F: '$1 == "fpr" { print $10; exit }')"
        [ "$shipped" = "$FPR" ] ||
            die "packaging/RPM-GPG-KEY-py-pdftools is not the key that signed ($FPR)"
        cp "$DIR/packaging/RPM-GPG-KEY-py-pdftools" "$TOP/RPM-GPG-KEY-py-pdftools"
    else
        # Otra clave, para una construcción excepcional: la del anillo local
        gpg --batch --armor --export "$FPR" > "$TOP/RPM-GPG-KEY-py-pdftools"
    fi
    # Sin tocar las claves del sistema: un anillo aparte, solo con esa clave
    verify_rpms "$TOP/RPM-GPG-KEY-py-pdftools" "${RPMS[@]}"
fi

# The latest RPM in dist/ too (after signing, so that it is the signed one),
# in place of the older ones there
mkdir -p "$DIR/dist"
rm -f "$DIR"/dist/py-pdftools-*.rpm
for rpm in "$TOP"/RPMS/*/*.rpm; do
    cp -p "$rpm" "$DIR/dist/"
done

echo
echo "Built:"
for rpm in "${RPMS[@]}"; do
    echo "  $rpm"
done
for rpm in "$TOP"/RPMS/*/*.rpm; do
    echo "  dist/$(basename "$rpm")"
done
if [ "$SIGN" = 1 ]; then
    echo "Signed by $FPR; public key: $TOP/RPM-GPG-KEY-py-pdftools"
fi
