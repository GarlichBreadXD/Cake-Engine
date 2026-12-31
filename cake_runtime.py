"""Safe tree-walking Cake interpreter and optional pygame-ce game runtime."""

from dataclasses import dataclass
import math
import operator
import os
import time

from cake_parser import (
    Assign, Attribute, Binary, Break, Call, DictExpr, ExprStmt, Function,
    If, Index, ListExpr, Literal, Name, Repeat, Serve, Unary, While, Hook,
    parse,
)
from cake_3d import Cake3D
from cake_webcam import CakeWebcam
from cake_net import CakeNet


class CakeRuntimeError(RuntimeError):
    def __init__(self, message, line=None):
        self.line = line
        prefix = f"[Cake Runtime Error on Line {line}]: " if line else "[Cake Runtime Error]: "
        super().__init__(prefix + message)


class _Return(Exception):
    def __init__(self, value):
        self.value = value


class _Break(Exception):
    pass


class Environment:
    def __init__(self, parent=None):
        self.values = {}
        self.parent = parent

    def get(self, name):
        if name in self.values:
            return self.values[name]
        if self.parent:
            return self.parent.get(name)
        raise KeyError(name)

    def set(self, name, value):
        if name in self.values:
            self.values[name] = value
        elif self.parent and self.parent.contains(name):
            self.parent.set(name, value)
        else:
            self.values[name] = value

    def contains(self, name):
        return name in self.values or bool(self.parent and self.parent.contains(name))


@dataclass
class CakeSprite:
    image_path: str
    x: float
    y: float
    width: int
    height: int
    vx: float = 0
    vy: float = 0
    scale: float = 1
    rotation: float = 0
    flip_x: bool = False
    visible: bool = True
    solid: bool = False
    tag: str = ""
    layer: int = 0
    hitbox: object = None
    color: tuple = (220, 140, 60)
    frames: list = None
    animation_fps: float = 0
    frame_time: float = 0

    @property
    def rect(self):
        width = max(1, int(self.width * self.scale))
        height = max(1, int(self.height * self.scale))
        return (self.x, self.y, width, height)


class Namespace:
    """Controlled attribute namespace exposed to Cake scripts."""
    def __init__(self, **members):
        self.members = members

    def get_member(self, name):
        if name not in self.members:
            raise AttributeError(name)
        return self.members[name]


class CakeFunction:
    def __init__(self, interpreter, declaration):
        self.interpreter = interpreter
        self.declaration = declaration

    def __call__(self, *arguments):
        node = self.declaration
        if len(arguments) != len(node.parameters):
            raise CakeRuntimeError(
                f"Recipe '{node.name}' expects {len(node.parameters)} argument(s), got {len(arguments)}",
                node.line,
            )
        local = Environment(self.interpreter.global_env)
        local.values.update(zip(node.parameters, arguments))
        try:
            self.interpreter.execute_block(node.body, local)
        except _Return as returned:
            return returned.value
        return None


