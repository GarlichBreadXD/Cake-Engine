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

`DemoPlatformer.cke/` is a complete sample project with a tilemap, player and
coin sprites, gravity, jumping, score UI, and a coin sound effect. The editor
offers Code Only, 2D Grid, and Hybrid layouts. Scene placements are emitted as
ordinary Cake source, not visual programming blocks. Use **Import Assets**,
**Bake & Run (F5)**, or **Export Final Product** in the workspace. The Windows
file association setting writes only under the current user's registry hive.

Run the focused standard-library tests with:

```sh
python -m unittest discover -s tests -v
```
