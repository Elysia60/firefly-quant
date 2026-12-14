# -*- coding: utf-8 -*-
"""test_dsr.py — DSR/PSR 测试(语义 + 边界 + 分布性质)"""
import sys
import unittest

import numpy as np

sys.path.insert(0, r"C:\Users\14676\Documents\02-项目开发\股市量化\astock-monitor")
from astock_monitor.dsr import dsr, psr, expected_max_sharpe, _norm_ppf, _norm_cdf  # noqa: E402

RNG = np.random.default_rng(7)


def noise(T=1000):
    return RNG.normal(0.0, 0.01, size=T)


class TestPpf(unittest.TestCase):
    def test_known_quantiles(self):
        self.assertAlmostEqual(_norm_ppf(0.975), 1.959964, places=5)
        self.assertAlmostEqual(_norm_ppf(0.5), 0.0, places=10)
        self.assertAlmostEqual(_norm_ppf(0.025), -1.959964, places=5)

    def test_roundtrip(self):
        for p in (0.01, 0.3, 0.7, 0.99):
            self.assertAlmostEqual(_norm_cdf(_norm_ppf(p)), p, places=10)

    def test_bad_p(self):
        with self.assertRaises(ValueError):
            _norm_ppf(1.0)


class TestExpectedMax(unittest.TestCase):
    def test_single_trial_is_zero(self):
        self.assertEqual(expected_max_sharpe(1, 0.01), 0.0)

    def test_zero_var_is_zero(self):
        self.assertEqual(expected_max_sharpe(10, 0.0), 0.0)

    def test_monotone_in_trials(self):
        v = 0.01
        vals = [expected_max_sharpe(n, v) for n in (2, 5, 10, 100)]
        self.assertEqual(vals, sorted(vals))

    def test_bad_args(self):
        with self.assertRaises(ValueError):
            expected_max_sharpe(0, 0.01)
        with self.assertRaises(ValueError):
            expected_max_sharpe(5, -1.0)


class TestDsr(unittest.TestCase):
    def test_pure_noise_fails(self):
        """零真值策略 + 多次试验 → DSR 应远低于 0.95。"""
        r = noise()
        self.assertLess(dsr(r, n_trials=10, var_sharpe_across_trials=0.01), 0.95)

    def test_strong_edge_passes_with_few_trials(self):
        r = noise() + 0.003
        self.assertGreaterEqual(dsr(r, n_trials=2, var_sharpe_across_trials=1e-6), 0.95)

    def test_more_trials_deflates(self):
        """同一收益,试验越多 DSR 越低(选择偏差修正方向)。"""
        r = noise() + 0.002
        few = dsr(r, n_trials=2, var_sharpe_across_trials=1e-6)
        many = dsr(r, n_trials=100, var_sharpe_across_trials=1e-4)
        self.assertLess(many, few)

    def test_trial_list_input(self):
        r = noise() + 0.002
        a = dsr(r, trial_sharpe_ratios=[0.1, 0.2, 0.15])
        b = dsr(r, n_trials=3, var_sharpe_across_trials=float(np.var([0.1, 0.2, 0.15], ddof=1)))
        self.assertAlmostEqual(a, b, places=12)

    def test_single_trial_equals_psr_zero(self):
        r = noise()
        self.assertAlmostEqual(dsr(r, trial_sharpe_ratios=[0.05]), psr(r, 0.0), places=12)

    def test_missing_args(self):
        with self.assertRaises(ValueError):
            dsr(noise())
        with self.assertRaises(ValueError):
            dsr(np.zeros(10))

    def test_bad_returns(self):
        with self.assertRaises(ValueError):
            dsr(np.zeros(10))           # 零方差
        with self.assertRaises(ValueError):
            dsr(np.zeros(3))           # T<4


if __name__ == "__main__":
    unittest.main()
