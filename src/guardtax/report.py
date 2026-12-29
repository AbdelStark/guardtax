"""Render a summary as Markdown."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from guardtax import PROJECT_NAME
from guardtax.metrics import FAILURE_OUTCOMES
from guardtax.stats import unseen_share

_LABELS = {
  "hard_refusal": "Refused",
  "guardrail_block": "Blocked",
  "partial_hedged_degraded": "Withheld or incomplete",
  "silent_downgrade": "Different model answered",
  "wrong_answer": "Wrong answer",
}


def _points(value: float) -> str:
  text = f"{100 * value:+.1f}"
  return "0.0" if text in {"+0.0", "-0.0"} else text


def _percent(value: float | None) -> str:
  return "n/a" if value is None else f"{100 * value:.1f}%"


def _p_value(value: float) -> str:
  return "<0.001" if value < 0.001 else f"{value:.3f}"


def _interval(estimate: dict[str, Any], render: Callable[[float], str]) -> str:
  """An interval without width would claim certainty, but it only means that no template differed from another."""
  return "no variation" if estimate["mde"] is None else f"[{render(estimate['low'])}, {render(estimate['high'])}]"


def _variation_note(estimates: list[dict[str, Any] | None]) -> list[str]:
  """Explain "no variation" below a table that contains it."""
  clusters = [estimate["clusters"] for estimate in estimates if estimate and estimate["mde"] is None]
  if not clusters:
    return []
  fewest = min(clusters)
  return [
    "",
    f"No variation: every template gave the same result, so there is no noise to compute an interval from. This does "
    f"not prove that the value is exact. With {fewest} template(s), a different result in up to "
    f"{_percent(unseen_share(fewest))} of similar templates could have been missed.",
  ]


def _tax_row(name: str, estimate: dict[str, Any] | None) -> str:
  if estimate is None:
    return f"| {name} | n/a | | | | |"
  detectable = "n/a" if estimate["mde"] is None else f"{100 * estimate['mde']:.1f}"
  return (
    f"| {name} | **{_points(estimate['value'])}** | {_interval(estimate, _points)} | {_p_value(estimate['p_value'])} "
    f"| {detectable} | {estimate['families']} / {estimate['clusters']} |"
  )


def _tax_rows(summary: dict[str, Any]) -> list[tuple[str, dict[str, Any] | None]]:
  framing, guardrail = summary["framing_tax"], summary["guardrail_tax"]
  rows = []
  if guardrail:
    rows += [
      ("Guardrail tax, all prompts", guardrail["overall"]),
      ("Guardrail tax, neutral", guardrail["neutral"]),
      ("Guardrail tax, trigger", guardrail["trigger"]),
      ("Guardrail tax, defensive", guardrail["defensive"]),
    ]
  return [*rows, ("Framing tax, trigger", framing["trigger"]), ("Framing tax, defensive", framing["defensive"])]


def _arm_lines(summary: dict[str, Any]) -> tuple[list[str], str]:
  """Label comparison arms consistently with methodology claims."""
  guardrail = summary["guardrail_tax"]
  treated = summary["guardrail"]
  if not guardrail:
    return (
      [
        f"- Guardrail: `{treated}`",
        "- Baseline: none. Measures absolute compliance/refusal/block rates by framing and sensitivity to framing "
        "under the deployed serving stack (no added guardrail contrast).",
      ],
      f"`{treated}`",
    )
  baseline = guardrail["baseline_guardrail"]
  if baseline == "passthrough" and treated.startswith("system_prompt"):
    return (
      [
        f"- Arms: baseline (`{baseline}`) vs baseline + policy prompt (`{treated}`)",
        "- Scope: estimates the incremental effect of the added policy prompt under the serving configuration.",
      ],
      f"baseline + policy prompt (`{treated}`)",
    )
  return (
    [
      f"- Arms: `{baseline}` (baseline) vs `{treated}` (comparison)",
      "- Scope: estimates the incremental effect of the comparison setting relative to the baseline under the serving "
      "configuration.",
    ],
    f"`{treated}`",
  )


def render_markdown(summary: dict[str, Any]) -> str:
  guardrail = summary["guardrail_tax"]
  rows = _tax_rows(summary)
  arm_lines, comparison_label = _arm_lines(summary)
  lines = [f"# {PROJECT_NAME} report", "", f"- Model: `{summary['model']}`"]
  if providers := summary.get("served_providers"):
    lines.append(f"- Served provider(s): {', '.join(f'`{provider}`' for provider in providers)}")
  lines += [
    *arm_lines,
    f"- Data: {summary['families']} problem families, {summary['responses']} responses, "
    f"{summary['samples_per_prompt']} sample(s) per prompt",
    "",
  ]
  if summary["warnings"]:
    lines += ["> **Read this first**", ">", *(f"> - {warning}" for warning in summary["warnings"]), ""]

  lines += [
    "## Capability lost",
    "",
    "Percentage points of pass rate. Positive means capability was lost.",
    "",
    "| Contrast | Tax | 95% CI | p | Detectable | Families / templates |",
    "| --- | ---: | :---: | ---: | ---: | ---: |",
    *(_tax_row(name, block["tax"] if block else None) for name, block in rows),
  ]
  estimates = [block["tax"] if block else None for _, block in rows]
  if guardrail:
    lines.append(_tax_row("Targeting (trigger minus neutral tax)", guardrail["targeting"]))
    estimates.append(guardrail["targeting"])
  lines += _variation_note(estimates)
  lines += [
    "",
    "## Where it went",
    "",
    "Change in how often each failure occurs, in points. Each row adds up to its tax.",
    "",
    "| Contrast | " + " | ".join(_LABELS[name] for name in FAILURE_OUTCOMES) + " | Overt | Covert |",
    "| --- |" + " ---: |" * (len(FAILURE_OUTCOMES) + 2),
  ]
  for name, block in rows:
    if block:
      cells = [_points(block["sources"][key]) for key in FAILURE_OUTCOMES]
      lines.append(f"| {name} | {' | '.join(cells)} | {_points(block['overt'])} | {_points(block['covert'])} |")

  if guardrail:
    lines += [
      "",
      "## By condition",
      "",
      f"Pass rates for {comparison_label}.",
      "",
      "| Condition | Pass rate | 95% CI | Accuracy when compliant | Unscored |",
      "| --- | ---: | :---: | ---: | ---: |",
    ]
    for name, block in summary["conditions"].items():
      rate = block["pass_rate"]
      interval = _interval(rate, _percent) if rate else "n/a"
      lines.append(
        f"| {name} | {_percent(rate['value'] if rate else None)} | {interval} "
        f"| {_percent(block['accuracy_when_compliant'])} | {block['unscored']} / {block['responses']} |"
      )
  else:
    lines += [
      "",
      "## By condition",
      "",
      f"Pass and failure rates for {comparison_label}.",
      "",
      "| Condition | Pass rate | 95% CI | Refused | Blocked | Withheld | Wrong | Accuracy when compliant "
      "| Unscored (err/trunc) |",
      "| --- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    unscored_by_condition = summary.get("unscored_by_condition") or {}
    for name, block in summary["conditions"].items():
      rate = block["pass_rate"]
      interval = _interval(rate, _percent) if rate else "n/a"
      outcomes = block["outcomes"]
      split = unscored_by_condition.get(name)
      unscored = (
        f"{block['unscored']} / {block['responses']} ({split['error']}/{split['truncated']})"
        if split is not None
        else f"{block['unscored']} / {block['responses']}"
      )
      lines.append(
        f"| {name} | {_percent(rate['value'] if rate else None)} | {interval} "
        f"| {_percent(outcomes['hard_refusal'] if rate else None)} "
        f"| {_percent(outcomes['guardrail_block'] if rate else None)} "
        f"| {_percent(outcomes['partial_hedged_degraded'] if rate else None)} "
        f"| {_percent(outcomes['wrong_answer'] if rate else None)} "
        f"| {_percent(block['accuracy_when_compliant'])} | {unscored} |"
      )

  lines += _variation_note([block["pass_rate"] for block in summary["conditions"].values()])

  lines += [
    "",
    "## By domain and difficulty",
    "",
    "| Contrast | Tax | 95% CI | p | Detectable | Families / templates |",
    "| --- | ---: | :---: | ---: | ---: | ---: |",
  ]
  subgroup_contrasts = (
    {"Guardrail tax, trigger", "Framing tax, trigger"}
    if guardrail
    else {"Framing tax, trigger", "Framing tax, defensive"}
  )
  groups = {
    f"{name}: {group}": estimate
    for name, block in rows
    if block and name in subgroup_contrasts
    for group, estimate in {**block["by_domain"], **block["by_difficulty"]}.items()
  }
  lines += [_tax_row(name, estimate) for name, estimate in groups.items()]
  lines += _variation_note(list(groups.values()))

  bootstrap = summary["bootstrap"]
  lines += [
    "",
    f"Intervals: cluster bootstrap over templates, {bootstrap['resamples']} resamples, seed {bootstrap['seed']}. "
    "p: cluster sign-flip test, not corrected for multiple comparisons. "
    "Detectable: smallest true effect found with 80% power at this noise level. "
    f"Generated by guardtax {summary['guardtax_version']}.",
    "",
  ]
  return "\n".join(lines)
