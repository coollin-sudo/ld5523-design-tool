#!/usr/bin/env python3
"""Gooaye (股癌) Apple Podcast comment timing helper.

Apple Podcast 的「留言密碼」= Apple 審核通過、留言公開顯示的時間（不固定）。
此工具協助你：
  1. 追蹤節目更新節奏（週三/週六約 08:00）
  2. 估算下一集上架時間與建議留言窗口
  3. 記錄你自己的留言審核延遲，找出個人統計規律
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

RSS_URL = "https://feeds.soundon.fm/podcasts/954689a5-3096-43a4-a80b-7810b219cef3.xml"
APPLE_PODCAST_URL = "https://podcasts.apple.com/tw/podcast/gooaye-%E8%82%A1%E7%99%8C/id1500839292"
DATA_FILE = Path(__file__).resolve().parent / "data" / "gooaye_apple_comments.json"
TZ = ZoneInfo("Asia/Taipei")

# Apple 審核常見延遲（小時）；個人紀錄會覆蓋此預設
DEFAULT_REVIEW_HOURS = (24, 48)


@dataclass
class Episode:
    title: str
    published_at: datetime

    @property
    def ep_number(self) -> int | None:
        import re

        m = re.search(r"EP(\d+)", self.title, re.I)
        return int(m.group(1)) if m else None


@dataclass
class CommentLog:
    id: str
    text: str
    submitted_at: str  # ISO8601
    visible_at: str | None = None
    note: str = ""


def _now_local() -> datetime:
    return datetime.now(TZ)


def _parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def _fmt(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime("%Y-%m-%d %H:%M (%a)")


def fetch_episodes(limit: int = 30) -> list[Episode]:
    req = urllib.request.Request(RSS_URL, headers={"User-Agent": "GooayeAppleTracker/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        root = ET.fromstring(resp.read())

    episodes: list[Episode] = []
    for item in root.findall(".//item")[:limit]:
        title_el = item.find("title")
        pub_el = item.find("pubDate")
        if title_el is None or pub_el is None or not title_el.text or not pub_el.text:
            continue
        published = parsedate_to_datetime(pub_el.text).astimezone(TZ)
        episodes.append(Episode(title=title_el.text.strip(), published_at=published))

    episodes.sort(key=lambda e: e.published_at, reverse=True)
    return episodes


def avg_interval_days(episodes: list[Episode]) -> float:
    if len(episodes) < 2:
        return 3.5
    deltas = []
    for i in range(len(episodes) - 1):
        delta = (episodes[i].published_at - episodes[i + 1].published_at).total_seconds() / 86400
        deltas.append(delta)
    return sum(deltas) / len(deltas)


def predict_next_release(latest: Episode, avg_days: float) -> datetime:
    """下一集通常約 avg_days 後；股癌近期為週三/週六 ~08:00。"""
    raw = latest.published_at + timedelta(days=avg_days)
    # 對齊常見發布時段（07:00–09:00）
    aligned = raw.replace(hour=8, minute=0, second=0, microsecond=0)
    if aligned <= _now_local():
        aligned += timedelta(days=max(1, round(avg_days)))
    return aligned


def suggest_comment_windows(next_release: datetime, review_hours: tuple[int, int]) -> dict[str, datetime]:
    """建議在 next_release 前 review_hours 完成審核。"""
    lo, hi = review_hours
    return {
        "最早建議送出": next_release - timedelta(hours=hi + 12),
        "理想送出時間": next_release - timedelta(hours=(lo + hi) / 2 + 6),
        "最晚建議送出": next_release - timedelta(hours=lo),
    }


def load_data() -> dict[str, Any]:
    if not DATA_FILE.exists():
        return {"comments": [], "last_seen_episode": None}
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def save_data(data: dict[str, Any]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def review_stats(comments: list[dict[str, Any]]) -> tuple[int, int] | None:
    delays = []
    for c in comments:
        if not c.get("visible_at"):
            continue
        submitted = _parse_iso(c["submitted_at"])
        visible = _parse_iso(c["visible_at"])
        delays.append(int((visible - submitted).total_seconds() // 3600))
    if not delays:
        return None
    return min(delays), max(delays)


def cmd_status(_: argparse.Namespace) -> int:
    episodes = fetch_episodes()
    if not episodes:
        print("無法取得 RSS 節目列表")
        return 1

    latest = episodes[0]
    avg_days = avg_interval_days(episodes)
    next_release = predict_next_release(latest, avg_days)

    data = load_data()
    stats = review_stats(data.get("comments", []))
    review_hours = stats if stats else DEFAULT_REVIEW_HOURS
    windows = suggest_comment_windows(next_release, review_hours)

    pending = [c for c in data.get("comments", []) if not c.get("visible_at")]

    print("=" * 56)
    print("Gooaye 股癌 · Apple Podcast 留言時機助手")
    print("=" * 56)
    print(f"\n最新集數：{latest.title}")
    print(f"上架時間：{_fmt(latest.published_at)}")
    print(f"平均間隔：{avg_days:.1f} 天（近期多為週三/週六）")
    print(f"預估下集：{_fmt(next_release)}")
    print(f"\nApple Podcast 連結：\n  {APPLE_PODCAST_URL}")

    print("\n--- 什麼是「留言密碼」？ ---")
    print("不是固定密碼，是 Apple 審核後留言才公開顯示的時間。")
    print("謝孟恭錄音時只能看到「已公開」的留言，所以時機比頻率重要。")

    if stats:
        print(f"\n你的審核延遲紀錄：{stats[0]}–{stats[1]} 小時（共 {len([c for c in data['comments'] if c.get('visible_at')])} 則）")
    else:
        print(f"\n尚無個人紀錄，使用預設審核延遲：{DEFAULT_REVIEW_HOURS[0]}–{DEFAULT_REVIEW_HOURS[1]} 小時")
        print("送出留言後用 `visible` 指令記錄顯示時間，統計會越來越準。")

    print("\n--- 建議留言窗口（下集上架前） ---")
    for label, dt in windows.items():
        flag = " ← 現在" if abs((_now_local() - dt).total_seconds()) < 3600 else ""
        past = "（已過）" if dt < _now_local() else ""
        print(f"  {label}：{_fmt(dt)}{past}{flag}")

    if pending:
        print(f"\n待確認顯示的留言：{len(pending)} 則")
        for c in pending[:5]:
            submitted = _parse_iso(c["submitted_at"])
            hours = int((_now_local() - submitted).total_seconds() // 3600)
            print(f"  [{c['id']}] {hours}h 前送出 · {c['text'][:40]}...")

    print("\n--- 實用提醒 ---")
    print("• 每集留一則即可，內容有趣比刷頻有效")
    print("• Q&A 偏好生活/感情/育兒，純股票較易被跳過")
    print("• 被唸到仍是隨機（每集 200+ 留言），無法保證")
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    data = load_data()
    comment_id = f"c{len(data['comments']) + 1:04d}"
    entry = asdict(
        CommentLog(
            id=comment_id,
            text=args.text,
            submitted_at=_now_local().isoformat(),
            note=args.note or "",
        )
    )
    data["comments"].append(entry)
    save_data(data)
    print(f"已記錄留言 [{comment_id}]")
    print(f"送出時間：{_fmt(_now_local())}")
    print(f"內容：{args.text}")
    print()
    print("── 接下來 ──")
    print("1. 等 24～48 小時，到 Apple Podcast 看留言是否公開")
    print(f"2. 公開後執行：python3 gooaye_apple_tracker.py visible {comment_id}")
    print(f"   或快捷：python3 gooaye_apple_tracker.py done")
    return 0


def cmd_visible(args: argparse.Namespace) -> int:
    data = load_data()
    found = None
    for c in data["comments"]:
        if c["id"] == args.id:
            found = c
            break
    if not found:
        print(f"找不到留言 ID：{args.id}")
        return 1
    if found.get("visible_at"):
        print(f"此留言已標記為 {_fmt(_parse_iso(found['visible_at']))}")
        return 0

    visible_at = _now_local()
    found["visible_at"] = visible_at.isoformat()
    save_data(data)

    submitted = _parse_iso(found["submitted_at"])
    hours = (visible_at - submitted).total_seconds() / 3600
    print(f"已更新 [{args.id}] 顯示時間：{_fmt(visible_at)}")
    print(f"審核延遲：{hours:.1f} 小時（這就是你的「留言密碼」）")

    stats = review_stats(data["comments"])
    if stats:
        print(f"個人統計範圍：{stats[0]}–{stats[1]} 小時")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    data = load_data()
    comments = data.get("comments", [])
    if not comments:
        print("尚無留言紀錄。用 submit 指令記錄第一則。")
        return 0
    print(f"共 {len(comments)} 則留言紀錄\n")
    for c in reversed(comments):
        submitted = _parse_iso(c["submitted_at"])
        line = f"[{c['id']}] {_fmt(submitted)} · {c['text'][:50]}"
        if c.get("visible_at"):
            visible = _parse_iso(c["visible_at"])
            hours = (visible - submitted).total_seconds() / 3600
            line += f" → 顯示 {_fmt(visible)} ({hours:.0f}h)"
        else:
            hours = (_now_local() - submitted).total_seconds() / 3600
            line += f" → 審核中 ({hours:.0f}h)"
        print(line)
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    """每 N 秒檢查新集 + 提醒待確認留言（不自動發留言）。"""
    interval = args.interval
    data = load_data()
    last_seen = data.get("last_seen_episode")

    print(f"監控中，每 {interval // 60} 分鐘檢查一次（Ctrl+C 停止）")
    print("只會通知，不會自動留言。\n")

    try:
        while True:
            episodes = fetch_episodes(limit=5)
            latest = episodes[0]
            now = _now_local()

            if latest.title != last_seen:
                print(f"[{now.strftime('%H:%M')}] 新集上架！{latest.title} · {_fmt(latest.published_at)}")
                data["last_seen_episode"] = latest.title
                save_data(data)
                last_seen = latest.title

            pending = [c for c in data.get("comments", []) if not c.get("visible_at")]
            for c in pending:
                submitted = _parse_iso(c["submitted_at"])
                hours = int((now - submitted).total_seconds() // 3600)
                # 24h、48h 提醒去 Apple 確認是否已顯示
                if hours in (24, 48, 72):
                    print(
                        f"[{now.strftime('%H:%M')}] 提醒：[{c['id']}] 已送出 {hours}h，"
                        f"請到 Apple Podcast 確認是否公開，若已顯示請執行 visible {c['id']}"
                    )

            avg_days = avg_interval_days(episodes)
            next_release = predict_next_release(latest, avg_days)
            stats = review_stats(data.get("comments", [])) or DEFAULT_REVIEW_HOURS
            ideal = suggest_comment_windows(next_release, stats)["理想送出時間"]
            if abs((now - ideal).total_seconds()) < interval:
                print(f"[{now.strftime('%H:%M')}] 建議留言窗口：{_fmt(ideal)}")

            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n已停止監控")
        return 0


def cmd_guide(_: argparse.Namespace) -> int:
    print(
        """
