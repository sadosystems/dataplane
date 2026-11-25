"""Show all the prose in the repo on one web page. Delete prose, or open it in VS Code.

    uv run python tools/prose.py            then open http://127.0.0.1:8765

Prose is Python comments, docstrings and message strings, and Markdown text.
Edit the rules below to change what counts as prose.

Sort prose into buckets: unsorted, slop or human. A bucket is stored by the hash of the
text, so an edited piece of prose goes back to unsorted. The buckets and the excluded
directories are in tools/prose_state.json. On launch, the unsorted prose of the files
in .slop files (SLOP_FILES) goes into the slop bucket.
"""

import ast
import glob
import hashlib
import http.client
import io
import json
import os
import re
import socket
import subprocess
import sys
import tokenize
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from tools.slop import SLOP_FILES

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765
CONTEXT = 6  # lines of code shown before and after each piece of prose
STATE = ROOT / "tools" / "prose_state.json"
BUCKETS = ("slop", "human")  # and unsorted, which is not stored

# --- Rules ---

# Files to scan (from git ls-files), and files to skip.
INCLUDE = re.compile(r"\.(py|md)$")
EXCLUDE = re.compile(r"(^|/)(contents-assets/|AI_SNIPPETS\.md$)")

# A comment that matches one of these is code, not prose. First match wins.
COMMENT_CODE_RULES: list[tuple[str, str]] = [
    (r"^#!", "shebang"),
    (r"^#\s*(pyright|type|noqa|ruff|fmt|pragma|mypy)\s*:", "tool directive"),
    (r"^#\s*(region|endregion)\b", "snippet marker"),
    (r"^#\s*(def|class|import|from|return|raise|if|elif|else|for|while|with|try|except|yield|assert)\b.*[:)\]]\s*$", "commented-out code"),
    (r"^#\s*@\w", "commented-out code"),
    (r"^#\s*\.\.\.\s*$", "commented-out code"),
    (r"^#\s*[\w.\[\]]+\s*[-+*/]?=[^=].*$", "commented-out code"),
]

# A string is prose if it is passed to one of these calls...
PROSE_CALLS = re.compile(r"^(exit|print|warn|error|fail|ArgumentParser|add_argument|add_parser|\w*(Error|Exception|Warning))$")
# ...or passed as, or assigned to, one of these names.
PROSE_NAMES = re.compile(r"^(help|description|epilog|message|msg|reason|usage|doc)$")
# Otherwise, a string is prose if it looks like a sentence (3 words, with spaces).
SENTENCE = re.compile(r"[A-Za-z']+[,;:]?\s+[A-Za-z']+[,;:]?\s+[A-Za-z']+")


# --- Scan ---

@dataclass
class Span:
    path: str
    line: int  # 1-based
    col: int  # 0-based
    end_line: int
    kind: str  # comment, docstring, string, markdown
    verdict: str  # prose or code
    why: str
    text: str
    # The delete: replace lines [cut_start, cut_end) (0-based) with `cut_with`. None: can't delete.
    cut_start: int = 0
    cut_end: int = 0
    cut_with: list[str] | None = None
    key: str = ""
    hash: str = ""
    bucket: str = "unsorted"
    before: list[str] = field(default_factory=list[str])
    after: list[str] = field(default_factory=list[str])


def is_blank(line: str) -> bool:
    return not line.strip()


def comment_verdict(text: str) -> tuple[str, str]:
    for pattern, why in COMMENT_CODE_RULES:
        if re.search(pattern, text):
            return "code", why
    return "prose", "comment"


