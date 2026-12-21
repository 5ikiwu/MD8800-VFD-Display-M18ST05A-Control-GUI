"""9×7 game mechanics shared by the interface and simulator tests."""

from collections import deque
from math import cos, sin
from random import choice, randrange

from .protocol import HEIGHT, WIDTH, points_frame

DIRECTIONS = ((0, 1), (1, 0), (0, -1), (-1, 0))
BOARD = {(r, c) for r in range(HEIGHT) for c in range(WIDTH)}


def snake_move(body, direction, food):
    r, c = body[0]
    dr, dc = direction
    head = r + dr, c + dc
    ate = head == food
    if head not in BOARD or head in (body if ate else body[:-1]):
        return None
    return [head, *(body if ate else body[:-1])], ate


def route(start, goal, free):
    frontier = deque([(start, ())])
    seen = {start}
    while frontier:
        (r, c), path = frontier.popleft()
        if (r, c) == goal:
            return path
        for dr, dc in DIRECTIONS:
            nxt = r + dr, c + dc
            if nxt in free and nxt not in seen:
                seen.add(nxt)
                frontier.append((nxt, (*path, nxt)))
    return ()


def ai_direction(body, food):
    head = body[0]
    path = route(head, food, BOARD - set(body[1:-1]))
    preferred = (path[0][0] - head[0], path[0][1] - head[1]) if path else None
    for direction in (preferred, *DIRECTIONS):
        if direction and snake_move(body, direction, food):
            return direction
    return DIRECTIONS[0]


class Arcade:
    MODES = ("Pong", "Breakout", "AI Snake", "Maze", "Raycaster", "Gravity", "Orbit")

    def __init__(self, mode):
        self.mode = mode
        self.tick_count = self.score = 0
        self.paddle = 4
        self.opponent = 3
        self.ball = (3, 4)
        self.velocity = (1, 1)
        self.bricks = {(r, c) for r in range(2) for c in range(9)}
        self.body = [(3, 2), (3, 1), (3, 0)]
        self.food = (3, 5)
        self.particles = []
        self.position = [1.5, 1.5]
        self.angle = 0.0
        self.maze = self._maze()
        self.path = route((1, 1), (5, 7), self.maze)

    @staticmethod
    def _maze():
        stack, free = [(1, 1)], {(1, 1)}
        while stack:
            r, c = stack[-1]
            options = []
            for dr, dc in DIRECTIONS:
                cell = (r + 2 * dr, c + 2 * dc)
                if 0 < cell[0] < 6 and 0 < cell[1] < 8 and cell not in free:
                    options.append((cell, (r + dr, c + dc)))
            if options:
                cell, between = choice(options)
                free.update((cell, between))
                stack.append(cell)
            else:
                stack.pop()
        return free

    def input(self, dr, dc):
        if self.mode == "Pong":
            self.paddle = min(5, max(1, self.paddle + dr))
        elif self.mode == "Breakout":
            self.paddle = min(7, max(1, self.paddle + dc))
        elif self.mode == "Raycaster":
            self.angle += dc * 0.3
            x, y = self.position
            nx, ny = x - dr * cos(self.angle) * 0.28, y - dr * sin(self.angle) * 0.28
            if (int(ny), int(nx)) in self.maze:
                self.position[:] = [nx, ny]

    def _paddle_game(self):
        r, c = self.ball
        dr, dc = self.velocity
        if not 0 <= r + dr < 7:
            dr *= -1
        if not 0 <= c + dc < 9:
            dc *= -1
        nr, nc = r + dr, c + dc
        if self.mode == "Pong":
            self.opponent += (r > self.opponent) - (r < self.opponent)
            self.opponent = min(5, max(1, self.opponent))
            if nc in (0, 8):
                center = self.paddle if nc == 0 else self.opponent
                if abs(nr - center) <= 1:
                    dc *= -1
                    nc = c + dc
                else:
                    self.score += 1 if nc == 8 else -1
                    nr, nc = 3, 4
            points = {(self.paddle + i, 0) for i in (-1, 0, 1)}
            points.update((self.opponent + i, 8) for i in (-1, 0, 1))
        else:
            if (nr, nc) in self.bricks:
                self.bricks.remove((nr, nc))
                self.score += 1
                dr *= -1
                nr = r + dr
            if nr == 6:
                if abs(nc - self.paddle) <= 1:
                    dr = -1
                    nr = r + dr
                else:
                    nr, nc = 4, 4
                    self.score = max(0, self.score - 1)
            if not self.bricks:
                self.bricks = {(row, col) for row in range(2) for col in range(9)}
            points = self.bricks | {(6, self.paddle + i) for i in (-1, 0, 1)}
        self.ball = (nr, nc)
        self.velocity = (dr, dc)
        return points | {self.ball}

    def frame(self):
        self.tick_count += 1
        if self.mode in ("Pong", "Breakout"):
            points = self._paddle_game()
        elif self.mode == "AI Snake":
            result = snake_move(
                self.body, ai_direction(self.body, self.food), self.food
            )
            if result is None or len(result[0]) == len(BOARD):
                self.body, self.food = [(3, 2), (3, 1), (3, 0)], (3, 5)
            else:
                self.body, ate = result
                if ate:
                    self.score += 1
                    self.food = choice(sorted(BOARD - set(self.body)))
            points = set(self.body) | {self.food}
        elif self.mode == "Maze":
            progress = self.tick_count % (len(self.path) + 1)
            points = BOARD - self.maze | set(self.path[:progress])
        elif self.mode == "Raycaster":
            points = set()
            x, y = self.position
            for col in range(9):
                angle = self.angle + (col - 4) * 0.14
                distance = 0.1
                while (
                    int(y + distance * sin(angle)),
                    int(x + distance * cos(angle)),
                ) in self.maze:
                    distance += 0.1
                height = min(3, int(2 / distance))
                points.update((r, col) for r in range(3 - height, 4 + height))
        elif self.mode == "Gravity":
            self.particles.append((0.0, randrange(9), 0.0))
            self.particles = [
                (r + speed, c, speed + 0.12)
                for r, c, speed in self.particles
                if r + speed < 7
            ]
            points = {(int(r), c) for r, c, _ in self.particles}
        else:
            t = self.tick_count * 0.17
            points = {
                (3, 4),
                (round(3 + 3 * sin(t)), round(4 + 4 * cos(t))),
                (round(3 - 2 * sin(2 * t)), round(4 - 2 * cos(2 * t))),
            }
        return points_frame(points)
