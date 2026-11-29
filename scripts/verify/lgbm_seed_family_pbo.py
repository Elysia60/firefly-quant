#!/usr/bin/env python3
"""[S22] 第四枪: [S7] LGBM 五种子家族 CSCV(2026-11-29 · 预注册协议同 [P5]/[S7])

家族构成(同 [S7] 生产协议——同面板/同特征/同参数/同种子/同年度走查):
  seed_7 / seed_42 / seed_2024 / seed_2025 / seed_2026  五个种子各自的日 OOS Rank IC
  ensemble_mean5                                        五种子平均(生产形态)的日 OOS Rank IC

矩阵: T×6(T=OOS 交易日,截 16 的倍数)。判据列 Sharpe(IC 序列)。判定写死(同前三枪):
  PBO ≤ 0.2  → 种子家族选择有效(种子挑选/集成的 OOS 优势真实)
  0.2-0.5    → 中度,保守读
  >0.5       → 种子家族选择无效 → [S7] 的 5 种子集成="随机挑种子也差不多"的警示

与前三枪的差异声明: 前三枪判据列=T+20 收益;本枪=日 Rank IC([S7] 的生产判卷口径)。
产物: results/lgbm_seed_family_pbo.json
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import lightgbm as lgb  # noqa: E402

from astock_monitor.cscv_pbo import cscv_pbo  # noqa: E402

OUT = REPO_ROOT / "results" / "lgbm_seed_family_pbo.json"
SEEDS = [7, 42, 2024, 2025, 2026]
PARAMS = {"objective": "regression", "metric": "l2", "learning_rate": 0.05,
          "num_leaves": 31, "max_depth": 5, "min_data_in_leaf": 500,
          "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1,
          "lambda_l2": 1.0, "max_bin": 128, "verbose": -1}
HORIZON_NOTE = "协议同 [P5]: 逐年重训(年份从第4年起), 92/8 训验切分, early_stopping=30, 400 rounds"


def daily_rank_ic(preds, labels, dates):
    d = pd.DataFrame({"p": preds, "y": labels, "d": dates}).dropna()
    if len(d) < 100:
        return pd.Series(dtype=float)
    d["rp"] = d.groupby("d")["p"].rank()
    d["ry"] = d.groupby("d")["y"].rank()
    d["xy"] = d["rp"] * d["ry"]
    g2 = d.groupby("d")
    return ((g2["xy"].mean() - g2["rp"].mean() * g2["ry"].mean()) /
            (g2["rp"].std() * g2["ry"].std())).dropna()


def ic_feval(valid):
    vd = valid["date"].values

    def feval(preds, dataset):
        ic = daily_rank_ic(pd.Series(preds), pd.Series(valid["y"].values), pd.Series(vd))
        return "rank_ic", float(ic.mean()) if len(ic) else 0.0, True

    return feval


def main() -> int:
    panel = pd.read_parquet(REPO_ROOT / "data" / "state" / "factor_panel.parquet")
    FEAT = [c for c in panel.columns if c not in ("symbol", "date", "label_raw", "y")]
    print(f"面板: {len(panel)} 行, {len(FEAT)} 特征, {panel['symbol'].nunique()} 只, "
          f"{panel['date'].min()}~{panel['date'].max()}")

    years = [int(y) for y in sorted(panel["date"].dt.year.unique())]
    ic_by_seed = {s: [] for s in SEEDS}
    ic_ens = []
    for test_year in [int(y) for y in years[3:]]:
        train = panel[panel["date"].dt.year < int(test_year)]
        test = panel[panel["date"].dt.year == int(test_year)]
        if len(train) < 100000 or len(test) < 5000:
            continue
        split = int(len(train) * 0.92)
        vtr, va = train.iloc[:split], train.iloc[split:]
        preds_seeds = []
        for seed in SEEDS:
            params = dict(PARAMS)
            params.update({"seed": seed, "bagging_seed": seed, "feature_fraction_seed": seed})
            dtr = lgb.Dataset(vtr[FEAT], vtr["y"])
            dva = lgb.Dataset(va[FEAT], va["y"], reference=dtr)
            b = lgb.train(params, dtr, num_boost_round=400, valid_sets=[dva],
                          feval=ic_feval(va),
                          callbacks=[lgb.early_stopping(30, verbose=False)])
            preds_seeds.append(b.predict(test[FEAT], num_iteration=b.best_iteration or 400))
            ic_s = daily_rank_ic(pd.Series(preds_seeds[-1]), pd.Series(test["y"].values),
                                 pd.Series(test["date"].values))
            ic_by_seed[seed].append(ic_s)
            print(f"  {test_year} seed={seed}: 日数={len(ic_s)} meanIC={ic_s.mean():+.4f}")
        pred = np.mean(preds_seeds, axis=0)
        ic_e = daily_rank_ic(pd.Series(pred), pd.Series(test["y"].values),
                             pd.Series(test["date"].values))
        ic_ens.append(ic_e)
        print(f"  {test_year} ensemble: meanIC={ic_e.mean():+.4f}")

    # 拼接成年序列 → 对齐日期(各种子同日期同值域,直接按日期对齐)
    def to_frame(series_list):
        df = pd.concat(series_list)
        df.index = pd.to_datetime(df.index)
        return df.sort_index()

    cols = {"ensemble_mean5": to_frame(ic_ens)}
    for s in SEEDS:
        cols[f"seed_{s}"] = to_frame(ic_by_seed[s])
    M = pd.DataFrame(cols).dropna()
    print(f"\nIC 矩阵: {M.shape[0]} 日 × {M.shape[1]} 列")

    T_use = (M.shape[0] // 16) * 16
    rep = cscv_pbo(M.iloc[-T_use:].values, n_blocks=16)
    rep["columns"] = list(M.columns)
    rep["T"] = int(T_use)
    rep["T_trimmed"] = {"from": int(M.shape[0]), "to": int(T_use)}
    rep["protocol"] = HORIZON_NOTE
    rep["criteria"] = "<=0.2 家族选择有效 / 0.2-0.5 中度 / >0.5 种子选择无效([S7]集成警示)"
    rep["note"] = ("[S22] 第四枪;判据列=日 Rank IC(生产判卷口径),与前 3 枪的 T+20 收益口径不同——"
                   "横向比较需注明口径差异")
    # 各列全期均值 IC(参考)
    rep["mean_ic_by_column"] = {c: round(float(M[c].mean()), 5) for c in M.columns}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("pbo", "band", "n_overfit", "n_combos", "T",
                                          "mean_ic_by_column")}, ensure_ascii=False, indent=1))
    print(f"saved {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
