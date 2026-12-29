import json
import logging
from collections import defaultdict
from typing import Dict, List

from src.core.database import session_scope
from src.core.models import Post, PostMetric, Project
from src.core.schemas import Script
from src.providers.llm_provider import get_llm_provider

log = logging.getLogger(__name__)


def post_rows() -> List[dict]:
    """Mỗi bài đã đăng kèm số liệu mới nhất. Bài chưa có số liệu có `has_metrics=False`."""
    with session_scope() as s:
        projects = {p.id: p for p in s.query(Project).all()}
        latest: Dict[int, PostMetric] = {}
        for m in s.query(PostMetric).order_by(PostMetric.fetched_at).all():
            latest[m.post_id] = m
        rows = []
        for post in s.query(Post).filter(Post.status == "PUBLISHED").all():
            proj = projects.get(post.project_id)
            if proj is None:
                continue
            script = Script(**json.loads(proj.script_json))
            m = latest.get(post.id)
            rows.append({
                "post_id": post.id, "title": proj.title, "series": script.series or "(không series)",
                "hook": script.hook, "platform": post.platform, "url": post.url,
                "duration": sum(sc.duration_seconds for sc in script.scenes),
                "has_metrics": m is not None,
                "views": m.views if m else 0, "likes": m.likes if m else 0,
                "comments": m.comments if m else 0, "shares": m.shares if m else 0,
                "avg_watch": m.avg_watch_seconds if m else 0.0,
            })
        return rows


def _engagement(r: dict) -> float:
    return (r["likes"] + r["comments"] + r["shares"]) / r["views"] if r["views"] else 0.0


def by_series() -> List[dict]:
    groups: Dict[str, List[dict]] = defaultdict(list)
    for r in post_rows():
        groups[r["series"]].append(r)
    out = []
    for series, rows in groups.items():
        with_m = [r for r in rows if r["has_metrics"]]
        n = len(with_m)
        out.append({
            "series": series, "posts": len(rows), "with_metrics": n,
            "views": sum(r["views"] for r in with_m),
            "avg_views": (sum(r["views"] for r in with_m) / n) if n else 0,
            "engagement": (sum(_engagement(r) for r in with_m) / n) if n else 0,
        })
    return sorted(out, key=lambda x: x["avg_views"], reverse=True)


def top_posts(limit: int = 10) -> List[dict]:
    rows = [r for r in post_rows() if r["has_metrics"]]
    return sorted(rows, key=lambda r: r["views"], reverse=True)[:limit]


def totals() -> dict:
    rows = post_rows()
    with_m = [r for r in rows if r["has_metrics"]]
    return {"posts": len(rows), "with_metrics": len(with_m),
            "views": sum(r["views"] for r in with_m), "likes": sum(r["likes"] for r in with_m),
            "comments": sum(r["comments"] for r in with_m), "shares": sum(r["shares"] for r in with_m)}


def suggest_content(count: int = 5) -> List[dict]:
    """Đề xuất ý tưởng mới dựa trên bài hiệu quả nhất. Cần tối thiểu 3 bài có số liệu."""
    rows = [r for r in post_rows() if r["has_metrics"]]
    if len(rows) < 3:
        raise ValueError("Cần ít nhất 3 bài có số liệu để đề xuất dựa trên hiệu suất.")
    rows.sort(key=lambda r: r["views"], reverse=True)
    best, worst = rows[:5], rows[-3:]
    fmt = lambda r: (f"- \"{r['title']}\" (series {r['series']}, {r['duration']:.0f}s, hook: {r['hook']}): "
                     f"{r['views']} lượt xem, {r['likes']} thích, {r['comments']} bình luận, {r['shares']} chia sẻ")
    system = ("Bạn là chiến lược gia nội dung TikTok tiếng Việt. Dựa trên số liệu thật dưới đây, "
              "đề xuất ý tưởng video mới. Chỉ rút ra nhận xét mà số liệu hỗ trợ, nói rõ khi mẫu quá nhỏ. "
              "Trả về JSON {\"ideas\":[{\"title\",\"pillar\",\"summary\"}]}, trong summary nêu lý do dựa trên bài nào.")
    user = ("Bài hiệu quả nhất:\n" + "\n".join(fmt(r) for r in best) +
            "\n\nBài kém nhất:\n" + "\n".join(fmt(r) for r in worst) + f"\n\nSố ý tưởng: {count}")
    data = get_llm_provider().complete_json("ideas", system, user)
    return data.get("ideas", [])[:count]
