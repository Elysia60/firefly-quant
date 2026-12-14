# 🔥 Firefly (firefly-quant)

[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC_BY--NC--SA_4.0-lightgrey.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Portfolio](https://img.shields.io/badge/portfolio-elysia60.github.io-0a9396)](https://elysia60.github.io/)

**An A-share quant research system that grades its own conclusions.**

Most backtest tools report the strategy that won. Firefly publishes a **conclusion registry** where negative results are first-class citizens: every claim carries an ID, a counter-argument, the observation that would overturn it, and a trial count. Then the system re-judges its own past signals when they expire.

> **What this is not.** Firefly is a research and risk-monitoring base, not a profit engine. It has **no live trading**, and its 12-year walk-forward simulation **underperformed buy-and-hold on return** (see below). It does not constitute investment advice. Data are shown with the date they were measured.

[中文说明](README.zh-CN.md)

## Why it is different: a public conclusion registry

```text
Proven (positive)   ███████     7   e.g. [S1] avoid_watch carries real relative-weakness info (p=0.001, replicated 3x)
Proven (negative)   ████        4   e.g. [S2] a daily on/off switch does not beat buy-and-hold (whipsaw costs dominate)
Candidate (edge)    ███         3   e.g. [S3] month-end effect after Bonferroni (p=0.058)
Directional         ██          2   e.g. [S8] avoid = crash detector (5/5 early flags in the 2015 crash segment)
Descriptive         █           1   [S16] regime gating behaves like insurance
```

Counts above are taken from the registry table in this README (13 entries, 2026-12-14). The full registry, with counter-arguments and overturning observations for every entry, is in [METHODS.md](METHODS.md).

Of the GitHub repositories tagged `backtest-overfitting` that we could find (about 25 as of 2026-12-14), several provide Deflated Sharpe, PBO or hypothesis ledgers. None we found combines (a) a public registry that keeps negative results, (b) A-share-specific constraints in the data and matching layers (T+1, limit-up/limit-down, delisted-stock archives), and (c) an automatic re-judging of expired signals. If you know of one, please open an issue; we will cite it here.

### Grading, upgraded from bookkeeping to probability

- **CSCV-PBO** (`astock_monitor/cscv_pbo.py`, needs numpy — part of the `research` extra): the strategy family [S15]–[S17] has **PBO = 0.503**, close to the pure-noise baseline. "Picking the best-looking member of the family" is indistinguishable from random, confirmed by exact enumeration of 12,870 splits ([S22]).
- **SOP step 9**: the PBO grade is part of the single-factor research SOP. Pre-registered thresholds: ≤ 0.2 robust / 0.2–0.5 read conservatively / > 0.5 raises confidence in a negative conclusion.
- **Minimal Gaussian HMM** (`astock_monitor/hmm_regime.py`, needs numpy — `research` extra): forward-backward with scaling, Baum-Welch EM, Viterbi; two-state recovery 99% on synthetic data. Trial window on the full lake is pending.

## The headline result is a negative one

12-year walk-forward simulation, 2014–2026:

| | Firefly (follow signals) | CSI 300 buy-and-hold |
|---|---|---|
| Annualised return | **−1.1%** | +4.3% |
| Max drawdown | **−28.8%** | −71.6% |

The system did not beat buy-and-hold. The drawdown differs by **42.8 percentage points**. We publish both numbers because the registry rule applies to the project itself.

## How trials are counted, and how the DSR is checked

Every hypothesis test and every strategy variant tried in the research log is added to a per-conclusion trial count (the "DSR count" in the registry). That count feeds `astock_monitor/dsr.py`, a pure-standard-library implementation (no numpy) of the Probabilistic Sharpe Ratio and the Deflated Sharpe Ratio (Bailey & López de Prado 2014).

**Cross-check (2026-12-14):** the same inputs were run through this module, skfolio 1.17, oos-lab 0.4.0 and an independently written implementation from the maintainer's sibling project (csqaq-monitor). Worst absolute difference across five cases spanning DSR 0.07–0.95 was **2.4e-5**; the residual comes from biased vs. unbiased skew/kurtosis estimators (we use the biased sample-moment form; whether it matches the authors' reference code was not verified). Reproduce with `python scripts/verify/verify_dsr_crosscheck.py` (the two reference libraries are optional and not runtime dependencies).

**Multiple testing across the registry:** `astock_monitor/multiple.py` (also pure standard library) turns each DSR into a p-value (`1 − DSR`) and applies Benjamini–Hochberg (1995) step-up FDR control at a chosen q, with the monotone (step-up) correction of the adjusted q-values; Bonferroni is included as the conservative bound. **Cross-check (2026-12-14):** against the sibling project's independent BH implementation on 5,000 random p-value vectors, the reject/keep decisions agreed in **all 5,000**; the adjusted q-values differed in 94.0% of cases (max 0.687) because that implementation omits the monotone correction. Reproduce with `python scripts/verify/verify_fdr_crosscheck.py` (only runs where the sibling repo is present locally). Not yet wired into the decision brief or the CLI: it is a tested library module only, and the registry's own Bonferroni figures were computed by hand.

**Still a gap:** the trial count for each registered conclusion is kept by hand. If trials were under-counted, the DSR is overstated. A calibration study (size / power under known nulls) is the next step.

## Quick start

