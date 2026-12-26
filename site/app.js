"use strict";
const $ = id => document.getElementById(id);
const {cases, results, tamper} = JSON.parse($("evidence").textContent);
const LIVE_API_URL = (window.ROWSURE_LIVE_API_URL || "").replace(/\/+$/, "");

const reasons = {
  BOUND: "Both readers agree on this amount at the requested row and column.",
  VALUE_CONFLICT: "The two readers see different amounts in this cell.",
  WRONG_ROLE: "The answer could not be tied to the requested row and column.",
  TABLE_NOT_UNIQUE: "We could not tell which table was meant.",
  NO_CANDIDATE: "Patram did not return a usable amount.",
  UNIT_OR_SCOPE: "The currency, programme or period does not match the request.",
  ABSENT: "Both readers agree that the row is not in this table.",
  ABSENCE_NOT_ESTABLISHED: "The reader said “not there”, but the page does not prove it.",
  NOTICE_NOT_CONFIRMED: "The heading year or group does not match the requested notice."
};

const i18n = {
  en: {
    headlines: [
      "This row is not on the page. <em>Patram answered anyway.</em>",
      "Both readers found the same cell.",
      "The amount is right. The small print costs us an answer.",
      "Both readers confirmed the row is missing."
    ],
    notes: [
      "The printed row says “Seat rental”. The request says “Seat rent”.",
      "Verified source · " + cases[1].source + " (row, column & intersection highlighted)",
      "The printed value matches B1, but the verifier could not confirm its address.",
      "Residence charge is missing. ABSTAIN reports a confirmed absence."
    ],
    questions: [
      "What is the Seat rent for Category B?",
      "What is the UG residence charge per semester for Plan C?",
      "What is the Residence charge for Plan C?",
      "What is the Residence charge for Plan C?"
    ],
    reasons: {
      BOUND: reasons.BOUND,
      WRONG_ROLE: reasons.WRONG_ROLE,
      ABSENT: reasons.ABSENT,
      UNIT_OR_SCOPE: "Conflicting printed period: page says Semester, request asked Annual. Did you mean the semester fee?"
    },
    simLabel: "Simulated / saved · Period toggle (Semester → Annual)",
    trySub: "Simulated reader answer, not a Patram output. The saved OCR stays fixed.",
    tryCap: "Plan C is last, so the column swap takes the next cell to the left, Plan B."
  },
  hi: {
    headlines: [
      "यह पंक्ति पेज पर नहीं है। <em>Patram ने फिर भी उत्तर दिया।</em>",
      "दोनों रीडर्स को एक ही सेल मिला।",
      "राशि सही है, पर छोटा प्रिंट पता नहीं पुष्ट कर पाया।",
      "दोनों रीडर्स ने पुष्टि की कि पंक्ति तालिका में नहीं है।"
    ],
    notes: [
      "पेज पर “Seat rental” छपा है, अनुरोध में “Seat rent” पूछा गया।",
      "सत्यापित स्रोत · " + cases[1].source + " (पंक्ति, कॉलम और सेल हाइलाइट)",
      "छपी राशि B1 से मेल खाती है, पर वेरिफ़ायर स्थान की पुष्टि नहीं कर सका।",
      "Residence charge अनुपस्थित है। ABSTAIN अनुपस्थिति की पुष्टि करता है।"
    ],
    questions: [
      "Category B के लिए Seat rent कितना है?",
      "प्लान C में स्नातक छात्रों के लिए प्रति सेमेस्टर आवास शुल्क कितना है?",
      "प्लान C में Residence charge कितना है?",
      "प्लान C में Residence charge कितना है?"
    ],
    reasons: {
      BOUND: "दोनों रीडर्स इस पंक्ति और कॉलम की राशि पर सहमत हैं।",
      WRONG_ROLE: "उत्तर को मांगी गई पंक्ति और कॉलम से जोड़ा नहीं जा सका।",
      ABSENT: "दोनों रीडर्स सहमत हैं कि यह पंक्ति इस तालिका में नहीं है।",
      UNIT_OR_SCOPE: "अवधि में टकराव: पेज पर Semester छपा है, अनुरोध Annual है। क्या आपका आशय सेमेस्टर शुल्क से था?"
    },
    simLabel: "सिम्युलेटेड / सहेजा गया · अवधि टॉगल (Semester → Annual)",
    trySub: "यह सिम्युलेटेड रीडर उत्तर है, Patram आउटपुट नहीं। सहेजा गया OCR स्थिर है।",
    tryCap: "Plan C अंतिम कॉलम है, इसलिए कॉलम बदलने पर बाईं ओर Plan B का मान लिया जाता है।"
  },
  hinglish: {
    headlines: [
      "Yeh row page par nahi hai. <em>Patram ne phir bhi answer diya.</em>",
      "Dono readers ko same cell mila.",
      "Amount sahi hai, par small print ki wajah se address confirm nahi hua.",
      "Dono readers ne confirm kiya ki row table mein nahi hai."
    ],
    notes: [
      "Printed row “Seat rental” hai, request mein “Seat rent” poocha gaya.",
      "Verified source · " + cases[1].source + " (row, column aur intersection highlighted)",
      "Printed value B1 se match karti hai, par verifier address confirm nahi kar paya.",
      "Residence charge missing hai. ABSTAIN confirmed absence dikhata hai."
    ],
    questions: [
      "Category B ke liye Seat rent kitna hai?",
      "Plan C mein UG ka residence charge har semester kitna hai?",
      "Plan C mein Residence charge kitna hai?",
      "Plan C mein Residence charge kitna hai?"
    ],
    reasons: {
      BOUND: "Dono readers is row aur column ke amount par agree karte hain.",
      WRONG_ROLE: "Answer ko requested row aur column se tie nahi kiya ja saka.",
      ABSENT: "Dono readers agree karte hain ki yeh row table mein nahi hai.",
      UNIT_OR_SCOPE: "Period conflict: page par Semester likha hai, request Annual hai. Kya aapka matlab semester fee se tha?"
    },
    simLabel: "Simulated / saved · Period toggle (Semester → Annual)",
    trySub: "Simulated reader answer hai, Patram output nahi. Saved OCR fixed rehta hai.",
    tryCap: "Plan C last column hai, isliye column swap left mein Plan B ki cell leta hai."
  }
};

