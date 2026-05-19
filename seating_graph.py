import numpy as np


class SeatingGraph:
    def __init__(self, nodes: np.array):
        self.nodes = nodes
        if nodes.shape != np.unique(self.nodes).shape:
            raise ValueError("Duplicate names are not allowed!")
        self.tokenized_nodes = {name: num for num, name in enumerate(self.nodes)}

        self.node_amount = self.nodes.shape[0]
        self.adjacency_matrix = np.triu(
            np.ones((self.node_amount, self.node_amount), dtype=np.int32), 1
        )  # maybe at one point I will change this to float32 once I implement fuzzy logic

    def neighbours(self, node):
        """Only expects existing nodes as input and returns all neighbours"""
        idx = self.tokenized_nodes[node]
        n_idx = self.adjacency_matrix[idx]
        transposed_n_idx = self.adjacency_matrix.T[idx]

        n_idx = np.asarray(n_idx, dtype=bool)
        transposed_n_idx = np.asarray(transposed_n_idx, dtype=bool)

        neighbours = np.concatenate(
            (
                self.nodes[n_idx],
                self.nodes[transposed_n_idx],
            )
        )
        return neighbours

    def update_connection(self, node_A, node_B, value):
        idx_A = self.tokenized_nodes[node_A]
        idx_B = self.tokenized_nodes[node_B]
        if idx_B < idx_A:  # making sure that we are in the upper half of the matrix
            idx_A, idx_B = idx_B, idx_A
        self.adjacency_matrix[idx_A, idx_B] = value
        return True

    def sort_by_graph(self, adjacency_matrix=None, nodes=None):
        """Seats given nodes based on the amount of neighbours assuming only one neighbour means the node sits at the edge"""
        if not adjacency_matrix:
            adjacency_matrix = self.adjacency_matrix
        if not nodes:
            nodes = self.nodes

        neighbour_vector = np.sum(adjacency_matrix, axis=-1) + np.sum(
            adjacency_matrix.T, axis=-1
        )
        importancy_idx = np.argsort(neighbour_vector)
        importancy_queue = nodes[
            importancy_idx
        ]  # based off of this queue we will work out the seating order
        importancy_queue = list(importancy_queue)

        seating_queue = []  # this queue is the final seating order

        def _depth_search(
            seating_order, importancy_queue
        ):  # implementing this recursive helper function makes it possible to determine the desired seating order based off of a nodes neighbours
            if len(seating_order) >= self.node_amount:
                return np.asarray(seating_order)  # the desired seating order
            else:
                node = importancy_queue.pop(0)
                if node not in seating_order:
                    seating_order.append(node)
                    neighbours = list(self.neighbours(node))
                    neighbours.extend(importancy_queue)
                    importancy_queue = neighbours
            return _depth_search(seating_order, importancy_queue)

        return _depth_search(seating_queue, importancy_queue)

    def add_nodes(self, nodes, neighbours):
        pass


if __name__ == "__main__":
    pass
