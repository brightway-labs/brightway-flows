"""BAFU's plain `Chromium` emissions are chromium(3+) (#9999).

BAFU 2026 v1 ships `Chromium VI` as a flow of its own in air, water and soil,
and its rows come from ecoinvent: where a BAFU dataset has an ecoinvent 3.6
twin, its plain chromium is the amount ecoinvent states on the flow it now calls
`Chromium III`. #45 recorded the same reading for ecoinvent 3.8's rows. Twelve
curated targets say so; each row keeps its own compartment.
"""

import json
import unittest

from brightway_flows.filesystem import PACKAGE_DATA_DIR

ROWS = {
    "2f703671-642c-5372-beb9-8ee1d6536738": ("emissions to air", "high. pop."),
    "2498b778-8cc5-5dbc-8389-f4fe55583a9c": ("emissions to air", "low. pop."),
    "58e97061-1dc4-5db3-86ed-6f0af1cfbb3c": ("emissions to air", "stratosphere + troposphere"),
    "ab2e6330-fb48-5f7f-b24a-b599c6cb6a48": ("emissions to air", "unspecified"),
    "d8478524-9142-5df8-8995-d8f54992d30e": ("emissions to soil", "agricultural"),
    "a123dd4a-d72f-5afd-85eb-54db420a4122": ("emissions to soil", "industrial"),
    "d8a9c023-4471-52c5-b5ca-ee417a3f6fba": ("emissions to soil", "unspecified"),
    "9aa9ffda-712e-58c5-8ade-01a940e6d693": ("emissions to water", "groundwater"),
    "ed71054f-a000-56fa-88b3-27a8ff069d24": ("emissions to water", "lake"),
    "c1387dba-9740-5f43-9a73-a4a989adf3c0": ("emissions to water", "ocean"),
    "f74c6254-621f-5410-92e7-89136f8df81d": ("emissions to water", "river"),
    "2516d6e7-cccb-5d0e-bd0e-4d9e9e1fb644": ("emissions to water", "unspecified"),
}
FROM_THE_GROUND = "53e7ac19-39d6-5cb5-96d9-c2dda8d941f5"


def _overrides(name: str) -> list[dict]:
    return json.loads((PACKAGE_DATA_DIR / name).read_text())["overrides"]


class BafuPlainChromiumTest(unittest.TestCase):
    def setUp(self):
        self.rows = {
            row["source_uuid"]: row
            for row in _overrides("bafu-2026-v1-match-overrides.json")
            if "chromium" in row["source_name"].lower()
        }

    def test_the_twelve_emissions_are_stated_and_nothing_else_of_chromium(self):
        # `Chromium VI`, `Chromium III` and `Chromium-51` reach their substance
        # on their own number, and a resource is the metal.
        self.assertEqual(
            {uuid: tuple(row["source_context"]) for uuid, row in self.rows.items()}, ROWS
        )
        self.assertNotIn(FROM_THE_GROUND, self.rows)

    def test_each_reaches_chromium_iii_in_its_own_medium(self):
        for uuid, row in self.rows.items():
            with self.subTest(uuid=uuid):
                self.assertEqual(row["source_name"], "Chromium")
                self.assertEqual(row["target_name"], "chromium (iii)")
                self.assertEqual(
                    row["source_context"][0].lower(), row["target_context"][1].lower()
                )

    def test_the_targets_are_the_flows_ecoinvents_chromium_reaches(self):
        # One substance, one EF flow per compartment: where both lists state a
        # target in the same EF compartment, they state the same one.
        theirs = {
            tuple(row["target_context"]): row["target_uuid"]
            for row in _overrides("ecoinvent-match-overrides.json")
            if row["source_name"] == "Chromium III"
        }
        shared = [row for row in self.rows.values() if tuple(row["target_context"]) in theirs]
        self.assertEqual(len(shared), 7)
        for row in shared:
            self.assertEqual(row["target_uuid"], theirs[tuple(row["target_context"])])


if __name__ == "__main__":
    unittest.main()
