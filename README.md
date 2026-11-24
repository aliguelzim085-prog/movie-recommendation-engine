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

- Python 3.13
- Neo4j Desktop
- Git
- Windows PowerShell

Clone the repository:

```powershell
git clone https://github.com/aliguelzim085-prog/movie-recommendation-engine.git
cd movie-recommendation-engine
```

### Create the Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

### Download MovieLens datasets

Download both datasets from:

https://grouplens.org/datasets/movielens/

Extract **MovieLens latest-small** into:

```text
data/raw/ml-latest-small/
    movies.csv
    ratings.csv
    tags.csv
    links.csv
```

Extract **MovieLens 1M** into:

```text
data/raw/ml-1m/
    movies.dat
    ratings.dat
    users.dat
    README
```

The raw and processed datasets are excluded from Git. They must be downloaded and prepared locally.

### Configure Neo4j Desktop

Create four independent local Neo4j instances:

| Instance | Purpose |
|---|---|
| `movie-recommendation-db` | Complete MovieLens latest-small graph |
| `movie-evaluation-db` | MovieLens latest-small training graph |
| `movie-1m-db` | Complete MovieLens 1M graph |
| `movie-1m-evaluation-db` | MovieLens 1M training graph |

These are independent databases, **not a replication cluster**.

All four instances use port `7687`. Start only the instance required by the current operation, and stop the others.

### Configure environment variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Replace each `CHANGE_ME` placeholder with the password of the corresponding Neo4j instance.

The configuration includes:

- `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` for the main Small database.
- `NEO4J_EVAL_PASSWORD` for the Small evaluation database.
- `NEO4J_1M_URI`, `NEO4J_1M_USER`, `NEO4J_1M_PASSWORD` for the main 1M database.
- `NEO4J_1M_EVAL_URI`, `NEO4J_1M_EVAL_USER`, `NEO4J_1M_EVAL_PASSWORD` for the 1M evaluation database.

The Small evaluation scripts use `bolt://127.0.0.1:7687`, user `neo4j`, database `neo4j`, and `NEO4J_EVAL_PASSWORD`.

Never commit `.env` or actual passwords.

## 7. Data Preparation and Import

Run the following commands from the project root.

### 7.1 MovieLens latest-small

Start `movie-recommendation-db` in Neo4j Desktop.

Preprocess the data:

```powershell
python src/ingestion/preprocess.py
```

Import the graph:

```powershell
python src/ingestion/import_neo4j.py
```

Verify connectivity:

```powershell
python src/database/test_connection.py
```

### 7.2 MovieLens 1M

Stop `movie-recommendation-db` and start `movie-1m-db`.

Preprocess the data:

```powershell
python src/ingestion/preprocess_1m.py
```

Import the complete graph:

```powershell
python src/ingestion/import_1m.py
```

### 7.3 MovieLens latest-small evaluation

Generate the training and test split:

```powershell
python src/evaluation/split_data.py
```

Stop the current Neo4j instance and start `movie-evaluation-db`.

Import only the training data:

```powershell
python src/evaluation/import_training.py
```

Run the evaluation:

```powershell
python src/evaluation/evaluate_v3.py
```

The test ratings must remain excluded from the training graph to prevent data leakage.

### 7.4 MovieLens 1M evaluation

Generate the reproducible 80/20 split using random seed 42:

```powershell
python src/evaluation/split_1m.py
```

Stop the current instance and start `movie-1m-evaluation-db`.

Import only the training ratings:

```powershell
python src/evaluation/import_training_1m.py
```

Run the evaluation on a random sample of 500 users:

```powershell
python src/evaluation/evaluate_1m.py --max-users 500 --random-sample
```

The split contains:

- 800,193 training ratings.
- 200,016 held-out test ratings.

The full 1M evaluation may take a substantial amount of time.

### Important notes

- Always start the correct Neo4j instance before running an import or evaluation.
- Do not run ingestion scripts against an existing validated database unless a rebuild is intended.
- Results can vary with hardware, Neo4j version, and runtime conditions.
- The repository includes evaluation results, but a complete clean-install reconstruction must be tested separately.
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
