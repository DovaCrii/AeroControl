"""LV-540: `_pdf_of` espera el PDF **terminado**, no el primer byte.

Edge devuelve el control antes de acabar de escribir. Aquí se simula sin
navegador: un hilo que deja la cabecera al momento y el resto un rato después.
"""

import threading
import time

import pytest

from apps.reporting import test_lv378_summary_coverage_v2 as helper

HEADER = b"%PDF-1.4\n"
BODY = b"1 0 obj <<>> endobj\n%%EOF\n"
DELAY = 2.5


def _fake_edge(monkeypatch, *, finishes):
    threads = []

    def launch(command, **kwargs):
        target = next(
            a.split("=", 1)[1] for a in command if a.startswith("--print-to-pdf=")
        )
        with open(target, "wb") as handle:
            handle.write(HEADER)
        if finishes:

            def finish():
                time.sleep(DELAY)
                with open(target, "ab") as handle:
                    handle.write(BODY)

            threads.append(threading.Thread(target=finish))
            threads[-1].start()

    monkeypatch.setattr(helper, "_edge", lambda: "edge-simulado")
    monkeypatch.setattr(helper, "_launch_edge", launch)
    return threads


def test_it_waits_for_a_write_that_finishes_late(tmp_path, monkeypatch):
    threads = _fake_edge(monkeypatch, finishes=True)

    pdf = helper._pdf_of("<p>ficticio</p>", tmp_path)
    data = pdf.read_bytes()
    for thread in threads:
        thread.join()

    assert data == HEADER + BODY


def test_it_fails_out_loud_when_the_pdf_never_finishes(tmp_path, monkeypatch):
    _fake_edge(monkeypatch, finishes=False)
    monkeypatch.setattr(helper, "PDF_DEADLINE_SECONDS", 1, raising=False)

    with pytest.raises(pytest.fail.Exception, match="%%EOF"):
        helper._pdf_of("<p>ficticio</p>", tmp_path)
