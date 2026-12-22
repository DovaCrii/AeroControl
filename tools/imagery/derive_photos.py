"""Derive the web photos of ``static/img/photos/`` from originals kept OUTSIDE the repository.

Flow (see ``static/img/README.md``): the original never enters git; ``recipes.json`` records
what was done to it (original SHA-256, crop in original pixels, output width, quality), and
this script reproduces the WebP from it.

    uv run python tools/imagery/derive_photos.py --source-dir <folder> [--recipe tools/imagery/recipes.json] [--only <id>]

Recipe fields: ``id``, ``source`` (file name inside ``--source-dir``), ``sha256`` (of the
original), ``crop`` ([left, top, right, bottom] in original pixels), ``width`` (output
width; never enlarges), ``quality`` (WebP, default 80), ``output`` (file name in
``static/img/photos/``). The local source path is never written anywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PHOTOS = ROOT / "static" / "img" / "photos"
DEFAULT_RECIPE = Path(__file__).with_name("recipes.json")
REQUIRED = ("id", "source", "sha256", "crop", "width", "output")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def p995_luminance(image: Image.Image) -> float:
    """Luminance (0-255, Rec. 709) of the 99.5th percentile of the pixels."""
    gray = image.convert("RGB").convert("L")
    histogram = gray.histogram()
    target = gray.width * gray.height * 0.995
    seen = 0
    for level, count in enumerate(histogram):
        seen += count
        if seen >= target:
            return float(level)
    return 255.0


def derive(recipe: dict, source_dir: Path, output_dir: Path = PHOTOS) -> dict:
    missing = [key for key in REQUIRED if key not in recipe]
    if missing:
        raise ValueError(f"recipe {recipe.get('id', '?')}: missing {missing}")
    source = source_dir / recipe["source"]
    if not source.is_file():
        raise FileNotFoundError(f"{recipe['id']}: source not found in --source-dir")
    actual = sha256_of(source)
    if actual != recipe["sha256"].lower():
        raise ValueError(
            f"{recipe['id']}: original SHA-256 mismatch "
            f"(recipe {recipe['sha256'][:12]}..., file {actual[:12]}...)"
        )
    with Image.open(source) as original:
        original.load()
        left, top, right, bottom = recipe["crop"]
        crop = original.convert("RGB").crop((left, top, right, bottom))
    width = min(int(recipe["width"]), crop.width)  # never enlarge
    height = round(crop.height * width / crop.width)
    result = crop.resize((width, height), Image.LANCZOS)
    target = output_dir / recipe["output"]
    # No exif/xmp/icc arguments: the file carries no metadata.
    result.save(target, "WEBP", quality=int(recipe.get("quality", 80)), method=6)
    return {
        "output": recipe["output"],
        "size": (width, height),
        "kb": target.stat().st_size / 1024,
        "p995": p995_luminance(result),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--recipe", type=Path, default=DEFAULT_RECIPE)
    parser.add_argument("--only", help="derive only the recipe with this id")
    args = parser.parse_args(argv)

    recipes = json.loads(args.recipe.read_text(encoding="utf-8"))
    if args.only:
        recipes = [r for r in recipes if r.get("id") == args.only]
        if not recipes:
            print(f"no recipe with id {args.only!r}", file=sys.stderr)
            return 2
    for recipe in recipes:
        try:
            info = derive(recipe, args.source_dir)
        except (ValueError, FileNotFoundError) as error:
            print(f"ERROR {error}", file=sys.stderr)
            return 1
        print(
            f"{info['output']}: {info['size'][0]}x{info['size'][1]}, "
            f"{info['kb']:.1f} KB, p99.5 luminance {info['p995']:.0f}/255"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
