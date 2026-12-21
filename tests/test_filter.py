import importlib.machinery
import importlib.util
import json
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_PATH = os.path.join(REPO_ROOT, "bin", "agy-codex")
THEME_PATH = os.path.join(REPO_ROOT, "themes", "ghostty-codex.json")
PLUGIN_PATH = os.path.join(REPO_ROOT, "plugin.json")


def load_agy_codex_module():
    loader = importlib.machinery.SourceFileLoader("agy_codex", BIN_PATH)
    spec = importlib.util.spec_from_loader("agy_codex", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestAgyCodexTheme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_agy_codex_module()
        cls.bg = b"\x1b[48;2;38;43;54m"
        cls.bar = cls.bg + b"\x1b[K\x1b[0m"
        cls.div = b"\x1b[38;2;76;86;110m" + ("─" * 120).encode("utf-8") + b"\x1b[0m"
        cls.composer = (
            b"\x1b[38;2;243;246;251m \x1b[38;2;108;182;255m>\x1b[0m "
            b"\x1b[38;2;143;157;184mAuto mode\x1b[0m"
        )

    def test_json_manifests_valid(self):
        with open(PLUGIN_PATH, encoding="utf-8") as fp:
            manifest = json.load(fp)
        self.assertEqual(manifest["name"], "agy-codex-theme")

        with open(THEME_PATH, encoding="utf-8") as fp:
            theme = json.load(fp)
        self.assertEqual(theme["name"], "ghostty-codex")
        self.assertEqual(theme["colors"]["userFg"], "#f3f6fb")
        self.assertEqual(theme["colors"]["border"], "#4c566e")

    def test_single_line_user_message_padded_and_closed_in_same_chunk(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        chunk = b"\x1b[2K\r\x1b[1;38;2;243;246;251m> hello\x1b[0m\r\n"
        lines = f.feed(chunk).split(b"\r\n")
        self.assertEqual(lines[0], b"\x1b[2K\r" + self.bar)
        self.assertIn(b"> hello", lines[1])
        self.assertTrue(lines[1].endswith(b"\x1b[K\x1b[0m"))
        self.assertEqual(lines[2], self.bar)
        self.assertFalse(f.needs_timeout())

    def test_subsequent_cursor_up_redraw_and_composer_untouched(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        f.feed(b"\x1b[1;38;2;243;246;251m> hello\x1b[0m\r\n")
        next_chunk = (
            b"\x1b[4A\x1b[2K\r  Hello! How can I help you today?\r\n"
            + self.div
            + b"\r\n"
            + self.composer
            + b"\r\n"
            + self.div
            + b"\r\n"
        )
        self.assertEqual(f.feed(next_chunk), next_chunk)

    def test_multiline_user_message_merges_into_single_block(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        chunk = (
            b"\x1b[1;38;2;243;246;251m> line one\x1b[0m\r\n"
            b"\x1b[38;2;243;246;251m  line two\x1b[0m\r\n"
            b"  reply\r\n"
        )
        lines = f.feed(chunk).split(b"\r\n")
        self.assertEqual(lines[0], self.bar)
        self.assertIn(b"> line one", lines[1])
        self.assertIn(b"  line two", lines[2])
        self.assertEqual(lines[3], self.bar)
        self.assertEqual(lines[4], b"  reply")

    def test_alt_screen_passthrough(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        alt = b"\x1b[?1049h\x1b[38;2;243;246;251m> modal\x1b[0m\r\n\x1b[?1049l"
        self.assertEqual(f.feed(alt), alt)

    def test_cli_subcommands_passthrough(self):
        self.assertTrue(self.mod.should_passthrough(["agyc", "update"]))
        self.assertTrue(self.mod.should_passthrough(["agyc", "--version"]))
        self.assertTrue(self.mod.should_passthrough(["agyc", "-p", "hi"]))


if __name__ == "__main__":
    unittest.main()
