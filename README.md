# Movie Recommendation Engine

**NoSQL Databases — Project 24**

A graph-based movie recommendation system built with Neo4j, Cypher and Python using the MovieLens datasets.

## 1. Project Overview

This project implements and evaluates three movie recommendation approaches:

- Collaborative filtering based on users with similar movie preferences.
- Content-based filtering using shared movie genres and tags.
- Hybrid recommendations combining collaborative and content-based scores.

The system also provides graph-based explanations showing why movies are recommended.

## 2. Technologies

- Python 3.13
- Neo4j Enterprise 2026.10.2
- Cypher 5 / 25
- Neo4j Python Driver 6.4.1
- pandas
- python-dotenv
- Neo4j Desktop

The implementation uses a local Neo4j server. No distributed cluster is configured.

## 3. Datasets

### MovieLens latest-small

Used for development and testing of the recommendation queries.

The graph includes:

- 610 users
- 9,742 movies
- 19 genres
- 1,475 tags
- 100,836 rating relationships

This dataset supports collaborative recommendations, genre-based recommendations, tag-based recommendations and explanation paths.

### MovieLens 1M

Used for large-scale performance testing and recommendation evaluation.

The dataset includes:

- 6,040 users
- 3,883 movies
- 1,000,209 ratings

MovieLens 1M does not provide tags. Consequently, content-based evaluation on this dataset uses movie genres.

## 4. Graph Data Model

The principal node labels are:

- `User`
- `Movie`
- `Genre`
- `Tag`

The principal relationship types are:

- `RATED`
- `TAGGED`
- `IN_GENRE`
- `HAS_TAG`

Unique constraints are defined for user IDs, movie IDs, genre names and tag names.

An index on movie titles supports title-based searches.

## 5. Project Structure

```text
movie-recommendation-engine/
├── data/
│   ├── raw/
│   │   ├── ml-latest-small/
│   │   └── ml-1m/
│   ├── processed/
│   │   ├── ml-1m/
│   │   └── ml-1m-evaluation/
│   └── evaluation_1m/
├── reports/
│   └── screenshots/
├── src/
│   ├── database/
│   │   ├── test_connection.py
│   │   └── test_transactions.py
│   ├── ingestion/
│   │   ├── preprocess.py
│   │   ├── import_neo4j.py
│   │   ├── preprocess_1m.py
│   │   └── import_1m.py
│   ├── queries/
│   │   ├── 01_schema.cypher
│   │   ├── 02_collaborative.cypher
│   │   ├── 03_content_based.cypher
│   │   ├── 04_hybrid.cypher
│   │   ├── 05_explanations.cypher
│   │   └── 06_basic_queries.cypher
│   └── evaluation/
│       ├── split_data.py
│       ├── import_training.py
│       ├── evaluate.py
│       ├── split_1m.py
│       ├── import_training_1m.py
│       └── evaluate_1m.py
├── .env
├── .gitignore
├── requirements.txt
└── README.md
```

## 6. Installation

### Prerequisites

Install Python 3.13 and Neo4j Desktop.

Download the MovieLens datasets from:

https://grouplens.org/datasets/movielens/

### Create a Python virtual environment

```powershell
python -m venv .venv
```

Activate it in Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

### Configure Neo4j

Create a Neo4j instance in Neo4j Desktop.

Create a `.env` file in the project root and configure the connection credentials:

```dotenv
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=YOUR_PASSWORD

NEO4J_1M_URI=bolt://localhost:7687
NEO4J_1M_USER=neo4j
NEO4J_1M_PASSWORD=YOUR_PASSWORD

NEO4J_1M_EVAL_URI=bolt://localhost:7687
NEO4J_1M_EVAL_USER=neo4j
NEO4J_1M_EVAL_PASSWORD=YOUR_PASSWORD
```

Additional credentials may be required for the small-dataset evaluation instance.

**Important:** These variables refer to separate local Neo4j instances. Start the appropriate instance before running each script. Only one instance can use port 7687 at a time.

Never commit real passwords or the `.env` file to Git.

## 7. Data Preparation and Import

### MovieLens latest-small

Run the preprocessing script:

```powershell
python src/ingestion/preprocess.py
```

Import the processed data:

