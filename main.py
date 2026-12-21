import sys
import numpy as np
import pandas as pd
import datetime as dt
import PySide6

from PySide6.QtWidgets import QApplication

from gui import MainWindow
from seating_graph import SeatingGraph
from tables import Table


def seating(names: list, table_num: int, table_seats: int | None = None) -> list[list]:
    if not table_seats:
        table_seats = int((len(names) + 1) / table_num)
    tables: list[list] = [[] for _ in range(table_num)]

    for table in tables:
        for name in names:
            if len(table) < table_seats and names:
                person = names.pop(0)
                table.append(person)
    return tables


def sit_next_to(seating_order, node_A, node_B):
    seating_order.update_connection(node_A, node_B, 2)
    return True


def dont_sit_next_to(seating_order, node_A, node_B):
    seating_order.update_connection(node_A, node_B, 0)
    return True


def sit_n_seats_away(seating_order, node_A, node_B, n_seats_away, exactly=False):
    """Change the exactly flag to True if node A and node B should sit exactly n seats away. Otherwise it is at least n seats."""


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    sys.exit(app.exec())


if __name__ == "__main__":
    start = dt.datetime.now()

    # importing node names
    nodes = np.asarray(pd.read_csv("nodes.csv")).squeeze(-1)

    # defining seating order graph
    seating_order = SeatingGraph(nodes)

    # preparing the nodes for seating order
    seating_order.update_connection("Einstein", "Newton", 0)
    seating_order.update_connection("Planck", "Newton", 0)

    print(seating_order.adjacency_matrix)
    actual_seatings = seating_order.sort_by_graph()
    print(actual_seatings)

    # defining the tables
    table1 = Table(6)
    table2 = Table(6)

    # logic on how to use the tables
    amount, remaining = table1.sit_down(nodes)
    amount, remaining = table2.sit_down(remaining)

    print(end := dt.datetime.now() - start)

    main()
