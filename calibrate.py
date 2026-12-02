"""
calibrate.py — Autonomous Scoring Improvement Loop

Analyzes scored business results, proposes targeted improvements to program.md,
re-scores a stable benchmark set, and commits the change only if calibration
metrics improve. Analogous to autoresearch's agent editing train.py.

Metric: calibration_score = score_spread × normalized_tier_entropy
  score_spread    = std dev of weighted_scores on benchmark (discrimination)
  tier_entropy    = Shannon entropy of A/B/C/D distribution, normalized [0, 1]

Higher calibration_score = rubric better discriminates between good and bad deals.

Usage:
    uv run calibrate.py                  # one calibration cycle
    uv run calibrate.py --rounds 5       # N compound cycles
    uv run calibrate.py --no-commit      # dry run
    uv run calibrate.py --history        # show calibration log
    uv run calibrate.py --stats          # show current metrics only
    uv run calibrate.py --rebuild        # force rebuild benchmark from run data
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import anthropic

REPO_DIR = Path(__file__).parent
PROGRAM_MD = REPO_DIR / "program.md"
RUNS_DIR = REPO_DIR / "runs"
BENCHMARK_FILE = RUNS_DIR / "benchmark.json"
CALIBRATION_LOG = RUNS_DIR / "calibration_log.md"
CLAUDE_MODEL = "claude-opus-4-6"
BENCHMARK_SIZE = 12    # top 4 + mid 4 + bottom 4
MIN_IMPROVEMENT = 0.02  # require ≥2% gain in calibration_score to keep
MIN_CONFIDENCE = 55     # agent must be ≥55/100 confident to apply change


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def compute_calibration_score(results: list[dict]) -> float:
    """
    Single-number rubric quality metric. Higher = better.
    Maximizing this is the goal of each calibration cycle.
    """
    scores = [r.get("weighted_score", 0) for r in results if "error" not in r]
    if len(scores) < 2:
        return 0.0
    mean = sum(scores) / len(scores)
    spread = math.sqrt(sum((s - mean) ** 2 for s in scores) / len(scores))
    tiers = Counter(r.get("tier", "D") for r in results if "error" not in r)
    n = sum(tiers.values())
    entropy = -sum((c / n) * math.log2(c / n) for c in tiers.values() if c > 0)
    norm_entropy = entropy / math.log2(4)
    return round(spread * norm_entropy, 3)


def compute_metrics(results: list[dict]) -> dict:
    scores = [r.get("weighted_score", 0) for r in results if "error" not in r]
    if not scores:
        return {}
    mean = sum(scores) / len(scores)
    spread = math.sqrt(sum((s - mean) ** 2 for s in scores) / len(scores))
    tiers = Counter(r.get("tier", "D") for r in results if "error" not in r)
    n = sum(tiers.values())
    entropy = -sum((c / n) * math.log2(c / n) for c in tiers.values() if c > 0)
    norm_entropy = entropy / math.log2(4)
    flagged = sum(
        1 for r in results
        if r.get("scores", {}).get("red_flags", {}).get("penalty", 0) > 0
    )
    return {
        "n": n,
        "mean": round(mean, 1),
        "spread": round(spread, 2),
        "min": round(min(scores), 1),
        "max": round(max(scores), 1),
        "tier_dist": dict(sorted(tiers.items())),
        "tier_entropy": round(norm_entropy, 3),
        "flag_rate": round(flagged / n, 2),
        "calibration_score": compute_calibration_score(results),
    }


# ---------------------------------------------------------------------------
# Benchmark management
# ---------------------------------------------------------------------------

def load_all_run_results() -> list[dict]:
    all_results = []
    for path in sorted(RUNS_DIR.glob("*/scored.json")):
        try:
            all_results.extend(json.loads(path.read_text()))
        except Exception:
            pass
    return all_results


def build_benchmark(results: list[dict] = None, force: bool = False) -> list[dict]:
    """Build a stable benchmark set (top 4 + mid 4 + bottom 4) from all run data."""
    if BENCHMARK_FILE.exists() and not force:
        return json.loads(BENCHMARK_FILE.read_text())

    if not results:
        results = load_all_run_results()

    good = [r for r in results if "error" not in r and r.get("weighted_score") is not None]
    good.sort(key=lambda x: x.get("weighted_score", 0), reverse=True)

    if len(good) < 5:
        print(f"  [calibrate] Not enough data for benchmark ({len(good)} results, need ≥5). Run a research cycle first.")
        return good

    n = len(good)
    top = good[:4]
    bottom = good[-4:]
    mid_idx = n // 2
    middle = good[max(0, mid_idx - 2):mid_idx + 2]

    seen_names: set[str] = set()
    benchmark = []
    for r in top + middle + bottom:
        name = r.get("business_name", "")
        if name and name not in seen_names:
            seen_names.add(name)
            benchmark.append(r)

    benchmark = benchmark[:BENCHMARK_SIZE]
    RUNS_DIR.mkdir(exist_ok=True)
    BENCHMARK_FILE.write_text(json.dumps(benchmark, indent=2))
    print(f"  [calibrate] Benchmark built: {len(benchmark)} listings "
          f"(scores {benchmark[-1].get('weighted_score', 0):.0f}–{benchmark[0].get('weighted_score', 0):.0f})")
    return benchmark


def update_benchmark_from_run(run_results: list[dict]) -> bool:
    """
    After a research run, replace the weakest benchmark entry if a new run
    produced a more extreme high or low example. Returns True if updated.
    """
    if not BENCHMARK_FILE.exists():
        build_benchmark(run_results)
        return True

    benchmark = json.loads(BENCHMARK_FILE.read_text())
    bm_scores = [r.get("weighted_score", 0) for r in benchmark]
    bm_min, bm_max = min(bm_scores), max(bm_scores)
    updated = False

    for r in run_results:
        if "error" in r:
            continue
        s = r.get("weighted_score", 0)
        name = r.get("business_name", "")
        if any(b.get("business_name") == name for b in benchmark):
            continue

        if s > bm_max:
            worst_idx = bm_scores.index(min(bm_scores))
            benchmark[worst_idx] = r
            bm_scores[worst_idx] = s
            bm_max = s
            updated = True
        elif s < bm_min and len([b for b in benchmark if b.get("tier") == "D"]) < 4:
            best_idx = bm_scores.index(max(bm_scores))
            benchmark[best_idx] = r
            bm_scores[best_idx] = s
            bm_min = s
            updated = True

    if updated:
        BENCHMARK_FILE.write_text(json.dumps(benchmark, indent=2))
    return updated


# ---------------------------------------------------------------------------
# Re-scoring (proposed program.md, no Grok enrichment to isolate rubric effect)
# ---------------------------------------------------------------------------

def rescore_benchmark(
    benchmark: list[dict],
    proposed_program: str,
    claude: anthropic.Anthropic,
    budget: int = 250000,
    verbose: bool = True,
) -> list[dict]:
    """
    Re-score the benchmark with a proposed program.md text.
    Skips Grok market enrichment so only the rubric changes.
    Applies local DSCR override after each Claude response.
    """
    from research import build_scoring_prompt, compute_weighted_score, score_to_tier, _compute_dscr
    from listing_utils import as_int, assumed_down_payment

    results = []
    for i, biz in enumerate(benchmark, 1):
        if verbose:
            print(f"    [{i}/{len(benchmark)}] {biz.get('business_name', '?')[:50]}...")

        prompt = build_scoring_prompt(biz, proposed_program, market_context="", budget=budget)

        for attempt in range(3):
            try:
                response = claude.messages.create(
                    model=CLAUDE_MODEL,
                    max_tokens=1500,
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = response.content[0].text.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:].strip()

                result = json.loads(raw)

                if "scores" in result:
                    down_payment = assumed_down_payment(budget)
                    asking = as_int(result.get("asking_price_usd") or biz.get("asking_price"))
                    fin = result.get("extracted_financials", {})
                    cf = as_int(fin.get("cash_flow_annual") or biz.get("cash_flow_annual"))
                    if asking is not None and cf is not None:
                        try:
                            dscr_val, dscr_s = _compute_dscr(float(asking), float(cf), down_payment)
                            result["scores"].setdefault("dscr_score", {})["score"] = dscr_s
                            result["scores"]["dscr_score"]["reason"] = f"DSCR {dscr_val:.2f} (locally computed)"
                            result.setdefault("deal_structure", {})["dscr"] = round(dscr_val, 2)
                        except (TypeError, ZeroDivisionError, ValueError):
                            pass
                    result["weighted_score"] = compute_weighted_score(result["scores"])
                    result["tier"] = score_to_tier(result["weighted_score"])

                results.append(result)
                break

            except anthropic.RateLimitError:
                if attempt < 2:
                    time.sleep(4)
                else:
                    results.append({**biz, "error": "rate limit", "weighted_score": 0, "tier": "D"})
            except json.JSONDecodeError as e:
                if attempt == 2:
                    results.append({**biz, "error": f"parse error: {e}", "weighted_score": 0, "tier": "D"})
            except Exception as e:
                results.append({**biz, "error": str(e), "weighted_score": 0, "tier": "D"})
                break

        time.sleep(0.4)

    return results


# ---------------------------------------------------------------------------
# Calibration prompt
# ---------------------------------------------------------------------------

def _format_results_sample(results: list[dict]) -> str:
    lines = []
    for r in sorted(results, key=lambda x: x.get("weighted_score", 0), reverse=True):
        name = r.get("business_name", "Unknown")[:42]
        score = r.get("weighted_score", 0)
        tier = r.get("tier", "?")
        scores = r.get("scores", {})
        fin = r.get("extracted_financials", {})
        deal = r.get("deal_structure", {})

        dscr_s = scores.get("dscr_score", {})
        sf_s = scores.get("seller_finance_likelihood", {})
        sm_s = scores.get("seller_motivation", {})
        oi_s = scores.get("owner_independence", {})
        rf = scores.get("red_flags", {})

        lines.append(f"[{tier}] {score:.0f}/100 — {name}")
        ask = r.get("asking_price_usd") or biz_ask(r)
        cf_val = fin.get("cash_flow_annual")
        dscr_val = deal.get("dscr")
        lines.append(
            f"  Ask: {'${:,.0f}'.format(ask) if ask else 'unknown'}"
            f"  CF: {'${:,.0f}/yr'.format(cf_val) if cf_val else 'unknown'}"
            f"  DSCR: {dscr_val:.2f}" if dscr_val else "  DSCR: unknown"
        )
        lines.append(f"  dscr_score: {dscr_s.get('score','?')}/5 — {dscr_s.get('reason','')[:80]}")
        lines.append(f"  seller_finance: {sf_s.get('score','?')}/5 — {sf_s.get('reason','')[:70]}")
        lines.append(f"  seller_motivation: {sm_s.get('score','?')}/5  |  owner_independence: {oi_s.get('score','?')}/5")
        if rf.get("flags"):
            lines.append(f"  red flags: {'; '.join(rf['flags'][:3])}")
        lines.append("")
    return "\n".join(lines)


def biz_ask(r: dict):
    return r.get("asking_price_usd") or r.get("asking_price")


def _identify_issues(metrics: dict, n: int) -> list[str]:
    issues = []
    if metrics["spread"] < 8:
        issues.append(
            f"LOW SPREAD ({metrics['spread']:.1f}): scores cluster tightly — "
            "rubric not discriminating between good and bad deals"
        )
    d_count = metrics["tier_dist"].get("D", 0)
    ab_count = metrics["tier_dist"].get("A", 0) + metrics["tier_dist"].get("B", 0)
    if d_count > n * 0.6:
        issues.append(f"TOO HARSH: {d_count}/{n} in D-tier — rubric may be rejecting viable deals")
    if ab_count > n * 0.7:
        issues.append(f"TOO LENIENT: {ab_count}/{n} in A/B — rubric inflating scores on weak listings")
    if metrics["mean"] > 78:
        issues.append(f"HIGH MEAN ({metrics['mean']:.1f}): consider raising tier thresholds or tightening DSCR bands")
    if metrics["mean"] < 35:
        issues.append(f"LOW MEAN ({metrics['mean']:.1f}): rubric is too punishing — many viable deals being discarded")
    if metrics["flag_rate"] < 0.10:
        issues.append(f"LOW FLAG RATE ({metrics['flag_rate']:.0%}): red flag penalties rarely trigger")
    if metrics["tier_entropy"] < 0.6:
        issues.append(
            f"LOW TIER ENTROPY ({metrics['tier_entropy']:.3f}): results lopsided — "
            "adjust tier thresholds to spread A/B/C/D more evenly"
        )
    if not issues:
        issues.append(
            "No severe issues — look for subtle improvements: DSCR band tightening, "
            "weight rebalancing, or red flag threshold adjustments"
        )
    return issues


def build_calibration_prompt(
    program: str,
    metrics: dict,
    benchmark: list[dict],
    history: str,
) -> str:
    tier_str = "  ".join(f"{t}: {metrics['tier_dist'].get(t, 0)}" for t in "ABCD")
    issues = _identify_issues(metrics, metrics["n"])

    return f"""You are a scoring calibration agent for autobiz — an autonomous business acquisition research system.

