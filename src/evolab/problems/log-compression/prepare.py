"""Deterministic generator of realistic log files.

dev:     web access log, application log, JSON-lines events (seeds 1-3)
holdout: the same three kinds with other seeds, PLUS a syslog-style file that
         never appears in dev. That last one measures whether a candidate
         generalizes or just memorized the dev formats.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

TARGET_BYTES = 700_000

PATHS = [
    "/",
    "/login",
    "/logout",
    "/api/v1/users/{id}",
    "/api/v1/orders/{id}",
    "/api/v1/orders",
    "/static/js/app.{h}.js",
    "/static/css/main.{h}.css",
    "/products/{id}",
    "/search?q={q}",
    "/cart",
    "/checkout",
    "/health",
    "/favicon.ico",
]
UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "curl/8.11.0",
    "python-requests/2.32.3",
    "Googlebot/2.1 (+http://www.google.com/bot.html)",
]
WORDS = ["cadeira", "mesa", "notebook", "camiseta", "tenis", "livro", "fone", "monitor", "cafe", "mochila"]
MODULES = [
    "app.api.orders",
    "app.api.users",
    "app.db.pool",
    "app.cache",
    "app.worker.email",
    "app.auth",
    "app.payments.pix",
    "app.search",
]


def _zipf(rng: random.Random, n: int, s: float = 1.2) -> int:
    weights = [1 / (i + 1) ** s for i in range(n)]
    return rng.choices(range(n), weights)[0]


def _clock(rng: random.Random, seed: int):
    t = datetime(2026, 11, 3, 0, 0, 0) + timedelta(days=seed)
    while True:
        t += timedelta(milliseconds=rng.expovariate(1 / 180))
        yield t


def access_log(seed: int) -> str:
    rng = random.Random(seed)
    ips = [
        f"{rng.randint(1, 223)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        for _ in range(400)
    ]
    hashes = [f"{rng.getrandbits(32):08x}" for _ in range(4)]
    out, size, clock = [], 0, _clock(rng, seed)
    while size < TARGET_BYTES:
        t = next(clock)
        path = rng.choice(PATHS).format(id=rng.randint(1, 50_000), h=rng.choice(hashes), q=rng.choice(WORDS))
        method = "POST" if path in ("/login", "/checkout", "/api/v1/orders") and rng.random() < 0.7 else "GET"
        status = rng.choices([200, 304, 301, 404, 500, 401], [80, 8, 3, 6, 1, 2])[0]
        nbytes = 0 if status == 304 else int(rng.lognormvariate(8, 1.5))
        ref = "-" if rng.random() < 0.6 else f"https://loja.example.com{rng.choice(PATHS[:3])}"
        line = (
            f'{ips[_zipf(rng, len(ips))]} - - [{t:%d/%b/%Y:%H:%M:%S} -0300] "{method} {path} HTTP/1.1" '
            f'{status} {nbytes} "{ref}" "{UAS[_zipf(rng, len(UAS))]}" {rng.uniform(0.001, 1.5):.3f}\n'
        )
        out.append(line)
        size += len(line)
    return "".join(out)


def app_log(seed: int) -> str:
    rng = random.Random(seed)
    templates = [
        ("INFO", "request completed method={m} path={p} status={s} duration_ms={d}"),
        ("INFO", "order created order_id={o} user_id={u} total={v:.2f} currency=BRL items={n}"),
        ("DEBUG", "cache {hm} key=user:{u}:profile ttl={ttl}"),
        (
            "WARNING",
            "slow query took {d}ms: SELECT * FROM orders WHERE user_id = {u} ORDER BY created_at DESC LIMIT 50",
        ),
        ("INFO", "pix payment confirmed txid={tx} amount={v:.2f}"),
        ("ERROR", "connection to db-replica-{r} lost, retrying in {ttl}s (attempt {n}/5)"),
        ("INFO", "email queued template=order_confirmation to_user={u} job_id={tx}"),
    ]
    out, size, clock = [], 0, _clock(rng, seed)
    while size < TARGET_BYTES:
        t = next(clock)
        lvl, tpl = templates[_zipf(rng, len(templates), 0.9)]
        msg = tpl.format(
            m=rng.choice(["GET", "POST"]),
            p=rng.choice(PATHS).format(id=rng.randint(1, 9999), h="a1b2", q="x"),
            s=rng.choices([200, 404, 500], [90, 8, 2])[0],
            d=int(rng.lognormvariate(3, 1)),
            o=rng.randint(10**6, 10**7),
            u=rng.randint(1, 30_000),
            v=rng.lognormvariate(4.5, 1),
            n=rng.randint(1, 5),
            hm=rng.choice(["hit", "hit", "miss"]),
            ttl=rng.choice([30, 60, 300, 3600]),
            tx=f"{rng.getrandbits(64):016x}",
            r=rng.randint(1, 3),
        )
        line = f"{t:%Y-%m-%d %H:%M:%S},{t.microsecond // 1000:03d} {lvl:<7} [{rng.choice(MODULES)}] {msg}\n"
        if lvl == "ERROR" and rng.random() < 0.5:
            line += (
                "Traceback (most recent call last):\n"
                '  File "/srv/app/db/pool.py", line 88, in acquire\n'
                "    conn = self._connect()\n"
                "ConnectionResetError: [Errno 104] Connection reset by peer\n"
            )
        out.append(line)
        size += len(line)
    return "".join(out)


def jsonl_events(seed: int) -> str:
    rng = random.Random(seed)
    events = [
        "page_view",
        "add_to_cart",
        "remove_from_cart",
        "checkout_started",
        "purchase",
        "search",
        "login",
    ]
    out, size, clock = [], 0, _clock(rng, seed)
    sessions = [f"{rng.getrandbits(128):032x}" for _ in range(300)]
    while size < TARGET_BYTES:
        t = next(clock)
        ev = events[_zipf(rng, len(events), 1.0)]
        rec = {
            "ts": t.isoformat(timespec="milliseconds") + "Z",
            "event": ev,
            "session_id": sessions[_zipf(rng, len(sessions), 0.8)],
            "user_id": rng.randint(1, 30_000) if rng.random() < 0.7 else None,
            "device": {
                "type": rng.choice(["mobile", "desktop", "tablet"]),
                "os": rng.choice(["android", "ios", "windows", "macos", "linux"]),
            },
            "geo": {"country": "BR", "state": rng.choice(["SP", "RJ", "MG", "RS", "PR", "BA", "PE", "SC"])},
        }
        if ev in ("add_to_cart", "remove_from_cart", "purchase"):
            rec["product"] = {
                "sku": f"SKU-{rng.randint(1000, 9999)}",
                "price": round(rng.lognormvariate(4, 1), 2),
                "qty": rng.randint(1, 3),
            }
        if ev == "search":
            rec["query"] = " ".join(rng.sample(WORDS, rng.randint(1, 2)))
        line = json.dumps(rec, separators=(",", ":")) + "\n"
        out.append(line)
        size += len(line)
    return "".join(out)


def syslog(seed: int) -> str:
    rng = random.Random(seed)
    hosts = [f"node-{i:02d}" for i in range(12)]
    procs = [
        ("sshd", "Accepted publickey for deploy from {ip} port {port} ssh2"),
        ("sshd", "Failed password for invalid user {user} from {ip} port {port} ssh2"),
        ("kernel", "[{k:.6f}] TCP: request_sock_TCP: Possible SYN flooding on port {port}. Sending cookies."),
        ("CRON", "(root) CMD (/usr/local/bin/backup.sh --incremental)"),
        ("systemd", "Started Session {n} of user deploy."),
        ("dockerd", 'level=info msg="Container {cid} health status changed to healthy"'),
    ]
    out, size, clock = [], 0, _clock(rng, seed)
    while size < TARGET_BYTES:
        t = next(clock)
        name, tpl = procs[_zipf(rng, len(procs), 0.7)]
        msg = tpl.format(
            ip=f"10.0.{rng.randint(0, 9)}.{rng.randint(1, 254)}",
            port=rng.randint(1024, 65535),
            user=rng.choice(["admin", "test", "oracle", "ubuntu", "pi"]),
            k=rng.uniform(0, 9e5),
            n=rng.randint(1, 99999),
            cid=f"{rng.getrandbits(48):012x}",
        )
        line = f"{t:%b %d %H:%M:%S} {rng.choice(hosts)} {name}[{rng.randint(100, 65000)}]: {msg}\n"
        out.append(line)
        size += len(line)
    return "".join(out)


def prepare(data_dir: Path) -> None:
    files = {
        "dev": {"access.log": access_log(1), "app.log": app_log(2), "events.jsonl": jsonl_events(3)},
        "holdout": {
            "access.log": access_log(101),
            "app.log": app_log(102),
            "events.jsonl": jsonl_events(103),
            "syslog.log": syslog(104),
        },
    }
    for split, items in files.items():
        d = Path(data_dir) / split
        d.mkdir(parents=True, exist_ok=True)
        for name, text in items.items():
            (d / name).write_bytes(text.encode("utf-8"))
