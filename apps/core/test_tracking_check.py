"""El control del seguimiento único (`tools/kit/tracking_check.py`, LV-499).

Cada regla tiene su caso que falla y su caso que pasa. Sin red ni git real: la comprobación de
ancestro se inyecta.
"""

import csv
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "kit" / "tracking_check.py"

spec = importlib.util.spec_from_file_location("tracking_check", SCRIPT)
tracking = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tracking)

TODAY = date(2026, 12, 22)
COMMIT = "abcdef1"
PLAN = """\
| LV-1 | ✅ | hecho |
| LV-2 | ⬜ | abierto |
| UX-3 | ✅ Hecho | hecho |
| LV-4 | ✅ | repetido, hecho |
| LV-4 | ⬜ | repetido, abierto |
"""


def _row(**values):
    row = dict.fromkeys(tracking.COLUMNS, "")
    row.update(id="AC-01", estado=tracking.PENDING)
    row.update(values)
    return row


def _verified(**values):
    base = {
        "estado": tracking.VERIFIED,
        "responsable": "Claude",
        "verificador": "Usuario",
        "lv": "LV-1 UX-3",
        "commit": COMMIT,
    }
    return _row(**(base | values))


def _write(root, rows, plan=PLAN, columns=None):
    path = root / tracking.CSV_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            columns or tracking.COLUMNS,
            delimiter=";",
            quoting=csv.QUOTE_ALL,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)
    (root / tracking.PLAN_PATH).write_text(plan, encoding="utf-8")


def _check(tmp_path, *rows, is_ancestor=lambda commit: True):
    _write(tmp_path, rows)
    return tracking.check(tmp_path, is_ancestor=is_ancestor, today=TODAY)


class TestTheHappyPath:
    def test_one_well_formed_row_per_state(self, tmp_path):
        rows = [
            _row(id="A", lv="LV-2"),
            _row(
                id="B",
                estado=tracking.ANALYSIS,
                responsable="Claude",
                revisado="2026-12-22",
                lv="LV-900",
            ),
            _row(id="C", estado=tracking.IN_PROGRESS, lv="LV-2", revisado="2026-12-15"),
            _row(id="D", estado=tracking.READY, lv="LV-2", pr="#1", evidencia="x"),
            _verified(id="E"),
            _row(id="F", estado=tracking.BLOCKED, decision="D"),
            _row(id="G", estado=tracking.REOPENED, evidencia="x"),
            _row(id="H", estado=tracking.OUTSIDE),
        ]

        assert _check(tmp_path, *rows) == ([], [])


class TestErrors:
    @pytest.mark.parametrize(
        ("row", "message"),
        [
            (_row(estado="Listo"), "estado inválido"),
            (_row(id=""), "sin id"),
            (
                _row(estado=tracking.ANALYSIS, revisado="2026-12-22"),
                "exige responsable",
            ),
            (
                _row(estado=tracking.ANALYSIS, responsable="Claude"),
                "exige responsable",
            ),
            (
                _row(
                    estado=tracking.ANALYSIS,
                    responsable="Claude",
                    revisado="22-12-2026",
                ),
                "exige responsable",
            ),
            (
                _row(
                    estado=tracking.IN_PROGRESS,
                    lv="LV-1 LV-900",
                    revisado="2026-12-22",
                ),
                "LV-900 no existe",
            ),
            (_row(estado=tracking.BLOCKED, decision="D", lv="LV-900"), "no existe"),
            (_row(estado=tracking.READY, evidencia="x"), "exige pr y evidencia"),
            (_row(estado=tracking.READY, pr="#1"), "exige pr y evidencia"),
            (_verified(lv=""), "al menos un LV"),
            (_verified(lv="LV-1 LV-2"), "LV-2 sin cerrar"),
            (_verified(lv="LV-4"), "LV-4 sin cerrar"),
            (_verified(commit=""), "commit de origin/main"),
            (_verified(commit="--all"), "commit de origin/main"),
            (_verified(verificador=""), "verificador distinto"),
            (_verified(verificador="claude"), "verificador distinto"),
            (_row(estado=tracking.BLOCKED), "exige decision"),
            (_row(estado=tracking.REOPENED), "exige evidencia"),
        ],
    )
    def test_each_rule(self, tmp_path, row, message):
        errors, _ = _check(tmp_path, row)

        assert len(errors) == 1, errors
        assert message in errors[0]

    def test_a_duplicated_id(self, tmp_path):
        errors, _ = _check(tmp_path, _row(), _row())

        assert errors == ["AC-01: id duplicado"]

    def test_a_commit_that_is_not_in_main(self, tmp_path):
        asked = []

        def never(commit):
            asked.append(commit)
            return False

        errors, _ = _check(tmp_path, _verified(), is_ancestor=never)

        assert asked == [COMMIT]
        assert "commit de origin/main" in errors[0]

    def test_a_different_header(self, tmp_path):
        _write(tmp_path, [_row()], columns=tracking.COLUMNS[:-1])

        errors, _ = tracking.check(tmp_path, is_ancestor=None, today=TODAY)

        assert "cabecera" in errors[0]

    def test_a_row_with_missing_columns(self, tmp_path):
        _write(tmp_path, [])
        with (tmp_path / tracking.CSV_PATH).open("a", encoding="utf-8") as handle:
            handle.write('"AC-01";"corta"\n')

        errors, _ = tracking.check(tmp_path, today=TODAY)

        assert "columnas" in errors[0]


class TestWarnings:
    def test_a_closed_lv_with_a_pending_row(self, tmp_path):
        errors, warnings = _check(tmp_path, _row(lv="LV-1"))

        assert errors == []
        assert len(warnings) == 1
        assert "LV-1 está cerrado" in warnings[0]

    @pytest.mark.parametrize("state", [tracking.ANALYSIS, tracking.IN_PROGRESS])
    def test_more_than_seven_days_without_review(self, tmp_path, state):
        old = (TODAY - timedelta(days=8)).isoformat()

        errors, warnings = _check(
            tmp_path, _row(estado=state, responsable="Claude", revisado=old)
        )

        assert errors == []
        assert len(warnings) == 1
        assert "más de 7 días" in warnings[0]

    def test_in_progress_never_reviewed(self, tmp_path):
        _, warnings = _check(tmp_path, _row(estado=tracking.IN_PROGRESS))

        assert "sin fecha de revisión" in warnings[0]


class TestTheCommandLine:
    def test_exit_codes(self, tmp_path, capsys):
        _write(tmp_path, [_row(lv="LV-1")])

        assert tracking.main(["--root", str(tmp_path)], today=TODAY) == 0
        assert "AVISO" in capsys.readouterr().out

        _write(tmp_path, [_row(estado="otro")])

        assert tracking.main(["--root", str(tmp_path)], today=TODAY) == 1
        assert "FALLÓ" in capsys.readouterr().out


class TestTheRepositoryFile:
    def test_it_has_no_errors(self):
        errors, _ = tracking.check(ROOT, is_ancestor=lambda commit: True, today=TODAY)

        assert errors == []
