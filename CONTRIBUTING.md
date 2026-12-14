# CONTRIBUTING — 怎么给萤火提改动

这个仓库的卖点是「给自己的结论打分」,所以贡献规则的重点不是代码风格,
而是**不许让打分失真**。下面每条都对应 `scripts/check_contract.py` 里的一条机械检查,
过了合同再谈合并。

## 先跑这两样

```bash
pip install -e ".[research,test]"            # 研究模块依赖走 research 可选组;核心 dependencies = []
python -m pytest tests/ -q                 # 全绿,零联网;未装 research 组时相关测试按门控跳过
python scripts/check_contract.py           # 退出码 0(允许 WARN)
```

本机钩子(可选,推荐):`git config core.hooksPath .githooks` 后,每次提交自动跑完整 `check_contract.py`
(含真跑 pytest 收集核对 README 测试数,实测约 23 秒);README 数字漂移在提交时就会被拦下。`FAST=1 git commit` 跳过该项。
钩子用的解释器按 `$PYTHON` → `git config firefly.python <路径>` → 仓库 `.venv/` → PATH 上的 `python` 顺序选取;
该解释器必须装有 `research` 组与 pytest,否则 C2b 会以导入失败拦下提交(设计行为)。

## 硬规则(违反 = 合同 FAIL = 不合并)

| 规则 | 为什么 | 对应 |
|---|---|---|
| 不往 `pyproject.toml` 的 `dependencies` 加东西 | 零依赖是 README 对外的核心承诺;需要参考库的脚本放 `scripts/verify/` 并在文件头写明「需在隔离环境安装」 | C1 |
| 不写 `skip` / `skipif` / `xfail` | 被跳过的测试在数字里充数;暂时跑不了的测试请删掉并在 METHODS/CHANGELOG 写明原因 | C3 |
| 改了测试数量就同步改两份 README 里的数字 | 已经发生过一次 300→307 的漂移;中文和英文 README 都要改 | C4 |
| 不新增 `noqa` 行 | 棘轮只允许下降;确实要抑制 linter,先说明理由,不要默认加 | C5 |
| 不删 `LICENSE` | 许可证类型(现为 CC BY-NC-SA 4.0)是待决事项,但文件必须在 | C6 |

## 改动风格

- **最小改动 + 说明爆炸半径**:提交信息里写清改了什么、可能影响哪些调用方。
  看不懂影响面就先只读审查,不要边改边猜。
- **先实跑再宣称**:「已修复」「已验证」必须附实际运行的输出摘要;没跑过的不写 ✅。
- 提交信息用 `type(scope): 说明` 形式(见 `git log`),一次提交只做一件事。

## 研究类改动(新增策略、因子、规则)

1. 先在 `METHODS.md` 注册结论:ID、反方观点、什么观察能推翻它。
2. 跑完把**阴性结果也入册**——被推翻的假设和被证实的同样有价值,这是本仓库存在的理由。
3. 试验数(trials)要记;目前靠手工,低估会让 DSR 偏高,所以宁可多记。

## 报问题

开 issue 时给出:能复现的命令、预期输出、实际输出、相关文件行号。
只描述现象不要下结论,「测试第 N 行错了」比「代码有 bug」有用得多。
