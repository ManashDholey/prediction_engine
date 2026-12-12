# Sales Intelligence Backend

Python/Flask backend for sales analytics, data ingestion, reporting, and ML model training. The application uses MySQL for relational data and durable metadata, Redis/Celery for queued work, and shared Docker volumes for dataset and model artifacts.

## Run the stack (Windows PowerShell)

```powershell
Copy-Item .env.example .env
```

Edit `.env` before starting: set distinct `MYSQL_ROOT_PASSWORD` and `MYSQL_PASSWORD` values, set `DATABASE_URL` to use the same `MYSQL_PASSWORD`, set a random `JWT_SECRET` of at least 32 characters, and provide `ADMIN_EMAIL` plus an `ADMIN_PASSWORD` of at least 12 characters. Do not commit `.env`.

```powershell
docker compose up -d mysql redis
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m scripts.bootstrap_admin
docker compose run --rm api python -m scripts.seed_data
docker compose up -d --build
```

The seed command requires an empty customer table and creates synthetic data (70 sales reps, 2,000 customers, products, and up to 36 months of orders). The API is bound to `127.0.0.1:5000`. Readiness is available at `/api/v1/ready`; it checks MySQL and Redis. To stop the stack, run `docker compose down`. Add `-v` only when intentionally deleting local database and artifact volumes.

## API

The OpenAPI 3.1 document is [docs/openapi.yaml](docs/openapi.yaml). JSON responses use a `data` envelope except for errors and `204` responses. Protected endpoints require a bearer access token obtained from `POST /api/v1/auth/login`; refresh tokens rotate through `POST /api/v1/auth/refresh` and can be revoked with `POST /api/v1/auth/logout`.

Main route groups:

- `/api/v1/users` — admin user management, account disable/enable, and territory-manager assignments. Customer territory/rep reassignment is available at `/api/v1/admin/customers/{id}/assignment`.
- `/api/v1/customers`, `/api/v1/territories`, `/api/v1/dashboard` — scoped business and dashboard data.
- `/api/v1/opportunities` — win-back/expansion recommendations and status updates.
- `/api/v1/reports` — create, retrieve, and download caller-scoped CSV reports.
- `/api/v1/data-sources`, `/api/v1/ingestion` — file and configured external-source ingestion (admin only).
- `/api/v1/datasets` — upload, preview, inspect, and delete caller-owned datasets.
- `/api/v1/models` and `/api/v1/predictions` — train, inspect, activate models, and create/retrieve predictions.

Dataset uploads accept CSV, XLSX, or JSON records, are limited by the 10 MiB request cap, and support at most 100,000 rows and 200 columns. Model training requires chronological date columns and point-in-time-correct features; it is capped at 50,000 rows, 100 features, four CV splits, and ten grid candidates. Caller-supplied estimator parameters are allowlisted and bounded. Training jobs are queued through Celery and their status is stored in MySQL. Keep the shared artifact volumes protected; only application-generated model files should be loaded.

The built-in external adapters use deployment-configured `SOURCE_MYSQL_URL` and `SOURCE_REST_URL`; arbitrary connection URLs are not accepted from API requests. REST ingestion requires HTTPS for the initial URL and all redirects, and retries transient failures. CRM and ERP adapters are synthetic mocks. Ingestion represents refunds as separate rows with `record_type: "return"`, a unique return `external_id`, `original_external_id`, `product_id`, `returned_at`, positive `quantity`, and nonnegative `refund_amount`. Returns are posted to the month they are processed; return quantities and refund totals cannot exceed the referenced sale line.

The [ER diagram](docs/ER.md) documents the relational tables. MySQL procedures are installed by Alembic migrations and invoked by dashboard and analytics routes. Money values use fixed-precision decimal columns.

## Today's Priority List

Upgrade the database with `alembic upgrade head`. Run `python -m scripts.generate_priorities` once daily after sales ingestion, from the project directory with the deployment environment loaded. A Compose deployment can schedule `docker compose run --rm api python -m scripts.generate_priorities` in cron. Both commands default to the current UTC date. Pass `--as-of-date YYYY-MM-DD` to generate a historical list. Keep database and source timestamps in UTC. A rerun retains existing snapshots and outcomes for that date and can add newly eligible customers. Each attempt is recorded in `priority_runs`.

