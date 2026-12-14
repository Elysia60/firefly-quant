# CONSTRAINTS — 萤火仓库的硬合同

> 本文件是给人读的合同正文;`scripts/check_contract.py` 是机器执行版。
> **改合同 = 同时改这两处**,然后跑 `python scripts/check_contract.py` 确认退出码 0。

## 为什么要这份文件

本仓库的卖点是「给自己的结论打分」。如果 README 写「300 测全绿」而实际是 307,
或者测试里偷偷多了一个 `skip`,那「打分」本身就成了自欺。
口头约定守不住这类漂移,所以逐条机械化:任何一条 FAIL,脚本退出码 1,可直接挂 pre-commit / CI。

**首日战绩(2026-12-14,都是它抓出来的,不是人看出来的):**
- README 三处写「300 测」,实际 307(C4)。
- README 说「零依赖、仅装 pytest 的干净环境全绿」;实测只装 pytest 的环境里 **8 个模块导入不了**
  (其中 dsr.py 当天改成纯标准库,现剩 7 个),358 测里 292 通过 / 26 失败 / 14 跳过 / 4 个测试文件无法收集
  (C1b 的由来;静态分析还多抓出一个运行报错没露出的 scikit-learn)。
- 首版 C3 只认 pytest 风格的跳过标记,仓库用的是 unittest 风格,14 个条件跳过全漏检(C3 拆分的由来)。

## 合同条目

| ID | 合同 | 级别 | 怎么验 | 为什么 |
|---|---|---|---|---|
| C1a | `pyproject.toml` 里 `dependencies = []` | FAIL | 解析 pyproject | `pip install` 不拉任何第三方库 |
| C1b | `astock_monitor/` 任何模块**顶层** import 的第三方库,必须在 `[project.optional-dependencies]` 里声明 | FAIL | `ast` 静态分析源码,**不看运行环境** | 「零依赖」要精确:核心纯标准库,研究模块用可选组;装满库的开发机上藏不住 |
| C2a | `astock_monitor/`、`scripts/`、`tests/` 全部 `.py` 可编译 | FAIL | `py_compile` | 低级语法错误不该进仓库 |
| C2b | `astock_monitor/` 全部模块在**当前环境**可导入 | FAIL | 子进程逐模块 import | 隔离导入副作用;注意它只证明当前环境,零依赖由 C1b 保证 |
| C3a | 测试里没有**无条件**跳过(`@unittest.skip`、`pytest.mark.skip`、`pytest.skip()`、`xfail`) | FAIL | 正则扫 `tests/` | 它们让失败从报告里消失 |
| C3b | **条件**跳过(`skipUnless` / `skipIf` / `skipTest(` / `importorskip`)数量 ≤ 基线 | FAIL | 棘轮,基线见下 | 按可选依赖或本地文件门控、报告里可见(是 skipped 不是 passed),允许存在但不许蔓延 |
| C4 | 两份 README 写的测试数 == `pytest --collect-only` 实数 | FAIL | 只取**命令行**(`python -m pytest …` / `pytest tests…`)和「测试 / Tests」表头行里的数字 | 已发生过 300→307 漂移;说明段落里的「those 25 tests」是子集计数,不能比,首版按「含 pytest 字样」取行曾误报 |
| C5 | `noqa` 抑制指令行数 ≤ 基线 | FAIL | 数 `.py` 中含 `# noqa` 的行(不是含子串 noqa 的行) | 棘轮:只降不升;降了同步下调基线 |
| C6 | `LICENSE` 必须存在;`CHANGELOG.md` / `CITATION.cff` / `CONTRIBUTING.md` 应存在 | LICENSE=FAIL,其余=WARN | 文件存在性 | 发布前三件套 |
| C7 | LICENSE 应为 OSI 认可的软件许可证 | WARN(待仓库所有者决策) | 关键词 `NonCommercial` | 现为 CC BY-NC-SA 4.0,GitHub 识别为 Other |

## 基线(机器读取,勿删勿改名;只能下调,上调需要在提交信息里说明理由)

```
noqa_baseline: 143
skip_baseline: 22
```

`skip_baseline: 22` 的构成(2026-12-14):原有 8 处(`test_alpha_lite` 6 个 `skipUnless`、`test_capability_router` 2 个 `skipTest`)
+ 同日给 9 个依赖 pandas/numpy/requests 的测试类加类级 `skipUnless(have(...))`(`test_collect` 6、`test_doctor` 2、`test_riskfactors` 1)
+ 4 个顶层 import 研究模块的测试文件加 `pytest.importorskip`(`test_cscv_pbo` `test_hmm_regime` `test_financials` `test_portfolio`)。
目的:只装 pytest 的干净环境 **0 失败 0 错误**(281 通过 / 53 跳过),跳过可见、不计入通过数。
探测函数统一在 `tests/optional_deps.py::have`。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部 PASS(允许 WARN) |
| 1 | 任一 FAIL |
| 2 | 环境或配置错误(pytest 跑不起来、基线缺失、仓库路径不对) |

## 怎么用

```bash
python scripts/check_contract.py              # 全部检查(含 C4,需 pytest)
python scripts/check_contract.py --no-collect # 跳过 C4,秒级
python scripts/check_contract.py --repo PATH  # 检查别的副本
```

## 待决策(不是合同,是欠账)

- **C7 许可证**:CC BY-NC-SA 4.0 是内容许可证,不适合代码;MIT 或 Apache-2.0 才是常规选择。
  这是仓库所有者的决定,脚本只提醒不替你选。
- **7 个研究模块的 numpy/pandas/scikit-learn 依赖**(`candidates` `cscv_pbo` `financials` `hmm_regime` `portfolio`
  `ridge_selector` `rmt_cov`):以可选组 `research` 声明;依赖它们的测试已于 2026-12-14 全部门控(采用了「门控」方案),
  剩下的「重写成纯标准库」对 HMM/CSCV 不必要,不做。
- **C4 在缺可选依赖的环境里只能 WARN**:被 `importorskip` 的文件不参与收集,干净环境收集数 332 与 README 声明的 359 不可比;装齐 `research` 组后 C4 恢复为 FAIL 级核对。
- ~~挂到 `.git/hooks/pre-commit`(本机)~~ 已做(2026-12-14):`.githooks/pre-commit` + `git config core.hooksPath .githooks`,
  完整检查含 C4(约 23 秒);负向测试通过(把 README 的 377 改成 376 → 钩子 exit 1)。解释器选取见 CONTRIBUTING。
  CI 仍等 workflow scope。
- FDR(`astock_monitor/multiple.py`)已实现并对拍,但**未接入决策简报 / CLI**;注册表里的 Bonferroni 数字仍是手算。
  接入时需决定:按家族(每个注册 ID)还是全表一起校正,以及 q 取多少——这是研究决策,不是工程决策。
