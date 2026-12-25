"""Package only reviewed release paths. Run from the unmodified release checkout."""
import hashlib
import sys
import zipfile
from pathlib import Path

FILES = """cover.jpg logo.svg demo.html home.png search.png bookmarks.png reading.png
LICENSE README.md README.zh-CN.md RELEASE_NOTES.md .gitignore
build_vault.py audit_vault.py curated.py template/vault.html
adapters/extra.py tests/test_extra.py adapters/__init__.py adapters/chatgpt.py adapters/claude.py adapters/claude_code.py
tests/browser_v11.cjs tests/fixture_v11.py tests/test_curated.py tests/test_review.py
tests/test_vault.py tests/test_import_safety.py tests/package_release.py""".split()


def main():
    root = Path(__file__).resolve().parents[1]
    dest = Path(sys.argv[1]).resolve()
    if root in dest.parents:
        raise ValueError("Choose a ZIP destination outside the source tree")
    with zipfile.ZipFile(dest, "x") as archive:
        for name in sorted(FILES):
            path = root / name
            if path.resolve() != path:
                raise ValueError(name)
            data = path.read_bytes()
            if path.suffix not in {".png", ".jpg"}:
                data = data.replace(b"\r\n", b"\n")
            entry = zipfile.ZipInfo("DearForever-1.1/" + name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    print(hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
