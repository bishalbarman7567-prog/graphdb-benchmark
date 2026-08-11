"""
Every platform adapter implements this interface. The benchmark harness
(common/harness.py) only ever calls these methods, so adding a new platform
means writing one adapter file and nothing else changes.

All node/edge data uses a single label/type: (:Author)-[:COAUTHOR]->(:Author),
with each node carrying an integer `id` property. That property is indexed
on every platform before the lookup/aggregation benchmarks run.
"""
from abc import ABC, abstractmethod


class GraphAdapter(ABC):
    name: str  # human-readable platform name, used in results/reports

    @abstractmethod
    def connect(self) -> None:
        """Open the connection/driver. Raise a clear error if unreachable."""

    @abstractmethod
    def close(self) -> None:
        ...

    @abstractmethod
    def clear(self) -> None:
        """Wipe all data so repeated runs start from empty."""

    @abstractmethod
    def create_indexes(self) -> None:
        """Create an index on Author.id. Must be called before load for a fair ingest number,
        or after — call sites in harness.py control this; adapters just implement it."""

    @abstractmethod
    def load_nodes(self, node_ids: list[int]) -> None:
        """Bulk-insert nodes in batches. Implementation decides batch size."""

    @abstractmethod
    def load_edges(self, edges: list[tuple[int, int]]) -> None:
        """Bulk-insert edges in batches."""

    @abstractmethod
    def one_hop(self, node_id: int) -> int:
        """Return count of direct neighbors of node_id."""

    @abstractmethod
    def two_hop(self, node_id: int) -> int:
        """Return count of distinct nodes exactly 2 hops away."""

    @abstractmethod
    def three_hop(self, node_id: int) -> int:
        """Return count of distinct nodes exactly 3 hops away."""

    @abstractmethod
    def point_lookup(self, node_id: int) -> dict:
        """Fetch a single node by id (uses the index)."""

    @abstractmethod
    def indexed_lookup(self, node_id: int) -> list:
        """Fetch all edges for a node by indexed id (a filtered lookup, not just the node)."""

    @abstractmethod
    def aggregation(self) -> int:
        """Count all COAUTHOR relationships (group/count-style query)."""

    @abstractmethod
    def mixed_read(self, node_id: int) -> int:
        """A representative read for the concurrent mixed workload (reuses one_hop)."""

    @abstractmethod
    def mixed_write(self, node_id: int, target_id: int) -> None:
        """A representative write for the concurrent mixed workload — adds then removes
        an edge so repeated runs don't change the dataset's shape."""

    def footprint(self) -> dict:
        """Optional: platform-reported storage/memory stats. Override where observable;
        default says so honestly instead of guessing."""
        return {"note": "not observable via this adapter"}
