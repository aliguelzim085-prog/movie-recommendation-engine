
import os
import math
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase

# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

EVAL_URI = "bolt://127.0.0.1:7687"
EVAL_USER = "neo4j"
EVAL_DATABASE = "neo4j"
EVAL_PASSWORD = os.environ["NEO4J_EVAL_PASSWORD"]

TEST_FILE = ROOT / "data" / "evaluation" / "test_ratings.csv"
OUTPUT_DIR = ROOT / "data" / "evaluation"

K = 10
RELEVANCE_THRESHOLD = 4.0

# Start with 10 users to test the pipeline.
# Later change this to None for all 600 eligible users.
MAX_USERS = None

# Maximum candidate movies per algorithm.
CANDIDATE_LIMIT = 100


# ============================================================
# COLLABORATIVE FILTERING
# ============================================================

COLLABORATIVE_QUERY = """
MATCH (target:User {userId: $user_id})-[r1:RATED]->(common:Movie)
WHERE r1.rating >= 4.0

MATCH (similar:User)-[r2:RATED]->(common)
WHERE similar <> target
  AND r2.rating >= 4.0

WITH target, similar, count(DISTINCT common) AS sharedLikes
WHERE sharedLikes >= 3

MATCH (similar)-[r3:RATED]->(candidate:Movie)
WHERE r3.rating >= 4.0
  AND NOT EXISTS {
      MATCH (target)-[:RATED]->(candidate)
  }

WITH candidate,
     sum(toFloat(sharedLikes) * r3.rating) AS score

RETURN candidate.movieId AS movieId,
       score
ORDER BY score DESC
LIMIT $limit
"""


# ============================================================
# CONTENT-BASED FILTERING
# ============================================================

CONTENT_QUERY = """
MATCH (target:User {userId: $user_id})-[r:RATED]->(liked:Movie)
WHERE r.rating >= 4.0

MATCH (liked)-[:IN_GENRE]->(g:Genre)
      <-[:IN_GENRE]-(candidate:Movie)

WHERE candidate <> liked
  AND NOT EXISTS {
      MATCH (target)-[:RATED]->(candidate)
  }

WITH candidate,
     count(DISTINCT liked) AS matchingLikedMovies,
     count(DISTINCT g) AS sharedGenres

RETURN candidate.movieId AS movieId,
       toFloat(matchingLikedMovies + sharedGenres) AS score
ORDER BY score DESC
LIMIT $limit
"""


# ============================================================
# RETRIEVE SCORES
# ============================================================

def fetch_scores(driver, query, user_id):
    records, _, _ = driver.execute_query(
        query,
        user_id=int(user_id),
        limit=CANDIDATE_LIMIT,
        database_=EVAL_DATABASE,
    )

    return {
        int(record["movieId"]): float(record["score"])
        for record in records
    }


def top_k(scores, k=K):
    return [
        movie_id
        for movie_id, _ in sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:k]
    ]


def normalize_scores(scores):
    if not scores:
        return {}

    maximum = max(scores.values())

    if maximum <= 0:
        return {movie_id: 0.0 for movie_id in scores}

    return {
        movie_id: score / maximum
        for movie_id, score in scores.items()
    }


def hybrid_scores(collaborative, content):
    collab_normalized = normalize_scores(collaborative)
    content_normalized = normalize_scores(content)

    all_movies = set(collab_normalized) | set(content_normalized)

    return {
        movie_id: (
            0.7 * collab_normalized.get(movie_id, 0.0)
            + 0.3 * content_normalized.get(movie_id, 0.0)
        )
        for movie_id in all_movies
    }


# ============================================================
# EVALUATION METRICS
# ============================================================

