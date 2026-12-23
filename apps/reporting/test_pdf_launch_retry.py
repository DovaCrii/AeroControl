"""LV-543: si Edge sin cabeza se cuelga, `_pdf_of` lo relanza **una** vez.

El Edge colgado se simula en `subprocess.Popen`, así que no hace falta navegador.
El cierre del árbol de procesos se prueba con procesos reales de Python.
"""

import subprocess
import sys
import time

import pytest

from apps.reporting import test_lv378_summary_coverage_v2 as helper
from apps.reporting import test_lv475_legibility as legibility
from apps.reporting import test_lv525_layout4 as layout4

PDF = b"%PDF-1.4\n1 0 obj <<>> endobj\n%%EOF\n"
DOM = b'<pre id="probe-out">{"small": [], "pages": [], "broken": [], "x": 1}</pre>'


def _fake_edge(monkeypatch, *, hangs):
    """Los primeros `hangs` lanzamientos no terminan nunca; los demás imprimen."""
    launched, killed = [], []

    class FakeEdge:
        def __init__(self, command, **kwargs):
            self.args = command
            self.pid = 1000 + len(launched)
            self.hung = len(launched) < hangs
            self.returncode = None
            launched.append(self)
            if not self.hung and "--dump-dom" not in command:
                target = next(
                    a.split("=", 1)[1]
                    for a in command
                    if a.startswith("--print-to-pdf=")
                )
                with open(target, "wb") as handle:
                    handle.write(PDF)

        def wait(self, timeout=None):
            if self.hung and self not in killed:
                raise subprocess.TimeoutExpired(self.args, timeout)
            self.returncode = 0
            return 0

        # Lo que además usa `subprocess.run`, por si alguien vuelve a él.
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, input=None, timeout=None):
            self.wait(timeout)
            return (DOM if "--dump-dom" in self.args else None), None

        def poll(self):
            return self.returncode

        def kill(self):
            killed.append(self)

    for module in (helper, legibility, layout4):
        monkeypatch.setattr(module, "_edge", lambda: "edge-simulado")
    monkeypatch.setattr(helper.subprocess, "Popen", FakeEdge)
    monkeypatch.setattr(helper, "_kill_tree", lambda p: p.kill(), raising=False)
    return launched, killed


def _profile(process):
    return next(a for a in process.args if a.startswith("--user-data-dir="))


def test_a_hung_edge_is_killed_and_launched_again_with_a_new_profile(
    tmp_path, monkeypatch
):
    launched, killed = _fake_edge(monkeypatch, hangs=1)

    pdf = helper._pdf_of("<p>ficticio</p>", tmp_path)

    assert pdf.read_bytes() == PDF
    assert len(launched) == 2
    assert killed == [launched[0]]
    assert _profile(launched[0]) != _profile(launched[1])


def test_two_hangs_fail_out_loud_without_a_third_try(tmp_path, monkeypatch):
    launched, killed = _fake_edge(monkeypatch, hangs=5)

    with pytest.raises(pytest.fail.Exception, match="2 veces"):
        helper._pdf_of("<p>ficticio</p>", tmp_path)

    assert len(launched) == 2
    assert killed == launched


PROBES = [legibility.small_text, layout4.collisions]


@pytest.mark.parametrize("probe", PROBES)
def test_a_hung_dom_probe_is_launched_again_with_a_new_profile(
    probe, tmp_path, monkeypatch
):
    launched, killed = _fake_edge(monkeypatch, hangs=1)

    probe("<body><p>ficticio</p></body>", tmp_path)

    assert len(launched) == 2
    assert killed == [launched[0]]
    assert _profile(launched[0]) != _profile(launched[1])


@pytest.mark.parametrize("probe", PROBES)
def test_a_dom_probe_that_hangs_twice_fails_out_loud(probe, tmp_path, monkeypatch):
    launched, _killed = _fake_edge(monkeypatch, hangs=5)

    with pytest.raises(pytest.fail.Exception, match="2 veces"):
        probe("<body></body>", tmp_path)

    assert len(launched) == 2


def test_each_retry_leaves_a_warning_with_the_test_name_and_no_paths(
    tmp_path, monkeypatch
):
    _fake_edge(monkeypatch, hangs=1)

    with pytest.warns(helper.EdgeRetryWarning) as caught:
        helper._pdf_of("<p>ficticio</p>", tmp_path)

    (warning,) = caught
    message = str(warning.message)
    assert "test_each_retry_leaves_a_warning" in message
    assert str(tmp_path) not in message
    assert tmp_path.as_posix() not in message


def test_the_captured_output_of_the_launched_process_comes_back():
    out = helper._launch_edge(
        [sys.executable, "-c", "print('dom')"], timeout=60, capture=True
    )

    assert out.strip() == b"dom"


CHILD = (
    "import time,sys\n"
    "for _ in range(300):\n"
    "    open(sys.argv[1], 'a').write('.')\n"
    "    time.sleep(0.1)\n"
)
PARENT = (
    "import subprocess,sys,time\n"
    "subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[1]])\n"
    "time.sleep(60)\n"
)


def test_the_hung_process_takes_its_children_with_it(tmp_path):
    beat = tmp_path / "beat"

    with pytest.raises(subprocess.TimeoutExpired):
        helper._launch_edge([sys.executable, "-c", PARENT, str(beat), CHILD], timeout=5)

    assert beat.exists(), "el proceso hijo no alcanzó a arrancar"
    time.sleep(0.5)
    size = beat.stat().st_size
    time.sleep(1)
    assert beat.stat().st_size == size, "el proceso hijo sigue vivo"
