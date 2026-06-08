default:
    @just --list

database-reset:
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "DROP DATABASE mampfsearch WITH (FORCE);"
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "CREATE DATABASE mampfsearch OWNER mampf;"
    cd ./docker && docker compose exec -T db psql -U mampf -d mampfsearch < init.sql
    rm -rf alembic/versions/*.py
    just database-update "init"
    just database-migrate

database-update message="update":
    cd ./docker && docker compose run --rm api alembic revision --autogenerate -m "{{message}}"

database-migrate:
    cd ./docker && docker compose run --rm api alembic upgrade head