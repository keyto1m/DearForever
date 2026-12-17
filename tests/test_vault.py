import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
from build_vault import build_vault


def _make_chatgpt_zip(zip_path, convs, extra_files=None):
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("conversations-000.json", json.dumps(convs))
        for k, v in (extra_files or {}).items():
            zf.writestr(k, v)


class TestAIChatVault(unittest.TestCase):
    def test_windows_redirected_output(self):
        env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252:strict")
        with tempfile.TemporaryDirectory() as tmp:
            archive = os.path.join(tmp, "sample.zip")
            _make_chatgpt_zip(archive, [{"id": "sample", "mapping": {}}])
            for mode in ("cli", "import"):
                args = ["build_vault.py", archive, "-o", os.path.join(tmp, mode)]
                if mode == "import":
                    args = ["-c", "import sys, build_vault as v; "
                            "v.build_vault([sys.argv[1]], sys.argv[2]); "
                            "assert sys.stdout.encoding == 'cp1252'", archive, os.path.join(tmp, mode)]
                result = subprocess.run([sys.executable, *args], cwd=REPO_ROOT,
                                        capture_output=True, env=env, check=True)
                self.assertIn("完成", result.stdout.decode("utf-8"))

    def test_combined_three_platforms_tables_and_dat_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Minimal valid 1x1 PNG bytes disguised as .dat
            png_magic = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            cgpt_zip = os.path.join(tmp, "chatgpt_sample.zip")
            cgpt_data = [
                {
                    "id": "cgpt-001",
                    "conversation_id": "cgpt-001",
                    "title": "Sample Project Chat",
                    "create_time": 1744000000.0,
                    "update_time": 1780000000.0,  # polluted later move time
                    "conversation_template_id": "g-p-demo1234",
                    "is_archived": False,
                    "current_node": "n2",
                    "mapping": {
                        "n1": {
                            "parent": None,
                            "message": {
                                "author": {"role": "user"},
                                "create_time": 1744000000.0,
                                "content": {
                                    "parts": [
                                        "Hello ChatGPT! **Bold** test.",
                                        {"content_type": "image_asset_pointer", "asset_pointer": "file-service://file-DemoImg01"},
                                    ]
                                },
                            },
                        },
                        "n2": {
                            "parent": "n1",
                            "message": {
                                "author": {"role": "assistant"},
                                "create_time": 1744000010.0,
                                "content": {"parts": ["Reply:\n\n| ColA | ColB |\n| --- | --- |\n| 1 | 2 |"]},
                            },
                        },
                    },
                }
            ]
            _make_chatgpt_zip(cgpt_zip, cgpt_data, {"file-DemoImg01.dat": png_magic})

            claude_zip = os.path.join(tmp, "claude_sample.zip")
            claude_convs = [
                {
                    "uuid": "cl-001",
                    "name": "Sample Claude Story",
                    "project_uuid": "proj-abc",
                    "created_at": "2026-02-01T10:00:00Z",
                    "updated_at": "2026-02-02T12:00:00Z",
                    "chat_messages": [
                        {"uuid": "m1", "sender": "human", "created_at": "2026-02-01T10:00:05Z", "content": [{"type": "text", "text": "Write a poem."}]},
                        {"uuid": "m2", "sender": "assistant", "created_at": "2026-02-01T10:00:15Z", "content": [{"type": "text", "text": "Silver light upon the sea."}]},
                    ],
                }
            ]
            with zipfile.ZipFile(claude_zip, "w") as zf:
                zf.writestr("conversations.json", json.dumps(claude_convs))
                zf.writestr("projects.json", json.dumps([{"uuid": "proj-abc", "name": "Creative Writing"}]))

            cc_dir = os.path.join(tmp, "cc_proj")
            os.makedirs(cc_dir, exist_ok=True)
            with open(os.path.join(cc_dir, "sess-001.jsonl"), "w", encoding="utf-8") as cf:
                cf.write(json.dumps({"type": "user", "sessionId": "sess-001", "timestamp": "2026-03-01T09:00:00Z", "message": {"content": "Fix tables"}}) + "\n")
                cf.write(json.dumps({"type": "assistant", "sessionId": "sess-001", "timestamp": "2026-03-01T09:01:00Z", "message": {"content": [{"type": "text", "text": "Tables done."}]}}) + "\n")

            out_dir = os.path.join(tmp, "vault_out")
            build_vault([cgpt_zip, claude_zip, cc_dir], out_dir, chunks=2)

            with open(os.path.join(out_dir, "_data", "c_chatgpt_cgpt-001.js"), encoding="utf-8") as f:
                cgpt_js = f.read()
            self.assertIn("<table><thead><tr><th>ColA</th><th>ColB</th></tr></thead>", cgpt_js)
            self.assertIn('"u_date":"2025-04-07"', cgpt_js)
            self.assertIn("_data/images/file-DemoImg01.png", cgpt_js)
            self.assertTrue(os.path.isfile(os.path.join(out_dir, "_data", "images", "file-DemoImg01.png")))

    def test_merge_dedup_folder_move_backup_and_corrupt_abort(self):
        """Item 2: --merge deduplicates by ID across folders, creates .bak, and aborts on corrupt index."""
        with tempfile.TemporaryDirectory() as tmp:
            z1 = os.path.join(tmp, "v1.zip")
            z2 = os.path.join(tmp, "v2.zip")
            base_conv = {
                "id": "move-001",
                "conversation_id": "move-001",
                "title": "Movable Chat",
                "create_time": 1744000000.0,
                "update_time": 1744000010.0,
                "conversation_template_id": "g-p-folderA",
                "is_archived": False,
                "current_node": "n1",
                "mapping": {
                    "n1": {
                        "parent": None,
                        "message": {"author": {"role": "user"}, "create_time": 1744000000.0, "content": {"parts": ["hello"]}},
                    }
                },
            }
            _make_chatgpt_zip(z1, [base_conv])

            out_dir = os.path.join(tmp, "vault")
            build_vault([z1], out_dir, chunks=1)

            # Move same chat ID to folderB in v2 and merge
            moved_conv = dict(base_conv, conversation_template_id="g-p-folderB")
            _make_chatgpt_zip(z2, [moved_conv])
            build_vault([z2], out_dir, chunks=1, merge=True)

            # Verify backup was created
            self.assertTrue(os.path.isfile(os.path.join(out_dir, "_data", "index.js.bak")))

            # Verify strict deduplication: chat only exists in folderB, folderA removed
            with open(os.path.join(out_dir, "_data", "index.js"), encoding="utf-8") as f:
                idx = json.loads(f.read().split("=", 1)[1].strip().rstrip(";"))
            self.assertEqual(idx["total_chats"], 1)
            self.assertEqual(idx["total_folders"], 1)
            self.assertEqual(idx["folders"][0]["id"], "chatgpt:g-p-folderB")

            # Corrupt index.js -> --merge MUST raise RuntimeError and stop
            with open(os.path.join(out_dir, "_data", "index.js"), "w", encoding="utf-8") as f:
                f.write("CORRUPTED_GARBAGE")
            with self.assertRaises(RuntimeError):
                build_vault([z2], out_dir, chunks=1, merge=True)

    def test_legacy_xy_localstorage_migration_and_import_normalization(self):
        """Item 1: auto-migrate xy_offline_chatgpt_* and normalize legacy unprefixed IDs."""
        tpl = os.path.join(REPO_ROOT, "template", "vault.html")
        with open(tpl, "r", encoding="utf-8") as f:
            html_src = f.read()

        # Extract normChatId, normFolderId, and migrateLegacyXY block and execute in Node with mock localStorage
        start = html_src.index("const KEYS = {")
        end = html_src.index("const customNames = loadJ")
        js_snippet = html_src[start:end]

        test_js = f"""
const store = new Map();
global.localStorage = {{
  getItem: k => store.has(k) ? store.get(k) : null,
  setItem: (k, v) => store.set(k, String(v)),
}};
store.set('xy_offline_chatgpt_favs_v1', JSON.stringify(['abc-123', 'claude_xyz']));
store.set('xy_offline_chatgpt_tags_v1', JSON.stringify({{ 'abc-123': ['名场面'], 'chatgpt_def': ['干货'] }}));
store.set('xy_offline_chatgpt_clips_v1', JSON.stringify([{{ chatId: 'abc-123', msgIdx: 2, excerpt: 'hi' }}]));
store.set('xy_offline_chatgpt_folder_names_v1', JSON.stringify({{ 'g-p-old1': 'MyOldFolder' }}));

{js_snippet}

const favs = JSON.parse(localStorage.getItem(KEYS.favs));
const tags = JSON.parse(localStorage.getItem(KEYS.tags));
const clips = JSON.parse(localStorage.getItem(KEYS.clips));
const names = JSON.parse(localStorage.getItem(KEYS.rename));
if (!favs.includes('chatgpt_abc-123') || !favs.includes('claude_xyz')) process.exit(2);
if (!tags['chatgpt_abc-123'] || tags['chatgpt_abc-123'][0] !== '名场面') process.exit(3);
if (!tags['chatgpt_def'] || tags['chatgpt_def'][0] !== '干货') process.exit(4);
if (clips[0].chatId !== 'chatgpt_abc-123') process.exit(5);
if (names['chatgpt:g-p-old1'] !== 'MyOldFolder') process.exit(6);
if (localStorage.getItem(KEYS.migrated) !== '1') process.exit(7);
console.log('MIGRATION_OK');
"""
        res = subprocess.run(["node", "-e", test_js], capture_output=True, text=True, check=True)
        self.assertIn("MIGRATION_OK", res.stdout)

    def test_multi_branch_longest_default_alt_branches_search_and_accounting(self):
        """Multi-branch: pick longest branch (not short current_node), keep alt_branches, index all in search, report accounting."""
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, "branched.zip")
            conv = {
                "id": "br-001",
                "conversation_id": "br-001",
                "title": "Branched Chat",
                "create_time": 1744000000.0,
                "update_time": 1744000100.0,
                "conversation_template_id": "g-p-branch",
                "is_archived": False,
                "current_node": "short_leaf",  # intentionally points to short 2-msg stub!
                "mapping": {
                    "root": {"parent": None, "message": None},
                    "m1": {"parent": "root", "message": {"author": {"role": "user"}, "create_time": 1744000001.0, "content": {"parts": ["Shared opening"]}}},
                    "short_leaf": {"parent": "m1", "message": {"author": {"role": "assistant"}, "create_time": 1744000002.0, "content": {"parts": ["Short stub unique keywordXYZ"]}}},
                    "empty_node": {"parent": "m1", "message": {"author": {"role": "assistant"}, "create_time": 1744000003.0, "content": {"content_type": "thoughts", "parts": [""]}}},
                    "m2": {"parent": "empty_node", "message": {"author": {"role": "assistant"}, "create_time": 1744000004.0, "content": {"parts": ["Long branch reply 1"]}}},
                    "m3": {"parent": "m2", "message": {"author": {"role": "user"}, "create_time": 1744000005.0, "content": {"parts": ["Long branch follow-up"]}}},
                    "long_leaf": {"parent": "m3", "message": {"author": {"role": "assistant"}, "create_time": 1744000006.0, "content": {"parts": ["Long branch final reply"]}}},
                },
            }
            _make_chatgpt_zip(z, [conv])
            out_dir = os.path.join(tmp, "out")
            build_vault([z], out_dir, chunks=1)

            with open(os.path.join(out_dir, "_data", "c_chatgpt_br-001.js"), encoding="utf-8") as f:
                raw = f.read()
            obj = json.loads(raw[raw.find("(") + 1 : raw.rfind(")")])

            # Longest branch (4 msgs) must be main, NOT the 2-msg current_node!
            self.assertEqual(obj["msgs"], 4)
            self.assertIn("Long branch final reply", obj["html"])
            # Short branch diverged tail (1 msg) must be preserved in alt_branches
            self.assertEqual(len(obj["alt_branches"]), 1)
            self.assertIn("keywordXYZ", obj["alt_branches"][0]["html"])
            # Exact accounting: 6 user/assistant nodes total, 5 included, 1 skipped (纯思考过程节点)
            self.assertEqual(obj["export_msgs"], 6)
            self.assertEqual(obj["included_msgs"], 5)
            self.assertEqual(obj["diff_reasons"].get("纯思考过程节点"), 1)
            # Full-text index must include alt branch text too!
            with open(os.path.join(out_dir, "_data", "ft_0.js"), encoding="utf-8") as f:
                ft = f.read()
            self.assertIn("keywordXYZ", ft)
            self.assertIn("Long branch final reply", ft)

    def test_clip_branch_node_id_and_legacy_text_reconciliation(self):
        """Paragraph clips locate by chatId+branchIdx+nodeId; legacy clips reconcile by excerpt text and flag unmatched."""
        tpl = os.path.join(REPO_ROOT, "template", "vault.html")
        with open(tpl, "r", encoding="utf-8") as f:
            html_src = f.read()

        start = html_src.index("function extractNodesFromBranchHtml")
        end = html_src.index("const getFolderName")
        js_helpers = html_src[start:end]

        test_js = f"""
// Isolated helpers use the default Chinese labels without a DOM.
const trUI = key => key;
{js_helpers}

const payload = {{
  id: 'chatgpt_c1',
  html: '<div class="msg-row user-row" data-node-id="n_root"><div class="bubble-content"><p>Opening message</p></div></div>'
      + '<div class="msg-row asst-row" data-node-id="n_main2"><div class="asst-content"><p>New longest main branch reply</p></div></div>',
  alt_branches: [
    {{
      label: '版本 2',
      html: '<div class="msg-row asst-row" data-node-id="n_alt1"><div class="asst-content"><p>Old cherished quote on branch 2</p></div></div>'
    }}
  ]
}};

// 1) New clip with explicit branchIdx=0 + nodeId='n_alt1' resolves directly to branch 0 + n_alt1
const r1 = resolveClipTarget({{ chatId: 'chatgpt_c1', branchIdx: 0, nodeId: 'n_alt1', excerpt: 'Old cherished quote' }}, payload);
if (r1.status !== 'ok' || r1.branchIdx !== 0 || r1.nodeId !== 'n_alt1') process.exit(2);

// 2) Legacy clip (no nodeId, old msgIdx=1 now shifted to branch 0!) reconciles by excerpt text to branch 0 + n_alt1
const r2 = resolveClipTarget({{ chatId: 'chatgpt_c1', msgIdx: 1, excerpt: 'Old cherished quote on branch 2' }}, payload);
if (r2.status !== 'ok' || r2.branchIdx !== 0 || r2.nodeId !== 'n_alt1' || !r2.migrated) process.exit(3);

// 3) Legacy clip whose text exists nowhere in the chat MUST return 'unmatched' (never point to wrong msgIdx!)
const r3 = resolveClipTarget({{ chatId: 'chatgpt_c1', msgIdx: 1, excerpt: 'Completely deleted or nonexistent text' }}, payload);
if (r3.status !== 'unmatched') process.exit(4);

console.log('CLIP_RECONCILE_OK');
"""
        res = subprocess.run(["node", "-e", test_js], capture_output=True, text=True, check=True)
        self.assertIn("CLIP_RECONCILE_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
