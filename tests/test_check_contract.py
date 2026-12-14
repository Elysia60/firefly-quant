# -*- coding: utf-8 -*-
"""tests/test_check_contract.py — 合同检查器自身的测试。

自指陷阱(本文件在 tests/ 下,会被 C3a/C3b/C5 扫到):
fixture 里的跳过构造与 noqa 指令一律用字符串拼接生成,避免测试自己违反合同。
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "check_contract.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_contract", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CC = _load()

PYPROJECT_OK = '[project]\nname = "x"\nversion = "0.1.0"\ndependencies = []\n'
PYPROJECT_DEPS = '[project]\nname = "x"\nversion = "0.1.0"\ndependencies = ["numpy"]\n'
PYPROJECT_OPT = PYPROJECT_OK + '[project.optional-dependencies]\nresearch = ["numpy"]\n'
CONSTRAINTS = "# c\n\nnoqa_baseline: {n}\nskip_baseline: {s}\n"
TEST_OK = "def test_one():\n    assert 1 + 1 == 2\n"


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _mk_repo(root: Path, pyproject: str = PYPROJECT_OK, baseline: int = 0, skip_baseline: int = 0,
             readme: str = "", test_src: str = TEST_OK, mod_src: str = "X = 1\n") -> Path:
    _write(root / "pyproject.toml", pyproject)
    _write(root / "CONSTRAINTS.md", CONSTRAINTS.format(n=baseline, s=skip_baseline))
    _write(root / "astock_monitor" / "__init__.py", "")
    _write(root / "astock_monitor" / "mod.py", mod_src)
    _write(root / "tests" / "test_x.py", test_src)
    if readme:
        _write(root / "README.md", readme)
    return root


class TestC1aZeroDeps(unittest.TestCase):
    def test_empty_dependencies_pass(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_zero_deps(_mk_repo(Path(d)))[0], CC.PASS)

    def test_non_empty_dependencies_fail(self):
        with tempfile.TemporaryDirectory() as d:
            status, detail = CC.check_zero_deps(_mk_repo(Path(d), pyproject=PYPROJECT_DEPS))
            self.assertEqual(status, CC.FAIL)
            self.assertIn("numpy", detail)

    def test_missing_pyproject_fail(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_zero_deps(Path(d))[0], CC.FAIL)


class TestC1bThirdPartyImports(unittest.TestCase):
    """零依赖的精确版: 顶层第三方 import 必须声明;静态分析,不看运行环境。"""

    def test_stdlib_only_passes(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src="import json\nfrom pathlib import Path\nX = 1\n")
            self.assertEqual(CC.check_third_party_imports(repo)[0], CC.PASS)

    def test_undeclared_top_level_import_fails_and_names_modules(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src="import numpy as np\nX = np.pi\n")
            status, detail = CC.check_third_party_imports(repo)
            self.assertEqual(status, CC.FAIL)
            self.assertIn("numpy ← mod", detail)

    def test_declared_optional_passes(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), pyproject=PYPROJECT_OPT, mod_src="import numpy as np\nX = 1\n")
            self.assertEqual(CC.check_third_party_imports(repo)[0], CC.PASS)

    def test_lazy_import_inside_function_is_not_counted(self):
        """函数内的延迟 import 不算顶层依赖——这是可选依赖的合法写法。"""
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src="def f():\n    import numpy\n    return numpy\n")
            self.assertEqual(CC.check_third_party_imports(repo)[0], CC.PASS)

    def test_top_level_imports_parses_from_form(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.py"
            _write(p, "import os, sys\nfrom collections import OrderedDict\nfrom numpy.linalg import inv\n")
            self.assertEqual(CC.top_level_imports(p), {"os", "sys", "collections", "numpy"})

    def test_import_name_maps_to_distribution_name(self):
        """import 名 ≠ 发行版名: sklearn→scikit-learn。装没装 sklearn 都要映射对。"""
        self.assertEqual(CC.import_to_dist("sklearn"), "scikit-learn")
        self.assertEqual(CC.import_to_dist("numpy"), "numpy")
        self.assertEqual(CC.import_to_dist("PIL"), "pillow")

    def test_declared_optional_strips_spec(self):
        with tempfile.TemporaryDirectory() as d:
            py = PYPROJECT_OK + '[project.optional-dependencies]\nr = ["NumPy>=1.26", "scikit_learn[x]", "a;b"]\n'
            self.assertEqual(CC.declared_optional(_mk_repo(Path(d), pyproject=py)), {"numpy", "scikit-learn", "a"})

    def test_real_repo_has_research_group_and_passes(self):
        status, detail = CC.check_third_party_imports(REPO)
        self.assertEqual(status, CC.PASS, detail)
        self.assertIn("numpy", CC.declared_optional(REPO))
        self.assertIn("pandas", CC.declared_optional(REPO))
        self.assertIn("scikit-learn", CC.declared_optional(REPO))


class TestC2CompileAndImport(unittest.TestCase):
    def test_clean_repo_passes_both(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d))
            self.assertEqual(CC.check_compiles(repo)[0], CC.PASS)
            self.assertEqual(CC.check_imports(repo)[0], CC.PASS)

    def test_syntax_error_fails_compile(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src="def broken(:\n")
            status, detail = CC.check_compiles(repo)
            self.assertEqual(status, CC.FAIL)
            self.assertIn("astock_monitor/mod.py", detail)

    def test_import_time_exception_fails_import(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src="raise RuntimeError('boom at import')\n")
            status, detail = CC.check_imports(repo)
            self.assertEqual(status, CC.FAIL)
            self.assertIn("astock_monitor.mod", detail)
            self.assertIn("boom at import", detail)


class TestC3aNoUnconditionalSkip(unittest.TestCase):
    def test_clean_tests_pass(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_no_skip(_mk_repo(Path(d)))[0], CC.PASS)

    def test_pytest_marker_is_detected_with_location(self):
        marker = "@pytest.mark." + "skip(reason='later')"
        src = f"import pytest\n\n{marker}\ndef test_one():\n    assert True\n"
        with tempfile.TemporaryDirectory() as d:
            status, detail = CC.check_no_skip(_mk_repo(Path(d), test_src=src))
            self.assertEqual(status, CC.FAIL)
            self.assertIn("tests/test_x.py:3", detail)

    def test_unittest_skip_decorator_is_detected(self):
        """首版只认 pytest 风格,漏了仓库实际用的 unittest 风格。"""
        deco = "@unittest." + "skip('later')"
        src = f"import unittest\n\n{deco}\nclass T(unittest.TestCase):\n    pass\n"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_no_skip(_mk_repo(Path(d), test_src=src))[0], CC.FAIL)

    def test_expected_failure_marker_is_detected(self):
        deco = "@pytest.mark." + "x" + "fail"
        src = f"import pytest\n\n{deco}\ndef test_one():\n    assert True\n"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_no_skip(_mk_repo(Path(d), test_src=src))[0], CC.FAIL)

    def test_conditional_skip_is_not_unconditional(self):
        deco = "@unittest.skip" + "Unless(True, 'dep')"
        src = f"import unittest\n\n{deco}\nclass T(unittest.TestCase):\n    pass\n"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_no_skip(_mk_repo(Path(d), test_src=src))[0], CC.PASS)

    def test_commented_mention_is_not_a_marker(self):
        src = "# pytest.mark." + "skip 在注释里只是提及,不是标记\ndef test_one():\n    assert True\n"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_no_skip(_mk_repo(Path(d), test_src=src))[0], CC.PASS)


class TestC3bConditionalSkipRatchet(unittest.TestCase):
    COND = "@unittest.skip" + "Unless(_have(), 'need dep')\n"

    def test_at_baseline_passes(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), test_src=self.COND + TEST_OK)
            self.assertEqual(CC.count_conditional_skips(repo), 1)
            self.assertEqual(CC.check_conditional_skips(repo, 1)[0], CC.PASS)

    def test_over_baseline_fails(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), test_src=self.COND + TEST_OK)
            self.assertEqual(CC.check_conditional_skips(repo, 0)[0], CC.FAIL)

    def test_below_baseline_passes_with_lower_hint(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d))
            status, detail = CC.check_conditional_skips(repo, 5)
            self.assertEqual(status, CC.PASS)
            self.assertIn("同步改为 0", detail)

    def test_missing_skip_baseline_is_config_error(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            _write(repo / "CONSTRAINTS.md", "noqa_baseline: 0\n")
            with self.assertRaises(CC.ConfigError):
                CC.read_skip_baseline(repo)

    def test_real_repo_count_matches_baseline(self):
        self.assertEqual(CC.count_conditional_skips(REPO), CC.read_skip_baseline(REPO))


class TestC4ReadmeCount(unittest.TestCase):
    # 承诺行锚点(CONSTRAINTS.md C4): 含 pytest 的行,或「测试 / Tests」表头行。
    README_RIGHT = "python -m pytest tests/ -q   # 307 tests, offline\n\n| 测试 | **307 单测全绿** |\n"
    README_WRONG = "python -m pytest tests/ -q   # 300 tests, offline\n"
    README_SUBSYSTEM = "limit-up validation layer (15 tests) is handled in code\n"

    def test_matching_count_passes(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme=self.README_RIGHT)
            self.assertEqual(CC.check_readme_count(repo, 307)[0], CC.PASS)

    def test_drift_fails_and_names_lines(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme=self.README_WRONG)
            status, detail = CC.check_readme_count(repo, 307)
            self.assertEqual(status, CC.FAIL)
            self.assertIn("README.md:1", detail)
            self.assertIn("[300]", detail)

    def test_subsystem_line_is_not_a_claim(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme=self.README_SUBSYSTEM)
            self.assertEqual(CC.readme_claim_lines(repo), [])

    def test_prose_mentioning_pytest_is_not_a_claim(self):
        """说明段落里的 "those 25 tests" 是子集计数,不能当承诺行(首版误报过)。"""
        prose = ("With **pytest only** (no extra), of 357 tests: 291 pass; "
                 "whether to gate those 25 tests is open.\n")
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme=prose)
            self.assertEqual(CC.readme_claim_lines(repo), [])

    def test_pytest_line_alone_is_a_claim(self):
        """只有 pytest 行、没有表格行时,锚点也要独立生效(防测试靠表格行假通过)。"""
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme="python -m pytest tests/ -q   # 307 tests\n")
            self.assertEqual(CC.readme_claim_lines(repo), [("README.md", 1, [307])])
            self.assertEqual(CC.check_readme_count(repo, 307)[0], CC.PASS)

    def test_no_anchor_is_warn_not_fail(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme="# nothing here\n")
            self.assertEqual(CC.check_readme_count(repo, 307)[0], CC.WARN)

    def test_collected_none_is_warn(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), readme=self.README_RIGHT)
            self.assertEqual(CC.check_readme_count(repo, None)[0], CC.WARN)

    def test_real_repo_claims_found(self):
        claims = CC.readme_claim_lines(REPO)
        self.assertGreaterEqual(len(claims), 3)
        files = {c[0] for c in claims}
        self.assertEqual(files, {"README.md", "README.zh-CN.md"})


class TestC5NoqaRatchet(unittest.TestCase):
    DIRECTIVE = "import os  # no" + "qa: F401\n"

    def test_at_baseline_passes(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src=self.DIRECTIVE)
            self.assertEqual(CC.count_noqa(repo), 1)
            self.assertEqual(CC.check_noqa(repo, 1)[0], CC.PASS)

    def test_over_baseline_fails(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src=self.DIRECTIVE)
            status, detail = CC.check_noqa(repo, 0)
            self.assertEqual(status, CC.FAIL)
            self.assertIn("1 行 > 基线 0", detail)

    def test_below_baseline_passes_with_lower_hint(self):
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d))
            status, detail = CC.check_noqa(repo, 5)
            self.assertEqual(status, CC.PASS)
            self.assertIn("同步改为 0", detail)

    def test_identifier_mention_is_not_counted(self):
        """函数名/文档里的 noqa 子串不算指令,只有井号注释形式才算。"""
        src = "def check_noqa_baseline():\n    return 'noqa'\n"
        with tempfile.TemporaryDirectory() as d:
            repo = _mk_repo(Path(d), mod_src=src)
            self.assertEqual(CC.count_noqa(repo), 0)

    def test_checker_file_itself_has_no_directives(self):
        """检查器自己必须 0 条抑制指令,否则它连自己都过不了。"""
        lines = SCRIPT.read_text(encoding="utf-8").splitlines()
        self.assertEqual([i for i, l in enumerate(lines, 1) if CC.NOQA_RE.search(l)], [])


class TestBaseline(unittest.TestCase):
    def test_missing_constraints_raises_config_error(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pyproject.toml").write_text(PYPROJECT_OK, encoding="utf-8")
            with self.assertRaises(CC.ConfigError):
                CC.read_baseline(Path(d))

    def test_missing_baseline_line_raises(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "CONSTRAINTS.md").write_text("# no baseline here\n", encoding="utf-8")
            with self.assertRaises(CC.ConfigError):
                CC.read_baseline(Path(d))

    def test_real_repo_baselines_present(self):
        self.assertGreaterEqual(CC.read_baseline(REPO), 0)
        self.assertGreaterEqual(CC.read_skip_baseline(REPO), 0)


class TestC6C7Release(unittest.TestCase):
    def test_missing_license_fails(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.check_release_files(Path(d))[0], CC.FAIL)

    def test_license_only_warns_for_missing_three(self):
        with tempfile.TemporaryDirectory() as d:
            _write(Path(d) / "LICENSE", "MIT License\n")
            status, detail = CC.check_release_files(Path(d))
            self.assertEqual(status, CC.WARN)
            self.assertIn("CHANGELOG.md", detail)

    def test_all_present_passes(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("LICENSE", "CHANGELOG.md", "CITATION.cff", "CONTRIBUTING.md"):
                _write(Path(d) / f, "x\n")
            self.assertEqual(CC.check_release_files(Path(d))[0], CC.PASS)

    def test_noncommercial_license_warns(self):
        with tempfile.TemporaryDirectory() as d:
            _write(Path(d) / "LICENSE", "Attribution-NonCommercial-ShareAlike 4.0\n")
            self.assertEqual(CC.check_license_type(Path(d))[0], CC.WARN)

    def test_mit_license_passes(self):
        with tempfile.TemporaryDirectory() as d:
            _write(Path(d) / "LICENSE", "MIT License\n\nPermission is hereby granted...\n")
            self.assertEqual(CC.check_license_type(Path(d))[0], CC.PASS)


class TestExitCode(unittest.TestCase):
    def test_all_pass_is_zero(self):
        self.assertEqual(CC.exit_code([("C1", CC.PASS, ""), ("C6", CC.WARN, "")]), 0)

    def test_any_fail_is_one(self):
        self.assertEqual(CC.exit_code([("C1", CC.PASS, ""), ("C4", CC.FAIL, "")]), 1)


class TestMainOnRealRepo(unittest.TestCase):
    """集成: 对本仓库跑 --no-collect。装齐可选依赖 → 退出码 0;缺 → 退出码 1 且失败的必须是 C2b(合同在正确工作)。"""

    def test_no_collect_exit_code_follows_environment(self):
        code = CC.main(["--no-collect"])
        missing = CC.missing_optional(REPO)
        if not missing:
            self.assertEqual(code, 0)
        else:
            self.assertEqual(code, 1, f"缺 {missing} 时 C2b 应当 FAIL")
            failed = [cid for cid, st, _ in CC.run_all(REPO, do_collect=False) if st == CC.FAIL]
            self.assertIn("C2b", failed)

    def test_missing_optional_reports_in_clean_env(self):
        """装齐时为空列表;缺时列出的是发行版名(不是 import 名)。"""
        missing = CC.missing_optional(REPO)
        self.assertTrue(all(m in {"numpy", "pandas", "scikit-learn"} for m in missing))

    def test_bad_repo_path_exit_two(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(CC.main(["--repo", d]), 2)

    def test_help_works(self):
        with self.assertRaises(SystemExit) as cm:
            CC.main(["--help"])
        self.assertEqual(cm.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
