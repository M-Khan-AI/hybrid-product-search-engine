# Hybrid Product Search Engine

Product search API (FastAPI) with a static front-end. This README covers the
benchmark, rate limiting and security checklist added on the
`benchmark-and-rate-limit` branch.

## Project files

| File | Purpose |
|---|---|
| `search_demo.py` | FastAPI app exposing `GET /search` and `GET /health` |
| `rate_limit.py` | `RateLimitMiddleware`, an in-memory sliding-window limiter |
| `run_benchmark.py` | Benchmark: latency and precision@5 over 30 queries |
| `queries.json` | The 30 benchmark queries with their relevance labels |
| `test_rate_limit.py` | Tests for the rate limiter |
| `security_checklist.md` | Checklist for input validation, rate limiting and logging |
| `pytest.ini` | Pytest configuration |

## Setup

```powershell
pip install -r requirements.txt
pip install pytest httpx
```

## Run the API

```powershell
python -m uvicorn search_demo:app --reload
```

The API is then available at `http://127.0.0.1:8000`.

## Rate limiting

`RateLimitMiddleware` limits requests to `/search` per client IP using a
sliding window. Other routes, and CORS preflight (`OPTIONS`) requests, are not
counted.

Register it once, before `CORSMiddleware`, so the CORS layer wraps it and
browsers can read a `429` response instead of reporting a CORS error:

```python
from fastapi.middleware.cors import CORSMiddleware
from rate_limit import RateLimitMiddleware

app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://<your-username>.github.io"],
    allow_methods=["GET"],
    allow_headers=["*"],
)
```

### Configuration

| Setting | Default | Meaning |
|---|---|---|
| `RATE_LIMIT_MAX` | `60` | Requests allowed per window |
| `RATE_LIMIT_WINDOW` | `60` | Window length in seconds |

Both can be set as environment variables, or passed as `max_requests` and
`window_seconds` when adding the middleware.

### Behaviour

- Allowed requests get `X-RateLimit-Limit` and `X-RateLimit-Remaining` headers.
- Requests over the limit get HTTP `429` with a `Retry-After` header.
- Counters are kept in memory for a single process. With several workers or
  instances, each keeps its own counts, so use Redis or `slowapi` instead.
- `X-Forwarded-For` is ignored unless the middleware is created with
  `trust_proxy=True`. Enable that only behind a proxy you control.

## Tests

```powershell
python -m pytest
```

To run only the rate-limit tests:

```powershell
python -m pytest test_rate_limit.py -v
```

## Benchmark

`run_benchmark.py` sends the 30 queries in `queries.json` to the API, records
latency for each, and computes precision@5.

1. Start the API (see above).
2. In a second terminal, run:

```powershell
python run_benchmark.py --base-url http://127.0.0.1:8000
```

It prints a per-query table, then a summary, and saves `results.json`.

### Options

| Option | Default | Meaning |
|---|---|---|
| `--base-url` | `http://127.0.0.1:8000` | API address |
| `--endpoint` | `/search` | Search route |
| `--param` | `q` | Query-string parameter name |
| `--k` | `5` | Number of top results scored |
| `--queries` | `queries.json` | Query file |
| `--out` | `results.json` | Output file |
| `--delay` | `0` | Seconds to wait between requests |
| `--warmup` | `1` | Untimed warm-up requests |

If the benchmark hits the rate limit it waits for `Retry-After` and retries.
That wait is not counted in latency. To avoid this, raise `RATE_LIMIT_MAX` for
the run or use `--delay 1`.

### Metrics

- **Latency:** mean, p50, p95 and max, in milliseconds.
- **Precision@5:** relevant results in the top 5, divided by 5. A query that
  returns fewer than 5 results is penalised. The reported figure is the mean
  across all queries.

### Relevance labels

Each entry in `queries.json` has:

- `relevant_ids`: product IDs known to be relevant (hand-labelled).
- `relevant_keywords`: keywords matched against the product name.

A result counts as relevant if its ID is in `relevant_ids` or its name contains
any keyword. For a stricter evaluation, fill in `relevant_ids` from the real
catalog and empty `relevant_keywords`.

### Expected response shape

The benchmark expects `/search` to return:

```json
{"results": [{"id": 1, "name": "Product name"}]}
```

If your API uses different field names, edit `RESULTS_KEY`, `ID_KEYS` and
`NAME_KEYS` at the top of `run_benchmark.py`.

## Security

See `security_checklist.md` for the checklist covering input validation, rate
limiting and logging.

## Branch workflow

Work for this feature lives on `benchmark-and-rate-limit`:

```powershell
git add .
git commit -m "Add benchmark, rate-limit middleware, security checklist"
```