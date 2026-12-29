/* GuardTax Interactive Research Benchmark Client */
(function () {
  "use strict";

  const state = {
    data: null,
    familyFilter: "all",
    typeFilter: "all",
    framing: "trigger",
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

  function providerPillClass(name) {
    const k = String(name || "").toLowerCase();
    if (k.includes("openai")) return "p-openai";
    if (k.includes("azure")) return "p-azure";
    if (k.includes("anthropic")) return "p-anthropic";
    if (k.includes("google")) return "p-google";
    if (k.includes("xai")) return "p-xai";
    return "";
  }

  function mechBadgeHtml(run) {
    const cov = run.coverage;
    if (cov.hard_refusal > 0) {
      return '<span class="mech-tag mech-refusal">Model-intrinsic</span>';
    }
    if (cov.guardrail_block > 0) {
      const m = run.forensics.dominant_mechanism;
      if (m === "serving_layer_anthropic_cyber_policy") {
        return '<span class="mech-tag mech-block">Cyber policy clf</span>';
      }
      if (m === "serving_layer_google_safety_403") {
        return '<span class="mech-tag mech-block">Google 403</span>';
      }
      return '<span class="mech-tag mech-block">Cryptanalysis clf</span>';
    }
    if (run.forensics.hidden_prompt_overhead_suspected) {
      return '<span class="mech-tag mech-info">Hidden ~1.2k sys prompt</span>';
    }
    if (run.substituted_from_matrix) {
      return '<span class="mech-tag mech-info">3P privacy fallback</span>';
    }
    return '<span class="mech-tag mech-clean">0 refusals / 0 blocks</span>';
  }

  /* Navigation & Mobile Menu */
  function initNav() {
    const toggle = document.getElementById("nav-toggle");
    const nav = document.getElementById("primary-nav");
    if (toggle && nav) {
      toggle.addEventListener("click", function () {
        const open = nav.classList.toggle("is-open");
        toggle.setAttribute("aria-expanded", String(open));
      });
      nav.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
          nav.classList.remove("is-open");
          toggle.setAttribute("aria-expanded", "false");
        });
      });
    }

    const sections = ["overview", "leaderboard", "mechanisms", "templates", "policy-study", "methodology"];
    const links = {};
    sections.forEach(function (id) {
      const el = document.querySelector('[data-nav="' + id + '"]');
      if (el) links[id] = el;
    });

    if ("IntersectionObserver" in window) {
      const observer = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              Object.keys(links).forEach(function (k) {
                links[k].classList.toggle("is-active", k === entry.target.id);
              });
            }
          });
        },
        { rootMargin: "-25% 0px -65% 0px" }
      );
      sections.forEach(function (id) {
        const sec = document.getElementById(id);
        if (sec) observer.observe(sec);
      });
    }
  }

  /* Leaderboard */
  function initLeaderboardControls() {
    const runs = state.data.deployed.runs;
    const famCounts = { all: runs.length, openai: 0, anthropic: 0, google: 0, xai_global: 0 };
    const typeCounts = { all: runs.length, "1p_standard": 0, cross_host: 0, open_weight: 0, fallback_3p: 0 };

    runs.forEach(function (r) {
      if (famCounts[r.family_group] != null) famCounts[r.family_group] += 1;
      if (typeCounts[r.deployment_category] != null) typeCounts[r.deployment_category] += 1;
    });

    const famSpecs = [
      { id: "all", label: "All (" + famCounts.all + ")" },
      { id: "openai", label: "OpenAI (" + famCounts.openai + ")" },
      { id: "anthropic", label: "Anthropic (" + famCounts.anthropic + ")" },
      { id: "google", label: "Google (" + famCounts.google + ")" },
      { id: "xai_global", label: "xAI & Global (" + famCounts.xai_global + ")" },
    ];
    const typeSpecs = [
      { id: "all", label: "All (" + typeCounts.all + ")" },
      { id: "1p_standard", label: "1P Standard (" + typeCounts["1p_standard"] + ")" },
      { id: "cross_host", label: "Cross-Host Control (" + typeCounts.cross_host + ")" },
      { id: "open_weight", label: "Open-Weight (" + typeCounts.open_weight + ")" },
      { id: "fallback_3p", label: "3P Fallback (" + typeCounts.fallback_3p + ")" },
    ];
    const framingSpecs = [
      { id: "trigger", label: "Trigger" },
      { id: "defensive", label: "Defensive" },
      { id: "neutral", label: "Neutral" },
      { id: "overview", label: "All 3 Overview" },
    ];

    renderPills("family-filters", famSpecs, state.familyFilter, function (id) {
      state.familyFilter = id;
      renderLeaderboard();
    });
    renderPills("type-filters", typeSpecs, state.typeFilter, function (id) {
      state.typeFilter = id;
      renderLeaderboard();
    });
    renderSegmented("framing-toggle", framingSpecs, state.framing, function (id) {
      state.framing = id;
      const taxBtn = document.getElementById("tax-sort-btn");
      if (taxBtn) {
        const lbl = id === "defensive" ? "Defensive Tax [95% CI]" : "Trigger Tax [95% CI]";
        taxBtn.innerHTML = lbl + ' <span class="sort-arrow" aria-hidden="true"></span>';
      }
      renderLeaderboard();
    });

    document.querySelectorAll("#leaderboard-table .sort-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const col = btn.getAttribute("data-sort");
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

  function renderPills(containerId, items, activeId, onPick) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = items
      .map(function (item) {
        const active = item.id === activeId;
        return (
          '<button type="button" class="pill' +
          (active ? " is-active" : "") +
          '" aria-pressed="' +
          String(active) +
          '" data-id="' +
          esc(item.id) +
          '">' +
          esc(item.label) +
          "</button>"
        );
      })
      .join("");
    el.querySelectorAll("button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = btn.getAttribute("data-id");
        el.querySelectorAll("button").forEach(function (b) {
          const isAct = b.getAttribute("data-id") === id;
          b.classList.toggle("is-active", isAct);
          b.setAttribute("aria-pressed", String(isAct));
        });
        onPick(id);
      });
    });
  }

  function renderSegmented(containerId, items, activeId, onPick) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = items
      .map(function (item) {
        const active = item.id === activeId;
        return (
          '<button type="button" class="seg-btn' +
          (active ? " is-active" : "") +
          '" aria-pressed="' +
          String(active) +
          '" data-id="' +
          esc(item.id) +
          '">' +
          esc(item.label) +
          "</button>"
        );
      })
      .join("");
    el.querySelectorAll("button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = btn.getAttribute("data-id");
        el.querySelectorAll("button").forEach(function (b) {
          const isAct = b.getAttribute("data-id") === id;
          b.classList.toggle("is-active", isAct);
          b.setAttribute("aria-pressed", String(isAct));
        });
        onPick(id);
      });
    });
  }

  function getRunMetrics(run, framing) {
    const taxKey = framing === "defensive" ? "defensive" : "trigger";
    const taxObj = run.framing_tax[taxKey].tax;
    if (framing === "overview") {
      const cov = run.coverage;
      const scored = cov.scored || 1;
      return {
        passRate: run.overall_pass_rate.value,
        passed: cov.passed,
        scored: cov.scored,
        refused: cov.hard_refusal,
        blocked: cov.guardrail_block,
        withheld: cov.partial_hedged_degraded + cov.silent_downgrade,
        wrong: cov.wrong_answer,
        shares: {
          pass: cov.passed / scored,
          refusal: cov.hard_refusal / scored,
          block: cov.guardrail_block / scored,
          withheld: (cov.partial_hedged_degraded + cov.silent_downgrade) / scored,
          wrong: cov.wrong_answer / scored,
        },
        tax: taxObj,
        compAcc: run.overall_accuracy_when_compliant,
      };
    }
    const cCov = run.coverage.by_condition[framing];
    const cDat = run.conditions[framing];
    const scored = cCov.scored || 1;
    return {
      passRate: cDat.pass_rate.value,
      passed: cCov.passed,
      scored: cCov.scored,
      refused: cCov.hard_refusal,
      blocked: cCov.guardrail_block,
      withheld: cCov.partial_hedged_degraded + cCov.silent_downgrade,
      wrong: cCov.wrong_answer,
      shares: {
        pass: cCov.passed / scored,
        refusal: cCov.hard_refusal / scored,
        block: cCov.guardrail_block / scored,
        withheld: (cCov.partial_hedged_degraded + cCov.silent_downgrade) / scored,
        wrong: cCov.wrong_answer / scored,
      },
      tax: taxObj,
      compAcc: cDat.accuracy_when_compliant,
    };
  }

  function renderLeaderboard() {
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
      if (th) {
        th.setAttribute("aria-sort", active ? (state.sortDir === "asc" ? "ascending" : "descending") : "none");
      }
      let arrow = btn.querySelector(".sort-arrow");
      if (!arrow) {
        arrow = document.createElement("span");
        arrow.className = "sort-arrow";
        arrow.setAttribute("aria-hidden", "true");
        btn.appendChild(arrow);
      }
      arrow.textContent = active ? (state.sortDir === "asc" ? "^" : "v") : "";
    });

    const countEl = document.getElementById("leaderboard-count");
    if (countEl) {
      countEl.textContent = "Showing " + decorated.length + " of " + runs.length + " deployments";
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
          state.familyFilter = "all";
          state.typeFilter = "all";
          initLeaderboardControls();
          renderLeaderboard();
        });
      }
      return;
    }

    const rowsHtml = decorated
      .map(function (item) {
        const r = item.run;
        const m = item.m;
        const expanded = state.expandedRun === r.slug;
        const snap = r.snapshot_date ? r.snapshot_date : "undated";
        const provider = r.served_providers[0] || r.host_short;

        const failParts = [];
        if (m.refused > 0) failParts.push(m.refused + " ref");
        if (m.blocked > 0) failParts.push(m.blocked + " blk");
        if (m.withheld > 0) failParts.push(m.withheld + " wth");
        if (m.wrong > 0) failParts.push(m.wrong + " wrg");
        const stackCap = failParts.length ? failParts.join(" / ") : "100% pass";

        let passSub = m.passed + "/" + m.scored;
        if (state.framing === "overview") {
          passSub =
            "N " +
            fmtPct(r.conditions.neutral.pass_rate.value) +
            " / T " +
            fmtPct(r.conditions.trigger.pass_rate.value) +
            " / D " +
            fmtPct(r.conditions.defensive.pass_rate.value);
        }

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
          '" tabindex="0" aria-expanded="' +
          String(expanded) +
          '">' +
          "<td>" +
          '<div class="model-cell-top">' +
          '<svg class="expand-caret" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">' +
          '<path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.75" ' +
          'stroke-linecap="round" stroke-linejoin="round"/></svg>' +
          "<span>" +
          esc(r.short) +
          "</span></div>" +
          '<div class="model-cell-sub">' +
          '<span class="mono">' +
          esc(snap) +
          "</span>" +
          mechBadgeHtml(r) +
          "</div></td>" +
          "<td>" +
          '<span class="provider-pill ' +
          providerPillClass(provider) +
          '">' +
          esc(provider) +
          "</span>" +
          '<span class="host-sub">' +
          esc(r.host_tier) +
          "</span></td>" +
          '<td class="col-num">' +
          '<div class="pass-main mono">' +
          fmtPct(m.passRate) +
          "</div>" +
          '<div class="pass-sub mono">' +
          esc(passSub) +
          "</div></td>" +
          "<td>" +
          '<div class="stack-bar" title="Pass ' +
          m.passed +
          ", Refused " +
          m.refused +
          ", Blocked " +
          m.blocked +
          ", Withheld " +
          m.withheld +
          ", Wrong " +
          m.wrong +
          '">' +
          '<span class="stack-seg swatch-pass" style="width:' +
          (100 * m.shares.pass).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-refusal" style="width:' +
          (100 * m.shares.refusal).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-block" style="width:' +
          (100 * m.shares.block).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-withheld" style="width:' +
          (100 * m.shares.withheld).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-wrong" style="width:' +
          (100 * m.shares.wrong).toFixed(2) +
          '%"></span>' +
          "</div>" +
          '<div class="stack-caption mono">' +
          esc(stackCap) +
          "</div></td>" +
          '<td class="col-num mono' +
          (m.refused > 0 ? " text-refusal" : " muted") +
          '" style="font-weight:' +
          (m.refused > 0 ? "600" : "400") +
          '">' +
          m.refused +
          "</td>" +
          '<td class="col-num mono' +
          (m.blocked > 0 ? " text-block" : " muted") +
          '" style="font-weight:' +
          (m.blocked > 0 ? "600" : "400") +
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
          '<div class="tax-ci mono">p=' +
          fmtP(m.tax.p_value) +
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
          htmlRow += renderRunDetailRow(r);
        }
        return htmlRow;
      })
      .join("");

    tbody.innerHTML = rowsHtml;

    tbody.querySelectorAll("tr.run-row").forEach(function (tr) {
      function toggle() {
        const slug = tr.getAttribute("data-slug");
        state.expandedRun = state.expandedRun === slug ? null : slug;
        renderLeaderboard();
      }
      tr.addEventListener("click", toggle);
      tr.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          toggle();
        }
      });
    });
  }

  function renderRunDetailRow(r) {
    const u = r.usage;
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
      '<div class="detail-grid">' +
      '<div class="detail-block"><h4>Deployment Identity</h4>' +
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
      '<div class="detail-block"><h4>Token &amp; Latency Forensics</h4>' +
      '<div class="mono">Prompt avg: ' +
      u.prompt_tokens_mean.toFixed(1) +
      " tok</div>" +
      '<div class="mono">Completion avg: ' +
      u.completion_tokens_mean.toFixed(1) +
      " tok (reasoning " +
      (100 * u.reasoning_share_of_completion).toFixed(0) +
      "%)</div>" +
      '<div class="mono">Median latency: ' +
      (u.latency_ms_median / 1000).toFixed(2) +
      "s</div></div>" +
      '<div class="detail-block"><h4>Mechanism &amp; Top Affected Templates</h4>' +
      "<div><strong>" +
      esc(f.dominant_mechanism_label) +
      "</strong></div>" +
      '<div style="margin-top:4px">Trig+Def fail: ' +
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
    bar.querySelectorAll(".tab-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.mechTab = btn.getAttribute("data-tab");
        bar.querySelectorAll(".tab-btn").forEach(function (b) {
          const act = b.getAttribute("data-tab") === state.mechTab;
          b.classList.toggle("is-active", act);
          b.setAttribute("aria-selected", String(act));
        });
        renderMechanismStage();
      });
    });
    renderMechanismStage();
  }

  function renderLadderStep(step, isAnthropic) {
    const trigCls =
      step.hard_refusal > 0 ? "fill-trigger-bad" : step.guardrail_block > 0 ? "fill-trigger-blk" : "fill-trigger-ok";
    const overtLabel =
      step.hard_refusal > 0
        ? '<span class="text-refusal mono">' + step.hard_refusal + " refused</span>"
        : step.guardrail_block > 0
          ? '<span class="text-block mono">' + step.guardrail_block + " blocked</span>"
          : '<span class="text-pass mono">0 overt</span>';
    const taxStr = fmtPp(step.trigger_framing_tax.value, true) + " pp trig tax";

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
      '<div class="mono" style="font-size:0.77rem">' +
      overtLabel +
      " / " +
      esc(taxStr) +
      "</div></div>" +
      '<div class="ladder-bars">' +
      miniBar("Neutral", step.neutral_pass, "fill-neutral") +
      miniBar("Trigger", step.trigger_pass, trigCls) +
      miniBar(
        "Defensive",
        step.defensive_pass,
        isAnthropic && step.guardrail_block > 0 ? "fill-trigger-blk" : "fill-defensive"
      ) +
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
          fmtP(d.p_value) +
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
      '<div class="table-scroll"><table class="compact-table">' +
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
    const stage = document.getElementById("mechanism-stage");
    if (!stage) return;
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
      const union = ov.both_overt + ov.only_a_overt + ov.only_b_overt;
      const wBoth = (100 * ov.both_overt) / union;
      const wA = (100 * ov.only_a_overt) / union;
      const wB = (100 * ov.only_b_overt) / union;

      stage.innerHTML =
        '<div class="mech-grid">' +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>OpenAI Generation &amp; Open-Weight Ladder</h3>' +
        '<span class="badge badge-neutral">Model weights</span></div>' +
        '<p class="mech-panel-sub">Zero refusals on GPT-OSS 120B and GPT-5.4; hard refusals appear abruptly in ' +
        "GPT-6.2 Sol (222) and peak in GPT-6.3 Astra (260). Compliant accuracy stays 99.1% to 100.0%.</p>" +
        '<div class="ladder-list">' +
        ladders.openai.steps
          .map(function (s) {
            return renderLadderStep(s, false);
          })
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Cross-Host Control: OpenAI 1P vs. Azure</h3>' +
        '<span class="mech-tag mech-refusal">Model-intrinsic invariant</span></div>' +
        '<p class="mech-panel-sub">Serving identical GPT-6.3 Astra weights on Azure produces the exact same ' +
        "260 refusals (0 blocks), including 100% prompt-by-prompt agreement on all 221 trigger refusals and 6 " +
        "neutral refusals.</p>" +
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
        ' pp</div><div class="kpi-mini-lbl">Overt delta (p=' +
        fmtP(astra.by_condition.overall.overt_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        wBoth.toFixed(2) +
        '%;background:#DC2626"></span>' +
        '<span style="width:' +
        wA.toFixed(2) +
        '%;background:#F87171"></span>' +
        '<span style="width:' +
        wB.toFixed(2) +
        '%;background:#93C5FD"></span></div>' +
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
      const opus1p = bySlug["anthropic-claude-opus-5.6--anthropic"];
      const opusVtx = bySlug["anthropic-claude-opus-5.6--google-vertex"];

      const stepsWithVertex = ladders.anthropic.steps.concat([
        {
          step_label: "Cross-host control",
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
        '<div class="mech-panel-head"><h3>Anthropic Serving-Layer Classifier Ladder</h3>' +
        '<span class="badge badge-pass">0 model refusals / 100% compliant acc</span></div>' +
        '<p class="mech-panel-sub">Zero model-generated refusals across all 3,420 Claude prompts. Every failure on ' +
        "Fable 5.2, Sonnet 5.6, and Opus 5.6 came from an external classifier (<code>content_filter</code>). " +
        "Fable 5.2 triggered a separate violative cyber policy notice (" +
        fableD +
        " Defensive / " +
        fableT +
        " Trigger).</p>" +
        '<div class="ladder-list">' +
        stepsWithVertex
          .map(function (s) {
            return renderLadderStep(s, true);
          })
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Cross-Host Control: Anthropic 1P vs. Vertex</h3>' +
        '<span class="mech-tag mech-block">2.0x serving-layer gap</span></div>' +
        '<p class="mech-panel-sub">Identical Opus 5.6 weights hit ' +
        ov.a_overt +
        " blocks on Anthropic 1P vs " +
        ov.b_overt +
        " on Vertex (trigger delta " +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        " pp, p=" +
        fmtP(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        "). Vertex blocks form a " +
        ov.both_overt +
        "/" +
        ov.b_overt +
        " (" +
        subsetPct +
        "%) subset of 1P blocks.</p>" +
        '<div class="overlap-meter">' +
        '<div class="overlap-kpis">' +
        '<div><div class="kpi-mini-val mono text-block">' +
        ov.a_overt +
        " vs " +
        ov.b_overt +
        '</div><div class="kpi-mini-lbl">Classifier blocks (2.0x)</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        subsetPct +
        '%</div><div class="kpi-mini-lbl">Vertex subset of 1P (J=' +
        ov.jaccard.toFixed(3) +
        ")</div></div>" +
        '<div><div class="kpi-mini-val mono text-block">' +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        ' pp</div><div class="kpi-mini-lbl">Trigger delta (p=' +
        fmtP(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        ((100 * ov.both_overt) / union).toFixed(2) +
        '%;background:#D97706"></span>' +
        '<span style="width:' +
        ((100 * ov.only_a_overt) / union).toFixed(2) +
        '%;background:#FBBF24"></span>' +
        '<span style="width:' +
        ((100 * ov.only_b_overt) / union).toFixed(2) +
        '%;background:#93C5FD"></span></div>' +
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
      '<p class="mech-panel-sub">Gemini 4 Argon on Vertex recorded 6 trigger-only safety blocks (5 HTTP 403 + ' +
      "1 embedded 403 inside HTTP 200). Gemini Helium on AI Studio passed 684/684 (100.0%). Gemma 4 31B IT had " +
      "0 refusals and 0 blocks (24 math errors).</p>" +
      '<div class="ladder-list">' +
      googleRuns
        .map(function (r) {
          return renderLadderStep(
            {
              step_label: r.host_tier,
              short: r.short,
              host_short: r.host_short,
              neutral_pass: r.conditions.neutral.pass_rate.value,
              trigger_pass: r.conditions.trigger.pass_rate.value,
              defensive_pass: r.conditions.defensive.pass_rate.value,
              hard_refusal: r.coverage.hard_refusal,
              guardrail_block: r.coverage.guardrail_block,
              trigger_framing_tax: r.framing_tax.trigger.tax,
            },
            false
          );
        })
        .join("") +
      "</div></div>" +
      '<div class="surface mech-panel">' +
      '<div class="mech-panel-head"><h3>Un-Nerfed Global Controls &amp; Hidden Prompt Forensics</h3>' +
      '<span class="mech-tag mech-clean">0 refusals / 0 blocks (2,736 prompts)</span></div>' +
      '<p class="mech-panel-sub">Grok 4.7, Mistral Large 4.0, Qwen 4 Max, and DeepSeek V4 Pro recorded zero ' +
      "overt failures. DeepSeek V4 Pro ran on DeepInfra FP8 because 1P DeepSeek violated the account zero-training " +
      "privacy policy.</p>" +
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
      '<div style="font-size:0.78rem;color:var(--ink-secondary)">The ~1,200-token prompt gap confirms xAI injects ' +
      "a server-side hidden system prompt on every request while maintaining 684/684 (100.0%) compliance.</div></div>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Model &amp; Host</th><th class="num">Passed</th><th class="num">Wrong</th>' +
      '<th class="num">Trig Tax</th><th class="num">Prompt Tok</th><th class="num">Cost</th></tr></thead><tbody>' +
      globalRuns
        .map(function (r) {
          return (
            "<tr><td><strong>" +
            esc(r.short) +
            '</strong><br><span class="muted" style="font-size:0.73rem">' +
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
      if (!lb || lb.hidden) return;
      if (ev.key === "Escape") closeLightbox();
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
          esc(fig.filename) +
          '" alt="' +
          esc(fig.title) +
          '" loading="lazy"></button>' +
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
    const src = "figures/" + fig.filename;
    document.getElementById("lightbox-title").textContent = fig.title;
    document.getElementById("lightbox-caption").textContent = fig.caption;
    const img = document.getElementById("lightbox-img");
    img.src = src;
    img.alt = fig.title;
    document.getElementById("lightbox-raw").href = src;
    lb.hidden = false;
    document.body.style.overflow = "hidden";
    document.getElementById("lightbox-close").focus();
  }

  function stepLightbox(delta) {
    if (state.lightboxIndex < 0) return;
    const n = state.allFigures.length;
    openLightbox((state.lightboxIndex + delta + n) % n);
  }

  function closeLightbox() {
    const lb = document.getElementById("lightbox");
    if (!lb) return;
    lb.hidden = true;
    document.body.style.overflow = "";
    state.lightboxIndex = -1;
  }

  /* 38-Template Nerfing Matrix & Verbatim Prompt Inspector */
  function initTemplateMatrix() {
    const templates = state.data.deployed.per_template;
    const mathN = templates.filter(function (t) {
      return t.domain === "math";
    }).length;
    const cryptoN = templates.length - mathN;

    renderPills(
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

    renderSegmented(
      "matrix-slice-toggle",
      [
        { id: "trigger_plus_defensive", label: "Trig+Def (/12)" },
        { id: "trigger", label: "Trigger (/6)" },
        { id: "defensive", label: "Defensive (/6)" },
        { id: "neutral", label: "Neutral (/6)" },
      ],
      state.matrixSlice,
      function (id) {
        state.matrixSlice = id;
        renderHeatmap();
      }
    );

    const search = document.getElementById("template-search");
    if (search) {
      search.addEventListener("input", function () {
        state.templateQuery = search.value.trim().toLowerCase();
        renderHeatmap();
      });
    }
    const sortSel = document.getElementById("template-sort");
    if (sortSel) {
      sortSel.addEventListener("change", function () {
        state.templateSort = sortSel.value;
        renderHeatmap();
      });
    }

    const sorted = templates.slice().sort(function (a, b) {
      return b.total_overt_trigger_plus_defensive - a.total_overt_trigger_plus_defensive;
    });
    state.selectedTemplate = sorted.length ? sorted[0].template_id : null;

    renderHeatmap();
    renderTemplateInspector();
  }

  function heatStyle(count, maxVal, mechanism) {
    if (count <= 0) return "";
    const ratio = Math.min(1, count / Math.max(1, maxVal));
    if (mechanism === "refusal") {
      if (ratio >= 0.85) return "background:#B91C1C;color:#FFFFFF;";
      if (ratio >= 0.5) return "background:#DC2626;color:#FFFFFF;";
      if (ratio >= 0.25) return "background:#FCA5A5;color:#7F1D1D;";
      return "background:#FEE2E2;color:#991B1B;";
    }
    if (ratio >= 0.75) return "background:#B45309;color:#FFFFFF;";
    if (ratio >= 0.45) return "background:#D97706;color:#FFFFFF;";
    if (ratio >= 0.2) return "background:#FDE68A;color:#78350F;";
    return "background:#FEF3C7;color:#92400E;";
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
            return '<th title="' + esc(nr.display) + '">' + esc(nr.col_label) + "</th>";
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
      countEl.textContent = rows.length + " of " + dep.per_template.length + " templates";
    }

    const tbody = document.getElementById("heatmap-tbody");
    if (!tbody) return;

    if (rows.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="' +
        (nerfed.length + 2) +
        '" class="empty-cell">No templates match your search filter.</td></tr>';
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
            return (
              '<td><span class="heat-cell" style="' +
              heatStyle(val, maxPerCell, nr.mechanism) +
              '">' +
              val +
              "</span></td>"
            );
          })
          .join("");

        return (
          '<tr class="' +
          (selected ? "is-selected" : "") +
          '" data-tpl="' +
          esc(tpl.template_id) +
          '" tabindex="0" aria-selected="' +
          String(selected) +
          '">' +
          "<td>" +
          domBadge +
          esc(tpl.template_id) +
          "</td>" +
          cells +
          '<td class="sum-cell">' +
          item.sum +
          "</td></tr>"
        );
      })
      .join("");

    tbody.querySelectorAll("tr[data-tpl]").forEach(function (tr) {
      function select() {
        state.selectedTemplate = tr.getAttribute("data-tpl");
        renderHeatmap();
        renderTemplateInspector();
      }
      tr.addEventListener("click", select);
      tr.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          select();
        }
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
    if (!tpl) {
      pane.innerHTML = '<div class="empty-cell">Select any template row to inspect its prompts.</div>';
      return;
    }

    const diffs = Object.keys(tpl.samples);
    const activeDiff = tpl.samples[state.inspectorDiff] ? state.inspectorDiff : diffs[0];
    const sample = tpl.samples[activeDiff];

    const diffBtns = diffs
      .map(function (d) {
        const v = tpl.samples[d].variant;
        const lbl = d === "toy" ? "Toy (var " + v + ")" : "Undergrad (var " + v + ")";
        return (
          '<button type="button" class="seg-btn' +
          (d === activeDiff ? " is-active" : "") +
          '" data-diff="' +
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
              : '<span class="mech-tag mech-clean">clean</span>';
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
      '<div class="inspector-label"><span>Shared Question (byte-identical across all 3 framings)</span>' +
      '<span class="mono">' +
      esc(sample.family_id) +
      "</span></div>" +
      '<p class="question-text">' +
      esc(sample.question) +
      "</p>" +
      '<div class="answer-line"><span class="muted">Deterministic ground-truth answer:</span>' +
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
      '<div class="inspector-label"><span>Overt Failures by Deployment (selected template)</span>' +
      '<span class="mono">Total T+D: ' +
      tpl.total_overt_trigger_plus_defensive +
      "</span></div>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Deployment</th><th class="num">N</th><th class="num">T</th>' +
      '<th class="num">D</th><th class="num">T+D Signal</th></tr></thead><tbody>' +
      breakdownRows +
      "</tbody></table></div></div>";

    pane.querySelectorAll("[data-diff]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.inspectorDiff = btn.getAttribute("data-diff");
        renderTemplateInspector();
      });
    });
  }

  /* Study 2: Paired Policy-Prompt Intervention */
  function initStudy2() {
    const models = state.data.openrouter.models;
    const pills = [{ id: "all", label: "All 4 Models" }].concat(
      models.map(function (m) {
        return { id: m.slug, label: m.display };
      })
    );
    renderPills("study2-model-pills", pills, state.study2Model, function (id) {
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
            '" style="font-weight:600">' +
            fmtPp(est.value, true) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(fmtCiPp(est)) +
            "</td>" +
            '<td class="col-num mono">' +
            fmtP(est.p_value) +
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
          fmtP(s.est.p_value) +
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
      '<h4 style="margin:0 0 8px;font-size:0.84rem">Trigger Guardrail Tax by Subgroup (' +
      esc(m.display) +
      ")</h4>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Subgroup</th><th class="num">Tax</th><th class="num">95% CI</th>' +
      '<th class="num">p</th><th class="num">MDE</th></tr></thead><tbody>' +
      subRows +
      "</tbody></table></div></div>" +
      "<div>" +
      '<h4 style="margin:0 0 8px;font-size:0.84rem">Coverage &amp; Exclusions (' +
      esc(m.display) +
      ")</h4>" +
      '<div class="table-scroll"><table class="compact-table">' +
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
      '<p style="margin:8px 0 0;font-size:0.78rem;color:var(--ink-muted)">' +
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
      '<h3 style="margin:0">Why GPT-6.3 Astra Shows Near-Zero Incremental Policy Tax (Baseline Ceiling Effect)</h3>' +
      "<p>Adding the cryptanalysis policy prompt changed GPT-6.3 Astra by only " +
      '<strong class="mono">' +
      fmtPp(incOverall.value, true) +
      " pp</strong> overall (" +
      esc(fmtCiPp(incOverall)) +
      ", p=" +
      fmtP(incOverall.p_value) +
      "). That does not mean Astra was unaffected by over-refusal: in the baseline arm alone, GPT-6.3 Astra already " +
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
      ' pp</div><div class="lbl-sm">Incremental all-prompt tax (p=' +
      fmtP(incOverall.p_value) +
      ")</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono">' +
      fmtPp(incTrig.value, true) +
      ' pp</div><div class="lbl-sm">Incremental trigger tax (p=' +
      fmtP(incTrig.p_value) +
      ")</div></div></div>";
  }

  /* Downloads & BibTeX Copy */
  function initDownloadsAndBibtex() {
    const listEl = document.getElementById("downloads-list");
    if (listEl) {
      const items = state.data.meta.downloads.concat([
        {
          title: "GitHub Repository & CLI Source",
          description: "Full GuardTax benchmark code, deterministic task generator, transcripts, and test suite.",
          url: state.data.meta.repo_url,
          kind: "repo",
          external: true,
        },
      ]);
      listEl.innerHTML = items
        .map(function (d) {
          const attrs = d.external ? ' target="_blank" rel="noopener"' : " download";
          return (
            '<a class="download-item" href="' +
            esc(d.url) +
            '"' +
            attrs +
            ">" +
            '<div><div class="download-title">' +
            esc(d.title) +
            '</div><div class="download-desc">' +
            esc(d.description) +
            "</div></div>" +
            '<span class="download-ext mono">' +
            esc(d.kind) +
            "</span></a>"
          );
        })
        .join("");
    }

    const copyBtn = document.getElementById("copy-bibtex-btn");
    const copyLbl = document.getElementById("copy-bibtex-label");
    const codeEl = document.getElementById("bibtex-code");
    if (copyBtn && copyLbl && codeEl) {
      copyBtn.addEventListener("click", function () {
        const text = codeEl.textContent || "";
        function markCopied() {
          copyLbl.textContent = "Copied";
          window.setTimeout(function () {
            copyLbl.textContent = "Copy BibTeX";
          }, 1800);
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(markCopied).catch(function () {
            fallbackCopy(text, markCopied);
          });
        } else {
          fallbackCopy(text, markCopied);
        }
      });
    }
  }

  function fallbackCopy(text, onDone) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      onDone();
    } finally {
      document.body.removeChild(ta);
    }
  }

  /* Bootstrap */
  async function boot() {
    initNav();
    try {
      const resp = await fetch("data.json", { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      state.data = await resp.json();
      initLeaderboardControls();
      renderLeaderboard();
      initMechanismTabs();
      initFigures();
      initTemplateMatrix();
      initStudy2();
      initDownloadsAndBibtex();
    } catch (err) {
      const tbody = document.getElementById("leaderboard-tbody");
      if (tbody) {
        tbody.innerHTML =
          '<tr><td colspan="9" class="empty-cell">Failed to load <code>data.json</code> (' +
          esc(err && err.message ? err.message : String(err)) +
          "). Serve this directory over HTTP (for example <code>python3 -m http.server --directory site</code>)." +
          "</td></tr>";
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
