import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

uri = os.environ["NEO4J_URI"]
user = os.environ["NEO4J_USER"]
password = os.environ["NEO4J_PASSWORD"]
database = os.getenv("NEO4J_DATABASE", "neo4j")

with GraphDatabase.driver(uri, auth=(user, password)) as driver:
    driver.verify_connectivity()

    records, summary, keys = driver.execute_query(
        "RETURN 'Python connected to Neo4j!' AS message",
        database_=database,
    )

    print(records[0]["message"])