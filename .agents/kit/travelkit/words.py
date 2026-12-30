"""个人用词偏好。"""
from __future__ import annotations



def check(texts: list[tuple[str, str]], extra: list[str]) -> tuple[list[str], list[str]]:
    """个人叙事允许主观感受，只拦截自己设置的禁用词。"""
    bad = [f"{where}用了个人禁用词「{w}」" for where, t in texts
           for w in extra if w and w in t.replace("**", "")]
    return list(dict.fromkeys(bad)), []
