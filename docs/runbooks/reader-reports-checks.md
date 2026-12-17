# Reader reports: checks after deploy

Run these once after the reader-reports release (BR-74/75, ADR-0006) is live, and again after any change to the report Hyperdrive config, the rate limiter, or Cloudflare logging. Quinn runs them.

**Why they weren't run before merge:**
- Each needs the deployed Worker on the production domains: real Hyperdrive, the real rate limiter, and a Turnstile widget that only works on those hostnames.
- Locally, `wrangler dev` simulates Hyperdrive and rate limiting, and the tests use Cloudflare's always-pass Turnstile keys.
- The account-level log settings are visible only in the Cloudflare dashboard.
- Claude doesn't act on production.

Every check needs at least one item page that loads. Pick any item URL, for example `https://openboardroom.org/company/AAPL/2026-02-24/2`.

## 1. A report reaches the review queue (Hyperdrive as `web_report`, and Turnstile)

**What it checks:** the insert works through the second Hyperdrive config, whose role can only insert. It also checks that the production Turnstile widget renders and passes on the real domain.

1. In a browser, open the item page and scroll to the bottom. Click **Report a problem**.
2. Expect the anti-spam box to render with no error. If it shows "Invalid domain", add the hostname in Cloudflare dashboard → Turnstile → the widget → Hostnames.
3. Choose a part. Write at least 10 characters (e.g. "Post-deploy check, please ignore"), solve the box, and send.
4. **Pass:** the page reloads with `?reported=1` and shows the confirmation.
5. Confirm and clean up:
   ```
   uv run obr review queue                   # the filing is listed first, with 1 report
   uv run obr review resolve-reports ITEM_ID --status spam --note "post-deploy check"
   ```
   Run these from the backend repo with your usual production `DATABASE_URL`.

**If it fails:**

| Message on the form | Likely cause | Look at |
|---|---|---|
| "The report couldn't be saved" (503) | The insert failed: Hyperdrive config, role password, or grants | Cloudflare dashboard → Workers → `openboardroom-frontend` → Logs, for `database unavailable: PostgresError <SQLSTATE>` |
| "The anti-spam check didn't pass" | The site key and secret don't pair, or the hostname isn't on the widget | Turnstile widget settings; `wrangler secret list` in `frontend` shows the secret exists |
| "This item isn't available" (404) | The page's item isn't published | Use another item |

## 2. The rate limit stops a sixth report within a minute

**What it checks:** the Workers rate limiter (5 per 60 seconds per client address) is active in production. The limiter runs before Turnstile, so a fake token still counts toward the limit, and nothing is stored, because Turnstile then refuses it.

From one machine, send eight reports with a fake token within a few seconds:

```
for i in $(seq 1 8); do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST \
    -H "Origin: https://openboardroom.org" \
    --form-string part=summary \
    --form-string "body=Rate-limit check, please ignore." \
    --form-string cf-turnstile-response=not-a-real-token \
    https://openboardroom.org/company/AAPL/2026-02-24/2
done
```

**Pass:** the first five return `400` (Turnstile refusal), then `429`.

**Notes:**
- Cloudflare counts per data-center location, and its counts are approximate and eventually consistent **(verify)**. One or two extra `400`s before the first `429` are normal. Eight `400`s mean the limiter isn't bound or isn't enforcing.
- A `503` means the page's database read failed (see check 1).
- A `403` means the `Origin` header doesn't match the URL's host.

Wait a minute before using the form yourself from the same address.

## 3. No log keeps a reporter's IP next to the report

**What it checks:** the spec forbids logs around a report that would let a reader's address be matched to `reader_reports.received_at`. The Worker no longer writes invocation logs, which recorded request headers including `cf-connecting-ip`. Cloudflare may still keep addresses at the account or zone level.

In the Cloudflare dashboard:
1. **Workers → `openboardroom-frontend` → Settings → Observability:** logs are on and invocation logs are off. In **Logs**, open a recent POST and confirm it shows only console lines, with no request headers or client IP.
2. **Analytics & Logs → Logpush** (account and each of the four zones): list the jobs. A job with the `http_requests` dataset includes `ClientIP` for every request, report POSTs included, and `workers_trace_events` includes request details. If one exists, remove `ClientIP`, or filter out POSTs to `/company/*`, or delete the job.
3. **Security → Events** (each zone): this lists challenged or blocked requests with their client IP **(verify retention for the plan)**. It records only requests a security rule acted on. Note whether any rule matches POSTs to `/company/*`; ordinary report POSTs shouldn't appear.
4. **Logs → Instant Logs** streams only while open, and keeps nothing.

**Pass:** no Logpush job ships `ClientIP` for report POSTs, and the Worker's logs show no headers. Record the date and what you found below.

## Log

| Date | Check | Result | Notes |
|---|---|---|---|
| | | | |
