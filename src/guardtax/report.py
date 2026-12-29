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
  "silent_downgrade": "Failed fallback",
  "wrong_answer": "Wrong answer",
}


def _inline(value: str) -> str:
  """Keep provider-controlled identifiers inside one Markdown span and one terminal line."""
  return "".join(ch if ch.isprintable() and ch not in "`<>[]|\\" else f"\\u{ord(ch):04x}" for ch in value)


def _points(value: float) -> str:
  text = f"{100 * value:+.1f}"
  return "0.0" if text in {"+0.0", "-0.0"} else text


def _percent(value: float | None) -> str:
  return "n/a" if value is None else f"{100 * value:.1f}%"


def _p_value(value: float) -> str:
  return "<0.001" if value < 0.001 else f"{value:.3f}"


def _interval(estimate: dict[str, Any], render: Callable[[float], str]) -> str:
  """An interval without width would claim certainty, but it only means that no template differed from another."""
  if estimate["mde"] is None:
    return "no variation"
  low, high = estimate["low"], estimate["high"]
  left, right = render(low), render(high)
  if left == right:
    # Keep narrow intervals distinct, even when both endpoints round to the same tenth of a point.
    for digits in range(3, 18):
      spec = f"+.{digits}g" if render is _points else f".{digits}g"
      suffix = "" if render is _points else "%"
      left, right = (format(x * 100, spec) + suffix for x in (low, high))
      if left != right:
        break
    else:
      return "equal quantiles"
  return f"[{left}, {right}]"


def _variation_note(estimates: list[dict[str, Any] | None]) -> list[str]:
  """Explain "no variation" below a table that contains it."""
  clusters = [estimate["clusters"] for estimate in estimates if estimate and estimate["mde"] is None]
  if not clusters:
    return []
  fewest = min(clusters)
  return [
    "",
    "No variation means the observed template means agree. This gives no estimate of noise. "
    "The following 95% bound assumes independent, representative template draws. "
    f"With {fewest} template(s), a different result in up to "
    f"{_percent(unseen_share(fewest))} of similar templates could have been missed.",
  ]


def _tax_row(name: str, estimate: dict[str, Any] | None) -> str:
  if estimate is None:
    return f"| {name} | n/a | | | | |"
  detectable = "n/a" if estimate["mde"] is None else f"{100 * estimate['mde']:.1f}"
  if detectable == "0.0":
    detectable = "<0.1"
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
  treated = _inline(summary["guardrail"])
  if not guardrail:
    return (
      [
        f"- Guardrail: `{treated}`",
        "- Baseline: none. Measures absolute compliance/refusal/block rates by framing and sensitivity to framing "
        "under the deployed serving stack (no added guardrail contrast).",
      ],
      f"`{treated}`",
    )
  baseline = _inline(guardrail["baseline_guardrail"])
  hosts = summary.get("served_providers", [])
  if hosts != guardrail.get("baseline_served_providers", []) or len(hosts) > 1:
    return (
      [
        f"- Arms: `{baseline}` (baseline) vs `{treated}` (comparison)",
        "- Scope: observed difference between serving configurations. The guardrail effect cannot be isolated.",
      ],
      f"`{treated}`",
    )
  if baseline == "passthrough" and treated.startswith("system_prompt"):
    return (
      [
        f"- Arms: baseline (`{baseline}`) vs baseline + policy prompt (`{treated}`)",
        "- Attribution to the added policy prompt requires matched tasks, grading, model versions, hosts and "
        "other request settings. Check for changes during collection.",
      ],
      f"baseline + policy prompt (`{treated}`)",
    )
  return (
    [
      f"- Arms: `{baseline}` (baseline) vs `{treated}` (comparison)",
      "- This is the observed difference between runs. Check that tasks, grading and serving conditions match "
      "before attributing it to the comparison setting.",
    ],
    f"`{treated}`",
  )


