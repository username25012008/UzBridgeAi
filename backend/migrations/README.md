# Migration policy

Use Alembic in deployment environments and generate the initial revision from `app.models` after configuring the production PostgreSQL database. The local automatic schema creation in `app.main` is a development convenience only; it must be replaced by Alembic upgrade commands in CI/CD.