To exercise the sales rep workflow on an empty development database, set `SEED_REP_PASSWORD` to a local password of at least 12 characters before running `python -m scripts.seed_data`. For Compose, pass the local variable with `docker compose run --rm -e SEED_REP_PASSWORD api python -m scripts.seed_data`. Then sign in as `rep0@example.invalid` or another seeded rep. The seed defaults to disabled rep logins and supports `--as-of-date` for repeatable fixtures. It includes regular, lapsed, seasonal, declining, and new customers across multiple product categories.

| Method and path under `/api/v1` | Access and behavior |
| --- | --- |
| `GET /my/priorities` | Sales reps see their assigned customers for the current UTC date. |
| `GET /team/priorities` | Territory managers see customers in their assigned territories. |
| `GET /alerts/reorder-due` | Scoped reorder alerts with usual order gaps, recency, and revenue at risk. |
| `GET /alerts/declining-spend` | Scoped spend alerts with recent and comparison revenue and confidence. |
| `GET /priorities/{id}` | Scoped detail with figures, order history through the snapshot date, suggested products, and status history. |
| `PATCH /priorities/{id}` | Scoped reps and managers record `status`, `reason`, optional `notes`, and `snooze_until` when snoozing. |
| `GET /reports/priority-outcomes` | Role-scoped contact rate, win rate, and influenced revenue. |
| `GET /data-quality/issues` | Admin and analyst counts for duplicate names, invalid lines, missing lines, rejected inputs, future orders, and data freshness. |
| `POST /admin/priorities/generate` | Admin starts a run synchronously, optionally with `{"as_of_date":"YYYY-MM-DD"}`. |

List parameters are `limit` (10 by default, up to 100), `offset` (defaults to zero), and, for the combined priority lists, `type` (`reorder_due`, `declining_spend`, or `cross_sell`). The alert routes also accept `as_of_date=YYYY-MM-DD` and read generated snapshots for that date, defaulting to the current UTC date. Alerts remain available after contact or snooze so reps can review the underlying figures. Holdouts remain hidden from reps and managers. List metadata carries sales freshness warnings even when the list is empty. The snooze date is the first day the customer can reappear. Contacted and recently dismissed customers are suppressed across daily lists. Money and priority scores are decimal strings.

Rule settings are deployment environment variables prefixed with `PRIORITY_`. For example, `PRIORITY_MINIMUM_BASE=100` is the decline comparison floor, `PRIORITY_PEER_REVENUE_BAND=0.20` sets the annual revenue band, and `PRIORITY_STALE_DAYS=7` sets the freshness threshold. See [PriorityConfig](services/priority_config.py) for every setting and default. Amounts use one configured reporting currency. Refunds affect rule revenue on their posting date. The list uses the larger of overlapping retention risk estimates, ranks on the highest weighted retention or cross-sell value, and displays expansion separately. Retention offers use the top two products by net revenue and fall back to a window anchored at the last purchase for lapsed customers.

Contact rate divides contacted entries by surfaced entries. Win rate divides contacted entries currently marked won by contacted entries. Each order within 30 days of a first contact is counted once by assigning it to the earliest qualifying contact across overlapping windows. Influenced revenue is the net value of those orders.

Comparison-group assignment is off by default. Enable `PRIORITY_HOLDOUT_ENABLED=true` only with business approval, because some at-risk customers will be hidden from reps and territory managers. The report compares observed orders and net revenue over a complete 30-day period after each enrolled customer's first recommendation date, starting the following day.

## Sales tools APIs

Apply `alembic upgrade head` to install the sales tools tables. The endpoints below use the same bearer authentication and customer scoping as the priority APIs. See the [OpenAPI specification](docs/openapi.yaml) for request fields.

