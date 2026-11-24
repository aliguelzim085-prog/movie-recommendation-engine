
import csv
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=ROOT / ".env")

SOURCE_DIR = ROOT / "data" / "processed" / "ml-1m"
EVAL_DIR = ROOT / "data" / "processed" / "ml-1m-evaluation"

BATCH_SIZE = 5000

URI = os.getenv("NEO4J_1M_EVAL_URI")
USER = os.getenv("NEO4J_1M_EVAL_USER")
PASSWORD = os.getenv("NEO4J_1M_EVAL_PASSWORD")

if not all([URI, USER, PASSWORD]):
    raise RuntimeError(
        "Variables NEO4J_1M_EVAL_* manquantes dans .env"
    )


def read_batches(filename, directory):
    path = directory / filename

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.DictReader(file)
        batch = []

        for row in reader:
            batch.append(row)

            if len(batch) == BATCH_SIZE:
                yield batch
                batch = []

        if batch:
            yield batch


def import_file(session, filename, directory, query):
    total = 0
    start = time.perf_counter()

    for batch in read_batches(filename, directory):
        session.run(query, rows=batch).consume()
        total += len(batch)

        if total % 100000 == 0:
            print(f"  {filename}: {total:,} lignes")

    duration = time.perf_counter() - start

    print(
        f"[OK] {filename}: {total:,} lignes "
        f"en {duration:.2f} secondes"
    )


def main():
    driver = GraphDatabase.driver(
        URI,
        auth=(USER, PASSWORD)
    )

    queries = {
        "users.csv": """
            UNWIND $rows AS row
            MERGE (:User {
                userId: toInteger(row.userId)
            })
        """,

        "movies.csv": """
            UNWIND $rows AS row
            MERGE (m:Movie {
                movieId: toInteger(row.movieId)
            })
            SET m.title = row.title
        """,

        "genres.csv": """
            UNWIND $rows AS row
            MERGE (:Genre {
                name: row.name
            })
        """,

        "movie_genres.csv": """
            UNWIND $rows AS row
            MATCH (m:Movie {
                movieId: toInteger(row.movieId)
            })
            MATCH (g:Genre {
                name: row.genre
            })
            MERGE (m)-[:IN_GENRE]->(g)
        """,

        "train_ratings.csv": """
            UNWIND $rows AS row
            MATCH (u:User {
                userId: toInteger(row.userId)
            })
            MATCH (m:Movie {
                movieId: toInteger(row.movieId)
            })
            MERGE (u)-[r:RATED]->(m)
            SET
                r.rating = toFloat(row.rating),
                r.timestamp = toInteger(row.timestamp)
        """
    }

    try:
        driver.verify_connectivity()

        with driver.session() as session:
            existing = session.run(
                "MATCH (n) RETURN count(n) AS total"
            ).single()["total"]

            if existing != 0:
                raise RuntimeError(
                    "La base n'est pas vide. "
                    "Importation annulée."
                )

            constraints = [
                """
                CREATE CONSTRAINT user_id_unique
                IF NOT EXISTS
                FOR (u:User)
                REQUIRE u.userId IS UNIQUE
                """,
                """
                CREATE CONSTRAINT movie_id_unique
                IF NOT EXISTS
                FOR (m:Movie)
                REQUIRE m.movieId IS UNIQUE
                """,
                """
                CREATE CONSTRAINT genre_name_unique
                IF NOT EXISTS
                FOR (g:Genre)
                REQUIRE g.name IS UNIQUE
                """,
                """
                CREATE INDEX movie_title_index
                IF NOT EXISTS
                FOR (m:Movie)
                ON (m.title)
                """
            ]

            for query in constraints:
                session.run(query).consume()

            print("[OK] Contraintes et index créés")

            for filename in [
                "users.csv",
                "movies.csv",
                "genres.csv",
                "movie_genres.csv",
                "train_ratings.csv"
            ]:
                directory = (
                    EVAL_DIR
                    if filename == "train_ratings.csv"
                    else SOURCE_DIR
                )

                import_file(
                    session,
                    filename,
                    directory,
                    queries[filename]
                )

            result = session.run("""
                MATCH ()-[r:RATED]->()
                RETURN count(r) AS total
            """).single()

            total_ratings = result["total"]

            print(
                f"[OK] Relations RATED : "
                f"{total_ratings:,}"
            )

            if total_ratings != 800193:
                raise RuntimeError(
                    "Nombre de relations incorrect."
                )

            print("[OK] Importation validée")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
