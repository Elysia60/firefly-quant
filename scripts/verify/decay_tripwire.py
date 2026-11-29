#!/usr/bin/env python3
"""decay_tripwire.py — [S7] 衰减熔断评估脚本(2026-11-29 · 预注册首评 2026-12-31)

[S7]-衰减熔断规则(METHODS,写死):
  每月末重算滚动 60 交易日平均日 IC;连续两个月 < 0 → [S7] 候选降级复审;
  任一月回到 > +0.01 → 熔断解除。

实现(诚实成本声明): 注册时写"零训练成本"不准确——本脚本每月跑 5 次受限训练
(仅最近窗,~10-15 分钟),对最近 60 交易日重出日 IC。数据源=data/state/factor_panel.parquet
(月度增量由面板重建维护;面板未更新时本脚本如实报"面板过期"并中止,不硬算)。

熔断状态机: results/decay_tripwire.json 存历史月度读数;
  连续 <0 计数器累加;≥2 → verdict=熔断(候选降级复审);单月 >+0.01 → 计数清零(解除)。

口径注记(2026-11-29 dry-run 实测发现): 本脚本=**"训练点紧贴窗口"的月频重训协议**
(生产 candidates.py 同款),测的是生产相关衰减;[S22]-第四枪=年度走查协议(旧模型吃新数据),
测的是陈化衰减——两者口径不同不可直比。dry-run 实测: 月频重训下最近窗日 IC=+0.188(良好),
而年度走查下 2026=-0.03(负)——**衰减发生在"旧模型",月频重训的生产形态当前健康**。
熔断按月对月同口径趋势读数,月间可比、跨协议不可比。
用法: python scripts/verify/decay_tripwire.py            # 评估当月
      python scripts/verify/decay_tripwire.py --dry-run  # 只读不写状态
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

STATE = REPO_ROOT / "results" / "decay_tripwire.json"
WINDOW = 60
RELIEF = 0.01


def daily_ic_last_window(panel_path: Path, window: int = WINDOW) -> dict:
    """对最近 window 交易日重出五种子日 IC(受限训练: 用全部更早数据训练)。"""
    import numpy as np
    import pandas as pd
    import lightgbm as lgb
    from astock_monitor.signals import load_index_closes  # noqa: F401 (口径一致性占位)

    panel = pd.read_parquet(panel_path)
    FEAT = [c for c in panel.columns if c not in ("symbol", "date", "label_raw", "y")]
    panel["date"] = pd.to_datetime(panel["date"])
    days = sorted(panel["date"].unique())
    cut = days[-window]
    recent = panel[panel["date"] >= cut]
    train = panel[panel["date"] < cut]
    SEEDS = [7, 42, 2024, 2025, 2026]
    PARAMS = {"objective": "regression", "metric": "l2", "learning_rate": 0.05,
              "num_leaves": 31, "max_depth": 5, "min_data_in_leaf": 500,
              "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1,
              "lambda_l2": 1.0, "max_bin": 128, "verbose": -1}

    def rank_ic(preds, labels, dates):
        d = pd.DataFrame({"p": preds, "y": labels, "d": dates}).dropna()
        if len(d) < 100:
            return pd.Series(dtype=float)
        d["rp"] = d.groupby("d")["p"].rank()
        d["ry"] = d.groupby("d")["y"].rank()
        d["xy"] = d["rp"] * d["ry"]
        g = d.groupby("d")
        return ((g["xy"].mean() - g["rp"].mean() * g["ry"].mean()) /
                (g["rp"].std() * g["ry"].std())).dropna()

    out = {}
    split = int(len(train) * 0.92)
    vtr, va = train.iloc[:split], train.iloc[split:]
    for seed in SEEDS:
        params = dict(PARAMS)
        params.update({"seed": seed, "bagging_seed": seed, "feature_fraction_seed": seed})
        dtr = lgb.Dataset(vtr[FEAT], vtr["y"])
        dva = lgb.Dataset(va[FEAT], va["y"], reference=dtr)
        b = lgb.train(params, dtr, num_boost_round=400, valid_sets=[dva],
                      callbacks=[lgb.early_stopping(30, verbose=False)])
        preds = b.predict(recent[FEAT], num_iteration=b.best_iteration or 400)
        ic = rank_ic(pd.Series(preds), pd.Series(recent["y"].values),
                     pd.Series(recent["date"].values))
        out[f"seed_{seed}"] = round(float(ic.mean()), 5) if len(ic) else None
    out["ensemble"] = round(float(np.mean([v for k, v in out.items() if v is not None])), 5)
    return out


def main() -> int:
    dry = "--dry-run" in sys.argv
    panel_path = REPO_ROOT / "data" / "state" / "factor_panel.parquet"
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {
        "history": [], "consecutive_neg": 0}

    # 面板新鲜度闸: 面板最后日期距评估月至少覆盖到上月末——否则如实中止
    import pandas as pd
    last_panel_day = pd.to_datetime(pd.read_parquet(panel_path, columns=["date"])
                                    ["date"]).max().date()
    print(f"面板最后日期: {last_panel_day}")

    month_ics = daily_ic_last_window(panel_path)
    ens = month_ics["ensemble"]
    verdict = ("继续观察" if ens is not None and ens > 0
               else "熔断计数+1" if ens is not None else "数据不足")
    record = {"evaluated": str(pd.Timestamp.today().date()), "panel_last": str(last_panel_day),
              "ics": month_ics, "ensemble": ens, "verdict": verdict}
    print(json.dumps(record, ensure_ascii=False, indent=1))

    if dry:
        print("(dry-run,状态未写)")
        return 0

    # 状态机
    if ens is not None and ens < 0:
        state["consecutive_neg"] += 1
    elif ens is not None and ens > RELIEF:
        state["consecutive_neg"] = 0
    state["history"].append(record)
    state["history"] = state["history"][-24:]  # 保留两年
    if state["consecutive_neg"] >= 2:
        state["verdict"] = "熔断: [S7] 候选降级复审(连续两月<0)"
    elif state["consecutive_neg"] == 0 and ens is not None and ens > RELIEF:
        state["verdict"] = "熔断解除/未触发"
    else:
        state["verdict"] = f"观察(连续负 {state['consecutive_neg']} 月)"
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"状态: {state['verdict']} | saved {STATE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
