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

from PIL import Image

from tools.imagery.derive_photos import p995_luminance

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
    """LV-502: el texto del panel de acceso va sobre la foto, así que su contraste se calcula.

    Peor caso: el píxel del percentil 99,5 de la foto servida (como gris) bajo el velo más
    liviano que puede quedar detrás de cada texto. Los alfas salen de `imagery.css`.
    """

    PHOTO = PHOTOS / "cordillera-lidar.webp"
    NAVY = (7, 15, 32)  # #070f20
    # (selector del velo, texto sobre él: color -> mínimo WCAG)
    VEILS = {
        ".showcase-photo::after": ["#eaf0ff"],  # la marca
        ".showcase-copy": ["#22d3c5", "#eaf0ff", "#cdd9f3"],
        ".showcase-caption": ["#cdd9f3", "#ffffff"],
    }

    @staticmethod
    def _luminance(rgb):
        lin = [
            c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
            for c in (v / 255 for v in rgb)
        ]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    def _ratio(self, one, two):
        high, low = sorted((self._luminance(one), self._luminance(two)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    def _veil_alpha(self, selector):
        css = (ROOT / "static" / "css" / "imagery.css").read_text(encoding="utf-8")
        rule = re.search(
            rf"(?m)^\s*{re.escape(selector)}\s*\{{([^}}]*background:[^}}]*)\}}", css
        )
        assert rule, selector
        alphas = [int(a) for a in re.findall(r"rgb\(7 15 32 / (\d+)%\)", rule.group(1))]
        assert alphas, selector
        return min(alphas) / 100

    def test_the_login_veil_keeps_the_text_readable(self):
        with Image.open(self.PHOTO) as photo:
            gray = p995_luminance(photo)
        for selector, colours in self.VEILS.items():
            alpha = self._veil_alpha(selector)
            background = tuple(n * alpha + gray * (1 - alpha) for n in self.NAVY)
            for colour in colours:
                text = tuple(int(colour[i : i + 2], 16) for i in (1, 3, 5))
                ratio = self._ratio(text, background)
                assert ratio >= 4.5, f"{selector} {colour}: {ratio:.2f}"

    def test_the_turquoise_button_reads_with_navy_text(self):
        for fill in ((34, 211, 197), (94, 234, 212)):
            assert self._ratio((13, 28, 58), fill) >= 4.5
