"""Seat graph layer: tables and seats -> distances between seats.

Coordinates are in metres, origin (0, 0) at the bottom left of the room.
A table is either a polygon (corner points relative to its centre: rectangles,
triangles, custom shapes) or curved (two radii: oval; round = both radii equal). Chair centres lie on the table
edge. Seats are numbered clockwise per table, then 0 .. S-1 across all tables.

Distances are counted in steps (1 = neighbour):
- same table: steps around the table's ring of seats;
- other table: ring steps to this table's seat closest to the other table,
  plus the straight-line distance between the two closest seats / SEAT_WIDTH,
  plus ring steps from there to the target seat.
"""

import numpy as np

SEAT_WIDTH = 0.6  # metres per chair; also the minimum distance before a chair is marked as overlapping
K = 0.5  # floor of the next_to curve and penalty factor for violated table wishes
TOLERANCE = 1e-9  # rounding slack when comparing lengths and distances
OUTLINE_POINTS = 3600  # tiny straight pieces approximating a curved edge (error far below 1 mm)


def ring_steps(i, j, size):
    """Steps between seat positions i and j on a round table with `size` seats."""
    steps = abs(i - j)
    return min(steps, size - steps)


def rotate(points, degrees):
    """Rotate points (relative to a centre) counterclockwise by `degrees`."""
    a = np.radians(degrees)
    matrix = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return np.asarray(points, dtype=float) @ matrix.T


def point_to_segment(p, a, b):
    """Distance from point p to the segment a-b."""
    ab, ap = b - a, p - a
    t = np.clip(ap @ ab / (ab @ ab), 0, 1)
    return float(np.linalg.norm(ap - t * ab))


def inside_polygon(p, corners):
    """Ray casting: does the point lie inside the polygon?"""
    inside = False
    for a, b in zip(corners, np.roll(corners, -1, axis=0)):
        if (a[1] > p[1]) != (b[1] > p[1]):
            x = a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if p[0] < x:
                inside = not inside
    return inside


