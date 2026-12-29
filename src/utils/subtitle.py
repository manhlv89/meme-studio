from typing import List


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def build_srt(texts: List[str], durations: List[float]) -> str:
    lines, t = [], 0.0
    for i, (text, d) in enumerate(zip(texts, durations), 1):
        lines += [str(i), f"{_ts(t)} --> {_ts(t + d)}", text, ""]
        t += d
    return "\n".join(lines)
