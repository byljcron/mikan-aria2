"""蜜柑计划（mikan.tangbai.cc）页面抓取与解析。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://mikan.tangbai.cc"
HEADERS = {
    "Referer": BASE_URL + "/",
    "X-Requested-With": "XMLHttpRequest",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
}

_session = requests.Session()
_session.headers.update(HEADERS)


@dataclass
class Episode:
    title: str = ""
    magnet: str = ""
    info_hash: str = ""
    size: str = ""


@dataclass
class SubtitleGroup:
    index: int = 0
    name: str = ""
    subtitle_group_id: str = ""
    episodes: list[Episode] = field(default_factory=list)
    has_more: bool = False
    take: int = 0


def _unescape(text: str) -> str:
    import html
    return html.unescape(text or "")


def extract_info_hash(magnet: str) -> str:
    m = re.search(r"btih:([0-9a-fA-F]{40})", magnet or "")
    return m.group(1).lower() if m else ""


def _extract_size(text: str) -> str:
    m = re.search(r"(\d+(?:\.\d+)?\s*(?:GB|MB|TB|KB))", text or "", re.IGNORECASE)
    return m.group(1) if m else ""


def _parse_episode_table(html_fragment: str) -> list[Episode]:
    """解析包含磁链的表格/面板片段。兼容：
    - ExpandBangumi 中的 group frame（a.js-magnet[data-clipboard-text]）
    - ExpandEpisodeTable 返回的 episode-table（input.js-episode-select[data-magnet]）
    - 搜索页结果（两种属性都有）
    """
    soup = BeautifulSoup(html_fragment, "html.parser")
    episodes: list[Episode] = []
    seen_magnets = set()

    # 1) 搜索页 / ExpandEpisodeTable：input.js-episode-select[data-magnet]
    for el in soup.select(".js-episode-select[data-magnet]"):
        magnet = _unescape(el.get("data-magnet", ""))
        if not magnet or magnet in seen_magnets:
            continue
        seen_magnets.add(magnet)
        title_el = None
        row = el.find_parent("tr")
        if row:
            title_el = row.select_one("a.magnet-link-wrap")
        if title_el is None:
            title_el = el.find_previous("a", class_="magnet-link-wrap")
        title = title_el.get_text(strip=True) if title_el else ""
        episodes.append(Episode(
            title=_unescape(title),
            magnet=magnet,
            info_hash=extract_info_hash(magnet),
            size=_extract_size(_unescape(title)),
        ))

    # 2) ExpandBangumi：a.js-magnet[data-clipboard-text]
    for el in soup.select("a.js-magnet[data-clipboard-text]"):
        magnet = _unescape(el.get("data-clipboard-text", ""))
        if not magnet or magnet in seen_magnets:
            continue
        seen_magnets.add(magnet)
        title_el = el.find_previous("a", class_="magnet-link-wrap")
        if title_el is None and el.parent:
            title_el = el.parent.select_one("a.magnet-link-wrap")
        title = title_el.get_text(strip=True) if title_el else ""
        episodes.append(Episode(
            title=_unescape(title),
            magnet=magnet,
            info_hash=extract_info_hash(magnet),
            size=_extract_size(_unescape(title)),
        ))

    return episodes


def parse_expand_bangumi(html: str) -> list[SubtitleGroup]:
    """解析 /Home/ExpandBangumi 返回的 HTML。"""
    soup = BeautifulSoup(html, "html.parser")
    groups: list[SubtitleGroup] = []

    # 组标签
    for li in soup.select("li.js-expand_bangumi-subgroup"):
        idx = li.get("data-bangumisubgroupindex", "0")
        name_el = li.select_one(".tag-res-name")
        name = name_el.get("title") or name_el.get_text(strip=True) if name_el else ""
        sub_btn = li.select_one(".js-subscribe_bangumi")
        sgid = sub_btn.get("data-subtitlegroupid", "") if sub_btn else ""
        groups.append(SubtitleGroup(
            index=int(idx) if idx.isdigit() else len(groups),
            name=_unescape(name),
            subtitle_group_id=sgid,
        ))

    # 每组的集数面板
    for frame in soup.select("div[class*='js-expand_bangumi-subgroup-'][class*='-episodes']"):
        m = re.search(r"js-expand_bangumi-subgroup-(\d+)-episodes", " ".join(frame.get("class", [])))
        if not m:
            continue
        idx = int(m.group(1))
        episodes = _parse_episode_table(str(frame))
        has_more = frame.select_one(".js-expand-episode") is not None
        take = 50
        btn = frame.select_one(".js-expand-episode")
        if btn and btn.get("data-take"):
            try:
                take = int(btn.get("data-take"))
            except ValueError:
                take = 50
        for g in groups:
            if g.index == idx:
                g.episodes = episodes
                g.has_more = has_more
                g.take = take
                break
    return groups


def fetch_bangumi_title(bangumi_id: str | int) -> str | None:
    """从番剧详情页获取标题。"""
    try:
        resp = _session.get(
            BASE_URL + "/Home/Bangumi/" + str(bangumi_id),
            timeout=30,
            allow_redirects=False,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        el = soup.select_one(".bangumi-title")
        if el:
            text = _unescape(el.get_text(strip=True))
            return text or None
        if soup.title:
            text = _unescape(soup.title.get_text(strip=True))
            text = re.sub(r"^Mikan Project\s*-\s*", "", text).strip()
            return text or None
    except Exception:
        pass
    return None


def fetch_expand_bangumi(bangumi_id: str | int) -> str:
    resp = _session.get(
        BASE_URL + "/Home/ExpandBangumi",
        params={"bangumiId": bangumi_id, "showSubscribed": "false"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.text


def fetch_episode_table(bangumi_id: str | int, subtitle_group_id: str | int, take: int = 50) -> str:
    resp = _session.get(
        BASE_URL + "/Home/ExpandEpisodeTable",
        params={"bangumiId": bangumi_id, "subtitleGroupId": subtitle_group_id, "take": take},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.text


def get_group_all_episodes(bangumi_id: str | int, subtitle_group_id: str | int,
                           first_page: list[Episode] | None = None,
                           has_more: bool = False,
                           initial_take: int = 50) -> list[Episode]:
    """整体下载：翻页取回该翻译组全部集数。

    ExpandBangumi 只返回最近 10 集，因此这里直接请求 ExpandEpisodeTable，
    从 take=50 开始翻页，直到返回行数小于 take 时得到全集。
    """
    take = 50
    episodes: list[Episode] = []
    guard = 0
    while guard < 100:
        html = fetch_episode_table(bangumi_id, subtitle_group_id, take)
        episodes = _parse_episode_table(html)
        if len(episodes) < take:
            return episodes
        take += 50
        guard += 1
    return episodes
