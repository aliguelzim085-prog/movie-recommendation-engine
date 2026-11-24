
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase

# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BATCH_SIZE = 1000

load_dotenv(ROOT / ".env")

# IMPORTANT:
# Run this script ONLY when:
# - movie-evaluation-db is RUNNING
# - movie-recommendation-db is STOPPED
#
# Both instances use port 7687, but only one should run.

EVAL_URI = "bolt://127.0.0.1:7687"
EVAL_USER = "neo4j"
EVAL_DATABASE = "neo4j"
EVAL_PASSWORD = os.environ["NEO4J_EVAL_PASSWORD"]


# ============================================================
# 2. IMPORT CSV FILES IN BATCHES
# ============================================================

def import_batches(driver, filename, query):
    if not filename.exists():
        raise FileNotFoundError(
            f"Required CSV file not found: {filename}"
        )

    df = pd.read_csv(filename)
    total = len(df)

    print(f"\nImporting {filename.name} ({total} rows)...")

    for start in range(0, total, BATCH_SIZE):
        batch = df.iloc[start:start + BATCH_SIZE]

        rows = (
            batch.where(pd.notna(batch), None)
            .to_dict("records")
        )

        driver.execute_query(
            query,
            rows=rows,
            database_=EVAL_DATABASE,
        )

    print(f"Imported {filename.name}: {total} rows")


# ============================================================
# 3. VERIFY DATABASE IS EMPTY
# ============================================================

def verify_empty_database(driver):
    records, _, _ = driver.execute_query(
        """
        MATCH (n)
        RETURN count(n) AS total
        """,
        database_=EVAL_DATABASE,
    )

    total = records[0]["total"]

    if total != 0:
        raise RuntimeError(
            f"Import cancelled: database contains {total} nodes. "
            "The evaluation database must be empty."
        )

    print("Database is empty. Import can proceed.")


# ============================================================
# 4. CREATE GRAPH CONSTRAINTS
# ============================================================

def create_constraints(driver):
    print("\nCreating constraints...")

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
        CREATE CONSTRAINT tag_name_unique IF NOT EXISTS
        FOR (t:Tag)
        REQUIRE t.name IS UNIQUE
        """,
    ]

    for query in constraints:
        driver.execute_query(
            query,
            database_=EVAL_DATABASE,
        )

    print("Constraints created successfully.")


# ============================================================
# 5. IMPORT MOVIES
# ============================================================

def import_movies(driver):
    import_batches(
        driver,
        DATA / "processed" / "movies.csv",
        """
        UNWIND $rows AS row

        MERGE (m:Movie {
            movieId: toInteger(row.movieId)
        })

        SET m.title = row.title
        """,
    )


# ============================================================
# 6. IMPORT GENRES
# ============================================================

def import_genres(driver):
    import_batches(
        driver,
        DATA / "processed" / "movie_genres.csv",
        """
        UNWIND $rows AS row

        MATCH (m:Movie {
            movieId: toInteger(row.movieId)
        })

        MERGE (g:Genre {
            name: row.genre
        })

        MERGE (m)-[:IN_GENRE]->(g)
        """,
    )


# ============================================================
# 7. IMPORT TRAINING RATINGS ONLY
# ============================================================

def import_training_ratings(driver):
    import_batches(
        driver,
        DATA / "evaluation" / "train_ratings.csv",
        """
        UNWIND $rows AS row

        MERGE (u:User {
            userId: toInteger(row.userId)
        })

        MATCH (m:Movie {
            movieId: toInteger(row.movieId)
        })

        MERGE (u)-[r:RATED]->(m)

        SET r.rating = toFloat(row.rating),
            r.timestamp = toInteger(row.timestamp)
        """,
    )


# ============================================================
# 8. VERIFY IMPORTED DATA
# ============================================================

def verify_import(driver):
    records, _, _ = driver.execute_query(
        """
        MATCH (u:User)-[r:RATED]->(m:Movie)

        RETURN
            count(r) AS trainingRatings,
            count(DISTINCT u) AS users,
            count(DISTINCT m) AS ratedMovies
        """,
        database_=EVAL_DATABASE,
    )

    result = records[0]

    print("\n========== IMPORT VERIFICATION ==========")
    print(f"Training ratings: {result['trainingRatings']}")
    print(f"Users: {result['users']}")
    print(f"Rated movies: {result['ratedMovies']}")
    print("=========================================")

    if result["trainingRatings"] != 80419:
        raise RuntimeError(
            "Training rating count does not match "
            "the expected 80,419 ratings."
        )

    print("Training graph verified successfully!")


# ============================================================
# 9. MAIN
# ============================================================

def main():
    print("========================================")
    print("MOVIE RECOMMENDATION ENGINE")
    print("EVALUATION TRAINING GRAPH IMPORT")
    print("========================================")

    print(f"Target URI: {EVAL_URI}")
    print(f"Target database: {EVAL_DATABASE}")

    with GraphDatabase.driver(
        EVAL_URI,
        auth=(EVAL_USER, EVAL_PASSWORD),
    ) as driver:

        driver.verify_connectivity()
        print("Connected to Neo4j successfully!")

        # Prevent importing into an existing populated graph.
        verify_empty_database(driver)

        create_constraints(driver)

        import_movies(driver)
        import_genres(driver)
        import_training_ratings(driver)

        verify_import(driver)

    print("\nEvaluation training graph imported successfully!")


if __name__ == "__main__":
    main()