class Table:
    """One table: centre position (m), shape, rotation (whole degrees, counterclockwise) and seat count.

    Seat numbering is fixed at rotation 0 (seat 0 = the seat closest to the room
    origin, then clockwise) and turns with the table when it is rotated.
    """

    def __init__(self, name, centre, seats, corners=None, radii=None, rotation=0, long_sides_only=False, anchor=None):
        if (corners is None) == (radii is None):
            raise ValueError(f"Table {name}: give either corners or radii")
        self.name = name
        self.centre = np.asarray(centre, dtype=float)
        self.seats = seats
        self.rotation = int(round(rotation))
        self.long_sides_only = long_sides_only
        # Where the room origin lay (relative to the centre) when the table was created: seat 0 is the
        # seat closest to it. Kept when the table moves, so moving doesn't renumber the seats.
        self.anchor = -self.centre if anchor is None else np.asarray(anchor, dtype=float)
        self.radii = None if radii is None else np.asarray(radii, dtype=float)
        self.corners = None
        if corners is not None:
            corners = np.asarray(corners, dtype=float)
            # Make the corner order clockwise (negative signed area).
            x, y = corners[:, 0], corners[:, 1]
            if np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) > 0:
                corners = corners[::-1]
            self.corners = corners
        self.chairs = self._place_chairs()  # (seats, 2) chair centres in room coordinates
        outline = self.corners if self.corners is not None else [max(self.radii), 0]
        self.radius = float(np.max(np.linalg.norm(np.atleast_2d(outline), axis=1)))  # centre to farthest edge point

    @classmethod
    def rectangle(cls, name, centre, length, width, seats, rotation=0, long_sides_only=False, anchor=None):
        """A rectangle whose long side lies along x at rotation 0."""
        hx, hy = length / 2, width / 2
        corners = [(-hx, -hy), (-hx, hy), (hx, hy), (hx, -hy)]
        return cls(name, centre, seats, corners=corners, rotation=rotation, long_sides_only=long_sides_only, anchor=anchor)

    @classmethod
    def round(cls, name, centre, diameter, seats, rotation=0, anchor=None):
        return cls(name, centre, seats, radii=(diameter / 2, diameter / 2), rotation=rotation, anchor=anchor)

    @classmethod
    def oval(cls, name, centre, length, width, seats, rotation=0, anchor=None):
        """An oval whose length lies along x at rotation 0."""
        return cls(name, centre, seats, radii=(length / 2, width / 2), rotation=rotation, anchor=anchor)

    def _outline(self, start_angle):
        """Points on the curved edge, clockwise from the edge point in direction `start_angle`,
        closed (last point = first), with the edge length walked up to each point."""
        rx, ry = self.radii
        start = np.arctan2(rx * np.sin(start_angle), ry * np.cos(start_angle))  # ellipse parameter of that point
        t = start - np.linspace(0, 2 * np.pi, OUTLINE_POINTS + 1)
        points = np.column_stack([rx * np.cos(t), ry * np.sin(t)])
        walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        return points, walked

    def chairs_per_side(self):
        """Polygon fill rule: each next chair goes to the side with the most remaining
        free space (SEAT_WIDTH per chair); a tie goes to the longer side."""
        lengths = np.linalg.norm(np.roll(self.corners, -1, axis=0) - self.corners, axis=1)
        allowed = np.ones(len(lengths), dtype=bool)
        if self.long_sides_only:
            allowed = lengths >= lengths.max() - TOLERANCE
        counts = np.zeros(len(lengths), dtype=int)
        for _ in range(self.seats):
            free = np.where(allowed, lengths - counts * SEAT_WIDTH, -np.inf)
            tied = np.flatnonzero(free >= free.max() - TOLERANCE)
            counts[tied[np.argmax(lengths[tied])]] += 1  # first longest of the tied sides
        return counts

    def _place_chairs(self):
        if self.seats == 1:  # a single chair sits at the bottom middle (before rotation)
            return self.centre + rotate(np.array([[0.0, self._bottom()]]), self.rotation)
        if self.corners is not None:
            chairs = []
            for a, b, n in zip(self.corners, np.roll(self.corners, -1, axis=0), self.chairs_per_side()):
                for j in range(n):  # evenly spaced and centred, walking clockwise along the side
                    chairs.append(a + (b - a) * (j + 0.5) / n)
            chairs = np.array(chairs).reshape(-1, 2)
        else:
            # Seat 0 faces the room origin, the rest follow clockwise, equally spaced along the edge.
            to_origin = self.anchor
            start = np.arctan2(to_origin[1], to_origin[0]) if to_origin.any() else np.radians(225)
            points, walked = self._outline(start)
            targets = walked[-1] * np.arange(self.seats) / self.seats
            chairs = np.column_stack([np.interp(targets, walked, points[:, 0]), np.interp(targets, walked, points[:, 1])])

        if len(chairs):  # seat 0 = closest to the origin at rotation 0 (first one on a tie)
            first = int(np.argmin(np.linalg.norm(chairs - self.anchor, axis=1)))
            chairs = np.roll(chairs, -first, axis=0)
        return self.centre + rotate(chairs, self.rotation)

    def _bottom(self):
        """y of the lowest outline point straight below the centre (unrotated frame)."""
        if self.radii is not None:
            return -self.radii[1]
        lows = []
        for (x1, y1), (x2, y2) in zip(self.corners, np.roll(self.corners, -1, axis=0)):
            if min(x1, x2) <= 0 <= max(x1, x2) and x1 != x2:
                lows.append(y1 + (y2 - y1) * (0 - x1) / (x2 - x1))
        return min(lows) if lows else float(self.corners[:, 1].min())

    def distance_to(self, point):
        """Distance from a point to this table's outline (0 if the point is on or inside it)."""
        local = rotate(np.asarray(point, dtype=float) - self.centre, -self.rotation)
        if self.radii is not None:
            if np.sum((local / self.radii) ** 2) <= 1:
                return 0.0
            points, _ = self._outline(0)
            return float(np.linalg.norm(points - local, axis=1).min())
        if inside_polygon(local, self.corners):
            return 0.0
        return min(point_to_segment(local, a, b) for a, b in zip(self.corners, np.roll(self.corners, -1, axis=0)))


