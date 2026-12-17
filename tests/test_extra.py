import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from adapters.extra import parse_extra
from build_vault import build_vault


class ExtraSources(unittest.TestCase):
    def test_combined_import_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            takeout = root / "takeout.zip"
            grok = root / "grok.zip"
            codex = root / "rollout-test.jsonl"
            now = "2025-08-01T12:00:00Z"
            event = dict(header="Gemini", title="Prompted lighthouse", time=now,
                         titleUrl="https://gemini.google.com/app/c/shared",
                         safeHtmlItem=[{"html": "<p>Sea &amp; sky</p>"}])
            with zipfile.ZipFile(takeout, "w") as z:
                z.writestr("Takeout/My Activity/Gemini Apps/MyActivity.json",
                           json.dumps([event, dict(header="Search", title="excluded")]))
            response = dict(sender="ASSISTANT", message="sailing",
                            create_time={"$date": {"$numberLong": "1754049600000"}})
            with zipfile.ZipFile(grok, "w") as z:
                z.writestr("export/prod-grok-backend.json", json.dumps({"conversations": [
                    dict(conversation=dict(id="shared", title="Trip"),
                         responses=[dict(response=response)])]}))
            events = [dict(type="session_meta", payload=dict(id="shared"))]
            for role in ("developer", "user", "assistant"):
                events.append(dict(type="response_item", timestamp=now, payload=dict(
                    type="message", role=role, content=[dict(type="input_text", text=role)])))
            events.append(dict(type="event_msg", payload=dict(message="excluded")))
            codex.write_text("\n".join(map(json.dumps, events)), encoding="utf8")
            inputs = [str(takeout), str(grok), str(codex)]
            self.assertEqual(parse_extra(takeout)[0]["messages"][1]["text"], "Sea & sky")
            self.assertEqual([m["text"] for m in parse_extra(codex)[0]["messages"]], ["user", "assistant"])
            out = root / "library"
            for merge in [False, True]:
                build_vault(inputs, str(out), merge=merge)
                data = out / "_data"
                index = json.loads((data / "index.js").read_text(encoding="utf8").split("=", 1)[1].strip().rstrip(";"))
                self.assertEqual(index["total_chats"], 3)
                self.assertEqual({c["source"] for f in index["folders"] for c in f["chats"]},
                                 {"gemini", "grok", "codex"})

            previous = (data / "index.js").read_bytes()
            codex.write_text("\n".join(map(json.dumps, events[:3])), encoding="utf8")
            with self.assertRaises(RuntimeError):
                build_vault([str(codex)], str(out), merge=True)
            self.assertEqual(previous, (data / "index.js").read_bytes())

    def test_gemini_independent_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "MyActivity.json"
            p.write_text(json.dumps([dict(header="Gemini", time=t, details=[
                dict(name="Request", value="hello"), dict(name="Response", value="world")])
                for t in ("2025-01-01", "2025-02-02")]), encoding="utf8")
            self.assertEqual(len(parse_extra(p)), 2)

