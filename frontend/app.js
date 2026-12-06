const STEPS = [
  ["01", "Search Agent", "Gathers recent web information"],
  ["02", "Reader Agent", "Scrapes & extracts deep content"],
  ["03", "Writer Chain", "Drafts the full research report"],
  ["04", "Critic Chain", "Reviews & scores the report"],
];
const EXAMPLES = ["LLM agents 2026", "CRISPR gene editing", "Fusion energy progress"];
const LABELS = { waiting: "WAITING", running: "RUNNING", done: "DONE", error: "FAILED" };
const TABS = [
  ["report", "Report"],
  ["feedback", "Critic feedback"],
  ["search_results", "Search results"],
  ["scraped_content", "Scraped content"],
  ["sources", "Sources"],
];

const $ = (id) => document.getElementById(id);
let source = null;
let result = null;

function renderSteps(statuses) {
  $("steps").innerHTML = STEPS.map(([num, name, desc], i) => `
    <div class="workflow-step ${statuses[i]}">
      <div class="row">
        <div class="step-title"><span class="num">${num}</span><span class="name">${name}</span></div>
        <div class="badge">${LABELS[statuses[i]]}</div>
      </div>
      <div class="desc">${desc}</div>
    </div>`).join("");

  const completed = statuses.filter((status) => status === "done").length;
  const activeIndex = statuses.findIndex((status) => status === "running");
  const errorIndex = statuses.findIndex((status) => status === "error");
  const progress = completed + (activeIndex >= 0 ? 0.5 : 0);
  const percent = Math.round((progress / STEPS.length) * 100);
  let label = "Ready when you are";

  if (activeIndex >= 0) {
    label = `Working on ${STEPS[activeIndex][1]}…`;
  } else if (errorIndex >= 0) {
    label = `Stopped during ${STEPS[errorIndex][1]}`;
  } else if (completed === STEPS.length) {
    label = "All stages complete";
  } else if (completed > 0) {
    label = `${completed} of ${STEPS.length} stages complete`;
  }

  $("progress-fill").style.width = `${percent}%`;
  $("progress-percent").textContent = `${percent}%`;
  $("progress-label").textContent = label;
  $("progress").setAttribute("aria-valuenow", percent);
  $("progress").setAttribute("aria-valuetext", `${percent}% — ${label}`);
}

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = false;
}

function finish() {
  if (source) { source.close(); source = null; }
  $("run").disabled = false;
}

function run() {
  const topic = $("topic").value.trim();
  if (topic.length < 3) return showError("Please enter a research topic first.");

  if (source) source.close();
  $("error").hidden = true;
  $("results").hidden = true;
  result = null;
  $("run").disabled = true;

  const statuses = Array(STEPS.length).fill("waiting");
  renderSteps(statuses);

  source = new EventSource("/api/research?topic=" + encodeURIComponent(topic));

  source.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === "step") {
      statuses[msg.index] = msg.status;
      renderSteps(statuses);
    } else if (msg.type === "result") {
      result = msg.data;
      showResults();
    } else if (msg.type === "error") {
      statuses[msg.step] = "error";
      renderSteps(statuses);
      showError("Pipeline failed: " + msg.message);
    } else if (msg.type === "done") {
      finish();
    }
  };

  source.onerror = () => {
    showError("Lost connection to the server.");
    finish();
  };
}

function showResults() {
  $("score").textContent = result.score ?? "N/A";
  $("verdict").textContent = result.verdict || "";
  $("tabs").innerHTML = "";
  for (const [key, label] of TABS) {
    const btn = document.createElement("button");
    btn.className = "tab";
    btn.dataset.key = key;
    btn.textContent = label;
    btn.onclick = () => showTab(key);
    $("tabs").append(btn);
  }
  $("results").hidden = false;
  showTab("report");
}

function showTab(key) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.key === key));
  const panel = $("panel");
  panel.replaceChildren();

  if (key === "sources") {
    const urls = result.urls.filter((u) => /^https?:\/\//.test(u));
    if (!urls.length) { panel.textContent = "No URLs were found."; return; }
    const ul = document.createElement("ul");
    for (const u of urls) {
      const a = Object.assign(document.createElement("a"), { href: u, textContent: u, target: "_blank", rel: "noopener noreferrer" });
      const li = document.createElement("li");
      li.append(a);
      ul.append(li);
    }
    panel.append(ul);
    return;
  }

  const text = result[key] || "_Nothing returned._";
  panel.innerHTML = DOMPurify.sanitize(marked.parse(text));
}

$("download").onclick = () => {
  const url = URL.createObjectURL(new Blob([result.report], { type: "text/markdown" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "research_report.md" });
  a.click();
  URL.revokeObjectURL(url);
};

$("run").onclick = run;
$("topic").addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });

for (const ex of EXAMPLES) {
  const btn = document.createElement("button");
  btn.className = "chip";
  btn.textContent = ex;
  btn.onclick = () => { $("topic").value = ex; };
  $("examples").append(btn);
}
renderSteps(Array(STEPS.length).fill("waiting"));
