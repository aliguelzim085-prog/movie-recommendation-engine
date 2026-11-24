
import os
import math
import time
from pathlib import Path
from collections import defaultdict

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

# Test 10 users first.
# Change to None for all 600 users.
MAX_USERS = 10

CANDIDATE_LIMIT = 100

COLLABORATIVE_WEIGHT = 0.7
CONTENT_WEIGHT = 0.3

# Bayesian smoothing: number of prior ratings.
BAYESIAN_PRIOR_COUNT = 20

# Content ranking weights.
GENRE_WEIGHT = 0.65
QUALITY_WEIGHT = 0.25
CONFIDENCE_WEIGHT = 0.10


# ============================================================
# COLLABORATIVE FILTERING - UNCHANGED BASELINE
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
ORDER BY score DESC, movieId ASC
LIMIT $limit
"""


# ============================================================
# LOAD TRAINING DATA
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
            genre
            for genre in row["genres"]
            if genre
        ]
        for row in movie_records
    }

    user_ratings = defaultdict(dict)
    movie_rating_values = defaultdict(list)

    for row in rating_records:
        user_id = int(row["userId"])
        movie_id = int(row["movieId"])
        rating = float(row["rating"])

        user_ratings[user_id][movie_id] = rating
        movie_rating_values[movie_id].append(rating)

    all_ratings = [
        rating
        for ratings in movie_rating_values.values()
        for rating in ratings
    ]

    global_mean = sum(all_ratings) / len(all_ratings)

    movie_quality = {}

    for movie_id in movie_genres:
        ratings = movie_rating_values.get(movie_id, [])
        count = len(ratings)

        if count:
            average = sum(ratings) / count
        else:
            average = global_mean

        bayesian_average = (
            count * average
            + BAYESIAN_PRIOR_COUNT * global_mean
        ) / (count + BAYESIAN_PRIOR_COUNT)

        confidence = count / (
            count + BAYESIAN_PRIOR_COUNT
        )

        movie_quality[movie_id] = {
            "count": count,
            "average": average,
            "bayesian_average": bayesian_average,
            "confidence": confidence,
        }

    print(f"Movies loaded: {len(movie_genres)}")
    print(f"Users loaded: {len(user_ratings)}")
    print(f"Training ratings loaded: {len(all_ratings)}")
    print(f"Global training mean: {global_mean:.4f}")

    return movie_genres, user_ratings, movie_quality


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
# BUILD USER GENRE PROFILE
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

        preference = rating - 3.0

        for genre in genres:
            profile[genre] += (
                preference
                * genre_idf[genre]
                / len(genres)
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
# CONTENT-BASED V3
# GENRE SIMILARITY + QUALITY + CONFIDENCE
# ============================================================

def content_based_v3(
    user_id,
    movie_genres,
    user_ratings,
    genre_idf,
    movie_quality,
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

        stats = movie_quality[movie_id]

        # Require at least one training rating.
        if stats["count"] == 0:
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

        if similarity <= 0:
            continue

        # Convert positive cosine similarity to [0, 1].
        genre_score = min(1.0, similarity)

        # Bayesian rating on a 0-to-1 scale.
        quality_score = (
            stats["bayesian_average"] / 5.0
        )

        confidence_score = stats["confidence"]

        final_score = (
            GENRE_WEIGHT * genre_score
            + QUALITY_WEIGHT * quality_score
            + CONFIDENCE_WEIGHT * confidence_score
        )

        scores[movie_id] = final_score

    return dict(
        sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:CANDIDATE_LIMIT]
    )


# ============================================================
# COLLABORATIVE FILTERING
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


# ============================================================
# NORMALIZATION AND HYBRID
# ============================================================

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
# EVALUATION METRICS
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
# MAIN EVALUATION
# ============================================================

def main():
    print("========================================")
    print("MOVIE RECOMMENDATION ENGINE - V3")
    print("QUALITY-AWARE CONTENT + HYBRID")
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
                "Incorrect training graph. "
                "Evaluation cancelled."
            )

        movie_genres, user_ratings, movie_quality = (
            load_training_data(driver)
        )

        genre_idf = calculate_genre_idf(movie_genres)

        print(f"Evaluating {len(users)} users...")

        start = time.perf_counter()

        for index, user_id in enumerate(users, start=1):
            relevant = relevant_by_user[user_id]

            collaborative = collaborative_scores(
                driver,
                user_id,
            )

            content = content_based_v3(
                user_id,
                movie_genres,
                user_ratings,
                genre_idf,
                movie_quality,
            )

            hybrid = hybrid_scores(
                collaborative,
                content,
            )

            algorithms = {
                "Collaborative": collaborative,
                "Content-based V3": content,
                "Hybrid V3": hybrid,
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

            if index % 10 == 0 or index == len(users):
                print(
                    f"Evaluated {index}/{len(users)} users",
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
            avg_recommendations=(
                "recommendation_count", "mean"
            ),
        )
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    details_file = (
        OUTPUT_DIR / "evaluation_v3_details.csv"
    )
    summary_file = (
        OUTPUT_DIR / "evaluation_v3_summary.csv"
    )

    results_df.to_csv(details_file, index=False)
    summary.to_csv(summary_file, index=False)

    print("\n========== V3 EVALUATION RESULTS ==========")
    print(summary.round(4).to_string(index=False))
    print("==========================================")
    print(f"Evaluated users: {len(users)}")
    print(f"Execution time: {elapsed:.2f} seconds")
    print(f"Saved: {details_file}")
    print(f"Saved: {summary_file}")


if __name__ == "__main__":
    main()
