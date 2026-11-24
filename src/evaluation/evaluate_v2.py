
import os
import math
import time
from pathlib import Path
from collections import defaultdict

import numpy as np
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

# First test 10 users. Set to None for all 600.
MAX_USERS = 10

COLLABORATIVE_WEIGHT = 0.7
CONTENT_WEIGHT = 0.3

CANDIDATE_LIMIT = 100


# ============================================================
# COLLABORATIVE FILTERING - SAME BASELINE ALGORITHM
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

RETURN candidate.movieId AS movieId, score
ORDER BY score DESC
LIMIT $limit
"""


# ============================================================
# LOAD TRAINING DATA FROM NEO4J
# ============================================================

def load_training_data(driver):
    print("Loading training graph into memory...")

    movie_records, _, _ = driver.execute_query(
        """
        MATCH (m:Movie)
        OPTIONAL MATCH (m)-[:IN_GENRE]->(g:Genre)
        RETURN m.movieId AS movieId,
               collect(g.name) AS genres
        """,
        database_=EVAL_DATABASE,
    )

    rating_records, _, _ = driver.execute_query(
        """
        MATCH (u:User)-[r:RATED]->(m:Movie)
        RETURN u.userId AS userId,
               m.movieId AS movieId,
               r.rating AS rating
        """,
        database_=EVAL_DATABASE,
    )

    movie_genres = {
        int(row["movieId"]): [
            genre for genre in row["genres"] if genre
        ]
        for row in movie_records
    }

    user_ratings = defaultdict(dict)

    for row in rating_records:
        user_ratings[int(row["userId"])][
            int(row["movieId"])
        ] = float(row["rating"])

    print(f"Movies loaded: {len(movie_genres)}")
    print(f"Users loaded: {len(user_ratings)}")

    return movie_genres, user_ratings


# ============================================================
# GENRE IDF WEIGHTS
# ============================================================

def calculate_genre_idf(movie_genres):
    genre_counts = defaultdict(int)

    for genres in movie_genres.values():
        for genre in set(genres):
            genre_counts[genre] += 1

    total_movies = len(movie_genres)

    return {
        genre: math.log(
            (total_movies + 1) / (count + 1)
        ) + 1.0
        for genre, count in genre_counts.items()
    }


# ============================================================
# BUILD WEIGHTED USER PROFILE
# ============================================================

def build_user_profile(
    ratings,
    movie_genres,
    genre_idf,
):
    profile = defaultdict(float)

    for movie_id, rating in ratings.items():
        genres = movie_genres.get(movie_id, [])

        if not genres:
            continue

        # Positive and negative feedback.
        preference = rating - 3.0

        for genre in genres:
            profile[genre] += (
                preference * genre_idf[genre] / len(genres)
            )

    norm = math.sqrt(
        sum(value ** 2 for value in profile.values())
    )

    if norm > 0:
        return {
            genre: value / norm
            for genre, value in profile.items()
        }

    return dict(profile)


# ============================================================
# CONTENT-BASED V2: WEIGHTED COSINE SIMILARITY
# ============================================================

def content_based_v2(
    user_id,
    movie_genres,
    user_ratings,
    genre_idf,
):
    ratings = user_ratings.get(user_id, {})
    seen_movies = set(ratings)

    profile = build_user_profile(
        ratings,
        movie_genres,
        genre_idf,
    )

    scores = {}

    for movie_id, genres in movie_genres.items():
        if movie_id in seen_movies or not genres:
            continue

        numerator = sum(
            profile.get(genre, 0.0) * genre_idf[genre]
            for genre in genres
        )

        movie_norm = math.sqrt(
            sum(genre_idf[genre] ** 2 for genre in genres)
        )

        if movie_norm == 0:
            continue

        similarity = numerator / movie_norm

        if similarity > 0:
            scores[movie_id] = similarity

    return dict(
        sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:CANDIDATE_LIMIT]
    )


# ============================================================
# COLLABORATIVE AND HYBRID
# ============================================================

def collaborative_scores(driver, user_id):
    records, _, _ = driver.execute_query(
        COLLABORATIVE_QUERY,
        user_id=int(user_id),
        limit=CANDIDATE_LIMIT,
        database_=EVAL_DATABASE,
    )

    return {
        int(row["movieId"]): float(row["score"])
        for row in records
    }


def normalize(scores):
    if not scores:
        return {}

    maximum = max(scores.values())

    if maximum <= 0:
        return {
            movie_id: 0.0
            for movie_id in scores
        }

    return {
        movie_id: score / maximum
        for movie_id, score in scores.items()
    }


def hybrid_scores(collaborative, content):
    collaborative = normalize(collaborative)
    content = normalize(content)

    movies = set(collaborative) | set(content)

    return {
        movie_id: (
            COLLABORATIVE_WEIGHT
            * collaborative.get(movie_id, 0.0)
            + CONTENT_WEIGHT
            * content.get(movie_id, 0.0)
        )
        for movie_id in movies
    }


def top_k(scores):
    return [
        movie_id
        for movie_id, _ in sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:K]
    ]


# ============================================================
# METRICS
# ============================================================

def calculate_metrics(recommendations, relevant_movies):
    hits = [
        int(movie_id in relevant_movies)
        for movie_id in recommendations[:K]
    ]

    hit_count = sum(hits)

    precision = hit_count / K
    recall = hit_count / len(relevant_movies)
    hit_rate = float(hit_count > 0)

    dcg = sum(
        hit / math.log2(index + 2)
        for index, hit in enumerate(hits)
    )

    ideal_count = min(K, len(relevant_movies))

    idcg = sum(
        1 / math.log2(index + 2)
        for index in range(ideal_count)
    )

    ndcg = dcg / idcg if idcg else 0.0

    return {
        "precision_at_10": precision,
        "recall_at_10": recall,
        "hit_rate_at_10": hit_rate,
        "ndcg_at_10": ndcg,
        "recommendation_count": len(recommendations),
    }


# ============================================================
# MAIN
# ============================================================

def main():
    print("========================================")
    print("MOVIE RECOMMENDATION ENGINE - V2")
    print("WEIGHTED CONTENT-BASED + HYBRID")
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

    results = []

    with GraphDatabase.driver(
        EVAL_URI,
        auth=(EVAL_USER, EVAL_PASSWORD),
    ) as driver:
        driver.verify_connectivity()

        records, _, _ = driver.execute_query(
            """
            MATCH (:User)-[r:RATED]->(:Movie)
            RETURN count(r) AS ratingCount
            """,
            database_=EVAL_DATABASE,
        )

        if records[0]["ratingCount"] != 80419:
            raise RuntimeError(
                "Incorrect training graph. Evaluation cancelled."
            )

        movie_genres, user_ratings = load_training_data(
            driver
        )

        genre_idf = calculate_genre_idf(movie_genres)

        print(f"Evaluating {len(users)} users...")
        start = time.perf_counter()

        for index, user_id in enumerate(users, start=1):
            relevant = relevant_by_user[user_id]

            collaborative = collaborative_scores(
                driver, user_id
            )

            content = content_based_v2(
                user_id,
                movie_genres,
                user_ratings,
                genre_idf,
            )

            hybrid = hybrid_scores(
                collaborative,
                content,
            )

            algorithms = {
                "Collaborative": collaborative,
                "Content-based V2": content,
                "Hybrid V2": hybrid,
            }

            for name, scores in algorithms.items():
                metrics = calculate_metrics(
                    top_k(scores),
                    relevant,
                )

                results.append({
                    "userId": user_id,
                    "algorithm": name,
                    **metrics,
                })

            print(
                f"Evaluated user {user_id} "
                f"({index}/{len(users)})",
                flush=True,
            )

        elapsed = time.perf_counter() - start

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
        OUTPUT_DIR / "evaluation_v2_details.csv",
        index=False,
    )

    summary.to_csv(
        OUTPUT_DIR / "evaluation_v2_summary.csv",
        index=False,
    )

    print("\n========== V2 EVALUATION RESULTS ==========")
    print(summary.round(4).to_string(index=False))
    print("==========================================")
    print(f"Evaluated users: {len(users)}")
    print(f"Execution time: {elapsed:.2f} seconds")
    print("Saved: data/evaluation/evaluation_v2_*.csv")


if __name__ == "__main__":
    main()
