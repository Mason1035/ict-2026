import copy
import unittest

from data_intake.dry_water_adapter import evaluate_observation, load_parameters


class DryWaterAdapterTests(unittest.TestCase):
    def evaluate(self, **kw):
        args = dict(
            channel=0,
            raw=20550,
            valid=True,
            firmware_sha256=load_parameters()["firmware_elf_sha256"],
        )
        args.update(kw)
        return evaluate_observation(**args)

    def test_endpoints_and_safety_fields(self):
        r0 = self.evaluate(channel=0, raw=20550)
        self.assertEqual(r0["w_rel_pct"], 0.0)
        self.assertEqual(r0["raw"], 20550)
        self.assertIsNone(r0["vwc_pct"])
        self.assertFalse(r0["risk_eligible"])
        self.assertFalse(r0["fusion_eligible"])
        self.assertEqual(r0["unit"], "dry_soil_water_relative_wetness_index")
        self.assertEqual(self.evaluate(channel=1, raw=17579.5)["w_rel_pct"], 100.0)
        self.assertEqual(self.evaluate(channel=2, raw=16151)["w_rel_pct"], 100.0)

    def test_unknown_firmware_never_evaluated(self):
        r = self.evaluate(firmware_sha256="0" * 64)
        self.assertIsNone(r["w_rel_pct"])
        self.assertIn("FIRMWARE_NOT_APPLICABLE", r["quality_flags"])

    def test_invalid_sample_never_evaluated(self):
        r = self.evaluate(valid=False)
        self.assertIsNone(r["w_rel_pct"])
        self.assertIn("INVALID_OBSERVATION", r["quality_flags"])

    def test_null_stays_null(self):
        r = self.evaluate(raw=None)
        self.assertIsNone(r["w_rel_pct"])
        self.assertIsNone(r["raw"])
        self.assertEqual(r["quality_flags"], ["MISSING"])

    def test_out_of_range_preserves_raw_and_flags(self):
        r_dry = self.evaluate(channel=2, raw=20600)
        self.assertEqual(r_dry["w_rel_pct"], 0.0)
        self.assertEqual(r_dry["raw"], 20600)
        self.assertLess(r_dry["w_rel_pct_unclipped"], 0.0)
        self.assertEqual(r_dry["quality_flags"], ["OUT_OF_RANGE_DRY", "CLIPPED"])

        r_wet = self.evaluate(channel=1, raw=16000)
        self.assertEqual(r_wet["w_rel_pct"], 100.0)
        self.assertEqual(r_wet["raw"], 16000)
        self.assertGreater(r_wet["w_rel_pct_unclipped"], 100.0)
        self.assertEqual(r_wet["quality_flags"], ["OUT_OF_RANGE_WET", "CLIPPED"])

    def test_tampered_parameters_rejected_without_mutation(self):
        p = load_parameters()
        original = copy.deepcopy(p)
        self.evaluate(parameters=p)
        self.assertEqual(p, original)
        p["parameters"]["1"]["raw_dry"] += 1
        with self.assertRaises(ValueError):
            self.evaluate(parameters=p)


if __name__ == "__main__":
    unittest.main()
