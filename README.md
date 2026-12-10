# Prediction Engine

Backend-only Flask reference implementation of OLS, GLS, GLM, Random Forest Regression and Classification, LASSO and Elastic Net.

## Run (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python sample_training.py
python app.py
```

On Linux/macOS activate with `source .venv/bin/activate`.

Endpoints: GET /health, GET /api/prediction/models, POST /api/prediction/train (model_type, data, features, target, optional parameters), POST /api/prediction/predict (model_id, data). Data is an array of row objects. The sample script trains and predicts with all seven models using synthetic sales data. GLM defaults to Gaussian; other supported families are binomial (0/1), poisson and gamma. GLS defaults to identity covariance (equivalent to OLS); supply an appropriate training-row-aligned sigma for meaningful GLS.

This is a local demonstration, not production-ready. No MySQL, JWT, RBAC or Docker integration is included. Only load trusted joblib artifacts. Use chronological validation for real sales forecasting; the example uses random splitting. Hyperparameters are illustrative.

## Dataset management

Upload CSV, XLSX or JSON (array of records) with multipart field `file`:

```bash
curl -F "file=@sample_sales.csv" http://127.0.0.1:5000/api/datasets/upload
```

Copy the returned `dataset_id`. Endpoints:

- GET `/api/datasets`
- GET `/api/datasets/<id>/preview?offset=0&limit=20`
- GET `/api/datasets/<id>/columns`
- GET `/api/datasets/<id>/statistics`
- DELETE `/api/datasets/<id>` (204; saved models are retained)
- POST `/api/prediction/train` with JSON:

```json
{"dataset_id":"REPLACE_WITH_ID","model_type":"ols","features":["purchase_frequency","average_order_value"],"target":"annual_revenue"}
```

Original inline `data` training is still supported; supply exactly one of `data` or `dataset_id`. Prediction uses the original model_id and data fields. Dataset files are stored locally as pandas table JSON. Upload limit is 10 MB, 100000 rows and 200 columns. Excel uses the first sheet. Statistics include missing values, duplicates and numeric correlations. This is a local development sample without authentication, tenant isolation or production upload hardening. Do not expose publicly. GLS defaults to identity covariance unless supplied. Use trusted model artifacts only.

## V3 development increment (not production ready)
Adds 24 SQLAlchemy Core table definitions, seven draft MySQL procedures, Docker API/MySQL configuration and a schema smoke test. Existing V2 APIs remain unchanged and unauthenticated; do not expose publicly. Copy `.env.example` to `.env`, replace passwords and matching DATABASE_URL, then `docker compose up -d --build`. Once MySQL is ready, run `docker compose exec api python -m scripts.init_db`. Load `sql/procedures/analytics.sql` using the MySQL client as a privileged database operator. Procedures are not yet wired into APIs; nullable scope parameters must never be supplied by untrusted callers. Win-back procedure uses a simple inactivity threshold, not the full specified model. Refresh procedures do not remove stale aggregates after deletions. No MySQL or Docker runtime verification was performed. Alembic migrations, authentication, business APIs, advanced analytics, Celery/Redis, OpenAPI and full tests remain pending. SQLite schema smoke test passed; Python compile check passed.

## Advanced prediction API (V3 ML increment)

The legacy endpoints remain available. New endpoints use `/api/v1`:

- POST `/models/train` (202 by default, or 201 with `"async": false`)
- GET `/models/jobs/{id}`
- GET `/models`, GET `/models/{id}/metrics`, POST `/models/{id}/activate`
- POST `/predictions`, GET `/predictions/{run_id}`

Example training body (upload a dataset first; use its actual columns):

```json
{"dataset_id":"YOUR_UUID","model_type":"lasso","features":["purchase_frequency","average_order_value"],"target":"annual_revenue","date_column":"prediction_date","horizon_days":30,"parameters":{"alpha":0.1},"grid":{"alpha":[0.01,0.1,1.0]},"cv_splits":3,"async":true}
```

Provide at least 15 distinct dates and enough history for horizon purging. Dates are grouped, chronological 60/20/20 splits; labels must be available before the next split. Optional `feature_timestamp` and `label_timestamp` identify availability columns. Without these, feature availability is trusted and label availability assumed to be prediction date plus horizon. Upstream point-in-time feature construction is still required. `derived_churn` uses observed `days_until_next_purchase` greater than `churn_days`, which must not exceed the horizon; censored observations must be handled upstream. Binary classifiers require 0/1 labels. Tuning uses a supplied grid (up to 20 candidates), with fold-local preprocessing; absent a grid, only the supplied/default configuration is evaluated. GLS assumes equally spaced ordered observations and estimates AR(1) from training residuals. Diagnostics are descriptive; VIF is omitted above 50 encoded features. Explainability is global coefficients or impurity importance, not causal or per-record explanations.

Registry, jobs and prediction history use local SQLite; artifacts use joblib. Activation marks one version per model name, but explicit model IDs may still be used for prediction. Async jobs use a single in-process thread, not Celery; jobs are not restart-resilient. Use a single API worker for development. APIs remain unauthenticated; do not expose publicly. Only load trusted application-generated artifacts and protect the storage directory. MySQL registry integration, durable queue, upstream feature generation and production access controls remain pending.

Run `python -m pytest -q tests/test_advanced.py` for service-level tests. Flask endpoints were not executed in the build environment.

## Security and business API increment
Set DATABASE_URL and a random JWT_SECRET of at least 32 characters in the environment before starting. Set ADMIN_EMAIL and ADMIN_PASSWORD and run `python -m scripts.bootstrap_admin` to initialise a fresh database. Legacy random-split API is no longer registered. All dataset and model endpoints require admin or analyst access. Customer and dashboard reads apply role-based customer scope. Refresh tokens rotate; logout revokes the supplied refresh token (access tokens expire after 15 minutes). This increment is not production ready: login rate limiting, full permissions, migration of the ML registry, remaining endpoints, integrations, migrations, Redis/Celery, tests and MySQL/Docker validation are outstanding. Existing databases need a separate migration strategy. Do not commit secrets.

## Development increment: infrastructure and ingestion
Run `docker compose build`, `docker compose up -d mysql redis`, then `docker compose run --rm api alembic upgrade head`, followed by `docker compose up -d`. Seed an empty development database with `docker compose run --rm api python -m scripts.seed_data`. Set DATABASE_URL, JWT_SECRET, MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD and optionally REDIS_URL, CORS_ORIGINS, SOURCE_MYSQL_URL and SOURCE_REST_URL in .env. Do not commit .env. Remote adapters are deployment-configured, not arbitrary request URLs. CRM/ERP are mock adapters. Ingestion expects external_id, customer_id, ordered_at, product_id, quantity, unit_price; customers and products must already exist. See docs/ER.md.

## Verification and limitations
12 service/schema tests passed; measured services coverage 45%. Flask, Celery, Redis and Docker unavailable in build environment; API, MySQL and deployment not tested. Registry remains SQLite; procedure helper and scheduled refresh are added but dashboard calls are not migrated. Ingestion is synchronous and has not been concurrency-tested. RFM, basket and statistical helpers are not yet wired to API routes. Seed script not executed against MySQL. OpenAPI, complete permissions, audit, caching, LLM, opportunity persistence and performance certification remain outstanding. Do not deploy publicly.
