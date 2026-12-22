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

    def test_single_line_user_message_pad_disabled(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), pad_lines=False
        )
        chunk = b"\x1b[2K\r\x1b[1;38;2;243;246;251m> hello\x1b[0m\r\n"
        out = f.feed(chunk)
        self.assertTrue(f.needs_timeout())
        self.assertEqual(f.flush(), b"")
        lines = out.split(b"\r\n")
        self.assertEqual(len(lines), 2)  # 1 line + trailing empty after \r\n
        self.assertIn(b"> hello", lines[0])
        self.assertIn(self.bg, lines[0])
        self.assertTrue(lines[0].endswith(b"\x1b[K\x1b[0m"))
        self.assertFalse(f.needs_timeout())

    def test_single_line_user_message_padded_by_default_and_closed_on_flush(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54)
        )
        chunk = b"\x1b[2K\r\x1b[1;38;2;243;246;251m> hello\x1b[0m\r\n"
        out = f.feed(chunk)
        self.assertTrue(f.needs_timeout())
        out += f.flush()
        lines = out.split(b"\r\n")
        self.assertEqual(lines[0], b"\x1b[2K\r" + self.bar)
        self.assertIn(b"> hello", lines[1])
        self.assertTrue(lines[1].endswith(b"\x1b[K\x1b[0m"))
        self.assertEqual(lines[2], self.bar)
        self.assertFalse(f.needs_timeout())

    def test_dynamic_non_prompt_and_cursor_positioned_userfg_lines_untouched(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=False
        )
        # Dynamic status / attachment echo without leading `> `
        dynamic_line = b"\x1b[38;2;243;246;251m[tokenizer.json]  hello\x1b[0m\r\n"
        self.assertEqual(f.feed(dynamic_line), dynamic_line)

        # Partial differential redraw using cursor column positioning (CHA / CUF / CUP col > 1)
        cha_line = b"\x1b[3G\x1b[1;38;2;243;246;251m> partial\x1b[0m\r\n"
        cuf_line = b"\x1b[2C\x1b[1;38;2;243;246;251m> partial\x1b[0m\r\n"
        cup_col_gt1 = b"\x1b[5;10H\x1b[1;38;2;243;246;251m> partial\x1b[0m\r\n"
        self.assertEqual(f.feed(cha_line), cha_line)
        self.assertEqual(f.feed(cuf_line), cuf_line)
        self.assertEqual(f.feed(cup_col_gt1), cup_col_gt1)

    def test_user_message_after_no_newline_footer_and_col1_positioning_or_inline_cuf(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        # 1. Idle footer without trailing \n sets in_mid_line=True;
        #    next chunk starts directly with cursor-up + \r + user message.
        f.feed(b"\x1b[38;2;107;120;145m? for shortcuts   auto \xc2\xb7 Gemini Neon\x1b[0m")
        out1 = f.feed(b"\x1b[4A\x1b[2K\r\x1b[1;38;2;243;246;251m> OK\xef\xbc\x8c\x1b[2C\xe5\xa6\x82\xe4\xbd\x95\xe5\x81\x9a\xe6\x8e\xa2\xe9\x92\x88\xef\xbc\x9f\x1b[0m\r\n")
        out1 += f.flush()
        self.assertIn(self.bg, out1)
        self.assertIn(b"OK\xef\xbc\x8c" + self.bg + b"  \xe5\xa6\x82\xe4\xbd\x95", out1)
        self.assertNotIn(b"\x1b[2C", out1)

        # 2. Explicit column-1 CUP/CHA (\x1b[12;1H, \x1b[1G) is a full line, not mid-line diff.
        out2 = f.feed(b"\x1b[12;1H\x1b[2K\x1b[1;38;2;243;246;251m> col1 cup\x1b[0m\r\n") + f.flush()
        self.assertIn(self.bg, out2)
        out3 = f.feed(b"\x1b[1G\x1b[1;38;2;243;246;251m> col1 cha\x1b[0m\r\n") + f.flush()
        self.assertIn(self.bg, out3)

        # 3. Chunk split between \x1b[2K\r and incomplete userFg SGR must still style the line.
        p1 = f.feed(b"\x1b[2K\r\x1b[1;38;2;243;")
        p2 = f.feed(b"246;251m> split sgr\x1b[0m\r\n") + f.flush()
        self.assertIn(self.bg, p1 + p2)
        self.assertIn(b"> split sgr", p1 + p2)

    def test_subsequent_cursor_up_redraw_and_composer_untouched(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        f.feed(b"\x1b[1;38;2;243;246;251m> hello\x1b[0m\r\n")
        self.assertEqual(f.flush(), self.bar + b"\r\n")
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

    def test_multiline_user_message_with_internal_blank_lines_stays_one_block(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
        )
        chunk = (
            b"\x1b[1;38;2;243;246;251m> cd /repo\x1b[0m\r\n"
            b"\x1b[0m\r\n"
            b"\x1b[38;2;243;246;251m  python - <<'PY'\x1b[0m\r\n"
            b"\x1b[38;2;243;246;251m  import inspect\x1b[0m\r\n"
            b"  \r\n"
            b"\x1b[38;2;243;246;251m  print('ok')\x1b[0m\r\n"
            b"\r\n"
            b"  agent reply\r\n"
        )
        lines = f.feed(chunk).split(b"\r\n")
        # 0: top bar, 1: > cd /repo, 2: internal blank bar, 3: python, 4: import,
        # 5: internal blank bar, 6: print, 7: bottom bar, 8: trailing blank (uncolored), 9: agent reply
        self.assertEqual(lines[0], self.bar)
        self.assertIn(b"> cd /repo", lines[1])
        self.assertEqual(lines[2], self.bar)
        self.assertIn(b"python - <<'PY'", lines[3])
        self.assertIn(self.bg, lines[3])
        self.assertIn(b"import inspect", lines[4])
        self.assertEqual(lines[5], self.bar)
        self.assertIn(b"print('ok')", lines[6])
        self.assertIn(self.bg, lines[6])
        self.assertEqual(lines[7], self.bar)
        self.assertEqual(lines[8], b"")
        self.assertEqual(lines[9], b"  agent reply")

    def test_large_multiline_user_message_split_across_1kb_pty_chunks_stays_single_block(self):
        # Simulates a multi-thread py-spy stack trace split across macOS ~1KB PTY reads,
        # including flush-left lines (`Thread ...`), internal blank lines, and mid-line cuts.
        raw_lines = [b"\x1b[1;38;2;243;246;251m> py-spy dump output:\x1b[0m\r\n"]
        for tid in range(4):
            raw_lines.append(b"\x1b[0m\r\n")
            raw_lines.append(
                f'\x1b[1;38;2;243;246;251mThread {181540 + tid} (idle): "Worker{tid}"\x1b[0m\r\n'.encode()
            )
            for frame in range(15):
                raw_lines.append(
                    f"\x1b[1;38;2;243;246;251m    0x1aa{tid}{frame:02x} (python3.12)\x1b[0m\r\n".encode()
                )
        raw_lines.append(b"\r\n")
        raw_lines.append(b"\x1b[38;2;143;157;184m\xe2\x97\x8b Thought for 2s\x1b[0m\r\n")
        payload = b"".join(raw_lines)

        for chunk_size in (13, 64, 257, 1024):
            f = self.mod.AnsiUserBlockFilter(
                marker_rgb=(243, 246, 251), bg_rgb=(38, 43, 54), fill_eol=True, pad_lines=True
            )
            out = bytearray()
            for i in range(0, len(payload), chunk_size):
                out.extend(f.feed(payload[i : i + chunk_size]))
            out.extend(f.flush())

            out_lines = bytes(out).split(b"\r\n")
            # Top bar at index 0, all 4 Thread headers + all 60 frames painted with self.bg
            self.assertEqual(out_lines[0], self.bar, f"chunk_size={chunk_size}")
            thread_lines = [ln for ln in out_lines if b"Thread 18154" in ln]
            frame_lines = [ln for ln in out_lines if b"(python3.12)" in ln]
            self.assertEqual(len(thread_lines), 4, f"chunk_size={chunk_size}")
            self.assertEqual(len(frame_lines), 60, f"chunk_size={chunk_size}")
            for ln in thread_lines + frame_lines:
                self.assertIn(self.bg, ln, f"missing bg on {ln!r} (chunk_size={chunk_size})")
            # Exactly 1 top bar + 4 internal blank bars + 1 bottom bar = 6 gray bars total
            self.assertEqual(out_lines.count(self.bar), 6, f"chunk_size={chunk_size}")
            # Trailing blank line before Thought is NOT colored
            self.assertEqual(out_lines[-3], b"", f"chunk_size={chunk_size}")
            self.assertIn(b"Thought for 2s", out_lines[-2])
            self.assertNotIn(self.bg, out_lines[-2])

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

    def test_screen_bg_preserves_inline_code_and_never_invents_erase_eol(self):
        screen_bg = b"\x1b[48;2;22;25;34m"
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251),
            bg_rgb=(38, 43, 54),
            fill_eol=True,
            pad_lines=False,
            screen_bg_rgb=(22, 25, 34),
        )
        # Normal line with inline code pill (`48;5;236`) and combined SGR reset+bg (`0;48;5;236`)
        line = (
            b"\x1b[0m\x1b[38;2;237;242;247mtext "
            b"\x1b[0;38;2;108;182;255;48;5;236mcode\x1b[0m end\x1b[K\r\n"
        )
        out = f.feed(line)
        # Combined SGR ending with 48;5;236 must NOT be overwritten by screen_bg before `code`
        self.assertIn(b"\x1b[0;38;2;108;182;255;48;5;236mcode", out)
        # Reset after `code` restores screen_bg
        self.assertIn(b"code\x1b[0m" + screen_bg + b" end", out)
        # Existing \x1b[K emitted by agy is primed with screen_bg
        self.assertIn(screen_bg + b"\x1b[K", out)

        # Partial shimmer / action-dot updates WITHOUT \x1b[K must NEVER have \x1b[K invented
        shimmer = b"\x1b[0m\x1b[1A\x1b[10G\x1b[38;2;108;182;255mbandwi\x1b[0m\r\n"
        shimmer_out = f.feed(shimmer)
        self.assertNotIn(b"\x1b[K", shimmer_out)
        self.assertIn(b"bandwi\x1b[0m" + screen_bg, shimmer_out)

        action_dot = b"\x1b[0m\x1b[38;2;253;214;99m\xe2\x97\x8f\x1b[0m\r\n"
        self.assertNotIn(b"\x1b[K", f.feed(action_dot))

        # Bare newline (cursor-down skip) must NOT invent \x1b[K
        self.assertEqual(f.feed(b"\r\n"), b"\r\n")

        # User message line still gets AGY_USER_BG, then restores screen_bg after \x1b[0m
        user_line = b"\x1b[1;38;2;243;246;251m\x1b[48;2;22;25;34m> hello\x1b[0m\r\n"
        user_out = f.feed(user_line)
        self.assertIn(self.bg + b"> hello", user_out)
        self.assertTrue(user_out.endswith(self.bg + b"\x1b[K\x1b[0m" + screen_bg + b"\r\n"))

        # Alt-screen resets bg on entry and restores screen_bg on exit
        alt_enter = b"\x1b[?1049h\x1b[0mmodal\r\n"
        alt_leave = b"\x1b[?1049l\r\n"
        self.assertTrue(f.feed(alt_enter).startswith(b"\x1b[0m\x1b[?1049h"))
        self.assertTrue(f.feed(alt_leave).endswith(screen_bg))

    def test_resolve_screen_bg_herdr_auto_and_override(self):
        orig_env = {
            k: self.mod.os.environ.get(k)
            for k in ("HERDR_ENV", "AGY_SCREEN_BG", "AGY_HERDR_FILL_BG")
        }
        try:
            for k in orig_env:
                self.mod.os.environ.pop(k, None)
            self.assertIsNone(self.mod.resolve_screen_bg())

            self.mod.os.environ["HERDR_ENV"] = "1"
            self.assertEqual(self.mod.resolve_screen_bg(), (22, 25, 34))

            self.mod.os.environ["AGY_HERDR_FILL_BG"] = "0"
            self.assertIsNone(self.mod.resolve_screen_bg())

            self.mod.os.environ["AGY_SCREEN_BG"] = "#1a1b26"
            self.assertEqual(self.mod.resolve_screen_bg(), (26, 27, 38))

            self.mod.os.environ["AGY_SCREEN_BG"] = "off"
            self.assertIsNone(self.mod.resolve_screen_bg())
        finally:
            for k, v in orig_env.items():
                if v is None:
                    self.mod.os.environ.pop(k, None)
                else:
                    self.mod.os.environ[k] = v

    def test_split_utf8_and_osc_across_chunks_not_corrupted_by_screen_bg(self):
        f = self.mod.AnsiUserBlockFilter(
            marker_rgb=(243, 246, 251),
            bg_rgb=(38, 43, 54),
            fill_eol=True,
            pad_lines=True,
            screen_bg_rgb=(22, 25, 34),
        )
        # Split 3-byte UTF-8 `。` (\xe3\x80\x82) and `─` (\xe2\x94\x80) across two chunks
        full_text = "测试）".encode("utf-8") + "。".encode("utf-8")
        c1 = b"\x1b[0m" + full_text[:-1]  # ends with \xe3\x80
        c2 = full_text[-1:] + b"\x1b[0m\r\n"  # starts with \x82
        combined = f.feed(c1) + f.feed(c2)
        # Must decode cleanly as valid UTF-8 with ZERO replacement chars
        decoded = combined.decode("utf-8")
        self.assertIn("测试）。", decoded)
        self.assertNotIn("\ufffd", decoded)

        # Split divider `─` (\xe2\x94\x80) across chunks
        div = ("─" * 10).encode("utf-8")
        out_div = f.feed(b"\x1b[38;2;76;86;110m" + div[:14]) + f.feed(div[14:] + b"\x1b[0m\r\n")
        self.assertIn("──────────", out_div.decode("utf-8"))

        # Split OSC 8 hyperlink across chunks
        osc_a = b"\x1b[0m\x1b]8;;file:///tmp/test_filter"
        osc_b = b".py\x07test_filter.py\x1b]8;;\x07\x1b[0m\r\n"
        out_osc = f.feed(osc_a) + f.feed(osc_b)
        self.assertIn(b"\x1b]8;;file:///tmp/test_filter.py\x07test_filter.py\x1b]8;;\x07", out_osc)

    def test_ensure_agent_process_identity_reexec_args(self):
        calls = []
        orig_execve = self.mod.os.execve
        orig_argv = list(self.mod.sys.argv)
        orig_marker = self.mod.os.environ.pop("_AGY_CODEX_REEXEC", None)
        try:
            self.mod.sys.argv = ["/Users/test/.local/bin/agyc", "--conversation", "abc"]
            self.mod.os.execve = lambda exe, argv, env: calls.append((exe, argv, env))
            self.mod.ensure_agent_process_identity()
            self.assertEqual(len(calls), 1)
            _exe, argv, env = calls[0]
            self.assertEqual(argv[0], "agy")
            self.assertEqual(os.path.basename(argv[1]), "agy")
            self.assertEqual(argv[2:], ["--conversation", "abc"])
            self.assertEqual(env.get("_AGY_CODEX_REEXEC"), "1")

            # Second pass after re-exec pops marker and does not loop
            self.mod.os.environ["_AGY_CODEX_REEXEC"] = "1"
            self.mod.ensure_agent_process_identity()
            self.assertEqual(len(calls), 1)
            self.assertNotIn("_AGY_CODEX_REEXEC", self.mod.os.environ)
        finally:
            self.mod.os.execve = orig_execve
            self.mod.sys.argv = orig_argv
            if orig_marker is not None:
                self.mod.os.environ["_AGY_CODEX_REEXEC"] = orig_marker


if __name__ == "__main__":
    unittest.main()
