"""Very small software 3D for Cake: solid boxes and a walking camera (y is up)."""

import math

NEAR = 0.1


class Cake3D:
    def __init__(self, runtime):
        self.runtime = runtime
        self.position = [0.0, 1.5, 0.0]
        self.yaw = 0.0
        self.faces = []

    def camera(self, x, y, z, yaw=0):
        self.position = [float(x), float(y), float(z)]
        self.yaw = float(yaw)

    def turn(self, degrees):
        self.yaw = (self.yaw + degrees) % 360

    def walk(self, forward, sideways=0):
        a = math.radians(self.yaw)
        self.position[0] += math.sin(a) * forward + math.cos(a) * sideways
        self.position[2] += math.cos(a) * forward - math.sin(a) * sideways

    def x(self):
        return self.position[0]

    def z(self):
        return self.position[2]

    def box(self, x, y, z, width, height, depth, color):
        """Queue a box centred on (x, y, z); only faces turned to the camera are kept."""
        rgb = self.runtime._color(color)
        centre, half = (x, y, z), (width / 2, height / 2, depth / 2)
        for axis, side, shade in ((0, -1, .7), (0, 1, .7), (1, -1, .45), (1, 1, 1), (2, -1, .85), (2, 1, .85)):
            plane = centre[axis] + side * half[axis]
            if (self.position[axis] - plane) * side <= 0:
                continue
            u, v = [i for i in range(3) if i != axis]
            corners = []
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                point = [0, 0, 0]
                point[axis] = plane
                point[u] = centre[u] + su * half[u]
                point[v] = centre[v] + sv * half[v]
                corners.append(self._view(point))
            distance = sum(sum(c * c for c in corner) for corner in corners)
            self.faces.append((distance, corners, tuple(int(c * shade) for c in rgb)))

    def render(self):
        """Draw the queued boxes, farthest faces first. Call from on_plate."""
        surface = self.runtime._surface()
        width, height = surface.get_size()
        for _, corners, color in sorted(self.faces, key=lambda face: face[0], reverse=True):
            clipped = []
            for a, b in zip(corners, corners[1:] + corners[:1]):
                if a[2] >= NEAR:
                    clipped.append(a)
                if (a[2] >= NEAR) != (b[2] >= NEAR):
                    t = (NEAR - a[2]) / (b[2] - a[2])
                    clipped.append([a[i] + (b[i] - a[i]) * t for i in range(3)])
            if len(clipped) > 2:
                points = [(width / 2 + p[0] / p[2] * width * .7, height / 2 - p[1] / p[2] * width * .7)
                          for p in clipped]
                self.runtime.pg.draw.polygon(surface, color, points)
        self.faces = []

    def _view(self, point):
        dx, dy, dz = (point[i] - self.position[i] for i in range(3))
        a = math.radians(self.yaw)
        return [dx * math.cos(a) - dz * math.sin(a), dy, dx * math.sin(a) + dz * math.cos(a)]
