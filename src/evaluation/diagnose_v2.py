
from evaluate_v2 import (
    GraphDatabase,
    EVAL_URI,
    EVAL_USER,
    EVAL_PASSWORD,
    EVAL_DATABASE,
    load_training_data,
    calculate_genre_idf,
    content_based_v2,
)

USER_ID = 1

with GraphDatabase.driver(
    EVAL_URI,
    auth=(EVAL_USER, EVAL_PASSWORD),
) as driver:

    driver.verify_connectivity()

    movie_genres, user_ratings = load_training_data(driver)
    genre_idf = calculate_genre_idf(movie_genres)

    scores = content_based_v2(
        USER_ID,
        movie_genres,
        user_ratings,
        genre_idf,
    )

    top_movies = list(scores.items())[:10]

    print(f"\nTop 10 content-based V2 movies for user {USER_ID}:\n")

    for movie_id, score in top_movies:
        records, _, _ = driver.execute_query(
            """
            MATCH (m:Movie {movieId: $movie_id})
            OPTIONAL MATCH (:User)-[r:RATED]->(m)
            RETURN m.title AS title,
                   count(r) AS ratingCount,
                   avg(r.rating) AS averageRating
            """,
            movie_id=movie_id,
            database_=EVAL_DATABASE,
        )

        row = records[0]

        print(
            f"Movie: {row['title']}\n"
            f"Score: {score:.4f}\n"
            f"Training ratings: {row['ratingCount']}\n"
            f"Average rating: {row['averageRating']}\n"
        )
