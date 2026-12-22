"""LV-495: gobernanza de las imágenes generadas con IA.

Las fotos de `static/img/photos/` son libres (CC0 / dominio público, con origen `https://`)
o generadas con IA. Las segundas viven con su original FUERA del repo: aquí sólo queda su
SHA-256, su receta (`tools/imagery/recipes.json`) y su fila en la tabla «Imágenes generadas
con IA» de `LICENSES.md`. Estos guardianes fijan ese contrato y dónde pueden o no aparecer
las fotos (nunca en informes, correos, mapas ni evidencia).
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
PHOTOS = ROOT / "static" / "img" / "photos"
LICENSES = PHOTOS / "LICENSES.md"
RECIPES = ROOT / "tools" / "imagery" / "recipes.json"
PHOTO_EXTENSIONS = {".webp", ".jpg", ".jpeg", ".png", ".avif", ".gif"}
AI_HEADING = "## Imágenes generadas con IA"
AI_COLUMNS = 9


def _photos():
    return sorted(p for p in PHOTOS.iterdir() if p.suffix.lower() in PHOTO_EXTENSIONS)


def _rows(text):
    return [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("| `")
    ]


def _tables():
    """(filas de fotos libres, filas de imágenes IA) de LICENSES.md."""
    text = LICENSES.read_text(encoding="utf-8")
    assert AI_HEADING in text, "falta la tabla «Imágenes generadas con IA»"
    free, ai = text.split(AI_HEADING, 1)
    return _rows(free), _rows(ai)


def _ai_photos():
    free_names = {
        row[0].strip("`") for row in _tables()[0] if row[2].startswith("https://")
    }
    return [p for p in _photos() if p.name not in free_names]


def _recipes():
    return json.loads(RECIPES.read_text(encoding="utf-8"))


class TestEveryAiPhotoIsDocumented:
    def test_every_ai_photo_has_its_row(self):
        """Foto sin fila libre (origen https) = foto IA: exige las 9 celdas, SHA-256 e ISO."""
        _, ai_rows = _tables()
        by_name = {row[0].strip("`"): row for row in ai_rows}
        for photo in _ai_photos():
            row = by_name.get(photo.name)
            assert row is not None, f"{photo.name}: sin fila en la tabla de IA"
            assert len(row) == AI_COLUMNS and all(row), photo.name
            assert re.fullmatch(r"[0-9a-f]{64}", row[4]), f"{photo.name}: SHA-256"
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[6]), f"{photo.name}: Generada"
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[7]), f"{photo.name}: Aprobada"

    def test_every_photo_has_a_recipe_and_every_recipe_its_photo(self):
        """Cruza recipes.json con la carpeta sólo para las fotos IA; las CC0 quedan exentas."""
        ai_names = {p.name for p in _ai_photos()}
        recipe_outputs = {r["output"] for r in _recipes()}
        assert ai_names - recipe_outputs == set(), "foto IA sin receta"
        assert recipe_outputs - ai_names == set(), "receta sin foto IA (o sin fila)"
        _, ai_rows = _tables()
        sha_by_name = {row[0].strip("`"): row[4] for row in ai_rows}
        for recipe in _recipes():
            assert sha_by_name.get(recipe["output"]) == recipe["sha256"].lower(), (
                recipe["output"]
            )


class TestWhereThePhotosMayAppear:
    IMG_TAG = re.compile(r"<img\b[^>]*img/photos/[^>]*>", re.IGNORECASE | re.DOTALL)

    def test_every_photo_img_declares_alt_size_and_loading(self):
        offenders = []
        for path in TEMPLATES.rglob("*.html"):
            for tag in self.IMG_TAG.findall(path.read_text(encoding="utf-8")):
                has_alt = re.search(r"\balt\s*=", tag)
                has_size = re.search(r"\bwidth\s*=", tag) and re.search(
                    r"\bheight\s*=", tag
                )
                has_loading = re.search(r"\b(loading|fetchpriority)\s*=", tag)
                if not (has_alt and has_size and has_loading):
                    offenders.append(f"{path.relative_to(ROOT).as_posix()}: {tag[:80]}")
        assert offenders == []

    def test_no_photo_in_reports_mail_maps_or_evidence(self):
        forbidden = [
            *TEMPLATES.joinpath("reporting").rglob("*"),
            *TEMPLATES.joinpath("geo").rglob("*"),
            *TEMPLATES.joinpath("dashboard").rglob("*"),
            *TEMPLATES.joinpath("compliance").glob("document_*"),
            *TEMPLATES.rglob("email/*"),
        ]
        files = [p for p in forbidden if p.is_file()]
        assert files, "la lista de plantillas vetadas quedó vacía"
        offenders = [
            p.relative_to(ROOT).as_posix()
            for p in files
            if "img/photos/" in p.read_text(encoding="utf-8")
        ]
        assert offenders == []


class TestTheLoginVeil:
    def test_the_login_veil_keeps_the_text_readable(self):
        """Esqueleto: se activa en el PR2, cuando exista una foto IA bajo el velo del acceso."""
        if not _ai_photos():
            pytest.skip("todavía no hay fotos generadas con IA en el repo")
        pytest.skip("pendiente del PR2: medir el contraste del texto sobre el velo")
