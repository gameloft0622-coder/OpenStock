# Security audit — December 2026

Scope: this repository (source review, white-box). Method: the Claude-BugHunter skill checklists that fit the stack:
`hunt-nextjs`, `hunt-nodejs`, `hunt-nosqli`, `hunt-idor`, `hunt-auth-bypass`, `hunt-ato`, `hunt-open-redirect`,
`hunt-ssrf`, `hunt-api-misconfig`, `hunt-brute-force`, plus `npm audit`. No live target was tested.

The plugin is enabled for this project in `.claude/settings.json`. Claude Code asks to trust the marketplace on first
use. Run `/hunt` or `/surface` only against deployments you own.

## Fixed

| # | Severity | Finding | Fix |
|---|---|---|---|
| 1 | Medium | `changePassword` server action had no rate limit. Better Auth's limiter skips `auth.api` calls, so a stolen session cookie allowed unlimited guesses at the current password. A correct guess lets the attacker change the password and revoke every other session (account takeover with persistence). | Per-user limit, 5 per 15 min, checked against the authoritative session (`lib/actions/profile.actions.ts`). Test: `__tests__/profile-actions.test.ts`. |
| 2 | Low | `deleteAlert(alertId)` passed the id straight into the Mongo filter. Server actions accept objects, so `{ $ne: null }` matched an arbitrary alert. The filter is still owner-scoped, so the impact is limited to the caller's own data. | Reject anything that isn't a 24-hex ObjectId string (`lib/actions/alert.actions.ts`). Test added. |
| 3 | Low | `removeFromWatchlist` / `isStockInWatchlist` called `.toUpperCase()` on unvalidated input (500 on non-strings, no pattern check). | Same `SYMBOL_PATTERN` as `addToWatchlist`. |
| 4 | Low | `resetPasswordWithToken` was unthrottled. Tokens are long and random, so guessing is impractical, but this was the only auth action without a limit. | Per-client limit, 20 per 15 min. |
| 5 | Critical (dep) | `mongodb` 6.20.0: SRV validation redirect and cross-reply exposure on timeout (GHSA in `npm audit`). Mongoose 8 pins `~6.20.0`. | `mongodb ^6.22.0` plus an `overrides` entry so mongoose and better-auth use it as well. |
| 6 | Moderate (dep) | `next` 15.5.28: SVG rejection bypass in the image optimizer, and HttpOnly cookie exposure on Edge routes. | `next 15.5.29`. |
| 7 | Moderate (dep) | `nodemailer` ≤10.1.3: addressparser issues that can turn display text into recipients. | `nodemailer ^10.6.5`. |

## Checked, no issue

- **Middleware bypass (CVE-2025-29927):** `next` is past the fixed version. Middleware only checks that the cookie exists; layouts and actions re-check the session.
- **Server actions as public endpoints:** every mutating action derives `userId` from `requireUserId()` (DB-checked), never from the client. Named-list ids are validated as ObjectIds.
- **IDOR:** all watchlist, list and alert queries are filtered by the session `userId`.
- **Open redirect:** `/go/[slug]` resolves against the in-code sponsor list only. The reset `redirectTo` comes from `BETTER_AUTH_URL`.
- **SSRF:** all outbound URLs are fixed hosts with `encodeURIComponent`'d symbols. `next.config.ts` has no `remotePatterns`.
- **Account linking:** disabled, so an unverified sign-up cannot capture a later social login.
- **XSS:** the only `dangerouslySetInnerHTML` sinks are JSON-LD (escaped `<`) and a static lang script.
- **Rate limits:** sign-in, sign-up and reset email have per-IP and per-account limits. `x-forwarded-for` trust is documented and paired with per-account limits.
- **Docker:** MongoDB isn't published. The default password `example` is overridable via `MONGO_ROOT_PASSWORD`.

## Open (not changed here)

- **Read-only data actions are `'use server'`.** `getQuote`, `getWatchlistData`, `getNews` and others live in `'use server'` modules. Next 15 strips unused action IDs from the client bundle, and only `searchStocks` (session-gated) is imported client-side, so these aren't reachable today. If a client component ever imports one, it becomes an unauthenticated endpoint that burns the shared Finnhub quota. Hardening option: move the read helpers into a non-`'use server'` module.
- **Remaining `npm audit` items are dev/build-only** (vitest, wrangler/miniflare, postcss via the build, glob/minimatch). The `zod` advisory comes via `inngest` and needs an inngest major upgrade. Schedule it separately.
