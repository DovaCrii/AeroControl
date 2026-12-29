"""LV-652: the colours written in the HTML mails reach WCAG AA (4.5:1).

The templates are read as source, so every branch of a conditional colour is
checked. The per-bucket colours of the alert digest (``{{ group.color }}``) come
from the command, so they are checked there, on the white card.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings

from apps.compliance.management.commands.send_alert_digest import BUCKET_TITLES

EMAIL_DIR = Path(settings.BASE_DIR) / "templates" / "compliance" / "email"
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


class _Pairs(HTMLParser):
    """Collect (text colour, background, opacity) for every node with text."""

    def __init__(self):
        super().__init__()
        self.stack = [(("#000000",), "#ffffff", 1.0)]
        self.pairs = set()

    def handle_starttag(self, tag, attrs):
        colours, background, opacity = self.stack[-1]
        for declaration in (dict(attrs).get("style") or "").split(";"):
            name, _, value = declaration.partition(":")
            name = name.strip()
            if name == "color":
                # Empty when the colour comes from the context.
                colours = tuple(HEX.findall(value))
            elif name == "background":
                background = HEX.search(value).group()
            elif name == "opacity":
                opacity = float(value)
        self.stack.append((colours, background, opacity))

    def handle_endtag(self, tag):
        self.stack.pop()

    def handle_data(self, data):
        if data.strip():
            colours, background, opacity = self.stack[-1]
            self.pairs.update((colour, background, opacity) for colour in colours)


def _channels(colour):
    return [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]


def _luminance(channels):
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _ratio(colour, background, opacity):
    back = _channels(background)
    text = [opacity * f + (1 - opacity) * b for f, b in zip(_channels(colour), back)]
    high, low = sorted((_luminance(text), _luminance(back)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", ["alert_digest.html", "executive_report.html"])
def test_mail_text_colours_reach_aa(name):
    parser = _Pairs()
    parser.feed((EMAIL_DIR / name).read_text(encoding="utf-8"))

    assert parser.pairs
    failing = {
        f"{colour} on {background}": round(_ratio(colour, background, opacity), 2)
        for colour, background, opacity in parser.pairs
        if _ratio(colour, background, opacity) < 4.5
    }
    assert not failing


@pytest.mark.parametrize("bucket", BUCKET_TITLES)
def test_digest_bucket_colours_reach_aa_on_the_white_card(bucket):
    _, colour = BUCKET_TITLES[bucket]

    assert _ratio(colour, "#ffffff", 1.0) >= 4.5
