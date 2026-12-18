"""Tracker falso: faz exatamente o que o ESP32 vai fazer, para testar a API sem hardware
e para comparar com o Serial do ESP quando alguma coisa não bate certo.

Só usa a biblioteca padrão do Python (não precisa do .venv).

    python tools/fake_tracker.py --api http://127.0.0.1:9002 pair 123456
    python tools/fake_tracker.py ping                 # pedido assinado
    python tools/fake_tracker.py ping -v              # mostra o texto canónico e a assinatura
    python tools/fake_tracker.py ping --skew 600      # relógio 10 min adiantado (deve dar bad_timestamp)
    python tools/fake_tracker.py ping --replay        # repete o mesmo nonce (deve dar replayed_nonce)
    python tools/fake_tracker.py ping --tamper        # muda o corpo depois de assinar (deve dar bad_signature)
    python tools/fake_tracker.py time
    python tools/fake_tracker.py vector               # vetor de teste fixo, para comparar com o ESP

Treinos (o mesmo protocolo que o firmware vai usar):
    python tools/fake_tracker.py session --minutes 75 # grava um treino simulado (como na flash do tracker)
    python tools/fake_tracker.py sessions             # lista os treinos simulados e se já foram enviados
    python tools/fake_tracker.py upload               # envia os que faltam (retoma onde ficou)
    python tools/fake_tracker.py upload --cut-after 5 # "a ligação cai" depois de 5 blocos: corre outra vez para retomar

O estado (id e chave) fica em tools/.fake_tracker.json (está no .gitignore: tem a chave).
Os treinos simulados ficam em tools/fake_sessions/ (também no .gitignore).
"""
from __future__ import annotations

import argparse
import http.client as httpclient
import hashlib
import hmac
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).parent))
import synth_session  # noqa: E402

STATE = Path(__file__).with_name(".fake_tracker.json")
SESSIONS = Path(__file__).with_name("fake_sessions")
CHUNK = 32 * 1024
FILES = ("gps.csv", "imu.csv")
SCHEME = "CALSSIST-HMAC-SHA256"


def canonical_string(method: str, path: str, device_id: str, ts: str, nonce: str, body: bytes) -> str:
    return "\n".join([SCHEME, method.upper(), path, device_id, ts, nonce, hashlib.sha256(body).hexdigest()])


def sign(key: bytes, canonical: str) -> str:
    return hmac.new(key, canonical.encode(), hashlib.sha256).hexdigest()


def http(method: str, url: str, body: bytes = b"", headers: dict | None = None) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, data=body if method != "GET" else None, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, dict(r.headers), json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {"raw": raw.decode(errors="replace")}
        return e.code, dict(e.headers), data


def show(status: int, headers: dict, data: dict) -> None:
    print(f"HTTP {status}   X-Server-Time: {headers.get('X-Server-Time', headers.get('x-server-time', '-'))}")
    print(json.dumps(data, indent=2, ensure_ascii=False))


def load() -> dict:
    if not STATE.exists():
        sys.exit("Ainda não está emparelhado. Corre primeiro: pair <código>")
    return json.loads(STATE.read_text())


def cmd_pair(api: str, code: str) -> int:
    key = secrets.token_bytes(32)  # no ESP: esp_fill_random() com o Wi-Fi ligado
    body = json.dumps({"code": code, "key": key.hex(), "hw": "fake-tracker", "fw": "py-0.1"}).encode()
    status, h, data = http("POST", api + "/api/devices/pair", body)
    show(status, h, data)
    if status == 201:
        STATE.write_text(json.dumps({"api": api, "device_id": data["device_id"], "key": key.hex()}, indent=2))
        print(f"\nGuardado em {STATE.name}. Agora: python tools/fake_tracker.py ping")
        return 0
    return 1


def cmd_ping(api: str | None, verbose: bool, skew: int, replay: bool, tamper: bool) -> int:
    st = load()
    api = api or st["api"]
    key = bytes.fromhex(st["key"])
    dev = st["device_id"]
    path = f"/api/devices/{dev}/ping"
    body = json.dumps({"msg": "olá do tracker", "bat_mv": 3987}, ensure_ascii=False).encode()
    ts = str(int(time.time()) + skew)
    nonce = st.get("last_nonce") if replay and st.get("last_nonce") else secrets.token_hex(16)
    canon = canonical_string("POST", path, dev, ts, nonce, body)
    sig = sign(key, canon)
    if verbose:
        print("--- texto canónico ---")
        print(canon)
        print("--- assinatura ---")
        print(sig, "\n")
    if tamper:
        body = body.replace(b"3987", b"9999")
    status, h, data = http("POST", api + path, body, {"X-Device-Id": dev, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig})
    show(status, h, data)
    if status == 200:  # só um pedido aceite "gasta" o nonce
        st["last_nonce"] = nonce
        STATE.write_text(json.dumps(st, indent=2))
    return 0 if status == 200 else 1


