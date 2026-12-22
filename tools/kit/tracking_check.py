"""Revisa que el seguimiento único (`docs/rediseno/seguimiento.csv`) sea coherente (LV-499).

Sólo biblioteca estándar, sólo lectura y sin red: cruza el CSV con `MASTER_PLAN.md` y con la
historia local de git (`origin/main`). Las reglas y la cadencia están en `docs/rediseno/LEEME.md`.

    python tools/kit/tracking_check.py

Sale con 1 si hay errores; los avisos no cambian la salida.
"""

import argparse
import csv
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

CSV_PATH = "docs/rediseno/seguimiento.csv"
PLAN_PATH = "MASTER_PLAN.md"

COLUMNS = [
    "id",
    "titulo",
    "prioridad",
    "tamano",
    "estado",
    "responsable",
    "verificador",
    "lv",
    "pr",
    "commit",
    "criterio",
    "evidencia",
    "decision",
    "revisado",
]

PENDING = "Pendiente"
ANALYSIS = "En análisis"
IN_PROGRESS = "En curso"
READY = "Listo para verificar"
VERIFIED = "Verificado"
BLOCKED = "Bloqueado"
REOPENED = "Reabierto"
OUTSIDE = "Fuera del repo"
STATES = [
    PENDING,
    ANALYSIS,
    IN_PROGRESS,
    READY,
    VERIFIED,
    BLOCKED,
    REOPENED,
    OUTSIDE,
]
# Antes de «En curso» el LV puede vivir sólo en una rama sin fusionar.
STATES_WITHOUT_PLAN_ROW = {PENDING, ANALYSIS}

DONE_MARK = "✅"
STALE_DAYS = 7

PLAN_ROW = re.compile(r"^\| ((?:LV|UX)-\d+) \|([^|]*)")
LV_ID = re.compile(r"(?:LV|UX)-\d+")
COMMIT_ID = re.compile(r"[0-9a-f]{7,40}")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def read_plan(text):
    """LV -> ¿hecho? Un LV repetido sólo está hecho si lo están todas sus filas."""
    done = {}
    for line in text.splitlines():
        match = PLAN_ROW.match(line)
        if match:
            lv, mark = match.group(1), match.group(2).strip()
            done[lv] = done.get(lv, True) and mark.startswith(DONE_MARK)
    return done


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        return reader.fieldnames, list(reader)


def parse_date(value):
    if not ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def git_is_ancestor(root):
    def check(commit):
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "origin/main"],
            cwd=root,
            capture_output=True,
        )
        return result.returncode == 0

    return check


def check_rows(rows, plan, is_ancestor, today):
    """Devuelve `(errores, avisos)`."""
    errors, warnings = [], []
    seen = set()

    for number, row in enumerate(rows, start=2):
        if None in row or None in row.values():
            errors.append(
                f"línea {number}: cantidad de columnas distinta a la cabecera"
            )
            continue

        row = {key: value.strip() for key, value in row.items()}
        item, state = row["id"], row["estado"]
        lvs = LV_ID.findall(row["lv"])
        reviewed = parse_date(row["revisado"])

        if not item:
            errors.append(f"línea {number}: fila sin id")
        elif item in seen:
            errors.append(f"{item}: id duplicado")
        seen.add(item)

        if state not in STATES:
            errors.append(f"{item}: estado inválido «{state}»")
            continue

        if state == ANALYSIS and not (row["responsable"] and reviewed):
            errors.append(
                f"{item}: «{state}» exige responsable y revisado (AAAA-MM-DD)"
            )

        if state not in STATES_WITHOUT_PLAN_ROW:
            for lv in lvs:
                if lv not in plan:
                    errors.append(f"{item}: {lv} no existe en {PLAN_PATH}")

        if state == READY and not (row["pr"] and row["evidencia"]):
            errors.append(f"{item}: «{state}» exige pr y evidencia")

        if state == VERIFIED:
            if not lvs:
                errors.append(f"{item}: «{state}» exige al menos un LV")
            for lv in lvs:
                if not plan.get(lv, False):
                    errors.append(f"{item}: «{state}» con {lv} sin cerrar en el plan")
            commit = row["commit"]
            if not (COMMIT_ID.fullmatch(commit) and is_ancestor(commit)):
                errors.append(f"{item}: «{state}» exige un commit de origin/main")
            checker = row["verificador"]
            if not checker or checker.casefold() == row["responsable"].casefold():
                errors.append(
                    f"{item}: «{state}» exige un verificador distinto del responsable"
                )

        if state == BLOCKED and not row["decision"]:
            errors.append(f"{item}: «{state}» exige decision")

        if state == REOPENED and not row["evidencia"]:
            errors.append(f"{item}: «{state}» exige evidencia")

        if state == PENDING:
            for lv in lvs:
                if plan.get(lv, False):
                    warnings.append(
                        f"{item}: {lv} está cerrado y la fila sigue {state}"
                    )

        if state in (ANALYSIS, IN_PROGRESS):
            if reviewed is None:
                warnings.append(f"{item}: «{state}» sin fecha de revisión")
            elif (today - reviewed).days > STALE_DAYS:
                warnings.append(
                    f"{item}: «{state}» sin revisar hace más de {STALE_DAYS} días"
                )

    return errors, warnings


def check(root, is_ancestor=None, today=None):
    columns, rows = read_rows(root / CSV_PATH)
    if columns != COLUMNS:
        return [f"{CSV_PATH}: la cabecera debe ser {';'.join(COLUMNS)}"], []

    plan = read_plan((root / PLAN_PATH).read_text(encoding="utf-8"))
    return check_rows(
        rows, plan, is_ancestor or git_is_ancestor(root), today or date.today()
    )


def main(argv=None, is_ancestor=None, today=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).parents[2])
    root = parser.parse_args(argv).root

    errors, warnings = check(root, is_ancestor, today)

    for warning in warnings:
        print(f"AVISO  {warning}")
    for error in errors:
        print(f"ERROR  {error}")
    result = "FALLÓ" if errors else "OK"
    print(f"Seguimiento: {result} ({len(errors)} errores, {len(warnings)} avisos)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
