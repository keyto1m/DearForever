"""Regression tests for format detection and lossless merges."""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_vault import build_vault

STAMP = "2026-01-01T00:00:00Z"


def claude(ids):
    return [dict(uuid="c1", name="Example", created_at=STAMP, chat_messages=[
        dict(uuid=i, sender="human", text="text " + i, created_at=STAMP) for i in ids])]


def cc(ids):
    return "\n".join(json.dumps(dict(type="user", sessionId="s", uuid=i, timestamp=STAMP,
                                     message=dict(content="text " + i))) for i in ids)


class ImportSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault = self.root / "vault"

    def archive(self, name, files):
        path = self.root / name
        with zipfile.ZipFile(path, "w") as z:
            for key, value in files.items():
                z.writestr(key, json.dumps(value))
        return str(path)

    def chat_text(self):
        return "".join(p.read_text("utf8") for p in (self.vault / "_data").glob("c_*.js"))

    def test_claude_merge_never_drops_messages(self):
        build_vault([self.archive("a.zip", {"conversations.json": claude(["one", "two"])})], str(self.vault))
        with self.assertRaises(RuntimeError):
            build_vault([self.archive("b.zip", {"conversations.json": claude(["one"])})], str(self.vault), merge=True)
        self.assertIn("text two", self.chat_text())
        build_vault([self.archive("c.zip", {"conversations.json": claude(["one", "two", "three"])})],
                    str(self.vault), merge=True)
        self.assertIn("text three", self.chat_text())

    def test_claude_code_merge_never_drops_messages(self):
        folder = self.root / "sessions"
        folder.mkdir()
        session = folder / "s.jsonl"
        session.write_text(cc(["one", "two"]), "utf8")
        build_vault([str(folder)], str(self.vault))
        session.write_text(cc(["one"]), "utf8")
        with self.assertRaises(RuntimeError):
            build_vault([str(folder)], str(self.vault), merge=True)
        self.assertIn("text two", self.chat_text())

    def test_uploaded_gemini_json_does_not_hide_chats(self):
        chat = dict(id="a", title="Example", create_time=1700000000, mapping={"r": dict(
            id="r", parent=None, message=dict(author=dict(role="user"), create_time=1700000000,
                                              content=dict(content_type="text", parts=["hello"])))})
        for i, rows in enumerate(([chat], claude(["hello"]))):
            self.vault = self.root / f"vault{i}"
            build_vault([self.archive(f"{i}.zip", {"file-abc-gemini_config.json": {"k": 1},
                                                   "conversations.json": rows})], str(self.vault))
            self.assertIn("hello", self.chat_text())

    def test_claude_code_folder_skips_unrecognized_first_file(self):
        folder = self.root / "sessions"
        folder.mkdir()
        (folder / "0.jsonl").write_text('{"type":"summary"}\nnot json', "utf8")
        (folder / "1.jsonl").write_text(cc(["one"]), "utf8")
        build_vault([str(folder)], str(self.vault))
        self.assertIn("text one", self.chat_text())


if __name__ == "__main__":
    unittest.main()
