# -*- coding: utf-8 -*-
"""dsr.py — 虚值夏普比率 DSR(Bailey & López de Prado 2014 · 纯标准库,零第三方依赖)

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
  偏度/峰度用有偏矩估计(直接取样本矩 mean(z**k),不做小样本校正)。
  oos-lab/skfolio 用无偏校正,T 越小差异越大(T=100 时 DSR 相差 ~1e-5,
  T≥1000 时 <1e-6)。两种都符合论文定义;本模块选有偏是为了让结果只由样本矩
  直接决定、可手算复核。(注: 与论文作者原始代码是否一致,本仓库未核验。)
  n_trials 允许非整数(有效试验数),与 skfolio 口径相同。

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
from statistics import NormalDist, fmean, stdev, variance

THRESH_PASS = 0.95
THRESH_WEAK = 0.90
EULER_GAMMA = 0.5772156649015329
_ND = NormalDist()


def _norm_cdf(x: float) -> float:
    """标准正态 CDF(标准库 NormalDist)。"""
    return _ND.cdf(x)


def _norm_ppf(p: float) -> float:
    """标准正态分位数 Z⁻¹(标准库 NormalDist,不做手写近似)。

    做法沿用姊妹项目 csqaq-monitor `quant_pro.deflated_sharpe`(v1.5)。
    """
    if not 0.0 < p < 1.0:
        raise ValueError(f"ppf 要求 0<p<1,得到 p={p}")
    return _ND.inv_cdf(p)


def _as_float_list(x) -> list:
    """列表/元组/numpy 数组都能吃,但不依赖 numpy(纯标准库)。"""
    if hasattr(x, "ravel"):
        x = x.ravel().tolist()
    return [float(v) for v in x]


def _moments(returns) -> tuple:
    """返回 (T, SR, 偏度 γ₃, 非超额峰度 γ₄)。SR 为每期单位,σ 为样本标准差(ddof=1)。"""
    r = _as_float_list(returns)
    T = len(r)
    if T < 4:
        raise ValueError(f"至少需要 4 期收益,得到 T={T}")
    mu, sigma = fmean(r), stdev(r)
    if sigma <= 0:
        raise ValueError("收益方差必须为正")
    sr = mu / sigma
    z = [(v - mu) / sigma for v in r]
    skew = fmean(zi ** 3 for zi in z)
    kurt = fmean(zi ** 4 for zi in z)  # 非超额峰度,正态 ≈ 3
    return T, sr, skew, kurt


def psr(returns, sr_star: float = 0.0) -> float:
    """概率夏普比率: 真实 SR > sr_star 的概率。"""
    T, sr, skew, kurt = _moments(returns)
    inner = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    if inner <= 0:
        # 可达(2026-12-14 实测): 强负 SR + 近两点分布(峰度<1)时被开方数为负,
        # 例如 T=5 全负序列 SR≈-3.9、γ₃≈-0.32、γ₄≈0.9 → 值≈-0.43。此时 PSR 无定义。
        # 注意必须先判 inner 再 sqrt,否则抛的是 math domain error 而非本提示。
        raise ValueError("PSR 分母非正(强负 SR + 低峰度),PSR 无定义")
    denom = math.sqrt(inner)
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
    """虚值夏普比率 = PSR(SR₀)。两种输入,只能给一种:
      - trial_sharpe_ratios: 全部试验的每期 SR 列表(自动算 N 与 V)
      - n_trials + var_sharpe_across_trials: 只知道数量与离散度时
    两套同时给会报错,不静默取其一。"""
    if trial_sharpe_ratios is not None:
        if n_trials is not None or var_sharpe_across_trials is not None:
            raise ValueError("trial_sharpe_ratios 与 n_trials/var 二选一,不要同时给")
        s = _as_float_list(trial_sharpe_ratios)
        if len(s) < 1:
            raise ValueError("trial_sharpe_ratios 不能为空")
        n_trials = len(s)
        var_sharpe_across_trials = variance(s) if len(s) > 1 else 0.0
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


def run_on_file(path, n_trials=None, var_sharpe_across_trials=None) -> dict:
    """对 final_combination.json 的 A/B/C/D 家族跑 DSR。

    口径(必须读):
    - 只有 SR 最高的那个家族得到的是论文意义上的 DSR(它才是"被选中的赢家");
      其余家族的数字仅作参照,字段 strict_dsr=False。
    - 默认 N=家族数、V=家族间 SR 方差,几乎必然低估真实试验数 → DSR 偏高。
      知道真实试验数时用 n_trials / var_sharpe_across_trials 显式传入。
    - 单个家族不可计算(零方差、PSR 分母非正)时记 null,不影响其余家族。
    """
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    strats = d["strategies"]
    names = sorted(strats.keys())
    series = {k: _as_float_list(strats[k]["period_rets"]) for k in names}
    T = min(len(v) for v in series.values())
    series = {k: v[-T:] for k, v in series.items()}
    trial_srs = []
    for k in names:
        v = series[k]
        sd = stdev(v) if len(v) > 1 else 0.0
        trial_srs.append(fmean(v) / sd if sd > 1e-12 else 0.0)
    best = names[max(range(len(trial_srs)), key=lambda i: trial_srs[i])]  # 并列取首个,同 np.argmax
    if n_trials is None or var_sharpe_across_trials is None:
        n_trials, var_sharpe_across_trials = len(names), (variance(trial_srs) if len(names) > 1 else 0.0)
    out = {"T": T, "trial_sharpe_ratios": dict(zip(names, [round(x, 5) for x in trial_srs])),
           "n_trials": n_trials, "var_sharpe_across_trials": var_sharpe_across_trials,
           "selected_winner": best,
           "note": "strict_dsr=True 的那个家族才是论文意义上的 DSR;其余仅参照。"
                   "N/V 若低估则 DSR 偏高;家族间 SR 相关且带选择偏差,不满足 iid 零真值假设。",
           "method": "Bailey & López de Prado 2014; 零依赖实现,与 skfolio/oos-lab/csqaq 对拍",
           "strategies": {}}
    for k, r in zip(names, series.values()):
        try:
            v = dsr(r, n_trials=n_trials, var_sharpe_across_trials=var_sharpe_across_trials)
            out["strategies"][k] = {"dsr": round(v, 4), "band": dsr_band(v),
                                    "strict_dsr": k == best}
        except ValueError as exc:
            out["strategies"][k] = {"dsr": None, "band": f"不可计算: {exc}", "strict_dsr": k == best}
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
