# -*- coding: utf-8 -*-
"""verify_dsr_crosscheck.py — DSR 三方对拍: 本模块 vs skfolio vs oos-lab

需在隔离环境安装参考库(不进主依赖):
  pip install skfolio oos-lab
用法: python scripts/verify/verify_dsr_crosscheck.py
输出: 每个案例各方的 DSR 与最大绝对误差。有偏矩(本模块) vs 无偏矩(skfolio/oos-lab)
      的系统差在 T=100 时约 1e-5 量级,所以逐案容差设 1e-4(不是 1e-10);
      csqaq 同为有偏矩,与本模块差约 1e-14。
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astock_monitor.dsr import dsr, expected_max_sharpe  # noqa: E402

from skfolio import measures as skm  # noqa: E402
from oos_lab.metrics.deflated_sharpe import deflated_sharpe_ratio as oos_dsr  # noqa: E402
from oos_lab.metrics.deflated_sharpe import expected_max_sharpe as oos_emr  # noqa: E402

RNG = np.random.default_rng(2026)


def case_normal(T, mu, sigma):
    return RNG.normal(mu, sigma, size=T)


def case_fat_tails(T, mu):
    """学生 t(df=10, 母体峭度有限=4) + 负偏: 非正态案例。

    注意 df 必须 >4,否则母体峭度无穷,样本峭度不稳定且 DSR 常饱和到 0;
    负偏位移要控制在 mu 同量级以下,否则均值被压成强负、SR 爆负,案例又饱和。
    """
    r = RNG.standard_t(df=10, size=T) * 0.01 + mu
    r = r - np.exp(RNG.normal(0, 0.5, size=T)) * 2e-4  # 均值≈-2.3e-4,保留正 SR
    return r


# 案例刻意落在 DSR 0.2–0.98 区间: 饱和到 0/1 的案例没有对拍区分力。
# 每 SR 单位对应 z≈√(T-1)≈30,所以 SR-SR₀ 要控制在 0.04 左右,mu≈4e-4。
CASES = [
    ("normal_null", case_normal(1000, 0.0, 0.01), 10, 1e-4),
    ("normal_weak_edge", case_normal(1000, 5e-4, 0.01), 10, 1e-4),
    ("normal_edge_many_trials", case_normal(1000, 8e-4, 0.01), 500, 1e-4),
    ("fat_tails_edge", case_fat_tails(2000, 9e-4), 24, 2e-4),
    ("short_series", case_normal(100, 1.5e-3, 0.01), 5, 1e-4),
]


def main() -> int:
    worst = 0.0
    print(f"{'case':28s} {'ours':>12s} {'skfolio':>12s} {'oos-lab':>12s} {'max_err':>10s}")
    for name, r, n, var in CASES:
        trial_srs = RNG.normal(0.0, np.sqrt(var), size=n).tolist()
        ours = dsr(r, trial_sharpe_ratios=trial_srs)
        sk = float(skm.deflated_sharpe_ratio(r, np.asarray(trial_srs)))
        # oos-lab 接口是 (n_trials, var),用同一组 trial SR 的方差保证同输入
        oos = float(oos_dsr(r, n, float(np.var(trial_srs, ddof=1))))
        err = max(abs(ours - sk), abs(ours - oos))
        worst = max(worst, err)
        print(f"{name:28s} {ours:12.8f} {sk:12.8f} {oos:12.8f} {err:10.2e}")
    # expected_max_sharpe 单独对拍
    for n in (2, 10, 1000):
        v = 4e-4
        e = abs(expected_max_sharpe(n, v) - oos_emr(n, v))
        worst = max(worst, e)
        print(f"expected_max_sharpe N={n:<5d} ours={expected_max_sharpe(n, v):.10f} "
              f"oos-lab={oos_emr(n, v):.10f} err={e:.2e}")
    print(f"\nWORST_ABS_ERR(skfolio,oos-lab)={worst:.3e}")
    # 第四方(可选): 姊妹项目 csqaq-monitor 的 v1.5 实现(纯标准库,独立写成)。
    # 它要求被检验 SR 是 sr_list 的最大值,故把其余试验构造成"都低于被检验者"。
    try:
        sys.path.insert(0, r"C:\Users\14676\Documents\02-项目开发\CS2皮肤追踪\csqaq-monitor")
        from csqaq_monitor.quant_pro import deflated_sharpe as csqaq_ds
    except Exception as exc:  # noqa: BLE001
        print(f"csqaq 第四方跳过(未找到姊妹项目): {exc}")
    else:
        from astock_monitor.dsr import _moments
        import math
        worst4 = 0.0
        for name, r, n, var in CASES:
            T, sr, skew, kurt = _moments(r)
            others = sr - np.abs(RNG.normal(0.0, math.sqrt(var), size=n - 1))
            srs = others.tolist() + [sr]
            ref = csqaq_ds(srs, T, skew, kurt)["dsr_prob"]
            ours = dsr(r, trial_sharpe_ratios=srs)
            worst4 = max(worst4, abs(ours - ref))
            print(f"csqaq {name:24s} ours={ours:.8f} csqaq={ref:.8f} err={abs(ours-ref):.2e}")
        worst = max(worst, worst4)
    # 误差来源说明(2026-12-14 实测): 三方公式一致,差异全部来自偏度/峰度的估计方式——
    # 本模块与论文原始实现一致用有偏矩估计(np.mean(z**k));
    # oos-lab 用 scipy 无偏校正(bias=False),skfolio 同样带小样本校正。
    # T=100 时偏度相差约 3%,经 √(T-1) 放大后 DSR 相差约 1e-5;T→∞ 时差异→0。
    # 这是方法学选择而非 bug;容忍度设为 1e-4(小样本极端情形仍在此范围内)。
    return 0 if worst < 1e-4 else 1


if __name__ == "__main__":
    sys.exit(main())
