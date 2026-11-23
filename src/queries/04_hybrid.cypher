// Hybrid recommendations for User 1

MATCH (target:User {userId: 1})-[r1:RATED]->(common:Movie)
WHERE r1.rating >= 4.0

MATCH (similar:User)-[r2:RATED]->(common)
WHERE similar <> target AND r2.rating >= 4.0

WITH target, similar, count(DISTINCT common) AS sharedLikes
WHERE sharedLikes >= 3

MATCH (similar)-[r3:RATED]->(candidate:Movie)
WHERE r3.rating >= 4.0
  AND NOT EXISTS {
    MATCH (target)-[:RATED]->(candidate)
  }

WITH target, candidate,
     sum(sharedLikes * r3.rating) AS collaborativeScore

MATCH (target)-[r4:RATED]->(liked:Movie)
WHERE r4.rating >= 4.0

MATCH (liked)-[:IN_GENRE]->(g:Genre)<-[:IN_GENRE]-(candidate)

WITH candidate, collaborativeScore,
     count(DISTINCT liked) + count(DISTINCT g) AS contentScore

WITH candidate, collaborativeScore, contentScore,
     0.7 * collaborativeScore / (collaborativeScore + 1000.0)
     + 0.3 * contentScore / (contentScore + 100.0)
     AS hybridScore

RETURN
    candidate.title AS movie,
    round(collaborativeScore, 2) AS collaborativeScore,
    contentScore,
    round(hybridScore, 4) AS hybridScore
ORDER BY hybridScore DESC, movie
LIMIT 10;