def calculate_metrics(recommendations, relevant_movies):
    hits = [
        1 if movie_id in relevant_movies else 0
        for movie_id in recommendations[:K]
    ]

    hit_count = sum(hits)

    precision = hit_count / K
    recall = hit_count / len(relevant_movies)
    hit_rate = 1.0 if hit_count > 0 else 0.0

    dcg = sum(
        hit / math.log2(rank + 2)
        for rank, hit in enumerate(hits)
    )

    ideal_hits = min(K, len(relevant_movies))

    idcg = sum(
        1.0 / math.log2(rank + 2)
        for rank in range(ideal_hits)
    )

    ndcg = dcg / idcg if idcg > 0 else 0.0

    return {
        "precision_at_10": precision,
        "recall_at_10": recall,
        "hit_rate_at_10": hit_rate,
        "ndcg_at_10": ndcg,
        "recommendation_count": len(recommendations),
    }


# ============================================================
# MAIN EVALUATION
# ============================================================

def main():
    print("========================================")
    print("MOVIE RECOMMENDATION EVALUATION")
    print("========================================")

    test_df = pd.read_csv(TEST_FILE)

    relevant_df = test_df[
        test_df["rating"] >= RELEVANCE_THRESHOLD
    ]

    relevant_by_user = {
        int(user_id): set(group["movieId"].astype(int))
        for user_id, group in relevant_df.groupby("userId")
    }

    users = sorted(relevant_by_user)

    if MAX_USERS is not None:
        users = users[:MAX_USERS]

    print(f"Eligible users: {len(relevant_by_user)}")
    print(f"Users selected for this run: {len(users)}")
    print(f"Top-K: {K}")
    print()

    results = []

    with GraphDatabase.driver(
        EVAL_URI,
        auth=(EVAL_USER, EVAL_PASSWORD),
    ) as driver:
        driver.verify_connectivity()
        print("Connected to evaluation database.")

        # Safety: this evaluation must use the training-only graph.
        records, _, _ = driver.execute_query(
            """
            MATCH (:User)-[r:RATED]->(:Movie)
            RETURN count(r) AS ratingCount
            """,
            database_=EVAL_DATABASE,
        )

        rating_count = records[0]["ratingCount"]

        if rating_count != 80419:
            raise RuntimeError(
                f"Expected 80419 training ratings, "
                f"but found {rating_count}. "
                "Evaluation cancelled."
            )

        print("Training-only graph verified.")
        print()

        start_time = time.perf_counter()

        for index, user_id in enumerate(users, start=1):
            relevant_movies = relevant_by_user[user_id]

            collaborative = fetch_scores(
                driver,
                COLLABORATIVE_QUERY,
                user_id,
            )

            content = fetch_scores(
                driver,
                CONTENT_QUERY,
                user_id,
            )

            hybrid = hybrid_scores(collaborative, content)

            algorithms = {
                "Collaborative": collaborative,
                "Content-based": content,
                "Hybrid": hybrid,
            }

            for algorithm_name, scores in algorithms.items():
                recommendations = top_k(scores)

                metrics = calculate_metrics(
                    recommendations,
                    relevant_movies,
                )

                results.append({
                    "userId": user_id,
                    "algorithm": algorithm_name,
                    **metrics,
                })

            print(
                f"Evaluated user {user_id} "
                f"({index}/{len(users)})",
                flush=True,
            )

        elapsed = time.perf_counter() - start_time

    results_df = pd.DataFrame(results)

    summary = (
        results_df
        .groupby("algorithm", as_index=False)
        .agg(
            precision_at_10=("precision_at_10", "mean"),
            recall_at_10=("recall_at_10", "mean"),
            hit_rate_at_10=("hit_rate_at_10", "mean"),
            ndcg_at_10=("ndcg_at_10", "mean"),
            avg_recommendations=("recommendation_count", "mean"),
        )
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    results_df.to_csv(
        OUTPUT_DIR / "evaluation_details.csv",
        index=False,
    )

    summary.to_csv(
        OUTPUT_DIR / "evaluation_summary.csv",
        index=False,
    )

    print("\n========== EVALUATION RESULTS ==========")
    print(summary.round(4).to_string(index=False))
    print("========================================")
    print(f"Evaluated users: {len(users)}")
    print(f"Execution time: {elapsed:.2f} seconds")
    print("Results saved to data/evaluation/")


if __name__ == "__main__":
    main()
