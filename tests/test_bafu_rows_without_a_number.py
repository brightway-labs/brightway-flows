"""Seven BAFU rows that ship no number are given the one their name means.

#488.  Each names, under an ordinary second name, a substance EF 3.1 ships
with its registry number, and each minted a second copy without one.  The fix
writes the number on the row, as #103 and #471 did.

Two halves, as for every fix that fills in what a source left out: the number
goes on the row the fix names, and a row beside it that the fix does not name
keeps what it shipped.
"""

from __future__ import annotations

import copy
import unittest

from brightway_flows.filesystem import PACKAGE_DATA_DIR
from brightway_flows.manual_fixes import apply_manual_fixes

BAFU_FIXES = PACKAGE_DATA_DIR / "bafu-2026-v1-manual-fixes.json"

#: BAFU's spelling, its compartment, and the number the fix states.
ROWS = {
    "N-octane": (["emissions to air", "unspecified"], "111-65-9"),
    "Hexamethylene diamine": (["emissions to air", "unspecified"], "124-09-4"),
    "Kerosene": (["emissions to air", "high. pop."], "64742-81-0"),
    "Chrysotile": (["resources", "in ground"], "12001-29-5"),
    "Ethane, 1,1,2-trifluoro-, HFC-143": (["emissions to air", "unspecified"], "430-66-0"),
    "Propane, 1,1,1,3,3-pentafluoro-, HFC-245fa": (
        ["emissions to air", "unspecified"],
        "460-73-1",
    ),
    "Octene (mixture of isomers)": (["emissions to air", "unspecified"], "25377-83-7"),
}

#: Rows the fix must leave alone: the straight-chain alkene and the other
#: trifluoroethane are substances of their own, and a row that ships its
#: number keeps it.
NEIGHBOURS = [
    {"uuid": "n-1", "name": "1-Octene", "cas_numbers": ["111-66-0"]},
    {"uuid": "n-2", "name": "Ethane, 1,1,1-trifluoro-, HFC-143a", "cas_numbers": ["420-46-2"]},
    {"uuid": "n-3", "name": "Octane"},
    {"uuid": "n-4", "name": "Petrol"},
]


def _rows():
    rows = [
        {
            "uuid": f"r-{index}",
            "name": name,
            "source": "bafu-2026-v1",
            "context": context,
            "unit": "kg",
        }
        for index, (name, (context, _)) in enumerate(ROWS.items())
    ]
    return rows + [dict(row, source="bafu-2026-v1", unit="kg") for row in NEIGHBOURS]


def _fixed():
    rows = copy.deepcopy(_rows())
    apply_manual_fixes(rows, BAFU_FIXES, label="bafu-2026-v1", quiet=True)
    return {row["name"]: row for row in rows}


class BafuRowsWithoutANumberTestCase(unittest.TestCase):
    def test_each_row_gets_the_number_its_name_means(self):
        fixed = _fixed()
        for name, (_, cas) in ROWS.items():
            with self.subTest(name=name):
                self.assertEqual(fixed[name].get("cas_numbers"), [cas])

    def test_rows_the_fix_does_not_name_keep_what_they_shipped(self):
        fixed = _fixed()
        for row in NEIGHBOURS:
            with self.subTest(name=row["name"]):
                self.assertEqual(fixed[row["name"]].get("cas_numbers"), row.get("cas_numbers"))

    def test_each_fix_names_its_substance_and_the_issue(self):
        import orjson

        fixes = orjson.loads(BAFU_FIXES.read_bytes())["fixes"]
        by_name = {fix["match"].get("name"): fix for fix in fixes}
        for name, (_, cas) in ROWS.items():
            with self.subTest(name=name):
                fix = by_name[name]
                self.assertEqual(fix["new_value"], [cas])
                self.assertIsNone(fix["original_value"])
                self.assertIn(cas, fix["comment"])


if __name__ == "__main__":
    unittest.main()
