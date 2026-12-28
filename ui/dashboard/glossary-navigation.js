// Glossary terms, navigation and the small markdown reader
(() => {
  const W = window.WRL;
  // the glossary lives in the page's own <dl>, so its words stay editable there
  const G = (() => {
    const byKey = new Map();
    const byName = new Map();
    document.querySelectorAll(".wrl-glossary dt").forEach((dt) => {
      const dd = dt.nextElementSibling;
      if (dd?.tagName !== "DD") return;
      const key = dt.textContent.trim();
      const entry = { key, text: dd.textContent.trim() };
      byKey.set(key.toLowerCase(), entry);
      if (dt.dataset.auto === "no") return;
      for (const name of [key, ...(dt.dataset.also ? dt.dataset.also.split("|") : [])]) {
        // acronyms and very short names match only as written; ordinary words in any case
        byName.set(name.toLowerCase(), {
          ...entry,
          name,
          exact: /[A-Z]/.test(name.slice(1)) || name.length <= 3,
        });
      }
    });
    const escaped = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const names = [...byName.values()].map((e) => e.name).sort((a, b) => b.length - a.length);
    const re = names.length
      ? new RegExp(`(?<![\\w/-])(?:${names.map(escaped).join("|")})(?![\\w-])`, "gi")
      : null;
    return { byKey, byName, re };
  })();

  // underline the first use of each glossary term in drawn text
  W.annotate = (root, seen = new Set()) => {
    if (!G.re) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) =>
        node.parentElement.closest("a, button, select, svg, .wrl-term")
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT,
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.nodeValue;
      const out = [];
      let last = 0;
      G.re.lastIndex = 0;
      for (let m = G.re.exec(text); m; m = G.re.exec(text)) {
        const entry = G.byName.get(m[0].toLowerCase());
        if (!entry || (entry.exact && m[0] !== entry.name) || seen.has(entry.key)) continue;
        seen.add(entry.key);
        if (m.index > last) out.push(text.slice(last, m.index));
        const span = W.el("span", "wrl-term", m[0]);
        span.tabIndex = 0;
        span.dataset.term = entry.key;
        out.push(span);
        last = m.index + m[0].length;
      }
      if (out.length) {
        if (last < text.length) out.push(text.slice(last));
        node.replaceWith(...out);
      }
    }
  };
  // where a result signal's figures come from
  W.resultSource = (r) =>
    r.source === "yahoo"
      ? "From Yahoo Finance's quarters, which match the annual report"
      : "From the company's reports";

  W.text = (node, value, seen) => {
    node.textContent = value || "—";
    if (value) W.annotate(node, seen);
  };

  const inline = (text, parent) => {
    const re = /\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|`([^`]+)`/g;
    let last = 0;
    for (let m = re.exec(text); m; m = re.exec(text)) {
      if (m.index > last) parent.append(text.slice(last, m.index));
      if (m[1] != null) {
        const b = document.createElement("b");
        inline(m[1], b);
        parent.append(b);
      } else if (m[2] != null) parent.append(W.link(m[2], m[3]));
      else parent.append(W.el("code", null, m[4]));
      last = re.lastIndex;
    }
    if (last < text.length) parent.append(text.slice(last));
  };
  // paragraphs, bullets (one level of nesting), bold, links and code; everything else is plain text
  W.md = (host, text) => {
    host.replaceChildren();
    if (!text) {
      host.textContent = "—";
      return;
    }
    let list = null;
    let sub = null;
    let item = null;
    for (const raw of String(text).split("\n")) {
      const line = raw.replace(/\\([$~|*_<>])/g, "$1");
      const bullet = /^(\s*)[-*] (.*)$/.exec(line);
      if (bullet) {
        if (!list) {
          list = document.createElement("ul");
          host.append(list);
        }
        const li = document.createElement("li");
        inline(bullet[2], li);
        if (bullet[1].length >= 2 && item) {
          if (!sub) {
            sub = document.createElement("ul");
            item.append(sub);
          }
          sub.append(li);
        } else {
          list.append(li);
          item = li;
          sub = null;
        }
      } else if (line.trim()) {
        list = null;
        sub = null;
        item = null;
        const p = document.createElement("p");
        inline(line.trim(), p);
        host.append(p);
      }
    }
    W.annotate(host);
  };

  // one shared box explains whichever term is pointed at, focused or tapped; a drawing gives a
  // term lines of its own (W.explained) where the glossary has none
  let shown = null;
  const box = () => document.querySelector(".wrl-termtip");
  const hide = () => {
    const tipBox = box();
    if (tipBox) tipBox.style.display = "none";
    shown = null;
  };
  const show = (term) => {
    const tipBox = box();
    const root = term.closest(".wrl");
    const entry =
      term.explained ?? G.byKey.get((term.dataset.term || term.textContent).trim().toLowerCase());
    if (!tipBox || !root || !entry) return;
    const lines = entry.lines ?? [entry.text];
    tipBox.replaceChildren(
      W.el("b", null, entry.key),
      ...lines.map((line) => W.el("span", null, line)),
    );
    tipBox.style.display = "block";
    const at = term.getBoundingClientRect();
    const frame = root.getBoundingClientRect();
    tipBox.style.left = `${Math.max(0, Math.min(at.left - frame.left, frame.width - tipBox.offsetWidth))}px`;
    tipBox.style.top = `${at.bottom - frame.top + 6}px`;
    shown = term;
  };
  // showing the box changes its width, which redraws it: a redraw must leave a shown box alone
  dash.draw("term-tip", (tipBox) => {
    if (!shown) tipBox.style.display = "none";
  });
  document.querySelectorAll(".wrl").forEach((root) => {
    const term = (event) =>
      event.target instanceof Element ? event.target.closest(".wrl-term") : null;
    root.addEventListener("pointerover", (event) => {
      const t = term(event);
      if (t && event.pointerType !== "touch") show(t);
    });
    root.addEventListener("pointerout", (event) => {
      if (term(event) && event.pointerType !== "touch") hide();
    });
    root.addEventListener("focusin", (event) => {
      const t = term(event);
      if (t) show(t);
    });
    root.addEventListener("focusout", (event) => {
      if (term(event)) hide();
    });
    root.addEventListener("click", (event) => {
      const t = term(event);
      if (!t) hide();
      else if (shown === t && event.pointerType === "touch") hide();
      else show(t);
    });
    root.addEventListener("keydown", (event) => {
      if (event.key === "Escape") hide();
    });
  });

  // the position section shows only for a company we hold; a drawing cannot unhide its own section
  W.syncPosition = () => {
    const slug = W.current()?.slug;
    document.querySelectorAll("#co-position-section").forEach((section) => {
      section.hidden = !slug || !W.held().has(slug);
    });
  };
  dash.onData(W.syncPosition);

  // pages: sections of this file, all but one hidden
  W.go = (page, slug, scroll = true) => {
    if (slug) W.state.company = slug;
    W.syncPosition();
    document.querySelectorAll(".wrl-page").forEach((section) => {
      section.hidden = section.id !== page;
    });
    document.querySelectorAll(".wrl-tab").forEach((tab) => {
      if (tab.dataset.page === page) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    });
    hide();
    dash.setLink(page);
    // drawings in a hidden page have not run, and a new company changes every one of them
    const names = new Set();
    document.querySelectorAll(".wrl-page").forEach((section) => {
      if (section.id === page)
        section.querySelectorAll("[data-draw]").forEach((node) => {
          names.add(node.dataset.draw);
        });
    });
    names.forEach((name) => {
      dash.draw(name);
    });
    if (scroll)
      document.querySelectorAll(".wrl").forEach((root) => {
        root.scrollIntoView({ block: "start" });
      });
  };
  document.querySelectorAll("[data-page]").forEach((button) => {
    if (button.tagName === "BUTTON")
      button.addEventListener("click", () => W.go(button.dataset.page));
  });
  document.querySelectorAll("[data-step]").forEach((button) => {
    button.addEventListener("click", () => {
      const list = W.order();
      const at = list.findIndex((c) => c.slug === W.current()?.slug);
      if (list.length)
        W.go(
          "company",
          list[(at + Number(button.dataset.step) + list.length) % list.length].slug,
          false,
        );
    });
  });
  // segmented buttons: data-set names the state they change, data-redraw the drawing that shows it
  document.querySelectorAll("[data-set]").forEach((button) => {
    button.addEventListener("click", () => {
      W.state[button.dataset.set] = button.dataset.value;
      document.querySelectorAll(`[data-set="${button.dataset.set}"]`).forEach((other) => {
        other.setAttribute("aria-pressed", String(other.dataset.value === button.dataset.value));
      });
      button.dataset.redraw.split(" ").forEach((name) => {
        dash.draw(name);
      });
    });
  });
  const pages = new Set([...document.querySelectorAll(".wrl-page")].map((section) => section.id));
  const start = location.hash.slice(1);
  if (start !== "brief" && pages.has(start)) W.go(start, null, false);
  // a print shows every page, each with its drawings
  let before = null;
  window.addEventListener("beforeprint", () => {
    if (before) return;
    before = [...document.querySelectorAll(".wrl-page")].filter((section) => section.hidden);
    before.forEach((section) => {
      section.hidden = false;
    });
  });
  window.addEventListener("afterprint", () => {
    (before ?? []).forEach((section) => {
      section.hidden = true;
    });
    before = null;
  });
})();