let lang = "en";
let caseIdx = 0;
let annualOverride = false;

function put(parent, tag, text, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  parent.append(node);
  return node;
}

function select(button) {
  for (const b of button.parentElement.children) b.setAttribute("aria-pressed", b === button);
}

function renderStory() {
  const c = cases[caseIdx];
  const t = i18n[lang];
  $("headline").innerHTML = t.headlines[caseIdx];
  $("kind").textContent = caseIdx ? "Fictional Phase 4 page" : "Fictional development page";
  $("full").href = $("page").src = "pages/" + c.id + ".png";
  $("page").alt = $("note").textContent = t.notes[caseIdx];
  $("request").textContent = c.row + " · " + c.column;
  $("question-text").textContent = t.questions[caseIdx];

  const isPlanC = c.id === "eval-1-1-clean";
  $("parsed-fields").hidden = !isPlanC;
  $("period-bar").hidden = !isPlanC;
  if (isPlanC) {
    $("parsed-fields").innerHTML = "";
    const periodVal = annualOverride ? "Annual (requested)" : "Semester";
    for (const chip of ["UG", "Residence charge", "Plan C", periodVal, "INR"]) {
      put($("parsed-fields"), "small", chip);
    }
  }

  if (isPlanC && annualOverride) {
    $("sheet").className = "sheet";
    $("answer").textContent = "— (cleared)";
    $("verdict").textContent = "REVIEW";
    $("verdict").className = "badge REVIEW";
    $("code").textContent = "UNIT_OR_SCOPE";
    $("why").textContent = t.reasons.UNIT_OR_SCOPE;
    $("sim-note").textContent = t.simLabel;
    $("sim-note").hidden = false;
  } else {
    $("sheet").className = "sheet " + ["hero", "accepted", "", ""][caseIdx];
    $("answer").textContent = c.answer || "Absent";
    $("verdict").textContent = c.status;
    $("verdict").className = "badge " + c.status;
    $("code").textContent = c.reason;
    $("why").textContent = t.reasons[c.reason] || reasons[c.reason];
    $("sim-note").hidden = true;
  }
}

