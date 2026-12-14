"""テスト共通設定。`scripts/` を import パスに入れて `quiz_generator` を読めるようにする。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
