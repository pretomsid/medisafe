"""Download the Priority 1 source datasets into data/raw/ (gitignored) and record what was fetched.

    python scripts/data/download_sources.py            # download what's missing
    python scripts/data/download_sources.py --force    # download again

Sources (licences in docs/PRIORITY_1_DATA_AUDIT.md):
  - Hugging Face Mahadih534/all-Bangladeshi-medicines, medicine.csv at a pinned revision (CC-BY-2.0)
  - DDInter 2.0 downloadable interaction files, one CSV per ATC group (CC BY-NC-SA 4.0, non-commercial use)

Writes data/raw/MANIFEST.json with each file's URL, size, SHA-256 and retrieval time, so imports can record exactly
which file they read. Files are data only; nothing downloaded is ever executed.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "raw")

HF_REVISION = "9f2cde12e08ca5cb8cf97cc935b77c5aadea42e5"
SOURCES = {
    "hf/medicine.csv": {
        "url": f"https://huggingface.co/datasets/Mahadih534/all-Bangladeshi-medicines/resolve/{HF_REVISION}/medicine.csv",
        "source": "Hugging Face Mahadih534/all-Bangladeshi-medicines", "license": "CC-BY-2.0", "revision": HF_REVISION,
    },
    "bddrugbank/BDDrugBank_v1.0.0_zenodo.zip": {
        "url": "https://zenodo.org/api/records/20749707/files/BDDrugBank_v1.0.0_zenodo.zip/content",
        "source": "BDDrugBank v1.0.0 (Zenodo 10.5281/zenodo.20749707)", "license": "CC-BY-4.0", "revision": "1.0.0",
        "md5": "c08ceacc44da77f3ec53cf25518df78f",
    },
    **{f"ddinter/ddinter_downloads_code_{c}.csv": {
        "url": f"https://ddinter2.scbdd.com/static/media/download/ddinter_downloads_code_{c}.csv",
        "source": "DDInter 2.0 (https://ddinter2.scbdd.com/download/)", "license": "CC BY-NC-SA 4.0", "atc_group": c,
    } for c in "ABDHLPRV"},
}


def fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "MediSafe-data-pipeline/1.0"})
    h = hashlib.sha256()
    size = 0
    tmp = dest + ".part"
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        for chunk in iter(lambda: r.read(1 << 16), b""):
            f.write(chunk)
            h.update(chunk)
            size += len(chunk)
    os.replace(tmp, dest)
    return size, h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="download again even if the file exists")
    args = ap.parse_args()
    manifest_path = os.path.join(RAW, "MANIFEST.json")
    manifest = json.load(open(manifest_path, encoding="utf-8")) if os.path.exists(manifest_path) else {}
    failed = []
    for rel, meta in SOURCES.items():
        dest = os.path.join(RAW, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest) and rel in manifest and not args.force:
            print(f"have  {rel}")
            continue
        try:
            size, sha = fetch(meta["url"], dest)
        except Exception as e:                       # keep going; report at the end
            failed.append(f"{rel}: {e}")
            print(f"FAIL  {rel}: {e}")
            continue
        if meta.get("md5"):                          # publisher's checksum (Zenodo): refuse a damaged file
            md5 = hashlib.md5(open(dest, "rb").read()).hexdigest()
            if md5 != meta["md5"]:
                failed.append(f"{rel}: MD5 {md5} does not match the published {meta['md5']}")
                print(f"FAIL  {rel}: checksum mismatch")
                os.remove(dest)
                continue
        manifest[rel] = {**meta, "bytes": size, "sha256": sha,
                         "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        print(f"got   {rel}  {size:,} bytes  sha256 {sha[:12]}…")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    if failed:
        sys.exit("Some downloads failed:\n  " + "\n  ".join(failed))


if __name__ == "__main__":
    main()
