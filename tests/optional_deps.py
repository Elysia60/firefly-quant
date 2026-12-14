# -*- coding: utf-8 -*-
"""tests/optional_deps.py — 可选依赖探测,供 @unittest.skipUnless 门控。

约定(见 CONSTRAINTS.md C3b): 只在「缺了库就没法构造 fixture」时门控;
报告里是 skipped 不是 passed,可见、不计入通过数。
"""
import importlib.util


def have(*names) -> bool:
    return all(importlib.util.find_spec(n) is not None for n in names)
