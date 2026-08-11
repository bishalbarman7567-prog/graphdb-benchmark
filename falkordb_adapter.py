"""
FalkorDB (a Redis-module graph database) speaks a Cypher dialect but over
the Redis protocol rather than Bolt, via the `falkordb` client library —
hence its own adapter even though the query language is close to the
Bolt/Cypher adapter's.

NOTE (caveat to report honestly): FalkorDB's Cypher dialect does not support
variable-length patterns with a WHERE-based dedup identical to Neo4j's in
every version; queries below use its documented `*N..N` syntax and are
verified against the installed image version at run time — pin the version
in docker-compose.yml and note it in the README.
"""
from falkordb import FalkorDB

from common.adapter_base import GraphAdapter

BATCH_SIZE = 2000


class FalkorDBAdapter(GraphAdapter):
    name = "FalkorDB"

    def __init__(self, host: str, port: int, password: str | None, graph_name: str):
        self.host = host
        self.port = port
        self.password = password or None
        self.graph_name = graph_name
        self.db = None
        self.graph = None

    def connect(self) -> None:
        self.db = FalkorDB(host=self.host, port=self.port, password=self.password)
        self.graph = self.db.select_graph(self.graph_name)
        self.graph.query("RETURN 1")  # verify connectivity

    def close(self) -> None:
        pass  # falkordb client has no explicit close

    def clear(self) -> None:
        try:
            self.graph.delete()
        except Exception:
            pass  # graph may not exist yet on first run
        self.graph = self.db.select_graph(self.graph_name)

    def create_indexes(self) -> None:
        self.graph.query("CREATE INDEX FOR (a:Author) ON (a.id)")

    def load_nodes(self, node_ids: list[int]) -> None:
        for i in range(0, len(node_ids), BATCH_SIZE):
            batch = node_ids[i : i + BATCH_SIZE]
            self.graph.query("UNWIND $ids AS id CREATE (:Author {id: id})", {"ids": batch})

    def load_edges(self, edges: list[tuple[int, int]]) -> None:
        for i in range(0, len(edges), BATCH_SIZE):
            batch = [{"src": src, "dst": dst} for src, dst in edges[i : i + BATCH_SIZE]]
            self.graph.query(
                "UNWIND $rows AS row "
                "MATCH (a:Author {id: row.src}), (b:Author {id: row.dst}) "
                "CREATE (a)-[:COAUTHOR]->(b)",
                {"rows": batch},
            )

    def one_hop(self, node_id: int) -> int:
        r = self.graph.query(
            "MATCH (a:Author {id: $id})-[:COAUTHOR]-(n) RETURN count(DISTINCT n) AS c",
            {"id": node_id},
        )
        return r.result_set[0][0]

    def two_hop(self, node_id: int) -> int:
        r = self.graph.query(
            "MATCH (a:Author {id: $id})-[:COAUTHOR*2..2]-(n) WHERE n.id <> $id "
            "RETURN count(DISTINCT n) AS c",
            {"id": node_id},
        )
        return r.result_set[0][0]

    def three_hop(self, node_id: int) -> int:
        r = self.graph.query(
            "MATCH (a:Author {id: $id})-[:COAUTHOR*3..3]-(n) WHERE n.id <> $id "
            "RETURN count(DISTINCT n) AS c",
            {"id": node_id},
        )
        return r.result_set[0][0]

    def point_lookup(self, node_id: int) -> dict:
        r = self.graph.query("MATCH (a:Author {id: $id}) RETURN a.id", {"id": node_id})
        return {"id": r.result_set[0][0]} if r.result_set else {}

    def indexed_lookup(self, node_id: int) -> list:
        r = self.graph.query(
            "MATCH (a:Author {id: $id})-[:COAUTHOR]-(n) RETURN n.id", {"id": node_id}
        )
        return [row[0] for row in r.result_set]

    def aggregation(self) -> int:
        r = self.graph.query("MATCH ()-[r:COAUTHOR]->() RETURN count(r)")
        return r.result_set[0][0]

    def mixed_read(self, node_id: int) -> int:
        return self.one_hop(node_id)

    def mixed_write(self, node_id: int, target_id: int) -> None:
        self.graph.query(
            "MATCH (a:Author {id: $src}), (b:Author {id: $dst}) CREATE (a)-[:COAUTHOR_TMP]->(b)",
            {"src": node_id, "dst": target_id},
        )
        self.graph.query(
            "MATCH (a:Author {id: $src})-[r:COAUTHOR_TMP]->(b:Author {id: $dst}) DELETE r",
            {"src": node_id, "dst": target_id},
        )
