
import csv
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    ROOT / "data" / "processed" / "ml-1m" / "ratings.csv"
)

OUTPUT_DIR = (
    ROOT / "data" / "processed" / "ml-1m-evaluation"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 42
TEST_RATIO = 0.20


def save_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "userId",
                "movieId",
                "rating",
                "timestamp"
            ]
        )

        writer.writeheader()
        writer.writerows(rows)


def main():
    random_generator = random.Random(RANDOM_SEED)

    ratings_by_user = defaultdict(list)

    with INPUT_FILE.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:
            ratings_by_user[int(row["userId"])].append(row)

    train = []
    test = []

    for user_id in sorted(ratings_by_user):
        ratings = ratings_by_user[user_id]

        random_generator.shuffle(ratings)

        test_count = max(
            1,
            round(len(ratings) * TEST_RATIO)
        )

        # Preserve at least one training rating.
        test_count = min(
            test_count,
            len(ratings) - 1
        )

        test.extend(ratings[:test_count])
        train.extend(ratings[test_count:])

    save_csv(OUTPUT_DIR / "train_ratings.csv", train)
    save_csv(OUTPUT_DIR / "test_ratings.csv", test)

    relevant_test = sum(
        float(row["rating"]) >= 4.0
        for row in test
    )

    print("=== MovieLens 1M evaluation split ===")
    print(f"Random seed: {RANDOM_SEED}")
    print(f"Users: {len(ratings_by_user):,}")
    print(f"Training ratings: {len(train):,}")
    print(f"Test ratings: {len(test):,}")
    print(f"Relevant test ratings (>= 4): {relevant_test:,}")
    print(f"Total: {len(train) + len(test):,}")


if __name__ == "__main__":
    main()
