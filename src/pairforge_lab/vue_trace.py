from __future__ import annotations

from contextlib import closing
from pathlib import Path
import json
import os
import shutil
import subprocess
from typing import Any

from .utils import dumps, new_id, utc_now
from .v10_schema import ensure_v10_schema


TRACE_INIT_SCRIPT = r"""
(() => {
  if (window.__PAIRFORGE_TRACE_INSTALLED__) return;
  window.__PAIRFORGE_TRACE_INSTALLED__ = true;
  window.__PAIRFORGE_TRACE__ = [];
  const push = (kind, data={}) => {
    const item = {ts: new Date().toISOString(), kind, ...data};
    window.__PAIRFORGE_TRACE__.push(item);
    if (window.__PAIRFORGE_TRACE__.length > 5000) window.__PAIRFORGE_TRACE__.shift();
    try { console.debug('[PAIRFORGE_TRACE]', JSON.stringify(item)); } catch (_) {}
  };
  window.__PAIRFORGE_PUSH__ = push;

  const originalFetch = window.fetch;
  window.fetch = async function(input, init={}) {
    const url = typeof input === 'string' ? input : input?.url;
    const method = init?.method || input?.method || 'GET';
    push('fetch:start', {url, method});
    const started = performance.now();
    try {
      const response = await originalFetch.apply(this, arguments);
      push('fetch:end', {url, method, status: response.status, durationMs: Math.round(performance.now()-started)});
      return response;
    } catch (error) {
      push('fetch:error', {url, method, error: String(error), durationMs: Math.round(performance.now()-started)});
      throw error;
    }
  };

  const XHROpen = XMLHttpRequest.prototype.open;
  const XHRSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function(method, url) { this.__pf = {method, url}; return XHROpen.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function() {
    const meta = this.__pf || {};
    const started = performance.now();
    push('xhr:start', meta);
    this.addEventListener('loadend', () => push('xhr:end', {...meta, status:this.status, durationMs:Math.round(performance.now()-started)}));
    return XHRSend.apply(this, arguments);
  };

  ['click','input','change','submit','keydown'].forEach(type => {
    document.addEventListener(type, event => {
      const el = event.target;
      const selector = el?.id ? '#' + el.id : el?.getAttribute?.('data-testid') ? `[data-testid="${el.getAttribute('data-testid')}"]` : el?.tagName?.toLowerCase();
      push('ui:event', {event:type, selector, text:(el?.innerText || el?.value || '').slice(0,120)});
    }, true);
  });

  const wrapHistory = (name) => {
    const original = history[name];
    history[name] = function() { const out = original.apply(this, arguments); push('route:'+name,{url:location.href}); return out; };
  };
  wrapHistory('pushState'); wrapHistory('replaceState');
  addEventListener('popstate', () => push('route:popstate',{url:location.href}));
  addEventListener('error', e => push('window:error',{message:e.message, file:e.filename, line:e.lineno}));
  addEventListener('unhandledrejection', e => push('promise:rejection',{reason:String(e.reason)}));

  let mutationTimer = 0;
  new MutationObserver(records => {
    clearTimeout(mutationTimer);
    mutationTimer = setTimeout(() => push('dom:mutation',{count:records.length, title:document.title}), 80);
  }).observe(document.documentElement, {subtree:true, childList:true, attributes:true, characterData:false});

  const listeners = new Map();
  const hook = window.__VUE_DEVTOOLS_GLOBAL_HOOK__ || {};
  hook.enabled = true;
  hook.apps = hook.apps || [];
  hook.on = hook.on || ((event, fn) => { const xs=listeners.get(event)||[]; xs.push(fn); listeners.set(event,xs); });
  hook.once = hook.once || ((event, fn) => { const wrapped=(...args)=>{fn(...args);hook.off(event,wrapped)};hook.on(event,wrapped); });
  hook.off = hook.off || ((event, fn) => { listeners.set(event,(listeners.get(event)||[]).filter(x=>x!==fn)); });
  const priorEmit = hook.emit?.bind(hook);
  hook.emit = function(event, ...args) {
    try {
      const component = args.find(x => x && typeof x === 'object' && (x.type || x.uid));
      const name = component?.type?.name || component?.type?.__name || component?.type?.__file || component?.uid;
      push('vue:'+event,{component:String(name||''), summary:args.map(x=>typeof x).join(',')});
      (listeners.get(event)||[]).forEach(fn=>{try{fn(...args)}catch(_){}});
      if (priorEmit) priorEmit(event,...args);
    } catch (_) {}
  };
  window.__VUE_DEVTOOLS_GLOBAL_HOOK__ = hook;
  push('trace:installed',{url:location.href});
})();
"""


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Vue runtime tracing requires Playwright. Install with: pip install -e .") from exc
    return sync_playwright


def _run_actions(page, actions: list[dict[str, Any]], screenshots: Path) -> None:
    for index, action in enumerate(actions):
        kind = action.get("type", "wait")
        if kind == "click":
            page.locator(action["selector"]).click(timeout=int(action.get("timeout", 10000)))
        elif kind == "fill":
            page.locator(action["selector"]).fill(str(action.get("value", "")), timeout=int(action.get("timeout", 10000)))
        elif kind == "press":
            page.locator(action["selector"]).press(action.get("key", "Enter"))
        elif kind == "goto":
            page.goto(action["url"], wait_until=action.get("wait_until", "domcontentloaded"))
        elif kind == "screenshot":
            path = screenshots / action.get("name", f"step-{index}.png")
            page.screenshot(path=str(path), full_page=bool(action.get("full_page", True)))
        else:
            page.wait_for_timeout(int(action.get("ms", 500)))


