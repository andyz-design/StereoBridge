"""Tests for the 4.0 routing, packing, clock map and calibration math (NumPy only)."""
import struct
import unittest

import numpy as np

import surround as sr


def block(n_channels, n=8):
    """Each channel carries a constant: channel i -> 0.1 * (i + 1)."""
    return np.tile(0.1 * (np.arange(n_channels) + 1), (n, 1)).astype(np.float32)


class TestClassify(unittest.TestCase):
    def test_real_vs_fake(self):
        self.assertTrue(sr.classify(4).real_surround)
        self.assertTrue(sr.classify(6).real_surround)
        self.assertTrue(sr.classify(8).real_surround)
        self.assertFalse(sr.classify(2).real_surround)
        self.assertFalse(sr.classify(1).real_surround)
        self.assertFalse(sr.classify(3).real_surround)
        self.assertIn("普通立体声", sr.classify(2).note)

    def test_never_atmos(self):
        for n in (2, 4, 6, 8):
            d = sr.classify(n).to_dict()
            self.assertFalse(d["atmos"])
            self.assertNotIn("Atmos", d["format"].replace("Dolby Atmos", ""))
        self.assertFalse(sr.ChannelBedRenderer().is_dolby_atmos)


class TestRouting(unittest.TestCase):
    def test_quad_is_straight_copy(self):
        out = sr.route(block(4), sr.mixing_matrix(4))
        np.testing.assert_allclose(out[0], [0.1, 0.2, 0.3, 0.4], atol=1e-6)

    def test_stereo_rear_stays_silent(self):
        out = sr.route(block(2), sr.mixing_matrix(2))
        np.testing.assert_allclose(out[0], [0.1, 0.2, 0.0, 0.0], atol=1e-7)

    def test_no_lr_synthesis_for_stereo(self):
        rng = np.random.default_rng(1)
        left = rng.uniform(-0.5, 0.5, 4800)
        for right in (left, -left, rng.uniform(-0.5, 0.5, 4800)):
            frames = np.column_stack((left, right)).astype(np.float32)
            out = sr.route(frames, sr.mixing_matrix(2))
            self.assertEqual(float(np.abs(out[:, 2:]).max()), 0.0)   # SL, SR always exactly silent

    def test_mono_goes_to_fronts_only(self):
        out = sr.route(block(1), sr.mixing_matrix(1))
        np.testing.assert_allclose(out[0], [0.1, 0.1, 0.0, 0.0], atol=1e-7)

    def test_5_1_extracts_real_surrounds_and_folds_center(self):
        # channels: FL .1  FR .2  FC .3  LFE .4  BL .5  BR .6
        m = sr.mixing_matrix(6)
        norm = 1 + sr.SQRT_HALF
        out = sr.route(block(6), m)[0]
        np.testing.assert_allclose(out[0], (0.1 + sr.SQRT_HALF * 0.3) / norm, atol=1e-6)
        np.testing.assert_allclose(out[1], (0.2 + sr.SQRT_HALF * 0.3) / norm, atol=1e-6)
        np.testing.assert_allclose(out[2], 0.5 / norm, atol=1e-6)      # SL <- BL only
        np.testing.assert_allclose(out[3], 0.6 / norm, atol=1e-6)      # SR <- BR only

    def test_5_1_without_center_mix_is_exact(self):
        out = sr.route(block(6), sr.mixing_matrix(6, center_mix=False))[0]
        np.testing.assert_allclose(out, [0.1, 0.2, 0.5, 0.6], atol=1e-6)

    def test_lfe_off_by_default_and_optional(self):
        base = sr.route(block(6), sr.mixing_matrix(6, center_mix=False))[0]
        with_lfe = sr.route(block(6), sr.mixing_matrix(6, center_mix=False, lfe_mix=True))[0]
        self.assertAlmostEqual(float(base[0]), 0.1, places=6)
        self.assertGreater(float(with_lfe[0]) * 1.0, 0.0)
        self.assertNotAlmostEqual(float(with_lfe[0]), float(base[0]), places=3)

    def test_7_1_rear_direct_and_side_folded(self):
        # FL .1 FR .2 FC .3 LFE .4 BL .5 BR .6 SL .7 SR .8
        norm = 1 + sr.SQRT_HALF
        out = sr.route(block(8), sr.mixing_matrix(8))[0]
        np.testing.assert_allclose(out[2], (0.5 + sr.SQRT_HALF * 0.7) / norm, atol=1e-6)
        np.testing.assert_allclose(out[3], (0.6 + sr.SQRT_HALF * 0.8) / norm, atol=1e-6)
        rear_only = sr.route(block(8), sr.mixing_matrix(8, center_mix=False, fold_side=False))[0]
        np.testing.assert_allclose(rear_only, [0.1, 0.2, 0.5, 0.6], atol=1e-6)

    def test_normalisation_prevents_clipping(self):
        full = np.ones((4, 6), dtype=np.float32)
        out = sr.route(full, sr.mixing_matrix(6))
        self.assertLessEqual(float(np.abs(out).max()), 1.0 + 1e-6)
        out8 = sr.route(np.ones((4, 8), dtype=np.float32), sr.mixing_matrix(8))
        self.assertLessEqual(float(np.abs(out8).max()), 1.0 + 1e-6)

    def test_renderer_matches_route(self):
        r = sr.ChannelBedRenderer()
        frames = block(6)
        np.testing.assert_allclose(r.render(frames, sr.classify(6)), sr.route(frames, sr.mixing_matrix(6)))

    def test_shape_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            sr.route(block(2), sr.mixing_matrix(4))


