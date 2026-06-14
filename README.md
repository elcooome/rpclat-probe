# rpclat-probe

A small probe for comparing JSON-RPC endpoints on two axes that matter when
choosing a provider: round-trip latency and block height. It grew out of a
manual spreadsheet used to compare public nodes for a read-only dashboard,
where the status page numbers rarely matched what a client actually waited for.

## What it does

- reads a plain endpoint list, one `label url` pair per line
- sends `eth_blockNumber` (or `--method`) `--samples` times per endpoint
- reports min / median / max latency and the highest block observed
- keeps every sample in SQLite when `--db` is passed
- exits 2 on bad input; unreachable endpoints are reported, not fatal

## Endpoint file

```
# comments are ignored
main   http://127.0.0.1:8545
backup http://127.0.0.1:8546
```

A bare URL is accepted too and gets a generated label such as `endpoint-1`.
Only `http` and `https` schemes are allowed.

## Usage

```
python -m rpclat endpoints.txt --samples 5
main   median    42.3 ms  spread   18.7 ms  block 21884331
backup unreachable (5 failed)
```

Add `--db probes.sqlite` to persist the run; `--json` prints the same numbers
as a JSON array for scripting.

## Caveats

- latency is measured once per sample, with no warm-up request
- a single stalled request is capped by `--timeout`, default 5 seconds
- block freshness compares the maximum height, not the chain head timestamp
- SQLite writes append, so prune old database files yourself

## Tests

```
python -m unittest discover -s tests
```
