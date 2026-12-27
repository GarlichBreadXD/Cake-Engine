import os
import tempfile
import unittest
import zipfile

from cake_archive import CakeArchiveError, create_project, export_game, extracted_game, open_project
from cake_lexer import CakeSyntaxError, tokenize
from cake_parser import parse
from cake_runtime import CakeInterpreter, EngineRuntime


class LexerParserTests(unittest.TestCase):
    def test_tokenizer_comments_strings_and_numbers(self):
        tokens = tokenize('slice total = 1.5 -- comment\nslice name = "cake\\n!"')
        values = [token.value for token in tokens if token.kind not in ("NEWLINE", "EOF")]
        self.assertEqual(values, ["slice", "total", "=", 1.5, "slice", "name", "=", "cake\n!"])

    def test_missing_function_end_has_line_number(self):
        with self.assertRaisesRegex(CakeSyntaxError, "Line 1.*Missing 'end' for recipe 'jump'"):
            parse("recipe jump()\n    serve 1")

    def test_parse_sample_program(self):
        with open("DemoPlatformer.cke/main.cke", encoding="utf-8") as source_file:
            program = parse(source_file.read())
        self.assertGreater(len(program.body), 5)


class InterpreterTests(unittest.TestCase):
    def test_recipes_conditions_and_repeat(self):
        source = """
slice score = 0
recipe add_points(amount)
    repeat amount times
        score = score + 2
    end
    serve score
end
if add_points(3) == 6 then
    score = score + 1
else
    score = 99
end
"""
        interpreter = CakeInterpreter(source, output=lambda *_: None)
        values = interpreter.execute()
        self.assertEqual(values["score"], 7)

    def test_hooks_and_safe_engine_namespaces(self):
        source = """slice answer = 0
on_prep
    answer = 42
end
"""
        interpreter = CakeInterpreter(source, output=lambda *_: None)
        interpreter.execute()
        interpreter.run_hook("on_prep")
        self.assertEqual(interpreter.global_env.get("answer"), 42)

    def test_demo_platformer_jump_and_coin_collection(self):
        workspace = os.path.abspath("DemoPlatformer.cke")
        with open(os.path.join(workspace, "main.cke"), encoding="utf-8") as source_file:
            source = source_file.read()
        runtime = EngineRuntime(workspace=workspace)
        interpreter = CakeInterpreter(source, runtime=runtime, workspace=workspace, output=lambda *_: None)
        interpreter.execute()
        interpreter.run_hook("on_prep")
        runtime.touch.members["button"] = lambda *_args: False
        player = interpreter.global_env.get("player")
        coin = interpreter.global_env.get("coin")
        runtime.keys_pressed.add("SPACE")
        interpreter.run_hook("on_bake", 1 / 60)
        self.assertLess(player.vy, 0)
        runtime.keys_pressed.clear()
        player.x, player.y, player.vy = coin.x, coin.y, 0
        interpreter.run_hook("on_bake", 0)
        self.assertEqual(interpreter.global_env.get("score"), 1)
        self.assertFalse(coin.visible)

    def test_asset_paths_cannot_escape_workspace(self):
        runtime = EngineRuntime(workspace=os.path.abspath("DemoPlatformer.cke"))
        with self.assertRaisesRegex(ValueError, "inside the project workspace"):
            runtime._asset_path("../outside.png")

    def test_circle_hitboxes_override_sprite_aabb(self):
        runtime = EngineRuntime(workspace=os.path.abspath("DemoPlatformer.cke"))
        first = runtime.sprite_create("assets/player.png", 0, 0, 32, 32)
        second = runtime.sprite_create("assets/player.png", 32, 0, 32, 32)
        self.assertFalse(runtime.collide_check(first, second))
        first.hitbox = {"shape": "circle", "radius": 20}
        second.hitbox = {"shape": "circle", "radius": 20}
        self.assertTrue(runtime.collide_check(first, second))


class ArchiveTests(unittest.TestCase):
    def test_project_export_and_game_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = create_project(temporary, "Bread Quest", "1.2.0", "Hybrid")
            project.save_source("slice answer = 42\n")
            game_path = export_game(project)
            self.assertEqual(os.path.basename(game_path), "Bread-Quest-1.2.0.cake")
            with extracted_game(game_path) as (workspace, metadata, source):
                self.assertEqual(metadata["name"], "Bread Quest")
                self.assertEqual(source, "slice answer = 42\n")
                self.assertTrue(os.path.isfile(os.path.join(workspace, "project.json")))
            reopened = open_project(project.path)
            try:
                self.assertEqual(reopened.source, "slice answer = 42\n")
            finally:
                reopened.close()

    def test_rejects_zip_path_traversal(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = os.path.join(temporary, "unsafe.cke")
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../outside", "bad")
            with self.assertRaises(CakeArchiveError):
                open_project(archive_path)

    def test_zip_backed_project_saves_changes_to_original(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder_project = create_project(temporary, "Archive Project")
            archive_path = os.path.join(temporary, "editable.cke")
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for current, _directories, filenames in os.walk(folder_project.workspace):
                    for filename in filenames:
                        path = os.path.join(current, filename)
                        archive.write(path, os.path.relpath(path, folder_project.workspace))
            editable = open_project(archive_path)
            editable.save_source("slice saved = true\n")
            editable.save()
            editable.close()
            reopened = open_project(archive_path)
            try:
                self.assertEqual(reopened.source, "slice saved = true\n")
            finally:
                reopened.close()


if __name__ == "__main__":
    unittest.main()
