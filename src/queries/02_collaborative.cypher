// Collaborative filtering for User 1

MATCH (target:User {userId: 1})-[r1:RATED]->(common:Movie)
WHERE r1.rating >= 4.0

MATCH (similar:User)-[r2:RATED]->(common)
WHERE similar <> target AND r2.rating >= 4.0

WITH target, similar, count(DISTINCT common) AS sharedLikes
WHERE sharedLikes >= 3

MATCH (similar)-[r3:RATED]->(recommended:Movie)
WHERE r3.rating >= 4.0
  AND NOT EXISTS {
    MATCH (target)-[:RATED]->(recommended)
  }

RETURN
    recommended.title AS movie,
    count(DISTINCT similar) AS similarUsers,
    sum(sharedLikes * r3.rating) AS score
ORDER BY score DESC, similarUsers DESC, movie
LIMIT 10;