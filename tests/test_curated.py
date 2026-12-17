import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from curated import preview, review, apply
from build_vault import build_vault


def chat(cid, text):
    return dict(id=cid, title=cid, mapping={"n":dict(id="n",parent=None,message=dict(
        author=dict(role="user"),content=dict(content_type="text",parts=[text]),create_time=1710000000))})


def export(path, rows):
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("conversations.json",json.dumps(rows))


class TestSelection(unittest.TestCase):
    def test_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"test"
            archive = Path(tmp)/"input.zip"
            export(archive,[chat("first","old"),chat("keep","keep")])
            build_vault([str(archive)],str(out))
            rows=[chat("first","updated"),chat("yes","Meet LZ"),chat("no","blue kite"),
                  chat("job","LZfile invoice"),chat("later","LZ")]
            export(archive,rows)
            index=out/"_data/index.js"
            before=index.read_bytes()
            plan=preview(archive,out,["lz"],["blue kite"])
            self.assertEqual(list(plan["candidates"]),["yes","no","later"])
            self.assertEqual(plan["counts"]["ordinary"],1)
            review(plan,lambda _: "")
            self.assertEqual(before,index.read_bytes())
            self.assertFalse((out/"_data/selection.json").exists())
            with self.assertRaises(ValueError):
                apply(plan,["job"],[])
            answers=iter(["1","2","YES"])
            review(plan,lambda _:next(answers))
            self.assertIn("updated",(out/"_data/c_chatgpt_first.js").read_text("utf8"))
            self.assertEqual(set(p.stem for p in (out/"_data").glob("c_*.js")),
                             {"c_chatgpt_first","c_chatgpt_keep","c_chatgpt_yes"})
            with self.assertRaises(RuntimeError):
                apply(plan,[],[])
            with self.assertRaises(ValueError):
                build_vault([str(archive)],str(out),merge=True)
            again=preview(archive,out,None,None)
            self.assertEqual(list(again["candidates"]),["later"])
            self.assertEqual(again["counts"]["excluded"],1)
            self.assertEqual(again["updates"],{})
            apply(again,[],["later"])
            rows[0]=chat("first","another change")
            export(archive,rows)
            plan=preview(archive,out,None,None)
            self.assertEqual(plan["counts"]["changed"],1)
            self.assertFalse(plan["candidates"])
            apply(plan,[],[])
            self.assertIn("another change",(out/"_data/c_chatgpt_first.js").read_text("utf8"))
