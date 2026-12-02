import unittest

from data_intake.dry_water_20261202 import relative_wetness_index


class DryWater20261202Tests(unittest.TestCase):
    params = {
        "0": {"raw_dry": 20550.0, "raw_water": 16570.0},
        "1": {"raw_dry": 20523.0, "raw_water": 17579.5},
        "2": {"raw_dry": 20370.0, "raw_water": 16151.0},
    }

    def test_three_channel_endpoints_and_midpoint(self):
        for ch in range(3):
            c = self.params[str(ch)]
            dry_res = relative_wetness_index(ch, c["raw_dry"], self.params)
            self.assertEqual(dry_res["value"], 0.0)
            self.assertEqual(dry_res["raw"], c["raw_dry"])
            self.assertEqual(dry_res["flags"], [])

            wet_res = relative_wetness_index(ch, c["raw_water"], self.params)
            self.assertEqual(wet_res["value"], 100.0)
            self.assertEqual(wet_res["raw"], c["raw_water"])
            self.assertEqual(wet_res["flags"], [])

            mid = (c["raw_dry"] + c["raw_water"]) / 2.0
            mid_res = relative_wetness_index(ch, mid, self.params)
            self.assertAlmostEqual(mid_res["value"], 50.0)
            self.assertAlmostEqual(mid_res["raw_index"], 50.0)
            self.assertEqual(mid_res["flags"], [])

    def test_out_of_range_preserves_raw_and_unclipped_index(self):
        dry_oor = relative_wetness_index(0, 20948, self.params)
        self.assertEqual(dry_oor["value"], 0.0)
        self.assertEqual(dry_oor["raw"], 20948)
        self.assertAlmostEqual(dry_oor["raw_index"], -10.0)
        self.assertEqual(dry_oor["flags"], ["OUT_OF_RANGE_DRY", "CLIPPED"])

        wet_oor = relative_wetness_index(2, 11932, self.params)
        self.assertEqual(wet_oor["value"], 100.0)
        self.assertEqual(wet_oor["raw"], 11932)
        self.assertAlmostEqual(wet_oor["raw_index"], 200.0)
        self.assertEqual(wet_oor["flags"], ["OUT_OF_RANGE_WET", "CLIPPED"])

    def test_missing_is_explicit(self):
        res = relative_wetness_index(1, None, self.params)
        self.assertIsNone(res["value"])
        self.assertIsNone(res["raw_index"])
        self.assertIsNone(res["raw"])
        self.assertEqual(res["flags"], ["MISSING"])

    def test_invalid_inputs_rejected(self):
        for bad_raw in (True, False, float("nan"), float("inf"), 40000, -40000, "20550"):
            with self.assertRaises(ValueError):
                relative_wetness_index(0, bad_raw, self.params)
        for bad_channel in (True, "0", 3, -1):
            with self.assertRaises(ValueError):
                relative_wetness_index(bad_channel, 20000, self.params)

    def test_bad_endpoints_rejected(self):
        with self.assertRaises(ValueError):
            relative_wetness_index(0, 20, {"0": {"raw_dry": 10.0, "raw_water": 10.0}})


if __name__ == "__main__":
    unittest.main()
