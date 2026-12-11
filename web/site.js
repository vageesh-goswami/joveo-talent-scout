const view = document.querySelector("#view");
const notice = document.querySelector("#notice");
const samples = [
  {
    id: "clear",
    stamp: "IN",
    title: "Data Analyst",
    location: "Bengaluru",
    count: 25,
  },
  {
    id: "ambiguous",
    stamp: "US",
    title: "Mechanical Engineer",
    location: "Austin, Texas",
    count: 48,
  },
];
let current = readStorage(sessionStorage, "scout.active", null);
let library = readStorage(localStorage, "scout.library", []);
let live = false;
let sampleGeneration = 0;
function readStorage(storage, key, fallback) {
  try {
    return JSON.parse(storage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}
function store(storage, key, value) {
  try {
    storage.setItem(key, JSON.stringify(value));
  } catch {
    /* Research can continue when browser storage is full. */
  }
}
function esc(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
}
function sourceLink(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? esc(url.href) : "";
  } catch {
    return "";
  }
}
function message(text) {
  notice.textContent = text;
  notice.hidden = !text;
}
async function api(path, body) {
  const response = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail.map((x) => x.msg).join(" ")
          : "The server could not finish this request. Please try again.",
    );
  }
  return data;
}
function sampleCard(item) {
  return `<a class="sample-card" href="#sample/${item.id}"><span class="stamp">${item.stamp}</span><span><span class="card-name">${item.title}</span><span class="card-note">${item.location} · ${item.count} relevant ads</span></span><span class="card-arrow">↗</span></a>`;
}
function resetNavigation(route) {
  const lib =
    route === "library" ||
    route.startsWith("sample/") ||
    route.startsWith("saved/");
  for (const [id, active] of [
    ["nav-library", lib],
    ["nav-desk", !lib],
  ]) {
    const node = document.getElementById(id);
    node.classList.toggle("active", active);
    if (active) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  }
  const title = lib ? "Brief library" : "Research desk";
  document.querySelector("#where").textContent = title;
  document.title = title + " · Market Scout";
  message("");
}
function navigate(route) {
  if (location.hash === "#" + route) render();
  else location.hash = route;
}
function desk() {
  view.replaceChildren(
    document.querySelector("#desk-template").content.cloneNode(true),
  );
  document.querySelector("#preview-cards").innerHTML = samples
    .map(sampleCard)
    .join("");
  const form = document.getElementById("request-form");
  const fields = () => {
    const isLive = form.elements.mode.value === "live";
    document.getElementById("demo-controls").hidden = isLive;
    document.getElementById("live-controls").hidden = !isLive;
    document.getElementById("request").required = isLive;
    if (isLive && !live) {
      document.getElementById("live-hint").textContent =
        "Checking availability when you submit. The offline demo is always available.";
    }
  };
  form.addEventListener("change", fields);
  form.onsubmit = async (event) => {
    event.preventDefault();
    const mode = form.elements.mode.value;
    const request = document
      .getElementById(mode === "live" ? "request" : "sample")
      .value.trim();
    if (!request) {
      message("Enter a role and location.");
      return;
    }
    await submit(
      form,
      "/api/runs",
      { mode, request },
      { mode, request },
      "Preparing your plan…",
    );
  };
}
function libraryPage() {
  view.innerHTML = `<h1 class="page-title">Brief library</h1><p class="subtitle">Explore completed research and the listings behind each finding.</p><div class="section-head"><h2>Live samples</h2></div><div class="sample-grid">${samples.map(sampleCard).join("")}</div><section class="library-preview"><div class="section-head"><h2>Your briefs</h2></div>${library.length ? `<div class="sample-grid">${library.map((item) => `<a class="sample-card" href="#saved/${esc(item.id)}"><span class="stamp">${item.brief.run_notes.mode === "demo" ? "D" : "L"}</span><span><span class="card-name">${esc(item.brief.role || "Unresolved request")}</span><span class="card-note">${esc(item.brief.location)} · ${esc(item.brief.run_notes.as_of)} · ${esc(item.brief.run_notes.mode)}</span></span><span class="card-arrow">↗</span></a>`).join("")}</div>` : '<p class="panel hint">Completed briefs from this browser will appear here.</p>'}</section>`;
}
async function submit(form, path, payload, meta, label) {
  const button = form.querySelector("button[type=submit]");
  if (button.disabled) return;
  const old = button.innerHTML;
  button.disabled = true;
  button.classList.add("busy");
  button.textContent = label;
  message(label);
  try {
    const data = await api(path, payload);
    current = { ...meta, ...data, id: meta.id || crypto.randomUUID() };
    store(sessionStorage, "scout.active", current);
    if (data.stage === "brief") {
      library = [current, ...library.filter((x) => x.id !== current.id)].slice(
        0,
        6,
      );
      store(localStorage, "scout.library", library);
    }
    if (form.isConnected) navigate("run");
  } catch (error) {
    if (form.isConnected) message(error.message);
  } finally {
    if (form.isConnected) {
      button.disabled = false;
      button.classList.remove("busy");
      button.innerHTML = old;
    }
  }
}
function runPage() {
  if (!current) {
    navigate("desk");
    return;
  }
  if (current.stage === "brief") {
    showBrief(current);
    return;
  }
  const meta = { id: current.id, request: current.request, mode: current.mode };
  const isPlan = current.stage === "plan";
  const title = isPlan ? "Review search plan" : "Clarify the request";
  const p = current.plan;
  view.innerHTML = `<a class="back" href="#desk">← Research desk</a><h1 class="page-title">${title}</h1><p class="subtitle">${esc(current.request)} · ${current.mode === "demo" ? "Offline demo" : "Live research"}</p><section class="panel"><form id="review-form">${
    isPlan
      ? `
 <div><label for="titles">Search titles, one per line</label><textarea id="titles" rows="3" required maxlength="1004">${esc(p.titles.join("\n"))}</textarea></div>
 <div><label for="loc">City or region · ${esc(p.country.toUpperCase())}</label><input id="loc" required maxlength="150" value="${esc(p.location)}"></div>
 <div class="edit-grid">${[
   ["days", "Initial window (days)", 30],
   ["target", "Target ads per pass", 300],
   ["minimum", "Minimum relevant ads", 300],
 ]
   .map(
     ([id, name, max]) =>
       `<div><label for="${id}">${name}</label><input type="number" id="${id}" min="1" max="${max}" required value="${esc(p[id])}"></div>`,
   )
   .join("")}</div>
 <p class="hint">A thin sample can trigger two wider searches, at 60 and 90 days.</p>`
      : `<div>${current.questions.map((q) => `<p class="question">${esc(q)}</p>`).join("")}</div><div><label for="answer">Your answer</label><textarea id="answer" rows="3" required maxlength="2000" placeholder="${current.mode === "demo" ? "Mechanical Engineer, Austin, Texas, USA." : "Add the missing details"}"></textarea></div>`
  }
 <div class="actions"><button type="submit" class="primary">${isPlan ? "Approve and fetch postings" : "Continue to search plan"} <span>→</span></button><a class="back" href="#desk">Start over</a></div></form></section>`;
  const form = document.getElementById("review-form");
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (!isPlan) {
      await submit(
        form,
        "/api/answers",
        { token: current.token, answer: form.querySelector("#answer").value },
        meta,
        "Reviewing your answer…",
      );
      return;
    }
    const edits = {
      ...p,
      titles: form
        .querySelector("#titles")
        .value.split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      location: form.querySelector("#loc").value.trim(),
    };
    for (const name of ["days", "minimum", "target"])
      edits[name] = Number(form.querySelector("#" + name).value);
    if (
      edits.titles.length === 0 ||
      edits.titles.length > 5 ||
      edits.minimum > edits.target
    ) {
      message("Enter 1–5 titles and keep the minimum at or below the target.");
      return;
    }
    await submit(
      form,
      "/api/approvals",
      { token: current.token, plan: edits },
      meta,
      "Researching postings…",
    );
  };
}
function showBrief(result) {
  const b = result.brief,
    n = b.run_notes,
    rec = b.recommendations,
    band = rec.salary_band;
  const list = (items) =>
    items.length
      ? `<ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`
      : "<p>No entries.</p>";
  const money = band
    ? `${esc(band.currency)} ${band.p25.toLocaleString()} – ${band.p75.toLocaleString()} per year`
    : "Insufficient comparable pay data";
  view.innerHTML = `<a href="#library" class="back">← Brief library</a><h1 class="page-title">${esc(b.role || "Hiring request")}</h1><p class="subtitle">${esc(b.location)} · ${esc(n.as_of)} · ${n.mode === "demo" ? "Synthetic demo data" : "Live Adzuna sample"}</p>
 <div class="metrics">${[
   ["Relevant ads", n.relevant_postings],
   ["Ads reviewed", n.unique_postings_reviewed],
   ["Hiring outlook", b.outlook.rating],
 ]
   .map(
     ([label, val]) =>
       `<div class="metric"><small>${label}</small><strong>${esc(val)}</strong></div>`,
   )
   .join("")}</div>
 <div class="report-body"><section class="panel"><h2>Market brief</h2><p>${esc(b.summary)}</p><p>${esc(b.outlook.reason)}</p></section>
 <section class="panel"><h2>Market insights</h2>${b.insights.map((i) => `<p><strong>${esc(i.dimension)}</strong> <span class="chip">${esc(i.confidence)} confidence · ${esc(i.posting_count)} ads</span><br>${esc(i.finding)}</p>`).join("")}</section>
 <section class="panel"><h2>Hiring recommendations</h2><p><strong>Job title</strong> · ${esc(rec.job_title || "Pending clarification")}</p><p><strong>Salary band</strong> · ${money}</p><p><strong>Lead skills</strong> · ${esc(rec.top_skills.join(", ") || "Insufficient evidence")}</p></section>
 <details><summary>Source listings (${b.evidence.length})</summary><ul>${b.evidence
   .map((e) => {
     const href = sourceLink(e.url);
     return `<li>${href ? `<a href="${href}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a>` : esc(e.title)} · ${esc(e.employer || "Undisclosed employer")} · ${esc(e.id)}</li>`;
   })
   .join("")}</ul></details>
 <details><summary>Run notes and assumptions</summary>${list([...n.clarification.flatMap((c) => [...c.questions, c.answer]), ...n.unresolved_questions, ...n.assumptions])}</details>
 <div class="actions"><button class="primary" id="md">Download Markdown ↓</button><button class="secondary" id="json">Download JSON ↓</button></div></div>`;
  const download = (kind) => {
    const url = URL.createObjectURL(
      new Blob([kind === "md" ? result.markdown : JSON.stringify(b, null, 2)], {
        type: kind === "md" ? "text/markdown" : "application/json",
      }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "market-brief." + kind;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  document.querySelector("#md").onclick = () => download("md");
  document.querySelector("#json").onclick = () => download("json");
}
async function render() {
  const route = location.hash.slice(1) || "desk",
    generation = ++sampleGeneration;
  resetNavigation(route);
  window.scrollTo(0, 0);
  if (route === "desk") desk();
  else if (route === "library") libraryPage();
  else if (route === "run") runPage();
  else if (
    route.startsWith("sample/") &&
    samples.some((x) => "sample/" + x.id === route)
  ) {
    view.innerHTML = '<p class="panel">Opening brief…</p>';
    try {
      const result = await api("/api/samples/" + route.split("/")[1]);
      if (generation === sampleGeneration) showBrief(result);
    } catch (e) {
      if (generation === sampleGeneration) {
        libraryPage();
        message(e.message);
      }
    }
  } else if (route.startsWith("saved/")) {
    const found = library.find((x) => x.id === route.slice(6));
    if (found) showBrief(found);
    else navigate("library");
  } else navigate("desk");
}
window.addEventListener("hashchange", render);
render();
api("/api/status")
  .then((v) => {
    live = v.live;
  })
  .catch(() => {});
