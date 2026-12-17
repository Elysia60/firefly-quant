# Changelog

本文件记录对使用者可见的变更。格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/),
版本号参照语义化版本。**只写发生过的事,每条能对应到提交。**

## [0.3.0] - 2026-12-18

### Changed — 发布与交付链（制作过程加固）

- 版本统一为 `0.3.0`；在 HEAD 刷新 `PROVENANCE.md`（全部跟踪文件逐字节 SHA256），打新 tag `v0.3.0-firefly`；修复旧 tag `v0.2.0-firefly`(11-14) 落后 90 个提交、旧清单 18 文件不符、`pyproject` 仍 0.1.0 的漂移。
- 11-30→12-17 的 18 份 `results/decision_brief` 纳入版本库；`run_daily.bat` 增加每日 brief 自动 commit（借 csqaq-monitor 的 auto trail 纪律）。
- 验证基线：`pytest -q` 377 passed；`check_contract.py`（含 C4）；`provenance_check.py` 全通过。
- 修复 `provenance_check.py` 用 `git ls-files` 普通输出导致 7 个中文路径（`docs/research/R1–R7`）被 C 风格引号吞掉、未入清单：改用 `git ls-files -z` 后清单覆盖 201 个跟踪文件（除 PROVENANCE 自身）。
- 仍未做：CI workflow 仍在 `ci-local`（token 缺 `workflow` scope）；License / 第二价格源 / FDR 接入仍待决策。

## [Unreleased]

### Added — 2026-12-14

- `astock_monitor/multiple.py`:纯标准库的多重检验校正——Benjamini–Hochberg(1995)step-up FDR
  (校正 q 值带单调修正)、`bh_adjust`、Bonferroni、`dsr_to_p`。18 个单测(已知答案 + 1,000 组随机
  性质测试:与独立参考实现一致、q 单调、存活 ⇔ q_adj ≤ q、BH ⊇ Bonferroni)。
  对拍脚本 `scripts/verify/verify_fdr_crosscheck.py`:与 csqaq-monitor 的独立 BH 实现比 5,000 组,
  决策 0 不一致;q 值 94.0% 不同(最大差 0.687),差异全部来自对方缺单调修正。
  **尚未接入决策简报 / CLI**,只是库模块。全量 359 → 377 测;只装 pytest 的干净环境 302 通过 / 53 跳过 / 0 失败。
- `astock_monitor/dsr.py`:零依赖实现 PSR / 期望最大夏普 / Deflated Sharpe Ratio
  (Bailey & López de Prado 2014),用标准库 `statistics.NormalDist`。
  四方对拍脚本 `scripts/verify/verify_dsr_crosscheck.py`:vs skfolio / oos-lab 最差 2.4e-5
  (有偏矩 vs 无偏矩的系统差),vs 姊妹项目 csqaq-monitor 最差 3.5e-14。
- `CONSTRAINTS.md` + `scripts/check_contract.py`:把 README 的承诺(零依赖、无跳过测试、
  测试数一致、noqa 只降不升、LICENSE 存在)变成机械检查,任一 FAIL 退出码 1。
  首跑即抓到 README「300 测」与实际 307 的漂移。
- `CITATION.cff`、`CONTRIBUTING.md`、本文件;`docs/decisions/0001` ADR(结论登记保留阴性结果)。
- `pyproject.toml`(此前同日加入):包名 `firefly-quant`,版本 0.1.0,`dependencies = []`;
  新增可选组 `research = [numpy, pandas, scikit-learn]`。

### Fixed — 2026-12-14(续:「零依赖」声明与实测不符)

- **README 曾声明「零依赖、仅装 pytest 的干净环境全绿」,实测为假。** 在只装 pytest 的新建 venv 里:
  8 个包模块顶层 import numpy/pandas 导入不了(静态分析还多抓出 `ridge_selector` 的 scikit-learn,
  运行报错没露出);358 测里 292 通过 / 14 跳过 / 26 失败 / 4 个测试文件无法收集。
  处置:`dsr.py` 改为纯标准库(`statistics.fmean/stdev/variance`,对拍结果不变);
  其余 7 个研究模块如实声明为 `research` 可选组;README 两份的「零依赖」表述改为精确版本,
  删掉指向尚不存在的 CI workflow 的徽章。