class CakeInterpreter:
    def __init__(self, source, runtime=None, workspace=None, output=None):
        self.program = parse(source)
        self.runtime = runtime or EngineRuntime(workspace=workspace, output=output)
        self.global_env = Environment()
        self.output = output or print
        self.hooks = {}
        self._install_api()
        self._register_declarations()

    def _install_api(self):
        api = self.runtime.api()
        self.global_env.values.update(api)
        self.global_env.values["print"] = self.output

    def _register_declarations(self):
        for statement in self.program.body:
            if isinstance(statement, Function):
                self.global_env.values[statement.name] = CakeFunction(self, statement)
            elif isinstance(statement, Hook):
                self.hooks[statement.name] = CakeFunction(self, statement)

    def execute(self):
        for statement in self.program.body:
            if not isinstance(statement, (Function, Hook)):
                self.execute_statement(statement, self.global_env)
        return self.global_env.values

    def run_hook(self, name, *arguments):
        hook = self.hooks.get(name)
        if hook:
            return hook(*arguments)
        return None

    def execute_block(self, statements, environment):
        for statement in statements:
            self.execute_statement(statement, environment)

    def execute_statement(self, node, env):
        try:
            if isinstance(node, Assign):
                value = self.evaluate(node.value, env)
                if node.declare:
                    env.values[node.target.value] = value
                else:
                    self.assign(node.target, value, env)
            elif isinstance(node, ExprStmt):
                self.evaluate(node.value, env)
            elif isinstance(node, Serve):
                raise _Return(self.evaluate(node.value, env) if node.value else None)
            elif isinstance(node, If):
                for condition, body in node.branches:
                    if self.evaluate(condition, env):
                        self.execute_block(body, env)
                        break
                else:
                    self.execute_block(node.otherwise, env)
            elif isinstance(node, While):
                count = 0
                while self.evaluate(node.condition, env):
                    try:
                        self.execute_block(node.body, env)
                    except _Break:
                        break
                    count += 1
                    if count > 1_000_000:
                        raise CakeRuntimeError("Loop exceeded one million iterations", node.line)
            elif isinstance(node, Repeat):
                count = self.evaluate(node.count, env)
                if not isinstance(count, (int, float)) or count < 0:
                    raise CakeRuntimeError("Repeat count must be a non-negative number", node.line)
                for _ in range(min(int(count), 1_000_000)):
                    try:
                        self.execute_block(node.body, env)
                    except _Break:
                        break
            elif isinstance(node, Break):
                raise _Break()
        except (_Return, _Break):
            raise
        except CakeRuntimeError:
            raise
        except Exception as error:
            raise CakeRuntimeError(str(error), node.line) from error

    def assign(self, target, value, env):
        if isinstance(target, Name):
            env.set(target.value, value)
        elif isinstance(target, Attribute):
            parent = self.evaluate(target.value, env)
            if isinstance(parent, CakeSprite) and target.name in {
                "x", "y", "vx", "vy", "scale", "rotation", "flip_x", "visible", "solid", "tag",
                "layer", "hitbox", "width", "height", "color",
            }:
                setattr(parent, target.name, value)
            elif isinstance(parent, dict):
                parent[target.name] = value
            else:
                raise AttributeError(f"Cannot assign property '{target.name}'")
        elif isinstance(target, Index):
            container = self.evaluate(target.value, env)
            container[self.evaluate(target.index, env)] = value

    def evaluate(self, node, env):
        try:
            if isinstance(node, Literal):
                return node.value
            if isinstance(node, Name):
                return env.get(node.value)
            if isinstance(node, ListExpr):
                return [self.evaluate(value, env) for value in node.values]
            if isinstance(node, DictExpr):
                return {self.evaluate(key, env): self.evaluate(value, env) for key, value in node.values}
            if isinstance(node, Attribute):
                parent = self.evaluate(node.value, env)
                if isinstance(parent, Namespace):
                    return parent.get_member(node.name)
                if isinstance(parent, CakeSprite) and node.name in {
                    "x", "y", "vx", "vy", "scale", "rotation", "flip_x", "visible", "solid", "tag",
                    "layer", "hitbox", "width", "height", "color",
                }:
                    return getattr(parent, node.name)
                if isinstance(parent, dict):
                    return parent[node.name]
                raise AttributeError(f"Property '{node.name}' is not available")
            if isinstance(node, Index):
                return self.evaluate(node.value, env)[self.evaluate(node.index, env)]
            if isinstance(node, Call):
                function = self.evaluate(node.function, env)
                if not callable(function):
                    raise TypeError("This value cannot be called")
                return function(*(self.evaluate(arg, env) for arg in node.arguments))
            if isinstance(node, Unary):
                value = self.evaluate(node.value, env)
                return -value if node.operator == "-" else not value
            if isinstance(node, Binary):
                left = self.evaluate(node.left, env)
                if node.operator == "and":
                    return self.evaluate(node.right, env) if left else left
                if node.operator == "or":
                    return left if left else self.evaluate(node.right, env)
                right = self.evaluate(node.right, env)
                operations = {
                    "+": lambda a, b: str(a) + str(b) if isinstance(a, str) or isinstance(b, str) else operator.add(a, b),
                    "-": operator.sub, "*": operator.mul,
                    "/": operator.truediv, "//": operator.floordiv, "%": operator.mod,
                    "**": operator.pow, "==": operator.eq, "!=": operator.ne,
                    "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
                    "in": lambda a, b: a in b,
                }
                return operations[node.operator](left, right)
            raise TypeError(f"Unsupported expression {type(node).__name__}")
        except (KeyError, IndexError, AttributeError, TypeError, ValueError, ZeroDivisionError) as error:
            raise CakeRuntimeError(str(error), node.line) from error


