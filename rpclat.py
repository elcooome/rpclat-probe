"""Command line interface for the JSON-RPC latency probe."""

import argparse
import json
import sys
from pathlib import Path

from probe import (
    DEFAULT_METHOD,
    DEFAULT_TIMEOUT,
    ProbeError,
    connect,
    parse_endpoints,
    probe_endpoint,
    save_report,
    summary,
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="rpclat",
        description="Measure JSON-RPC latency and block freshness across endpoints.",
    )
    parser.add_argument("endpoints", type=Path, help="file with 'label url' lines")
    parser.add_argument("--samples", type=int, default=5, help="requests per endpoint")
    parser.add_argument("--method", default=DEFAULT_METHOD, help="JSON-RPC method")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds")
    parser.add_argument("--db", type=Path, help="write samples to this SQLite file")
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    return parser


def format_row(report):
    median = report.median_ms()
    if median is None:
        return f"{report.endpoint.label:<20} unreachable ({len(report.failures)} failed)"
    block = report.best_block()
    block_text = str(block) if block is not None else "-"
    return (
        f"{report.endpoint.label:<20} median {median:7.1f} ms  "
        f"spread {report.spread_ms():6.1f} ms  block {block_text}"
    )


def to_json(reports):
    payload = []
    for report in reports:
        payload.append(
            {
                "label": report.endpoint.label,
                "url": report.endpoint.url,
                "samples": len(report.samples),
                "failures": len(report.failures),
                "min_ms": report.min_ms(),
                "median_ms": report.median_ms(),
                "max_ms": report.max_ms(),
                "best_block": report.best_block(),
            }
        )
    return json.dumps(payload, indent=2)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        print("error: --samples must be at least 1", file=sys.stderr)
        return 2
    if args.timeout <= 0:
        print("error: --timeout must be positive", file=sys.stderr)
        return 2
    try:
        text = args.endpoints.read_text(encoding="utf-8")
        endpoints = parse_endpoints(text)
    except (OSError, ProbeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    reports = [
        probe_endpoint(endpoint, args.samples, args.method, args.timeout)
        for endpoint in endpoints
    ]
    if args.json:
        print(to_json(reports))
    else:
        for report in reports:
            print(format_row(report))
    if args.db:
        db = connect(args.db)
        try:
            for report in reports:
                save_report(db, report)
            for label, count, average, block in summary(db):
                print(f"{label:<20} stored {count} samples, avg {average:.1f} ms, top block {block}")
        finally:
            db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
