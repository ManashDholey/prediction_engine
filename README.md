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

The built-in external adapters use deployment-configured `SOURCE_MYSQL_URL` and `SOURCE_REST_URL`; arbitrary connection URLs are not accepted from API requests. REST ingestion requires HTTPS and retries transient failures. CRM and ERP adapters are synthetic mocks. Ingestion represents refunds as separate rows with `record_type: "return"`, a unique return `external_id`, `original_external_id`, `product_id`, `returned_at`, positive `quantity`, and nonnegative `refund_amount`. Returns are posted to the month they are processed; return quantities and refund totals cannot exceed the referenced sale line.

The [ER diagram](docs/ER.md) documents the relational tables. MySQL procedures are installed by Alembic migrations and invoked by dashboard and analytics routes. Money values use fixed-precision decimal columns.

## Development and verification

Install dependencies from `requirements.txt`, configure a reachable MySQL 8 and Redis instance, then run `python -m pytest -q`. Run Ruff with `ruff check .`. `python sample_training.py` exercises synthetic examples for the seven supported estimators without connecting to external systems.

Docker/MySQL/Celery end-to-end behavior, production load, and deployment security still require environment-specific verification. This codebase is a development reference, not a production-readiness guarantee.
