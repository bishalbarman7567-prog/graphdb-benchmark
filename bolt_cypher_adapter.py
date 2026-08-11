"""
CognoDB, Neo4j AuraDB, and Memgraph all speak openCypher over Bolt and work
with the official `neo4j` driver, so one adapter implementation covers all
three — only the connection details and display name differ per instance.

Any Cypher dialect quirks a given platform has should be handled here with
a documented branch (see NOTE comments) rather than silently working around
them, per the assignment's "record every caveat honestly" requirement.
"""
from neo4j import GraphDatabase

from common.adapter_base import GraphAdapter

BATCH_SIZE = 2000


class BoltCypherAdapter(GraphAdapter):
    def __init__(self, name: str, uri: str, user: str, password: str):
        self.name = name
        self.uri = uri
        self.user = user
        self.password = password
        self.driver = None

    def connect(self) -> None:
        self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
        self.driver.verify_connectivity()

    def close(self) -> None:
        if self.driver:
            self.driver.close()

    def clear(self) -> None:
        with self.driver.session() as s:
            s.run("MATCH (n) DETACH DELETE n")

    def create_indexes(self) -> None:
        with self.driver.session() as s:
            # IF NOT EXISTS is supported by Neo4j/Memgraph/CognoDB's Cypher dialect.
            s.run("CREATE INDEX author_id_index IF NOT EXISTS FOR (a:Author) ON (a.id)")

    def load_nodes(self, node_ids: list[int]) -> None:
        with self.driver.session() as s:
            for i in range(0, len(node_ids), BATCH_SIZE):
                batch = node_ids[i : i + BATCH_SIZE]
                s.run(
                    "UNWIND $ids AS id CREATE (:Author {id: id})",
                    ids=batch,
                )

    def load_edges(self, edges: list[tuple[int, int]]) -> None:
        with self.driver.session() as s:
            for i in range(0, len(edges), BATCH_SIZE):
                batch = [{"src": src, "dst": dst} for src, dst in edges[i : i + BATCH_SIZE]]
                s.run(
                    "UNWIND $rows AS row "
                    "MATCH (a:Author {id: row.src}), (b:Author {id: row.dst}) "
                    "CREATE (a)-[:COAUTHOR]->(b)",
                    rows=batch,
                )

    def one_hop(self, node_id: int) -> int:
        with self.driver.session() as s:
            r = s.run(
                "MATCH (a:Author {id: $id})-[:COAUTHOR]-(n) RETURN count(DISTINCT n) AS c",
                id=node_id,
            )
            return r.single()["c"]

    def two_hop(self, node_id: int) -> int:
        with self.driver.session() as s:
            r = s.run(
                "MATCH (a:Author {id: $id})-[:COAUTHOR*2]-(n) WHERE n.id <> $id "
                "RETURN count(DISTINCT n) AS c",
                id=node_id,
            )
            return r.single()["c"]

    def three_hop(self, node_id: int) -> int:
        with self.driver.session() as s:
            r = s.run(
                "MATCH (a:Author {id: $id})-[:COAUTHOR*3]-(n) WHERE n.id <> $id "
                "RETURN count(DISTINCT n) AS c",
                id=node_id,
            )
            return r.single()["c"]

    def point_lookup(self, node_id: int) -> dict:
        with self.driver.session() as s:
            r = s.run("MATCH (a:Author {id: $id}) RETURN a.id AS id", id=node_id)
            record = r.single()
            return {"id": record["id"]} if record else {}

    def indexed_lookup(self, node_id: int) -> list:
        with self.driver.session() as s:
            r = s.run(
                "MATCH (a:Author {id: $id})-[:COAUTHOR]-(n) RETURN n.id AS id",
                id=node_id,
            )
            return [rec["id"] for rec in r]

    def aggregation(self) -> int:
        with self.driver.session() as s:
            r = s.run("MATCH ()-[r:COAUTHOR]->() RETURN count(r) AS c")
            return r.single()["c"]

    def mixed_read(self, node_id: int) -> int:
        return self.one_hop(node_id)

    def mixed_write(self, node_id: int, target_id: int) -> None:
        with self.driver.session() as s:
            s.run(
                "MATCH (a:Author {id: $src}), (b:Author {id: $dst}) "
                "CREATE (a)-[:COAUTHOR_TMP]->(b)",
                src=node_id,
                dst=target_id,
            )
            s.run(
                "MATCH (a:Author {id: $src})-[r:COAUTHOR_TMP]->(b:Author {id: $dst}) DELETE r",
                src=node_id,
                dst=target_id,
            )
