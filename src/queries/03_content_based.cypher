// Content-based recommendations for User 1

MATCH (u:User {userId: 1})-[r:RATED]->(liked:Movie)
WHERE r.rating >= 4.0

MATCH (liked)-[:IN_GENRE]->(g:Genre)<-[:IN_GENRE]-(candidate:Movie)
WHERE candidate <> liked
  AND NOT EXISTS {
    MATCH (u)-[:RATED]->(candidate)
  }

WITH candidate,
     count(DISTINCT liked) AS matchingLikedMovies,
     count(DISTINCT g) AS sharedGenres

RETURN
    candidate.title AS movie,
    matchingLikedMovies,
    sharedGenres,
    matchingLikedMovies + sharedGenres AS score
ORDER BY score DESC, movie
LIMIT 10;