class TestPacking(unittest.TestCase):
    def test_four_independent_channels_and_rear_stereo(self):
        four = np.array([[0.0, 1.0, -1.0, 0.5], [0.25, -0.5, 0.0, -0.25]], dtype=np.float32)
        p = sr.pack_roles(four, 27, 12345.0)
        for name in ("FL", "FR", "SL", "SR", "REAR"):
            self.assertEqual(struct.unpack("<Id", p[name][:12]), (27, 12345.0))
        mono = {n: np.frombuffer(p[n][12:], dtype="<i2").tolist() for n in ("FL", "FR", "SL", "SR")}
        self.assertEqual(mono["FL"], [0, 8191])
        self.assertEqual(mono["FR"], [32767, -16383])
        self.assertEqual(mono["SL"], [-32767, 0])
        self.assertEqual(mono["SR"], [16383, -8191])
        rear = np.frombuffer(p["REAR"][12:], dtype="<i2").tolist()
        self.assertEqual(rear, [-32767, 16383, 0, -8191])       # SL0 SR0 SL1 SR1
        self.assertEqual(len(p["REAR"]), 12 + 2 * 2 * 2)

    def test_rear_pair_is_not_a_mix(self):
        four = np.zeros((6, 4), dtype=np.float32)
        four[:, 2] = 0.5                                        # only SL has signal
        rear = np.frombuffer(sr.pack_roles(four, 0, 0.0)["REAR"][12:], dtype="<i2")
        self.assertTrue((rear[0::2] != 0).all())
        self.assertTrue((rear[1::2] == 0).all())

    def test_frame_index_wraps_u32(self):
        p = sr.pack_roles(np.zeros((1, 4), dtype=np.float32), (1 << 32) + 5, 1.0)
        self.assertEqual(struct.unpack("<Id", p["FL"][:12])[0], 5)

    def test_only_the_requested_roles_are_packed(self):
        rng = np.random.default_rng(7)
        six = rng.uniform(-1.3, 1.3, (960, 6)).astype(np.float32)       # some samples beyond full scale
        full = sr.pack_roles(six, 5, 2.0)
        self.assertEqual(set(full), {"FL", "FR", "SL", "SR", "FC", "LFE", "REAR", "FRONT"})
        some = sr.pack_roles(six, 5, 2.0, frozenset({"FR", "LFE", "REAR"}))
        self.assertEqual(set(some), {"FR", "LFE", "REAR"})
        for name, packet in some.items():
            self.assertEqual(packet, full[name])
        self.assertEqual(sr.pack_roles(six, 5, 2.0, frozenset()), {})

    def test_packets_do_not_depend_on_the_memory_layout_of_the_block(self):
        rng = np.random.default_rng(8)
        six = rng.uniform(-1.3, 1.3, (960, 6)).astype(np.float32)
        expect = np.clip(six, -1.0, 1.0) * 32767                        # truncated to int16, never wrapped
        for block_ in (np.ascontiguousarray(six), np.asfortranarray(six)):
            p = sr.pack_roles(block_, 0, 0.0)
            for name, i in sr.ALL_INDEX.items():
                np.testing.assert_array_equal(np.frombuffer(p[name][12:], dtype="<i2"), expect[:, i].astype("<i2"))
            front = np.frombuffer(p["FRONT"][12:], dtype="<i2").reshape(-1, 2)
            np.testing.assert_array_equal(front, expect[:, 0:2].astype("<i2"))      # FL0 FR0 FL1 FR1 ...
            rear = np.frombuffer(p["REAR"][12:], dtype="<i2").reshape(-1, 2)
            np.testing.assert_array_equal(rear, expect[:, 2:4].astype("<i2"))       # SL0 SR0 SL1 SR1 ...

    def test_bass_management_input_matches_the_plain_definition(self):
        rng = np.random.default_rng(9)
        for channels in (1, 2, 4, 6, 8):
            frames = rng.uniform(-1, 1, (960, channels)).astype(np.float32)
            mains = np.delete(frames, 3, axis=1) if channels in (6, 8) else frames     # every channel but LFE
            np.testing.assert_array_equal(sr.main_bass(frames), mains.mean(axis=1).astype(np.float32))


