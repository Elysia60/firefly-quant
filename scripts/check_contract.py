#!/usr/bin/env python3
"""合同检查器 — 把 README / CONSTRAINTS.md 里的承诺变成可机械验证的断言。

为什么存在: README 写「300 测」、实际 307 这种口径漂移靠人眼守不住。
每条合同对应一个 check_* 函数,任何一条 FAIL 退出码 1,可挂 pre-commit / CI。
合同正文与基线见 CONSTRAINTS.md(本脚本解析其中的 `noqa_baseline: N`)。

用法:
  python scripts/check_contract.py              # 全部检查(含 C4,需 pytest)
  python scripts/check_contract.py --no-collect # 跳过 C4,秒级
  python scripts/check_contract.py --repo PATH  # 检查别的副本
退出码: 0 = 全部 PASS(允许 WARN) / 1 = 任一 FAIL / 2 = 环境或配置错误
"""
import argparse
import py_compile
import re
import subprocess
import sys
import tomllib
from pathlib import Path

PASS, FAIL, WARN = "PASS", "FAIL", "WARN"
# 只数真正的抑制指令(井号开头的 noqa 注释),不数标识符/文档里的提及,
# 否则本文件自己的 check_noqa、noqa_baseline 都会被算进去(2026-12-14 首跑即踩)。
NOQA_RE = re.compile(r"#\s*noqa\b")
READMES = ("README.md", "README.zh-CN.md")
SCAN_DIRS = ("astock_monitor", "scripts", "tests")
BASELINE_RE = re.compile(r"^noqa_baseline:\s*(\d+)", re.M)
SKIP_BASELINE_RE = re.compile(r"^skip_baseline:\s*(\d+)", re.M)
# 无条件跳过/预期失败 —— 一律 FAIL(它们让失败在报告里消失)。
# 注意仓库用的是 unittest 风格,首版只认 pytest.mark 漏掉了 @unittest.skip,已补。
UNCOND_SKIP_RE = re.compile(
    r"xfail|@unittest\.skip\(|@pytest\.mark\.skip\(|pytest\.skip\(|@unittest\.skipIf\(\s*True"
)
# 条件跳过 —— 按可选依赖/本地文件是否存在门控,可见(报告里是 skipped 不是 passed),走棘轮。
COND_SKIP_RE = re.compile(r"skipUnless|skipIf|skipTest\(|importorskip")
COUNT_RE = re.compile(r"(\d+)\s*(?:tests\b|单测|测)")
COLLECT_RE = re.compile(r"(\d+) tests? collected")


class ConfigError(Exception):
    """环境或配置错误 → 退出码 2。"""


# ---------------------------------------------------------------- C1
def check_zero_deps(repo: Path):
    pyproject = repo / "pyproject.toml"
    if not pyproject.exists():
        return FAIL, "pyproject.toml 不存在"
    try:
        deps = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"].get("dependencies", [])
    except (KeyError, tomllib.TOMLDecodeError) as exc:
        return FAIL, f"解析 pyproject 夥败: {exc}"
    if deps != []:
        return FAIL, f"运行时依赖非空: {deps}"
    return PASS, "dependencies = []"


def declared_optional(repo: Path) -> set:
    """pyproject 里 optional-dependencies 声明的所有顶级**发行版**名(小写,去掉 extras/版本)。"""
    meta = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = set()
    for group in meta.get("optional-dependencies", {}).values():
        for spec in group:
            names.add(re.split(r"[\s<>=!~;\[]", spec, maxsplit=1)[0].lower().replace("_", "-"))
    return names


# import 名 → 发行版名 的常见不等价情形;packages_distributions() 覆盖不到(库没装)时兜底。
_IMPORT_TO_DIST = {"sklearn": "scikit-learn", "cv2": "opencv-python", "pil": "pillow",
                  "yaml": "pyyaml", "dateutil": "python-dateutil", "dotenv": "python-dotenv"}


def import_to_dist(root: str) -> str:
    """把 import 顶级名映射成发行版名(小写)。优先问已安装的元数据,再查别名表。"""
    try:
        from importlib.metadata import packages_distributions
        dists = packages_distributions().get(root)
        if dists:
            return dists[0].lower().replace("_", "-")
    except Exception:  # 元数据不可用时退回别名表,不让环境问题伪装成合同违规
        pass
    return _IMPORT_TO_DIST.get(root.lower(), root.lower())


