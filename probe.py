"""Latency and block-freshness probes for JSON-RPC endpoints.

Transport (urllib), measurement (time.perf_counter) and persistence (sqlite3)
live together here so the CLI module stays small and easy to read.
"""

import json
import sqlite3
import statistics
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

DEFAULT_METHOD = "eth_blockNumber"
DEFAULT_TIMEOUT = 5.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    block INTEGER,
    error TEXT,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class ProbeError(RuntimeError):
    """Raised for malformed endpoint files or unusable arguments."""


@dataclass(frozen=True)
class Endpoint:
    label: str
    url: str


@dataclass(frozen=True)
class Sample:
    latency_ms: float
    block: int | None = None
    error: str | None = None

    @property
    def ok(self):
        return self.error is None


@dataclass
class Report:
    endpoint: Endpoint
    samples: list = field(default_factory=list)

    def add(self, sample):
        self.samples.append(sample)

    @property
    def successes(self):
        return [s for s in self.samples if s.ok]

    @property
    def failures(self):
        return [s for s in self.samples if not s.ok]

    def latencies(self):
        return [s.latency_ms for s in self.successes]

    def min_ms(self):
        values = self.latencies()
        return min(values) if values else None

    def max_ms(self):
        values = self.latencies()
        return max(values) if values else None

    def median_ms(self):
        values = self.latencies()
        return statistics.median(values) if values else None

    def spread_ms(self):
        low, high = self.min_ms(), self.max_ms()
        if low is None or high is None:
            return None
        return high - low

    def best_block(self):
        blocks = [s.block for s in self.successes if s.block is not None]
        return max(blocks) if blocks else None


def parse_endpoints(text):
    endpoints = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 1:
            label, url = f"endpoint-{number}", parts[0]
        elif len(parts) == 2:
            label, url = parts
        else:
            raise ProbeError(f"line {number}: expected 'label url' or a bare url")
        if not url.startswith(("http://", "https://")):
            raise ProbeError(f"line {number}: url must use http or https")
        endpoints.append(Endpoint(label, url))
    if not endpoints:
        raise ProbeError("endpoint file contains no entries")
    return endpoints


def build_payload(method=DEFAULT_METHOD, request_id=1):
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": []}


def _post(url, payload, timeout):
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def probe_once(endpoint, method=DEFAULT_METHOD, timeout=DEFAULT_TIMEOUT):
    started = time.perf_counter()
    try:
        payload = _post(endpoint.url, build_payload(method), timeout)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return Sample((time.perf_counter() - started) * 1000.0, None, str(exc))
    elapsed = (time.perf_counter() - started) * 1000.0
    if not isinstance(payload, dict):
        return Sample(elapsed, None, "response is not a JSON object")
    if payload.get("error"):
        return Sample(elapsed, None, str(payload["error"]))
    result = payload.get("result")
    block = None
    if isinstance(result, str) and result.startswith("0x"):
        try:
            block = int(result, 16)
        except ValueError:
            block = None
    return Sample(elapsed, block)


def probe_endpoint(endpoint, samples=5, method=DEFAULT_METHOD, timeout=DEFAULT_TIMEOUT):
    report = Report(endpoint)
    for _ in range(samples):
        report.add(probe_once(endpoint, method, timeout))
    return report


def connect(path):
    db = sqlite3.connect(str(path))
    db.executescript(SCHEMA)
    return db


def save_report(db, report):
    rows = [
        (report.endpoint.label, s.latency_ms, s.block, s.error)
        for s in report.samples
    ]
    db.executemany(
        "INSERT INTO samples (endpoint, latency_ms, block, error) VALUES (?, ?, ?, ?)",
        rows,
    )
    db.commit()
    return len(rows)


def summary(db):
    cursor = db.execute(
        "SELECT endpoint, COUNT(*), AVG(latency_ms), MAX(block) FROM samples "
        "GROUP BY endpoint ORDER BY endpoint"
    )
    return cursor.fetchall()
