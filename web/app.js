"use strict";
// Plain JavaScript for the studio page. All data goes into the page with textContent, never as HTML.

const $ = (id) => document.getElementById(id);
let info = null;       // /api/info
let current = null;    // the episode on screen
let polling = null;

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({ error: "The studio sent an unreadable answer." }));
  if (!res.ok) {
    const err = new Error(data.error || "Something went wrong.");
    err.errors = data.errors || [];
    throw err;
  }
  return data;
}

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") node.textContent = v;
    else if (k === "className") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children) node.append(c);
  return node;
}

function show(id, yes) { $(id).classList.toggle("hidden", !yes); }
function msg(id, text, bad) { $(id).textContent = text || ""; $(id).classList.toggle("bad", !!bad); }

// ---------------------------------------------------------------- start

async function start() {
  try {
    info = await api("GET", "/api/info");
  } catch (e) {
    $("cast-line").textContent = "The studio could not start: " + e.message;
    return;
  }
  const cast = info.cast.map((c) => c.id).join(", ");
  $("cast-line").textContent = `Cast: ${cast} · For ${info.audience} · ${info.format.min_lines}–${info.format.max_lines} lines`;
  if (info.job && info.job.state === "running") watchJob();
  loadRecent();
}

async function loadRecent() {
  const { episodes } = await api("GET", "/api/episodes");
  const list = $("recent");
  list.replaceChildren();
  if (!episodes.length) list.append(el("li", { className: "muted", text: "None yet." }));
  for (const ep of episodes) {
    list.append(el("li", {}, [
      el("button", { className: "link", text: ep.title || ep.name, onclick: () => openEpisode(ep.name) }),
      el("span", { className: "muted", text: ` (${ep.name})` + (ep.video ? " · video ready" : " · script only") }),
    ]));
  }
}

async function openEpisode(name) {
  try {
    const ep = await api("GET", "/api/episodes/" + encodeURIComponent(name));
    showEpisode(ep);
    if (ep.video) showVideo(ep, []);
    else show("step-video", false);
    $("step-review").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    msg("topic-msg", e.message, true);
  }
}

// ---------------------------------------------------------------- step 1: topic

$("make-script").addEventListener("click", async () => {
  const topic = $("topic").value.trim();
  if (!topic) return msg("topic-msg", "Write what the video should teach first.", true);
  msg("topic-msg", "");
  try {
    await api("POST", "/api/plan", { topic });
    watchJob();
  } catch (e) {
    msg("topic-msg", e.message, true);
  }
});

// ---------------------------------------------------------------- step 2: review

function castEntry(id) { return info.cast.find((c) => c.id === id); }