class EngineRuntime:
    def __init__(self, workspace=None, output=None):
        self.workspace = os.path.abspath(workspace or os.getcwd())
        self.output = output or print
        self.pg = None
        self.screen = None
        self.clock = None
        self.width, self.height, self.fps = 800, 600, 60
        self.title = "Cake Game"
        self.background = (30, 30, 46)
        self.gravity = 0
        self.sprites = []
        self.solid_tiles = []
        self.tilemap = None
        self.tile_size = 32
        self.events = []
        self.keys_down = set()
        self.keys_pressed = set()
        self.mouse_pos = (0, 0)
        self.mouse_down = set()
        self.mouse_clicked = set()
        self.touch_ids = set()
        self.pad = None
        self.camera_target = None
        self.camera_lerp = 0
        self.camera_offset = [0.0, 0.0]
        self.shake_until = 0
        self.shake_intensity = 0
        self.camera_position = [0.0, 0.0]
        self.image_cache = {}
        self.animation_time = 0.0
        self.buttons = {}

    def api(self):
        self.network = CakeNet()
        self.world = Cake3D(self)
        self.webcam = CakeWebcam(self)
        self.window = Namespace(open=self.window_open, bg_color=self.set_bg)
        self.camera = Namespace(follow=self.camera_follow, shake=self.camera_shake)
        self.sprite = Namespace(create=self.sprite_create, animate=self.sprite_animate)
        self.tilemap_api = Namespace(load=self.tilemap_load)
        self.draw = Namespace(sprite=self.draw_sprite, rect=self.draw_rect, circle=self.draw_circle)
        self.physics = Namespace(set_gravity=self.set_gravity, apply=self.physics_apply)
        self.collide = Namespace(check=self.collide_check, with_tag=self.collide_with_tag)
        self.audio = Namespace(play_sfx=self.play_sfx, play_music=self.play_music, stop_music=self.stop_music)
        self.ui = Namespace(text=self.ui_text, bar=self.ui_bar, button=self.ui_button)
        self.input = Namespace(
            key_down=self.key_down, key_pressed=self.key_pressed,
            mouse_x=lambda: self.mouse_pos[0], mouse_y=lambda: self.mouse_pos[1],
            mouse_down=self.mouse_is_down, mouse_clicked=self.mouse_was_clicked,
            pad_button=self.pad_button, pad_axis=self.pad_axis,
        )
        self.touch = Namespace(button=self.touch_button, joystick=self.touch_joystick, is_tapping=self.touch_is_tapping)
        return {
            "window": self.window, "camera": self.camera, "sprite": self.sprite,
            "tilemap": self.tilemap_api, "draw": self.draw, "physics": self.physics,
            "collide": self.collide, "audio": self.audio, "ui": self.ui,
            "input": self.input, "touch": self.touch,
            "three": Namespace(**{name: getattr(self.world, name) for name in (
                "camera", "turn", "walk", "x", "z", "box", "render")}),
            "webcam": Namespace(**{name: getattr(self.webcam, name) for name in (
                "list", "open", "draw", "folder", "save", "close")}),
            "net": Namespace(**{name: getattr(self.network, name) for name in (
                "host", "join", "send", "receive", "connected", "players", "my_ip", "close")}),
        }

    def window_open(self, title="Cake Game", width=800, height=600, fps=60):
        self.title = str(title)
        self.width, self.height = max(1, int(width)), max(1, int(height))
        self.fps = max(1, int(fps))

    def set_bg(self, red, green=None, blue=None):
        if green is None and blue is None and isinstance(red, str):
            value = red.lstrip("#")
            if len(value) != 6:
                raise ValueError("Background hex color must have six digits")
            self.background = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
        else:
            self.background = tuple(max(0, min(255, int(v))) for v in (red, green, blue))

    def sprite_create(self, image_path, x, y, width, height):
        path = self._asset_path(image_path)
        sprite = CakeSprite(path, float(x), float(y), int(width), int(height))
        self.sprites.append(sprite)
        return sprite

    def sprite_animate(self, sprite, frame_list, fps):
        sprite.frames = list(frame_list)
        sprite.animation_fps = max(0, float(fps))

    def tilemap_load(self, grid, tile_size, legend):
        self.tilemap = (grid, int(tile_size), legend)
        self.tile_size = int(tile_size)
        self.solid_tiles = []
        for row, values in enumerate(grid):
            for column, tile in enumerate(values):
                definition = legend.get(tile, {})
                if definition.get("solid", False):
                    self.solid_tiles.append((column * self.tile_size, row * self.tile_size, self.tile_size, self.tile_size))

    def set_gravity(self, gravity):
        self.gravity = float(gravity)

    def camera_follow(self, sprite, lerp_speed=1):
        self.camera_target = sprite
        self.camera_lerp = max(0.0, min(1.0, float(lerp_speed)))

    def camera_shake(self, intensity, duration):
        self.shake_intensity = max(0, int(intensity))
        self.shake_until = time.monotonic() + max(0, float(duration))

    def physics_apply(self, sprite, dt):
        obstacles = [other.rect for other in self.sprites if other is not sprite and other.solid]
        obstacles.extend(self.solid_tiles)
        sprite.x += sprite.vx * dt
        if sprite.solid:
            for obstacle in obstacles:
                if self._overlap(sprite.rect, obstacle):
                    if sprite.vx > 0:
                        sprite.x = obstacle[0] - sprite.width * sprite.scale
                    elif sprite.vx < 0:
                        sprite.x = obstacle[0] + obstacle[2]
        sprite.vy += self.gravity * dt
        sprite.y += sprite.vy * dt
        if not sprite.solid:
            return
        for obstacle in obstacles:
            if not self._overlap(sprite.rect, obstacle):
                continue
            if sprite.vy > 0:
                sprite.y = obstacle[1] - sprite.height * sprite.scale
                sprite.vy = 0
            elif sprite.vy < 0:
                sprite.y = obstacle[1] + obstacle[3]
                sprite.vy = 0

    @staticmethod
    def _overlap(first, second):
        ax, ay, aw, ah = first
        bx, by, bw, bh = second
        return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by

    def collide_check(self, first, second):
        first_circle = self._circle_hitbox(first)
        second_circle = self._circle_hitbox(second)
        if not first_circle and not second_circle:
            return self._overlap(first.rect, second.rect)
        if first_circle and second_circle:
            ax, ay, ar = first_circle
            bx, by, br = second_circle
            return math.dist((ax, ay), (bx, by)) <= ar + br
        circle, rectangle = (first_circle, second.rect) if first_circle else (second_circle, first.rect)
        cx, cy, radius = circle
        x, y, width, height = rectangle
        nearest_x = max(x, min(cx, x + width))
        nearest_y = max(y, min(cy, y + height))
        return math.dist((cx, cy), (nearest_x, nearest_y)) <= radius

    @staticmethod
    def _circle_hitbox(sprite):
        hitbox = sprite.hitbox
        if not isinstance(hitbox, dict) or hitbox.get("shape") != "circle":
            return None
        _x, _y, width, height = sprite.rect
        radius = max(0, float(hitbox.get("radius", min(width, height) / 2)))
        center_x = sprite.x + width / 2
        center_y = sprite.y + height / 2
        return center_x, center_y, radius

    def collide_with_tag(self, sprite, tag):
        return next((other for other in self.sprites if other is not sprite and other.tag == tag and self.collide_check(sprite, other)), None)

    def _surface(self):
        if self.pg is None:
            raise RuntimeError("Drawing APIs can only be used while the Cake game is running")
        return self.screen

    def draw_sprite(self, sprite):
        surface = self._surface()
        if not sprite.visible:
            return
        x = int(sprite.x - self.camera_offset[0])
        y = int(sprite.y - self.camera_offset[1])
        image_path = sprite.image_path
        frame_rect = None
        if sprite.frames and sprite.animation_fps > 0:
            frame = sprite.frames[int(self.animation_time * sprite.animation_fps) % len(sprite.frames)]
            if isinstance(frame, (list, tuple)) and len(frame) == 4:
                frame_rect = tuple(int(value) for value in frame)
            else:
                image_path = self._asset_path(frame)
        try:
            if image_path not in self.image_cache:
                self.image_cache[image_path] = self.pg.image.load(image_path).convert_alpha()
            image = self.image_cache[image_path]
            if image is None:
                self.pg.draw.rect(surface, sprite.color, (x, y, max(1, int(sprite.width * sprite.scale)), max(1, int(sprite.height * sprite.scale))))
                return
            if frame_rect:
                image = image.subsurface(frame_rect)
            image = self.pg.transform.scale(image, (max(1, int(sprite.width * sprite.scale)), max(1, int(sprite.height * sprite.scale))))
            if sprite.flip_x:
                image = self.pg.transform.flip(image, True, False)
            if sprite.rotation:
                image = self.pg.transform.rotate(image, -sprite.rotation)
            surface.blit(image, (x, y))
        except (self.pg.error, FileNotFoundError):
            self.image_cache[image_path] = None
            self.pg.draw.rect(surface, sprite.color, (x, y, max(1, int(sprite.width * sprite.scale)), max(1, int(sprite.height * sprite.scale))))

    def draw_rect(self, x, y, width, height, color):
        self.pg.draw.rect(self._surface(), self._color(color), (int(x - self.camera_offset[0]), int(y - self.camera_offset[1]), int(width), int(height)))

    def draw_circle(self, x, y, radius, color):
        self.pg.draw.circle(self._surface(), self._color(color), (int(x - self.camera_offset[0]), int(y - self.camera_offset[1])), int(radius))

    @staticmethod
    def _color(color):
        if isinstance(color, str) and color.startswith("#"):
            return tuple(int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        return tuple(max(0, min(255, int(component))) for component in color)

    def ui_text(self, text, x, y, size=24, color=(255, 255, 255)):
        font = self.pg.font.Font(None, int(size))
        image = font.render(str(text), True, self._color(color))
        self._surface().blit(image, (int(x), int(y)))

    def ui_bar(self, x, y, width, height, value, maximum, fill_color, bg_color):
        surface = self._surface()
        rect = (int(x), int(y), int(width), int(height))
        self.pg.draw.rect(surface, self._color(bg_color), rect)
        ratio = 0 if not maximum else max(0, min(1, float(value) / float(maximum)))
        self.pg.draw.rect(surface, self._color(fill_color), (int(x), int(y), int(width * ratio), int(height)))

    def ui_button(self, label, x, y, width, height):
        rect = (int(x), int(y), int(width), int(height))
        self.pg.draw.rect(self._surface(), (70, 75, 95), rect, border_radius=5)
        self.ui_text(label, x + 8, y + 5, min(24, height - 4))
        return (
            any(self._inside(point, rect) for point in self.touch_ids)
            or (bool(self.mouse_clicked) and self._inside(self.mouse_pos, rect))
        )

    def key_down(self, name):
        return str(name).upper() in self.keys_down

    def key_pressed(self, name):
        return str(name).upper() in self.keys_pressed

    def mouse_is_down(self, name="LEFT"):
        return self._mouse_button(name) in self.mouse_down

    def mouse_was_clicked(self, name="LEFT"):
        return self._mouse_button(name) in self.mouse_clicked

    @staticmethod
    def _mouse_button(name):
        return {"LEFT": 1, "MIDDLE": 2, "RIGHT": 3}.get(str(name).upper(), 1)

    def pad_button(self, name):
        if not self.pad:
            return False
        buttons = {"A": 0, "B": 1, "X": 2, "Y": 3, "LB": 4, "RB": 5}
        index = buttons.get(str(name).upper())
        return bool(index is not None and index < self.pad.get_numbuttons() and self.pad.get_button(index))

    def pad_axis(self, name):
        if not self.pad:
            return 0.0
        axes = {"LEFT_X": 0, "LEFT_Y": 1, "RIGHT_X": 2, "RIGHT_Y": 3}
        index = axes.get(str(name).upper())
        return float(self.pad.get_axis(index)) if index is not None and index < self.pad.get_numaxes() else 0.0

    def touch_button(self, identifier, label, x, y, radius):
        center = (int(x), int(y))
        surface = self._surface()
        diameter = max(1, int(radius * 2))
        overlay = self.pg.Surface((diameter, diameter), self.pg.SRCALPHA)
        self.pg.draw.circle(overlay, (200, 200, 210, 72), (diameter // 2, diameter // 2), int(radius))
        surface.blit(overlay, (center[0] - int(radius), center[1] - int(radius)))
        self.pg.draw.circle(surface, (220, 220, 230), center, int(radius), 2)
        self.ui_text(label, center[0] - int(radius / 2), center[1] - 10, 20)
        return (
            any(math.dist(point, center) <= radius for point in self.touch_ids)
            or (bool(self.mouse_down) and math.dist(self.mouse_pos, center) <= radius)
        )

    def touch_joystick(self, identifier, x, y, radius):
        center = (int(x), int(y))
        surface = self._surface()
        diameter = max(1, int(radius * 2))
        overlay = self.pg.Surface((diameter, diameter), self.pg.SRCALPHA)
        self.pg.draw.circle(overlay, (170, 175, 190, 64), (diameter // 2, diameter // 2), int(radius))
        surface.blit(overlay, (center[0] - int(radius), center[1] - int(radius)))
        self.pg.draw.circle(surface, (190, 195, 210), center, int(radius), 2)
        point = next((point for point in self.touch_ids if math.dist(point, center) <= radius), None)
        if point is None and self.mouse_down and math.dist(self.mouse_pos, center) <= radius:
            point = self.mouse_pos
        if point is None:
            return {"x": 0.0, "y": 0.0}
        return {"x": max(-1, min(1, (point[0] - x) / radius)), "y": max(-1, min(1, (point[1] - y) / radius))}

    def touch_is_tapping(self, x, y, width, height):
        rect = (x, y, width, height)
        return any(self._inside(point, rect) for point in self.touch_ids)

    @staticmethod
    def _inside(point, rect):
        x, y, width, height = rect
        return x <= point[0] <= x + width and y <= point[1] <= y + height

    def play_sfx(self, sound_path, volume=1):
        self._play_audio(sound_path, volume, loop=0)

    def play_music(self, music_path, loop=True, volume=1):
        if self.pg is None:
            return
        path = self._asset_path(music_path)
        self.pg.mixer.music.load(path)
        self.pg.mixer.music.set_volume(max(0, min(1, float(volume))))
        self.pg.mixer.music.play(-1 if loop else 0)

    def stop_music(self):
        if self.pg:
            self.pg.mixer.music.stop()

    def _play_audio(self, path, volume, loop=0):
        if self.pg is None:
            return
        sound = self.pg.mixer.Sound(self._asset_path(path))
        sound.set_volume(max(0, min(1, float(volume))))
        sound.play(loops=loop)

    def _asset_path(self, path):
        workspace = os.path.realpath(self.workspace)
        resolved = os.path.realpath(os.path.join(workspace, str(path)))
        try:
            inside_workspace = os.path.commonpath((workspace, resolved)) == workspace
        except ValueError:
            inside_workspace = False
        if not inside_workspace:
            raise ValueError("Asset paths must stay inside the project workspace")
        return resolved

    def run(self, interpreter):
        try:
            import pygame
        except ImportError as error:
            raise RuntimeError("The game runtime needs pygame-ce or pygame. Install it with: pip install pygame-ce") from error
        self.pg = pygame
        pygame.init()
        try:
            pygame.mixer.init()
        except pygame.error:
            pass
        try:
            self.pad = pygame.joystick.Joystick(0) if pygame.joystick.get_count() else None
            if self.pad:
                self.pad.init()
        except pygame.error:
            self.pad = None
        interpreter.run_hook("on_prep")
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption(self.title)
        self.clock = pygame.time.Clock()
        running = True
        while running:
            dt = min(self.clock.tick(self.fps) / 1000.0, 0.1)
            self.animation_time += dt
            self.keys_pressed.clear()
            self.mouse_clicked.clear()
            self.touch_ids.clear()
            self.events = pygame.event.get()
            for event in self.events:
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    self.keys_down.add(pygame.key.name(event.key).upper())
                    self.keys_pressed.add(pygame.key.name(event.key).upper())
                elif event.type == pygame.KEYUP:
                    self.keys_down.discard(pygame.key.name(event.key).upper())
                elif event.type == pygame.MOUSEMOTION:
                    self.mouse_pos = event.pos
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.mouse_pos = event.pos
                    self.mouse_down.add(event.button)
                    self.mouse_clicked.add(event.button)
                elif event.type == pygame.MOUSEBUTTONUP:
                    self.mouse_pos = event.pos
                    self.mouse_down.discard(event.button)
                elif event.type in (getattr(pygame, "FINGERDOWN", -1), getattr(pygame, "FINGERMOTION", -2)):
                    self.touch_ids.add((int(event.x * self.width), int(event.y * self.height)))
            for event in self.events:
                interpreter.run_hook("on_input", self._event_data(event))
            self._update_camera()
            self.screen.fill(self.background)
            self._draw_tilemap()
            interpreter.run_hook("on_bake", dt)
            self._update_camera()
            interpreter.run_hook("on_plate")
            pygame.display.flip()
        pygame.quit()

    def _event_data(self, event):
        data = {"type_id": event.type, "type": self.pg.event.event_name(event.type).upper()}
        if hasattr(event, "key"):
            data["key"] = self.pg.key.name(event.key).upper()
        for name in ("button", "unicode", "axis", "value"):
            if hasattr(event, name):
                data[name] = getattr(event, name)
        if hasattr(event, "pos"):
            data["x"], data["y"] = event.pos
            data["pos"] = list(event.pos)
        elif hasattr(event, "x") and hasattr(event, "y"):
            data["x"], data["y"] = event.x, event.y
        return data

    def _update_camera(self):
        if self.camera_target:
            target_x = self.camera_target.x - self.width / 2
            target_y = self.camera_target.y - self.height / 2
            self.camera_position[0] += (target_x - self.camera_position[0]) * self.camera_lerp
            self.camera_position[1] += (target_y - self.camera_position[1]) * self.camera_lerp
        self.camera_offset[:] = self.camera_position
        if time.monotonic() < self.shake_until:
            tick = self.pg.time.get_ticks()
            self.camera_offset[0] += math.sin(tick * 0.11) * self.shake_intensity
            self.camera_offset[1] += math.cos(tick * 0.13) * self.shake_intensity

    def _draw_tilemap(self):
        if not self.tilemap:
            return
        grid, size, legend = self.tilemap
        for row, tiles in enumerate(grid):
            for column, tile in enumerate(tiles):
                definition = legend.get(tile)
                if not definition:
                    continue
                x, y = column * size - self.camera_offset[0], row * size - self.camera_offset[1]
                color = definition.get("color", (90, 120, 90))
                self.pg.draw.rect(self.screen, self._color(color), (int(x), int(y), size, size))


def run_source(source, workspace=None, output=None, runtime=None):
    interpreter = CakeInterpreter(source, runtime=runtime, workspace=workspace, output=output)
    interpreter.execute()
    if runtime is None:
        interpreter.runtime.run(interpreter)
    return interpreter