def top_level_imports(path: Path) -> set:
    """用 ast 找模块顶层(不在函数/类/try 内)import 的顶级包名——环境无关,不执行代码。"""
    import ast
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    roots = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def check_third_party_imports(repo: Path):
    """零依赖承诺的精确版: 包内任何顶层第三方 import 都必须在 optional-dependencies 里声明。

    背景(2026-12-14 实测): 8 个模块顶层 import numpy/pandas,但 pyproject 写 dependencies=[],
    README 说「零依赖」——在只装 pytest 的环境里这 8 个模块根本导入不了。
    这条检查不看运行环境,只看源码,所以在装满库的开发机上也藏不住。
    """
    pkg = repo / "astock_monitor"
    if not pkg.exists():
        return FAIL, "astock_monitor/ 不存在"
    declared = declared_optional(repo)
    stdlib = set(sys.stdlib_module_names)
    undeclared = {}
    for f in sorted(pkg.glob("*.py")):
        for root in top_level_imports(f):
            if root in stdlib or root == "astock_monitor" or import_to_dist(root) in declared:
                continue
            undeclared.setdefault(root, []).append(f.stem)
    if undeclared:
        return FAIL, "顶层 import 了未声明的第三方库: " + "; ".join(
            f"{lib} ← {', '.join(mods)}" for lib, mods in sorted(undeclared.items())
        ) + "(要么改成纯标准库,要么在 pyproject 的 [project.optional-dependencies] 声明)"
    return PASS, f"顶层第三方 import 全部已声明(可选组: {sorted(declared) or '无'})"


# ---------------------------------------------------------------- C2
def _py_files(repo: Path, sub: str):
    d = repo / sub
    return sorted(d.rglob("*.py")) if d.exists() else []


def check_compiles(repo: Path):
    bad = []
    for sub in SCAN_DIRS:
        for f in _py_files(repo, sub):
            try:
                py_compile.compile(str(f), doraise=True)
            except py_compile.PyCompileError as exc:
                bad.append(f"{f.relative_to(repo).as_posix()}: {exc.msg.splitlines()[-1] if exc.msg else exc}")
    if bad:
        return FAIL, "编译失败: " + "; ".join(bad[:3])
    n = sum(len(_py_files(repo, s)) for s in SCAN_DIRS)
    return PASS, f"{n} 个 .py 全部可编译"