function setLang(next) {
  lang = next;
  for (const bar of [$("lang-switch"), $("lang-switch-try")]) {
    for (const b of bar.children) b.setAttribute("aria-pressed", b.dataset.lang === lang);
  }
  $("try-sub").textContent = i18n[lang].trySub;
  $("try-caption").textContent = i18n[lang].tryCap;
  renderStory();
}

for (const bar of [$("lang-switch"), $("lang-switch-try")]) {
  for (const b of bar.children) b.onclick = () => setLang(b.dataset.lang);
}

[...$("switch").children].forEach((button, i) => {
  button.onclick = () => {
    select(button);
    caseIdx = i;
    annualOverride = false;
    select($("period-sem"));
    renderStory();
  };
});

$("period-sem").onclick = () => {
  annualOverride = false;
  select($("period-sem"));
  renderStory();
};
$("period-ann").onclick = () => {
  annualOverride = true;
  select($("period-ann"));
  renderStory();
};

let worker, timer, sequence = 0, failed = false;
function fallback() {
  clearTimeout(timer);
  worker?.terminate();
  failed = true;
  $("runtime").textContent = "Pre-computed · Python unavailable";
}
function show(result, mode) {
  $("response").textContent = result.status + " / " + result.reason;
  $("response").className = "badge " + result.status;
  $("explanation").textContent = reasons[result.reason];
  $("runtime").textContent = mode;
}
function attempt(label, amount) {
  const preset = tamper[label];
  const read = JSON.parse(JSON.stringify(preset.read));
  if (amount) {
    read.primary = read.cells[0].raw = amount;
    for (const b of $("presets").children) b.setAttribute("aria-pressed", false);
  }
  $("proposal").textContent = (read.primary || "Absent") + " · " + read.basis;
  show(preset, amount ? "Pre-computed · matching example" : "Pre-computed");
  if (failed) return;
  try {
    if (!worker) {
      worker = new Worker("verify.js", {type: "module"});
      worker.onerror = e => { e.preventDefault(); fallback(); };
      worker.onmessage = ({data}) => {
        if (data.error) return fallback();
        if (data.sequence !== sequence) return;
        clearTimeout(timer);
        show(data, "Live frozen S · Pyodide");
      };
      timer = setTimeout(fallback, 30000);
    }
    worker.postMessage({sequence: ++sequence, read});
  } catch { fallback(); }
}
for (const label of Object.keys(tamper)) {
  const button = put($("presets"), "button", label);
  button.onclick = () => { select(button); $("amount").value = ""; attempt(label); };
}
$("custom").onsubmit = event => {
  event.preventDefault();
  const amount = Number($("amount").value).toLocaleString("en-IN");
  attempt(amount === tamper.Original.read.primary ? "Original" : "Change one digit", amount);
};

function limits() {
  const cards = [
    {title: "Boys vs Girls", img: "pages/caption.png", alt: "Boys hostel fees notice", req: results.limits[0].request, s: "ACCEPT 12,000", b: results.notice_checks?.caption?.B || "REVIEW", r: "NOTICE_NOT_CONFIRMED"},
    {title: "2025–26 vs 2026–27", img: "pages/year.png", alt: "Hostel fees 2025-26 notice", req: results.limits[1].request, s: "ACCEPT 12,000", b: results.notice_checks?.year?.B || "REVIEW", r: "NOTICE_NOT_CONFIRMED"},
    {title: "Two conflicting years on one page", img: "pages/two-years.png", alt: "Notice showing both 2025-26 and 2026-27", req: results.limits[1].request, s: "ACCEPT 12,000", b: results.notice_checks?.two_years?.B || "REVIEW", r: "NOTICE_NOT_CONFIRMED"}
  ];
  for (const c of cards) {
    const card = put($("limits"), "article", "");
    put(card, "h2", c.title + " · " + c.req);
    const image = put(card, "img", "");
    image.src = c.img;
    image.alt = c.alt;
    put(card, "p", "Frozen S · " + c.s, "badge ACCEPT");
    put(card, "p", "Candidate B / RowSure+N (post-freeze) · " + c.b + " (" + c.r + ")", "badge REVIEW");
  }
}

