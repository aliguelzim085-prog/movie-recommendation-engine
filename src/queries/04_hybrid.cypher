
//
// PROJECT 24 - HYBRID RECOMMENDATIONS
// Collaborative + content-based (genres and tags)
// User 1
//

MATCH (target:User {userId: 1})

CALL (target) {

    // Collaborative filtering
    MATCH (target)-[r1:RATED]->(common:Movie)
    WHERE r1.rating >= 4.0

    MATCH (similar:User)-[r2:RATED]->(common)
    WHERE similar <> target AND r2.rating >= 4.0

    WITH target, similar,
         count(DISTINCT common) AS sharedLikes
    WHERE sharedLikes >= 3

    MATCH (similar)-[r3:RATED]->(candidate:Movie)
    WHERE r3.rating >= 4.0
      AND NOT EXISTS {
          MATCH (target)-[:RATED]->(candidate)
      }

    WITH candidate,
         sum(sharedLikes * r3.rating) AS score

    RETURN candidate,
           score AS collaborativeScore,
           0 AS genreScore,
           0 AS tagScore

    UNION ALL

    // Content-based: genres
    MATCH (target)-[r:RATED]->(liked:Movie)
    WHERE r.rating >= 4.0

    MATCH (liked)-[:IN_GENRE]->(g:Genre)
          <-[:IN_GENRE]-(candidate:Movie)

    WHERE NOT EXISTS {
        MATCH (target)-[:RATED]->(candidate)
    }

    WITH candidate, count(DISTINCT g) AS score

    RETURN candidate,
           0 AS collaborativeScore,
           score AS genreScore,
           0 AS tagScore

    UNION ALL

    // Content-based: tags
    MATCH (target)-[r:RATED]->(liked:Movie)
    WHERE r.rating >= 4.0

    MATCH (liked)-[:HAS_TAG]->(t:Tag)
          <-[:HAS_TAG]-(candidate:Movie)

    WHERE NOT EXISTS {
        MATCH (target)-[:RATED]->(candidate)
    }

    WITH candidate, count(DISTINCT t) AS score

    RETURN candidate,
           0 AS collaborativeScore,
           0 AS genreScore,
           score AS tagScore
}

WITH candidate,
     sum(collaborativeScore) AS collaborativeScore,
     sum(genreScore) AS sharedGenres,
     sum(tagScore) AS sharedTags

WITH candidate,
     collaborativeScore,
     sharedGenres,
     sharedTags,
     sharedGenres + 2 * sharedTags AS contentScore

WITH candidate,
     collaborativeScore,
     contentScore,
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
