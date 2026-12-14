"""Print database readiness without exposing credentials or user data."""
import os
import sys
import psycopg

if len(sys.argv) == 3:
    connection = psycopg.connect(
        host=sys.argv[1], port=int(sys.argv[2]),
        user=os.environ["PGUSER"], password=os.environ["PGPASSWORD"],
        dbname=os.environ["PGDATABASE"], connect_timeout=5,
    )
else:
    connection = psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)
with connection as conn:
    tables = [row[0] for row in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")]
    print("database_connected=True")
    print("tables=" + ",".join(sorted(tables)))
