"""讀取或原子更新使用者的 diff-review 設定。"""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

ROLES = ("explain", "review", "crosscheck", "codex")
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "diff-review/config.json"


def validate(data):
    if not isinstance(data, dict) or set(data) != set(ROLES):
        raise ValueError("需要四組模型設定")
    for role in ROLES:
        pair = data[role]
        if not isinstance(pair, dict) or set(pair) != {"model", "reasoning_effort"}:
            raise ValueError(f"{role} 需要 model 和 reasoning_effort")
        for key, value in pair.items():
            if value is not None and (not isinstance(value, str) or
                                      not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]*", value)):
                raise ValueError(f"{role}.{key} 須為識別字或 null")
    return data


def save(data):
    validate(data)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CONFIG.parent) as directory:
        tmp = Path(directory) / CONFIG.name
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        tmp.replace(CONFIG)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diagram", dest="diagram", action="store_true", help="本次包含改動圖解")
    mode.add_argument("--no-diagram", dest="diagram", action="store_false", help="本次只做審查與複核")
    parser.set_defaults(diagram=True)
    parser.add_argument("--save", metavar="JSON", help="儲存已確認的完整設定")
    args = parser.parse_args()
    try:
        if args.save is not None:
            save(json.loads(args.save))
        data = None
        if CONFIG.exists():
            data = json.loads(CONFIG.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.pop("include_explain", None)  # 舊版偏好不影響本次參數
            validate(data)
        result = {"path": str(CONFIG), "config": data, "diagram": args.diagram}
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError) as error:
        parser.error(f"{CONFIG}：{error}")
