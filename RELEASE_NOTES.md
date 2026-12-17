# DearForever 1.1 release candidate

Offline reader with multi-word search, branch navigation, bookmarks, tags and excerpt export. Version 1.1 adds merge and undo for bookmark imports, incremental and curated ChatGPT updates, a reader-only upgrade, retryable search shards and an ID-based audit.

The Windows quick start works with Python 3.12 and a modern browser. Choose Simplified Chinese, English, Japanese, Spanish or French under ··· → Language. The app stores plain files and browser-local marks. Back up both. Media availability depends on the export.

Preview text imports for Gemini, Grok and Codex and a six-source offline demo. See the README for formats and limitations.

Windows automation: decode redirected CLI output as UTF-8. No Python UTF-8 environment flag is required.

## Reproduce the package

From a clean checkout of the reviewed commit, use Python 3.12. Choose a new destination each time. The packer sorts an explicit file list, normalizes line endings, fixes timestamps and stores files without compression. GitHub-generated source archives have different checksums.

```powershell
py -3 tests\package_release.py ..\DearForever-1.1.zip
Get-FileHash ..\DearForever-1.1.zip -Algorithm SHA256
```

## Developer checks

Run in the extracted program folder. Use Node.js 24 for the embedded reader tests and Playwright 1.56 with installed Chrome and Edge for browser tests. Set PW_MODULE to a local Playwright package path when it is outside Node's module search path. Use an isolated temporary directory outside the source tree. Tests create browser profiles and synthetic exports.

```powershell
py -3 -m unittest discover -s tests
node tests\browser_v11.cjs
```

Follow the README demo, then run the command below. Expect two matched conversations, six matched nodes and no missing IDs.

```powershell
py -3 audit_vault.py ..\example-input\next.zip ..\example-library
```
