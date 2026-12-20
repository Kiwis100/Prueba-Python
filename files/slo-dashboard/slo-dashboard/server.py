import json, os, time, threading
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import requests

ROOT = Path(__file__).parent

# .env sencillo (sin dependencias extra)
env_file = ROOT / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
BASE = os.environ.get("INSTANA_URL", "").rstrip("/")
TOKEN = os.environ.get("INSTANA_TOKEN", "")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", CFG.get("port", 8080)))
HEAD = {"authorization": f"apiToken {TOKEN}"}

_cache, _lock = {}, threading.Lock()


def cached(key, ttl, fn):
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (time.time(), val)
    return val


def get_configs():
    def fetch():
        r = requests.get(f"{BASE}/api/settings/slo", headers=HEAD, params={"pageSize": 200}, timeout=30)
        r.raise_for_status()
        d = r.json()
        return d["items"] if isinstance(d, dict) and "items" in d else d
    items = cached("configs", CFG["config_cache_seconds"], fetch)
    inc = [s.lower() for s in CFG.get("include_names", [])]
    exc = [s.lower() for s in CFG.get("exclude_names", [])]
    out = []
    for c in items:
        n = (c.get("name") or "").lower()
        if inc and not any(i in n for i in inc):
            continue
        if any(e in n for e in exc):
            continue
        out.append(c)
    return out


def get_item(c, frm, to):
    ent, ind = c.get("entity") or {}, c.get("indicator") or {}
    item = {
        "id": c.get("id"), "name": c.get("name"),
        "entityType": ent.get("type", ""),
        "blueprint": ind.get("blueprint") or ind.get("type", ""),
    }
    params = {"from": frm, "to": to} if frm and to else {}

    def fetch():
        r = requests.get(f"{BASE}/api/slo/report/{c['id']}", headers=HEAD, params=params, timeout=60)
        r.raise_for_status()
        return r.json()
    try:
        d = cached(("rep", c["id"], frm, to), CFG["report_cache_seconds"], fetch)
        item.update(target=d.get("slo"), sli=d.get("sli"),
                    budgetLeft=d.get("errorBudgetRemaining"), budgetTotal=d.get("totalErrorBudget"),
                    state=d.get("healthState"), score=d.get("healthScore"),
                    from_=d.get("fromTimestamp"), to=d.get("toTimestamp"))
    except Exception as e:
        item["error"] = str(e)
    return item


class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.send(200, (ROOT / "static" / "index.html").read_bytes(), "text/html")
        if u.path == "/api/ui-config":
            return self.send(200, {"aliases": CFG.get("aliases", {})})
        if u.path == "/api/slos":
            if not BASE or not TOKEN:
                return self.send(500, {"error": "Falta INSTANA_URL o INSTANA_TOKEN en el archivo .env"})
            q = parse_qs(u.query)
            frm, to = q.get("from", [None])[0], q.get("to", [None])[0]
            try:
                cfgs = get_configs()
                with ThreadPoolExecutor(max_workers=8) as ex:
                    items = list(ex.map(lambda c: get_item(c, frm, to), cfgs))
                return self.send(200, {"generatedAt": int(time.time() * 1000), "items": items})
            except Exception as e:
                return self.send(502, {"error": f"No se pudo consultar Instana: {e}"})
        self.send(404, {"error": "No encontrado"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Dashboard en http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
