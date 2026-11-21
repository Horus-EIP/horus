# Licensing Implementation and Local Development

This guide describes the current MAS licensing implementation, local test
licence workflow, persistent state, and CI validation. For the signed payload
contract, see [the licence file format](./license-key-format.md). For state
transitions and feature access, see [the licensing rules](./licensing-rules.md).

## Implementation map

| Concern | Implementation |
|---|---|
| JWS parsing, Ed25519 signature verification, claim validation, and state evaluation | `src/services/mas/licensing/verification.py` |
| Trusted public-key construction | `src/services/mas/licensing/config.py`, called by the shared environment settings in `src/services/mas/core/config.py` |
| Persistent installation `site_id` | `src/services/mas/licensing/site.py` and `src/services/mas/licensing/models/global_config.py` |
| Clock high-water mark and one-time recovery nonces | `src/services/mas/licensing/clock.py` and `src/services/mas/licensing/models/clock_state.py` |
| License status, upload, and live status endpoints | `src/services/mas/licensing/routes.py` |
| Core feature access, active-user cap, and reactivation enforcement | `src/services/mas/licensing/access.py` |
| User active status and migration | `src/services/mas/db/models/users.py`, `src/services/mas/db/alembic/versions/a13c9e4b6d02_add_user_active_status.py` |
| Startup license initialization | `src/services/mas/licensing/lifecycle.py`, invoked by `src/services/mas/core/app.py` |
| Built-in development licence (default mode) | `src/services/mas/licensing/development.py` |
| Local-only test licence generator | `scripts/generate_test_license.py` |
| Offline production issuer | `scripts/issue_license.py`; operator procedure: [Production licence issuer operations](./licensing-issuer-operations.md) |

The SQLAlchemy models live with the licensing domain and are re-exported by
`db.models` so Alembic includes them in the shared metadata. Schema revisions
remain in `src/services/mas/db/alembic/versions`, where the migration runner
expects to find them. License-related environment variables remain declared
in the shared MAS settings class; parsing the trusted public key is isolated in
the licensing package.

## Runtime configuration

### The one switch: `HORUS_LICENSE_MODE`