| Method and path under `/api/v1` | Usage |
| --- | --- |
| `GET /customers/{id}/cross-sell` | Get ranked offers with category adoption, peer counts and median annual category revenue. Every authorized caller uses the same in-territory cohort. |
| `GET /customers/{id}/brief` | Get a profile, 12 calendar-month net revenue totals, recent orders, usual products, open daily alerts, offers and recent activities. A partial month is marked explicitly. Use `offset` to page the activities. |
| `POST /customers/{id}/activities` | Record a `kind` and optional `notes`. Call, email, meeting, contact and contacted activities count toward contact suppression. |
| `GET /data-quality/issues` | Admins and analysts see current counts and review status, including failed imports. Affected priorities carry customer-specific warnings. |
| `PATCH /data-quality/issues/{id}` | Set a category review to `open`, `reviewed` or `resolved`, with an optional note. Reviews are audited and leave detected counts intact. |
| `POST /targets` | Upsert a target by `scope` (`rep` or `territory`), `subject_id`, `month` in YYYY-MM format and decimal `amount`. Managers can write targets for assigned territories. Admins can write both kinds. |
| `GET /forecasts` | Compare targets to seasonal forecasts. Reps see their own targets, managers see assigned territory targets, and admins and analysts can see both kinds. Defaults to the month after the as-of month. |
| `PATCH /customers/{id}/visit-location` | Set latitude, longitude and visit duration for a scoped customer. |
| `POST /visit-plans` | A rep supplies starting latitude and longitude and the working-day limit in minutes. The planner selects high-ranked open priorities, orders feasible stops by nearest estimated distance and lists excluded customers. |
| `GET /visit-plans/{id}` | Read a stored plan subject to current scope. |
| `POST /assistant/ask` | Optional answers to “Revenue this month” and “Customers with sales this month.” Enable with `PRIORITY_ASSISTANT_ENABLED=true`. Other questions return the available options. |

Dated reads accept `as_of_date=YYYY-MM-DD` and default to the current UTC date. Collection endpoints support `limit` and `offset`. Forecasts use the corresponding completed month last year. When that month is unavailable, the fallback averages up to three completed months since the first sale, including months with zero sales. Set `PRIORITY_FORECAST_FALLBACK_MONTHS` to change that window. The gap is forecast minus target. A null forecast means there is no completed sales history.

Chronological backtests use the same forecast horizon and method as the requested month. The selected method is the baseline, so the two MAEs coincide. WAPE is a ratio and is null for zero aggregate absolute actuals. The displayed range uses the nearest-rank absolute error quantile, targeting 90% historical coverage by default (`PRIORITY_FORECAST_RANGE_COVERAGE`). The lower bound is floored at zero. This empirical range has no guaranteed future coverage. Errors and range are null without eligible validation months.

Decline comparisons shift both endpoints back one calendar year, clamping February 29 to February 28 when necessary. Cross-sell uses a trailing 12-calendar-month window. The initial ±20% band widens by 20 percentage points through ±100% within the same territory. If needed, the nearest ten peers are selected by revenue difference and customer ID. Fewer than ten territory peers yields no offer. Configure these defaults with `PRIORITY_PEER_LOOKBACK_MONTHS`, `PRIORITY_PEER_REVENUE_BAND`, `PRIORITY_PEER_BAND_STEP` and `PRIORITY_MINIMUM_PEERS`. Offers include prevalence and lookback dates. Existing generated snapshots remain historical records. New calculations apply on subsequent generation dates.

### Report access and model upgrades

Reassignment can invalidate a previously saved CSV. Retrieval returns HTTP 404 when any snapshot customer falls outside the owner's current scope. Create a fresh report after assignments change.

New advanced models record SHA-256 in database metadata. Activation and prediction verify the exact bytes before use. Back up the registry and artifact directory together and restrict write access separately. Restore into isolated infrastructure and compare predictions before switching traffic. Older models without integrity records must be retrained from trusted inputs. The standalone PredictionService uses a signed manifest. Provide an independent random `MODEL_SIGNING_KEY` of at least 32 characters through the environment for persistence across processes. Without that key the standalone service can verify only artifacts signed in the current process. Key changes require retraining.

The optional assistant uses a fixed registry of month-to-date scalar queries. The API supplies the role and customer filter. Unknown prompts return supported questions. Briefs carry data warnings even when no priority exists. Quality review actions retain the note, actor and timestamp in the audit log.

Visit plans use straight-line estimates, an assumed speed of `PRIORITY_VISIT_SPEED_KMH`, and up to `PRIORITY_VISIT_CANDIDATE_LIMIT` ranked candidates. The work limit covers one-way travel between stops and time on site. Plans make no external map requests.

Seed data includes demo targets and customer visit locations. Add `--with-data-errors` to the seed command to include duplicate names, an invalid future-dated order and a failed import on a disposable development database.

## Development and verification

Install dependencies from `requirements.txt`, configure a reachable MySQL 8 and Redis instance, then run `python -m pytest -q`. Run Ruff with `ruff check .`. `python sample_training.py` exercises synthetic examples for the seven supported estimators without connecting to external systems.

Docker/MySQL/Celery end-to-end behavior, production load, and deployment security still require environment-specific verification. This codebase is a development reference, not a production-readiness guarantee.
