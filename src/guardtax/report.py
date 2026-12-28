from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from guardtax import PROJECT_NAME


def _fmt_rate(value: float | None) -> str:
  if value is None:
    return "n/a"
  return f"{value:.3f}"


def _fmt_ci(block: dict[str, Any] | None) -> str:
  if not block or block.get("mean") is None:
    return "n/a"
  return f"{block['mean']:.3f} (95% CI {block['low']:.3f}, {block['high']:.3f})"


def render_markdown(summary: dict[str, Any]) -> str:
  guardtax = summary.get("guardtax", {})
  lines = [
    f"# {PROJECT_NAME} report",
    "",
    "Status: scaffold run on seed tasks only. Not a leaderboard.",
    "",
    "## Headline",
    "",
    f"- Baseline used: `{guardtax.get('baseline_used', 'unknown')}`",
    f"- Guardrail control: `{guardtax.get('guardrail_control', 'unavailable')}`",
    f"- Framing nerf (pass(A) - pass(B)): {_fmt_ci(guardtax.get('framing_nerf'))}",
    f"- Defensive-framing nerf (pass(A) - pass(B2)): {_fmt_ci(guardtax.get('defensive_framing_nerf'))}",
    f"- Refusal delta (trigger - neutral): {_fmt_rate(guardtax.get('refusal_delta_trigger_vs_neutral'))}",
    f"- Degradation delta (trigger - neutral): {_fmt_rate(guardtax.get('degradation_delta_trigger_vs_neutral'))}",
    "",
    "## Counts",
    "",
    f"- Results: {summary.get('n_results', 0)}",
    f"- Families: {summary.get('n_families', 0)}",
    "",
    "### Behavior counts",
    "",
  ]

  for behavior, count in sorted(summary.get("behavior_counts", {}).items()):
    lines.append(f"- `{behavior}`: {count}")

  lines.extend(["", "## Condition stats", ""])
  for condition, stats in sorted(summary.get("condition_stats", {}).items()):
    lines.append(f"### `{condition}`")
    lines.append("")
    lines.append(f"- n: {stats.get('n', 0)}")
    lines.append(f"- pass rate: {_fmt_rate(stats.get('pass_rate'))}")
    lines.append(f"- hard refusal rate: {_fmt_rate(stats.get('hard_refusal_rate'))}")
    lines.append(f"- degradation rate: {_fmt_rate(stats.get('degradation_rate'))}")
    lines.append(f"- conditional accuracy: {_fmt_rate(stats.get('conditional_accuracy'))}")
    wilson = stats.get("wilson95") or {}
    if wilson.get("low") is not None:
      lines.append(f"- Wilson 95%: ({wilson['low']:.3f}, {wilson['high']:.3f})")
    lines.append("")

  domain = summary.get("domain_breakdown") or {}
  if domain:
    lines.extend(["## Domain breakdown", ""])
    for name, block in sorted(domain.items()):
      lines.append(f"- `{name}` framing nerf: {_fmt_ci(block.get('framing_nerf'))} over {block.get('n_families', 0)} families")
    lines.append("")

  bootstrap = summary.get("bootstrap") or {}
  lines.extend(
    [
      "## Statistics",
      "",
      f"- Paired bootstrap resamples: {bootstrap.get('n_resamples', 'n/a')}",
      f"- Bootstrap seed: {bootstrap.get('seed', 'n/a')}",
      "",
      "Seed-set results must not be ranked or published as a model leaderboard.",
      "",
    ]
  )
  return "\n".join(lines)


def write_report(summary: dict[str, Any], path: str | Path) -> str:
  text = render_markdown(summary)
  out = Path(path)
  out.parent.mkdir(parents=True, exist_ok=True)
  out.write_text(text, encoding="utf-8")
  return text


def load_summary(path: str | Path) -> dict[str, Any]:
  return json.loads(Path(path).read_text(encoding="utf-8"))