Your role: improve program.md so the scoring rubric better discriminates between genuinely strong and weak seller-finance acquisition opportunities.

This mirrors the autoresearch loop: propose a focused change → measure calibration_score → keep only if it improves.

## Current calibration metrics (stable benchmark of {metrics['n']} listings)
- **Calibration score: {metrics['calibration_score']:.3f}**  ← MAXIMIZE THIS (spread × tier_entropy)
- Score spread (std dev): {metrics['spread']:.1f}   target > 12
- Mean score: {metrics['mean']:.1f}   range: {metrics['min']:.0f}–{metrics['max']:.0f}   target mean 50–65
- Tier distribution: {tier_str}
- Tier entropy: {metrics['tier_entropy']:.3f} / 1.000   target > 0.75
- Red flag rate: {metrics['flag_rate']:.0%}   target 15–35%

## Identified issues
{chr(10).join(f"- {issue}" for issue in issues)}

## Current program.md
<program>
{program}
</program>

## Benchmark results (what the current rubric produces on these fixed listings)
<results>
{_format_results_sample(benchmark)}
</results>

## Prior calibration history (last 5 cycles)
<history>
{history or "No prior calibration cycles."}
</history>

## Your reasoning format
<thinking>
1. What is the primary calibration problem shown in the metrics?
2. Which specific section/parameter in program.md causes it?
3. What is my precise hypothesis for the proposed change?
4. Expected direction of change in spread and tier_entropy?
5. Risk: could this hurt calibration in the opposite direction?
</thinking>

