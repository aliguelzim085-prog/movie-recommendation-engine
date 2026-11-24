from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"
OUTPUT = ROOT / "data" / "evaluation"

OUTPUT.mkdir(parents=True, exist_ok=True)

ratings = pd.read_csv(DATA / "ratings.csv")

train_parts = []
test_parts = []

for user_id, group in ratings.groupby("userId"):
    if len(group) < 5:
        train_parts.append(group)
        continue

    train, test = train_test_split(
        group,
        test_size=0.2,
        random_state=42,
    )

    train_parts.append(train)
    test_parts.append(test)

train_ratings = pd.concat(train_parts, ignore_index=True)
test_ratings = pd.concat(test_parts, ignore_index=True)

train_ratings.to_csv(OUTPUT / "train_ratings.csv", index=False)
test_ratings.to_csv(OUTPUT / "test_ratings.csv", index=False)

print("Train/test split completed!")
print(f"Training ratings: {len(train_ratings)}")
print(f"Test ratings: {len(test_ratings)}")
print(f"Total ratings: {len(ratings)}")
print(f"Training users: {train_ratings['userId'].nunique()}")
print(f"Test users: {test_ratings['userId'].nunique()}")