**Dependencies, stated precisely** (machine-checked by `scripts/check_contract.py`, see [CONSTRAINTS.md](CONSTRAINTS.md)): `pip install` pulls in nothing (`dependencies = []`). Everything except the 7 modules named below — the CLI, the store, the calendar, the decision brief, the DSR — is pure standard library. Those 7 research/portfolio modules (`candidates`, `cscv_pbo`, `financials`, `hmm_regime`, `portfolio`, `ridge_selector`, `rmt_cov`) import numpy / pandas / scikit-learn at module level and need the `research` extra.

```bash
git clone https://github.com/Elysia60/firefly-quant.git
cd firefly-quant
pip install -e ".[research]"       # core alone: pip install -e .   (adds the `firefly` command)
python -m pytest tests/ -q         # 377 tests, offline, no market data; all green with the research extra
python scripts/check_contract.py   # README promises vs reality; exit 0 = honest (see CONSTRAINTS.md)
python -m astock_monitor.cli doctor
```

With **pytest only** (no `research` extra), measured 2026-12-14 in a fresh venv, of 355 collected tests (22 more live in modules that are skipped whole by `importorskip` and are not collected): **302 pass, 53 skipped, 0 fail, 0 error**. Every skip is dependency-gated (`@unittest.skipUnless(have(...))` or `pytest.importorskip`) and reported as skipped, never as passed; with the `research` extra installed all 377 run. The suite never touches the network either way.

Running the full daily pipeline needs a local data lake, which is **not included** in the repository (size and redistribution reasons). `python -m astock_monitor.cli backfill` builds it from the CNEquity TDX source; `configs/cnequity.toml` holds the local path and is git-ignored. The end-to-end chain (doctor → signal → judge → candidates → brief) takes **126.6 s** on the maintainer's machine with the lake in place.

## Decision chain

```text
collect-daily → signal (v3, leak-free: decisions use data up to yesterday only)
  → regime (three votes, two needed) → forecast-judge (T+5 / T+20 trading-day windows)
  → candidates (LightGBM, 5 seeds) → position (smallest of three constraints)
  → circuit-breaker (can only lower exposure) → decision-brief → morning-screen
```

A-share specifics handled in code: a trading calendar cross-checked against a second source (2,952 days, zero disagreement), a limit-up/limit-down validation layer with decimal rounding to the cent (15 tests), and a data lake that **includes delisted stocks** to close survivorship bias (11,709,009 rows / 5,838 symbols / 2,930 days as of 2026-11-23).

## Registered conclusions (summary)

| ID | Conclusion | Status |
|---|---|---|
| [S1] | `avoid_watch` carries real relative-weakness information (p=0.001, 3x replication; neutral/bear regimes) | Proven |
| [S2] | A daily on/off switch does not beat buy-and-hold (whipsaw costs dominate) | Proven (negative) |
| [S3] | Month-end effect candidate (0.058 after Bonferroni) | Candidate (edge) |
| [S4] | meta-labeling V0 has no discriminative power | Proven (negative) |
| [S7] | LightGBM 13-factor composite IC +0.056 (Newey-West t=2.12) | Candidate (edge) |
| [S8] | `avoid` acts as a crash detector (5/5 flagged early in 2015) | Directional |
| [S9] | ERP percentile conditions `avoid` reliability (trust when ERP < 50%) | Proven (interaction) |
| [S12] | `avoid` leads regime flips to bear by 23–30 days (5/5) | Directional |
| [S13] | 30-day margin-financing slope leads market direction | Proven (descriptive) |
| [S15] | TopK full rebalancing is not harvestable (in-band retention = conservation) | Proven (negative) |
| [S16] | Regime gating behaves like insurance (B ≥ A) | Descriptive |
| [S17] | Volatility overlay is ineffective at a 20-day granularity | Proven (negative) |
| [S18] | Margin-financing slope acceleration (non-overlapping t=2.398) | Candidate |

## How it compares in its niche

| | Firefly | Tokio-ai | oos-lab | cpz-quant | quant-research-os |
|---|---|---|---|---|---|
| Public registry keeping negative results | ✅ | — | — | — | ✅ (append-only hypotheses) |
| DSR / PSR | ✅ (cross-checked) | ✅ | ✅ | ✅ | ✅ |
| PBO / CSCV | ✅ | ✅ | ✅ | ✅ | ✅ |
| A-share constraints (T+1, limits, delisted archive) | ✅ | ❌ | ❌ | ❌ | ❌ |
| Daily decision brief + self re-judging | ✅ | — | — | — | — |
| Runtime dependencies | zero | — | numpy, scipy | many | — |

Sources: each repository's README, read on 2026-12-14. "—" means not checked or not advertised, not "absent".

## Who built this, and how

Firefly is maintained by a **marketing graduate who is not a programmer**, with AI coding assistants doing the implementation under a written discipline: every bug fix ships with a test, numbers are defined once in `METHODS.md`, and any claim without a reproducible check is not written down. [PROJECT_BOOK.md](PROJECT_BOOK.md) is the complete project record; [PROVENANCE.md](PROVENANCE.md) lists the official source.

## License

CC BY-NC-SA 4.0: use and adapt with attribution, non-commercial, share alike. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

## Related

The companion project [csqaq-monitor](https://github.com/Elysia60/csqaq-monitor) applies the same data and grading discipline to the CS2 skin market.
