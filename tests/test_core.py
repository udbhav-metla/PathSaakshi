"""Fast checks of the parsers every rule depends on. No DPR data needed.

    .venv\\Scripts\\python.exe -m pytest -q tests      (or: python tests\\test_core.py)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pathsaakshi import chainage as ch
from pathsaakshi.corpus import Line
from pathsaakshi.pipeline import to_design
from pathsaakshi.report import _cell
from pathsaakshi.textparse import rows_by_serial


def test_chainage_parse_and_format():
    assert ch.parse("25+540") == 25540
    assert ch.parse("km 12+340") == 12340
    assert ch.fmt(25540) == "25+540"
    assert ch.is_chainage("68+210") and not ch.is_chainage("2 x 40.00")


def test_rows_by_serial_rebuilds_table_rows():
    lines = [Line(3, t) for t in ["Sr. No", "Chainage", "1", "13+020", "Pipe Culvert", "1x1.2",
                                  "2", "14+400", "Box Culvert", "1x3x3"]]
    rows = rows_by_serial(lines)
    assert [r.serial for r in rows] == [1, 2]
    assert rows[1].chainages == [14400] and rows[1].cells[0] == "Box Culvert"


def test_existing_to_design_transform_is_piecewise_linear():
    pts = [(118745, 12340), (175100, 172898)]
    assert to_design(118745, pts) == 12340
    assert to_design(175100, pts) == 172898


def test_excel_cells_never_become_formulas():
    assert _cell("=HYPERLINK(\"x\")").startswith("'")
    assert _cell("25+540") == "25+540" and _cell(5) == 5


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("all core tests passed")