def cmd_vector() -> int:
    """Valores fixos: o ESP tem de dar exatamente a mesma assinatura (ver README da API)."""
    key = bytes(range(32))  # 00 01 02 ... 1f
    body = b'{"hello":"calssist"}'
    canon = canonical_string("POST", "/api/devices/trk-TEST2345/ping", "trk-TEST2345", "1797206400", "0123456789abcdef", body)
    print("chave (hex):", key.hex())
    print("corpo:      ", body.decode())
    print("--- texto canónico ---")
    print(canon)
    print("--- assinatura ---")
    print(sign(key, canon))
    return 0


# ---------------------------------------------------------------- treinos
class Conn:
    """Uma só ligação HTTP(S) para a sincronização toda (keep-alive), como o ESP vai fazer:
    o handshake TLS no ESP32 demora 1–2 s, por isso não se abre uma ligação por bloco."""

    def __init__(self, st: dict, api: str | None):
        self.api = (api or st["api"]).rstrip("/")
        u = urlsplit(self.api)
        self.prefix = u.path.rstrip("/")
        cls = httpclient.HTTPSConnection if u.scheme == "https" else httpclient.HTTPConnection
        self.c = cls(u.hostname, u.port or (443 if u.scheme == "https" else 80), timeout=20)
        self.dev = st["device_id"]
        self.key = bytes.fromhex(st["key"])
        self.requests = 0

    def call(self, method: str, path: str, body: bytes = b"", headers: dict | None = None) -> tuple[int, dict, dict]:
        full = self.prefix + path
        ts, nonce = str(int(time.time())), secrets.token_hex(16)
        sig = sign(self.key, canonical_string(method, full, self.dev, ts, nonce, body))
        h = {"X-Device-Id": self.dev, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig,
             "Content-Type": "application/octet-stream" if method == "PUT" else "application/json", **(headers or {})}
        self.c.request(method, full, body=body if method != "HEAD" else None, headers=h)
        r = self.c.getresponse()
        raw = r.read()
        self.requests += 1
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {"raw": raw[:200].decode(errors="replace")}
        return r.status, {k.lower(): v for k, v in r.getheaders()}, data


def cmd_session(minutes: float, seed: int | None) -> int:
    st = load()
    SESSIONS.mkdir(exist_ok=True)
    n = max([int(p.name) for p in SESSIONS.iterdir() if p.name.isdigit()] + [0]) + 1
    truth = synth_session.generate(SESSIONS / f"{n:06d}", number=n, minutes=minutes, seed=seed, device=st["device_id"])
    size = sum((SESSIONS / f"{n:06d}" / f).stat().st_size for f in FILES)
    print(f"Sessão {n:06d} gravada: {minutes:g} min, {size / 1024:.0f} KB "
          f"(real: {truth['distance_m']} m, vmax {truth['vmax_kmh']} km/h, {truth['sprints']} sprints)")
    print("Agora: python tools/fake_tracker.py upload")
    return 0


def cmd_sessions() -> int:
    if not SESSIONS.exists() or not any(SESSIONS.iterdir()):
        print("Sem treinos simulados. Cria um: python tools/fake_tracker.py session")
        return 0
    for d in sorted(p for p in SESSIONS.iterdir() if p.name.isdigit()):
        size = sum((d / f).stat().st_size for f in FILES if (d / f).exists())
        print(f"  {d.name}  {size / 1024:7.0f} KB  {'(enviada)' if (d / 'synced').exists() else '(por enviar)'}")
    return 0


