**Choose your language** under **··· → 语言 (Language)** below Theme. The reader supports 简体中文, English, 日本語, Español and Français. It remembers your choice locally. Your conversations stay in their original language.

![DearForever — Here, the day we met lives on forever.](cover.jpg)

# <img src="logo.svg" width="36" alt=""> DearForever 1.1

**Here, the day we met lives on forever.** Your AI chats, kept for good.

[中文使用说明](README.zh-CN.md) · [Release notes](RELEASE_NOTES.md) · [MIT license](LICENSE)

Build a searchable offline library from ChatGPT, Claude, Gemini, Grok, Codex and Claude Code. Open the generated page in a browser to read conversations, explore branches, and bookmark messages. The builder uses only the Python standard library.

## Try the library before importing anything

Choose **Code → Download ZIP** on GitHub, extract it and double-click **[demo.html](demo.html)**. No Python or account needed. Explore 16 fictional Chinese chats, search for **蓝色车票** and save a passage. Demo bookmarks stay separate from your own library. Switch languages under **··· → 语言**.

![DearForever demo with the reading theme and language menu open](home.png)

## Filter by source

Open **··· → Show models** and check the sources you want in the sidebar. **All** includes every source. Click the magnifying glass beside DearForever or press **Ctrl+K** (Mac **⌘K**) to open recent chats and search within the selected source. Use ↑/↓ and Enter to open a result, or Esc to close. Try **旅行** in the demo, then switch between Gemini, Grok and Codex.

### Additional text imports (preview)

- **Gemini** — Google Takeout My Activity → Gemini Apps in JSON format. Pass the ZIP or its MyActivity.json. Reads prompt titles with safeHtmlItem HTML and Request/Response details. Some exports lack answers. Events without a chat URL stay separate. HTML files and serialized userInteractions are unsupported.
- **Grok** — supply the export ZIP or prod-grok-backend.json with conversations and responses. Human and assistant messages are shown chronologically.
- **Codex** — pass a rollout JSONL or a dedicated sessions folder containing rollout-*.jsonl. Reads user and assistant response_item messages. Review your chosen files for sensitive pasted text or workspace context before importing.

These adapters have synthetic fixture coverage only. They do not reconstruct branches, media, tool calls or hidden reasoning. Keep the originals and check the results before relying on them. Pass only files you want to include, for example:

```powershell
py -3 build_vault.py ..\exports\MyActivity.json ..\exports\prod-grok-backend.json ..\exports\rollout-example.jsonl -o ..\sample-library
```

## Find the message you remember

Search for a phrase across conversations, then open a result to see the words in context. Here a blue train ticket leads back to a letter for next summer. All conversations shown here are fictional.

![Full-text search with the matching sentence highlighted](search.png)

<details>
<summary>See saved excerpts and distraction-free reading</summary>

Click a saved excerpt to return to its message.

![Two saved messages in the night theme](bookmarks.png)

Choose **白天** (Day), **夜间** (Night), **暖纸** (Warm Paper), **松绿** (Pine) or **暮紫** (Twilight) in the top-right menu. Drag the divider to resize the sidebar, or double-click it to reset. Use the sidebar icon at the top left to make room for reading. The browser remembers your choice.

![Day theme with the sidebar hidden](reading.png)

</details>

## Try it on Windows without sharing a chat

1. Install Python 3.12 for Windows if needed. Extract the ZIP with **Extract All**. Open the folder containing `build_vault.py`, type `powershell` in Explorer’s address bar and press Enter.
2. Check `py -3 --version`. If the launcher is missing, use `python` in place of `py -3`. Use a fresh extraction for this demo so the generated files have their own location.
3. Run these commands. Keep the same PowerShell window open.

```powershell
New-Item -ItemType Directory -Path ..\example-input
py -3 tests\fixture_v11.py ..\example-input
py -3 build_vault.py ..\example-input\next.zip -o ..\example-library
Start-Process ..\example-library\index.html
```

Expect two conversations. Press **Ctrl+K**, type **violet** and press Enter. Open a result and select **收藏此段** (Bookmark this message) below a message. Use **备份** (Back up) to download a JSON backup of your bookmarks.

## Build your own library

Place a trusted official export outside the program folder. Substitute your actual path, keeping quotes around paths with spaces. Use an empty output directory separate from the program. Your export and library are private, unencrypted files.

```powershell
py -3 build_vault.py "..\exports\example.zip" -o "..\my-library"
Start-Process "..\my-library\index.html"
```

You can pass multiple input paths before `-o`. Keep the HTML page and its entire `_data` folder together. The builder does not sign in, download new chats, or sync changes automatically.

## Back up, restore and move

**备份** (Back up), **合并导入** (Merge import), **恢复** (Restore) and **导记忆包** (Export memory pack) are in the **···** menu at the top right.

Before updating, click **备份** (Back up) and check that the JSON download finished. Keep the original exports, the library folder and the JSON in a safe location. Favorites, tags, excerpts and folder labels live in browser storage. After moving the folder or switching browsers, open the new page, click **合并导入** (Merge backup), and choose the saved JSON. Check a few excerpts against the original text.

Import merges marks and keeps local folder labels on conflicts. **恢复** (Restore) swaps the current state with the last pre-merge snapshot. There is one local undo slot. Browser cleanup, private browsing and storage quotas can affect persistence. A snapshot cannot replace a separate download. Edit in one window at a time. Scroll position and display preferences do not transfer.

## Choose an update method

Close the reader before updating. Allow space for a full staged copy and retain the previous version until verified.

- Full library: `py -3 build_vault.py ..\exports\later.zip -o ..\my-library --merge`. Includes new chats from the input. If an export omits earlier messages from a matching conversation the update stops, whatever the source. A successful merge keeps a previous directory.
- Reader only: `py -3 build_vault.py -o ..\my-library --reader-only`. Leaves conversation data unchanged.
- Selected ChatGPT library: use the preview below instead of a full merge. The terminal shows private excerpts. Do not share the screen or logs.

```powershell
py -3 curated.py ..\exports\later.zip -o ..\my-library --name "North Star" --phrase "meteor shower"
```

Add `--review` to the same command to choose entries. Use **V 2** to inspect candidate 2 and **U** to undo exclusions. Enter numbers separated by spaces, or leave blank to defer. Type **YES** only after checking the totals. The first update establishes fingerprints for existing conversations. Future runs reuse saved rules. This workflow checks conversation JSON, not every attached media byte. Keywords can miss relevant conversations.

## Troubleshooting and limits

- A blank library or failed search often means a missing file. Extract the whole ZIP and keep all data shards together. Open the page in Chrome or Edge, then retry.
- If a merge was interrupted, preserve all copies. Check the complete previous snapshot before restoring it to an empty folder.
- Some attachments and audio/video references only have placeholders. Keep the original exports. Only open trusted libraries, which contain executable JavaScript.
- For a ChatGPT ID count check run `py -3 audit_vault.py ..\exports\example.zip ..\my-library`. This checks covered message IDs, not text equivalence or media playback.
- The test suite additionally requires Node.js. Browser tests require Playwright, Chrome and Edge. See [release notes](RELEASE_NOTES.md).
