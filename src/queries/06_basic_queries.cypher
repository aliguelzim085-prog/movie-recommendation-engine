// Q01 — Movies rated by User 1
MATCH (u:User {userId: 1})-[r:RATED]->(m:Movie)
RETURN m.title AS movie, r.rating AS rating
ORDER BY rating DESC
LIMIT 10;

// Q02 — Highest-rated movies (minimum 20 ratings)
MATCH (m:Movie)<-[r:RATED]-(:User)
WITH m, count(r) AS ratingCount, avg(r.rating) AS avgRating
WHERE ratingCount >= 20
RETURN m.title AS movie, ratingCount,
       round(avgRating, 2) AS averageRating
ORDER BY averageRating DESC, ratingCount DESC
LIMIT 10;

// Q03 — Most-rated movies
MATCH (m:Movie)<-[r:RATED]-(:User)
RETURN m.title AS movie, count(r) AS ratingCount
ORDER BY ratingCount DESC
LIMIT 10;

// Q04 — Movies by genre
MATCH (m:Movie)-[:IN_GENRE]->(g:Genre {name: 'Action'})
RETURN m.title AS movie
ORDER BY movie
LIMIT 20;

// Q05 — Most active users
MATCH (u:User)-[r:RATED]->(:Movie)
RETURN u.userId AS userId, count(r) AS totalRatings
ORDER BY totalRatings DESC
LIMIT 10;

// Q06 — Most common tags
MATCH (m:Movie)-[:HAS_TAG]->(t:Tag)
RETURN t.name AS tag, count(DISTINCT m) AS movieCount
ORDER BY movieCount DESC
LIMIT 10;