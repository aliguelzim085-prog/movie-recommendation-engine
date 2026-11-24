
"""
PROJECT 24 - MOVIE RECOMMENDATION ENGINE
Neo4j ACID Transaction Tests

Tests:
1. ROLLBACK - Verify that cancelled changes are not saved.
2. COMMIT - Verify that committed changes are persisted.
3. CLEANUP - Remove temporary test data.

Database: Neo4j
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


# ============================================================
# 1. CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=ROOT / ".env")

URI = os.environ["NEO4J_URI"]
USER = os.environ["NEO4J_USER"]
PASSWORD = os.environ["NEO4J_PASSWORD"]

DATABASE = "neo4j"

ROLLBACK_TEST_ID = "rollback_test_01"
COMMIT_TEST_ID = "commit_test_01"


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def count_test_nodes(session, test_id):
    result = session.run(
        """
        MATCH (n:TransactionTest {testId: $test_id})
        RETURN count(n) AS total
        """,
        test_id=test_id
    )

    return result.single()["total"]


def cleanup_test_node(session, test_id):
    result = session.run(
        """
        MATCH (n:TransactionTest {testId: $test_id})
        DELETE n
        RETURN count(n) AS deleted
        """,
        test_id=test_id
    )

    return result.single()["deleted"]


# ============================================================
# 3. ROLLBACK TEST
# ============================================================

def test_rollback(driver):

    print("\n========== ROLLBACK TEST ==========")

    with driver.session(database=DATABASE) as session:

        before = count_test_nodes(session, ROLLBACK_TEST_ID)
        print(f"Nodes before: {before}")

        if before != 0:
            raise RuntimeError(
                "Rollback test node already exists. "
                "Test stopped to avoid ambiguous results."
            )

        tx = session.begin_transaction()

        try:
            tx.run(
                """
                CREATE (:TransactionTest {
                    testId: $test_id,
                    description: 'ACID rollback verification'
                })
                """,
                test_id=ROLLBACK_TEST_ID
            ).consume()

            inside = tx.run(
                """
                MATCH (n:TransactionTest {testId: $test_id})
                RETURN count(n) AS total
                """,
                test_id=ROLLBACK_TEST_ID
            ).single()["total"]

            print(f"Nodes inside transaction: {inside}")

        finally:
            tx.rollback()
            print("ROLLBACK executed")

        after = count_test_nodes(session, ROLLBACK_TEST_ID)
        print(f"Nodes after rollback: {after}")

        success = before == 0 and inside == 1 and after == 0

        if success:
            print("SUCCESS: ROLLBACK verified")
        else:
            print("FAILURE: ROLLBACK verification failed")

        return success


# ============================================================
# 4. COMMIT TEST
# ============================================================

def test_commit(driver):

    print("\n========== COMMIT TEST ==========")

    with driver.session(database=DATABASE) as session:

        before = count_test_nodes(session, COMMIT_TEST_ID)
        print(f"Nodes before: {before}")

        if before != 0:
            raise RuntimeError(
                "Commit test node already exists. "
                "Test stopped to avoid modifying existing data."
            )

        tx = session.begin_transaction()

        try:
            tx.run(
                """
                CREATE (:TransactionTest {
                    testId: $test_id,
                    description: 'ACID commit verification'
                })
                """,
                test_id=COMMIT_TEST_ID
            ).consume()

            tx.commit()
            print("COMMIT executed")

        except Exception:
            tx.rollback()
            raise

        after = count_test_nodes(session, COMMIT_TEST_ID)
        print(f"Nodes after commit: {after}")

        success = before == 0 and after == 1

        if success:
            print("SUCCESS: COMMIT verified")
        else:
            print("FAILURE: COMMIT verification failed")

        # Cleanup temporary test data
        deleted = cleanup_test_node(session, COMMIT_TEST_ID)
        remaining = count_test_nodes(session, COMMIT_TEST_ID)

        print(f"Temporary nodes deleted: {deleted}")
        print(f"Nodes after cleanup: {remaining}")

        if deleted != 1 or remaining != 0:
            raise RuntimeError("Commit test cleanup failed.")

        return success


# ============================================================
# 5. MAIN
# ============================================================

def main():

    print("=" * 55)
    print("PROJECT 24 - NEO4J ACID TRANSACTION VERIFICATION")
    print("=" * 55)

    driver = GraphDatabase.driver(
        URI,
        auth=(USER, PASSWORD)
    )

    try:
        driver.verify_connectivity()
        print("Neo4j connection: SUCCESS")

        rollback_success = test_rollback(driver)
        commit_success = test_commit(driver)

        print("\n========== FINAL RESULTS ==========")

        print(
            "ROLLBACK:",
            "PASS" if rollback_success else "FAIL"
        )

        print(
            "COMMIT:",
            "PASS" if commit_success else "FAIL"
        )

        if rollback_success and commit_success:
            print("\nSUCCESS: Transaction tests passed.")
        else:
            raise RuntimeError(
                "One or more transaction tests failed."
            )

    finally:
        driver.close()


if __name__ == "__main__":
    main()
