// Compare, history and checks
(() => {
  const W = window.WRL;

  // horizontal bars from zero, one per company, coloured by our view
  const bars = (el, list, { value, show, label }) => {
    const stance = W.byKey("stance_now");
    const width = Math.max(280, el.clientWidth);
    const rowH = 24;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${list.length * rowH + 26}`)
      .attr("role", "img")
      .attr("aria-label", label);
    el.append(svg.node());
    const names = svg
      .append("g")
      .selectAll("text")
      .data(list)
      .join("text")
      .attr("class", "wrl-click")
      .text((d) => d.company)
      .attr("y", (_, i) => i * rowH + 16)
      .on("click", (_, d) => W.go("company", d.slug));
    const labelW = Math.max(0, ...names.nodes().map((n) => n.getComputedTextLength())) + 10;
    names.attr("x", labelW - 10).attr("text-anchor", "end");
    const values = svg
      .append("g")
      .selectAll("text")
      .data(list)
      .join("text")
      .attr("class", "wrl-strong")
      .text((d) => show(value(d)));
    const valueW = Math.max(0, ...values.nodes().map((n) => n.getComputedTextLength())) + 8;
    const lo = Math.min(0, d3.min(list, value));
    const hi = Math.max(0, d3.max(list, value));
    const x = d3
      .scaleLinear()
      .domain([lo, hi])
      .range([labelW + (lo < 0 ? valueW : 0), width - valueW]);
    const ticks = x.ticks(Math.max(2, Math.floor((width - labelW) / 130)));
    svg
      .append("g")
      .selectAll("line")
      .data(ticks)
      .join("line")
      .attr("x1", (t) => x(t))
      .attr("x2", (t) => x(t))
      .attr("y1", 0)
      .attr("y2", list.length * rowH)
      .style("stroke", (t) => (t === 0 ? "var(--cds-chart-axis)" : "var(--cds-chart-grid)"));
    svg
      .append("g")
      .selectAll("text")
      .data(ticks)
      .join("text")
      .text((t) => show(t, 0))
      .attr("x", (t) => x(t))
      .attr("y", list.length * rowH + 16)
      .attr("text-anchor", "middle");
    const box = W.tip(el);
    const row = svg
      .append("g")
      .selectAll("g")
      .data(list)
      .join("g")
      .attr("class", (d) => `wrl-click wrl-v-${stance.get(d.slug)?.standing ?? "open"}`)
      .on("click", (_, d) => W.go("company", d.slug))
      .on("pointermove", (event, d) => {
        const [px, py] = d3.pointer(event, el);
        box.show(
          [
            d.company,
            `Our view: ${W.STANCE[stance.get(d.slug)?.standing ?? "open"].label}`,
            show(value(d)),
          ],
          px,
          py,
        );
      })
      .on("pointerleave", box.hide);
    row
      .append("rect")
      .attr("x", labelW)
      .attr("width", Math.max(0, width - labelW))
      .attr("y", (_, i) => i * rowH)
      .attr("height", rowH)
      .style("fill", "transparent");
    row
      .append("rect")
      .attr("rx", 3)
      .attr("height", 10)
      .attr("y", (_, i) => i * rowH + 7)
      .attr("x", (d) => Math.min(x(0), x(value(d))))
      .attr("width", (d) => Math.max(1.5, Math.abs(x(value(d)) - x(0))))
      .style("fill", "var(--wrl-c)");
    values
      .attr("y", (_, i) => i * rowH + 16)
      .attr("x", (d) => (value(d) < 0 ? x(value(d)) - 5 : x(value(d)) + 5))
      .attr("text-anchor", (d) => (value(d) < 0 ? "end" : "start"));
  };

  dash.draw("moves-chart", (el) => {
    el.replaceChildren();
    const moves = W.rows("moves");
    if (!moves.length) {
      el.textContent = dash.data("prices").status === "error" ? "The prices failed to load." : "—";
      return;
    }
    const field = W.state.base === "start" ? "since_start_pct" : "since_prev_pct";
    const names = W.byKey("stance_now");
    const list = moves
      .map((m) => ({ ...m, company: names.get(m.slug)?.company ?? m.slug }))
      .sort((a, b) => b[field] - a[field]);
    bars(el, list, {
      value: (d) => d[field],
      show: (v, digits) =>
        digits === 0 ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%` : W.pct(v),
      label: `Share price change by company ${W.state.base === "start" ? "since first review" : "since the round before"}, coloured by our view`,
    });
  });

  dash.draw("own-chart", (el) => {
    el.replaceChildren();
    const parts = W.rows("score_parts").filter((p) => p.part === "history");
    const series = d3.group(W.rows("own_history"), (r) => r.slug);
    const names = W.byKey("stance_now");
    const list = parts
      .map((part) => {
        const rows = (series.get(part.slug) ?? []).filter((r) => r.metric === part.metric);
        const past = rows.filter((r) => !r.latest).map((r) => r.value);
        const today = rows.find((r) => r.latest);
        if (!today || !past.length) return null;
        return {
          slug: part.slug,
          company: names.get(part.slug)?.company ?? part.slug,
          metric: part.metric,
          value: today.value,
          percentile: (100 * past.filter((v) => v <= today.value).length) / past.length,
        };
      })
      .filter(Boolean)
      .sort((a, b) => a.percentile - b.percentile);
    if (!list.length) {
      el.textContent = W.ok("own_history") ? "No company has three years of history yet." : "—";
      return;
    }
    const width = Math.max(300, el.clientWidth);
    const rowH = 24;
    const top = 20;
    const height = top + list.length * rowH + 22;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `Today's multiple against each company's own history, from cheapest against its past: ${list
          .slice(0, 3)
          .map((d) => d.company)
          .join(", ")}`,
      );
    el.append(svg.node());
    const names2 = svg
      .append("g")
      .selectAll("text")
      .data(list)
      .join("text")
      .attr("class", "wrl-click")
      .text((d) => d.company)
      .attr("y", (_, i) => top + i * rowH + 16)
      .on("click", (_, d) => W.go("company", d.slug));
    const labelW = Math.max(0, ...names2.nodes().map((n) => n.getComputedTextLength())) + 12;
    names2.attr("x", labelW - 12).attr("text-anchor", "end");
    const x = d3
      .scaleLinear()
      .domain([0, 100])
      .range([labelW, width - 60]);
    const band = svg.insert("g", ":first-child");
    band
      .append("rect")
      .attr("x", x(0))
      .attr("width", x(25) - x(0))
      .attr("y", top - 4)
      .attr("height", list.length * rowH + 4)
      .style("fill", "var(--color-ok)")
      .style("opacity", 0.08);
    band
      .append("rect")
      .attr("x", x(75))
      .attr("width", x(100) - x(75))
      .attr("y", top - 4)
      .attr("height", list.length * rowH + 4)
      .style("fill", "var(--color-bad)")
      .style("opacity", 0.08);
    band
      .append("text")
      .text("cheaper than usual")
      .attr("x", x(12.5))
      .attr("y", 12)
      .attr("text-anchor", "middle");
    band
      .append("text")
      .text("dearer than usual")
      .attr("x", x(87.5))
      .attr("y", 12)
      .attr("text-anchor", "middle");
    for (const t of [0, 25, 50, 75, 100]) {
      svg
        .append("line")
        .attr("x1", x(t))
        .attr("x2", x(t))
        .attr("y1", top - 4)
        .attr("y2", top + list.length * rowH)
        .style("stroke", t === 50 ? "var(--cds-chart-axis)" : "var(--cds-chart-grid)");
      svg
        .append("text")
        .text(t)
        .attr("x", x(t))
        .attr("y", top + list.length * rowH + 16)
        .attr("text-anchor", "middle");
    }
    const box = W.tip(el);
    const rows = svg
      .append("g")
      .selectAll("g")
      .data(list)
      .join("g")
      .attr("class", (d) => `wrl-click wrl-v-${names.get(d.slug)?.standing ?? "open"}`)
      .on("click", (_, d) => W.go("company", d.slug))
      .on("pointermove", (event, d) => {
        const [px, py] = d3.pointer(event, el);
        box.show(
          [
            d.company,
            `${W.METRIC[d.metric]} ${W.fmt(d.value)}x`,
            `higher than ${Math.round(d.percentile)}% of its past month-ends`,
          ],
          px,
          py,
        );
      })
      .on("pointerleave", box.hide);
    rows
      .append("rect")
      .attr("x", labelW)
      .attr("width", width - labelW)
      .attr("y", (_, i) => top + i * rowH)
      .attr("height", rowH)
      .style("fill", "transparent");
    rows
      .append("circle")
      .attr("cx", (d) => x(d.percentile))
      .attr("cy", (_, i) => top + i * rowH + 12)
      .attr("r", 6)
      .style("fill", "var(--wrl-c)")
      .style("stroke", "var(--color-bg)")
      .style("stroke-width", 2);
    rows
      .append("text")
      .attr("class", "wrl-strong")
      .text((d) => `${Math.round(d.percentile)}`)
      .attr("x", width - 50)
      .attr("y", (_, i) => top + i * rowH + 16);
  });

  // TTM from the company's own reports, TTM, Yahoo from Yahoo's quarters, FY the last fiscal year
  const periodLabel = (v) =>
    v.basis !== "ttm" ? "FY" : v.ttm_source === "yahoo" ? "TTM, Yahoo" : "TTM";

  dash.draw("val-rows", (tbody) => {
    tbody.replaceChildren();
    const stance = W.byKey("stance_now");
    const moves = W.byKey("moves");
    const rank = (v) => W.ORDER.indexOf(stance.get(v.slug)?.standing ?? "open");
    for (const v of [...W.rows("valuation")].sort(
      (a, b) => rank(a) - rank(b) || a.company.localeCompare(b.company),
    )) {
      const tr = tbody.insertRow();
      tr.dataset.key = v.slug;
      const cell = (text, cls) => {
        const td = tr.insertCell();
        td.textContent = text;
        if (cls) td.className = cls;
        return td;
      };
      cell(v.company, "wrl-left");
      const s = stance.get(v.slug)?.standing;
      const view = cell("", "wrl-left");
      if (s) view.append(W.chip(s));
      else view.textContent = "—";
      cell(W.price(v.price));
      cell(v.quote_ccy, "wrl-left");
      const ch = moves.get(v.slug)?.since_start_pct;
      cell(W.pct(ch), ch == null ? "" : ch >= 0 ? "wrl-good" : "wrl-bad");
      const range = cell("", "wrl-left");
      const bar = W.el("span", "wrl-range");
      bar.setAttribute("aria-hidden", "true");
      const tick = document.createElement("i");
      tick.style.left = `calc(${Math.max(0, Math.min(100, v.wk52_pos_pct ?? 0))}% - 1px)`;
      bar.append(tick);
      range.append(bar, `${W.fmt(v.wk52_pos_pct, 0)}%`);
      cell(W.fmt(v.market_cap_eur_bn, 2));
      cell(v.pe != null && v.pe < 0 ? "n/m" : W.fmt(v.pe));
      cell(v.ev_ebitda != null && v.ev_ebitda < 0 ? "n/m" : W.fmt(v.ev_ebitda));
      cell(v.fcf_yield_pct == null ? "—" : `${W.fmt(v.fcf_yield_pct)}%`);
      cell(W.fmt(v.net_debt_ebitda));
      const period = cell(
        v.fin_period_end
          ? `${d3.utcFormat("%b %Y")(W.parse(v.fin_period_end))} (${periodLabel(v)})`
          : "—",
        "wrl-left",
      );
      if (v.fiscal_year_ratios)
        period.append(
          W.el(
            "span",
            "wrl-sub",
            `${v.fiscal_year_ratios}: ${d3.utcFormat("%b %Y")(W.parse(v.fiscal_year_end))} (FY)`,
          ),
        );
    }
  });

  dash.draw("legend", (el) => {
    el.replaceChildren();
    for (const key of ["first review", "strengthened", "weakened", "mixed", "unchanged"]) {
      const c = W.CHANGE[key];
      const item = document.createElement("span");
      item.style.setProperty("--wrl-c", c.color);
      item.append(W.el("b", null, c.glyph), c.label);
      el.append(item);
    }
  });

  const defaultSelection = (log) => {
    const last = W.latestRound(log);
    const moved = log.filter((r) => r.date === last && r.change !== "unchanged");
    const pick = moved.length ? moved[0] : log.filter((r) => r.change !== "unchanged").at(-1);
    return pick ? log.indexOf(pick) : log.length - 1;
  };

  dash.draw("round-grid", (el) => {
    el.replaceChildren();
    const log = W.rows("research_log");
    if (!log.length) {
      el.textContent = W.ok("research_log") ? "No notes yet." : "—";
      return;
    }
    if (W.state.selected == null) W.state.selected = defaultSelection(log);
    const dates = W.rounds();
    const cellOf = new Map(log.map((r, i) => [`${r.slug}|${r.date}`, i]));
    const rank = (s) => W.ORDER.indexOf(s.standing);
    const companies = [...W.rows("stance_now")].sort(
      (a, b) => rank(a) - rank(b) || a.company.localeCompare(b.company),
    );
    const table = W.el("table", "wrl-grid");
    const head = table.createTHead().insertRow();
    head.append(
      W.el("th", "wrl-name", "Company"),
      ...dates.map((d) => W.el("th", null, W.day(W.parse(d)))),
      W.el("th", "wrl-name", "Now"),
    );
    const body = table.createTBody();
    for (const s of companies) {
      const tr = body.insertRow();
      tr.insertCell().append(W.el("span", "wrl-name", s.company));
      tr.cells[0].className = "wrl-name";
      for (const d of dates) {
        const td = tr.insertCell();
        const i = cellOf.get(`${s.slug}|${d}`);
        if (i == null) continue;
        const c = W.CHANGE[log[i].change] ?? W.CHANGE.unchanged;
        const btn = W.el("button", "wrl-cell", c.glyph);
        btn.type = "button";
        btn.style.setProperty("--wrl-c", c.color);
        btn.dataset.source = "research_log";
        btn.dataset.field = "change";
        btn.dataset.row = String(i);
        btn.setAttribute("aria-label", `${s.company}, ${W.day(W.parse(d))}: ${c.label}`);
        btn.setAttribute("aria-pressed", String(i === W.state.selected));
        btn.addEventListener("click", () => {
          W.state.selected = i;
          el.querySelectorAll(".wrl-cell").forEach((b) => {
            b.setAttribute("aria-pressed", String(b === btn));
          });
          dash.draw("note");
        });
        td.append(btn);
      }
      const now = tr.insertCell();
      now.className = "wrl-name";
      const chip = W.chip(s.standing);
      chip.dataset.source = "stance_now";
      chip.dataset.field = "standing";
      chip.dataset.where = `slug=${s.slug}`;
      now.append(chip);
    }
    el.append(table);
  });

  dash.draw("note", (el) => {
    el.replaceChildren();
    const log = W.rows("research_log");
    if (!log.length) {
      el.textContent = "—";
      return;
    }
    const i = W.state.selected ?? defaultSelection(log);
    const r = log[i];
    const c = W.CHANGE[r.change] ?? W.CHANGE.unchanged;
    const seen = new Set();
    const field = (tag, name, text, cls) => {
      const node = W.el(tag, cls);
      node.dataset.source = "research_log";
      node.dataset.field = name;
      node.dataset.row = String(i);
      if (tag === "p") W.text(node, text, seen);
      else node.textContent = text;
      return node;
    };
    const head = W.el("div", "wrl-note-head");
    const chip = field("span", "change", c.label, "wrl-chip");
    chip.style.setProperty("--wrl-c", c.color);
    head.append(
      field("span", "company", r.company, "wrl-note-company"),
      field("span", "date", W.day(W.parse(r.date)), "wrl-muted"),
      chip,
    );
    const source = W.el("p");
    source.append(W.link(r.source_title, r.source_url));
    const open = W.el("button", "wrl-btn", "Read the company breakdown");
    open.type = "button";
    open.addEventListener("click", () => W.go("company", r.slug));
    el.append(
      head,
      W.el("p", "wrl-label", "New evidence"),
      field("p", "evidence", r.evidence),
      W.el("p", "wrl-label", "Effect on our view"),
      field("p", "effect", r.effect),
    );
    // a review that moved the view names its grounds: the checks it judged, an event, or both
    if (r.grounds) {
      const label = W.el("p", "wrl-label");
      label.append(W.term("Grounds"));
      el.append(
        label,
        field("p", "grounds", `${r.grounds.charAt(0).toUpperCase()}${r.grounds.slice(1)}`),
      );
    }
    el.append(W.el("p", "wrl-label", "Source"), source, open);
  });

  dash.draw("check-rows", (tbody) => {
    tbody.replaceChildren();
    const stance = W.byKey("stance_now");
    const open = W.rows("checks").filter((c) => c.status === "open");
    if (!open.length) {
      const td = tbody.insertRow().insertCell();
      td.colSpan = 4;
      td.className = "wrl-left wrl-muted";
      td.textContent = W.ok("checks") ? "No open checks." : "—";
      return;
    }
    const seen = new Set();
    for (const c of open) {
      const tr = tbody.insertRow();
      tr.dataset.key = c.key;
      const cell = (text, cls) => {
        const td = tr.insertCell();
        td.className = cls;
        if (text != null) td.textContent = text;
        return td;
      };
      cell(c.company, "wrl-left");
      const s = stance.get(c.slug)?.standing;
      const view = cell(null, "wrl-left");
      if (s) view.append(W.chip(s));
      else view.textContent = "—";
      W.text(cell(null, "wrl-left wrl-wrap"), c.question, seen);
      cell(
        c.due ? W.fullDay(W.parse(c.due)) : "Not announced",
        c.due ? "wrl-left" : "wrl-left wrl-muted",
      );
    }
  });
})();
