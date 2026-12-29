const form = document.getElementById("ask"), query = document.getElementById("query"), dataset = document.getElementById("dataset");
const go = document.getElementById("go"), statusLine = document.getElementById("status"), result = document.getElementById("result"), steps = document.getElementById("steps");

const say = (text, error = false) => { statusLine.textContent = text; statusLine.classList.toggle("error", error); };
const next = { started: "Reading the question…", classify: "Searching…", retrieve: "Deciding…", hyde: "Choosing a model…", route: "Waiting for the model…", answer: "Finishing…" };

query.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });

document.getElementById("sample").addEventListener("click", async () => {
  try {
    const r = await fetch("/api/sample?dataset=" + dataset.value), d = await r.json();
    if (!r.ok) throw new Error(d.detail);
    query.value = d.query;
    say("");
  } catch (e) { say(e.message || "Could not load a question.", true); }
});

function show(e) {
  if (e.step === "waiting") return say(`${e.reason === "rate limited (HTTP 429)" ? "Rate limited" : "The model server had a problem"}, retrying in ${e.seconds} s…`);
  if (e.step === "error") return say(e.message, true);
  if (e.step === "logged") {
    say(e.status === "no_model" ? "Search finished. No model is configured, so there is no answer. " : "Done. ");
    const a = CERO.el("a", "Open in the query log");
    a.href = "/log/" + e.id;
    return statusLine.append(a);
  }
  CERO.add(steps, e);
  if (next[e.step]) say(next[e.step]);
}

form.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!query.value.trim() || go.disabled) return;
  go.disabled = true; steps.replaceChildren(); result.hidden = false; say("Starting… the first question loads the search index, which takes a little longer.");
  let last = null;
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query: query.value, dataset: dataset.value }) });
    if (!r.ok) throw new Error("The question was not accepted. Use up to 1000 characters.");
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (buffer + value).split("\n");
      buffer = lines.pop();
      for (const line of lines) if (line) { last = JSON.parse(line); show(last); }
    }
    if (!last || !["logged", "error"].includes(last.step)) throw new Error("The connection closed before the answer was finished.");
  } catch (e) {
    say(e instanceof TypeError ? "Cannot reach the CERO server. Is it still running?" : e.message, true);
  } finally { go.disabled = false; }
});
