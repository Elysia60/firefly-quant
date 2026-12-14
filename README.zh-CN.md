# 🔥 萤火 Firefly(firefly-quant)

> Maintainer / 作者：**Elysia60**（[@Elysia60](https://github.com/Elysia60)）

> 在线作品页：**[https://elysia60.github.io/](https://elysia60.github.io/)** ｜ [English](README.md)

> **A-share quant research system that grades its own conclusions.**
> 一套会给自己判卷的 A 股量化研究系统:2902 个信号日 / 结论注册表(含反方陈述+负面入册) / 跨市场共振 / 全链路 126 秒。

| | |
|---|---|
| License | CC BY-NC-SA 4.0(可用·须署名·禁商用·相同方式共享) |
| 出处 | [github.com/Elysia60/firefly-quant](https://github.com/Elysia60/firefly-quant)(唯一官方源,防伪见 [PROVENANCE.md](PROVENANCE.md)) |
| 测试 | **377 单测全绿**(装 `research` 可选组;零联网、无需数据湖)。只装 pytest 的干净环境实测:302 通过 / 53 跳过 / 0 失败,见下文「依赖,说准」 |
| 全链路 | **126.6 秒**(doctor→signal→judge→candidates→brief,实弹计时,需本地数据湖) |
| 数据 | CNEquity TDX 湖 **含退市档案**: **11,709,009 行 / 5838 符号 / 2930 日**(2026-11-23,幸存者偏差闭合)+ akshare(EM 解耦) |
| 定位 | **风险监控与研究基座,不是盈利策略引擎**。无实盘。不构成投资建议。 |

## 这不是什么

萤火不承诺赚钱。12 年走前模拟里它**没有跑赢买入持有**(年化 −1.1% vs +4.3%),这一点和正面结论一起写在下面,因为注册表纪律对项目本身同样适用。

## 为什么不同：结论注册表

大多数回测只报告成功的策略。萤火**把失败的和成功的放在一起公开**——每条结论带编号、反方陈述、推翻观测和试验计数。

```text
已证明(正)     ███████    7   如 [S1] avoid_watch 携带真实相对弱势信息(p=0.001,三重复现)
已证明(负)     ████       4   如 [S2] 日频开关不优于买入持有(鞭打成本支配)
候选(边缘)     ███        3   如 [S3] 月末效应(Bonferroni 后 0.058)
方向性发现     ██         2   如 [S8] avoid = 崩溃检测器(2015 崩盘段 5/5 提前标记)
描述性         █          1   [S16] regime 门控 = 保险
```

计数取自下方注册表(13 条,2026-12-14)。完整注册表见 [METHODS.md](METHODS.md) §3d——**每条含反方陈述+推翻观测+试验计数**。

**查证(2026-12-14)**:GitHub `backtest-overfitting` 主题下约 25 个仓库中,有多个提供 DSR / PBO / 假设账本;我们**没有找到**同时具备以下三点的项目:(a) 保留负面结论的公开注册表;(b) A 股特有约束进入数据与撮合层(T+1、涨跌停、退市档案);(c) 对到期信号的自动重新判卷。如果你知道有,请开 issue,我们在这里引用。

### 判卷升级(2026-11-23):从手工记账到概率

- **CSCV-PBO**(`astock_monitor/cscv_pbo.py`,需 numpy,属 `research` 可选组):[S15]-[S17] 策略家族 **PBO=0.503**≈纯噪声基线
  ——"家族内挑最好看的"与随机无异,家族级负面结论获 12870 次精确枚举的概率确认([S22])
- **SOP 第⑨步**:判卷升级进单因子八步 SOP;预注册阈值 ≤0.2 稳健 / 0.2-0.5 保守读 / >0.5 负面结论可信度上升
- **最小 Gaussian HMM**(`astock_monitor/hmm_regime.py`,需 numpy,属 `research` 可选组):[S21] 许可路径工具就绪
  (缩放前向-后向+Baum-Welch EM+Viterbi,两态恢复 99%),试验窗口待全量湖定型

## 12 年走前模拟(2014-2026)

| | 萤火跟单 | 沪深300 买入持有 |
|---|---|---|
| 年化收益 | -1.1% | +4.3% |
| **最大回撤** | **-28.8%** | **-71.6%** |

系统没有跑赢买入持有。但回撤差了 **42.8 个百分点**——每一次 avoid_watch 都提前发出了信号。这不是"帮你暴富"的系统,是"帮你活下来"的系统。

## 试验怎么计数,DSR 怎么核对

研究日志里每一次假设检验、每一个策略变体,都会计入对应结论的试验计数(注册表里的"DSR 计数")。这个计数送入 `astock_monitor/dsr.py`——一个纯标准库(不用 numpy)的 PSR / DSR 实现(Bailey & López de Prado 2014)。

**四方对拍(2026-12-14)**:同一组输入分别用本模块、skfolio 1.17、oos-lab 0.4.0、以及维护者姊妹项目 csqaq-monitor 里独立写的实现计算;五个案例(DSR 落在 0.07–0.95)对 skfolio/oos-lab 的最大绝对差 **2.4e-5**(残差来自偏度/峰度的有偏/无偏估计方式,本模块用有偏样本矩;与论文作者的参考代码是否一致,未核验),对 csqaq 最差 3.5e-14。复现:`python scripts/verify/verify_dsr_crosscheck.py`(两个参考库是可选的,不是运行时依赖)。

**注册表整体的多重检验**:`astock_monitor/multiple.py`(同样纯标准库)把每条结论的 DSR 换成 p 值(`1 − DSR`),再做 Benjamini–Hochberg(1995)step-up 的 FDR 控制,校正后 q 值带单调(step-up)修正;另附 Bonferroni 作为保守下界。**对拍(2026-12-14)**:与姊妹项目的独立 BH 实现比 5,000 组随机 p 值,保留/剔除决策 **5,000 组全部一致**;校正 q 值在 94.0% 的案例里不同(最大差 0.687),原因是对方实现省略了单调修正。复现:`python scripts/verify/verify_fdr_crosscheck.py`(仅在姊妹仓库存在于本机时运行)。**尚未接入决策简报与 CLI**,目前只是带测试的库模块;注册表里的 Bonferroni 数字仍是手工算的。

**仍是缺口**:每条注册结论的试验数目前是手工记录的。如果试验数被低估,DSR 就会偏高。下一步是校准研究(已知零假设下的 size / power)。

## 快速开始

**依赖,说准**(`scripts/check_contract.py` 机器核对,见 [CONSTRAINTS.md](CONSTRAINTS.md)):`pip install` 不拉任何第三方库(`dependencies = []`)。除下面 7 个模块外——CLI、账本、日历、决策简报、DSR——全部纯标准库;这 7 个研究/组合模块(`candidates` `cscv_pbo` `financials` `hmm_regime` `portfolio` `ridge_selector` `rmt_cov`)在模块顶层 import numpy / pandas / scikit-learn,需要 `research` 可选组。测试离线可跑、不需要任何行情数据:

```bash
git clone https://github.com/Elysia60/firefly-quant.git
cd firefly-quant
pip install -e ".[research]"                   # 只装核心: pip install -e .(顺带装 firefly 命令)
python -m pytest tests/ -q                      # 377 测(零联网;装了 research 组全绿)
python scripts/check_contract.py                # README 承诺 vs 实际;退出码 0 = 诚实(见 CONSTRAINTS.md)
python -m astock_monitor.cli doctor             # 11 项自检(含 bars 新鲜度)
```

只装 pytest 的干净环境(2026-12-14 新建 venv 实测;收集到 355 个,另 22 个所在模块被 `importorskip` 整文件跳过、不计入收集):**302 通过 / 53 跳过 / 0 失败 / 0 错误**。每一个跳过都是依赖门控(`@unittest.skipUnless(have(...))` 或 `pytest.importorskip`),报告为 skipped 而非 passed;装上 `research` 可选组后 377 个全部运行。两种环境下测试都不碰网络。

跑完整日更链路需要本地数据湖,**仓库不含**(体积与再分发原因)。`python -m astock_monitor.cli backfill` 从 CNEquity TDX 源构建;本地路径在 `configs/cnequity.toml`(已 gitignore)。

```bash
python -m astock_monitor.cli decision-brief   # 每日决策简报
python scripts/proof_run.py                   # 全链路证明(126s)
python scripts/paper_sim.py                   # 12 年走前模拟
python scripts/registry_html.py               # 结论注册表 HTML
```

## 决策链

```
collect-daily → signal(v3 防泄漏:只用截至昨日) → regime(三票二) → forecast-judge(到期判卷)
    → candidates(LGBM 5种子) → position(三选最小) → circuit-breaker(只降不升)
    → decision-brief(每日简报) → morning_screen(跨市场共振)
```

A 股 specifics 在代码里处理:交易日历与第二信源对拍(2952 天零分歧)、涨跌停校验层(Decimal 四舍五入到分,15 个测试)、含退市股的数据湖(闭合幸存者偏差)。

## 注册结论一览

| 编号 | 结论 | 状态 |
|---|---|---|
| [S1] | avoid_watch 携带真实相对弱势信息(p=0.001,三重复现,限 neutral/bear 庭) | 已证明 |
| [S2] | 日频开关不优于买入持有(鞭打成本支配) | 已证明(负面) |
| [S3] | 月末效应候选(Bonferroni 后 0.058) | 候选(边缘) |
| [S4] | meta-labeling V0 无判别力 | 已证明(负面) |
| [S7] | LightGBM 13 因子组合 IC +0.056(NW t=2.12 过线) | 候选(边缘) |
| [S8] | avoid = 崩溃检测器(2015 崩盘段 5/5 提前标记) | 方向性发现 |
| [S9] | ERP 分位决定 avoid 可靠性(ERP<50% 时信) | 已证明(交互) |
| [S12] | avoid 前导 regime 转 bear 23~30 天(5/5) | 方向性发现 |
| [S13] | 两融 30 日斜率是市场方向前导 | 已证明(描述性) |
| [S15] | TopK 全调仓不可收割(带内保留=守恒) | 已证明(负面,终审) |
| [S16] | regime 门控=保险(B≥A,保险读法) | 描述性 |
| [S17] | 波动叠加在 20 日粒度无效 | 已证明(负面) |
| [S18] | 两融斜率加速度(非重叠 t=2.398 过线) | 候选注册 |

完整注册表见 [METHODS.md](METHODS.md) §3d——**每条含反方陈述+推翻观测+DSR 计数**。

## 同赛道对标(2026-12-14 查证)

| | 萤火 | Tokio-ai | oos-lab | cpz-quant | quant-research-os |
|---|---|---|---|---|---|
| 保留负面结论的公开注册表 | ✅ | — | — | — | ✅(假设只追加) |
| DSR / PSR | ✅(已三方对拍) | ✅ | ✅ | ✅ | ✅ |
| PBO / CSCV | ✅ | ✅ | ✅ | ✅ | ✅ |
| A 股约束(T+1/涨跌停/退市档案) | ✅ | ❌ | ❌ | ❌ | ❌ |
| 每日简报 + 到期自动判卷 | ✅ | — | — | — | — |
| 运行时依赖 | 零(核心);numpy·pandas·scikit-learn 为 `research` 可选组 | — | numpy, scipy | 较多 | — |

来源:各仓库 README,2026-12-14 阅读。"—"表示未核实或对方未声明,不代表"没有"。

## 谁做的,怎么做出来的

萤火由一位**不会写代码的市场营销专业毕业生**维护,AI 编程助手按书面纪律实现:修 bug 必带测试、数字只在 `METHODS.md` 定义一次、没有可复现检查的说法不写进文档。完整项目记录见 [PROJECT_BOOK.md](PROJECT_BOOK.md);官方来源见 [PROVENANCE.md](PROVENANCE.md)。与 csqaq-monitor、晨屏、看门狗等本机系统的关系见 [docs/ECOSYSTEM.zh.md](docs/ECOSYSTEM.zh.md)。

## License

CC BY-NC-SA 4.0:署名·非商用·相同方式共享。见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
