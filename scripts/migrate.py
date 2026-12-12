"""One-off privileged migration task: bootstrap least-privilege DB role, then run Alembic."""
import json
import os
from urllib.parse import quote_plus

import boto3
import psycopg
from psycopg import sql


def secret(secret_id: str) -> dict:
    client = boto3.client("secretsmanager", region_name=os.environ["AWS_REGION"])
    return json.loads(client.get_secret_value(SecretId=secret_id)["SecretString"])


def main() -> None:
    host = os.environ["DB_HOST"]
    database = os.getenv("DB_NAME", "waitlist")
    admin_arn = os.environ["DB_ADMIN_SECRET_ARN"]
    app_arn = os.environ["APP_DB_SECRET_ARN"]
    admin = secret(admin_arn)
    app = secret(app_arn)

    with psycopg.connect(
        host=host,
        dbname=database,
        user=admin["username"],
        password=admin["password"],
        sslmode="verify-full",
        sslrootcert="/etc/ssl/certs/aws-rds-global-bundle.pem",
        connect_timeout=10,
    ) as connection:
        with connection.cursor() as cursor:
            role = app["username"]
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if cursor.fetchone():
                cursor.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(app["password"])
                    )
                )
            else:
                cursor.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(app["password"])
                    )
                )
            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role))
            )
            cursor.execute(
                sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE waitlist_admin IN SCHEMA public "
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
                ).format(sql.Identifier(role))
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE waitlist_admin IN SCHEMA public "
                    "GRANT USAGE, SELECT ON SEQUENCES TO {}"
                ).format(sql.Identifier(role))
            )

    os.environ["DATABASE_URL"] = (
        f"postgresql+psycopg://{quote_plus(admin['username'])}:"
        f"{quote_plus(admin['password'])}@{host}:5432/{database}"
        "?sslmode=verify-full&sslrootcert=/etc/ssl/certs/aws-rds-global-bundle.pem"
    )
    # Run Alembic in-process through its API: no subprocess, and the same DATABASE_URL is used.
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")


if __name__ == "__main__":
    main()