def scan_comments(path: str, lines: list[str], src: str) -> list[Span]:
    comments: list[tuple[int, int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                comments.append((tok.start[0], tok.start[1], tok.string))
    except (tokenize.TokenError, SyntaxError):
        return []

    spans: list[Span] = []
    for line, col, text in comments:
        verdict, why = comment_verdict(text)
        source = lines[line - 1]
        own_line = is_blank(source[:col])
        prev = spans[-1] if spans else None
        if (own_line and prev and prev.cut_with == [] and prev.end_line == line - 1
                and prev.col == col and prev.verdict == verdict and prev.why == why):
            prev.end_line = line
            prev.text += "\n" + text
            prev.cut_end = line
            continue
        if own_line:
            cut_with: list[str] = []
        else:
            ending = source[len(source.rstrip("\r\n")):]
            cut_with = [source[:col].rstrip() + ending]
        spans.append(Span(path, line, col, line, "comment", verdict, why, text,
                          cut_start=line - 1, cut_end=line, cut_with=cut_with))
    return spans


def call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def string_verdict(node: ast.expr, parents: dict[ast.AST, ast.AST], value: str) -> tuple[str, str] | None:
    if not re.search(r"\s", value):  # one token, such as "gen" or "__name__"
        return None
    if value.lstrip().startswith("<"):  # HTML or XML
        return None
    parent = parents.get(node)
    while isinstance(parent, (ast.BinOp, ast.IfExp, ast.Tuple, ast.List)):  # "a" + "b", x if c else "a"
        node, parent = parent, parents.get(parent)
    if isinstance(parent, ast.Call) and node in parent.args and PROSE_CALLS.match(call_name(parent.func)):
        return "prose", f"argument of {call_name(parent.func)}()"
    if isinstance(parent, ast.keyword) and parent.arg and PROSE_NAMES.match(parent.arg):
        return "prose", f"{parent.arg}="
    if isinstance(parent, (ast.Assign, ast.AnnAssign)):
        targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
        for t in targets:
            if PROSE_NAMES.match(call_name(t)):
                return "prose", f"{call_name(t)} ="
    if isinstance(parent, ast.Raise):
        return "prose", "raised"
    if isinstance(parent, (ast.Compare, ast.Subscript, ast.Dict)):
        return None
    if isinstance(parent, ast.Expr):
        return "prose", "bare string"
    if SENTENCE.search(value):
        return "prose", "looks like a sentence"
    return None


def scan_python(path: str, lines: list[str], src: str) -> list[Span]:
    spans = scan_comments(path, lines, src)
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return spans
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node

    docstrings: set[ast.AST] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        first = node.body[0] if node.body else None
        if not (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            continue
        docstrings.add(first.value)
        start, end = first.lineno - 1, first.end_lineno or first.lineno
        whole_lines = is_blank(lines[start][:first.col_offset]) and is_blank(lines[end - 1][first.end_col_offset or 0:])
        cut_with: list[str] | None = None
        if whole_lines:
            if len(node.body) == 1 and not isinstance(node, ast.Module):
                cut_with = [" " * first.col_offset + "...\n"]
            else:
                cut_with = []
                if end < len(lines) and is_blank(lines[end]):
                    end += 1
        spans.append(Span(path, first.lineno, first.col_offset, first.end_lineno or first.lineno,
                          "docstring", "prose", "docstring", "\n".join(lines[start:first.end_lineno]).strip(),
                          cut_start=start, cut_end=end, cut_with=cut_with))

    for node in ast.walk(tree):
        if node in docstrings or isinstance(parents.get(node), (ast.JoinedStr, ast.FormattedValue)):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value: str = node.value
        elif isinstance(node, ast.JoinedStr):
            value = "".join(str(v.value) if isinstance(v, ast.Constant) else " x " for v in node.values)
        else:
            continue
        verdict = string_verdict(node, parents, value)
        if verdict is None:
            continue
        segment = ast.get_source_segment(src, node) or value
        spans.append(Span(path, node.lineno, node.col_offset, node.end_lineno or node.lineno,
                          "string", verdict[0], verdict[1], segment))  # strings: edit in VS Code
    return spans


def scan_markdown(path: str, lines: list[str]) -> list[Span]:
    spans: list[Span] = []
    fence: str | None = None
    in_snippet = False
    block: list[int] = []

    def flush() -> None:
        if not block:
            return
        text = [lines[i] for i in block]
        if not all(t.startswith(("    ", "\t")) for t in text):  # indented code block
            start, end = block[0], block[-1] + 1
            if end < len(lines) and is_blank(lines[end]) and (start == 0 or is_blank(lines[start - 1])):
                end += 1
            kind = "heading" if text[0].startswith("#") else "list" if re.match(r"\s*([-*+]|\d+\.)\s", text[0]) else "paragraph"
            spans.append(Span(path, start + 1, 0, block[-1] + 1, "markdown", "prose", kind,
                              "".join(text).rstrip("\n"), cut_start=start, cut_end=end, cut_with=[]))
        block.clear()

    for i, line in enumerate(lines):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = None
            continue
        if in_snippet:
            in_snippet = not stripped.startswith("<!-- /snippet")
            continue
        m = re.match(r"(```|~~~)", stripped)
        if m or stripped.startswith(("<!--", "#")) or is_blank(line):
            flush()
            if m:
                fence = m.group(1)
            elif stripped.startswith("<!-- snippet:"):
                in_snippet = True
            elif stripped.startswith("#"):
                block.append(i)
                flush()
            continue
        block.append(i)
    flush()
    return spans


def read_lines(path: Path) -> list[str]:
    return path.read_bytes().decode().splitlines(keepends=True)


def scan_file(path: str) -> list[Span]:
    lines = read_lines(ROOT / path)
    spans = scan_python(path, lines, "".join(lines)) if path.endswith(".py") else scan_markdown(path, lines)
    for s in spans:
        s.hash = hashlib.sha1(s.text.encode()).hexdigest()[:16]
        s.key = f"{path}:{s.line}:{s.col}:{s.hash}"
        s.before = [x.rstrip("\r\n") for x in lines[max(0, s.line - 1 - CONTEXT):s.line - 1]]
        s.after = [x.rstrip("\r\n") for x in lines[s.end_line:s.end_line + CONTEXT]]
    spans.sort(key=lambda s: (s.line, s.col))
    return spans


# --- State ---

def load_state() -> dict[str, Any]:
    state: dict[str, Any] = json.loads(STATE.read_text()) if STATE.exists() else {}
    state.setdefault("buckets", {})
    state.setdefault("exclude", [])
    return state


def save_state(state: dict[str, Any]) -> None:
    state["exclude"] = sorted(set(state["exclude"]))
    state["buckets"] = dict(sorted(state["buckets"].items()))
    STATE.write_text(json.dumps(state, indent=1) + "\n")


def excluded(path: str, dirs: list[str]) -> bool:
    return any(path == d or path.startswith(d.rstrip("/") + "/") for d in dirs)


def files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    dirs: list[str] = load_state()["exclude"]
    return [f for f in out.splitlines()
            if INCLUDE.search(f) and not EXCLUDE.search(f) and not excluded(f, dirs) and (ROOT / f).exists()]


def scan() -> list[Span]:
    buckets: dict[str, str] = load_state()["buckets"]
    spans = [s for f in files() for s in scan_file(f)]
    for s in spans:
        s.bucket = buckets.get(s.hash, "unsorted")
    return spans


def set_bucket(hashes: list[str], bucket: str) -> str | None:
    if bucket not in (*BUCKETS, "unsorted"):
        return f"no bucket {bucket!r}"
    state = load_state()
    for h in hashes:
        if bucket == "unsorted":
            state["buckets"].pop(h, None)
        else:
            state["buckets"][h] = bucket
    save_state(state)
    return None


def bucket_slop_files() -> None:
    state = load_state()
    buckets: dict[str, str] = state["buckets"]
    scanned = set(files())
    added = 0
    for path in SLOP_FILES:
        if path not in scanned:
            continue
        for s in scan_file(path):
            if s.verdict == "prose" and s.hash not in buckets:
                buckets[s.hash] = "slop"
                added += 1
    if added:
        save_state(state)


def set_exclude(path: str, on: bool) -> str | None:
    path = path.strip().strip("/")
    if not path:
        return "no path"
    state = load_state()
    if on:
        state["exclude"].append(path)
    else:
        state["exclude"] = [d for d in state["exclude"] if d != path]
    save_state(state)
    return None


# --- Edit ---

undo_stack: list[tuple[str, bytes]] = []


def delete(key: str) -> str | None:
    """Delete the span with this key. Returns an error, or None."""
    path = key.split(":", 1)[0]
    if path not in files():
        return f"not a scanned file: {path}"
    span = next((s for s in scan_file(path) if s.key == key), None)
    if span is None:
        return "the file changed; reload"
    if span.cut_with is None:
        return "this can't be deleted here; use Go to"
    lines = read_lines(ROOT / path)
    new = lines[:span.cut_start] + span.cut_with + lines[span.cut_end:]
    # Don't leave 2 blank lines where there was 1.
    s = span.cut_start
    if span.cut_with == [] and s < len(new) and is_blank(new[s]) and (s == 0 or is_blank(new[s - 1])):
        del new[s]
    text = "".join(new)
    if path.endswith(".py"):
        try:
            ast.parse(text)
        except SyntaxError as e:
            return f"the delete would break the file: {e}"
    old = (ROOT / path).read_bytes()
    (ROOT / path).write_bytes(text.encode())
    undo_stack.append((path, old))
    return None


def undo() -> str | None:
    if not undo_stack:
        return "nothing to undo"
    path, old = undo_stack.pop()
    (ROOT / path).write_bytes(old)
    return None


class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, socket_path: str):
        super().__init__("localhost", timeout=1)
        self.socket_path = socket_path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(1)
        self.sock.connect(self.socket_path)


def goto_socket(target: str) -> bool:
    """Ask a running VS Code window to open the file, as `code -g` does, but without starting a process.

    The sockets are the ones the VS Code server makes for its terminals. The newest one that answers wins.
    """
    message = json.dumps({"type": "open", "fileURIs": [f"file://{target}"], "folderURIs": [], "gotoLineMode": True})
    sockets = sorted(glob.glob(f"/run/user/{os.getuid()}/vscode-ipc-*.sock"), key=os.path.getmtime, reverse=True)
    for path in sockets:
        try:
            conn = _UnixHTTP(path)
            conn.request("POST", "/", message, {"content-type": "application/json"})
            if conn.getresponse().status == 200:
                return True
        except OSError:
            continue
    return False


def goto(path: str, line: int, col: int) -> str | None:
    if path not in files():
        return f"not a scanned file: {path}"
    target = f"{ROOT / path}:{line}:{col + 1}"
    if goto_socket(target):
        return None
    try:
        subprocess.Popen(["code", "-g", target])
    except OSError as e:
        return f"can't run code: {e}"
    return None


# --- Server ---

class Handler(BaseHTTPRequestHandler):
    def send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, value: object, status: int = 200) -> None:
        self.send(status, json.dumps(value).encode(), "application/json")

    def do_GET(self) -> None:
        if self.path == "/":
            self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/spans":
            self.send_json({"spans": [asdict(s) for s in scan()], "exclude": load_state()["exclude"]})
        else:
            self.send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        body: dict[str, Any] = json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or b"{}")
        if self.path == "/delete":
            error = delete(str(body["key"]))
        elif self.path == "/undo":
            error = undo()
        elif self.path == "/bucket":
            error = set_bucket([str(h) for h in body["hashes"]], str(body["bucket"]))
        elif self.path == "/exclude":
            error = set_exclude(str(body["path"]), bool(body["on"]))
        elif self.path == "/goto":
            error = goto(str(body["path"]), int(body["line"]), int(body["col"]))
        else:
            self.send(404, b"not found", "text/plain")
            return
        self.send_json({"error": error}, 400 if error else 200)

    def log_message(self, format: str, *args: Any) -> None:
        pass