def check_imports(repo: Path):
    pkg = repo / "astock_monitor"
    if not (pkg / "__init__.py").exists():
        return FAIL, "astock_monitor 不是包(缺 __init__.py)"
    mods = ["astock_monitor"] + [
        f"astock_monitor.{p.stem}" for p in sorted(pkg.glob("*.py")) if p.stem != "__init__"
    ]
    code = (
        "import importlib, sys\n"
        "for m in sys.argv[1:]:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "    except Exception as e:\n"
        "        print(f'IMPORT_FAIL {m}: {type(e).__name__}: {e}')\n"
        "        sys.exit(1)\n"
        "print('IMPORT_OK', len(sys.argv) - 1)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, *mods],
        cwd=str(repo), capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()
        return FAIL, "导入失败: " + (tail[-1] if tail else f"exit {proc.returncode}")
    return PASS, f"{len(mods)} 个模块全部可导入(子进程)"


# ---------------------------------------------------------------- C3
def check_no_skip(repo: Path):
    """无条件跳过 / xfail = FAIL(隐藏失败);条件跳过(按依赖或本地文件门控)走棘轮 C3b。"""
    hits = []
    for f in _py_files(repo, "tests"):
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            if UNCOND_SKIP_RE.search(line):
                hits.append(f"{f.relative_to(repo).as_posix()}:{i}")  # 统一正斜杠,Win/Linux 一致
    if hits:
        return FAIL, f"{len(hits)} 处无条件跳过/xfail: " + ", ".join(hits[:5])
    return PASS, "tests/ 无无条件 skip / xfail"


def count_conditional_skips(repo: Path) -> int:
    """条件跳过构造数: skipUnless / skipIf / skipTest( / importorskip。"""
    n = 0
    for f in _py_files(repo, "tests"):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.lstrip().startswith("#") and COND_SKIP_RE.search(line):
                n += 1
    return n


def read_skip_baseline(repo: Path) -> int:
    p = repo / "CONSTRAINTS.md"
    if not p.exists():
        raise ConfigError("CONSTRAINTS.md 不存在,C3b 无法取基线")
    m = SKIP_BASELINE_RE.search(p.read_text(encoding="utf-8"))
    if not m:
        raise ConfigError("CONSTRAINTS.md 缺少 `skip_baseline: N` 行")
    return int(m.group(1))


def check_conditional_skips(repo: Path, baseline: int):
    n = count_conditional_skips(repo)
    if n > baseline:
        return FAIL, f"条件跳过 {n} 处 > 基线 {baseline}(新增依赖门控跳过需说明理由并同步基线)"
    if n < baseline:
        return PASS, f"条件跳过 {n} 处 < 基线 {baseline};请把 CONSTRAINTS.md 的 skip_baseline 同步改为 {n}"
    return PASS, f"条件跳过 {n} 处 == 基线 {baseline}(按依赖/本地文件门控,可见,不计入通过数)"


# ---------------------------------------------------------------- C4
def readme_claim_lines(repo: Path):
    """返回 [(文件, 行号, 承诺数)],只取承诺行。

    锚点 = 命令行(`python -m pytest ...` / `pytest tests...`)或「测试 / Tests」表头行。
    不能放宽成「含 pytest 字样的行」: 说明段落里会出现 "those 25 tests" 这类子集计数,
    无法与收集数比对,会把真话误报成漂移(2026-12-14 首版就踩了)。
    """
    out = []
    for name in READMES:
        p = repo / name
        if not p.exists():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            is_claim = bool(re.search(r"-m pytest\b|\bpytest\s+tests\b", line)) \
                or re.match(r"\|\s*(Tests?|测试)\s*\|", line)
            if not is_claim:
                continue
            nums = [int(m.group(1)) for m in COUNT_RE.finditer(line)]
            if nums:
                out.append((name, i, nums))
    return out


def check_readme_count(repo: Path, collected):
    if collected is None:
        return WARN, ("当前环境缺可选依赖(" + ", ".join(missing_optional(repo)) + ")或 pytest 不可用,"
                      "收集数与 README 不可比,C4 未验证")
    claims = readme_claim_lines(repo)
    if not claims:
        return WARN, "README 未找到测试数承诺行(合同锚点丢失,请按 CONSTRAINTS.md C4 补回)"
    wrong = [(f, i, nums) for f, i, nums in claims if any(n != collected for n in nums)]
    if wrong:
        return FAIL, f"实收 {collected},README 不符: " + "; ".join(
            f"{f}:{i} 写 {nums}" for f, i, nums in wrong
        )
    return PASS, f"README {len(claims)} 处承诺均为 {collected},与收集数一致"


def missing_optional(repo: Path, group: str = "research") -> list:
    """当前环境缺少的、pyproject 已声明的可选依赖(import 名),默认只看 `research` 组。"""
    import importlib.util
    meta = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    dist_to_import = {"scikit-learn": "sklearn", "pillow": "PIL", "pyyaml": "yaml"}
    out = []
    for spec in meta.get("optional-dependencies", {}).get(group, []):
        dist = re.split(r"[\s<>=!~;\[]", spec, maxsplit=1)[0].lower().replace("_", "-")
        name = dist_to_import.get(dist, dist.replace("-", "_"))
        if importlib.util.find_spec(name) is None:
            out.append(dist)
    return out


def collect_tests(repo: Path):
    """返回收集到的测试数;pytest 不可用/失败/环境缺可选依赖(收集数不可比)返回 None。"""
    missing = missing_optional(repo)
    if missing:
        return None
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
            cwd=str(repo), capture_output=True, text=True, timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    m = COLLECT_RE.search(proc.stdout)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- C5
def count_noqa(repo: Path) -> int:
    """含 noqa 抑制指令(井号注释形式)的行数,不是含子串 noqa 的行数。"""
    n = 0
    for sub in SCAN_DIRS:
        for f in _py_files(repo, sub):
            n += sum(bool(NOQA_RE.search(line)) for line in f.read_text(encoding="utf-8", errors="replace").splitlines())
    return n


def read_baseline(repo: Path) -> int:
    p = repo / "CONSTRAINTS.md"
    if not p.exists():
        raise ConfigError("CONSTRAINTS.md 不存在,C5 无法取基线")
    m = BASELINE_RE.search(p.read_text(encoding="utf-8"))
    if not m:
        raise ConfigError("CONSTRAINTS.md 缺少 `noqa_baseline: N` 行")
    return int(m.group(1))


def check_noqa(repo: Path, baseline: int):
    n = count_noqa(repo)
    if n > baseline:
        return FAIL, f"{n} 行 > 基线 {baseline}(只允许降,不允许升;新代码不要加 noqa)"
    if n < baseline:
        return PASS, f"{n} 行 ≤ 基线 {baseline};已下降,请把 CONSTRAINTS.md 的 noqa_baseline 同步改为 {n}"
    return PASS, f"{n} 行 == 基线 {baseline}"


# ---------------------------------------------------------------- C6 / C7
SHOULD_EXIST = ("CHANGELOG.md", "CITATION.cff", "CONTRIBUTING.md")


def check_release_files(repo: Path):
    if not (repo / "LICENSE").exists():
        return FAIL, "LICENSE 不存在"
    missing = [f for f in SHOULD_EXIST if not (repo / f).exists()]
    if missing:
        return WARN, "LICENSE 在;缺 " + ", ".join(missing)
    return PASS, "LICENSE / CHANGELOG / CITATION / CONTRIBUTING 齐全"


def check_license_type(repo: Path):
    p = repo / "LICENSE"
    if not p.exists():
        return WARN, "LICENSE 不存在(C6 已报 FAIL)"
    text = p.read_text(encoding="utf-8", errors="replace")
    if re.search(r"NonCommercial|by-nc", text, re.I):
        return WARN, "CC BY-NC-SA(非 OSI 软件许可证,GitHub 识别 Other);换 MIT/Apache-2.0 待所有者决策"
    return PASS, "未检出 NonCommercial 字样"


# ---------------------------------------------------------------- 编排
def run_all(repo: Path, do_collect: bool = True):
    """返回 [(id, status, detail)]。环境错误抛 ConfigError。"""
    baseline = read_baseline(repo)
    skip_baseline = read_skip_baseline(repo)
    collected = collect_tests(repo) if do_collect else None
    return [
        ("C1a", *check_zero_deps(repo)),
        ("C1b", *check_third_party_imports(repo)),
        ("C2a", *check_compiles(repo)),
        ("C2b", *check_imports(repo)),
        ("C3a", *check_no_skip(repo)),
        ("C3b", *check_conditional_skips(repo, skip_baseline)),
        ("C4", *check_readme_count(repo, collected)),
        ("C5", *check_noqa(repo, baseline)),
        ("C6", *check_release_files(repo)),
        ("C7", *check_license_type(repo)),
    ]


def exit_code(results) -> int:
    return 1 if any(s == FAIL for _, s, _ in results) else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="萤火仓库合同检查(见 CONSTRAINTS.md)")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]), help="仓库根目录")
    ap.add_argument("--no-collect", action="store_true", help="跳过 C4(不跑 pytest 收集)")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not (repo / "pyproject.toml").exists():
        print(f"[FAIL] 仓库路径不像仓库根目录(无 pyproject.toml): {repo}", file=sys.stderr)
        return 2
    try:
        results = run_all(repo, do_collect=not args.no_collect)
    except ConfigError as exc:
        print(f"[FAIL] 配置错误: {exc}", file=sys.stderr)
        return 2
    for cid, status, detail in results:
        print(f"[{status}] {cid:3s} {detail}")
    n_pass = sum(s == PASS for _, s, _ in results)
    n_fail = sum(s == FAIL for _, s, _ in results)
    n_warn = sum(s == WARN for _, s, _ in results)
    print(f"SUMMARY: {n_pass} PASS / {n_fail} FAIL / {n_warn} WARN")
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