function lineRow(line, n) {
  const fmt = info.format;
  const speaker = el("select", { className: "speaker", "aria-label": "Who speaks" });
  for (const c of info.cast) speaker.append(el("option", { value: c.id, text: c.id }));
  if (!castEntry(line.speaker)) speaker.append(el("option", { value: line.speaker || "", text: line.speaker || "?" }));
  speaker.value = line.speaker || info.cast[0].id;

  const pose = el("select", { className: "pose", "aria-label": "Pose" });
  const fillPoses = () => {
    const poses = (castEntry(speaker.value) || { poses: [] }).poses;
    const keep = pose.value || line.pose || "";
    pose.replaceChildren(el("option", { value: "", text: "default pose" }));
    for (const p of poses) pose.append(el("option", { value: p, text: p }));
    pose.value = poses.includes(keep) ? keep : "";
    pose.classList.toggle("hidden", !poses.length);
  };
  speaker.addEventListener("change", fillPoses);
  fillPoses();

  // 16:9 only: who is drawn during the line; the speaker is always ticked (issue #14)
  const onScreen = el("span", { className: "on-screen" + (info.wide ? "" : " hidden"), title: "On screen in this line" });
  const ticked = new Set(line.on || info.cast.map((c) => c.id));
  for (const c of info.cast) {
    const box = el("input", { type: "checkbox", value: c.id, "aria-label": c.id + " on screen" });
    box.checked = ticked.has(c.id);
    onScreen.append(el("label", { className: "on-label" }, [box, document.createTextNode(" " + c.id)]));
  }
  const keepSpeakerOn = () => {
    for (const box of onScreen.querySelectorAll("input")) {
      box.disabled = box.value === speaker.value;
      if (box.disabled) box.checked = true;
    }
  };
  speaker.addEventListener("change", keepSpeakerOn);
  keepSpeakerOn();

  // where the line takes place; empty = stay where the line before was
  const bgs = info.backgrounds || [];
  const background = el("select", { className: "background", "aria-label": "Place (background)",
    title: "Background from this line on" });
  background.append(el("option", { value: "", text: "same place" }));
  for (const b of bgs) background.append(el("option", { value: b, text: b }));
  if (line.background && !bgs.includes(line.background)) {
    background.append(el("option", { value: line.background, text: line.background + " (missing)" }));
  }
  background.value = line.background || "";
  background.classList.toggle("hidden", !bgs.length && !line.background);

  const text = el("textarea", { className: "text", rows: "2", maxlength: String(fmt.max_line_chars), "aria-label": "Spoken words" });
  text.value = line.text || "";
  const caption = el("input", { className: "caption", maxlength: String(fmt.max_caption_chars),
    placeholder: "On-screen words (empty = same as spoken, if short)", "aria-label": "On-screen words" });
  caption.value = line.caption || "";
  const count = el("span", { className: "count muted" });
  const recount = () => { count.textContent = `${text.value.length}/${fmt.max_line_chars} · screen ${caption.value.length}/${fmt.max_caption_chars}`; };
  text.addEventListener("input", recount);
  caption.addEventListener("input", recount);
  recount();
  const pause = el("input", { className: "pause", type: "number", min: "0", max: String(fmt.max_pause), step: "0.1",
    "aria-label": "Pause after the line, seconds", title: "Pause after the line (seconds)" });
  pause.value = line.pause ?? 0.5;

  const row = el("div", { className: "line" });
  row.dataset.id = line.id || "";
  const remove = el("button", { className: "small", text: "Remove", onclick: () => { row.remove(); renumber(); } });
  row.append(
    el("div", { className: "line-head" }, [el("strong", { className: "num", text: String(n) }), speaker, pose, background,
      el("label", { className: "pause-label", text: "pause s " }, [pause]), remove]),
    onScreen, text, caption, count,
  );
  return row;
}

function renumber() {
  [...$("lines").children].forEach((row, i) => {
    row.querySelector(".num").textContent = String(i + 1);
    // the first line has no line before it: "same place" means the settings file's background
    const keep = row.querySelector(".background option[value='']");
    keep.textContent = i === 0 ? "start place (" + (info.default_background || "default") + ")" : "same place";
  });
}

function collectRows() {
  return [...$("lines").children].map((row) => {
    const r = {
      id: row.dataset.id,
      speaker: row.querySelector(".speaker").value,
      text: row.querySelector(".text").value,
      caption: row.querySelector(".caption").value,
      pause: Number(row.querySelector(".pause").value || 0),
    };
    const pose = row.querySelector(".pose").value;
    if (pose) r.pose = pose;
    const background = row.querySelector(".background").value;
    if (background) r.background = background;
    if (info.wide) r.on = [...row.querySelectorAll(".on-screen input:checked")].map((b) => b.value);
    return r;
  });
}

function showErrors(errors) {
  $("errors").replaceChildren(...(errors || []).map((e) => el("li", { text: e })));
}

function fillEpisode(ep) {
  current = ep;
  $("title").value = ep.title;
  $("description").value = ep.description;
  $("lines").replaceChildren(...ep.lines.map((l, i) => lineRow(l, i + 1)));
  renumber();
}

