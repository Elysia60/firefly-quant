# -*- coding: utf-8 -*-
"""multiple.py — 多重检验校正: Benjamini-Hochberg FDR 与 Bonferroni(纯标准库)。

出处: Benjamini, Y. & Hochberg, Y. (1995). Controlling the False Discovery Rate:
A Practical and Powerful Approach to Multiple Testing. JRSS-B 57(1), 289-300.

为什么要有这个模块: 注册表里一次 SOP 跑多个因子/多个变体,每个都做一次显著性检验,
不校正就看「最好的那个 p 值」,和在 N 次回测里挑最高夏普是同一种自欺。
DSR 校的是「挑最高 SR」,BH 校的是「挑最小 p」,两把尺子配套。

与姊妹项目 csqaq-monitor `audit_v2.benjamini_hochberg` 的关系(对拍见 scripts/verify/):
  - 决策(哪些结论存活)**完全一致**——都是 step-up 找最大 k 使 p(k) ≤ k/n·q;
  - 本模块的校正后 q 值做了**单调修正**(从最大的 p 往前取累积最小),csqaq 的没有,
    所以 csqaq 的 q 值可能非单调、且 ≥ 本模块;对拍脚本会把这个差值打出来。

红线: 零依赖;纯函数;不做任何检验本身,只校正 p 值。
"""


def benjamini_hochberg(p_values, q: float = 0.05):
    """Benjamini-Hochberg step-up FDR 校正。

    参数:
      p_values: [(标签, p 值)] 可迭代;标签任意可哈希,p ∈ [0,1]
      q:         FDR 控制水平
    返回 (survivors, rejected, detail):
      survivors: [(标签, p, q_adj)] 校正后仍显著(按 p 升序)
      rejected:  [标签] 被拒绝的结论(按 p 升序)
      detail:    [(标签, p, 阈值 k/n·q, q_adj)] 全部排序过程
    q_adj 满足单调: p 越大 q_adj 越大(同 p 相等),且 q_adj ≤ 1。
    """
    items = list(p_values)
    if not 0.0 < q < 1.0:
        raise ValueError(f"q 必须在 (0,1),得到 {q}")
    labels = [lab for lab, _ in items]
    if len(set(labels)) != len(labels):
        raise ValueError("标签重复")
    ps = [float(p) for _, p in items]
    for p in ps:
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"p 值必须在 [0,1],得到 {p}")
    n = len(ps)
    if n == 0:
        return [], [], []
    order = sorted(range(n), key=lambda i: (ps[i], i))
    thresholds = [(k + 1) / n * q for k in range(n)]
    # step-up: 从最大的 p 往前找第一个满足 p(k) ≤ k/n·q 的位置
    max_k = -1
    for k in range(n - 1, -1, -1):
        if ps[order[k]] <= thresholds[k]:
            max_k = k
            break
    # 单调修正的 q 值: q_adj(k) = min_{j≥k} p(j)·n/(j+1),再截到 1
    raw = [ps[order[k]] * n / (k + 1) for k in range(n)]
    q_adj = [0.0] * n
    running = 1.0
    for k in range(n - 1, -1, -1):
        running = min(running, raw[k])
        q_adj[k] = running
    survivors, rejected, detail = [], [], []
    for k, idx in enumerate(order):
        entry = (labels[idx], ps[idx], thresholds[k], q_adj[k])
        detail.append(entry)
        if k <= max_k:
            survivors.append((labels[idx], ps[idx], q_adj[k]))
        else:
            rejected.append(labels[idx])
    return survivors, rejected, detail


def bh_adjust(p_values) -> list:
    """只返回校正后 q 值,保持输入顺序(与 benjamini_hochberg 的 q_adj 同口径)。"""
    items = list(enumerate(p_values))
    _, _, detail = benjamini_hochberg([(i, p) for i, p in items])
    out = [0.0] * len(items)
    for lab, _, _, qa in detail:
        out[lab] = qa
    return out


def bonferroni(p_values, alpha: float = 0.05):
    """Bonferroni: 每个检验用 α/n。返回 (survivors, rejected)。
    比 BH 保守: 控制的是 FWER(任何一次假阳性)而不是 FDR。"""
    items = list(p_values)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha 必须在 (0,1),得到 {alpha}")
    n = len(items)
    if n == 0:
        return [], []
    ps = [float(p) for _, p in items]
    for p in ps:
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"p 值必须在 [0,1],得到 {p}")
    per = alpha / n
    survivors = [(lab, p, min(p * n, 1.0)) for lab, p in items if p <= per]
    rejected = [lab for lab, p in items if p > per]
    return survivors, rejected


def dsr_to_p(dsr_value: float) -> float:
    """把 DSR 翻成单侧 p 值: p = 1 − DSR(H0: 扣除选择偏差后 SR ≤ 0)。
    用于把 DSR 结论和其它 p 值放进同一个 BH 族。DSR 不可计算(None/NaN)时返回 1.0(最保守)。"""
    if dsr_value is None or dsr_value != dsr_value:
        return 1.0
    return 1.0 - float(dsr_value)
