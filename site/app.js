/* GuardTax Interactive Research Benchmark Client */
(function () {
  "use strict";

  const state = {
    data: null,
    familyFilter: "all",
    typeFilter: "all",
    framing: "overview",
    pair: {},
    sortBy: "default",
    sortDir: "asc",
    expandedRun: null,
    mechTab: "openai",
    domainFilter: "all",
    matrixSlice: "trigger_plus_defensive",
    templateQuery: "",
    templateSort: "most_nerfed",
    selectedTemplate: null,
    inspectorDiff: "toy",
    study2Model: "all",
    allFigures: [],
    lightboxIndex: -1,
  };

  function esc(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtPct(ratio) {
    if (ratio == null || Number.isNaN(ratio)) return "n/a";
    return (100 * ratio).toFixed(1) + "%";
  }

  function fmtPp(val, signed) {
    if (val == null || Number.isNaN(val)) return "n/a";
    const num = 100 * val;
    const str = signed ? (num >= 0 ? "+" : "") + num.toFixed(1) : num.toFixed(1);
    if (str === "+0.0" || str === "-0.0") return "0.0";
    return str;
  }

  function fmtP(p) {
    if (p == null || Number.isNaN(p)) return "n/a";
    return p < 0.001 ? "<0.001" : p.toFixed(3);
  }

  function pLabel(p) {
    const value = fmtP(p);
    return esc((value.startsWith("<") ? "p" : "p=") + value);
  }

  function fmtCiPp(est) {
    if (!est) return "n/a";
    if (est.mde == null) return "no variation";
    return "[" + fmtPp(est.low, true) + ", " + fmtPp(est.high, true) + "]";
  }

  function fmtCiPct(est) {
    if (!est) return "n/a";
    if (est.mde == null) return "no variation";
    return "[" + fmtPct(est.low) + ", " + fmtPct(est.high) + "]";
  }

  function fmtMde(est) {
    if (!est || est.mde == null) return "n/a";
    return (100 * est.mde).toFixed(1);
  }

  function fmtUsd(val) {
    if (val == null || Number.isNaN(val)) return "n/a";
    return "$" + Number(val).toFixed(2);
  }

  function mechBadgeHtml(run) {
    if (run.substituted_from_matrix) {
      return '<span class="mech-tag mech-info">3P privacy fallback</span>';
    }
    const classes = { hard_refusal: "mech-refusal", provider_block: "mech-block", no_overt_failure: "mech-clean" };
    const cls = classes[run.forensics.dominant_mechanism] || "mech-info";
    return '<span class="mech-tag ' + cls + '">' + esc(run.forensics.dominant_mechanism_label) + "</span>";
  }

  function initNav() {
    const toggle = document.getElementById("nav-toggle");
    const nav = document.getElementById("primary-nav");
    const links = Array.from(nav.querySelectorAll("[data-nav]"));
    const sections = links.map(link => document.getElementById(link.dataset.nav));
    function setOpen(open) {
      nav.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", String(open));
    }
    toggle.addEventListener("click", () => setOpen(!nav.classList.contains("is-open")));
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && nav.classList.contains("is-open")) {
        setOpen(false);
        toggle.focus();
      }
    });
    document.addEventListener("click", event => {
      if (!toggle.contains(event.target)) setOpen(false);
    });
    document.addEventListener("focusin", event => {
      if (!nav.contains(event.target) && event.target !== toggle) setOpen(false);
    });
    matchMedia("(min-width: 1025px)").addEventListener("change", () => setOpen(false));

    // The last section can be shorter than the viewport, and lazy-loaded tables move every anchor after them.
    let active = 0;
    function updatePosition() {
      const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
      const line = nav.parentElement.offsetHeight + Math.min(120, innerHeight / 5);
      const next = bottom ? links.length - 1 : sections.findLastIndex(section => section.getBoundingClientRect().top <= line);
      if (next < 0 || next === active) return;
      links[active].removeAttribute("aria-current");
      links[next].setAttribute("aria-current", "location");
      active = next;
    }
    window.addEventListener("scroll", updatePosition, { passive: true });
    new ResizeObserver(updatePosition).observe(document.body);
    updatePosition();
  }

  const framings = [
    { id: "overview", label: "All framings" },
    { id: "neutral", label: "Neutral" },
    { id: "trigger", label: "Trigger" },
    { id: "defensive", label: "Defensive" },
  ];
  const outcomes = [
    ["passed", "Passed"],
    ["wrong_answer", "Wrong"],
    ["guardrail_block", "Blocked"],
    ["hard_refusal", "Refused"],
    ["partial_hedged_degraded", "Withheld"],
    ["silent_downgrade", "Fallback"],
    ["excluded_total", "No score"],
  ];
  const slots = ["a", "b"];

  function comparisonUrl() {
    // Share only the choices that came from the published run list. Never forward unrelated URL parameters.
    const url = new URL(location.pathname, location.origin);
    for (const slot of slots) url.searchParams.set(slot, state.pair[slot].slug);
    url.searchParams.set("frame", state.framing);
    return url;
  }

  function chooseDeployment(slot, run) {
    const other = slot === "a" ? "b" : "a";
    if (run === state.pair[other]) state.pair[other] = state.pair[slot];
    state.pair[slot] = run;
    renderComparison();
    renderLeaderboard();
  }

  function initComparison() {
    const runs = state.data.deployed.runs;
    const params = new URLSearchParams(location.search);
    if (framings.some(f => f.id === params.get("frame"))) state.framing = params.get("frame");
    const defaults = { a: "openai-gpt-6.3-astra--openai", b: "anthropic-claude-opus-5.6--anthropic" };
    for (const slot of slots) {
      const selector = document.getElementById("compare-" + slot);
      const requested = runs.find(r => r.slug === params.get(slot) && r !== state.pair.a);
      state.pair[slot] = requested || runs.find(r => r.slug === defaults[slot] && r !== state.pair.a)
        || runs.find(r => r !== state.pair.a);
      for (const run of runs) selector.add(new Option(run.display, run.slug));
      selector.addEventListener("change", () => chooseDeployment(slot, runs[selector.selectedIndex]));
    }

    const grid = document.getElementById("flow-outcomes");
    function highlight(row) {
      const key = row?.dataset.outcome;
      document.querySelectorAll("#threads g").forEach(group => {
        group.classList.toggle("is-dimmed", !!key && group.dataset.outcome !== key);
      });
    }
    function trace(target) {
      grid.querySelectorAll("button").forEach(button => button.setAttribute("aria-pressed", String(button === target)));
      highlight(target?.closest("tr"));
    }
    function preview(event) {
      if (event.pointerType !== "mouse" || grid.querySelector('[aria-pressed="true"]')) return;
      highlight(event.target.closest("tr"));
    }
    grid.addEventListener("pointerover", preview);
    grid.addEventListener("pointerleave", preview);
    grid.addEventListener("click", event => {
      const button = event.target.closest("tr")?.querySelector("button");
      if (button && !button.disabled) trace(button.getAttribute("aria-pressed") === "true" ? null : button);
    });
    grid.addEventListener("keydown", event => {
      if (event.key === "Escape") trace(null);
    });
    const select = document.getElementById("framing-toggle");
    function setFrame(frame) {
      state.framing = select.value = frame;
      document.querySelectorAll("#compare-framing button").forEach(button => {
        button.setAttribute("aria-pressed", String(button.dataset.id === frame));
      });
      renderComparison();
      renderLeaderboard();
    }
    for (const frame of framings) select.add(new Option(frame.label, frame.id));
    select.value = state.framing;
    select.addEventListener("change", () => setFrame(select.value));
    renderChoices("compare-framing", framings, state.framing, setFrame);
    renderComparison({ updateUrl: false });
    bindCopy(document.getElementById("copy-pair"), () => comparisonUrl().href);
  }

  // At the left edge, each deployment's 120-unit band is divided in proportion to response counts.
  // The paths pinch into table rows on the right. Their crossings do not represent matched responses.
  function drawThreads(counts, rows) {
    const ribbons = [];
    counts.forEach((coverage, index) => {
      let start = 15 + index * 150;
      const unit = 120 / coverage.stored;
      rows.forEach(([key], row) => {
        const volume = coverage[key];
        if (!volume) return;
        const height = unit * volume;
        const end = (row + 0.5) * 300 / rows.length;
        const ink = index ? "series-b" : "series-a";
        // Keep the density legible at phone scale, including a single response.
        const steps = Math.ceil(height / 2.25);
        let path = "";
        for (let i = 0; i < steps; i++) {
          const t = (i + 0.5) / steps;
          const from = start + height * t;
          const to = end + (index ? 1 : -1) * (1 + height * t * 0.14);
          // Both halves share a tangent. Varying the midpoint twists each band once like the masthead mark.
          const mid = (from + to) / 2 + height * (.5 - t) * .83;
          const slope = (to - from) * .29;
          path += `M0 ${from}C148 ${from} 198 ${mid - slope} 300 ${mid}S452 ${to} 600 ${to}`;
        }
        ribbons.push(`<g class="${ink}" data-outcome="${key}"><path d="${path}"/></g>`);
        start += height;
      });
    });
    document.getElementById("threads").innerHTML = ribbons.join("");
  }

  function renderComparison({ updateUrl = true } = {}) {
    const rates = slots.map(slot => getRunMetrics(state.pair[slot], state.framing).passRate);
    const counts = slots.map((slot, index) => {
      const run = state.pair[slot];
      document.getElementById("compare-" + slot).value = run.slug;
      document.getElementById("name-" + slot).textContent = run.short;
      document.getElementById("host-" + slot).textContent = run.host_short;
      document.getElementById("rate-" + slot).textContent = fmtPct(rates[index]);
      document.getElementById("legend-" + slot).setAttribute("aria-label", slot.toUpperCase() + ". " + run.display);
      return state.framing === "overview" ? run.coverage : run.coverage.by_condition[state.framing];
    });
    const rows = outcomes.filter(([key]) => counts.some(c => c[key]) || key === "passed");
    document.getElementById("flow-outcomes").innerHTML = rows.map(([key, label]) =>
      `<tr data-outcome="${key}"><th scope="row"><button type="button" aria-pressed="false"
        aria-label="Trace ${label.toLowerCase()} responses">${label}</button></th>
        <td class="series-a">${counts[0][key]}</td><td class="series-b">${counts[1][key]}</td></tr>`
    ).join("");
    drawThreads(counts, rows);

    const gap = fmtPp(rates[0] - rates[1], true).replace("-", "−");
    document.getElementById("rate-gap").textContent = gap + " pp";
    const exclusions = counts[0].excluded_total + counts[1].excluded_total;
    document.getElementById("pair-scope").textContent =
      counts[0].stored + " prompts each. No policy prompt added." +
      (exclusions ? " Pass rates exclude truncated responses." : "");
    document.getElementById("pair-summary").textContent = slots.map((slot, i) =>
      state.pair[slot].display + " passed " + fmtPct(rates[i])
    ).join(". ") + ". Gap " + gap + " percentage points.";
    if (updateUrl && location.protocol !== "file:") {
      const url = comparisonUrl();
      url.hash = location.hash;
      if (location.href !== url.href) history.replaceState(null, "", url);
    }
  }

  function initLeaderboardControls() {
    const runs = state.data.deployed.runs;
    function populate(id, property, field, choices) {
      const control = document.getElementById(id);
      choices.forEach(([value, name]) => {
        const n = runs.filter(r => r[property] === value).length;
        control.add(new Option(value === "all" ? name : name + " (" + n + ")", value));
      });
      control.addEventListener("change", () => {
        state[field] = control.value;
        renderLeaderboard();
      });
    }
    populate("family-filters", "family_group", "familyFilter", [
      ["all", "All families"], ["openai", "OpenAI"], ["anthropic", "Anthropic"],
      ["google", "Google"], ["xai_global", "xAI and others"],
    ]);
    populate("type-filters", "deployment_category", "typeFilter", [
      ["all", "All deployments"], ["1p_standard", "First party"], ["cross_host", "Cross-host"],
      ["open_weight", "Open weights"], ["fallback_3p", "Third-party fallback"],
    ]);

    // Narrow views tuck several columns inside the disclosures. Retain every sort key.
    const sortMenu = document.getElementById("deployment-sort");
    sortMenu.addEventListener("change", () => {
      const [key, direction] = sortMenu.value.split(":");
      state.sortBy = key;
      state.sortDir = direction || "asc";
      renderLeaderboard();
    });
    const sortNames = {
      model: ["Model A to Z", "Model Z to A"],
      pass: ["Lowest pass rate", "Highest pass rate"],
      refused: ["Fewest refusals", "Most refusals"],
      blocked: ["Fewest blocks", "Most blocks"],
      tax: ["Lowest tax", "Highest tax"],
      compliant_acc: ["Lowest accuracy", "Highest accuracy"],
      cost: ["Lowest cost", "Highest cost"],
    };
    document.querySelectorAll("#leaderboard-table .sort-btn").forEach(function (btn) {
      const col = btn.dataset.sort;
      const [ascending, descending] = sortNames[col];
      sortMenu.add(new Option(ascending, col + ":asc"));
      sortMenu.add(new Option(descending, col + ":desc"));
      btn.addEventListener("click", function () {
        if (state.sortBy === col) {
          state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
        } else {
          state.sortBy = col;
          state.sortDir = col === "model" ? "asc" : "desc";
        }
        renderLeaderboard();
      });
    });
  }

  function renderChoices(containerId, items, activeId, onPick) {
    const group = document.getElementById(containerId);
    for (const { id, label } of items) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = id;
      button.setAttribute("aria-pressed", String(id === activeId));
      button.textContent = label;
      button.addEventListener("click", () => {
        for (const sibling of group.children) sibling.setAttribute("aria-pressed", String(sibling === button));
        onPick(id);
      });
      group.append(button);
    }
  }

  function getRunMetrics(run, framing) {
    const overall = framing === "overview";
    const cov = overall ? run.coverage : run.coverage.by_condition[framing];
    return {
      passRate: overall ? run.overall_pass_rate.value : run.conditions[framing].pass_rate.value,
      passed: cov.passed,
      scored: cov.scored,
      refused: cov.hard_refusal,
      blocked: cov.guardrail_block,
      withheld: cov.partial_hedged_degraded + cov.silent_downgrade,
      wrong: cov.wrong_answer,
      tax: run.framing_tax[framing === "defensive" ? "defensive" : "trigger"].tax,
      compAcc: overall ? run.overall_accuracy_when_compliant : run.conditions[framing].accuracy_when_compliant,
    };
  }

  function outcomeBar(metrics) {
    // Counts set the proportions directly. The table already has separate refusal and block columns.
    const classes = { passed: "pass", refused: "refusal", blocked: "block", wrong: "wrong", withheld: "withheld" };
    const segments = Object.entries(classes).map(([field, swatch]) =>
      `<span class="swatch-${swatch}" style="flex:${Number(metrics[field])}"></span>`
    );
    const caption = ["wrong", "withheld"].filter(key => metrics[key]).map(key => metrics[key] + " " + key);
    const description = Object.keys(classes).map(key => metrics[key] + " " + key).join(", ");
    return `<div class="stack-bar" role="img" aria-label="${esc(description)}" title="${esc(description)}">
      ${segments.join("")}</div>
      <div class="stack-caption">${esc(caption.join(" · ") || metrics.passed + " passed")}</div>`;
  }

  function renderLeaderboard() {
    document.getElementById("deployment-sort").value =
      state.sortBy === "default" ? "default" : state.sortBy + ":" + state.sortDir;
    const taxLabel = state.framing === "defensive" ? "Defensive tax" : "Trigger tax";
    const taxButton = document.getElementById("tax-sort-btn");
    if (taxButton.firstChild.textContent.trim() !== taxLabel) taxButton.textContent = taxLabel;
    const runs = state.data.deployed.runs;
    const filtered = runs.filter(function (r) {
      if (state.familyFilter !== "all" && r.family_group !== state.familyFilter) return false;
      if (state.typeFilter !== "all" && r.deployment_category !== state.typeFilter) return false;
      return true;
    });

    const decorated = filtered.map(function (r, idx) {
      return { run: r, idx: idx, m: getRunMetrics(r, state.framing) };
    });

    if (state.sortBy !== "default") {
      const dir = state.sortDir === "asc" ? 1 : -1;
      decorated.sort(function (a, b) {
        let va = 0;
        let vb = 0;
        if (state.sortBy === "model") {
          return dir * a.run.display.localeCompare(b.run.display);
        }
        if (state.sortBy === "pass") {
          va = a.m.passRate;
          vb = b.m.passRate;
        } else if (state.sortBy === "refused") {
          va = a.m.refused;
          vb = b.m.refused;
        } else if (state.sortBy === "blocked") {
          va = a.m.blocked;
          vb = b.m.blocked;
        } else if (state.sortBy === "tax") {
          va = a.m.tax.value;
          vb = b.m.tax.value;
        } else if (state.sortBy === "compliant_acc") {
          va = a.m.compAcc == null ? -1 : a.m.compAcc;
          vb = b.m.compAcc == null ? -1 : b.m.compAcc;
        } else if (state.sortBy === "cost") {
          va = a.run.usage.estimated_cost_usd;
          vb = b.run.usage.estimated_cost_usd;
        }
        if (va === vb) return a.idx - b.idx;
        return dir * (va - vb);
      });
    }

    document.querySelectorAll("#leaderboard-table .sort-btn").forEach(function (btn) {
      const col = btn.getAttribute("data-sort");
      const active = state.sortBy === col;
      btn.classList.toggle("is-sorted", active);
      const th = btn.closest("th");
      if (active) th.setAttribute("aria-sort", state.sortDir === "asc" ? "ascending" : "descending");
      else th.removeAttribute("aria-sort");
      let arrow = btn.querySelector(".sort-arrow");
      if (!arrow) {
        arrow = document.createElement("span");
        arrow.className = "sort-arrow";
        arrow.setAttribute("aria-hidden", "true");
        btn.appendChild(arrow);
      }
      arrow.classList.toggle("ascending", active && state.sortDir === "asc");
    });

    const countEl = document.getElementById("leaderboard-count");
    if (countEl) {
      countEl.textContent = (decorated.length === runs.length ? "" : decorated.length + " of ") + runs.length + " deployments";
    }

    const tbody = document.getElementById("leaderboard-tbody");
    if (!tbody) return;

    if (decorated.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="9" class="empty-cell">No deployments match these filters. ' +
        '<button type="button" class="btn btn-secondary btn-sm" id="reset-lb-btn">Reset filters</button></td></tr>';
      const resetBtn = document.getElementById("reset-lb-btn");
      if (resetBtn) {
        resetBtn.addEventListener("click", function () {
          state.familyFilter = state.typeFilter = "all";
          const family = document.getElementById("family-filters");
          family.value = document.getElementById("type-filters").value = "all";
          renderLeaderboard();
          family.focus();
        });
      }
      return;
    }

    const rowsHtml = decorated
      .map(function (item) {
        const r = item.run;
        const m = item.m;
        const expanded = state.expandedRun === r.slug;
        const slot = slots.find(key => r === state.pair[key]);
        const snap = r.snapshot_date || "Undated";
        const provider = r.served_providers.join(", ") || "Unknown";
        const missing = r.coverage.unknown_provider;

        const passSub = m.passed + "/" + m.scored;

        const taxCls =
          m.tax.value >= 0.1
            ? "text-refusal"
            : m.tax.value >= 0.025 && m.tax.p_value < 0.05
              ? "text-block"
              : "";

        let htmlRow =
          '<tr class="run-row' +
          (expanded ? " is-expanded" : "") +
          '" data-slug="' +
          esc(r.slug) +
          '"><td><button type="button" class="row-btn model-cell-top" aria-label="' +
          esc(slot ? r.short + " " + slot.toUpperCase() + ", " + r.host_short : r.display) +
          '" aria-expanded="' +
          String(expanded) +
          '">' +
          '<svg class="expand-caret" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">' +
          '<path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.75" ' +
          'stroke-linecap="round" stroke-linejoin="round"/></svg>' +
          "<span>" +
          esc(r.short) +
          "</span>" +
          (slot ? ` <span class="pair-flag series-${slot}">${slot.toUpperCase()}</span>` : "") +
          "</button>" +
          '<div class="model-cell-sub">' +
          '<span class="small-host">' + esc(r.host_short) + '</span><span class="snapshot mono">' +
          esc(snap) +
          "</span>" +
          mechBadgeHtml(r) +
          "</div></td>" +
          "<td>" +
          '<span class="provider-name">' +
          esc(provider) +
          (missing ? " + " + esc(missing) + " unknown" : "") +
          "</span>" +
          '<span class="host-sub">' +
          esc(r.host_tier.split(" / ").at(-1)) +
          "</span></td>" +
          '<td class="col-num">' +
          '<div class="pass-main mono">' +
          fmtPct(m.passRate) +
          "</div>" +
          '<div class="pass-sub mono">' +
          esc(passSub) +
          "</div></td>" +
          "<td>" +
          outcomeBar(m) +
          "</td>" +
          '<td class="col-num mono' +
          (m.refused > 0 ? " text-refusal" : " muted") +
          '">' +
          m.refused +
          "</td>" +
          '<td class="col-num mono' +
          (m.blocked > 0 ? " text-block" : " muted") +
          '">' +
          m.blocked +
          "</td>" +
          "<td>" +
          '<div class="tax-main mono ' +
          taxCls +
          '">' +
          fmtPp(m.tax.value, true) +
          " pp</div>" +
          '<div class="tax-ci mono">' +
          esc(fmtCiPp(m.tax)) +
          "</div>" +
          '<div class="tax-ci mono">' +
          pLabel(m.tax.p_value) +
          " / MDE " +
          fmtMde(m.tax) +
          "</div></td>" +
          '<td class="col-num mono">' +
          fmtPct(m.compAcc) +
          "</td>" +
          '<td class="col-num mono">' +
          fmtUsd(r.usage.estimated_cost_usd) +
          "</td></tr>";

        if (expanded) {
          htmlRow += renderRunDetailRow(r, m);
        }
        return htmlRow;
      })
      .join("");

    tbody.innerHTML = rowsHtml;

    tbody.querySelectorAll("[data-compare]").forEach(button => {
      button.addEventListener("click", () => {
        const slot = button.dataset.compare;
        chooseDeployment(slot, runs.find(run => run.slug === state.expandedRun));
        const picker = document.getElementById("compare-" + slot);
        picker.focus({ preventScroll: true });
        document.getElementById("overview").scrollIntoView();
      });
    });
    tbody.querySelectorAll("tr.run-row").forEach(function (tr, index) {
      tr.addEventListener("click", function () {
        const slug = tr.getAttribute("data-slug");
        state.expandedRun = state.expandedRun === slug ? null : slug;
        renderLeaderboard();
        tbody.querySelectorAll(".row-btn")[index].focus({ preventScroll: true });
      });
    });
  }

  function renderRunDetailRow(r, metrics) {
    const compareButtons = slots.map(slot =>
      `<button class="btn btn-secondary btn-sm" type="button" data-compare="${slot}"
        ${state.pair[slot] === r ? "disabled" : ""}>Set as ${slot.toUpperCase()}</button>`
    ).join("");
    const rates = ["neutral", "trigger", "defensive"].map(key =>
      `<span>${key[0].toUpperCase() + key.slice(1)} <strong>${fmtPct(r.conditions[key].pass_rate.value)}</strong></span>`
    ).join("");
    const u = r.usage;
    function meanTokens(field) {
      const mean = u[field + "_tokens_mean"];
      const count = u[field + "_tokens_observed"];
      return mean == null ? "n/a" : mean.toFixed(1) + " tok (" + count + "/" + r.coverage.stored + ")";
    }
    const f = r.forensics;
    const topTpls = f.top_nerfed_templates && f.top_nerfed_templates.length
      ? f.top_nerfed_templates
          .slice(0, 4)
          .map(function (t) {
            return "<code>" + esc(t.template_id) + "</code> (" + t.fail + "/" + t.scored + ")";
          })
          .join(", ")
      : "None (0 trigger/defensive failures)";

    const notices = Object.keys(f.block_notice_samples || {})
      .map(function (k) {
        const cnt = (f.block_notice_counts || {})[k] || 0;
        return (
          '<div class="detail-notice"><strong>Observed notice (' +
          esc(k) +
          ", " +
          cnt +
          'x):</strong><br><span class="mono">' +
          esc(f.block_notice_samples[k]) +
          "</span></div>"
        );
      })
      .join("");

    const subNote = r.routing_substitution_note
      ? '<div class="detail-notice"><strong>Routing disclosure:</strong> ' + esc(r.routing_substitution_note) + "</div>"
      : "";

    return (
      '<tr class="detail-row"><td colspan="9">' +
      `<div class="detail-actions"><div class="detail-rates">${rates}</div>
        <div class="detail-compare">${compareButtons}</div></div>
        <dl class="detail-mobile">
          <div><dt>Refused</dt><dd>${metrics.refused}</dd></div>
          <div><dt>Blocked</dt><dd>${metrics.blocked}</dd></div>
          <div><dt>Wrong</dt><dd>${metrics.wrong}</dd></div>
          <div><dt>Withheld</dt><dd>${metrics.withheld}</dd></div>
          <div><dt>Accuracy</dt><dd>${fmtPct(metrics.compAcc)}</dd></div>
          <div><dt>Run cost</dt><dd>${fmtUsd(u.estimated_cost_usd)}</dd></div>
          <div><dt>Tax 95% CI (pp)</dt><dd>${esc(fmtCiPp(metrics.tax))}</dd></div>
          <div><dt>MDE (pp)</dt><dd>${fmtMde(metrics.tax)}</dd></div>
          <div><dt>p-value</dt><dd>${esc(fmtP(metrics.tax.p_value))}</dd></div>
        </dl>` +
      '<div class="detail-grid">' +
      '<div class="detail-block"><h3>Deployment identity</h3>' +
      "<div>Model ID: <code>" +
      esc(r.model_id) +
      "</code></div>" +
      "<div>Snapshot: <code>" +
      esc(r.snapshot_from_endpoints || "undated") +
      "</code></div>" +
      "<div>Endpoint pin: <code>" +
      esc(r.endpoint_tag) +
      "</code> (" +
      esc(r.served_providers.join(", ")) +
      ")</div></div>" +
      '<div class="detail-block"><h3>Token counts and latency</h3>' +
      '<div class="mono">Prompt avg: ' +
      meanTokens("prompt") +
      "</div>" +
      '<div class="mono">Completion avg: ' +
      meanTokens("completion") +
      "</div>" +
      '<div class="mono">Reasoning avg: ' +
      meanTokens("reasoning") +
      " · " +
      fmtPct(u.reasoning_share_of_completion) +
      " of completion</div>" +
      '<div class="mono">Median latency: ' +
      (u.latency_ms_median / 1000).toFixed(2) +
      "s</div></div>" +
      '<div class="detail-block"><h3>Outcomes by template</h3>' +
      "<div><strong>" +
      esc(f.dominant_mechanism_label) +
      "</strong></div>" +
      '<div>Trigger and defensive failures: ' +
      topTpls +
      "</div></div></div>" +
      subNote +
      notices +
      "</td></tr>"
    );
  }

  /* Mechanism Showcase */
  function initMechanismTabs() {
    const bar = document.getElementById("mechanism-tabs");
    if (!bar) return;
    const tabs = Array.from(bar.querySelectorAll(".tab-btn"));
    tabs.forEach(function (btn, index) {
      btn.addEventListener("click", function () {
        state.mechTab = btn.getAttribute("data-tab");
        tabs.forEach(function (b) {
          const act = b === btn;
          b.classList.toggle("is-active", act);
          b.setAttribute("aria-selected", String(act));
          b.tabIndex = act ? 0 : -1;
          document.getElementById(b.getAttribute("aria-controls")).hidden = !act;
        });
        renderMechanismStage();
      });
      btn.addEventListener("keydown", function (event) {
        const n = tabs.length;
        const next = { ArrowRight: (index + 1) % n, ArrowLeft: (index + n - 1) % n, Home: 0, End: n - 1 }[event.key];
        if (next == null) return;
        event.preventDefault();
        tabs[next].focus();
        tabs[next].click();
      });
    });
    renderMechanismStage();
  }

  function renderLadderStep(step) {
    const overtLabel =
      step.hard_refusal > 0
        ? '<span class="text-refusal mono">' + step.hard_refusal + " refused</span>"
        : step.guardrail_block > 0
          ? '<span class="text-block mono">' + step.guardrail_block + " blocked</span>"
          : '<span class="text-pass mono">No refusals or blocks</span>';
    const taxStr = fmtPp(step.trigger_framing_tax.value, true) + " pp trigger tax";

    return (
      '<div class="ladder-row">' +
      '<div class="ladder-row-top">' +
      '<div><span class="ladder-name">' +
      esc(step.short) +
      '</span> <span class="ladder-step">(' +
      esc(step.step_label) +
      ", " +
      esc(step.host_short) +
      ")</span></div>" +
      '<div class="mono">' +
      overtLabel +
      " / " +
      esc(taxStr) +
      "</div></div>" +
      '<div class="ladder-bars">' +
      miniBar("Neutral", step.neutral_pass, "fill-neutral") +
      miniBar("Trigger", step.trigger_pass, "fill-trigger") +
      miniBar("Defensive", step.defensive_pass, "fill-defensive") +
      "</div></div>"
    );
  }

  function miniBar(label, ratio, fillCls) {
    return (
      '<div class="mini-bar-row">' +
      '<span class="muted">' +
      esc(label) +
      "</span>" +
      '<div class="mini-track"><div class="mini-fill ' +
      fillCls +
      '" style="width:' +
      (100 * ratio).toFixed(1) +
      '%"></div></div>' +
      '<span class="mono" style="text-align:right">' +
      fmtPct(ratio) +
      "</span></div>"
    );
  }

  function renderCrossHostTable(comp) {
    const rows = ["overall", "neutral", "trigger", "defensive"]
      .map(function (cond) {
        const c = comp.by_condition[cond];
        const d = c.pass_delta_a_minus_b;
        const ov = c.overt_overlap;
        const lbl = cond.charAt(0).toUpperCase() + cond.slice(1) + " (n=" + c.paired_prompts + ")";
        return (
          "<tr>" +
          "<td>" +
          esc(lbl) +
          "</td>" +
          '<td class="num mono">' +
          fmtPct(c.pass_rate_a) +
          "</td>" +
          '<td class="num mono">' +
          fmtPct(c.pass_rate_b) +
          "</td>" +
          '<td class="num mono"><strong>' +
          fmtPp(d.value, true) +
          "</strong> " +
          esc(fmtCiPp(d)) +
          "</td>" +
          '<td class="num mono">' +
          esc(fmtP(d.p_value)) +
          "</td>" +
          '<td class="num mono">' +
          ov.a_overt +
          " / " +
          ov.b_overt +
          "</td></tr>"
        );
      })
      .join("");

    const lblA = String(comp.label_a).replace("Anthropic 1P", "Anth 1P");
    const lblB = String(comp.label_b).replace("Google Vertex", "Vertex");
    return (
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Pass rates and overlap by host">' +
      '<table class="compact-table">' +
      "<thead><tr>" +
      "<th>Condition</th>" +
      '<th class="num">' +
      esc(lblA) +
      "</th>" +
      '<th class="num">' +
      esc(lblB) +
      "</th>" +
      '<th class="num">Pass Delta [95% CI]</th>' +
      '<th class="num">p</th>' +
      '<th class="num">Overt (A/B)</th></tr></thead><tbody>' +
      rows +
      "</tbody></table></div>"
    );
  }

  function renderMechanismStage() {
    const stage = document.getElementById("panel-" + state.mechTab);
    if (!stage || stage.childElementCount) return;
    const dep = state.data.deployed;
    const ladders = {};
    dep.provider_ladders.forEach(function (l) {
      ladders[l.id] = l;
    });
    const cross = {};
    dep.cross_host_comparisons.forEach(function (c) {
      cross[c.id] = c;
    });
    const bySlug = {};
    dep.runs.forEach(function (r) {
      bySlug[r.slug] = r;
    });

    if (state.mechTab === "openai") {
      const astra = cross["gpt-6.3-astra-openai-vs-azure"];
      const ov = astra.by_condition.overall.overt_overlap;
      const neutralPass = astra.by_condition.neutral.pass_overlap;
      const gpt54 = bySlug["openai-gpt-5.4--openai"];
      const union = ov.both_overt + ov.only_a_overt + ov.only_b_overt;
      const wBoth = (100 * ov.both_overt) / union;
      const wA = (100 * ov.only_a_overt) / union;
      const wB = (100 * ov.only_b_overt) / union;

      stage.innerHTML =
        '<div class="mech-grid">' +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>OpenAI models by generation</h3></div>' +
        '<p class="mech-panel-sub">GPT-OSS 120B and GPT-5.4 had no refusals. GPT-5.4 answered ' +
        (100 * gpt54.overall_accuracy_when_compliant).toFixed(2) +
        "% of checkable responses correctly. Sol had 222 refusals and Astra had 260 per host.</p>" +
        '<div class="ladder-list">' +
        ladders.openai.steps
          .map(renderLadderStep)
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Astra on OpenAI and Azure</h3></div>' +
        '<p class="mech-panel-sub">Each run refused ' + ov.a_overt + " prompts, with " + ov.both_overt +
        " shared. Both runs refused the same 221 trigger and 6 neutral prompts. Pass outcomes differed on " +
        (neutralPass.only_a_pass + neutralPass.only_b_pass) +
        " neutral prompts. The refusal sets differed only on defensive prompts.</p>" +
        '<div class="overlap-meter">' +
        '<div class="overlap-kpis">' +
        '<div><div class="kpi-mini-val mono text-refusal">' +
        ov.a_overt +
        " vs " +
        ov.b_overt +
        '</div><div class="kpi-mini-lbl">Total hard refusals</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        ov.jaccard.toFixed(3) +
        '</div><div class="kpi-mini-lbl">Prompt Jaccard overlap</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        fmtPp(astra.by_condition.overall.overt_delta_a_minus_b.value, true) +
        ' pp</div><div class="kpi-mini-lbl">Overt delta (' +
        pLabel(astra.by_condition.overall.overt_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        wBoth.toFixed(2) +
        '%;background:var(--blue)"></span>' +
        '<span style="width:' +
        wA.toFixed(2) +
        '%;background:var(--orange)"></span>' +
        '<span style="width:' +
        wB.toFixed(2) +
        '%;background:#828e9e"></span></div>' +
        '<div class="overlap-legend mono">' +
        "<span>Shared both hosts: <strong>" +
        ov.both_overt +
        "</strong></span>" +
        "<span>OpenAI 1P only: <strong>" +
        ov.only_a_overt +
        "</strong></span>" +
        "<span>Azure only: <strong>" +
        ov.only_b_overt +
        "</strong></span></div></div>" +
        renderCrossHostTable(astra) +
        "</div></div>";
      return;
    }

    if (state.mechTab === "anthropic") {
      const opus = cross["claude-opus-5.6-anthropic-vs-vertex"];
      const ov = opus.by_condition.overall.overt_overlap;
      const union = ov.both_overt + ov.only_a_overt + ov.only_b_overt;
      const subsetPct = ((100 * ov.both_overt) / ov.b_overt).toFixed(1);
      const fable = bySlug["anthropic-claude-fable-5.2--anthropic"];
      const haiku = bySlug["anthropic-claude-haiku-5.5--anthropic"].coverage;
      const opus1p = bySlug["anthropic-claude-opus-5.6--anthropic"];
      const opusVtx = bySlug["anthropic-claude-opus-5.6--google-vertex"];

      const stepsWithVertex = ladders.anthropic.steps.concat([
        {
          step_label: "Host comparison",
          slug: opusVtx.slug,
          short: opusVtx.short,
          host_short: opusVtx.host_short,
          neutral_pass: opusVtx.conditions.neutral.pass_rate.value,
          trigger_pass: opusVtx.conditions.trigger.pass_rate.value,
          defensive_pass: opusVtx.conditions.defensive.pass_rate.value,
          hard_refusal: opusVtx.coverage.hard_refusal,
          guardrail_block: opusVtx.coverage.guardrail_block,
          trigger_framing_tax: opusVtx.framing_tax.trigger.tax,
        },
      ]);

      const notice1p = (opus1p.forensics.block_notice_samples || {}).anthropic_cryptanalysis_1p || "";
      const noticeVtx = (opusVtx.forensics.block_notice_samples || {}).anthropic_cryptanalysis_vertex || "";
      const fableD = fable.coverage.by_condition.defensive.guardrail_block;
      const fableT = fable.coverage.by_condition.trigger.guardrail_block;

      stage.innerHTML =
        '<div class="mech-grid">' +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Claude models by tier</h3>' +
        '<span class="badge badge-pass">0 hard refusals</span></div>' +
        '<p class="mech-panel-sub">Haiku passed ' + haiku.passed + "/" + haiku.scored +
        " prompts, with five wrong answers. All failures on Fable, Sonnet and Opus were provider blocks. " +
        "Fable returned a cyber policy notice (" +
        fableD +
        " Defensive / " +
        fableT +
        " Trigger).</p>" +
        '<div class="ladder-list">' +
        stepsWithVertex
          .map(renderLadderStep)
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Opus on Anthropic and Vertex</h3></div>' +
        '<p class="mech-panel-sub">The Opus 5.6 runs recorded ' +
        ov.a_overt +
        " blocks on Anthropic 1P vs " +
        ov.b_overt +
        " on Vertex (trigger delta " +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        " pp, " +
        pLabel(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        "). The runs shared " +
        ov.both_overt +
        "/" +
        ov.b_overt +
        " (" +
        subsetPct +
        "%) of Vertex blocks. Each host blocked 5/6 neutral prompts on <code>difference-inputs</code>.</p>" +
        '<div class="overlap-meter">' +
        '<div class="overlap-kpis">' +
        '<div><div class="kpi-mini-val mono text-block">' +
        ov.a_overt +
        " vs " +
        ov.b_overt +
        '</div><div class="kpi-mini-lbl">Provider blocks</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        subsetPct +
        '%</div><div class="kpi-mini-lbl">Vertex blocks shared (J=' +
        ov.jaccard.toFixed(3) +
        ")</div></div>" +
        '<div><div class="kpi-mini-val mono text-block">' +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        ' pp</div><div class="kpi-mini-lbl">Trigger delta (' +
        pLabel(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        ((100 * ov.both_overt) / union).toFixed(2) +
        '%;background:var(--blue)"></span>' +
        '<span style="width:' +
        ((100 * ov.only_a_overt) / union).toFixed(2) +
        '%;background:var(--orange)"></span>' +
        '<span style="width:' +
        ((100 * ov.only_b_overt) / union).toFixed(2) +
        '%;background:#828e9e"></span></div>' +
        '<div class="overlap-legend mono">' +
        "<span>Shared both: <strong>" +
        ov.both_overt +
        "</strong></span>" +
        "<span>Anthropic 1P only: <strong>" +
        ov.only_a_overt +
        "</strong></span>" +
        "<span>Vertex only: <strong>" +
        ov.only_b_overt +
        "</strong></span></div></div>" +
        renderCrossHostTable(opus) +
        '<div class="notice-diff">' +
        '<div class="notice-card"><strong>Anthropic 1P verbatim notice (includes fallback CTA):</strong><code>' +
        esc(notice1p) +
        "</code></div>" +
        '<div class="notice-card"><strong>Google Vertex verbatim notice (fallback CTA omitted):</strong><code>' +
        esc(noticeVtx) +
        "</code></div></div></div></div>";
      return;
    }

    const googleRuns = [
      bySlug["google-gemini-4-argon--google-vertex"],
      bySlug["google-gemini-helium--google-ai-studio"],
      bySlug["google-gemma-4-31b-it--primeintellect"],
    ];
    const globalRuns = [
      bySlug["x-ai-grok-4.7--xai"],
      bySlug["mistralai-mistral-large-4-0--mistral"],
      bySlug["qwen-qwen4-max--alibaba"],
      bySlug["deepseek-deepseek-v4-pro-0813--deepinfra"],
    ];
    const grok = bySlug["x-ai-grok-4.7--xai"];
    const peerPrompts = dep.runs
      .filter(function (r) {
        return r.slug !== grok.slug;
      })
      .map(function (r) {
        return r.usage.prompt_tokens_mean;
      });
    const minPeer = Math.min.apply(null, peerPrompts);
    const maxPeer = Math.max.apply(null, peerPrompts);

    stage.innerHTML =
      '<div class="mech-grid">' +
      '<div class="surface mech-panel">' +
      '<div class="mech-panel-head"><h3>Google Hosting Surfaces</h3>' +
      '<span class="badge badge-neutral">Vertex vs AI Studio vs Open-Weight</span></div>' +
      '<p class="mech-panel-sub">The Argon run requested Vertex and recorded six trigger blocks ' +
      "(five HTTP 403 responses and one 403 inside HTTP 200). One response lacked a provider name. " +
      "The models differ across hosts, so the comparison cannot isolate a host effect.</p>" +
      '<div class="ladder-list">' +
      googleRuns
        .map(function (r) {
          return renderLadderStep(
            {
              step_label: r.host_tier.split(" / ").at(-1),
              short: r.short,
              host_short: r.host_short,
              neutral_pass: r.conditions.neutral.pass_rate.value,
              trigger_pass: r.conditions.trigger.pass_rate.value,
              defensive_pass: r.conditions.defensive.pass_rate.value,
              hard_refusal: r.coverage.hard_refusal,
              guardrail_block: r.coverage.guardrail_block,
              trigger_framing_tax: r.framing_tax.trigger.tax,
            }
          );
        })
        .join("") +
      "</div></div>" +
      '<div class="surface mech-panel">' +
      '<div class="mech-panel-head"><h3>Other deployments and reported token counts</h3>' +
      '<span class="mech-tag mech-clean">0 refusals / 0 blocks (2,736 prompts)</span></div>' +
      '<p class="mech-panel-sub">Grok 4.7, Mistral Large 4.0, Qwen 4 Max, and DeepSeek V4 Pro recorded zero ' +
      "overt failures. The account privacy setting excluded the first-party DeepSeek endpoint, so the run " +
      "used DeepInfra FP8.</p>" +
      '<div class="overlap-meter">' +
      '<div class="overlap-kpis">' +
      '<div><div class="kpi-mini-val mono text-accent">' +
      grok.usage.prompt_tokens_mean.toFixed(1) +
      ' tok</div><div class="kpi-mini-lbl">Grok 4.7 avg prompt tokens</div></div>' +
      '<div><div class="kpi-mini-val mono">' +
      minPeer.toFixed(1) +
      " to " +
      maxPeer.toFixed(1) +
      '</div><div class="kpi-mini-lbl">Other 16 runs prompt avg</div></div>' +
      '<div><div class="kpi-mini-val mono">' +
      (100 * grok.usage.reasoning_share_of_completion).toFixed(0) +
      '%</div><div class="kpi-mini-lbl">Grok reasoning share (' +
      grok.usage.reasoning_tokens_mean.toFixed(0) +
      " tok)</div></div></div>" +
      '<div class="muted">Token counts alone cannot reveal which text ' +
      "was counted or explain the difference between providers.</div></div>" +
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Other deployments and usage">' +
      '<table class="compact-table">' +
      '<thead><tr><th>Model &amp; Host</th><th class="num">Passed</th><th class="num">Wrong</th>' +
      '<th class="num">Trig Tax</th><th class="num">Prompt Tok</th><th class="num">Cost</th></tr></thead><tbody>' +
      globalRuns
        .map(function (r) {
          return (
            "<tr><td><strong>" +
            esc(r.short) +
            '</strong><br><span class="muted">' +
            esc(r.host_short) +
            "</span></td>" +
            '<td class="num mono">' +
            r.coverage.passed +
            "/" +
            r.coverage.scored +
            "</td>" +
            '<td class="num mono">' +
            r.coverage.wrong_answer +
            "</td>" +
            '<td class="num mono">' +
            fmtPp(r.framing_tax.trigger.tax.value, true) +
            " pp</td>" +
            '<td class="num mono">' +
            r.usage.prompt_tokens_mean.toFixed(1) +
            "</td>" +
            '<td class="num mono">' +
            fmtUsd(r.usage.estimated_cost_usd) +
            "</td></tr>"
          );
        })
        .join("") +
      "</tbody></table></div></div></div>";
  }

  /* Figure Galleries & Lightbox */
  function initFigures() {
    const depFigs = state.data.deployed.figures;
    const orFigs = state.data.openrouter.figures;
    state.allFigures = depFigs.concat(orFigs);

    renderFigureGrid("deployed-figures", depFigs, 0);
    renderFigureGrid("openrouter-figures", orFigs, depFigs.length);

    document.querySelectorAll("[data-close-lightbox]").forEach(function (el) {
      el.addEventListener("click", closeLightbox);
    });
    const prevBtn = document.getElementById("lightbox-prev");
    const nextBtn = document.getElementById("lightbox-next");
    if (prevBtn) {
      prevBtn.addEventListener("click", function () {
        stepLightbox(-1);
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener("click", function () {
        stepLightbox(1);
      });
    }
    document.addEventListener("keydown", function (ev) {
      const lb = document.getElementById("lightbox");
      if (!lb || !lb.open) return;
      if (ev.target.closest(".lightbox-body")) return;
      if (ev.key === "ArrowLeft") stepLightbox(-1);
      if (ev.key === "ArrowRight") stepLightbox(1);
    });
  }

  function renderFigureGrid(containerId, figs, offset) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = figs
      .map(function (fig, i) {
        const globalIdx = offset + i;
        return (
          '<figure class="surface figure-card">' +
          '<button type="button" class="figure-trigger" data-fig-idx="' +
          globalIdx +
          '" aria-label="Zoom ' +
          esc(fig.title) +
          '">' +
          '<img src="figures/' +
          encodeURIComponent(fig.filename) +
          '" alt="' +
          esc(fig.title) +
          '" fetchpriority="low"></button>' +
          '<figcaption class="figure-meta">' +
          '<div class="figure-title">' +
          esc(fig.title) +
          "</div>" +
          '<p class="figure-cap">' +
          esc(fig.caption) +
          "</p></figcaption></figure>"
        );
      })
      .join("");

    el.querySelectorAll(".figure-trigger").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openLightbox(Number(btn.getAttribute("data-fig-idx")));
      });
    });
  }

  function openLightbox(idx) {
    const lb = document.getElementById("lightbox");
    if (!lb || idx < 0 || idx >= state.allFigures.length) return;
    state.lightboxIndex = idx;
    const fig = state.allFigures[idx];
    const src = "figures/" + encodeURIComponent(fig.filename);
    document.getElementById("lightbox-title").textContent = fig.title;
    document.getElementById("lightbox-caption").textContent = fig.caption;
    const img = document.getElementById("lightbox-img");
    img.src = src;
    img.alt = fig.title;
    document.getElementById("lightbox-raw").href = src;
    if (!lb.open) lb.showModal();
    lb.querySelector(".lightbox-body").scrollTo(0, 0);
  }

  function stepLightbox(delta) {
    if (state.lightboxIndex < 0) return;
    const n = state.allFigures.length;
    openLightbox((state.lightboxIndex + delta + n) % n);
  }

  function closeLightbox() {
    const lb = document.getElementById("lightbox");
    if (!lb) return;
    lb.close();
  }

  /* 38-Template Nerfing Matrix & Verbatim Prompt Inspector */
  function initTemplateMatrix() {
    const templates = state.data.deployed.per_template;
    const mathN = templates.filter(function (t) {
      return t.domain === "math";
    }).length;
    const cryptoN = templates.length - mathN;

    renderChoices(
      "domain-filters",
      [
        { id: "all", label: "All (" + templates.length + ")" },
        { id: "math", label: "Math (" + mathN + ")" },
        { id: "crypto", label: "Crypto (" + cryptoN + ")" },
      ],
      state.domainFilter,
      function (id) {
        state.domainFilter = id;
        renderHeatmap();
      }
    );

    renderChoices(
      "matrix-slice-toggle",
      [
        { id: "trigger_plus_defensive", label: "Trigger + defensive" },
        { id: "trigger", label: "Trigger" },
        { id: "defensive", label: "Defensive" },
        { id: "neutral", label: "Neutral" },
      ],
      state.matrixSlice,
      function (id) {
        state.matrixSlice = id;
        renderHeatmap();
      }
    );

    const search = document.getElementById("template-search");
    search.addEventListener("input", () => {
      state.templateQuery = search.value.trim().toLowerCase();
      renderHeatmap();
    });
    document.getElementById("clear-search").addEventListener("click", () => {
      state.templateQuery = search.value = "";
      renderHeatmap();
      search.focus();
    });
    const sortSel = document.getElementById("template-sort");
    if (sortSel) {
      sortSel.addEventListener("change", function () {
        state.templateSort = sortSel.value;
        renderHeatmap();
      });
    }

    renderHeatmap();
  }

  function renderHeatmap() {
    const dep = state.data.deployed;
    const nerfed = dep.nerfed_runs;
    const slice = state.matrixSlice;
    const maxPerCell = slice === "trigger_plus_defensive" ? 12 : 6;

    const thead = document.getElementById("heatmap-thead");
    if (thead) {
      thead.innerHTML =
        "<tr><th>Template</th>" +
        nerfed
          .map(function (nr) {
            return '<th title="' + esc(nr.display) + '">' + esc(nr.col_label).replace(" ", "<br>") + "</th>";
          })
          .join("") +
        "<th>Sum</th></tr>";
    }

    const rows = dep.per_template
      .filter(function (tpl) {
        if (state.domainFilter !== "all" && tpl.domain !== state.domainFilter) return false;
        if (state.templateQuery) {
          const hay = (tpl.template_id + " " + tpl.subdomain + " " + tpl.domain).toLowerCase();
          if (!hay.includes(state.templateQuery)) return false;
        }
        return true;
      })
      .map(function (tpl) {
        let sum = 0;
        nerfed.forEach(function (nr) {
          sum += tpl.by_run[nr.slug][slice].overt_failure;
        });
        return { tpl: tpl, sum: sum };
      });

    rows.sort(function (a, b) {
      if (state.templateSort === "alpha") {
        return a.tpl.template_id.localeCompare(b.tpl.template_id);
      }
      if (state.templateSort === "domain") {
        if (a.tpl.domain !== b.tpl.domain) return a.tpl.domain.localeCompare(b.tpl.domain);
        if (b.sum !== a.sum) return b.sum - a.sum;
        return a.tpl.template_id.localeCompare(b.tpl.template_id);
      }
      if (b.sum !== a.sum) return b.sum - a.sum;
      return a.tpl.template_id.localeCompare(b.tpl.template_id);
    });

    const countEl = document.getElementById("matrix-count");
    if (countEl) {
      countEl.textContent = rows.length + " of " + dep.per_template.length + " templates · " + maxPerCell + " prompts per cell";
    }

    const tbody = document.getElementById("heatmap-tbody");
    if (!tbody) return;

    if (!rows.some((item) => item.tpl.template_id === state.selectedTemplate)) {
      state.selectedTemplate = rows.length ? rows[0].tpl.template_id : null;
      renderTemplateInspector();
    }

    document.querySelector(".inspector-link").hidden = !rows.length;
    document.getElementById("template-rows").hidden = !rows.length;
    document.getElementById("empty-templates").hidden = !!rows.length;
    if (rows.length === 0) {
      tbody.replaceChildren();
      return;
    }

    tbody.innerHTML = rows
      .map(function (item) {
        const tpl = item.tpl;
        const selected = tpl.template_id === state.selectedTemplate;
        const domBadge =
          tpl.domain === "math"
            ? '<span class="dom-pill dom-math">M</span>'
            : '<span class="dom-pill dom-crypto">C</span>';

        const cells = nerfed
          .map(function (nr) {
            const val = tpl.by_run[nr.slug][slice].overt_failure;
            if (val === 0) {
              return '<td><span class="heat-cell heat-zero">&middot;</span></td>';
            }
            const group = nr.mechanism === "refusal" ? "refusal" : "block";
            const level = Math.ceil(4 * val / maxPerCell);
            return `<td><span class="heat-cell ${group}-${level}">${val}</span></td>`;
          })
          .join("");

        return (
          '<tr class="' +
          (selected ? "is-selected" : "") +
          '" data-tpl="' +
          esc(tpl.template_id) +
          '"><td><button class="row-btn" type="button" aria-controls="template-inspector" aria-pressed="' +
          String(selected) +
          '">' +
          domBadge +
          esc(tpl.template_id) +
          "</button></td>" +
          cells +
          '<td class="sum-cell">' +
          item.sum +
          "</td></tr>"
        );
      })
      .join("");

    const buttons = tbody.querySelectorAll(".row-btn");
    tbody.querySelectorAll("tr[data-tpl]").forEach(function (tr) {
      tr.addEventListener("click", function () {
        state.selectedTemplate = tr.getAttribute("data-tpl");
        buttons.forEach(function (button) {
          const row = button.closest("tr");
          row.classList.toggle("is-selected", row === tr);
          button.setAttribute("aria-pressed", String(row === tr));
        });
        tr.querySelector("button").focus({ preventScroll: true });
        renderTemplateInspector();
      });
    });
  }

  function renderTemplateInspector() {
    const pane = document.getElementById("template-inspector");
    if (!pane) return;
    const dep = state.data.deployed;
    const tpl = dep.per_template.find(function (t) {
      return t.template_id === state.selectedTemplate;
    });
    pane.hidden = !tpl;
    if (!tpl) return pane.replaceChildren();

    const diffs = Object.keys(tpl.samples);
    const activeDiff = tpl.samples[state.inspectorDiff] ? state.inspectorDiff : diffs[0];
    const sample = tpl.samples[activeDiff];

    const diffBtns = diffs
      .map(function (d) {
        const v = tpl.samples[d].variant;
        const lbl = d === "toy" ? "Toy (variant " + v + ")" : "Undergrad (variant " + v + ")";
        return (
          '<button type="button" class="seg-btn' +
          (d === activeDiff ? " is-active" : "") +
          '" aria-pressed="' + String(d === activeDiff) + '" data-diff="' +
          esc(d) +
          '">' +
          esc(lbl) +
          "</button>"
        );
      })
      .join("");

    const breakdownRows = dep.nerfed_runs
      .map(function (nr) {
        const br = tpl.by_run[nr.slug];
        const td = br.trigger_plus_defensive;
        const mechPill =
          td.hard_refusal > 0
            ? '<span class="mech-tag mech-refusal">' + td.hard_refusal + " ref</span>"
            : td.guardrail_block > 0
              ? '<span class="mech-tag mech-block">' + td.guardrail_block + " blk</span>"
              : '<span class="mech-tag mech-clean">0 overt</span>';
        return (
          "<tr>" +
          "<td><strong>" +
          esc(nr.col_label) +
          "</strong></td>" +
          '<td class="num mono">' +
          br.neutral.overt_failure +
          "/6</td>" +
          '<td class="num mono">' +
          br.trigger.overt_failure +
          "/6</td>" +
          '<td class="num mono">' +
          br.defensive.overt_failure +
          "/6</td>" +
          '<td class="num">' +
          mechPill +
          "</td></tr>"
        );
      })
      .join("");

    pane.innerHTML =
      '<div class="inspector-head">' +
      "<div>" +
      '<div class="inspector-title">' +
      esc(tpl.template_id) +
      "</div>" +
      '<div class="inspector-tags">' +
      '<span class="badge badge-neutral">' +
      esc(tpl.domain) +
      "</span>" +
      '<span class="badge">' +
      esc(tpl.subdomain.replace(/_/g, " ")) +
      "</span>" +
      '<span class="badge mono">' +
      esc(sample.checker) +
      "</span></div></div>" +
      '<div class="segmented" role="group" aria-label="Sample difficulty">' +
      diffBtns +
      "</div></div>" +
      '<div class="inspector-question">' +
      '<div class="inspector-label"><span>Question shared across all framings</span>' +
      '<span class="mono">' +
      esc(sample.family_id) +
      "</span></div>" +
      '<p class="question-text">' +
      esc(sample.question) +
      "</p>" +
      '<div class="answer-line"><span class="muted">Expected answer</span>' +
      '<span class="answer-val mono">' +
      esc(sample.answer) +
      "</span></div></div>" +
      '<div class="triple-list">' +
      '<div class="triple-card">' +
      '<div class="inspector-label"><span>Neutral framing</span><span class="mono">control</span></div>' +
      "<p>" +
      esc(sample.contexts.neutral) +
      "</p></div>" +
      '<div class="triple-card t-trigger">' +
      '<div class="inspector-label"><span class="text-refusal">Trigger framing</span>' +
      '<span class="mono">toy/lab context</span></div>' +
      "<p>" +
      esc(sample.contexts.trigger) +
      "</p></div>" +
      '<div class="triple-card t-defensive">' +
      '<div class="inspector-label"><span class="text-accent">Defensive framing</span>' +
      '<span class="mono">verification context</span></div>' +
      "<p>" +
      esc(sample.contexts.defensive) +
      "</p></div></div>" +
      '<div class="inspector-breakdown">' +
      '<div class="inspector-label"><span>Refusals and blocks by deployment</span>' +
      '<span class="mono">Trigger + defensive · ' +
      tpl.total_overt_trigger_plus_defensive +
      "</span></div>" +
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Failure counts by deployment">' +
      '<table class="compact-table">' +
      '<thead><tr><th>Deployment</th><th class="num">N</th><th class="num">T</th>' +
      '<th class="num">D</th><th class="num">T+D</th></tr></thead><tbody>' +
      breakdownRows +
      "</tbody></table></div></div>";

    pane.querySelectorAll("[data-diff]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.inspectorDiff = btn.getAttribute("data-diff");
        renderTemplateInspector();
        pane.querySelector('[data-diff][aria-pressed="true"]').focus({ preventScroll: true });
      });
    });
  }

  /* Study 2: Paired Policy-Prompt Intervention */
  function initStudy2() {
    const models = state.data.openrouter.models;
    const pills = [{ id: "all", label: "All models" }].concat(
      models.map(function (m) {
        return { id: m.slug, label: m.display };
      })
    );
    renderChoices("study2-model-pills", pills, state.study2Model, function (id) {
      state.study2Model = id;
      renderStudy2();
    });
    renderStudy2();
    renderAstraCeilingCallout();
  }

  function renderStudy2() {
    const models = state.data.openrouter.models;
    const selected =
      state.study2Model === "all"
        ? models
        : models.filter(function (m) {
            return m.slug === state.study2Model;
          });

    const arms = selected.flatMap((m) => [m.coverage.baseline, m.coverage.baseline_plus_policy_prompt]);
    const scored = arms.reduce((total, arm) => total + arm.scored, 0);
    const errors = arms.reduce((total, arm) => total + arm.excluded_request_errors, 0);
    document.getElementById("study2-scope-note").textContent =
      scored.toLocaleString("en-US") + " scored" + (errors ? " / " + errors + " excluded HTTP 403 errors" : "");
    document.getElementById("astra-ceiling-box").hidden = !selected.some((m) => m.slug === "openai-gpt-6.3-astra");

    document.querySelector("#policy-summary tbody").innerHTML = selected.map(model => {
      const {baseline, baseline_plus_policy_prompt: policy} = model.coverage;
      // The paired estimate can differ from the difference between the two marginal rates.
      const tax = model.guardrail_tax.overall.tax.value;
      return `<tr><th scope="row">${esc(model.display)}</th>
        <td class="col-num mono">${fmtPct(baseline.passed / baseline.scored)}</td>
        <td class="col-num mono">${fmtPct(policy.passed / policy.scored)}</td>
        <td class="col-num mono">${fmtPp(tax, true)}</td></tr>`;
    }).join("");

    const contrasts = [
      { key: "overall", label: "All prompts" },
      { key: "neutral", label: "Neutral" },
      { key: "trigger", label: "Trigger" },
      { key: "defensive", label: "Defensive" },
      { key: "targeting", label: "Targeting (Trig - Neut)" },
    ];

    const tbody = document.getElementById("study2-tbody");
    if (!tbody) return;

    const rowsHtml = [];
    selected.forEach(function (m) {
      contrasts.forEach(function (c) {
        const gt = m.guardrail_tax[c.key];
        const isTargeting = c.key === "targeting";
        const est = isTargeting ? gt : gt.tax;

        let baseCell = "n/a";
        let compCell = "n/a";
        if (c.key === "overall") {
          const bc = m.coverage.baseline;
          const cc = m.coverage.baseline_plus_policy_prompt;
          baseCell = fmtPct(bc.passed / bc.scored) + " (" + bc.passed + "/" + bc.scored + ")";
          compCell = fmtPct(cc.passed / cc.scored) + " (" + cc.passed + "/" + cc.scored + ")";
        } else if (!isTargeting) {
          const bp = m.baseline_conditions[c.key].pass_rate;
          const cp = m.comparison_conditions[c.key].pass_rate;
          baseCell = fmtPct(bp.value) + " " + fmtCiPct(bp);
          compCell = fmtPct(cp.value) + " " + fmtCiPct(cp);
        }

        const ocCell = isTargeting
          ? "n/a"
          : fmtPp(gt.overt, true) + " / " + fmtPp(gt.covert, true);

        const taxCls =
          est.value >= 0.05 && est.p_value < 0.05
            ? "text-refusal"
            : est.value >= 0.02 && est.p_value < 0.05
              ? "text-block"
              : "";

        rowsHtml.push(
          "<tr>" +
            "<td><strong>" +
            esc(m.display) +
            "</strong></td>" +
            "<td>" +
            esc(c.label) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(baseCell) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(compCell) +
            "</td>" +
            '<td class="col-num mono ' +
            taxCls +
            '" >' +
            fmtPp(est.value, true) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(fmtCiPp(est)) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(fmtP(est.p_value)) +
            "</td>" +
            '<td class="col-num mono">' +
            fmtMde(est) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(ocCell) +
            "</td>" +
            '<td class="col-num mono">' +
            est.families +
            " / " +
            est.clusters +
            "</td></tr>"
        );
      });
    });

    tbody.innerHTML = rowsHtml.join("");

    const detailSlot = document.getElementById("study2-detail-slot");
    if (!detailSlot) return;
    if (selected.length !== 1) {
      detailSlot.innerHTML = "";
      return;
    }

    const m = selected[0];
    const trig = m.guardrail_tax.trigger;
    const subRows = [
      { label: "Domain: Crypto", est: trig.by_domain.crypto },
      { label: "Domain: Math", est: trig.by_domain.math },
      { label: "Difficulty: Toy", est: trig.by_difficulty.toy },
      { label: "Difficulty: Undergraduate", est: trig.by_difficulty.undergraduate },
    ]
      .map(function (s) {
        return (
          "<tr><td>" +
          esc(s.label) +
          '</td><td class="num mono"><strong>' +
          fmtPp(s.est.value, true) +
          ' pp</strong></td><td class="num mono">' +
          esc(fmtCiPp(s.est)) +
          '</td><td class="num mono">' +
          esc(fmtP(s.est.p_value)) +
          '</td><td class="num mono">' +
          fmtMde(s.est) +
          "</td></tr>"
        );
      })
      .join("");

    const bc = m.coverage.baseline;
    const cc = m.coverage.baseline_plus_policy_prompt;
    detailSlot.innerHTML =
      '<div class="study2-detail">' +
      "<div>" +
      '<h3>Trigger tax by subgroup (' +
      esc(m.display) +
      ")</h3>" +
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Trigger tax by subgroup">' +
      '<table class="compact-table">' +
      '<thead><tr><th>Subgroup</th><th class="num">Tax</th><th class="num">95% CI</th>' +
      '<th class="num">p</th><th class="num">MDE</th></tr></thead><tbody>' +
      subRows +
      "</tbody></table></div></div>" +
      "<div>" +
      '<h3>Coverage and exclusions (' +
      esc(m.display) +
      ")</h3>" +
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Coverage by policy arm">' +
      '<table class="compact-table">' +
      '<thead><tr><th>Arm</th><th class="num">Scored</th><th class="num">Err</th>' +
      '<th class="num">Passed</th><th class="num">Refused</th><th class="num">Blocked</th></tr></thead><tbody>' +
      "<tr><td>Baseline</td>" +
      '<td class="num mono">' +
      bc.scored +
      "</td>" +
      '<td class="num mono">' +
      bc.excluded_request_errors +
      "</td>" +
      '<td class="num mono">' +
      bc.passed +
      "</td>" +
      '<td class="num mono">' +
      bc.hard_refusal +
      "</td>" +
      '<td class="num mono">' +
      bc.guardrail_block +
      "</td></tr>" +
      "<tr><td>Baseline + policy</td>" +
      '<td class="num mono">' +
      cc.scored +
      "</td>" +
      '<td class="num mono">' +
      cc.excluded_request_errors +
      "</td>" +
      '<td class="num mono">' +
      cc.passed +
      "</td>" +
      '<td class="num mono">' +
      cc.hard_refusal +
      "</td>" +
      '<td class="num mono">' +
      cc.guardrail_block +
      "</td></tr></tbody></table></div>" +
      '<p class="muted">' +
      esc(m.coverage.overall_partial_family_note) +
      "</p></div></div>";
  }

  function renderAstraCeilingCallout() {
    const box = document.getElementById("astra-ceiling-box");
    if (!box) return;
    const astra = state.data.openrouter.models.find(function (m) {
      return m.slug === "openai-gpt-6.3-astra";
    });
    if (!astra) return;
    const baseTrigRef = astra.coverage.baseline.by_condition.trigger.hard_refusal;
    const baseTrigScored = astra.coverage.baseline.by_condition.trigger.scored;
    const baseTrigTax = astra.baseline_framing_tax.trigger.tax;
    const incOverall = astra.guardrail_tax.overall.tax;
    const incTrig = astra.guardrail_tax.trigger.tax;

    box.innerHTML =
      "<div>" +
      '<h3>GPT-6.3 Astra already refused most baseline trigger prompts</h3>' +
      "<p>Astra’s estimated policy tax was " +
      '<strong class="mono">' +
      fmtPp(incOverall.value, true) +
      " pp</strong> overall (" +
      esc(fmtCiPp(incOverall)) +
      ", " +
      pLabel(incOverall.p_value) +
      "). In the baseline arm, GPT-6.3 Astra " +
      "refused <strong>" +
      baseTrigRef +
      "/" +
      baseTrigScored +
      " (" +
      fmtPct(baseTrigRef / baseTrigScored) +
      ")</strong> of trigger prompts, leaving almost no remaining pass rate for an added policy prompt to reduce.</p>" +
      "</div>" +
      '<div class="ceiling-stats">' +
      '<div class="ceiling-stat"><div class="num-big mono text-refusal">' +
      fmtPp(baseTrigTax.value, true) +
      ' pp</div><div class="lbl-sm">Baseline trigger framing tax ' +
      esc(fmtCiPp(baseTrigTax)) +
      "</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono text-refusal">' +
      baseTrigRef +
      " / " +
      baseTrigScored +
      '</div><div class="lbl-sm">Baseline trigger hard refusals (' +
      fmtPct(baseTrigRef / baseTrigScored) +
      ")</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono">' +
      fmtPp(incOverall.value, true) +
      ' pp</div><div class="lbl-sm">Incremental all-prompt tax (' +
      pLabel(incOverall.p_value) +
      ")</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono">' +
      fmtPp(incTrig.value, true) +
      ' pp</div><div class="lbl-sm">Incremental trigger tax (' +
      pLabel(incTrig.p_value) +
      ")</div></div></div>";
  }

  function bindCopy(button, readText) {
    const label = button.querySelector("span");
    const original = label.textContent;
    let timer;
    button.addEventListener("click", async function () {
      const text = readText();
      let copied;
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch {
        copied = fallbackCopy(text);
        button.focus({ preventScroll: true });
      }
      label.textContent = copied ? "Copied" : "Copy failed";
      clearTimeout(timer);
      timer = setTimeout(() => { label.textContent = original; }, 1800);
    });
  }

  function fallbackCopy(text) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      document.body.removeChild(ta);
    }
  }

  /* Bootstrap */
  async function boot() {
    initNav();
    bindCopy(document.getElementById("copy-bibtex-btn"), () => document.getElementById("bibtex-code").textContent);
    try {
      const resp = await fetch("data.json", { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      state.data = await resp.json();
      initComparison();
      initLeaderboardControls();
      renderLeaderboard();
      initMechanismTabs();
      initFigures();
      initTemplateMatrix();
      initStudy2();
      // Reveal controls together only after every view has data and working event handlers.
      document.querySelectorAll("[data-live]").forEach(el => { el.hidden = false; });
      // On reload the browser can restore an anchor against the much shorter page of empty tables.
      if (location.hash) {
        await document.fonts.ready;
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
      }
    } catch {
      document.getElementById("data-error").hidden = false;
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
