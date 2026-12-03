import json
import os
from functools import lru_cache

@lru_cache
def tokens() -> dict[str, str]:
    values = json.loads(os.getenv("LC_TOKENS", "{}"))
    if not isinstance(values, dict) or not values or any(
        not isinstance(k, str) or not k or not isinstance(v, str) or
        len(v) < 32 or v.startswith("replace-with") for k,v in values.items()
    ) or len(set(values.values())) != len(values):
        raise RuntimeError("Configure unique LC_TOKENS (minimum 32 characters)")
    return values

def setting(name: str) -> str:
    return os.getenv(name, "").strip()
