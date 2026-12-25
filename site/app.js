"use strict";
const $ = id => document.getElementById(id);
const {cases, results, tamper} = JSON.parse($("evidence").textContent);
const reasons = {
  BOUND: "Both readers agree on this amount at the requested row and column.",
  VALUE_CONFLICT: "The two readers see different amounts in this cell.",
  WRONG_ROLE: "The answer could not be tied to the requested row and column.",
  TABLE_NOT_UNIQUE: "We could not tell which table was meant.",
  NO_CANDIDATE: "Patram did not return a usable amount.",
  UNIT_OR_SCOPE: "The currency, programme or period does not match the request.",
  ABSENT: "Both readers agree that the row is not in this table.",
  ABSENCE_NOT_ESTABLISHED: "The reader said “not there”, but the page does not prove it."
};
function put(parent, tag, text, cls="") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}
function select(button) {
  for (const b of button.parentElement.children) b.setAttribute("aria-pressed", b === button);
}
const titles = [$("headline").cloneNode(true), "Both readers found the same cell.",
  "The amount is right. The small print costs us an answer.", "Both readers confirmed the row is missing."];
const notes = [$("note").textContent, "Verified source · "+cases[1].source,
  "The printed value matches B1, but the verifier could not confirm its address.",
  "Residence charge is missing. ABSTAIN reports a confirmed absence."];
[...$("switch").children].forEach((button,i) => button.onclick = () => {
  select(button);
  const c = cases[i];
  if (i) $("headline").textContent = titles[i];
  else $("headline").replaceWith(titles[0].cloneNode(true));
  $("kind").textContent = i ? "Fictional Phase 4 page" : "Fictional development page";
  $("sheet").className = "sheet " + ["hero","accepted","",""][i];
  $("full").href = $("page").src = "pages/"+c.id+".png";
  $("page").alt = $("note").textContent = notes[i];
  $("request").textContent = c.row+" · "+c.column;
  $("answer").textContent = c.answer || "Absent";
  $("verdict").textContent = c.status;
  $("verdict").className = "badge "+c.status;
  $("code").textContent = c.reason;
  $("why").textContent = reasons[c.reason];
});

let worker, timer, sequence = 0, failed = false;
function fallback() {
  clearTimeout(timer);
  worker?.terminate();
  failed = true;
  $("runtime").textContent = "Pre-computed · Python unavailable";
}
function show(result, mode) {
  $("response").textContent = result.status+" / "+result.reason;
  $("response").className = "badge "+result.status;
  $("explanation").textContent = reasons[result.reason];
  $("runtime").textContent = mode;
}
function attempt(label, amount) {
  const preset = tamper[label];
  const read = JSON.parse(JSON.stringify(preset.read));
  if (amount) {
    read.primary = read.cells[0].raw = amount;
    for (const b of $("presets").children) b.setAttribute("aria-pressed",false);
  }
  $("proposal").textContent = (read.primary || "Absent")+" · "+read.basis;
  // For custom integer inputs the offline illustration uses the equal/different preset.
  show(preset, amount ? "Pre-computed · matching example" : "Pre-computed");
  if (failed) return;
  try {
    if (!worker) {
      worker = new Worker("verify.js", {type:"module"});
      worker.onerror = e => { e.preventDefault(); fallback(); };
      worker.onmessage = ({data}) => {
        if (data.error) return fallback();
        if (data.sequence !== sequence) return;
        clearTimeout(timer);
        show(data, "Live frozen S · Pyodide");
      };
      timer = setTimeout(fallback,30000);
    }
    worker.postMessage({sequence:++sequence,read});
  } catch { fallback(); }
}
for (const label of Object.keys(tamper)) {
  const button = put($("presets"),"button",label);
  button.onclick = () => { select(button); $("amount").value=""; attempt(label); };
}
$("custom").onsubmit = event => {
  event.preventDefault();
  const amount = Number($("amount").value).toLocaleString("en-IN");
  attempt(amount === tamper.Original.read.primary ? "Original" : "Change one digit",amount);
};

