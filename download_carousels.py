"""Download every saved carousel draft from GitHub Actions into one folder.

Each workflow run uploads its slides + caption.txt as a "drafts" artifact
(kept by GitHub for 90 days). This pulls all of them into exports/carousels/,
one folder per post, skipping reels and anything already downloaded.

Needs the GitHub CLI, signed in once:  gh auth login
Usage:  python download_carousels.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile

REPO = "abhijeet6060-code/ig-autopilot"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports", "carousels")


def gh(args, binary=False):
    gh_bin = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    r = subprocess.run([gh_bin] + args, capture_output=True)
    if r.returncode != 0:
        sys.exit(f"gh failed: {r.stderr.decode(errors='replace').strip()}\n"
                 "Is the GitHub CLI installed and signed in? Run: gh auth login")
    return r.stdout if binary else r.stdout.decode()


def list_drafts():
    pages = gh(["api", f"repos/{REPO}/actions/artifacts?per_page=100", "--paginate",
                "--jq", '.artifacts[] | select(.name=="drafts" and .expired==false) | {id, created_at}'])
    return [json.loads(line) for line in pages.splitlines() if line.strip()]


def safe_extract(zf, dest):
    """Extract carousel folders only, refusing any path that escapes dest."""
    count = 0
    root = os.path.realpath(dest)
    for m in zf.infolist():
        parts = [p for p in m.filename.replace("\\", "/").split("/") if p not in ("", ".")]
        if not parts or ".." in parts or m.is_dir():
            continue
        if parts[0] == "output":
            parts = parts[1:]
        if len(parts) < 2 or parts[0].startswith("reel_"):
            continue  # loose files and reels are skipped
        target = os.path.realpath(os.path.join(dest, *parts))
        if not target.startswith(root + os.sep):
            continue
        if os.path.exists(target):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with zf.open(m) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
        count += 1
    return count


def main():
    os.makedirs(OUT, exist_ok=True)
    seen_file = os.path.join(OUT, ".downloaded.json")
    seen = set(json.load(open(seen_file))) if os.path.exists(seen_file) else set()
    drafts = list_drafts()
    new = [a for a in drafts if a["id"] not in seen]
    print(f"{len(drafts)} saved drafts on GitHub, {len(new)} not downloaded yet.")
    files = 0
    for i, a in enumerate(new, 1):
        print(f"  [{i}/{len(new)}] run from {a['created_at'][:10]} ...")
        data = gh(["api", f"repos/{REPO}/actions/artifacts/{a['id']}/zip"], binary=True)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            files += safe_extract(zf, OUT)
        seen.add(a["id"])
        json.dump(sorted(seen), open(seen_file, "w"))
    posts = [d for d in os.listdir(OUT) if os.path.isdir(os.path.join(OUT, d))]
    print(f"Done: {files} new files. {len(posts)} carousels in {OUT}")


if __name__ == "__main__":
    main()