def _trace_graph(events: list[dict]) -> dict:
    nodes = []
    edges = []
    previous = None
    for index, event in enumerate(events[-300:]):
        node_id = f"evt_{index}"
        label = event.get("kind", "event")
        detail = event.get("url") or event.get("selector") or event.get("component") or event.get("message") or ""
        nodes.append({"id": node_id, "label": f"{label}\n{str(detail)[:80]}", "kind": label, "detail": json.dumps(event, ensure_ascii=False)})
        if previous:
            edges.append({"source": previous, "target": node_id, "label": "next"})
        previous = node_id
    return {"nodes": nodes, "edges": edges}


def run_vue_trace(
    store,
    *,
    url: str,
    initiative_id: str | None = None,
    session_id: str | None = None,
    actions_path: Path | None = None,
    duration_ms: int = 1200,
    browser_executable: str | None = None,
    headed: bool = False,
) -> dict:
    ensure_v10_schema(store)
    run_id = new_id("trace")
    output_dir = store.meta / "traces" / run_id
    output_dir.mkdir(parents=True, exist_ok=True)
    screenshots = output_dir / "screenshots"
    screenshots.mkdir(exist_ok=True)
    started = utc_now()
    with closing(store.connect()) as conn:
        conn.execute(
            "INSERT INTO trace_runs(id,initiative_id,session_id,kind,target,status,started_at) VALUES(?,?,?,?,?,?,?)",
            (run_id, initiative_id, session_id, "vue-runtime", url, "RUNNING", started),
        )
        conn.commit()

    actions = []
    if actions_path:
        actions = json.loads(actions_path.read_text(encoding="utf-8"))
        if isinstance(actions, dict):
            actions = actions.get("actions", [])
    browser_logs = []
    network = []
    status = "PASS"
    error_detail = ""
    try:
        sync_playwright = _require_playwright()
        with sync_playwright() as p:
            launch_args = {"headless": not headed}
            if browser_executable:
                launch_args["executable_path"] = browser_executable
            elif os.environ.get("PAIRFORGE_BROWSER_EXECUTABLE"):
                launch_args["executable_path"] = os.environ["PAIRFORGE_BROWSER_EXECUTABLE"]
            elif shutil.which("chromium"):
                launch_args["executable_path"] = shutil.which("chromium")
            browser = p.chromium.launch(**launch_args)
            context = browser.new_context(ignore_https_errors=True)
            context.add_init_script(TRACE_INIT_SCRIPT)
            page = context.new_page()
            page.on("console", lambda msg: browser_logs.append({"type": msg.type, "text": msg.text}))
            page.on("request", lambda req: network.append({"phase": "request", "method": req.method, "url": req.url}))
            page.on("response", lambda res: network.append({"phase": "response", "status": res.status, "url": res.url}))
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            _run_actions(page, actions, screenshots)
            page.wait_for_timeout(duration_ms)
            events = page.evaluate("window.__PAIRFORGE_TRACE__ || []")
            page.screenshot(path=str(screenshots / "final.png"), full_page=True)
            browser.close()
    except Exception as exc:
        status = "FAIL"
        error_detail = f"{type(exc).__name__}: {exc}"
        events = []

    trace_path = output_dir / "trace.jsonl"
    trace_path.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in events) + ("\n" if events else ""), encoding="utf-8")
    (output_dir / "network.json").write_text(json.dumps(network, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "console.json").write_text(json.dumps(browser_logs, ensure_ascii=False, indent=2), encoding="utf-8")
    graph = _trace_graph(events)
    (output_dir / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    ended = utc_now()
    with closing(store.connect()) as conn:
        conn.execute(
            "UPDATE trace_runs SET status=?,output_path=?,ended_at=?,metadata_json=? WHERE id=?",
            (status, str(output_dir), ended, dumps({"events": len(events), "network": len(network), "error": error_detail}), run_id),
        )
        conn.commit()
    return {
        "run_id": run_id,
        "status": status,
        "url": url,
        "events": len(events),
        "output_dir": str(output_dir),
        "trace": str(trace_path),
        "graph": str(output_dir / "graph.json"),
        "error": error_detail,
    }


def generate_vue_plugin(output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    plugin = r"""
// PairForge Vue runtime plugin. Import only in local/dev validation builds.
export const PairForgeTracePlugin = {
  install(app, options={}) {
    const sink = options.sink || ((event) => {
      window.__PAIRFORGE_TRACE__ = window.__PAIRFORGE_TRACE__ || [];
      window.__PAIRFORGE_TRACE__.push({ts:new Date().toISOString(), ...event});
    });
    app.mixin({
      beforeCreate(){ sink({kind:'vue:beforeCreate', component:this.$options?.name || this.$options?.__name || 'anonymous'}); },
      mounted(){ sink({kind:'vue:mounted', component:this.$options?.name || this.$options?.__name || 'anonymous'}); },
      updated(){ sink({kind:'vue:updated', component:this.$options?.name || this.$options?.__name || 'anonymous'}); },
      unmounted(){ sink({kind:'vue:unmounted', component:this.$options?.name || this.$options?.__name || 'anonymous'}); },
      errorCaptured(error, instance, info){ sink({kind:'vue:error', error:String(error), info}); return false; }
    });
    app.config.globalProperties.$pairforgeTrace = sink;
  }
};
"""
    output.write_text(plugin.strip() + "\n", encoding="utf-8")
    return output