- 合同检查器自身三处修正(都是被实测抓出来的):C3 首版只认 pytest 风格跳过标记,
  漏掉仓库实际使用的 `@unittest.skipUnless`(14 个条件跳过全漏检)→ 拆成无条件=FAIL、条件=棘轮;
  C1 新增 `ast` 静态检查顶层第三方 import;C4 锚点从「含 pytest 字样」收紧为命令行/表头行(首版把说明段落误报成漂移)。
- `tests/test_dsr.py` 去掉硬编码的本机绝对路径 `sys.path.insert`,fixture 改为去均值构造
  (旧版 B 家族边际只有 1σ,靠 numpy 种子碰巧成立,换 RNG 即翻车)。
- **依赖门控补齐,干净环境 0 失败**:9 个用 pandas/numpy/requests 构造 fixture 的测试类加类级
  `@unittest.skipUnless(have(...))`(`tests/optional_deps.py`),4 个顶层 import 研究模块的测试文件加
  `pytest.importorskip`。只装 pytest 的新建 venv:从「26 失败 / 4 收集错误」变为 **284 通过 / 53 跳过 / 0 失败 / 0 错误**;
  跳过基线 `skip_baseline` 8→22(每一条都可见、不计入通过数)。C4 在缺可选依赖的环境里降为 WARN(收集数不可比)。
  pyproject 新增 `test` 可选组(`pytest`、`requests`)。

### Fixed — 2026-12-14

- `dsr.py` 按独立审查修正(审查方 Claude Code,10 条发现,8 条采纳):
  - 两套参数(`trial_sharpe_ratios` 与 `n_trials/var`)同时传入时报错,不再静默覆盖;
  - `psr` 先判被开方数再开方(原守卫在 `sqrt` 之后,是死代码,负数进来抛 `math domain error`);
  - `run_on_file` 只给 SR 最高家族打 `strict_dsr=True`,单家族不可计算记 null 不再整体崩溃,
    支持显式传入真实试验数覆盖默认(默认 N=家族数会低估 → DSR 偏高,已写进 docstring);
  - 去掉无法核验的「与 Bailey 原始实现一致」声明,改为如实说明用有偏矩估计。
- 对拍脚本 `fat_tails` 案例原先饱和到 0.0(t(4) 峭度无穷 + 负偏位移把均值压成强负),无区分力;
  改为 t(10) + 位移缩到 2e-4 后落在 0.889。

## 2026-11-29

- 注册表 [S7] 衰减熔断(预注册):滚动 60 日 IC 连续两月 < 0 → 候选降级复审;首评 2026-12-31。
  配套脚本 `scripts/verify/decay_tripwire.py`。
- [S22] 第四枪:五种子家族 PBO=0.0795 稳健,反方正式推翻,家族地图四块齐
  (`lgbm_seed_family_pbo.py`)。
- 决策简报 11-23 ~ 11-28 六份入册,全部 neutral 持有观察。

## 2026-11-28

- 缺口纪律改按交易日计,国庆长假不再被当成数据洞。
- 宽度史停更 11-12 病根修复:hs800 口径钉死迁移并接入日链。

## 2026-11-23

- 退市档案 259 只 / 454,438 行入湖,数据湖终态 11,709,009 行 / 5,838 符号 / 2,930 日,
  doctor PASS,幸存者偏差闭合。
- [S22] 第三枪:日历家族 PBO=0.5426,家族选择无效,[S3] 降级警示。
- [S22] 第二枪:margin 规则家族 PBO=0.3399,[S18] 规避规则获最强 OOS 存活证据。
- [S21] 试验注记:HMM 熊态无区分力,维持三票二,判据弱点如实入册。

## 2026-11-12

- 骨架:config / store(幂等账本 + WAL)/ METHODS 正本 / README / run_daily。
- 交易日历:湖读取 + 新浪对拍 + 跨国庆窗口加法。

## 关于版本号

`pyproject.toml` 写的是 0.1.0,但**尚未在 GitHub 切过任何 Release**。
发 v0.1.0 之前要先解决许可证类型(现为 CC BY-NC-SA 4.0,GitHub 识别为 Other)并推上 CI;
在那之前请把它当作持续开发的仓库,不要引用「稳定版」。