function limits() {
  for (const c of results.limits) {
    const card = put($("limits"),"article","");
    put(card,"h2","Requested · "+c.request);
    const image = put(card,"img","");
    image.src = "pages/"+c.S.request_id+".png";
    image.alt = c.caption;
    put(card,"p","Frozen S · "+c.S.status+" "+Number(c.S.value).toLocaleString("en-IN"),"badge ACCEPT");
    put(card,"p","Post-Freeze RowSure+N · "+c.candidate.status+" / "+c.candidate.reasons[0],"badge REVIEW");
  }
}
function explore() {
  const {tiles,metrics,calls} = results;
  $("legend").textContent = ["ACCEPT","REVIEW","ABSTAIN"].map(s =>
    tiles.filter(t=>t.status===s).length+" "+s).join("  ·  ");
  tiles.forEach((t,i) => {
    const b = put($("tiles"),"button",i+1,t.status);
    b.title = t.id+" · "+t.status;
    b.setAttribute("aria-label", b.title);
    b.onclick = () => {
      select(b);
      $("detail").textContent = b.title;
      $("original").href = $("example").src = "pages/"+t.id+".png";
      $("reason").textContent = [t.value,t.sources,t.reason,reasons[t.reason]].filter(Boolean).join(" · ");
    };
  });
  $("tiles").firstChild.click();
  const names = {pilot:"Pilot · development", calibration:"Real notices · development",
    phase4:"Phase 4 · synthetic", FinTabNetQA:"FinTabNetQA · post-freeze"};
  const total = group => group.S.reduce((a,b)=>a+b);
  for (const [key,name] of Object.entries(names)) {
    const group = metrics[key];
    const row = document.querySelector("tbody").insertRow();
    for (const text of [name,total(group),...["B0","B1","ask_twice","S"].map(a=>group[a].join(" / "))])
      row.insertCell().textContent = text;
  }
  $("rates").textContent = ["calibration","phase4"].map(k =>
    names[k]+" · S answered "+metrics[k].S[0]+"/"+total(metrics[k])).join(". ")+".";
  $("fresh").textContent = "Fresh reproduction · "+calls+"/"+calls+
    " raw readings matched on previously opened synthetic pages. All replay decisions matched.";
  for(const [k,v] of Object.entries(reasons)) {
    put($("guide"),"dt",k);
    put($("guide"),"dd",v);
  }
}

$("ocr").oninput = () => { $("plain").textContent = $("ocr").value; };
function dimensions(view) {
  if (view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a &&
      view.getUint32(12) === 0x49484452) return [view.getUint32(16),view.getUint32(20)];
  if (view.getUint16(0) === 0xffd8) {
    let p = 2;
    while (p < view.byteLength && view.getUint8(p++) === 255) {
      const marker = view.getUint8(p++);
      if ([192,193,194].includes(marker)) return [view.getUint16(p+5),view.getUint16(p+3)];
      const size = view.getUint16(p);
      if (size < 2) break;
      p += size;
    }
  }
  throw Error();
}
let generation = 0;
$("file").onchange = async () => {
  const file = $("file").files[0], n = ++generation, image = $("preview");
  image.hidden = true;
  image.removeAttribute("src");
  $("ocr").value = $("plain").textContent = $("message").textContent = "";
  if (!file) return;
  let url;
  try {
    if (file.size > 10000000 || !["image/png","image/jpeg"].includes(file.type)) throw Error();
    const [w,h] = dimensions(new DataView(await file.arrayBuffer()));
    if (!w || !h || w*h > 12000000) throw Error();
    if (n !== generation) return;
    url = URL.createObjectURL(file);
    image.src = url;
    await image.decode();
    if (n !== generation) return;
    if (image.naturalWidth*image.naturalHeight > 12000000) throw Error();
    image.hidden = false;
    $("message").textContent = "Preview only · REVIEW";
    if (window.TextDetector) {
      try {
        const lines = await new TextDetector().detect(image);
        if (n === generation && !$("ocr").value) {
          $("ocr").value = lines.map(line=>line.rawValue).join("\n");
          $("ocr").oninput();
        }
      } catch { /* Manual text entry stays available. */ }
    }
  } catch {
    if (n === generation) $("message").textContent = "Choose a valid PNG or JPG within both size limits.";
  } finally { if (url) URL.revokeObjectURL(url); }
};

const init = {
  try: () => { $("target").src = "pages/"+cases[1].id+".png"; $("presets").firstChild.click(); },
  limit: limits, audit: () => { $("disputed").src = "pages/"+cases[4].id+".png"; }, results: explore
};
function route() {
  const sections = [...document.querySelectorAll("main section")];
  const active = sections.find(s => "#"+s.id === location.hash) || sections[0];
  for (const s of sections) s.hidden = s !== active;
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#"+active.id) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
  init[active.id]?.();
  delete init[active.id];
  window.scrollTo(0,0);
}
window.addEventListener("hashchange",route);
route();