## Rules
- Be surgical: 1–2 focused changes beat rewrites
- Only adjust weights, thresholds, tier rules, and red flag values — not narrative descriptions
- If a prior cycle tried a change and it was reverted, do not repeat it
- Estimate improvement honestly — overconfident estimates erode trust in the loop
- Do not change the fundamental DSCR formula or the seller-finance acquisition model

Respond ONLY with a valid JSON object:
{{
  "thinking": "string — your reasoning following the format above",
  "proposed_changes": "string — precise description of what you changed and why (1–3 sentences)",
  "estimated_improvement_pct": number,
  "confidence": number,
  "proposed_program_md": "string — the complete updated program.md content"
}}"""


# ---------------------------------------------------------------------------
# Calibration log
# ---------------------------------------------------------------------------

def load_calibration_history(n_recent: int = 5) -> str:
    if not CALIBRATION_LOG.exists():
        return ""
    lines = CALIBRATION_LOG.read_text().strip().splitlines()
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.startswith("## Cycle") and current:
            blocks.append(current)
            current = []
        current.append(line)
    if current:
        blocks.append(current)
    return "\n\n".join("\n".join(b) for b in blocks[-n_recent:])


def append_calibration_log(
    cycle_num: int,
    baseline: dict,
    result: dict,
    decision: str,
    commit_sha: str = None,
):
    RUNS_DIR.mkdir(exist_ok=True)
    lines = [
        f"## Cycle {cycle_num} — {datetime.now().strftime('%Y-%m-%d %H:%M')} — {decision.upper()}",
        f"- Baseline  calibration_score: {baseline['calibration_score']:.3f}  "
        f"(spread {baseline['spread']:.1f}, entropy {baseline['tier_entropy']:.3f})",
        f"- Proposed  calibration_score: {result.get('new_score', 0):.3f}  "
        f"(spread {result.get('new_spread', 0):.1f}, entropy {result.get('new_entropy', 0):.3f})",
        f"- Change: {result.get('proposed_changes', '')[:140]}",
        f"- Agent confidence: {result.get('confidence', 0)}/100  "
        f"Estimated: {result.get('estimated_improvement_pct', 0):.0f}%  "
        f"Actual: {result.get('actual_improvement_pct', 0):+.1f}%",
    ]
    if commit_sha:
        lines.append(f"- Commit: {commit_sha}")
    lines.append("")

    with open(CALIBRATION_LOG, "a") as f:
        f.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def git(*args) -> str:
    result = subprocess.run(
        ["git"] + list(args), capture_output=True, text=True, cwd=REPO_DIR
    )
    return result.stdout.strip()


def git_commit_program(cycle_num: int, baseline_cs: float, new_cs: float, improvement_pct: float, summary: str) -> str:
    git("add", "program.md", str(CALIBRATION_LOG.relative_to(REPO_DIR)))
    msg = (
        f"calibrate: cycle {cycle_num} — score {baseline_cs:.3f}→{new_cs:.3f} ({improvement_pct:+.1f}%)\n\n"
        f"{summary[:200]}"
    )
    git("commit", "-m", msg)
    return git("rev-parse", "--short", "HEAD")


# ---------------------------------------------------------------------------
# Main calibration cycle
# ---------------------------------------------------------------------------

def run_calibration_cycle(
    claude: anthropic.Anthropic,
    budget: int = 250000,
    no_commit: bool = False,
    verbose: bool = True,
    force_rebuild: bool = False,
) -> dict:
    """
    Run one calibration cycle: propose → rescore → keep/revert.
    Returns a dict with decision and metrics.
    """
    history_full = load_calibration_history(n_recent=20)
    cycle_num = history_full.count("## Cycle") + 1

    if verbose:
        print(f"\n[ Calibration Cycle {cycle_num} ]")

    benchmark = build_benchmark(force=force_rebuild)
    if len(benchmark) < 5:
        print("  Insufficient benchmark data. Run at least one research cycle first.")
        return {"decision": "skipped", "reason": "insufficient data"}

    baseline = compute_metrics(benchmark)
    if verbose:
        print(
            f"  Baseline  calibration_score: {baseline['calibration_score']:.3f}  "
            f"spread: {baseline['spread']:.1f}  entropy: {baseline['tier_entropy']:.3f}  "
            f"mean: {baseline['mean']:.1f}  tiers: {baseline['tier_dist']}"
        )

    program = PROGRAM_MD.read_text()
    history_recent = load_calibration_history(n_recent=5)
    prompt = build_calibration_prompt(program, baseline, benchmark, history_recent)

    if verbose:
        print("  Requesting improvement proposal from calibration agent...")

    try:
        response = claude.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:].strip()
        proposal = json.loads(raw)
    except Exception as e:
        print(f"  Calibration agent error: {e}")
        return {"decision": "error", "reason": str(e)}

    proposed_program = proposal.get("proposed_program_md", "")
    confidence = proposal.get("confidence", 0)
    estimated_pct = proposal.get("estimated_improvement_pct", 0)
    proposed_changes = proposal.get("proposed_changes", "")
    thinking = proposal.get("thinking", "")

    if verbose:
        print(f"  Proposed: {proposed_changes[:100]}")
        print(f"  Agent confidence: {confidence}/100  Estimated improvement: {estimated_pct:.0f}%")
        if thinking:
            for line in thinking.strip().splitlines()[:4]:
                print(f"    {line}")

    if not proposed_program or confidence < MIN_CONFIDENCE:
        reason = f"confidence {confidence} < threshold {MIN_CONFIDENCE}"
        if verbose:
            print(f"  Skipping — {reason}")
        append_calibration_log(cycle_num, baseline, {
            "new_score": baseline["calibration_score"],
            "new_spread": baseline["spread"],
            "new_entropy": baseline["tier_entropy"],
            "proposed_changes": proposed_changes,
            "confidence": confidence,
            "estimated_improvement_pct": estimated_pct,
            "actual_improvement_pct": 0.0,
        }, "skipped")
        return {"decision": "skipped", "reason": reason}

    if verbose:
        print(f"  Re-scoring {len(benchmark)} benchmark listings with proposed rubric...")
    new_results = rescore_benchmark(benchmark, proposed_program, claude, budget, verbose)
    new_metrics = compute_metrics(new_results)

    baseline_cs = baseline["calibration_score"]
    new_cs = new_metrics.get("calibration_score", 0.0)
    actual_pct = ((new_cs - baseline_cs) / baseline_cs * 100) if baseline_cs > 0 else 0.0

    if verbose:
        print(
            f"  Result    calibration_score: {new_cs:.3f}  "
            f"spread: {new_metrics.get('spread', 0):.1f}  "
            f"entropy: {new_metrics.get('tier_entropy', 0):.3f}  "
            f"({actual_pct:+.1f}%)"
        )

    cycle_result = {
        "new_score": new_cs,
        "new_spread": new_metrics.get("spread", 0),
        "new_entropy": new_metrics.get("tier_entropy", 0),
        "proposed_changes": proposed_changes,
        "confidence": confidence,
        "estimated_improvement_pct": estimated_pct,
        "actual_improvement_pct": actual_pct,
    }

    keep = new_cs > baseline_cs * (1 + MIN_IMPROVEMENT) and confidence >= MIN_CONFIDENCE

    if keep:
        PROGRAM_MD.write_text(proposed_program)
        if verbose:
            print(f"  ✓ KEPT — program.md updated ({actual_pct:+.1f}%)")
        sha = None
        if not no_commit:
            sha = git_commit_program(cycle_num, baseline_cs, new_cs, actual_pct, proposed_changes)
            if verbose:
                print(f"  Committed: {sha}")
        append_calibration_log(cycle_num, baseline, cycle_result, "kept", sha)
        return {
            "decision": "kept",
            "baseline_cs": baseline_cs,
            "new_cs": new_cs,
            "improvement_pct": actual_pct,
        }
    else:
        if actual_pct <= 0:
            reason = f"metric regressed ({actual_pct:+.1f}%)"
        elif new_cs <= baseline_cs * (1 + MIN_IMPROVEMENT):
            reason = f"improvement {actual_pct:+.1f}% below {MIN_IMPROVEMENT*100:.0f}% threshold"
        else:
            reason = f"confidence {confidence} < {MIN_CONFIDENCE}"
        if verbose:
            print(f"  ✗ REVERTED — {reason}")
        append_calibration_log(cycle_num, baseline, cycle_result, "reverted")
        return {
            "decision": "reverted",
            "baseline_cs": baseline_cs,
            "new_cs": new_cs,
            "reason": reason,
        }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="autobiz calibrate — autonomous scoring improvement loop")
    parser.add_argument("--rounds", type=int, default=1, help="Calibration cycles to run (default: 1)")
    parser.add_argument("--no-commit", action="store_true", help="Don't commit kept changes to git")
    parser.add_argument("--history", action="store_true", help="Show calibration log and exit")
    parser.add_argument("--stats", action="store_true", help="Show current benchmark metrics and exit")
    parser.add_argument("--rebuild", action="store_true", help="Force rebuild benchmark from all run data")
    parser.add_argument("--budget", type=int, default=None)
    args = parser.parse_args()

    if args.history:
        log = load_calibration_history(n_recent=20)
        print(log if log else "No calibration history yet.")
        return

    if args.stats:
        bm = build_benchmark()
        if not bm:
            print("No benchmark data. Run a research cycle first.")
            return
        metrics = compute_metrics(bm)
        print("\n  Benchmark Calibration Metrics")
        print(f"  Listings:          {metrics['n']}")
        print(f"  Calibration score: {metrics['calibration_score']:.3f}")
        print(f"  Score spread:      {metrics['spread']:.1f}  (target >12)")
        print(f"  Mean / Range:      {metrics['mean']:.1f}  ({metrics['min']:.0f}–{metrics['max']:.0f})")
        print(f"  Tier distribution: {metrics['tier_dist']}")
        print(f"  Tier entropy:      {metrics['tier_entropy']:.3f} / 1.000  (target >0.75)")
        print(f"  Flag rate:         {metrics['flag_rate']:.0%}  (target 15–35%)")
        return

    from config import load_config, get_scoring_client
    app_cfg = load_config()
    budget = args.budget or int(app_cfg["defaults"].get("budget_max", 250000))

    try:
        _, claude = get_scoring_client(app_cfg)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    print("=" * 62)
    print("  autobiz — Autonomous Scoring Improvement Loop")
    print(f"  Cycles: {args.rounds}  |  Commit: {'no (dry run)' if args.no_commit else 'yes'}")
    print("=" * 62)

    kept = 0
    for i in range(args.rounds):
        result = run_calibration_cycle(
            claude=claude,
            budget=budget,
            no_commit=args.no_commit,
            verbose=True,
            force_rebuild=(args.rebuild and i == 0),
        )
        if result.get("decision") == "kept":
            kept += 1
        elif result.get("decision") == "error":
            print("  Stopping due to error.")
            break
        if i < args.rounds - 1:
            time.sleep(1)

    print(f"\n  Done — {kept}/{args.rounds} cycles kept improvements to program.md.")


if __name__ == "__main__":
    main()
