
//
// PROJECT 24 - HYBRID RECOMMENDATION EXPLANATIONS
//
// Dataset: MovieLens latest-small
// User: 1
//
// Same scoring and ranking as 04_hybrid.cypher.
//
// Explanations:
// 1. Collaborative paths
// 2. Shared genres
// 3. Shared tags
//

// ============================================================
// 1. HYBRID RECOMMENDATION GENERATION
// ============================================================

MATCH (target:User {userId: 1})

CALL (target) {

    // Collaborative filtering
    MATCH (target)-[r1:RATED]->(common:Movie)
    WHERE r1.rating >= 4.0

    MATCH (similar:User)-[r2:RATED]->(common)
    WHERE similar <> target
      AND r2.rating >= 4.0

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

    WITH candidate,
         count(DISTINCT g) AS score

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

    WITH candidate,
         count(DISTINCT t) AS score

    RETURN candidate,
           0 AS collaborativeScore,
           0 AS genreScore,
           score AS tagScore
}

WITH target, candidate,
     sum(collaborativeScore) AS collaborativeScore,
     sum(genreScore) AS sharedGenres,
     sum(tagScore) AS sharedTags

WITH target, candidate,
     collaborativeScore,
     sharedGenres,
     sharedTags,
     sharedGenres + 2 * sharedTags AS contentScore

WITH target, candidate,
     collaborativeScore,
     contentScore,
     0.7 * collaborativeScore / (collaborativeScore + 1000.0)
     + 0.3 * contentScore / (contentScore + 100.0)
       AS hybridScore

// Select exactly the same top 10 as 04_hybrid.cypher
WITH target, candidate,
     collaborativeScore,
     contentScore,
     hybridScore

ORDER BY hybridScore DESC, candidate.title
LIMIT 10


// ============================================================
// 2. COLLABORATIVE EXPLANATION PATHS
// ============================================================

CALL (target, candidate) {

    OPTIONAL MATCH
        (target)-[r1:RATED]->(liked:Movie)
        <-[r2:RATED]-(similar:User)
        -[r3:RATED]->(candidate)

    WHERE r1.rating >= 4.0
      AND r2.rating >= 4.0
      AND r3.rating >= 4.0
      AND similar <> target

    WITH DISTINCT
         similar.userId AS similarUser,
         liked.title AS likedMovie

    WHERE similarUser IS NOT NULL

    ORDER BY similarUser, likedMovie
    LIMIT 5

    RETURN collect({
        similarUser: similarUser,
        likedMovie: likedMovie
    }) AS collaborativeExplanations
}


// ============================================================
// 3. SHARED GENRE EXPLANATIONS
// ============================================================

CALL (target, candidate) {

    OPTIONAL MATCH
        (target)-[r:RATED]->(liked:Movie)
        -[:IN_GENRE]->(g:Genre)
        <-[:IN_GENRE]-(candidate)

    WHERE r.rating >= 4.0

    WITH DISTINCT g.name AS genre
    WHERE genre IS NOT NULL
    ORDER BY genre

    RETURN collect(genre) AS sharedGenres
}


// ============================================================
// 4. SHARED TAG EXPLANATIONS
// ============================================================

CALL (target, candidate) {

    OPTIONAL MATCH
        (target)-[r:RATED]->(liked:Movie)
        -[:HAS_TAG]->(t:Tag)
        <-[:HAS_TAG]-(candidate)

    WHERE r.rating >= 4.0

    WITH DISTINCT t.name AS tag
    WHERE tag IS NOT NULL
    ORDER BY tag

    RETURN collect(tag) AS sharedTags
}


// ============================================================
// 5. FINAL RESULTS
// ============================================================

RETURN
    candidate.movieId AS movieId,
    candidate.title AS recommendedMovie,
    round(collaborativeScore, 2) AS collaborativeScore,
    contentScore,
    round(hybridScore, 4) AS hybridScore,
    collaborativeExplanations,
    sharedGenres,
    sharedTags

ORDER BY hybridScore DESC, recommendedMovie;