def upload_session(conn: Conn, d: Path, budget: list[int]) -> bool:
    """Envia uma sessão. budget[0] = blocos que ainda pode enviar antes de "cair a ligação" (-1 = sem limite)."""
    n = int(d.name)
    base = f"/api/devices/{conn.dev}/sessions/{n}"
    status, _, data = conn.call("POST", base, (d / "meta.json").read_bytes())
    if status not in (200, 201):
        print(f"  {d.name}: criar sessão -> HTTP {status} {data}")
        return False
    if data.get("state") == "complete":
        print(f"  {d.name}: a API já a tinha toda (resposta anterior perdida?)")
    files = {}
    for name in FILES:
        p = d / name
        if not p.exists():
            continue
        content = p.read_bytes()
        files[name] = content
        status, h, _ = conn.call("HEAD", f"{base}/files/{name}")
        off = int(h.get("x-offset", 0))
        if off:
            print(f"  {d.name}/{name}: a API já tem {off} de {len(content)} bytes, continua daí")
        while off < len(content):
            if budget[0] == 0:
                print(f"  [corte] ligação cortada (simulado) em {d.name}/{name}, byte {off}. Corre outra vez para retomar.")
                return False
            status, h, data = conn.call("PUT", f"{base}/files/{name}", content[off:off + CHUNK], {"X-Offset": str(off)})
            if status == 409 and data.get("detail", {}).get("error") == "session_complete":
                break
            if status not in (200, 409):
                print(f"  {d.name}/{name}: HTTP {status} {data}")
                return False
            off = int(h["x-offset"])   # 409 = desfasado: a API diz onde continuar
            budget[0] -= 1 if budget[0] > 0 else 0
        print(f"  {d.name}/{name}: {len(content)} bytes ok")
    body = json.dumps({"files": {k: {"size": len(v), "sha256": hashlib.sha256(v).hexdigest()} for k, v in files.items()}}).encode()
    status, _, data = conn.call("POST", f"{base}/complete", body)
    if status == 200:
        (d / "synced").write_text("1")
        print(f"  {d.name}: fechada na API ({data.get('bytes')} bytes) -> marcada como enviada")
        return True
    print(f"  {d.name}: complete -> HTTP {status} {data}")
    return False


def cmd_upload(api: str | None, cut_after: int | None) -> int:
    st = load()
    pending = sorted(p for p in SESSIONS.iterdir() if p.name.isdigit() and not (p / "synced").exists()) if SESSIONS.exists() else []
    if not pending:
        print("Nada por enviar.")
        return 0
    conn = Conn(st, api)
    t0 = time.time()
    budget = [cut_after if cut_after is not None else -1]
    ok = True
    for d in pending:
        if not upload_session(conn, d, budget):
            ok = False
            break
    dt = time.time() - t0
    print(f"{conn.requests} pedidos numa só ligação, {dt:.1f} s")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Tracker falso do Calssist")
    ap.add_argument("--api", help="ex.: http://127.0.0.1:9002 (por omissão o do emparelhamento)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pair")
    p.add_argument("code")
    g = sub.add_parser("ping")
    g.add_argument("-v", "--verbose", action="store_true")
    g.add_argument("--skew", type=int, default=0, help="segundos a somar ao relógio")
    g.add_argument("--replay", action="store_true", help="reutiliza o último nonce")
    g.add_argument("--tamper", action="store_true", help="altera o corpo depois de assinar")
    sub.add_parser("time")
    sub.add_parser("vector")
    ss = sub.add_parser("session")
    ss.add_argument("--minutes", type=float, default=75)
    ss.add_argument("--seed", type=int)
    sub.add_parser("sessions")
    up = sub.add_parser("upload")
    up.add_argument("--cut-after", type=int, help="simula a ligação a cair depois de N blocos")
    a = ap.parse_args()

    if a.cmd == "pair":
        return cmd_pair((a.api or "http://127.0.0.1:9002").rstrip("/"), a.code)
    if a.cmd == "ping":
        return cmd_ping(a.api.rstrip("/") if a.api else None, a.verbose, a.skew, a.replay, a.tamper)
    if a.cmd == "session":
        return cmd_session(a.minutes, a.seed)
    if a.cmd == "sessions":
        return cmd_sessions()
    if a.cmd == "upload":
        return cmd_upload(a.api, a.cut_after)
    if a.cmd == "time":
        api = a.api or (json.loads(STATE.read_text())["api"] if STATE.exists() else "http://127.0.0.1:9002")
        show(*http("GET", api.rstrip("/") + "/api/devices/time"))
        return 0
    return cmd_vector()


if __name__ == "__main__":
    sys.exit(main())
