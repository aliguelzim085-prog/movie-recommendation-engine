
import csv
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "processed" / "ml-1m"

load_dotenv(dotenv_path=ROOT / ".env")

URI = os.environ["NEO4J_1M_URI"]
USER = os.environ["NEO4J_1M_USER"]
PASSWORD = os.environ["NEO4J_1M_PASSWORD"]

BATCH_SIZE = 5000


def read_batches(filename, converters):
    path = DATA_DIR / filename

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        batch = []

        for row in reader:
            converted = {
                key: converters[key](value)
                if key in converters else value
                for key, value in row.items()
            }

            batch.append(converted)

            if len(batch) >= BATCH_SIZE:
                yield batch
                batch = []

        if batch:
            yield batch


def import_file(session, filename, query, converters=None):
    converters = converters or {}
    total = 0
    start = time.perf_counter()

    for batch in read_batches(filename, converters):
        session.run(query, rows=batch).consume()
        total += len(batch)

        if total % 50000 == 0:
            print(f"  {filename}: {total:,} lignes")

    duration = time.perf_counter() - start

    print(
        f"[OK] {filename}: {total:,} lignes "
        f"en {duration:.2f} secondes"
    )

    return total


def create_constraints(session):
    constraints = [
        """
        CREATE CONSTRAINT user_id_unique IF NOT EXISTS
        FOR (u:User)
        REQUIRE u.userId IS UNIQUE
        """,
        """
        CREATE CONSTRAINT movie_id_unique IF NOT EXISTS
        FOR (m:Movie)
        REQUIRE m.movieId IS UNIQUE
        """,
        """
        CREATE CONSTRAINT genre_name_unique IF NOT EXISTS
        FOR (g:Genre)
        REQUIRE g.name IS UNIQUE
        """,
        """
        CREATE INDEX movie_title_index IF NOT EXISTS
        FOR (m:Movie)
        ON (m.title)
        """
    ]

    for query in constraints:
        session.run(query).consume()

    print("[OK] Contraintes et index créés")


def main():
    start = time.perf_counter()

    driver = GraphDatabase.driver(
        URI,
        auth=(USER, PASSWORD)
    )

    try:
        driver.verify_connectivity()

        with driver.session(database="neo4j") as session:
            existing = session.run(
                "MATCH (n) RETURN count(n) AS total"
            ).single()["total"]

            if existing != 0:
                raise RuntimeError(
                    "La base contient déjà des données. "
                    "Importation annulée pour éviter un "
                    "mélange ou une réimportation."
                )

            print("=== MovieLens 1M import ===")

            create_constraints(session)

            import_file(
                session,
                "users.csv",
                """
                UNWIND $rows AS row
                MERGE (:User {userId: row.userId})
                """,
                {"userId": int}
            )

            import_file(
                session,
                "movies.csv",
                """
                UNWIND $rows AS row
                MERGE (m:Movie {movieId: row.movieId})
                SET m.title = row.title
                """,
                {"movieId": int}
            )

            import_file(
                session,
                "genres.csv",
                """
                UNWIND $rows AS row
                MERGE (:Genre {name: row.name})
                """
            )

            import_file(
                session,
                "movie_genres.csv",
                """
                UNWIND $rows AS row
                MATCH (m:Movie {movieId: row.movieId})
                MATCH (g:Genre {name: row.genre})
                MERGE (m)-[:IN_GENRE]->(g)
                """,
                {"movieId": int}
            )

            import_file(
                session,
                "ratings.csv",
                """
                UNWIND $rows AS row
                MATCH (u:User {userId: row.userId})
                MATCH (m:Movie {movieId: row.movieId})
                MERGE (u)-[r:RATED]->(m)
                SET r.rating = row.rating,
                    r.timestamp = row.timestamp
                """,
                {
                    "userId": int,
                    "movieId": int,
                    "rating": float,
                    "timestamp": int
                }
            )

        elapsed = time.perf_counter() - start
        print(f"\n[OK] Importation terminée en {elapsed:.2f} s")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
