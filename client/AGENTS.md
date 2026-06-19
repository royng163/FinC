# Frontend (Flutter)

Repo-wide rules live in the root `AGENTS.md`; this file covers `client/` only.

## Layout

- `lib/`: Riverpod state, `go_router` navigation, `dio` HTTP, and `gen_l10n` localizations.
- Drift local store and the append-only outbox for offline creates.
- Generated Dart API client from OpenAPI; never hand-edit generated code.

## Working here

Run `flutter analyze`, `flutter test`, and `dart run build_runner build` from `client/`. Money values
arrive as JSON strings and are parsed with a decimal package; never convert them to floating point.
The UI renders API results and never computes balances. Offline creates use client-generated UUIDs and
are idempotent on replay.
