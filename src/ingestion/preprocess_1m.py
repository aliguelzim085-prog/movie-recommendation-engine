
from pathlib import Path
import csv

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "ml-1m"
OUTPUT_DIR = ROOT / "data" / "processed" / "ml-1m"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_dat(filename, expected_fields):
    path = RAW_DIR / filename

    with path.open("r", encoding="latin-1") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.rstrip("\r\n")

            if not line:
                continue

            fields = line.split("::")

            if len(fields) != expected_fields:
                raise ValueError(
                    f"{filename}, ligne {line_number}: "
                    f"{len(fields)} champs au lieu de {expected_fields}"
                )

            yield fields


def write_csv(filename, header, rows):
    path = OUTPUT_DIR / filename

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)

    print(f"[OK] {path.relative_to(ROOT)}")


def preprocess_movies():
    movies = []
    movie_genres = []
    genres = set()

    for movie_id, title, genre_list in read_dat("movies.dat", 3):
        movies.append((int(movie_id), title))

        for genre in genre_list.split("|"):
            genre = genre.strip()

            if not genre or genre == "(no genres listed)":
                continue

            genres.add(genre)
            movie_genres.append((int(movie_id), genre))

    write_csv("movies.csv", ["movieId", "title"], movies)
    write_csv("genres.csv", ["name"], [(g,) for g in sorted(genres)])
    write_csv(
        "movie_genres.csv",
        ["movieId", "genre"],
        movie_genres
    )

    return len(movies), len(genres), len(movie_genres)


def preprocess_users():
    users = []

    for user_id, gender, age, occupation, zip_code in read_dat(
        "users.dat", 5
    ):
        users.append((int(user_id),))

    write_csv("users.csv", ["userId"], users)

    return len(users)


def preprocess_ratings():
    path = OUTPUT_DIR / "ratings.csv"
    count = 0

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["userId", "movieId", "rating", "timestamp"])

        for user_id, movie_id, rating, timestamp in read_dat(
            "ratings.dat", 4
        ):
            writer.writerow([
                int(user_id),
                int(movie_id),
                float(rating),
                int(timestamp)
            ])
            count += 1

    print(f"[OK] {path.relative_to(ROOT)}")

    return count


def main():
    print("=== MovieLens 1M preprocessing ===")

    movie_count, genre_count, relation_count = preprocess_movies()
    user_count = preprocess_users()
    rating_count = preprocess_ratings()

    print("\n=== Summary ===")
    print(f"Users: {user_count}")
    print(f"Movies: {movie_count}")
    print(f"Genres: {genre_count}")
    print(f"Movie-genre relationships: {relation_count}")
    print(f"Ratings: {rating_count}")


if __name__ == "__main__":
    main()
