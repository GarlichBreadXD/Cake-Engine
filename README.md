# Cake Engine

Cake Engine is a small 2D game engine with a readable, Python-inspired scripting
language. Projects are editable `.cke` folders (or ZIP-backed `.cke` files);
exported `.cake` files are compressed, self-contained game packages.

## Run

Python 3.11+ and Tkinter are required for the editor. Install pygame-ce (or
pygame) to run games:

```sh
python -m pip install pygame-ce
python main.py
```

Open an editable project in the workspace with:

```sh
python main.py DemoPlatformer.cke
```

Launch an exported game directly (including as the command associated with a
`.cake` file on Windows) with:

```sh
python main.py DemoPlatformer-1.0.cake
```

To build the standalone Windows executable with PyInstaller, install
`pyinstaller` and run this command from the repository root:

```sh
pyinstaller --onefile --windowed --name CakeEngine main.py
```

The build appears in `dist/CakeEngine.exe`. The executable needs pygame-ce
bundled or installed for playable games; PyInstaller generally detects an
installed pygame-ce package.

## Cake quick reference

```cake
slice score = 0

recipe add_points(amount)
    score = score + amount
    serve score
end

on_prep
    window.open("My Game", 800, 600, 60)
    window.bg_color("#1e1e2e")
end

on_bake(dt)
    if input.key_down("LEFT") then
        player.x = player.x - 180 * dt
    end
end

on_plate
    draw.sprite(player)
    ui.text("Score: " + score, 20, 20, 28, "#ffffff")
end
```

Cake uses `--` for single-line comments, `slice` for declarations, `recipe`
for functions, `serve` for return values, and `end` to close blocks. The
interpreter exposes `window`, `camera`, `sprite`, `tilemap`, `draw`, `physics`,
`collide`, `audio`, `ui`, `input`, and opt-in `touch` namespaces.
For sprite-sheet animation, `sprite.animate(actor, [[0, 0, 32, 32], [32, 0, 32, 32]], 8)`
uses source rectangles; a list of image paths works as frame files. Set
`actor.hitbox = {"shape": "circle", "radius": 12}` for circular collision,
or leave it unset for AABB collision.

## Project workspace

`DemoPlatformer.cke/` is a sample platformer. More games are in `examples/`
(3D cube hunt, Tetris, a survival shooter and LAN chat):

```sh
python main.py examples/CubeHunt3D.cke
```

Use **Import Assets**, **Run (F5)** or **Export Final Product** in the editor.
The Windows file association setting writes only under the current user's
registry hive.

## Basic 3D

`three.camera(x, y, z, yaw)`, `three.turn(degrees)`, `three.walk(forward, sideways)`,
`three.x()`, `three.z()`, `three.box(x, y, z, width, height, depth, color)` and
`three.render()`. Boxes only: no models, textures or physics.

## Local multiplayer

`net.host()`, `net.join(ip)`, `net.send(value)`, `net.receive()`, `net.connected()`,
`net.players()`, `net.my_ip()` and `net.close()`. For trusted local networks only:
there is no password or encryption.

Run the focused standard-library tests with:

```sh
python -m unittest discover -s tests -v
```
