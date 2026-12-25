// Isolate optional Python runtime and terminate it from the UI on timeout.
const cdn = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
async function get(path) {
  const res = await fetch(path);
  if (!res.ok) throw Error(path);
  return res;
}
async function boot() {
  const {loadPyodide} = await import(cdn+"pyodide.mjs");
  const py = await loadPyodide({indexURL:cdn});
  const hashes = await (await get("data/hashes.json")).json();
  py.FS.mkdirTree("/home/pyodide/rowsure");
  await Promise.all([py.loadPackage("pydantic"), ...Object.entries(hashes).map(async ([path,expected])=>{
    const bytes = await (await get(path)).arrayBuffer();
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
    if (Array.from(hash,v=>v.toString(16).padStart(2,"0")).join("") !== expected) throw Error(path);
    py.FS.writeFile("/home/pyodide/"+path.slice(3),new Uint8Array(bytes));
  })]);
  py.globals.set("fixture",await (await get("data/fixture.json")).text());
  py.runPython(`
import ast, json, sys, types
from pathlib import Path
# The saved witness already includes the layout. Load only the frozen overlap
# predicate from locate.py to avoid importing the native OpenCV OCR stack.
path = Path("rowsure/locate.py")
tree = ast.parse(path.read_text())
tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "overlap"]
module = types.ModuleType("rowsure.locate")
exec(compile(tree, str(path), "exec"), module.__dict__)
sys.modules[module.__name__] = module
from rowsure.arms import run
from rowsure.contracts import Request, Page
x = json.loads(fixture)
def verify(raw):
    d = run(Request(**x["request"]), Page(**x["page"]), {"B1":json.loads(raw)},
            x["witness"], "S", x["policy"])
    return json.dumps(dict(status=d.status, reason=d.reasons[0]))
`);
  return py.globals.get("verify");
}
let ready;
self.onmessage = async ({data}) => {
  try {
    ready ??= boot();
    const verify = await ready;
    postMessage({sequence:data.sequence,...JSON.parse(verify(JSON.stringify(data.read)))});
  } catch { postMessage({error:true}); }
};
