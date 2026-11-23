import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"
BATCH_SIZE = 1000

load_dotenv(ROOT / ".env")

driver = GraphDatabase.driver(
    os.environ["NEO4J_URI"],
    auth=(
        os.environ["NEO4J_USER"],
        os.environ["NEO4J_PASSWORD"],
    ),
)

DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def import_batches(filename, query):
    df = pd.read_csv(DATA / filename)
    total = len(df)

    for start in range(0, total, BATCH_SIZE):
        batch = df.iloc[start:start + BATCH_SIZE]
        rows = batch.where(pd.notna(batch), None).to_dict("records")

        driver.execute_query(
            query,
            rows=rows,
            database_=DATABASE,
        )

        print(f"{filename}: {min(start + BATCH_SIZE, total)}/{total}")


try:
    driver.verify_connectivity()

    # Users are created from ratings and tags.
    import_batches(
        "ratings.csv",
        """
        UNWIND $rows AS row
        MERGE (:User {userId: toInteger(row.userId)})
        """,
    )

    import_batches(
        "tags.csv",
        """
        UNWIND $rows AS row
        MERGE (:User {userId: toInteger(row.userId)})
        """,
    )

    # Movies
    import_batches(
        "movies.csv",
        """
        UNWIND $rows AS row
        MERGE (m:Movie {movieId: toInteger(row.movieId)})
        SET m.title = row.title
        """,
    )

    # Genres
    import_batches(
        "movie_genres.csv",
        """
        UNWIND $rows AS row
        MATCH (m:Movie {movieId: toInteger(row.movieId)})
        MERGE (g:Genre {name: row.genre})
        MERGE (m)-[:IN_GENRE]->(g)
        """,
    )

    # Ratings
    import_batches(
        "ratings.csv",
        """
        UNWIND $rows AS row
        MATCH (u:User {userId: toInteger(row.userId)})
        MATCH (m:Movie {movieId: toInteger(row.movieId)})
        MERGE (u)-[r:RATED]->(m)
        SET r.rating = toFloat(row.rating),
            r.timestamp = toInteger(row.timestamp)
        """,
    )

    # Tags and tag assignments
    import_batches(
        "tags.csv",
        """
        UNWIND $rows AS row
        MATCH (u:User {userId: toInteger(row.userId)})
        MATCH (m:Movie {movieId: toInteger(row.movieId)})
        MERGE (t:Tag {name: row.tag})
        MERGE (u)-[r:TAGGED {
            movieId: toInteger(row.movieId),
            timestamp: toInteger(row.timestamp)
        }]->(t)
        MERGE (m)-[:HAS_TAG]->(t)
        """,
    )

    print("Neo4j import completed successfully!")

finally:
    driver.close()