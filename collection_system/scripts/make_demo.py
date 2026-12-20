"""Create the local demo data (used by start.sh).

Usage:  python -m scripts.make_demo           (only when the database is empty)
        python -m scripts.make_demo --reset   (delete data/ and start over)
"""
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402

if "--reset" in sys.argv and config.BACKEND == "sqlite" and config.DATA_DIR.exists():
    shutil.rmtree(config.DATA_DIR)

from scripts.admin import init, seed_test, show  # noqa: E402

if __name__ == "__main__":
    rows = init() + seed_test()
    if rows:
        text = (f"ログイン：http://localhost:{os.environ.get('PORT', '8000')}  （ID とパスワード）\n\n" + show(rows) + "\n")
        (config.DATA_DIR / "logins.txt").write_text(text, encoding="utf-8")
        print("\n" + text)