PAGE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>prose</title>
<style>
body { font: 14px system-ui, sans-serif; margin: 0; background: #fafafa; color: #000; }
header { position: sticky; top: 0; background: #fff; border-bottom: 1px solid #ddd; padding: 8px 16px;
         display: flex; gap: 12px; align-items: center; flex-wrap: wrap; z-index: 1; }
header input[type=text] { font: inherit; padding: 4px 6px; width: 220px; }
#msg { color: #000; font-weight: 600; }
main { padding: 8px 16px 60vh; max-width: 1100px; }
.file { font-weight: 600; margin: 18px 0 4px; color: #000; }
.file a, #excl a { cursor: pointer; }
.file a:hover { text-decoration: line-through; }
.tabs button.on { background: #dceffc; color: #000; font-weight: 600; }
#excl { font-size: 12px; color: #000; }
#excl a { color: #000; margin-left: 6px; }
.span.slop { border-left-color: #e66; }
.span.human { border-left-color: #4a4; }
.tag { font-size: 11px; padding: 0 4px; border-radius: 3px; }
.tag.slop { background: #fdd; } .tag.human { background: #dfd; }
.span { background: #fff; border: 1px solid #e3e3e3; border-left: 4px solid #9ab; border-radius: 3px;
        margin: 4px 0; padding: 4px 8px; }
.span.code { border-style: dashed; }
.span.sel { outline: 2px solid #48f; }
.meta { display: flex; gap: 8px; align-items: center; font-size: 12px; color: #000; }
.meta .loc { font-family: monospace; }
.meta .grow { flex: 1; }
pre { margin: 2px 0; white-space: pre-wrap; font: 13px ui-monospace, monospace; }
pre.ctx { color: #000; }
pre.text { color: #000; background: #dceffc; padding: 2px 4px; }
.hidectx pre.text { background: none; padding: 0; }
button { font: inherit; font-size: 12px; cursor: pointer; }
button { color: #000; }
.hidectx pre.ctx { display: none; }
</style></head>
<body>
<header>
  <span class="tabs" id="tabs"></span>
  <input type="text" id="q" placeholder="text regex  ( / )">
  <input type="text" id="p" placeholder="path regex">
  <span id="kinds"></span>
  <label><input type="checkbox" id="showcode"> code too</label>
  <label><input type="checkbox" id="ctx" checked> context</label>
  <button id="undo">undo (u)</button>
  <span id="count"></span>
  <span id="msg"></span>
  <span style="font-size:12px">j/k move · d delete · g go to · s slop · h human · n unsorted · u undo ·
    click a path part to exclude it</span>
  <span id="excl"></span>
</header>
<main id="list"></main>
<script>
let spans = [], shown = [], sel = 0, tab = "unsorted", exclude = [];
const tabs = ["unsorted", "slop", "human", "all"];
function drawTabs() {
  $("tabs").innerHTML = tabs.map(t => {
    const n = t === "all" ? spans.filter(s => s.verdict === "prose").length
                          : spans.filter(s => s.verdict === "prose" && s.bucket === t).length;
    return `<button data-t="${t}" class="${t === tab ? "on" : ""}">${t} ${n}</button>`;
  }).join("");
  $("excl").innerHTML = exclude.length ? "excluded:" + exclude.map(d =>
    `<a data-d="${esc(d)}" title="include again">${esc(d)}/ ✕</a>`).join("") : "";
}
const $ = id => document.getElementById(id);
setTimeout(() => {
  $("tabs").onclick = e => { const b = e.target.closest("button"); if (b) { tab = b.dataset.t; sel = 0; render(); } };
  $("excl").onclick = async e => { const a = e.target.closest("a");
    if (a && await post("/exclude", {path: a.dataset.d, on: false})) load(); };
});
const kinds = ["comment", "docstring", "string", "markdown"];
const kindOn = Object.fromEntries(kinds.map(k => [k, true]));
$("kinds").innerHTML = kinds.map(k => `<label><input type="checkbox" data-k="${k}" checked> ${k}</label>`).join(" ");
$("kinds").onchange = e => { kindOn[e.target.dataset.k] = e.target.checked; render(); };
for (const id of ["q", "p", "showcode"]) $(id).oninput = () => { sel = 0; render(); };
$("ctx").onchange = () => document.body.classList.toggle("hidectx", !$("ctx").checked);

const esc = s => s.replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"})[c]);
function re(id) { try { return new RegExp($(id).value, "i"); } catch { return /(?:)/; } }

async function post(url, body) {
  const r = await fetch(url, {method: "POST", body: JSON.stringify(body || {})});
  const j = await r.json();
  $("msg").textContent = j.error || "";
  return !j.error;
}
async function load() { const j = await (await fetch("/spans")).json(); spans = j.spans; exclude = j.exclude; render(); }

function render() {
  const q = re("q"), p = re("p"), code = $("showcode").checked;
  shown = spans.filter(s => kindOn[s.kind] && (code || s.verdict === "prose") && q.test(s.text) && p.test(s.path)
                          && (tab === "all" || s.bucket === tab));
  drawTabs();
  sel = Math.min(sel, Math.max(0, shown.length - 1));
  let html = "", file = null;
  shown.forEach((s, i) => {
    if (s.path !== file) {
      file = s.path;
      const parts = file.split("/");
      html += `<div class="file">` + parts.map((part, j) =>
        `<a data-x="${esc(parts.slice(0, j + 1).join("/"))}" title="exclude">${esc(part)}</a>`).join("/") + `</div>`;
    }
    html += `<div class="span ${s.verdict} ${s.bucket}${i === sel ? " sel" : ""}" data-i="${i}">
      <div class="meta"><span class="loc">${s.line}</span><span>${s.kind} · ${esc(s.why)}</span>
      ${s.bucket !== "unsorted" ? `<span class="tag ${s.bucket}">${s.bucket}</span>` : ""}<span class="grow"></span>
      <button class="bk" data-b="slop" data-i="${i}">slop</button>
      <button class="bk" data-b="human" data-i="${i}">human</button>
      ${s.bucket !== "unsorted" ? `<button class="bk" data-b="unsorted" data-i="${i}">unsort</button>` : ""}
      <button class="go" data-i="${i}">go to</button>
      ${s.cut_with ? `<button class="del" data-i="${i}">delete</button>` : ""}</div>
      ${s.before.length ? `<pre class="ctx">${esc(s.before.join("\n"))}</pre>` : ""}
      <pre class="text">${esc(s.text)}</pre>
      ${s.after.length ? `<pre class="ctx">${esc(s.after.join("\n"))}</pre>` : ""}</div>`;
  });
  $("list").innerHTML = html;
  $("count").textContent = `${shown.length} / ${spans.length}`;
}

async function del(i) { if (shown[i] && await post("/delete", {key: shown[i].key})) { sel = i; await load(); } }
async function bucket(i, b) {
  const s = shown[i];
  if (!s || !await post("/bucket", {hashes: [s.hash], bucket: b})) return;
  for (const t of spans) if (t.hash === s.hash) t.bucket = b;
  sel = i; render();
}
async function excludeDir(d) { if (await post("/exclude", {path: d, on: true})) load(); }
function go(i) { const s = shown[i]; if (s) post("/goto", {path: s.path, line: s.line, col: s.col}); }
async function undo() { if (await post("/undo")) await load(); }
function select(i) {
  sel = Math.max(0, Math.min(i, shown.length - 1));
  document.querySelectorAll(".span.sel").forEach(e => e.classList.remove("sel"));
  const el = document.querySelector(`.span[data-i="${sel}"]`);
  if (el) { el.classList.add("sel"); el.scrollIntoView({block: "nearest"}); }
}

$("list").onclick = e => {
  const b = e.target.closest("button"), s = e.target.closest(".span"), x = e.target.closest("a[data-x]");
  if (x) excludeDir(x.dataset.x);
  else if (b && b.classList.contains("bk")) bucket(+b.dataset.i, b.dataset.b);
  else if (b && b.classList.contains("del")) del(+b.dataset.i);
  else if (b && b.classList.contains("go")) go(+b.dataset.i);
  else if (s) select(+s.dataset.i);
};
$("undo").onclick = undo;
document.onkeydown = e => {
  if (e.target.tagName === "INPUT" && e.target.type === "text") { if (e.key === "Escape") e.target.blur(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const k = {j: () => select(sel + 1), k: () => select(sel - 1), d: () => del(sel), g: () => go(sel), u: undo,
             s: () => bucket(sel, "slop"), h: () => bucket(sel, "human"), n: () => bucket(sel, "unsorted"),
             "/": () => $("q").focus()}[e.key];
  if (k) { e.preventDefault(); k(); }
};
load();
</script>
</body></html>
"""


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
