"""
ArangoDB adapter. ArangoDB is multi-model and uses AQL rather than Cypher,
so this is a separate implementation from the Bolt/Cypher adapter, but it
implements the identical GraphAdapter interface and runs the identical
logical queries against the identical dataset.

NOTE (caveat to report honestly in the README): ArangoDB's traversal syntax
(`FOR v IN 1..N OUTBOUND/ANY start GRAPH ...`) is direction-aware per hop
count in a way Cypher's `*N` isn't; the queries below use ANY to match the
undirected-collaboration semantics used in the Cypher adapters.
"""
from arango import ArangoClient

from common.adapter_base import GraphAdapter

BATCH_SIZE = 2000


class ArangoDBAdapter(GraphAdapter):
    name = "ArangoDB"

    def __init__(self, uri: str, user: str, password: str, db_name: str):
        self.uri = uri
        self.user = user
        self.password = password
        self.db_name = db_name
        self.client = None
        self.db = None

    def connect(self) -> None:
        self.client = ArangoClient(hosts=self.uri)
        sys_db = self.client.db("_system", username=self.user, password=self.password)
        if not sys_db.has_database(self.db_name):
            sys_db.create_database(self.db_name)
        self.db = self.client.db(self.db_name, username=self.user, password=self.password)

        if not self.db.has_collection("authors"):
            self.db.create_collection("authors")
        if not self.db.has_collection("coauthor"):
            self.db.create_collection("coauthor", edge=True)
        if not self.db.has_graph("benchmark_graph"):
            self.db.create_graph(
                "benchmark_graph",
                edge_definitions=[
                    {"edge_collection": "coauthor", "from_vertex_collections": ["authors"], "to_vertex_collections": ["authors"]}
                ],
            )

    def close(self) -> None:
        pass  # python-arango has no persistent connection object to close

    def clear(self) -> None:
        self.db.collection("coauthor").truncate()
        self.db.collection("authors").truncate()

    def create_indexes(self) -> None:
        self.db.collection("authors").add_persistent_index(fields=["ext_id"], unique=True)

    def load_nodes(self, node_ids: list[int]) -> None:
        col = self.db.collection("authors")
        for i in range(0, len(node_ids), BATCH_SIZE):
            batch = [{"_key": str(nid), "ext_id": nid} for nid in node_ids[i : i + BATCH_SIZE]]
            col.insert_many(batch, overwrite=True)

    def load_edges(self, edges: list[tuple[int, int]]) -> None:
        col = self.db.collection("coauthor")
        for i in range(0, len(edges), BATCH_SIZE):
            batch = [
                {"_from": f"authors/{src}", "_to": f"authors/{dst}"}
                for src, dst in edges[i : i + BATCH_SIZE]
            ]
            col.insert_many(batch, overwrite=False)

    def _hop_count(self, node_id: int, depth: int) -> int:
        cursor = self.db.aql.execute(
            f"""
            FOR v IN {depth}..{depth} ANY @start_vertex coauthor
              OPTIONS {{bfs: true, uniqueVertices: 'global'}}
              RETURN DISTINCT v._key
            """,
            bind_vars={"start_vertex": f"authors/{node_id}"},
        )
        return len(list(cursor))

    def one_hop(self, node_id: int) -> int:
        return self._hop_count(node_id, 1)

    def two_hop(self, node_id: int) -> int:
        return self._hop_count(node_id, 2)

    def three_hop(self, node_id: int) -> int:
        return self._hop_count(node_id, 3)

    def point_lookup(self, node_id: int) -> dict:
        doc = self.db.collection("authors").get(str(node_id))
        return {"id": doc["ext_id"]} if doc else {}

    def indexed_lookup(self, node_id: int) -> list:
        cursor = self.db.aql.execute(
            """
            FOR v IN 1..1 ANY @start_vertex coauthor
              RETURN v.ext_id
            """,
            bind_vars={"start_vertex": f"authors/{node_id}"},
        )
        return list(cursor)

    def aggregation(self) -> int:
        cursor = self.db.aql.execute("RETURN LENGTH(coauthor)")
        return list(cursor)[0]

    def mixed_read(self, node_id: int) -> int:
        return self.one_hop(node_id)

    def mixed_write(self, node_id: int, target_id: int) -> None:
        col = self.db.collection("coauthor")
        doc = col.insert({"_from": f"authors/{node_id}", "_to": f"authors/{target_id}"})
        col.delete(doc["_key"])

    def footprint(self) -> dict:
        stats = self.db.collection("authors").statistics()
        return {"authors_collection_figures": stats.get("figures", "not observable")}