```powershell
python src/ingestion/import_neo4j.py
```

### MovieLens 1M

Prepare the dataset:

```powershell
python src/ingestion/preprocess_1m.py
```

Import the full graph into the corresponding Neo4j instance:

```powershell
python src/ingestion/import_1m.py
```

### MovieLens 1M evaluation

Generate the training and test split:

```powershell
python src/evaluation/split_1m.py
```

Import only the training ratings into the evaluation database:

```powershell
python src/evaluation/import_training_1m.py
```

The evaluation database contains 800,193 training ratings. The remaining 200,016 ratings are held out for testing.

## 8. Recommendation Queries

The main Cypher files are:

| File | Purpose |
|---|---|
| `02_collaborative.cypher` | Collaborative filtering |
| `03_content_based.cypher` | Genre- and tag-based recommendations |
| `04_hybrid.cypher` | Hybrid ranking |
| `05_explanations.cypher` | Hybrid recommendation explanations |
| `06_basic_queries.cypher` | Six analytical queries |

Together, these files implement ten query operations.

## 9. Evaluation Methodology

Ratings are split into training and test sets.

The recommendation algorithms use training data only. Hidden test ratings are used to measure recommendation quality.

A rating of at least 4.0 is considered relevant.

The following metrics are calculated:

- Precision@10
- Recall@10
- HitRate@10
- NDCG@10

Run the evaluation on 500 randomly sampled eligible users:

```powershell
python src/evaluation/evaluate_1m.py --max-users 500 --random-sample
```

The random seed is fixed to 42 for reproducibility.

### Evaluation Results — 500 Users

| Algorithm | Precision@10 | Recall@10 | HitRate@10 | NDCG@10 |
|---|---:|---:|---:|---:|
| Collaborative | 0.1614 | 0.1074 | 0.6520 | 0.1963 |
| Content-based | 0.0242 | 0.0188 | 0.1940 | 0.0267 |
| Hybrid | 0.1578 | 0.1056 | 0.6620 | 0.1953 |

Total execution time: approximately 2,040.58 seconds.

The hybrid algorithm achieves the highest HitRate@10, while collaborative filtering achieves slightly better precision, recall and NDCG.

The evaluation outputs are stored in `data/evaluation_1m/`.

## 10. Performance Evaluation

The project includes performance experiments on MovieLens 1M.

Experiments include:

- Dataset import time.
- Query execution profiling.
- Index-based movie lookup.
- Comparison with a scan-based lookup.
- Recommendation evaluation time.

The indexed movie lookup used 3 database hits, compared with 7,768 database hits for the scan-based alternative in the observed execution plans.

These measurements illustrate the effect of index usage. Execution times from individual runs are indicative rather than a controlled benchmark.

## 11. Transaction Tests

Neo4j transaction behavior was verified with Python.

Run:

```powershell
python src/database/test_transactions.py
```

The tests verify:

- ROLLBACK cancels uncommitted changes.
- COMMIT persists validated changes.
- Temporary test data is removed afterward.

Both tests passed successfully.

## 12. Distribution and Consistency

The current implementation uses one local Neo4j Enterprise server.

The architecture was inspected using:

```cypher
SHOW SERVERS;
```

```cypher
SHOW DATABASES;
```

The observed server hosts the `neo4j` and `system` databases with the primary role.

No multi-server replication or network-partition experiment was performed.

For a distributed deployment, Neo4j Enterprise supports clustered configurations. Quorum-based consensus provides consistency guarantees for committed writes, while network partitions may reduce write availability.

## 13. Limitations

- The current deployment is not a distributed cluster.
- MovieLens 1M does not include tags.
- Content-based recommendations rely on relatively limited movie metadata.
- Recommendation queries can be computationally expensive on larger graphs.
- The evaluation uses a fixed train/test split rather than temporal validation.
- No graphical user interface is included because it is optional for this project.

## 14. Conclusion

This project demonstrates how graph relationships can support collaborative, content-based and hybrid movie recommendations.

Neo4j and Cypher enable direct traversal of users, ratings, genres and tags, while graph paths provide interpretable explanations.

The implementation was evaluated on MovieLens latest-small and MovieLens 1M, including quantitative recommendation metrics, query profiling, index analysis and transaction tests.