| Value | Behaviour |
|---|---|
| `development` (**default** when the variable is unset or empty) | MAS loads the built-in **Development licence** and reads no licence file. `/license/status` reports state `valid`, name `Development licence`, tier `dev`, licence type `development`, no user cap, valid until `9999-12-31`, and `mode: "development"`. Chat, tasks, agents, registration and user reactivation are never gated. Admin → License shows a "Development / demo mode, not for production" badge and no upload; `POST /license/upload` answers `409`. At startup (and at each hourly re-check) MAS logs a warning that the Development licence is active and that `HORUS_LICENSE_MODE=production` enforces a signed licence. |
| `production` | The real enforcement, unchanged: the signed `.jws` at `HORUS_LICENSE_PATH` is verified against `PRODUCTION_LICENSE_KEYS` and this installation's `site_id`; missing, invalid, not-yet-valid, restricted or clock-rollback states return `403` on the chat, task and agent routes and block registration and reactivation, and the user cap applies. `PRODUCTION_LICENSE_KEYS` is currently empty, so a production install is fully gated until an approved key is added. |
| `test` | Same enforcement as `production`, but `HORUS_LICENSE_PUBKEY_HEX` adds a local test key (used by CI's end-to-end job and by [the local test licence](#generate-and-install-a-local-test-licence)). |

Any other value (for example a typo such as `prodution`) is a configuration
error: MAS fails closed with an `invalid` licence state and never falls back to
the Development licence. The value is case-insensitive and trimmed.

The Development licence exists so the 0.1.x builds (team, testers, jury; mock,
CPU and GPU profiles) never need a licence file. It is **not** for production:
set `HORUS_LICENSE_MODE=production` for any customer deployment.

**Docker Compose note.** The Python default only applies when MAS receives no
value. On `main` at the time of this change, `src/infra/docker-compose.yml`
passes `HORUS_LICENSE_MODE=${HORUS_LICENSE_MODE:-production}` and
`src/infra/.env.example` (copied to `.env` by the installer) sets
`HORUS_LICENSE_MODE=production`, so Compose stacks keep enforcing until those
two defaults change to `development`. An existing installation keeps the value
already written in its `.env`.

MAS reads these values from its environment:

| Variable | Purpose |
|---|---|
| `HORUS_LICENSE_PATH` | Filesystem path to the compact JWS license. Compose mounts the configured license directory into the MAS container. |
| `HORUS_LICENSE_MODE` | `development` (default), `production` or `test`; see the table above. Never use `development` or `test` for a production deployment. |
| `HORUS_LICENSE_KID` | Test key identifier; it must exactly match the JWS protected-header `kid`. |
| `HORUS_LICENSE_PUBKEY_HEX` | Test-only raw Ed25519 public key as exactly 64 hexadecimal characters (32 decoded bytes). Used in `test` mode; rejected in production. |

The signing private key is not a MAS setting. Never commit it, put it in
`.env`, a container, or the customer installation. Production trusts only
public-key PEM files explicitly approved and added to `PRODUCTION_LICENSE_KEYS`.
The production trust set is currently empty: the previously generated
`horus-prod-v1` key was only a candidate, was not created by the approved
offline ceremony, and has been revoked. Do not issue production licences until
a new key passes the [issuer operations procedure](./licensing-issuer-operations.md).
Malformed or incorrectly sized test keys are configuration errors.

The Compose example uses `/run/horus/license/licence.jws` as the container path.
When changing the path or mount, make sure the setting and mounted file location
refer to the same file.

## Installation identity and API workflow

The installation `site_id` identifies one Horus database installation. It is
independent of the licence file: no certificate or `.jws` needs to exist for
MAS to create or return the ID. The first successful license-status request
creates a UUID and persists it in the `global_config` singleton row. Later
requests return that same value. Concurrent first requests are handled by the
database uniqueness constraint and the helper's insert-race recovery.

The ID is database state, not container-local state. Preserve the database
across container replacement, upgrades, and restores to preserve the ID. If
the database is deliberately reinitialized or the installation configuration
row is deleted, a new ID is generated; a licence tied to the previous ID will
not match and must be reissued for the new installation identity. Do not copy
an ID from another deployment.

`GET /license/status` requires an authenticated account with
system-configuration permission and initialized license state in the MAS
application. It returns:

| Field | Meaning |
|---|---|
| `site_id` | Persistent installation UUID, available whether or not a licence is installed. |
| `state` | Current evaluated license state, such as `missing`, `valid`, or `restricted`. |
| `reason` | Optional verifier/configuration explanation for the current state. |
| `license` | `null` when verified claims are unavailable; otherwise a summary of signed claims. |
| `active_user_count` | Number of accounts with `is_active = true`. |
| `is_capped` | Whether a valid, warning, or grace license has reached its active-user cap. |
| `mode` | The configured `HORUS_LICENSE_MODE` (`development`, `production` or `test`); `development` whenever the built-in Development licence is loaded, `null` if the setting is invalid. `GET /license/live-status` reports it too. |

When present, `license` includes the license ID and type, customer ID and
name, authorized site IDs, tier, user cap, issue and validity dates, grace
period, and features. The response also reports active-user count and whether
the cap is currently reached. It does not include recovery nonces, signature bytes,
private key material, or the raw JWS. The Admin → License page displays the
site ID and state even when `license` is `null`; it renders the claims summary
only when verified claims are available. This page is an administrative view,
not a substitute for the verifier or feature-access checks.

A newly issued license must include the exact installation UUID in its signed
`site_ids` claim. The site ID shown on the License page is the value to provide
to the authorized issuer; do not generate one manually or copy one from a
different environment.

`POST /license/upload` accepts a multipart file upload from an account
with system-configuration permission. MAS limits the file to 16 KiB, verifies
the signature and claims against the configured public key and installation
ID, evaluates the state, and persists the clock state with the installed file.
Invalid signatures and claims are rejected; an invalid new file does not become
the installed licence.

The user cap applies to active accounts only. All existing accounts are
migrated as active. Administrators can suspend or reactivate users with
`PATCH /users/{user_id}/active` and `{"is_active": false|true}`. Suspended
accounts cannot log in, and existing access tokens are rejected. Reactivation
requires an active licence and an available licensed seat; registration uses
the same active-account count. The built-in admin, agent, and the administrator
making the request cannot be suspended.

The status endpoint is the source of truth for the installation ID and loaded
licence state. If the endpoint returns `503`, the application license state
has not been initialized; this is different from a missing license, where the
endpoint can return the persisted site ID and a `missing` state.

The license API is documented in Swagger/OpenAPI under the **License** tag:

| Operation | Purpose | Documented error responses |
|---|---|---|
| `GET /license/status` | Site ID, evaluated state/reason, and optional verified claims | `401` unauthenticated, `403` insufficient permission, `503` license state not initialized |
| `POST /license/upload` | Multipart upload of the signed JWS (form field `file`, max 16 KiB) | `400` invalid license or failed recovery check, `401` unauthenticated, `403` insufficient permission, `409` development mode (licence files are not used), `413` file too large, `422` invalid/missing multipart file, `500` invalid key configuration or install failure, `503` no trusted key configured |
| `GET /license/live-status` | Lightweight state, warning threshold, tier, and feature values for UI warnings | Returns `200`; if in-memory state is not initialized it reports `missing` |

Swagger includes example status payloads both with and without verified claims,
an upload success payload, state/tier/date/feature values, and example error
`detail` bodies. These examples are illustrative and do not contain a usable
license signature. Error responses use FastAPI's standard JSON shape:
`{"detail": "..."}`; request validation (`422`) uses a list of field errors.

## Generate and install a local test licence

The generator creates a fresh Ed25519 key pair for each invocation. It writes
the compact signed JWS and prints the matching public-key configuration. The
private key is neither printed nor saved; after the process exits, that signer
cannot issue another licence. The default key ID is `horus-test-v1`, deliberately
distinct from the production-looking ID used in deployment examples.

1. Read the `site_id` from the local MAS `GET /license/status` endpoint.
2. Generate a local test file:

   ```bash
   python scripts/generate_test_license.py \
     018f0f6a-7b2c-7d5a-9b8c-0123456789ad \
     --out src/infra/license/test-license.jws
   ```

   Replace the example UUID with the ID returned by that local installation.
3. Set `HORUS_LICENSE_MODE=test` and the printed `HORUS_LICENSE_KID` and `HORUS_LICENSE_PUBKEY_HEX` values
   only in the local test environment. Ensure `HORUS_LICENSE_PATH` resolves to
   the generated file inside MAS.
4. Upload the file through the admin license page or
   `POST /license/upload`, then confirm the reported state is `valid` or
   `warning`.

The generated licence is valid for one site, uses the Starter cap, and is
intended only for local development. Running the script again creates a
different key pair; the previous JWS will no longer verify if the configured
public key is replaced. The output JWS is not production-ready, even if it is
uploaded successfully.

To exercise clock-recovery behavior locally, provide a UUID with
`--rollback-nonce`. This only adds a signed claim; it does not itself cause a
clock rollback. A recovery upload must be tested against a simulated or
controlled rollback condition. A successfully accepted nonce is persisted and
cannot be reused.

## Persistent clock and recovery state

`license_clock_state` stores the highest observed UTC time. A current time more
than 48 hours behind that high-water mark yields `clock_rollback`. Normal
verification is pure; callers supply the current time and persisted clock.

`consumed_reset_nonces` stores UUID recovery tokens to reject replay. The table
is created by the Alembic migration
`8e48716efaad_add_consumed_reset_nonces_table_for_license_rollback_recovery`.
The MAS entrypoint runs `alembic upgrade head` before starting the application.

During a recovery upload, MAS validates the signed nonce, records it, resets
the high-water mark, and verifies the licence again before installation. The
upload code attempts to restore the previous licence file if a handled database
or filesystem error occurs. A database transaction and filesystem rename are
not one atomic transaction, so this rollback does not protect against every
process or machine failure between the two operations.

## Access behavior

Chat, agents, and tasks use `require_active_license`. Administrative operations
remain reachable according to their permission checks; the JSON data export
route is deliberately exempt from the license gate but still requires the
export permission. See the feature matrix in
[the licensing rules](./licensing-rules.md).

Account registration and reactivation are allowed only in `valid`, `warning`,
or `grace` states. They are denied when the license is missing, invalid, not
yet valid, restricted, or in clock rollback. A finite cap counts active user
accounts only; suspending an account frees a seat.

The shared `require_active_license` dependency allows only `valid`, `warning`,
and `grace`. Missing application state returns `503`; all other non-active
states return `403`.

## CI validation

The MAS CI job runs the full non-stack test suite with branch coverage:

```bash
pytest -c tests/mas/pytest.ini tests/mas \
  -m "not requires_stack" \
  --ignore=tests/mas/test_integration.py \
  --cov=src/services/mas \
  --cov-branch \
  --cov-fail-under=85 \
  --cov-report=xml:coverage-mas.xml \
  --cov-report=term-missing \
  --cov-report=html:htmlcov-mas \
  --junitxml=junit-mas.xml
```

The repository Ruff CI job runs:

```bash
ruff check src tests scripts installer packaging opensource
```

The CI MAS tests use SQLite and mocked services; they do not apply migrations to
a running PostgreSQL stack. Stack-dependent tests are marked
`requires_stack` and excluded from the MAS CI command above.
