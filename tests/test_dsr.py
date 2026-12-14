# -*- coding: utf-8 -*-
"""test_dsr.py — DSR/PSR 测试(语义 + 边界 + 负对照 + run_on_file 口径)

2026-12-14 按独立审查(Claude Code)修正: 边界用例必须真正进入目标分支;
固定单一变量;加入负对照(打乱收益后 DSR 必须下降)。
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, r"C:\Users\14676\Documents\02-项目开发\股市量化\astock-monitor")
from astock_monitor.dsr import dsr, psr, expected_max_sharpe, run_on_file, _norm_ppf, _norm_cdf  # noqa: E402

RNG = np.random.default_rng(7)
NV = dict(n_trials=5, var_sharpe_across_trials=0.01)   # 合法试验参数,让边界用例走到 _moments/psr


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
        vals = [expected_max_sharpe(n, 0.01) for n in (2, 5, 10, 100)]
        self.assertEqual(vals, sorted(vals))

    def test_bad_args(self):
        with self.assertRaises(ValueError):
            expected_max_sharpe(0, 0.01)
        with self.assertRaises(ValueError):
            expected_max_sharpe(5, -1.0)


class TestDsr(unittest.TestCase):
    def test_pure_noise_fails(self):
        """零真值策略 + 多次试验 → DSR 应远低于 0.95。"""
        self.assertLess(dsr(noise(), **NV), 0.95)

    def test_strong_edge_passes_with_few_trials(self):
        r = noise() + 0.003
        self.assertGreaterEqual(dsr(r, n_trials=2, var_sharpe_across_trials=1e-6), 0.95)

    def test_more_trials_deflates(self):
        """固定 V 只变 N: 试验越多 DSR 越低(单变量)。"""
        r = noise() + 0.002
        few = dsr(r, n_trials=2, var_sharpe_across_trials=1e-4)
        many = dsr(r, n_trials=100, var_sharpe_across_trials=1e-4)
        self.assertLess(many, few)

    def test_negative_control_shuffle(self):
        """负对照: 把有边际的收益打乱均值不变,DSR 不应升高;把边际去掉后必须下降。"""
        r = noise() + 0.002
        base = dsr(r, **NV)
        self.assertLessEqual(dsr(np.random.default_rng(1).permutation(r), **NV), base + 1e-12)
        no_edge = dsr(r - 0.002, **NV)
        self.assertLess(no_edge, base - 0.5)          # 有区分力: 下降幅度必须显著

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

    def test_both_arg_styles_rejected(self):
        with self.assertRaises(ValueError):
            dsr(noise(), trial_sharpe_ratios=[0.1, 0.2], **NV)

    def test_zero_variance_raises_in_moments(self):
        """带合法试验参数,确保异常来自 _moments 而非缺参守卫。"""
        with self.assertRaisesRegex(ValueError, "方差"):
            dsr(np.zeros(10), **NV)

    def test_too_short_raises_in_moments(self):
        with self.assertRaisesRegex(ValueError, "4 期"):
            dsr(np.zeros(3), **NV)

    def test_non_positive_denominator_raises_in_psr(self):
        """强负 SR + 低峰度(T=5 全负序列)→ PSR 分母非正 → 报错来自 psr。"""
        r = [-0.554098, -0.533858, -0.498586, -0.941164, -0.933646]
        with self.assertRaisesRegex(ValueError, "分母"):
            dsr(r, **NV)


def _write_combo(tmp, flat=False):
    """造 final_combination.json: 两个有噪声家族 + 一个强边际家族(+可选平坦家族)。"""
    rng = np.random.default_rng(3)
    s = {"A": rng.normal(0, .01, 300).tolist(),
         "B": (rng.normal(0, .01, 300) + 5e-4).tolist(),
         "C": rng.normal(0, .01, 300).tolist()}
    if flat:
        s["D"] = [0.0] * 300
    p = Path(tmp) / "final_combination.json"
    p.write_text(json.dumps({"strategies": {k: {"period_rets": v} for k, v in s.items()}}), encoding="utf-8")
    return p


class TestRunOnFile(unittest.TestCase):
    def test_strict_flag_only_on_max_sr(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = run_on_file(_write_combo(tmp))
        strict = [k for k, v in rep["strategies"].items() if v["strict_dsr"]]
        self.assertEqual(strict, [rep["selected_winner"]])
        self.assertEqual(rep["selected_winner"], "B")
        self.assertEqual(rep["n_trials"], 3)

    def test_flat_family_is_null_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = run_on_file(_write_combo(tmp, flat=True))
        self.assertIsNone(rep["strategies"]["D"]["dsr"])
        self.assertIn("不可计算", rep["strategies"]["D"]["band"])
        self.assertIsNotNone(rep["strategies"]["B"]["dsr"])

    def test_override_trials_deflates(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_combo(tmp)
            base = run_on_file(p)
            more = run_on_file(p, n_trials=50, var_sharpe_across_trials=0.01)
        self.assertEqual(more["n_trials"], 50)
        self.assertLess(more["strategies"]["B"]["dsr"], base["strategies"]["B"]["dsr"])


if __name__ == "__main__":
    unittest.main()
