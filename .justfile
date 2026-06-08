default:
    @just --list

database-reset:
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "DROP DATABASE mampfsearch WITH (FORCE);"
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "CREATE DATABASE mampfsearch OWNER mampf;"