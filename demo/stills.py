"""Print the clips' stills as Markdown tables, read from the files GenMaster wrote.

    uv run python demo/stills.py compare   # after rendering compare
    uv run python demo/stills.py export    # after rendering hero
"""

import sys
from pathlib import Path

import openpyxl

PROJECT = Path("/tmp/caffeine-review/genmaster/projects/review")


def rows(path: Path, sheet: str | None = None) -> list[dict[str, str]]:
    book = openpyxl.load_workbook(path, read_only=True)
    values = list((book[sheet] if sheet else book.active).iter_rows(values_only=True))
    header = [str(cell) for cell in values[0]]
    return [dict(zip(header, ("" if cell is None else str(cell) for cell in row)))
            for row in values[1:] if any(cell is not None for cell in row)]


def table(header: list[str], body: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |" for row in body]
    return "\n".join(lines)


def compare() -> str:
    (path,) = sorted(PROJECT.glob("compare/*/comparison.xlsx"))[-1:]
    found = rows(path, "Comparison")
    changed = [row for row in found if row["v1:decision"] != row["v2:decision"]]
    return table(
        ["Abstract", "v1", "v2", "v2's reason"],
        [[row["source:title"], row["v1:decision"], row["v2:decision"], row["v2:reason"]]
         for row in changed],
    )


def export() -> str:
    (path,) = sorted(PROJECT.glob("runs/*-production-*/exports/*.xlsx"))[-1:]
    return table(
        ["id", "title", "decision", "reason"],
        [[row["id"], row["title"], row["decision"], row["reason"]] for row in rows(path)],
    )


if __name__ == "__main__":
    print({"compare": compare, "export": export}[sys.argv[1]]())