class TestClockMap(unittest.TestCase):
    def test_smooths_jitter(self):
        c = sr.ClockMap(alpha=0.05)
        rng = np.random.default_rng(0)
        for k in range(2000):
            frame = k * 960
            ms = 1000.0 + frame * 1000 / sr.RATE + rng.normal(0, 4)
            c.update(frame, ms)
        self.assertAlmostEqual(c.ms_at(0), 1000.0, delta=2.0)
        self.assertAlmostEqual(c.ms_at(48000) - c.ms_at(0), 1000.0, places=6)

    def test_empty(self):
        self.assertIsNone(sr.ClockMap().ms_at(10))


class TestCalibration(unittest.TestCase):
    RATE = sr.RATE

    def make_mic(self, true_latency_s, common_s, noise=0.01, seed=3):
        """Mic recording: click k heard at expected_k + latency + common offset."""
        rng = np.random.default_rng(seed)
        click = sr.calibration_click()
        t0 = 100.0
        total = 12.0
        mic = rng.normal(0, noise, int(total * self.RATE))
        expected = {}
        for k, (ch, lat) in enumerate(true_latency_s.items()):
            exp = t0 + 1.0 + 1.2 * k                           # when it SHOULD be heard (server clock)
            expected[ch] = exp
            at = int((exp + lat + common_s - t0) * self.RATE)
            mic[at:at + len(click)] += click * 0.5
        return mic, t0, expected

    def test_detects_known_offsets(self):
        lat = {"FL": 0.020, "FR": 0.055, "SL": 0.090, "SR": 0.090}
        mic, t0, expected = self.make_mic(lat, common_s=0.037)
        res, missing = sr.measure_residuals(mic, self.RATE, t0, expected)
        self.assertEqual(missing, [])
        for ch in lat:
            self.assertAlmostEqual(res[ch], lat[ch] + 0.037, delta=0.0003)

    def test_trims_align_everything(self):
        lat = {"FL": 0.020, "FR": 0.055, "SL": 0.090, "SR": 0.090}
        mic, t0, expected = self.make_mic(lat, common_s=0.037)
        res, _ = sr.measure_residuals(mic, self.RATE, t0, expected)
        trims = sr.compute_trims({c: 0 for c in lat}, res)
        # After applying trims every channel's total lateness (lat + trim) must be equal (±1 ms).
        totals = [lat[c] * 1000 + trims[c] for c in lat]
        self.assertLess(max(totals) - min(totals), 1.5)
        self.assertGreater(trims["FL"], trims["FR"])           # earliest device is delayed most
        self.assertGreater(trims["FR"], trims["SL"])
        self.assertEqual(trims["SL"], trims["SR"])

    def test_trims_account_for_existing_trims(self):
        lat = {"FL": 0.020, "FR": 0.060}
        current = {"FL": 0, "FR": -40}                         # FR already compensated by 40 ms
        # residual seen by the mic is lateness AFTER current trims
        resid = {"FL": 0.020, "FR": 0.060 - 0.040}
        trims = sr.compute_trims(current, resid)
        self.assertEqual(trims, current)                       # already aligned -> unchanged

    def test_limit_and_unmeasured_channels(self):
        trims = sr.compute_trims({"FL": 0, "FR": 0, "SL": 25}, {"FL": 0.0, "FR": 1.0}, limit_ms=300)
        self.assertEqual(trims["SL"], 25)
        self.assertGreaterEqual(trims["FR"], -300)
        self.assertLessEqual(trims["FL"], 300)

    def test_noise_only_is_not_detected(self):
        rng = np.random.default_rng(9)
        mic = rng.normal(0, 0.05, 6 * self.RATE)
        res, missing = sr.measure_residuals(mic, self.RATE, 0.0, {"FL": 2.0, "FR": 3.2})
        self.assertEqual(sorted(missing), ["FL", "FR"])
        self.assertEqual(res, {})


if __name__ == "__main__":
    unittest.main()
