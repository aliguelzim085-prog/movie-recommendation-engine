from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "ml-latest-small"
OUTPUT = ROOT / "data" / "processed"

OUTPUT.mkdir(parents=True, exist_ok=True)

# Load MovieLens data
movies = pd.read_csv(RAW / "movies.csv")
ratings = pd.read_csv(RAW / "ratings.csv")
tags = pd.read_csv(RAW / "tags.csv")

# Clean movies
movies = movies.dropna(subset=["movieId", "title"])
movies = movies.drop_duplicates(subset=["movieId"])

# Clean ratings
ratings = ratings.dropna(
    subset=["userId", "movieId", "rating", "timestamp"]
)
ratings = ratings.drop_duplicates(
    subset=["userId", "movieId"], keep="last"
)
ratings = ratings[ratings["rating"].between(0.5, 5.0)]
ratings = ratings[
    ratings["movieId"].isin(movies["movieId"])
]

# Clean tags
tags = tags.dropna(subset=["userId", "movieId", "tag"])
tags["tag"] = tags["tag"].str.strip().str.lower()
tags = tags[tags["tag"] != ""]
tags = tags[tags["movieId"].isin(movies["movieId"])]
tags = tags.drop_duplicates()

# Extract genres
movie_genres = movies[["movieId", "genres"]].copy()
movie_genres["genres"] = movie_genres["genres"].fillna("")
movie_genres["genres"] = movie_genres["genres"].str.split("|")
movie_genres = movie_genres.explode("genres")
movie_genres = movie_genres.rename(
    columns={"genres": "genre"}
)
movie_genres = movie_genres[
    ~movie_genres["genre"].isin(["", "(no genres listed)"])
]

# Save processed files
movies.to_csv(OUTPUT / "movies.csv", index=False)
ratings.to_csv(OUTPUT / "ratings.csv", index=False)
tags.to_csv(OUTPUT / "tags.csv", index=False)
movie_genres.to_csv(
    OUTPUT / "movie_genres.csv", index=False
)

print("Preprocessing completed!")
print(f"Movies: {len(movies)}")
print(f"Ratings: {len(ratings)}")
print(f"Tags: {len(tags)}")
print(f"Movie-genre relationships: {len(movie_genres)}")