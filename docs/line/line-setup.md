# LINE setup checklist (manual)

Do these steps once per environment. Console: https://developers.line.biz/console/

## 1. Provider and channels

- [ ] Create (or pick) one **provider**. Both channels below must live under the same provider, otherwise the `userId` from chat and from LIFF will not match.
- [ ] Create a **Messaging API channel** (this also creates the LINE Official Account).
- [ ] Create a **LINE Login channel** under the **same provider**. Set its status to Published when you are ready for non-admin users.

## 2. LIFF app

- [ ] In the LINE Login channel, open the **LIFF** tab and add a LIFF app.
- [ ] Endpoint URL: `$PUBLIC_BASE_URL/liff/pin` (for example `https://your-host.example/liff/pin`).
- [ ] Scope: `openid` (needed for `liff.getIDToken()`).
- [ ] Copy the LIFF ID.

## 3. Fill `.env`

Copy `.env.example` to `.env`, then set:

- [ ] `LINE_CHANNEL_SECRET`: Messaging API channel, Basic settings tab.
- [ ] `LINE_CHANNEL_ACCESS_TOKEN`: Messaging API channel, Messaging API tab (issue a long-lived token).
- [ ] `LIFF_ID`: from step 2.
- [ ] `LINE_LOGIN_CHANNEL_ID`: LINE Login channel, Basic settings tab (Channel ID). The server uses it to verify LIFF ID tokens.
- [ ] `PUBLIC_BASE_URL`: public https URL that LINE can reach (a tunnel in dev, the deployed URL in prod).

## 4. Webhook

- [ ] Messaging API tab: set Webhook URL to `$PUBLIC_BASE_URL/webhook` and enable **Use webhook**.
- [ ] Click **Verify** and confirm it returns success (the server must be running).

## 5. Official Account settings

- [ ] Add the Official Account as a friend (scan the QR code on the Messaging API tab).
- [ ] In the **LINE Official Account Manager** (Response settings), turn **off** Auto-reply messages and Greeting messages. Keep Webhook on.
- [ ] Do not allow the account to join group chats unless you need it; the bot only supports 1:1 chat.

## 6. Verify

- [ ] Start the server and open `GET /health`; the LINE token status should be ok.
- [ ] Send a text message to the OA and confirm it reaches the server.

## Scripts

All scripts read `.env` from the repo root.

- `pnpm line:webhook`: sets the webhook URL to `$PUBLIC_BASE_URL/webhook` through the Messaging API, then runs LINE's webhook test and prints success or failure with the status code and reason. Exits non-zero on failure. Needs `LINE_CHANNEL_ACCESS_TOKEN` and `PUBLIC_BASE_URL`.
- `pnpm simulate <fixture> [options]`: sends a fixture from `apps/server/test/fixtures` (name with or without `.json`, or a file path) to a running local server with a valid `x-line-signature` (uses `LINE_CHANNEL_SECRET`). Options:
  - `--url <url>`: default `http://localhost:${PORT:-3000}/webhook`
  - `--sid <sid>`: replace `sid` in postback fixtures (read it from the confirm card button of your session)
  - `--user <userId>`: replace the source `userId`
  - `--fresh`: new `webhookEventId` and `timestamp`, so the fixture is not skipped as a duplicate
  - Example: `pnpm simulate postback-confirm --sid abc123 --fresh`
- `pnpm loadtest [--users 10] [--debounce-ms 200]`: runs an in-process server with `FakeLineClient` and `EchoTurnHandler` (no real LINE calls). Each simulated user does text, image, location, confirm. Prints p50, p95 and max latency and exits non-zero if a user does not reach `DONE` or a response exceeds `REPLY_DEADLINE_MS`. Refuses to run when `NODE_ENV=production`.
