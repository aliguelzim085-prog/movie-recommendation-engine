// Explain a recommendation for User 1

MATCH (target:User {userId: 1})-[r1:RATED]->(liked:Movie)
WHERE r1.rating >= 4.0

MATCH (similar:User)-[r2:RATED]->(liked)
WHERE similar <> target AND r2.rating >= 4.0

MATCH (similar)-[r3:RATED]->(recommended:Movie)
WHERE recommended.title = 'Shrek (2001)'
  AND r3.rating >= 4.0
  AND NOT EXISTS {
    MATCH (target)-[:RATED]->(recommended)
  }

RETURN
    liked.title AS movieYouLiked,
    similar.userId AS similarUser,
    r2.rating AS similarUserRatingForLikedMovie,
    recommended.title AS recommendedMovie,
    r3.rating AS similarUserRatingForRecommendation
ORDER BY r3.rating DESC, movieYouLiked
LIMIT 10;