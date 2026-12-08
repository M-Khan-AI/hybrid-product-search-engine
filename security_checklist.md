# Security Checklist: voltmart-search API

## 1. Input validation
- [ ] `q` is required, a string, trimmed, length 1–200 (`Query(min_length=1, max_length=200)`)
- [ ] `limit`/`top_k` is an integer with a hard cap (e.g. `ge=1, le=20`)
- [ ] Reject or strip control characters and null bytes from `q`
- [ ] Never build SQL/shell/file paths from `q`; use parameterised queries only
- [ ] Return 422/400 with a generic message, with no stack traces or internals
- [ ] Limit request size and URL length at the server/proxy
- [ ] CORS `allow_origins` is the exact GitHub Pages origin, not `*`
- [ ] Front-end renders product names with `textContent`, never `innerHTML`

## 2. Rate limiting
- [ ] Limit applied per client IP on `/search` (default 60 requests / 60 s, set by `RATE_LIMIT_MAX` and `RATE_LIMIT_WINDOW`)
- [ ] Returns `429` with a `Retry-After` header; the front-end shows a friendly banner
- [ ] CORS middleware wraps the limiter, so browsers can read the 429 instead of a CORS error
- [ ] `X-Forwarded-For` trusted only behind a proxy you control (`trust_proxy=True`)
- [ ] In-memory limiter is for one process; use Redis or `slowapi` for multiple workers
- [ ] Expensive operations (embedding/model calls) get a timeout and a concurrency cap

## 3. Logging
- [ ] Log per request: timestamp, request id, client IP, path, status, latency in ms
- [ ] Log every 429 and 4xx/5xx at WARNING/ERROR level
- [ ] Truncate or hash query text in logs; never log secrets, tokens or full headers
- [ ] Strip newlines from logged user input (prevents log injection)
- [ ] Logs go to stdout or a rotated file with restricted permissions and a retention period
- [ ] Alert on spikes of 429s or 5xx