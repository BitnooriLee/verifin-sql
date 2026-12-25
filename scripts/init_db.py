"""Container start-up: apply migrations, and seed the database once if it is empty."""
import os
import subprocess

import psycopg

import seed


def main():
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        advisors = conn.execute("SELECT count(*) FROM advisors").fetchone()[0]
    if advisors == 0:
        seed.main()
        print("seeded an empty database")
    else:
        print("database already seeded, skipping")


if __name__ == "__main__":
    main()