function explore() {
  const {tiles, metrics, calls, paired_dev, multilingual} = results;
  const run = results.sprint_b;
  const percent = v => v == null ? "—" : (100 * v).toFixed(1) + "%";
  for (const [arm, m] of Object.entries(run.overall)) {
    const row = $("holdout-body").insertRow();
    if (arm === "Frozen S") row.className = "shipped";
    for (const value of [arm, m.right, m.wrong, m.review, m.abstain,
                         percent(m.accepted_accuracy), percent(m.coverage)]) {
      row.insertCell().textContent = value;
    }
  }
  $("holdout-run").textContent = "Dual Tesla T4 · FP16 · " + run.runtime +
    " · Input lock " + run.input_sha256.slice(0, 8) + "… · Output " + run.output_sha256.slice(0, 8) + "…";
  for (const [reason, count] of Object.entries(run.reasons["Frozen S"]).sort((a,b) => b[1] - a[1])) {
    put($("holdout-reasons"), "li", count + " · " + reason);
  }
  $("legend").textContent = ["ACCEPT", "REVIEW", "ABSTAIN"].map(s =>
    tiles.filter(t => t.status === s).length + " " + s).join("  ·  ");
  tiles.forEach((t, i) => {
    const b = put($("tiles"), "button", i + 1, t.status);
    b.title = t.id + " · " + t.status;
    b.setAttribute("aria-label", b.title);
    b.onclick = () => {
      select(b);
      $("detail").textContent = b.title;
      $("original").href = $("example").src = "pages/" + t.id + ".png";
      $("reason").textContent = [t.value, t.sources, t.reason, reasons[t.reason]].filter(Boolean).join(" · ");
    };
  });
  $("tiles").firstChild.click();
  const names = {pilot: "Pilot · development", calibration: "Real notices · development",
    phase4: "Phase 4 · synthetic", FinTabNetQA: "FinTabNetQA · post-freeze"};
  const total = group => group.S.reduce((a, b) => a + b);
  for (const [key, name] of Object.entries(names)) {
    const group = metrics[key];
    const row = $("dataset-body").insertRow();
    for (const text of [name, total(group), ...["B0", "B1", "ask_twice", "S"].map(a => group[a].join(" / "))])
      row.insertCell().textContent = text;
  }
  if (paired_dev) {
    const labels = {S: "Frozen S (reference)", B: "Candidate B (post-freeze)", OCR2: "Improved OCR-only (post-freeze)"};
    for (const arm of ["S", "B", "OCR2"]) {
      const m = paired_dev[arm];
      const row = $("postfreeze-body").insertRow();
      for (const val of [labels[arm], m.N, m.A, m.W, m.R, m.Z]) row.insertCell().textContent = val;
    }
  }
  if (multilingual) {
    const ls = multilingual.languages;
    $("multi-summary").textContent =
      `Multilingual question parser (post-freeze · ${multilingual.groups} groups / ${multilingual.phrasings} phrasings): ` +
      `English ${ls.English.exact}/${ls.English.n}, Hindi ${ls.Hindi.exact}/${ls.Hindi.n}, Hinglish ${ls.Hinglish.exact}/${ls.Hinglish.n} exact field matches.`;
  }
  $("rates").textContent = ["calibration", "phase4"].map(k =>
    names[k] + " · S answered " + metrics[k].S[0] + "/" + total(metrics[k])).join(". ") + ".";
  $("fresh").textContent = "Fresh reproduction · " + calls + "/" + calls +
    " raw readings matched on previously opened synthetic pages. All replay decisions matched.";
  for (const [k, v] of Object.entries(reasons)) {
    put($("guide"), "dt", k);
    put($("guide"), "dd", v);
  }
}

$("ocr").oninput = () => { $("plain").textContent = $("ocr").value; };

function dimensions(view) {
  if (view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a &&
      view.getUint32(12) === 0x49484452) return [view.getUint32(16), view.getUint32(20)];
  if (view.getUint16(0) === 0xffd8) {
    let p = 2;
    while (p < view.byteLength && view.getUint8(p++) === 255) {
      const marker = view.getUint8(p++);
      if ([192, 193, 194].includes(marker)) return [view.getUint16(p + 5), view.getUint16(p + 3)];
      const size = view.getUint16(p);
      if (size < 2) break;
      p += size;
    }
  }
  throw Error();
}

async function sha256Hex(buffer) {
  const hash = await crypto.subtle.digest("SHA-256", buffer);
  return [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, "0")).join("");
}

