import json
import re
import threading
import time

from .config import store

_SECRET_KEY = re.compile(r"pass|secret|token|pin|pwd", re.I)
_lock = threading.Lock()


def mask_params(params: dict, secret_text: bool) -> dict:
    out = {}
    for k, v in params.items():
        if _SECRET_KEY.search(k) or (secret_text and k == "text"):
            out[k] = "***"
        else:
            out[k] = v
    return out


def write(record: dict) -> None:
    cfg = store.get()
    path = cfg.log_file
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **record}
    line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.stat().st_size > cfg.log_max_mb * 1024 * 1024:
                path.replace(path.with_suffix(path.suffix + ".1"))
        except FileNotFoundError:
            pass
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
