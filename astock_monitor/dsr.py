# -*- coding: utf-8 -*-
"""dsr.py — 虚值夏普比率 DSR(Bailey & López de Prado 2014 · 零依赖 numpy)

出处: Bailey, D. H. & López de Prado, M., "The Deflated Sharpe Ratio: Correcting
for Selection Bias, Backtest Overfitting and Non-Normality", Journal of Portfolio
Management 2014。PSR 部分出自同作者 "Sharpe Ratios as a Test of Random Strategy
Performance" (2008)。参考实现: skfolio `deflated_sharpe_ratio` 与 oos-lab
`metrics.deflated_sharpe` —— 本模块与两者对拍(见 scripts/verify/)。

它回答的问题: 你在 N 次试验里挑出的那个最高 Sharpe,扣掉"挑出来的运气"之后,
真实 Sharpe 大于 0 的概率有多大?  ≥0.95 才算通过。

三个函数,一条推导链:
  1. psr(returns, sr_star)                → 真实 SR > SR* 的概率(PSR)
  2. expected_max_sharpe(n_trials, var)   → N 次零真值试验的最高 SR 期望(SR₀)
  3. dsr(returns, trials)                 → PSR(SR₀) —— 扣除选择偏差后的 PSR

公式(每期单位,不年化):
  PSR = Z[ (SR − SR*) · √(T−1) / √(1 − γ₃·SR + (γ₄−1)/4·SR²) ]
  SR₀ = √V · [(1−γ)·Z⁻¹(1−1/N) + γ·Z⁻¹(1−1/(N·e))]      γ=欧拉常数
  DSR = PSR(SR₀)

红线: 零依赖;纯函数可测;不碰湖/不碰交易;
峰度为非超额峰度(正态=3)——用超额峰度会算偏。

方法学选择(与 skfolio/oos-lab 的已知差异):
  偏度/峰度用有偏矩估计(np.mean(z**k)),与 Bailey 原始实现一致。
  oos-lab/skfolio 用无偏小样本校正,T 越小差异越大(T=100 时 DSR 相差 ~1e-5,
  T≥1000 时 <1e-6)。两种都符合论文定义;本模块选有偏是为了与原文可复现。

判读阈值(预注册,写死): DSR ≥ 0.95 通过;0.90–0.95 弱通过;<0.90 不过。

用法:
  from astock_monitor.dsr import dsr, psr, expected_max_sharpe
  dsr(returns, trial_sharpe_ratios=[0.05, 0.04, 0.02, 0.01])   # 全部试验 SR
  dsr(returns, n_trials=10, var_sharpe_across_trials=0.01)      # 只知 N 与离散度
  python -m astock_monitor.dsr final_combination.json           # 对 A/B/C/D 家族跑 DSR
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

THRESH_PASS = 0.95
THRESH_WEAK = 0.90
EULER_GAMMA = 0.5772156649015329


def _norm_cdf(x: float) -> float:
    """标准正态 CDF(erfc 形式,数值稳定)。"""
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def _norm_ppf(p: float) -> float:
    """标准正态分位数 Z⁻¹: 对 _norm_cdf 做二分求解。

    不依赖 scipy,也不手抄近似公式系数(降低出错面)。区间 [-40, 40],
    300 次迭代后精度远超双精度需要。
    """
    if not 0.0 < p < 1.0:
        raise ValueError(f"ppf 要求 0<p<1,得到 p={p}")
    lo, hi = -40.0, 40.0
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if _norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _moments(returns) -> tuple:
    """返回 (T, SR, 偏度 γ₃, 非超额峰度 γ₄)。SR 为每期单位。"""
    r = np.asarray(returns, dtype=float).ravel()
    T = r.size
    if T < 4:
        raise ValueError(f"至少需要 4 期收益,得到 T={T}")
    mu, sigma = r.mean(), r.std(ddof=1)
    if sigma <= 0:
        raise ValueError("收益方差必须为正")
    sr = mu / sigma
    z = (r - mu) / sigma
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))  # 非超额峰度,正态 ≈ 3
    return T, sr, skew, kurt


def psr(returns, sr_star: float = 0.0) -> float:
    """概率夏普比率: 真实 SR > sr_star 的概率。"""
    T, sr, skew, kurt = _moments(returns)
    denom = math.sqrt(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr)
    if denom <= 0:
        raise ValueError("PSR 分母非正,检查收益分布")
    return _norm_cdf((sr - sr_star) * math.sqrt(T - 1) / denom)


def expected_max_sharpe(n_trials: float, var_sharpe_across_trials: float) -> float:
    """N 次零真值独立试验的最高 SR 期望(闭式近似)。N=1 或 V=0 时为 0。"""
    if n_trials < 1:
        raise ValueError(f"n_trials 必须 ≥1,得到 {n_trials}")
    if var_sharpe_across_trials < 0:
        raise ValueError("试验 SR 方差必须非负")
    if n_trials == 1 or var_sharpe_across_trials == 0:
        return 0.0
    g = EULER_GAMMA
    term = ((1.0 - g) * _norm_ppf(1.0 - 1.0 / n_trials)
            + g * _norm_ppf(1.0 - 1.0 / (n_trials * math.e)))
    return math.sqrt(var_sharpe_across_trials) * term


def dsr(returns, trial_sharpe_ratios=None, n_trials=None,
        var_sharpe_across_trials=None) -> float:
    """虚值夏普比率 = PSR(SR₀)。两种等价输入:
      - trial_sharpe_ratios: 全部试验的每期 SR 列表(推荐,自动算 N 与 V)
      - n_trials + var_sharpe_across_trials: 只知道数量与离散度时
    """
    if trial_sharpe_ratios is not None:
        s = np.asarray(trial_sharpe_ratios, dtype=float).ravel()
        if s.size < 1:
            raise ValueError("trial_sharpe_ratios 不能为空")
        n_trials, var_sharpe_across_trials = s.size, float(s.var(ddof=1)) if s.size > 1 else 0.0
    if n_trials is None or var_sharpe_across_trials is None:
        raise ValueError("需提供 trial_sharpe_ratios,或 n_trials + var_sharpe_across_trials")
    return psr(returns, expected_max_sharpe(n_trials, var_sharpe_across_trials))


def dsr_band(value: float) -> str:
    """预注册判读。"""
    if value >= THRESH_PASS:
        return "通过(≥0.95)"
    if value >= THRESH_WEAK:
        return "弱通过(0.90–0.95)"
    return "不过(<0.90)"


def run_on_file(path) -> dict:
    """对 final_combination.json 的 A/B/C/D 家族跑 DSR:
    每个家族的 IS 赢家作为被检验收益,四个家族的 SR 作为试验集。
    """
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    strats = d["strategies"]
    names = sorted(strats.keys())
    series = {k: np.asarray(strats[k]["period_rets"], dtype=float) for k in names}
    T = min(len(v) for v in series.values())
    series = {k: v[-T:] for k, v in series.items()}
    trial_srs = [float(v.mean() / v.std(ddof=1)) if v.std(ddof=1) > 1e-12 else 0.0
                 for v in series.values()]
    out = {"T": T, "trial_sharpe_ratios": dict(zip(names, [round(x, 5) for x in trial_srs])),
           "n_trials": len(names), "note": "DSR 对'被选中的赢家'做检验;N=家族数,试验数若被低估则 DSR 偏高",
           "method": "Bailey & López de Prado 2014; 零依赖实现,与 skfolio/oos-lab 对拍", "strategies": {}}
    for k in names:
        v = dsr(series[k], trial_sharpe_ratios=trial_srs)
        out["strategies"][k] = {"dsr": round(v, 4), "band": dsr_band(v)}
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    rep = run_on_file(sys.argv[1])
    out = Path(sys.argv[1]).parent / "dsr_report.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"saved {out}")