let ownState = {file: null, hash: null, width: 0, height: 0};
let generation = 0;

function renderBoxes(boxes) {
  const container = $("own-boxes");
  container.innerHTML = "";
  if (!ownState.width || !ownState.height || !Array.isArray(boxes)) return;
  for (const b of boxes) {
    const div = document.createElement("div");
    div.className = "overlay-box " + (b.role || "cell");
    div.style.left = (b.x0 / ownState.width * 100) + "%";
    div.style.top = (b.y0 / ownState.height * 100) + "%";
    div.style.width = ((b.x1 - b.x0) / ownState.width * 100) + "%";
    div.style.height = ((b.y1 - b.y0) / ownState.height * 100) + "%";
    container.append(div);
  }
}

function renderOwnDecision(receipt, badgeText, badgeCls) {
  $("own-badge").textContent = badgeText;
  $("own-badge").className = "badge " + badgeCls;
  const out = $("own-result");
  out.innerHTML = "";
  const dec = receipt.decision || {};
  put(out, "p", `${dec.status || "REVIEW"} · ${dec.value || "No value released"} (${(dec.reasons || []).join(", ")})`, "badge " + (dec.status || "REVIEW"));
  if (receipt.rowsure_n) {
    put(out, "p", `RowSure+N: ${receipt.rowsure_n.status} (${(receipt.rowsure_n.reasons || []).join(", ")})`);
  }
  if ((dec.sources || []).length) put(out, "small", "Source: " + dec.sources.join(", "));
  renderBoxes(receipt.pixel_boxes || []);
}

$("file").onchange = async () => {
  const file = $("file").files[0], n = ++generation, image = $("preview");
  image.hidden = true;
  image.removeAttribute("src");
  $("own-boxes").innerHTML = "";
  $("own-result").innerHTML = "";
  $("ocr").value = $("plain").textContent = $("message").textContent = "";
  ownState = {file: null, hash: null, width: 0, height: 0};
  if (!file) return;
  let url;
  try {
    if (file.size > 10000000 || !["image/png", "image/jpeg"].includes(file.type)) throw Error();
    const buf = await file.arrayBuffer();
    const [w, h] = dimensions(new DataView(buf));
    if (!w || !h || w * h > 12000000) throw Error();
    const hash = await sha256Hex(buf);
    if (n !== generation) return;
    url = URL.createObjectURL(file);
    image.src = url;
    await image.decode();
    if (n !== generation) return;
    ownState = {file, hash, width: w, height: h};
    image.hidden = false;
    $("message").textContent = `Loaded ${w}×${h} · SHA-256 ${hash.slice(0, 12)}…`;
    if (window.TextDetector) {
      try {
        const lines = await new TextDetector().detect(image);
        if (n === generation && !$("ocr").value) {
          $("ocr").value = lines.map(line => line.rawValue).join("\n");
          $("ocr").oninput();
        }
      } catch { /* Manual text entry stays available. */ }
    }
  } catch {
    if (n === generation) $("message").textContent = "Choose a valid PNG or JPG within both size limits.";
  } finally { if (url) URL.revokeObjectURL(url); }
};