function showEpisode(ep) {
  fillEpisode(ep);
  $("safe-check").checked = false;
  $("render").disabled = true;
  showErrors(ep.errors);
  msg("save-msg", ep.errors.length ? "Please fix the problems below." : "");
  msg("render-msg", "");
  show("step-review", true);
}

async function saveLines(approve) {
  return api("PUT", "/api/episodes/" + encodeURIComponent(current.name), {
    title: $("title").value, description: $("description").value, lines: collectRows(), approve,
  });
}

$("add-line").addEventListener("click", () => {
  $("lines").append(lineRow({ speaker: info.cast[0].id, text: "", caption: "", pause: 0.5 }, $("lines").children.length + 1));
  renumber();
});

$("save").addEventListener("click", async () => {
  try {
    const ep = await saveLines(false);
    fillEpisode(ep);
    showErrors(ep.errors);
    msg("save-msg", ep.errors.length ? "Saved, but please fix the problems below." : "Saved. No problems found.", ep.errors.length > 0);
  } catch (e) {
    msg("save-msg", e.message, true);
  }
});

$("safe-check").addEventListener("change", () => { $("render").disabled = !$("safe-check").checked; });

$("render").addEventListener("click", async () => {
  if (!$("safe-check").checked) return;
  msg("render-msg", "");
  try {
    const ep = await saveLines(true);
    fillEpisode(ep);
    showErrors(ep.errors);
    if (ep.errors.length || !ep.approved) {
      return msg("render-msg", "Fix the problems above first, then press Render again.", true);
    }
    await api("POST", "/api/episodes/" + encodeURIComponent(ep.name) + "/render", {});
    watchJob();
  } catch (e) {
    msg("render-msg", e.message, true);
  }
});

// ---------------------------------------------------------------- progress

function watchJob() {
  show("step-progress", true);
  $("progress").value = 0;
  $("stage").textContent = "Starting…";
  $("log").textContent = "";
  $("make-script").disabled = true;
  $("render").disabled = true;
  if (polling) return;
  const tick = async () => {
    let job;
    try {
      ({ job } = await api("GET", "/api/job"));
    } catch (e) {
      $("stage").textContent = "Lost contact with the studio. Is its window still open?";
      polling = setTimeout(tick, 3000);
      return;
    }
    if (!job) { polling = null; show("step-progress", false); $("make-script").disabled = false; return; }
    $("progress-title").textContent = job.kind === "plan" ? "Writing the script…" : "Making the video…";
    $("progress").value = job.percent;
    $("stage").textContent = job.state === "failed" ? "Stopped: " + job.error : `${job.stage} (${job.percent}%)`;
    $("log").textContent = job.log.join("\n");
    if (job.state === "running") { polling = setTimeout(tick, 1500); return; }
    polling = null;
    $("make-script").disabled = false;
    $("render").disabled = !$("safe-check").checked;
    if (job.state === "failed") {
      $("progress-title").textContent = job.kind === "plan" ? "The script could not be written" : "The video could not be made";
      return;
    }
    show("step-progress", false);
    if (job.kind === "plan") {
      showEpisode(job.result);
      show("step-video", false);
      $("step-review").scrollIntoView({ behavior: "smooth" });
    } else {
      showVideo(job.result, job.notes);
    }
    loadRecent();
  };
  tick();
}

// ---------------------------------------------------------------- step 3: video

function showVideo(ep, notes) {
  $("video").src = ep.video;
  $("out-title").textContent = ep.title;
  $("out-description").textContent = ep.description;
  $("out-notes").textContent = (notes || []).join(" ");
  show("step-video", true);
  $("step-video").scrollIntoView({ behavior: "smooth" });
}

document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($(b.dataset.copy).textContent);
    b.textContent = "Copied";
    setTimeout(() => { b.textContent = "Copy"; }, 1500);
  } catch (e) { b.textContent = "Select and copy"; }
}));

start();
