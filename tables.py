import numpy as np


class Table:
    def __init__(self, seat_amount):
        self.seat_amount = seat_amount
        self.seats = np.array([])

    def __repr__(self):
        return "{}/{}, {}".format(self.seats.shape[0], self.seat_amount, self.seats)

    def change_seat_amount(self, new_seat_amount):
        self.seat_amount = new_seat_amount
        return True

    def sit_down(self, nodes):
        """Returns remaining free seats and which nodes could not be seated\n
        How to use:
        ```python
        amount, remaining = table1.sit_down(nodes)
        amount, remaining = table2.sit_down(remaining)
        ```"""
        occupied_seats = self.seats.shape[0]
        free = self.seat_amount - occupied_seats

        if free <= 0:
            return free, nodes
        self.seats = np.concatenate((self.seats, nodes[:free]))
        return np.maximum(0, free - nodes.shape[0]), nodes[free:]


if __name__ == "__main__":
    pass