╔══════════════════════════════════════════════════════════╗
║  Gooaye 股癌 · Apple Podcast 留言助手 · 使用教學        ║
╚══════════════════════════════════════════════════════════╝

【重要】這個工具「不會」自動連 Apple Podcast。
Apple 沒有開放留言 API，所以你要手動告訴它兩件事：
  ① 什麼時候留言送出
  ② 什麼時候留言在 Apple 上公開顯示

把它想成「記事本 + 鬧鐘」，不是自動留言機器人。


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  完整流程（每次留言照這 4 步做）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  步驟 0 · 先看什麼時候適合留言
  ─────────────────────────────
  在 Terminal 執行：
    cd /Users/brooklin/Test
    python3 gooaye_apple_tracker.py status

  看「理想送出時間」，在那附近去 Apple Podcast 留言。


  步驟 1 · 在 Apple Podcast 留言（手機或電腦）
  ─────────────────────────────────────────────
  1. 打開 Apple Podcast App
  2. 搜尋「Gooaye 股癌」
  3. 進入節目頁 → 滑到「評分與評論」
  4. 寫留言並送出
  （此時工具還不知道你留了言，需要下一步）


  步驟 2 · 立刻回 Terminal 記錄「我剛留言了」
  ─────────────────────────────────────────────
  留言送出的「馬上」執行（把引號內改成你的留言摘要）：

    python3 gooaye_apple_tracker.py submit "孟恭好，第一次留言測試"

  工具會回覆一個 ID，例如 [c0001]，請記下來。


  步驟 3 · 等 Apple 審核（通常 24～48 小時）
  ─────────────────────────────────────────────
  每隔幾小時打開 Apple Podcast，看自己的留言是否已公開。
  也可執行 watch 讓電腦每小時提醒你：

    python3 gooaye_apple_tracker.py watch


  步驟 4 · 留言公開後，回 Terminal 記錄「已顯示」
  ─────────────────────────────────────────────
  在 Apple 上看到留言出現後，執行（把 c0001 換成你的 ID）：

    python3 gooaye_apple_tracker.py visible c0001

  工具會算出審核花了幾小時 → 這就是你的「留言密碼」。
  累積幾次後，status 的建議時間會越來越準。


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  常用指令速查
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  python3 gooaye_apple_tracker.py          ← 互動選單（最簡單）
  python3 gooaye_apple_tracker.py guide      ← 本教學
  python3 gooaye_apple_tracker.py status     ← 什麼時候該留言
  python3 gooaye_apple_tracker.py list       ← 看我留過哪些
  python3 gooaye_apple_tracker.py submit "…" ← 剛留言完
  python3 gooaye_apple_tracker.py visible c0001 ← 留言已公開
  python3 gooaye_apple_tracker.py done       ← 標記最新一則已公開（快捷）


  Apple Podcast 連結：
  """
        + APPLE_PODCAST_URL
        + "\n"
    )
    return 0


def cmd_done(_: argparse.Namespace) -> int:
    """標記最新一則待確認留言為已公開。"""
    data = load_data()
    pending = [c for c in data.get("comments", []) if not c.get("visible_at")]
    if not pending:
        print("沒有待確認的留言。請先用 submit 記錄一則留言。")
        return 1
    latest = pending[-1]
    ns = argparse.Namespace(id=latest["id"])
    return cmd_visible(ns)


def interactive_menu() -> int:
    print("\n=== Gooaye 股癌 · Apple Podcast 留言助手 ===\n")
    print("  1. 查看建議留言時間 (status)")
    print("  2. 我剛在 Apple Podcast 留言了 (submit)")
    print("  3. 我的留言已在 Apple 上公開了 (done)")
    print("  4. 查看所有留言紀錄 (list)")
    print("  5. 使用教學 (guide)")
    print("  0. 離開\n")
    choice = input("請輸入數字選項：").strip()

    if choice == "1":
        return cmd_status(argparse.Namespace())
    if choice == "2":
        text = input("請輸入留言摘要（方便你之後辨識）：").strip()
        if not text:
            print("留言摘要不能為空")
            return 1
        return cmd_submit(argparse.Namespace(text=text, note=""))
    if choice == "3":
        return cmd_done(argparse.Namespace())
    if choice == "4":
        return cmd_list(argparse.Namespace())
    if choice == "5":
        return cmd_guide(argparse.Namespace())
    if choice == "0":
        return 0
    print("無效選項，輸入 guide 可看完整教學")
    return cmd_guide(argparse.Namespace())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Gooaye Apple Podcast 留言審核時間追蹤與時機提醒",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
範例：
  python3 gooaye_apple_tracker.py              # 互動選單
  python3 gooaye_apple_tracker.py guide        # 完整教學
  python3 gooaye_apple_tracker.py status
  python3 gooaye_apple_tracker.py submit "孟恭好，第一次留言..."
  python3 gooaye_apple_tracker.py visible c0001
  python3 gooaye_apple_tracker.py done         # 標記最新一則已公開
        """,
    )
    sub = p.add_subparsers(dest="command")

    sub.add_parser("guide", help="完整使用教學")
    sub.add_parser("status", help="顯示節目節奏、下集預估、建議留言窗口")
    sub.add_parser("list", help="列出所有留言紀錄")
    sub.add_parser("done", help="標記最新一則待確認留言為已公開")

    sp = sub.add_parser("submit", help="記錄已送出的留言")
    sp.add_argument("text", help="留言內容（摘要）")
    sp.add_argument("--note", default="", help="備註")

    vp = sub.add_parser("visible", help="標記留言已在 Apple Podcast 公開顯示")
    vp.add_argument("id", help="留言 ID，如 c0001")

    wp = sub.add_parser("watch", help="定時監控新集與留言提醒（每小時）")
    wp.add_argument("--interval", type=int, default=3600, help="檢查間隔秒數，預設 3600")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        return interactive_menu()

    handlers = {
        "guide": cmd_guide,
        "status": cmd_status,
        "submit": cmd_submit,
        "visible": cmd_visible,
        "list": cmd_list,
        "watch": cmd_watch,
        "done": cmd_done,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
