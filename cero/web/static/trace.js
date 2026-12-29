// Draws the pipeline's steps. Used by the Ask page (live) and the detail page (saved).
// Model output and passages are untrusted, so everything goes in as text, never as HTML.
const CERO = (() => {
  const el = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  const num = (v, d = 3) => (v === null || v === undefined ? "–" : Number(v.toPrecision(d)).toString());
  const mwh = (v) => (v === null || v === undefined ? "not available" : num(v * 1000) + " mWh");
  const facts = (rows) => {
    const dl = el("dl", null, "facts");
    for (const [name, value, hint] of rows) {
      const box = el("div");
      const dd = el("dd", value);
      if (hint) dd.append(el("small", hint));
      box.append(el("dt", name), dd);
      dl.append(box);
    }
    return dl;
  };
  const section = (title, ...children) => {
    const s = el("section", null, "step");
    const body = el("div");
    body.append(...children.filter(Boolean));
    s.append(el("h3", title), body);
    return s;
  };
  const table = (head, rows) => {
    const wrap = el("div", null, "scroll"), t = el("table"), thead = el("thead"), tr = el("tr"), tb = el("tbody");
    head.forEach((h) => tr.append(el("th", h)));
    thead.append(tr);
    rows.forEach((r) => { const x = el("tr"); r.forEach((c) => x.append(el("td", c, "num"))); tb.append(x); });
    t.append(thead, tb); wrap.append(t);
    return wrap;
  };

  const draw = {
    classify: (e) => e.unavailable ? section("Classify", el("p", e.unavailable, "muted")) : section("Classify",
      facts([["Complexity", num(e.complexity), "0 simple, 1 complex"], ["Needs looking up", num(e.retrieval_dependence), "0 no, 1 yes"],
        ["Classifier", e.classifier === "a" ? "Local" : "Small model"]]), e.note ? el("p", e.note, "muted") : null),
    retrieve: (e) => {
      if (e.skipped) return section("Search", el("p", e.skipped));
      const list = el("ol", null, "sources");
      e.sources.forEach((s) => {
        const li = el("li"), d = el("details");
        d.append(el("summary", s.title || s.text.slice(0, 90) + "…"), el("p", s.text));
        li.append(d); list.append(li);
      });
      return section("Search", el("p", `Kept ${e.sources.length} passages. Best similarity ${num(e.relevance)}.`), list);
    },
    hyde: (e) => section("HyDE", el("p", e.used ? `Used: ${e.reason}.` : e.unavailable ? `Would run: ${e.reason}. ${e.unavailable}` : `Not used: ${e.reason.replace(/^not needed: /, "")}.`),
      e.used ? el("p", e.changed ? "The second search changed the passages." : "The second search found the same passages.", "muted") : null,
      e.passage ? (() => { const d = el("details"); d.append(el("summary", "Passage the small model wrote"), el("p", e.passage)); return d; })() : null),
    route: (e) => {
      const tiers = Object.entries(e.scores || {});
      return section("Route", el("p", `Chose the ${e.tier} model. ${e.reason}`), tiers.length ? table(
        ["Tier", "Expected quality", "Expected energy", "Score (lower is better)", "Above minimum quality"],
        tiers.map(([t, s]) => [t, num(s.quality), mwh(s.energy), num(s.score), s.allowed ? "yes" : "no"])) : null);
    },
    answer: (e) => section(e.escalate_to ? `Answer from ${e.tier}, not trusted` : "Answer", el("p", e.answer || "(empty answer)", "answer"),
      facts([["Model", e.tier, e.model], ["Confidence", num(e.confidence), e.threshold === null ? "last step, no threshold" : `threshold ${num(e.threshold)}`]]),
      e.escalate_to ? el("p", `Confidence is below the threshold, so the ${e.escalate_to} model answers next.`) : null),
    no_model: (e) => section("Answer", el("p", e.message), el("p", "Fill the slots in config/models.yaml to get answers. Steps: docs/adding_models.md.", "muted")),
    totals: (e) => {
      const called = e.calls.length > 0;
      const range = called && e.api_wh_min !== e.api_wh_max ? ` Range ${mwh(e.api_wh_min)} to ${mwh(e.api_wh_max)}.` : "";
      const carbon = (v) => (v === null || v === undefined ? "not available" : num(v * 1000) + " mg CO2e");
      return section("Energy and carbon", facts([
        ["Local energy", mwh(e.local_wh), e.local_label],
        ["API energy", called ? mwh(e.api_wh) : "no model calls", called ? "estimated with EcoLogits." + range : null],
        ["Local carbon", carbon(e.local_gco2), "local grid, India"],
        ["API carbon", called ? carbon(e.api_gco2) : "no model calls", called ? "estimated, world average grid" : null],
        ["Time", num(e.latency_s) + " s", "rate-limit waits not counted"],
        ["Cost", !called ? "none" : e.ref_cost === null ? "no published price" : num(e.ref_cost), !called ? null : e.actual_cost > 0 ? `actually paid ${num(e.actual_cost)}` : "reference price, not paid"],
      ]));
    },
  };
  return { el, add: (root, e) => { if (draw[e.step]) root.append(draw[e.step](e)); } };
})();
