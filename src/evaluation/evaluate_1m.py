
import random
import os
import math
import time
import argparse
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=ROOT / ".env")

EVAL_URI = os.environ["NEO4J_1M_EVAL_URI"]
EVAL_USER = os.environ["NEO4J_1M_EVAL_USER"]
EVAL_PASSWORD = os.environ["NEO4J_1M_EVAL_PASSWORD"]
EVAL_DATABASE = "neo4j"

TEST_FILE = (
    ROOT / "data" / "processed"
    / "ml-1m-evaluation" / "test_ratings.csv"
)

OUTPUT_DIR = ROOT / "data" / "evaluation_1m"

K = 10
RELEVANCE_THRESHOLD = 4.0
CANDIDATE_LIMIT = 100
EXPECTED_TRAIN_RATINGS = 800193
RANDOM_SEED = 42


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
ORDER BY score DESC, movieId
LIMIT $limit
"""


# ============================================================
# CONTENT-BASED FILTERING
# MovieLens 1M does not contain tags.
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
ORDER BY score DESC, movieId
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


def top_k(scores):
    return [
        movie_id
        for movie_id, _ in sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )[:K]
    ]


def normalize_scores(scores):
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
        int(movie_id in relevant_movies)
        for movie_id in recommendations[:K]
    ]

    hit_count = sum(hits)

    precision = hit_count / K
    recall = hit_count / len(relevant_movies)
    hit_rate = float(hit_count > 0)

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
# USER SELECTION
# ============================================================

def select_users(eligible_users, max_users, random_sample):
    users = sorted(eligible_users)

    if random_sample:
        rng = random.Random(RANDOM_SEED)

        if max_users > 0:
            sample_size = min(max_users, len(users))
            users = sorted(
                rng.sample(users, sample_size)
            )
        else:
            rng.shuffle(users)

    elif max_users > 0:
        users = users[:max_users]

    return users


# ============================================================
# MAIN EVALUATION
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Evaluate MovieLens 1M recommendations"
    )

    parser.add_argument(
        "--max-users",
        type=int,
        default=10,
        help="Number of users; 0 means all eligible users"
    )

    parser.add_argument(
        "--random-sample",
        action="store_true",
        help="Select users randomly with seed 42"
    )

    args = parser.parse_args()

    if args.max_users < 0:
        parser.error("--max-users must be >= 0")

    print("========================================")
    print("MOVIELENS 1M RECOMMENDATION EVALUATION")
    print("========================================")

    if not TEST_FILE.exists():
        raise FileNotFoundError(
            f"Test file not found: {TEST_FILE}"
        )

    test_df = pd.read_csv(TEST_FILE)

    relevant_df = test_df[
        test_df["rating"] >= RELEVANCE_THRESHOLD
    ]

    relevant_by_user = {
        int(user_id): set(group["movieId"].astype(int))
        for user_id, group in relevant_df.groupby("userId")
    }

    users = select_users(
        eligible_users=relevant_by_user.keys(),
        max_users=args.max_users,
        random_sample=args.random_sample,
    )

    if not users:
        raise RuntimeError(
            "No eligible users found for evaluation."
        )

    print(f"Eligible users: {len(relevant_by_user)}")
    print(f"Selected users: {len(users)}")
    print(f"Top-K: {K}")

    if args.random_sample:
        print(f"Sampling: RANDOM (seed={RANDOM_SEED})")
    else:
        print("Sampling: FIRST USER IDs")

    print()

    results = []

    with GraphDatabase.driver(
        EVAL_URI,
        auth=(EVAL_USER, EVAL_PASSWORD),
    ) as driver:

        driver.verify_connectivity()
        print("Connected to evaluation database.")

        # Ensure that the database contains training ratings only.
        records, _, _ = driver.execute_query(
            """
            MATCH ()-[r:RATED]->()
            RETURN count(r) AS ratingCount
            """,
            database_=EVAL_DATABASE,
        )

        rating_count = records[0]["ratingCount"]

        if rating_count != EXPECTED_TRAIN_RATINGS:
            raise RuntimeError(
                f"Expected {EXPECTED_TRAIN_RATINGS} "
                f"training ratings, found {rating_count}. "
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

            hybrid = hybrid_scores(
                collaborative,
                content,
            )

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

    # ========================================================
    # RESULTS
    # ========================================================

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

    suffix = (
        "all"
        if args.max_users == 0
        else str(args.max_users)
    )

    if args.random_sample:
        suffix += f"_random{RANDOM_SEED}"

    details_path = (
        OUTPUT_DIR / f"evaluation_details_{suffix}.csv"
    )

    summary_path = (
        OUTPUT_DIR / f"evaluation_summary_{suffix}.csv"
    )

    results_df.to_csv(
        details_path,
        index=False,
    )

    summary.to_csv(
        summary_path,
        index=False,
    )

    print("\n========== EVALUATION RESULTS ==========")
    print(summary.round(4).to_string(index=False))
    print("========================================")
    print(f"Evaluated users: {len(users)}")
    print(f"Execution time: {elapsed:.2f} seconds")
    print(f"Details saved to: {details_path}")
    print(f"Summary saved to: {summary_path}")


if __name__ == "__main__":
    main()
