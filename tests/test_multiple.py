# -*- coding: utf-8 -*-
"""tests/test_multiple.py — BH FDR / Bonferroni 校正的已知答案 + 性质测试。

参考实现独立手写(不用被测函数),避免循环论证。
"""
import random
import unittest

from astock_monitor.multiple import benjamini_hochberg, bh_adjust, bonferroni, dsr_to_p


def _ref_bh(items, q):
    """独立参考: step-up 找最大 k;q_adj 用定义式 min_{j>=k} 直接算(双重循环,慢但直白)。"""
    n = len(items)
    s = sorted(items, key=lambda x: x[1])
    max_k = -1
    for k in range(n):
        if s[k][1] <= (k + 1) / n * q:
            max_k = k
    surv = [lab for k, (lab, _) in enumerate(s) if k <= max_k]
    qa = []
    for k in range(n):
        qa.append(min(1.0, min(s[j][1] * n / (j + 1) for j in range(k, n))))
    return surv, qa, s


class TestKnownAnswers(unittest.TestCase):
    def test_textbook_monotone_case(self):
        """p=[0.01,0.04,0.03]: 原始 q=[0.03,0.045,0.04] 非单调 → 修正后 [0.03,0.04,0.04]。"""
        surv, rej, detail = benjamini_hochberg([("a", 0.01), ("b", 0.04), ("c", 0.03)], q=0.05)
        self.assertEqual([x[0] for x in surv], ["a", "c", "b"])
        self.assertEqual(rej, [])
        self.assertEqual([round(d[3], 10) for d in detail], [0.03, 0.04, 0.04])
        self.assertEqual([d[0] for d in detail], ["a", "c", "b"])  # 按 p 升序

    def test_partial_rejection(self):
        """p=[0.001,0.04,0.03,0.5]: 只有 0.001 过(0.03>0.025, 0.04>0.0375)。"""
        surv, rej, _ = benjamini_hochberg([("w", 0.001), ("x", 0.04), ("y", 0.03), ("z", 0.5)], q=0.05)
        self.assertEqual([x[0] for x in surv], ["w"])
        self.assertEqual(rej, ["y", "x", "z"])

    def test_none_significant(self):
        surv, rej, _ = benjamini_hochberg([("a", 0.5), ("b", 0.6)], q=0.05)
        self.assertEqual(surv, [])
        self.assertEqual(rej, ["a", "b"])

    def test_empty(self):
        self.assertEqual(benjamini_hochberg([]), ([], [], []))
        self.assertEqual(bonferroni([]), ([], []))

    def test_single(self):
        surv, rej, detail = benjamini_hochberg([("only", 0.03)], q=0.05)
        self.assertEqual(len(surv), 1)
        self.assertAlmostEqual(detail[0][3], 0.03)

    def test_bh_adjust_keeps_input_order(self):
        self.assertEqual([round(x, 10) for x in bh_adjust([0.04, 0.01, 0.03])], [0.04, 0.03, 0.04])

    def test_q_value_is_capped_at_one(self):
        _, _, detail = benjamini_hochberg([("a", 0.9), ("b", 0.95)], q=0.05)
        self.assertTrue(all(d[3] <= 1.0 for d in detail))


class TestBonferroni(unittest.TestCase):
    def test_alpha_divided_by_n(self):
        surv, rej = bonferroni([("a", 0.01), ("b", 0.03), ("c", 0.02)], alpha=0.05)
        self.assertEqual([x[0] for x in surv], ["a"])   # 0.05/3≈0.0167,只有 0.01 过
        self.assertEqual(rej, ["b", "c"])
        self.assertAlmostEqual(surv[0][2], 0.03)          # 校正后 p = p·n

    def test_bh_at_least_as_powerful_as_bonferroni(self):
        """性质: BH 的存活集永远 ⊇ Bonferroni 的存活集(FDR 比 FWER 松)。"""
        rng = random.Random(1)
        for _ in range(500):
            items = [(i, rng.random() ** 2) for i in range(rng.randint(1, 12))]
            bh, _, _ = benjamini_hochberg(items, q=0.05)
            bf, _ = bonferroni(items, alpha=0.05)
            self.assertTrue({x[0] for x in bf} <= {x[0] for x in bh}, items)


class TestProperties(unittest.TestCase):
    def test_matches_independent_reference_on_random_inputs(self):
        rng = random.Random(7)
        for _ in range(1000):
            n = rng.randint(1, 20)
            items = [(i, rng.random()) for i in range(n)]
            q = rng.choice([0.01, 0.05, 0.1, 0.25])
            surv, rej, detail = benjamini_hochberg(items, q=q)
            ref_surv, ref_qa, _ = _ref_bh(items, q)
            self.assertEqual([x[0] for x in surv], ref_surv, (items, q))
            self.assertEqual([d[3] for d in detail], ref_qa, (items, q))
            self.assertEqual(sorted([x[0] for x in surv] + rej), list(range(n)))  # 不重不漏

    def test_adjusted_q_is_monotone_nondecreasing_in_sorted_p(self):
        rng = random.Random(3)
        for _ in range(1000):
            items = [(i, rng.random()) for i in range(rng.randint(2, 30))]
            _, _, detail = benjamini_hochberg(items)
            qs = [d[3] for d in detail]
            self.assertEqual(qs, sorted(qs), (items, qs))

    def test_step_up_is_at_least_as_liberal_as_raw_q(self):
        """单调修正只会让 q 变小或不变: q_adj ≤ p·n/(k+1)。"""
        rng = random.Random(5)
        for _ in range(1000):
            items = [(i, rng.random()) for i in range(rng.randint(2, 30))]
            _, _, detail = benjamini_hochberg(items)
            for k, (_, p, _, qa) in enumerate(detail):
                self.assertLessEqual(qa, p * len(items) / (k + 1) + 1e-15)

    def test_survivors_exactly_q_adj_below_or_equal_q(self):
        """决策与 q_adj 自洽: 存活 ⇔ q_adj ≤ q(这正是单调修正带来的好处,原始 q 做不到)。"""
        rng = random.Random(11)
        for _ in range(1000):
            items = [(i, rng.random()) for i in range(rng.randint(1, 30))]
            q = rng.choice([0.05, 0.1, 0.2])
            surv, _, detail = benjamini_hochberg(items, q=q)
            self.assertEqual({x[0] for x in surv}, {d[0] for d in detail if d[3] <= q + 1e-15})


class TestValidation(unittest.TestCase):
    def test_bad_q(self):
        with self.assertRaises(ValueError):
            benjamini_hochberg([("a", 0.1)], q=1.5)

    def test_bad_p(self):
        with self.assertRaises(ValueError):
            benjamini_hochberg([("a", 1.2)])

    def test_duplicate_labels(self):
        with self.assertRaises(ValueError):
            benjamini_hochberg([("a", 0.1), ("a", 0.2)])

    def test_ties_are_stable(self):
        """同 p 值按输入顺序排,与 csqaq 的 sorted(key=p) 一致。"""
        _, _, detail = benjamini_hochberg([("x", 0.02), ("y", 0.02)])
        self.assertEqual([d[0] for d in detail], ["x", "y"])


class TestDsrToP(unittest.TestCase):
    def test_flip(self):
        self.assertAlmostEqual(dsr_to_p(0.97), 0.03)
        self.assertEqual(dsr_to_p(None), 1.0)
        self.assertEqual(dsr_to_p(float("nan")), 1.0)


if __name__ == "__main__":
    unittest.main()
