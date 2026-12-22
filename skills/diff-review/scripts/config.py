"""讀取或原子更新使用者的 diff-review 設定。"""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

ROLES = ("explain", "review", "crosscheck", "codex")
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "diff-review"


def detect_host():
    claude = os.getenv("CLAUDECODE") == "1" or os.getenv("CLAUDE_CODE_SESSION_ID")
    codex = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
    if bool(claude) == bool(codex):
        raise ValueError("宿主訊號缺漏或衝突，請依目前執行環境指定 --host claude 或 --host codex")
    return "claude" if claude else "codex"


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


def read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data.pop("include_explain", None)
    return validate(data)


def save(path, data, *, overwrite=True):
    validate(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        tmp = Path(directory) / path.name
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        if overwrite:
            tmp.replace(path)
        else:
            # 搬移期間若另一個 session 已完成初始化，保留它的設定。
            try:
                os.link(tmp, path)
            except FileExistsError:
                pass


def migrate_legacy(path, host):
    legacy = path.with_name("config.json")
    if path.exists() or not legacy.exists():
        return
    try:
        data = read(legacy)
    except (OSError, ValueError) as error:
        raise ValueError(f"無法讀取舊設定 {legacy}：{error}") from error
    # 第四組永遠是 Codex CLI，不能據此判定宿主。
    models = [data[r]["model"].lower() for r in ROLES if r != "codex" and data[r]["model"]]
    prefixes = ("gpt-", "codex-") if host == "codex" else ("claude-",)
    if models and all(m.startswith(prefixes) or
                      (host == "claude" and m in {"opus", "sonnet", "haiku"}) for m in models):
        save(path, data, overwrite=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--host", choices=("codex", "claude"), help="指定目前宿主，預設依 session 自動判斷")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diagram", dest="diagram", action="store_true", help="本次包含改動圖解")
    mode.add_argument("--no-diagram", dest="diagram", action="store_false", help="本次只做審查與複核")
    parser.set_defaults(diagram=True)
    parser.add_argument("--save", metavar="JSON", help="儲存已確認的完整設定")
    args = parser.parse_args()
    try:
        host = args.host or detect_host()
    except ValueError as error:
        parser.error(str(error))
    path = CONFIG_DIR / f"{host}.json"
    try:
        if args.save is not None:
            save(path, json.loads(args.save))
        else:
            migrate_legacy(path, host)
        data = read(path) if path.exists() else None
        result = {"host": host, "path": str(path), "config": data, "diagram": args.diagram}
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError) as error:
        parser.error(f"{path}：{error}")