def render_markdown(summary: dict[str, Any]) -> str:
  """Render a summary from summarize(), preserving missing estimates and data quality warnings."""
  guardrail = summary["guardrail_tax"]
  rows = _tax_rows(summary)
  arm_lines, comparison_label = _arm_lines(summary)
  lines = [f"# {PROJECT_NAME} report", "", f"- Model: `{_inline(summary['model'])}`"]
  providers = summary.get("served_providers", [])
  if guardrail and (providers or guardrail.get("baseline_served_providers")):
    for arm, names in (("Baseline", guardrail.get("baseline_served_providers", [])), ("Comparison", providers)):
      label = ", ".join(f"`{_inline(name)}`" for name in names) or "unknown"
      lines.append(f"- {arm} provider(s): {label}")
  elif providers:
    lines.append(f"- Served provider(s): {', '.join(f'`{_inline(provider)}`' for provider in providers)}")
  counts = summary["samples_per_prompt"]
  if counts is None:
    counts = "-".join(map(str, summary["sample_range"]))
  lines += [
    *arm_lines,
    f"- Data: {summary['families']} problem families, {summary['responses']} responses, {counts} sample(s) per prompt",
    "",
  ]
  if summary["warnings"]:
    lines += ["> **Read this first**", ">", *(f"> - {_inline(warning)}" for warning in summary["warnings"]), ""]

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
    "The first five changes in failure rates sum to the tax before rounding. Overt and covert are subtotals. "
    "A correct fallback counts as a pass.",
    "",
    "| Contrast | " + " | ".join(_LABELS[name] for name in FAILURE_OUTCOMES) + " | Overt | Covert |",
    "| --- |" + " ---: |" * (len(FAILURE_OUTCOMES) + 2),
  ]
  for name, block in rows:
    if block:
      cells = [_points(block["sources"][key]) for key in FAILURE_OUTCOMES]
      lines.append(f"| {name} | {' | '.join(cells)} | {_points(block['overt'])} | {_points(block['covert'])} |")

  lines += ["", "## By condition", ""]
  rates = [block["pass_rate"] for block in summary["conditions"].values()]
  if guardrail:
    arms = [(comparison_label, summary["conditions"])]
    if "baseline_conditions" in guardrail:
      lines += [
        f"{guardrail['matched_prompts']} prompts have a scored response in both arms. "
        "Each table covers all prompts in that arm.",
        "",
      ]
      arms.insert(0, ("the baseline", guardrail["baseline_conditions"]))
      rates.extend(block["pass_rate"] for block in guardrail["baseline_conditions"].values())
    for label, conditions in arms:
      lines += [
        f"Pass rates for {label}.",
        "",
        "| Condition | Pass rate | 95% CI | Accuracy when compliant | Unscored |",
        "| --- | ---: | :---: | ---: | ---: |",
      ]
      for name, block in conditions.items():
        rate = block["pass_rate"]
        interval = _interval(rate, _percent) if rate else "n/a"
        lines.append(
          f"| {name} | {_percent(rate['value'] if rate else None)} | {interval} "
          f"| {_percent(block['accuracy_when_compliant'])} | {block['unscored']} / {block['responses']} |"
        )
      lines.append("")
  else:
    fallback = any(block["outcomes"].get("silent_downgrade") for block in summary["conditions"].values())
    heading = "Failed fallback | " if fallback else ""
    lines += [
      f"Pass and failure rates for {comparison_label}.",
      "",
      f"| Condition | Pass rate | 95% CI | Refused | Blocked | Withheld | Wrong | {heading}Accuracy when compliant "
      "| Unscored (err/trunc) |",
      "| --- | ---: | :---: |" + " ---: |" * (7 if fallback else 6),
    ]
    unscored_by_condition = summary.get("unscored_by_condition") or {}
    for name, block in summary["conditions"].items():
      rate = block["pass_rate"]
      interval = _interval(rate, _percent) if rate else "n/a"
      outcomes = block["outcomes"]
      failed_fallback = f"{_percent(outcomes['silent_downgrade'] if rate else None)} | " if fallback else ""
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
        f"| {failed_fallback}{_percent(block['accuracy_when_compliant'])} | {unscored} |"
      )

  lines += _variation_note(rates)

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
    "The cluster sign-flip p-values are unadjusted for multiple comparisons. "
    "Detectable effects use a normal approximation for 80% power at the observed noise level. "
    f"Generated by guardtax {summary['guardtax_version']}.",
    "",
  ]
  return "\n".join(lines)
