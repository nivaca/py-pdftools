Code signing policy
===================

py-pdftools no longer publishes an installer for Windows, so nothing of it
is signed with Authenticode. The signing by
[SignPath Foundation](https://signpath.org), which was set up for that
installer, was taken out of the workflow.

What is signed
--------------

Every file of every release (the source, the wheel, the AppImage, the
Debian package, the RPM) has a detached signature (`FILE.asc`) made with
the project's own GPG key,
[packaging/RPM-GPG-KEY-py-pdftools](packaging/RPM-GPG-KEY-py-pdftools), and
so does `SHA256SUMS`; the RPM carries its signature inside too, and the tag
of each version is signed with the same key. See the README.

The installers for Windows and macOS that anyone may build from the source
with `tools/bundle-installer.py` are signed by no one: not with that key,
nor by Microsoft or Apple. The libraries they carry (Python, Qt, PyMuPDF,
pikepdf and the others, listed with their licences in
[docs/THIRD-PARTY.md](docs/THIRD-PARTY.md)) are those of their own
maintainers.

Team roles
----------

py-pdftools has one maintainer, who holds every role:

- Committers and reviewers: [Nicolas Vaughan](https://github.com/nivaca)
- Approvers: [Nicolas Vaughan](https://github.com/nivaca)

Changes proposed by anyone else (pull requests) are reviewed by him
before they are merged. Multi-factor authentication is used for GitHub.

Privacy policy
--------------

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it.

py-pdftools works on the files one opens, on the computer itself. It
connects to the internet only in two cases, and only when the user asks:

- Help > Check for updates asks GitHub (api.github.com) for the latest
  release of py-pdftools. The program never asks by itself, and the
  request carries nothing about the user or the computer.
- OCR > Languages downloads the models of tesseract that the user chooses
  (tessdata_best and osd), from the repositories of the tesseract project
  on GitHub.

In both cases what GitHub records of a request (the address it comes from)
falls under [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
