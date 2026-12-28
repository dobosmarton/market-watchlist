// Track record: how the saved scores did, what followed the reviews that moved our view, and
// the parts tried on the past (own history in a section of its own, the others in one table)
dash.calc("backtest_gap", {
  title: "Cheap minus expensive, own-history test",
  description:
    "Per period and comparison: the average result where the own-history part said cheap (+1 or more) minus where it said expensive (-1 or less), in percentage points.",
  inputs: ["history_backtest"],
  fn: (backtest) =>
    backtest.map((r) => ({
      key: r.key,
      horizon: r.horizon,
      benchmark: r.benchmark,
      cheap_minus_dear_pct:
        r.high_avg_excess_pct == null || r.low_avg_excess_pct == null
          ? null
          : Math.round((r.high_avg_excess_pct - r.low_avg_excess_pct) * 10) / 10,
    })),
});

(() => {
  const W = window.WRL;
  const SAME_WITHIN = 1; // points: a smaller gap between cheap and expensive reads as "about the same"
  const BENCHES = ["peers", "index"];
  const BUCKETS = [
    { field: "high", label: "Looked cheap", colour: dash.colors[0] },
    { field: "mid", label: "In between", colour: "var(--cds-chart-muted)" },
    { field: "low", label: "Looked expensive", colour: dash.colors[1] },
  ];
  const BENCH = { peers: "similar companies", index: "the world stock market" };
  const VERDICT = { buy: "Buy", hold: "Hold", sell: "Sell", none: "No verdict" };
  const PART = new Map(W.PARTS.map((p) => [p.key, p.label]));
  const signed = (v, digits = 1) =>
    v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`;
  const after = (r) => `${r.horizon} months`;
  const bench = () => W.state.bench;
  const forBench = (id) => W.rows(id).filter((r) => r.benchmark === bench());
  const yearRow = (id, b) => (dash.data(id).data ?? []).find((r) => r.key === `12|history|${b}`);

  // what shows depends on whether a result is known and on the comparison picked; a drawing
  // cannot unhide its own container, so this runs before the drawings
  const sync = () => {
    const known = W.rows("track_verdicts").length > 0;
    document.querySelectorAll("#track-verdicts").forEach((section) => {
      section.hidden = !known;
    });
    document.querySelectorAll("#track-early").forEach((note) => {
      note.hidden = known;
    });
    document.querySelectorAll("[data-bench]").forEach((node) => {
      node.hidden = node.dataset.bench !== bench();
    });
  };
  dash.onData(sync);

  const status = (name, show) =>
    dash.draw(name, (el) => {
      const row = W.rows("track_status")[0];
      el.textContent = row ? show(row) : "—";
    });
  status("track-since", (r) => (r.since ? W.fullDay(W.parse(r.since)) : "—"));
  status("track-days", (r) => String(r.days ?? 0));
  status("track-due", (r) => (r.next_outcome_due ? W.fullDay(W.parse(r.next_outcome_due)) : "—"));

  // the next date a result arrives for each waiting period
  dash.draw("track-timeline", (ul) => {
    ul.replaceChildren();
    const waiting = d3
      .rollups(
        W.rows("score_cohorts").filter((c) => c.known < c.companies),
        (rows) => d3.min(rows, (c) => c.due),
        (c) => c.horizon,
      )
      .sort((a, b) => d3.ascending(a[1], b[1]));
    if (!waiting.length) {
      ul.append(W.el("li", null, W.ok("score_cohorts") ? "No result is waiting." : "—"));
      return;
    }
    for (const [horizon, due] of waiting) {
      ul.append(
        W.el("li", null, `${W.fullDay(W.parse(due))}: how the scores did after ${horizon} months`),
      );
    }
  });

  // the result of the test in words and its two numbers, for each comparison
  for (const b of BENCHES) {
    dash.draw(`bt-word-${b}`, (el) => {
      const gap = yearRow("backtest_gap", b)?.cheap_minus_dear_pct;
      el.textContent =
        gap == null
          ? "—"
          : gap > SAME_WITHIN
            ? "better"
            : gap < -SAME_WITHIN
              ? "worse"
              : "about the same";
    });
    dash.draw(`bt-cheap-${b}`, (el) => {
      el.textContent = signed(yearRow("history_backtest", b)?.high_avg_excess_pct);
    });
    dash.draw(`bt-dear-${b}`, (el) => {
      el.textContent = signed(yearRow("history_backtest", b)?.low_avg_excess_pct);
    });
  }
  // the shared button handler has set the comparison; show its sentences and fill them
  document.querySelectorAll('[data-set="bench"]').forEach((button) => {
    button.addEventListener("click", () => {
      sync();
      ["word", "cheap", "dear"].forEach((part) => {
        dash.draw(`bt-${part}-${bench()}`);
      });
    });
  });

  // a table body: one row per data row, each cell built by its column's function
  const fill = (tbody, list, columns, empty) => {
    tbody.replaceChildren();
    if (!list.length) {
      const td = tbody.insertRow().insertCell();
      td.colSpan = columns.length;
      td.className = "wrl-left wrl-muted";
      td.textContent = empty;
      return;
    }
    for (const r of list) {
      const tr = tbody.insertRow();
      tr.dataset.key = r.key;
      if (r.meaningful === false) tr.className = "wrl-early";
      for (const [show, cls] of columns) {
        const td = tr.insertCell();
        td.className = cls ?? "";
        const shown = show(r);
        td.append(...(Array.isArray(shown) ? shown : [shown]));
      }
    }
  };
  const early = (r) => (r.meaningful ? String(r.months) : `${r.months} · too early`);

  dash.draw("verdict-rows", (tbody) =>
    fill(
      tbody,
      forBench("track_verdicts"),
      [
        [after, "wrl-left"],
        [(r) => r.bet, "wrl-left"],
        [(r) => VERDICT[r.verdict] ?? r.verdict, "wrl-left"],
        [(r) => String(r.observations)],
        [(r) => signed(r.avg_excess_pct)],
        [(r) => (r.hit_pct == null ? "—" : `${r.hit_pct}%`)],
        [early],
      ],
      W.ok("track_verdicts") ? "No result is known yet." : "—",
    ),
  );

  dash.draw("part-rows", (tbody) =>
    fill(
      tbody,
      forBench("track_parts"),
      [
        [after, "wrl-left"],
        [(r) => PART.get(r.part) ?? r.part, "wrl-left"],
        [(r) => signed(r.high_avg_excess_pct)],
        [(r) => signed(r.mid_avg_excess_pct)],
        [(r) => signed(r.low_avg_excess_pct)],
        [early],
      ],
      W.ok("track_parts") ? "No result is known yet." : "—",
    ),
  );

  // what followed each review that moved our view, from the first research round on
  dash.draw("view-rows", (tbody) =>
    fill(
      tbody,
      forBench("track_views"),
      [
        [after, "wrl-left"],
        [(r) => (W.CHANGE[r.change] ?? { label: r.change }).label, "wrl-left"],
        [(r) => String(r.reviews)],
        [(r) => signed(r.avg_excess_pct)],
        [(r) => (r.hit_pct == null ? "—" : `${r.hit_pct}%`)],
        [early],
      ],
      W.ok("track_views")
        ? "No result is known yet: a review shows its first one three months after the end of its month."
        : "—",
    ),
  );

  // the composite first, then each part graded from filed figures, each over its periods
  const TESTED = new Map([["composite", "Composite of the tested parts"], ...PART]);
  const testedOrder = [...TESTED.keys()];
  // a tested part's name, explained by the glossary entry of that name, or of these
  const ENTRY = { composite: "Composite backtest", dilution: "Dilution in the score" };
  const partName = (r) => {
    const label = TESTED.get(r.part) ?? r.part;
    return W.term(ENTRY[r.part] ?? label, label);
  };
  // an average hangs on one company when it has no other, or when leaving that one out swaps
  // the sign by more than a rounding
  const TURNS_BY = 5; // points
  const hangsOnOne = (r, group) => {
    const average = r[`${group}_avg_excess_pct`];
    const without = r[`${group}_without_pct`];
    return (
      r[`${group}_companies`] === 1 ||
      (without != null && average * without < 0 && Math.abs(average - without) >= TURNS_BY)
    );
  };
  const companyCount = (n) => `${n} ${n === 1 ? "company" : "companies"}`;
  // a group's average, with the middle result and the number of companies behind it
  const groupCell = (group, name) => (r) => {
    const average = r[`${group}_avg_excess_pct`];
    if (average == null) return "—";
    const companies = r[`${group}_companies`];
    const without = r[`${group}_without_pct`];
    const lines = [`${companyCount(companies)}, ${r[`${group}_n`]} company-months.`];
    if (without != null)
      lines.push(
        `Without ${r[`${group}_leans_on`]}, which moves it most, the average is ${signed(without)}.`,
      );
    return [
      W.explained(
        `${hangsOnOne(r, group) ? "⚠ " : ""}${signed(average)}`,
        `${TESTED.get(r.part) ?? r.part}, ${after(r)}: ${name}`,
        lines,
      ),
      W.el(
        "span",
        "wrl-sub",
        `middle ${signed(r[`${group}_median_excess_pct`])}, ${companyCount(companies)}`,
      ),
    ];
  };
  dash.draw("parts-backtest-warning", (p) => {
    const averages = forBench("parts_backtest").flatMap((r) =>
      ["high", "mid", "low"]
        .filter((g) => r[`${g}_avg_excess_pct`] != null)
        .map((g) => ({ companies: r[`${g}_companies`], hangs: hangsOnOne(r, g) })),
    );
    if (!averages.length) {
      p.textContent = "—";
      return;
    }
    p.textContent =
      `Few companies stand behind each average, from ${d3.min(averages, (a) => a.companies)} to ${d3.max(averages, (a) => a.companies)}. ` +
      `${averages.filter((a) => a.hangs).length} of the ${averages.length} averages (marked ⚠) hang on a single company: it is the only one, or without it the plus turns to a minus or the other way round.`;
  });
  dash.draw("parts-backtest-rows", (tbody) =>
    fill(
      tbody,
      forBench("parts_backtest").sort(
        (a, b) =>
          testedOrder.indexOf(a.part) - testedOrder.indexOf(b.part) || a.horizon - b.horizon,
      ),
      [
        [partName, "wrl-left"],
        [after, "wrl-left"],
        [groupCell("high", "when it said good")],
        [groupCell("mid", "when neutral")],
        [groupCell("low", "when it said bad")],
        [(r) => signed(r.mean_ic, 2)],
        [early],
      ],
      W.ok("parts_backtest") ? "Not enough history yet." : "—",
    ),
  );

  dash.draw("backtest-rows", (tbody) => {
    const gap = new Map(
      (dash.data("backtest_gap").data ?? []).map((r) => [r.key, r.cheap_minus_dear_pct]),
    );
    fill(
      tbody,
      forBench("history_backtest"),
      [
        [after, "wrl-left"],
        [(r) => String(r.months)],
        [(r) => String(r.high_n)],
        [(r) => String(r.mid_n)],
        [(r) => String(r.low_n)],
        [(r) => signed(gap.get(r.key))],
        [(r) => signed(r.mean_ic, 2)],
      ],
      W.ok("history_backtest") ? "Not enough history yet." : "—",
    );
  });

  // bars from zero, named at the left: per period, the average result of each group of shares
  dash.draw("backtest-chart", (el) => {
    el.replaceChildren();
    const rows = forBench("history_backtest");
    if (!rows.length) {
      el.textContent =
        dash.data("history_backtest").status === "error" ? "The test failed to load." : "—";
      return;
    }
    const bars = rows
      .flatMap((r) =>
        BUCKETS.map((bucket) => ({
          horizon: r.horizon,
          bucket,
          value: r[`${bucket.field}_avg_excess_pct`],
          n: r[`${bucket.field}_n`],
        })),
      )
      .filter((d) => d.value != null);
    const width = Math.max(280, el.clientWidth);
    const barH = 16;
    const gap = 6;
    const headH = 24;
    const groupH = headH + BUCKETS.length * (barH + gap) + 12;
    const bottom = rows.length * groupH;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${bottom + 22}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `Average result against ${BENCH[bench()]} of shares that looked cheap, in between or expensive against their own past, after 3, 6 and 12 months`,
      );
    el.append(svg.node());
    const top = (d) =>
      rows.findIndex((r) => r.horizon === d.horizon) * groupH +
      headH +
      BUCKETS.indexOf(d.bucket) * (barH + gap);
    const names = svg
      .append("g")
      .selectAll("text")
      .data(bars)
      .join("text")
      .text((d) => d.bucket.label)
      .attr("y", (d) => top(d) + barH - 4);
    const labelW = Math.max(0, ...names.nodes().map((n) => n.getComputedTextLength())) + 12;
    const values = svg
      .append("g")
      .selectAll("text")
      .data(bars)
      .join("text")
      .attr("class", "wrl-strong")
      .text((d) => signed(d.value));
    const valueW = Math.max(0, ...values.nodes().map((n) => n.getComputedTextLength())) + 8;
    const lo = Math.min(
      0,
      d3.min(bars, (d) => d.value),
    );
    const hi = Math.max(
      0,
      d3.max(bars, (d) => d.value),
    );
    const x = d3
      .scaleLinear()
      .domain([lo, hi])
      .range([labelW + (lo < 0 ? valueW : 0), width - valueW]);
    const ticks = x.ticks(Math.max(2, Math.floor((width - labelW) / 120)));
    svg
      .insert("g", ":first-child")
      .selectAll("line")
      .data(ticks)
      .join("line")
      .attr("x1", (t) => x(t))
      .attr("x2", (t) => x(t))
      .attr("y1", 0)
      .attr("y2", bottom)
      .style("stroke", (t) => (t === 0 ? "var(--cds-chart-axis)" : "var(--cds-chart-grid)"));
    svg
      .append("g")
      .selectAll("text")
      .data(ticks)
      .join("text")
      .text((t) => signed(t, 0))
      .attr("x", (t) => x(t))
      .attr("y", bottom + 16)
      .attr("text-anchor", "middle");
    svg
      .append("g")
      .selectAll("text")
      .data(rows)
      .join("text")
      .attr("class", "wrl-strong")
      .text((r) => `After ${after(r)}`)
      .attr("x", 0)
      .attr("y", (_, i) => i * groupH + 15)
      .style("font-weight", "var(--cds-font-weight-medium)");
    const box = W.tip(el);
    const bar = svg
      .append("g")
      .selectAll("g")
      .data(bars)
      .join("g")
      .on("pointermove", (event, d) => {
        const [px, py] = d3.pointer(event, el);
        box.show(
          [
            `${d.bucket.label}, after ${after(d)}`,
            `${signed(d.value)} points against ${BENCH[bench()]}`,
            `Average of ${d.n} cases`,
          ],
          px,
          py,
        );
      })
      .on("pointerleave", box.hide);
    bar
      .append("rect")
      .attr("x", 0)
      .attr("width", width)
      .attr("y", (d) => top(d) - gap / 2)
      .attr("height", barH + gap)
      .style("fill", "transparent");
    bar
      .append("rect")
      .attr("rx", 4)
      .attr("height", barH)
      .attr("y", top)
      .attr("x", (d) => Math.min(x(0), x(d.value)))
      .attr("width", (d) => Math.max(1.5, Math.abs(x(d.value) - x(0))))
      .style("fill", (d) => d.bucket.colour);
    values
      .attr("y", (d) => top(d) + barH - 4)
      .attr("x", (d) => (d.value < 0 ? x(d.value) - 5 : x(d.value) + 5))
      .attr("text-anchor", (d) => (d.value < 0 ? "end" : "start"));
  });
})();
