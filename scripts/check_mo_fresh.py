"""Fail if a versioned ``django.mo`` does not match its ``.po`` (LV-486).

Production never runs ``compilemessages``, so the ``.mo`` committed in git is the one that
ships. ``verify.ps1`` and the CI recompile it before the tests, which means a stale
versioned ``.mo`` would pass both. This check runs *before* that recompile and compares the
catalog content (header and msgctxt+msgid -> msgstr/plurals, translated entries only, the
same ones ``save_as_mofile`` writes), not bytes, so it does not depend on the platform.
"""

import sys
from pathlib import Path

import polib


def catalog(entries):
    return {
        (e.msgctxt, e.msgid, e.msgid_plural): (
            e.msgstr,
            tuple(sorted(e.msgstr_plural.items())),
        )
        for e in entries
    }


def main():
    stale = []
    for po_path in sorted(Path("locale").glob("*/LC_MESSAGES/*.po")):
        mo_path = po_path.with_suffix(".mo")
        if not mo_path.exists():
            stale.append(f"{mo_path} (no existe)")
            continue
        po = polib.pofile(str(po_path))
        mo = polib.mofile(str(mo_path))
        if po.metadata != mo.metadata or catalog(po.translated_entries()) != catalog(
            mo
        ):
            stale.append(str(mo_path))
    if stale:
        print("ERROR: el .mo versionado no corresponde a su .po: " + ", ".join(stale))
        print(
            "El despliegue no corre compilemessages: a produccion llega el .mo de git."
        )
        print(
            "Corregir: uv run python scripts/compile_translations.py y commitear el .mo."
        )
        return 1
    print("locale: los .mo versionados coinciden con sus .po")
    return 0


if __name__ == "__main__":
    sys.exit(main())
