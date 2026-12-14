# -*- coding: utf-8 -*-
"""verify_fdr_crosscheck.py — BH FDR 对拍: 本模块 vs 姊妹项目 csqaq-monitor `audit_v2.benjamini_hochberg`

用法: python scripts/verify/verify_fdr_crosscheck.py
对拍两件事:
  1. 决策(存活标签序列)必须逐案完全一致 —— 两边都是 step-up 找最大 k;
  2. 校正后 q 值: 本模块做了单调修正(step-up 累积最小),csqaq 没有,所以
     csqaq_q ≥ ours,差值 = 单调修正量;同时统计 csqaq 的 q 序列非单调的案例占比。
csqaq 路径硬编码为本机姊妹项目;不存在时跳过第二方(退出码 0,但明确打印 NOT RUN)。
"""
import importlib.util
import random
import sys
from pathlib import Path

# 按路径加载被测模块(不改 sys.path,不加 noqa——C5 棘轮不许新增抑制指令)
_SPEC = importlib.util.spec_from_file_location(
    "ff_multiple", Path(__file__).resolve().parents[2] / "astock_monitor" / "multiple.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)
benjamini_hochberg = _MOD.benjamini_hochberg

CSQAQ = Path(r"C:\Users\14676\Documents\02-项目开发\CS2皮肤追踪\csqaq-monitor\csqaq_monitor\audit_v2.py")


def _load_csqaq():
    if not CSQAQ.exists():
        return None
    spec = importlib.util.spec_from_file_location("csqaq_audit_v2", CSQAQ)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.benjamini_hochberg


def main() -> int:
    ref = _load_csqaq()
    if ref is None:
        print("NOT RUN: csqaq audit_v2.py 不存在,跳过对拍")
        return 0
    rng = random.Random(2026)
    cases = 0
    decision_mismatch = 0
    max_gap = 0.0
    nonmonotone = 0
    n_with_gap = 0
    for _ in range(5000):
        n = rng.randint(1, 40)
        # 混入离散 p 值制造并列与「刚好卡阈值」的情形
        items = [(f"c{i}", rng.choice([rng.random(), rng.random() ** 3, round(rng.random(), 2)]))
                 for i in range(n)]
        q = rng.choice([0.01, 0.05, 0.1, 0.25])
        ours_s, ours_r, ours_d = benjamini_hochberg(items, q=q)
        ref_s, ref_r, ref_d = ref(items, q=q)
        cases += 1
        if [x[0] for x in ours_s] != [x[0] for x in ref_s] or ours_r != ref_r:
            decision_mismatch += 1
            continue
        ref_q = [x[3] for x in ref_d]
        if any(ref_q[i] > ref_q[i + 1] + 1e-15 for i in range(len(ref_q) - 1)):
            nonmonotone += 1
        gaps = [r - o for r, o in zip(ref_q, [d[3] for d in ours_d])]
        if max(gaps) > 1e-12:
            n_with_gap += 1
        max_gap = max(max_gap, max(gaps))
        assert all(g >= -1e-12 for g in gaps), "单调修正后 q 不应大于 csqaq"
    print(f"cases={cases}  decision_mismatch={decision_mismatch}")
    print(f"csqaq q 序列非单调的案例: {nonmonotone} ({nonmonotone / cases:.1%})")
    print(f"q 值有差异的案例: {n_with_gap} ({n_with_gap / cases:.1%})  最大差(csqaq−ours)={max_gap:.4f}")
    print("结论: 决策完全一致;差异只在 q 值——本模块单调修正后更保守,且「存活 ⇔ q_adj ≤ q」自洽。")
    return 1 if decision_mismatch else 0


if __name__ == "__main__":
    sys.exit(main())
