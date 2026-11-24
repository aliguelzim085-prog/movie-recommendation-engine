
//
// PROJECT 24 - CONTENT-BASED RECOMMENDATIONS
// Shared genres + shared tags
// Optimized version
//

MATCH (target:User {userId: 1})

CALL (target) {
    // Genre-based scores
    MATCH (target)-[r:RATED]->(liked:Movie)
    WHERE r.rating >= 4.0

    MATCH (liked)-[:IN_GENRE]->(g:Genre)
          <-[:IN_GENRE]-(candidate:Movie)

    WHERE NOT EXISTS {
        MATCH (target)-[:RATED]->(candidate)
    }

    WITH candidate, count(DISTINCT g) AS score

    RETURN candidate, score AS genreScore, 0 AS tagScore

    UNION ALL

    // Tag-based scores
    MATCH (target)-[r:RATED]->(liked:Movie)
    WHERE r.rating >= 4.0

    MATCH (liked)-[:HAS_TAG]->(t:Tag)
          <-[:HAS_TAG]-(candidate:Movie)

    WHERE NOT EXISTS {
        MATCH (target)-[:RATED]->(candidate)
    }

    WITH candidate, count(DISTINCT t) AS score

    RETURN candidate, 0 AS genreScore, score AS tagScore
}

WITH candidate,
     sum(genreScore) AS sharedGenres,
     sum(tagScore) AS sharedTags

WITH candidate, sharedGenres, sharedTags,
     sharedGenres + 2 * sharedTags AS contentScore

RETURN
    candidate.title AS movie,
    sharedGenres,
    sharedTags,
    contentScore

ORDER BY contentScore DESC, movie
LIMIT 10;