class Room:
    def __init__(self, tables, k=K):
        self.tables = tables
        self.k = k
        sizes = [table.seats for table in tables]
        self.table_of_seat = np.repeat(np.arange(len(tables)), sizes)
        self.position = np.concatenate([np.arange(size) for size in sizes]).astype(int)
        self.n_seats = len(self.table_of_seat)
        self.chairs = np.concatenate([table.chairs for table in tables]).reshape(-1, 2)
        self.overlapping = find_overlaps(tables)

        # Closest pair of seats between every two tables (first pair on a tie).
        first_seat = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(int)
        metres = np.linalg.norm(self.chairs[:, None] - self.chairs[None, :], axis=2)
        self.closest_seats = {}
        for a in range(len(tables)):
            for b in range(a + 1, len(tables)):
                seats_a = first_seat[a] + np.arange(sizes[a])
                seats_b = first_seat[b] + np.arange(sizes[b])
                i, j = np.unravel_index(np.argmin(metres[np.ix_(seats_a, seats_b)]), (sizes[a], sizes[b]))
                self.closest_seats[a, b] = (int(seats_a[i]), int(seats_b[j]))
                self.closest_seats[b, a] = (int(seats_b[j]), int(seats_a[i]))

        self.distance = np.zeros((self.n_seats, self.n_seats))
        for s in range(self.n_seats):
            for t in range(self.n_seats):
                table_s, table_t = self.table_of_seat[s], self.table_of_seat[t]
                if table_s == table_t:
                    self.distance[s, t] = ring_steps(self.position[s], self.position[t], sizes[table_s])
                else:
                    gate_s, gate_t = self.closest_seats[table_s, table_t]
                    self.distance[s, t] = (
                        ring_steps(self.position[s], self.position[gate_s], sizes[table_s])
                        + metres[gate_s, gate_t] / SEAT_WIDTH
                        + ring_steps(self.position[gate_t], self.position[t], sizes[table_t])
                    )
        self.same_table = self.table_of_seat[:, None] == self.table_of_seat[None, :]

        # Curve parameters: next_to reaches 0 at d0 = sqrt(d_max).
        self.d_max = float(self.distance.max())
        self.d0 = np.sqrt(self.d_max)
        if self.d0 <= 1:
            raise ValueError("The room is too small: the largest seat distance must be at least 2")
        self.tau = (self.d0 - 1) / np.log((1 + k) / k)

        # Curve values for every pair of seats, computed once per layout.
        self.g = self.next_to_curve(self.distance)
        self.h = self.not_next_to_curve(self.distance)
        # How much a person in one seat crowds a person in another: 1 when adjacent, fading with distance.
        self.crowd = np.exp(-(self.distance - 1) / self.tau)
        np.fill_diagonal(self.crowd, 0)
        # Direct neighbours at the same table (for alternating).
        self.adjacent = self.same_table & np.isclose(self.distance, 1)

    def focus_values(self, points):
        """(S, P, 2): what close_to / far_from a focus point is worth (per unit of strength) in each seat.

        Distance in steps = metres / SEAT_WIDTH. close_to = e^(-d/tau): 1 at the point, falling to 0.
        far_from = 1 - e^(-d/tau): 0 at the point, approaching 1. Never negative.
        Call again ("Apply") after focus points or tables move.
        """
        if not len(points):
            return np.zeros((self.n_seats, 0, 2))
        positions = np.array([p.position for p in points], dtype=float)
        d = np.linalg.norm(self.chairs[:, None] - positions[None, :], axis=2) / SEAT_WIDTH
        close = np.exp(-d / self.tau)
        return np.stack([close, 1 - close], axis=2)

    def seat_label(self, seat):
        return f"{self.tables[self.table_of_seat[seat]].name} seat {self.position[seat]}"

    def next_to_curve(self, d):
        """1 when adjacent, 0 at d0, approaching -k far away."""
        return -self.k + (1 + self.k) * np.exp(-(np.asarray(d) - 1) / self.tau)

    def not_next_to_curve(self, d):
        """Mirror of next_to: -k when adjacent, approaching 1 far away."""
        return 1 - (1 + self.k) * np.exp(-(np.asarray(d) - 1) / self.tau)


def find_overlaps(tables):
    """Seats (indices over all tables in order) whose chair is closer than SEAT_WIDTH to another
    chair or to another table. A mark, not a constraint: the chairs may be smaller than SEAT_WIDTH."""
    limit = SEAT_WIDTH - TOLERANCE
    chairs = np.concatenate([t.chairs for t in tables]).reshape(-1, 2) if tables else np.zeros((0, 2))
    owner = np.repeat(np.arange(len(tables)), [len(t.chairs) for t in tables])
    metres = np.linalg.norm(chairs[:, None] - chairs[None, :], axis=2)
    np.fill_diagonal(metres, np.inf)
    marked = metres.min(axis=1, initial=np.inf) < limit
    for t, table in enumerate(tables):
        reach = np.linalg.norm(chairs - table.centre, axis=1) < table.radius + limit  # cheap pre-filter
        for s in np.flatnonzero(reach & (owner != t) & ~marked):
            marked[s] = table.distance_to(chairs[s]) < limit
    return np.flatnonzero(marked)


def make_test_room():
    """The hard-coded test room of the slice (bridging solution, later from the GUI)."""
    return Room([
        Table.rectangle("square", (2, 2), 1.8, 1.8, 7),
        Table.round("round A", (5, 2), 1.4, 6),
        Table.round("round B", (3.5, 5), 1.4, 6),
    ])