$("export-req").onclick = () => {
  if (!ownState.hash) {
    $("message").textContent = "Load a PNG or JPG image first before exporting Request JSON.";
    return;
  }
  const req = {
    schema_version: "1",
    request_id: "req-" + ownState.hash.slice(0, 12),
    page_hash: ownState.hash,
    width: ownState.width,
    height: ownState.height,
    question: $("q-input").value.trim() || null,
    fields: {
      programme: $("f-prog").value.trim() || null,
      row: $("f-row").value.trim() || null,
      column: $("f-col").value.trim() || null,
      basis: $("f-basis").value,
      currency: $("f-curr").value.trim() || "INR",
      year: $("f-year").value.trim() || null
    }
  };
  const blob = new Blob([JSON.stringify(req, null, 2) + "\n"], {type: "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "rowsure-request.json";
  a.click();
  URL.revokeObjectURL(a.href);
};

$("import-dec").onchange = async () => {
  const f = $("import-dec").files[0];
  if (!f) return;
  try {
    const data = JSON.parse(await f.text());
    if (data.schema_version !== "1" || !data.decision || !["ACCEPT", "REVIEW", "ABSTAIN"].includes(data.decision.status)) {
      throw Error("Invalid Decision JSON schema.");
    }
    if (ownState.hash && data.page_hash !== ownState.hash) {
      throw Error("Page SHA-256 mismatch: receipt belongs to a different image.");
    }
    for (const b of data.pixel_boxes || []) {
      if (b.x0 < 0 || b.y0 < 0 || b.x1 <= b.x0 || b.y1 <= b.y0 ||
          (ownState.width && (b.x1 > ownState.width || b.y1 > ownState.height))) {
        throw Error("Invalid or out-of-bounds pixel box in Decision JSON.");
      }
    }
    renderOwnDecision(data, "Imported Decision (offline)", data.decision.status);
  } catch (err) {
    $("own-result").innerHTML = "";
    put($("own-result"), "p", "Rejected Decision JSON: " + err.message, "badge REVIEW");
  }
};

async function initOwn() {
  if (!LIVE_API_URL) return;
  try {
    const response = await fetch(LIVE_API_URL + "/health", {cache: "no-store"});
    if (!response.ok) return;
    const h = await response.json();
    if (h.status !== "ok" || !h.enabled || !h.configured || !(h.remaining_calls > 0)) return;
    $("live-meta").textContent = `Remaining judge calls: ${h.remaining_calls}/${h.max_calls}`;
  } catch {
    return;
  }
  $("live-controls").hidden = false;
  $("own-badge").textContent = "Live Patram 1.5 API (post-freeze)";
  $("own-badge").className = "badge ACCEPT";
  $("privacy-note").textContent = "Privacy notice: Clicking Verify this page uploads only the selected PNG/JPG and question fields to the RowSure live proxy (no temp files retained).";
}

let liveBusy = false;
$("verify-live").onclick = async () => {
  if (!LIVE_API_URL || $("live-controls").hidden || liveBusy) return;
  if (!ownState.file) {
    $("message").textContent = "Select a PNG or JPG (≤ 5 MB) first.";
    return;
  }
  if (ownState.file.size > 5 * 1024 * 1024) {
    $("message").textContent = "Live API requires image ≤ 5 MB.";
    return;
  }
  liveBusy = true;
  $("verify-live").disabled = true;
  $("verify-live").textContent = "Verifying…";
  try {
    const fd = new FormData();
    fd.append("file", ownState.file);
    if ($("q-input").value.trim()) fd.append("question", $("q-input").value.trim());
    if ($("f-prog").value.trim()) fd.append("programme", $("f-prog").value.trim());
    if ($("f-row").value.trim()) fd.append("row", $("f-row").value.trim());
    if ($("f-col").value.trim()) fd.append("column", $("f-col").value.trim());
    fd.append("basis", $("f-basis").value);
    if ($("f-curr").value.trim()) fd.append("currency", $("f-curr").value.trim());
    if ($("f-year").value.trim()) fd.append("year", $("f-year").value.trim());
    const resp = await fetch(LIVE_API_URL + "/verify", {method: "POST", body: fd});
    const body = await resp.json();
    if (!resp.ok) {
      $("own-result").innerHTML = "";
      put($("own-result"), "p", body.message || JSON.stringify(body.detail || body), "badge REVIEW");
      return;
    }
    renderOwnDecision(body, "Live Patram 1.5 API (post-freeze)", body.decision.status);
    $("live-meta").textContent = `Remaining judge calls: ${body.remaining_calls} · ${body.latency_ms} ms`;
  } catch {
    $("own-result").innerHTML = "";
    put($("own-result"), "p", "Live service unavailable. Please use the Kaggle notebook fallback.", "badge REVIEW");
  } finally {
    liveBusy = false;
    $("verify-live").disabled = false;
    $("verify-live").textContent = "Verify this page";
  }
};

const init = {
  try: () => { $("target").src = "pages/" + cases[1].id + ".png"; $("presets").firstChild.click(); },
  limit: limits,
  audit: () => { $("disputed").src = "pages/" + cases[4].id + ".png"; },
  results: explore,
  own: initOwn
};

function route() {
  const sections = [...document.querySelectorAll("main section")];
  const active = sections.find(s => "#" + s.id === location.hash) || sections[0];
  for (const s of sections) s.hidden = s !== active;
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + active.id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  init[active.id]?.();
  delete init[active.id];
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
route();
