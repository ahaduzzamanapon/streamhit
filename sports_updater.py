#!/usr/bin/env python3
"""
Sports Aggregator & Live Updater
- Fetches real-time LIVE & UPCOMING Cricket, Football, Boxing, Hockey, and Sports events
  in parallel from verified auto-updated GitHub feeds:
    1. Upcoming-and-Live-Sports-Data (sm-monirulislam — Cricket, Football, Boxing DASH+ClearKey)
    2. Willow & Prime Video Live Sports (srhady — Multi-CDN DASH+ClearKey)
    3. SonyLIV Live Events (drmlive + sm-monirulislam — Cricket & Football HLS)
    4. FanCode Live Events (drmlive + kajju027 + sm-monirulislam — Cricket, Football, Hockey, Golf HLS)
    5. Tapmad Live Sports (sm-monirulislam — BD Football, Saudi Pro League, La Liga, Cricket)
    6. Toffee Live Sports HD (sm-monirulislam — 24/7 Sony Ten 1/2/5, Sony Ten Cricket, Eurosport)
    7. AynaOTT Live Sports HD (sm-monirulislam — 24/7 T Sports HD, beIN SPORTS, TNT Sport 1, Willow TV, PTV Sports, ESPN, FIFA+)
- Groups multiple server streams under each match.
- Preserves South-Asia/BD geo-fenced CDNs (SonyLIV, Toffee, AynaOTT, Tapmad) that play in BD
  even when US VPS checks return 403/DNS errors, while validating global CDNs in parallel.
- Merges with manual matches from MySQL live_sports table.
- Caches for 10 minutes (600s).
"""

import time
import json
import re
import urllib.request
import logging
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger("sports_updater")

_cached_sports = {
    "data": None,
    "timestamp": 0
}

# CDNs geo-locked to Bangladesh / South Asia: US VPS gets 403/NXDOMAIN while BD user phones play HTTP 200!
_REGIONAL_TRUSTED_CDN_HINTS = (
    "sonyeventsglobal.akamaized.net",
    "toffeelive.com",
    "aynaott.com",
    "tapmad.com",
    "bd-mc-fdlive.fancode.com",
)

# Curated top 24/7 Sports broadcast channels from AynaOTT (all verified playable HD streams)
_AYNA_SPORTS_WHITELIST = (
    "t sports",
    "bein sports",
    "tnt sport 1",
    "willow tv",
    "willow sports",
    "ptv sports",
    "espn",
    "fifa+",
    "tsn 1",
    "tsn 2",
    "tsn 3",
    "cricket gold",
    "goal tv",
    "talk sport",
    "bahrain sports 1",
    "bahrain sports 2",
    "star sports",
    "sony sports",
    "sony ten",
    "a sports",
    "ten sports",
    "sky sports",
)

_DEFAULT_SPORTS_THUMB = {
    "Cricket": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?w=800&q=80",
    "Football": "https://images.unsplash.com/photo-1574629810360-7efbbe195018?w=800&q=80",
    "Boxing": "https://images.unsplash.com/photo-1549719386-74dfcbf7dbed?w=800&q=80",
    "Hockey": "https://images.unsplash.com/photo-1580748141549-71748dbe0bdc?w=800&q=80",
    "Sports": "https://images.unsplash.com/photo-1461896836934-ffe607ba8211?w=800&q=80",
}

KNOWN_PAIRS = [
    ("india", "new zealand", "India vs New Zealand", "Cricket"),
    ("south africa", "bangladesh", "South Africa vs Bangladesh", "Cricket"),
    ("bangladesh", "south africa", "Bangladesh vs South Africa", "Cricket"),
    ("australia", "england", "Australia vs England", "Cricket"),
    ("afghanistan", "zimbabwe", "Afghanistan vs Zimbabwe", "Cricket"),
    ("pakistan", "australia", "Pakistan vs Australia", "Cricket"),
    ("real madrid", "barcelona", "Real Madrid vs Barcelona", "Football"),
    ("manchester city", "liverpool", "Manchester City vs Liverpool", "Football"),
    ("arsenal", "chelsea", "Arsenal vs Chelsea", "Football"),
]


def _fetch_url(url: str, headers: dict = None, timeout: int = 8) -> str:
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    if headers:
        default_headers.update(headers)
    req = urllib.request.Request(url, headers=default_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _normalize_sport(sport_hint: str, title: str = "", league: str = "") -> str:
    s = (sport_hint or "").strip()
    sl = s.lower()
    if sl in ("cricket",):
        return "Cricket"
    if sl in ("football", "soccer"):
        return "Football"
    if sl in ("boxing", "mma", "ufc", "wrestling"):
        return "Boxing"
    if sl in ("hockey", "field hockey", "ice hockey"):
        return "Hockey"
    if sl in ("golf",):
        return "Golf"
    if sl in ("basketball", "nba"):
        return "Basketball"
    if sl in ("tennis",):
        return "Tennis"
    if sl in ("motorsport", "f1", "formula 1"):
        return "Motorsport"

    combined = f"{title} {league}".lower()
    if any(k in combined for k in ("cricket", "t20", "t10", "odi", "test", "ipl", "bbl", "big bash", "psl", "bpl", "ilt", "asia cup", "willow", "super smash", "wbbl")):
        return "Cricket"
    if any(k in combined for k in ("football", "soccer", "fc", "sc ", "united", "city", "juventus", "atalanta", "genoa", "espanyol", "celta", "tottenham", "besiktas", "beşiktaş", "al-nassr", "al-ahli", "al-hilal", "fifa", "uefa", "premier league", "la liga", "serie a", "bundesliga", "champions league", "bein", "goal tv", "mohammedan", "abahani", "arambagh", "police fc")):
        return "Football"
    if any(k in combined for k in ("boxing", "ufc", "mma", "fight night")):
        return "Boxing"
    return s.title() if s and sl != "sports" else "Sports"


def _is_regional_trusted_cdn(url: str) -> bool:
    u = (url or "").lower()
    return any(h in u for h in _REGIONAL_TRUSTED_CDN_HINTS)


def is_stream_alive(url: str, custom_headers: dict = None, timeout: float = 4.0) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    # Trust fresh regional BD/South-Asia CDNs that block US VPS IPs but play 200 OK on user phones
    if _is_regional_trusted_cdn(url):
        return True

    req_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Connection": "keep-alive"
    }
    if not any(x in url.lower() for x in (".mpd", ".m3u8")):
        req_headers["Range"] = "bytes=0-1024"

    if custom_headers and isinstance(custom_headers, dict):
        for k, v in custom_headers.items():
            if k and v:
                req_headers[str(k)] = str(v)

    if "tapmad.com" in url and "Referer" not in req_headers:
        req_headers["Referer"] = "https://www.tapmad.com/"

    try:
        req = urllib.request.Request(url, headers=req_headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.getcode() < 400
    except urllib.error.HTTPError as e:
        if e.code in (200, 206, 301, 302, 307, 308, 416):
            return True
        return False
    except Exception:
        return False


def extract_teams_and_key(title: str, sport_hint: str = ""):
    if not title:
        return "unknown", "Live Event", "", "", _normalize_sport(sport_hint)
    t_lower = title.lower()
    for team_a, team_b, clean_title, sport in KNOWN_PAIRS:
        if team_a in t_lower and team_b in t_lower:
            key = f"{min(team_a, team_b)}_vs_{max(team_a, team_b)}"
            t1, t2 = clean_title.split(" vs ")
            return key, clean_title, t1.strip(), t2.strip(), sport

    # Strip trailing [ENG] / [HIN] language tags for cleaner grouping
    base_title = re.sub(r'\s*\[(ENG|HIN|TAM|TEL|KAN|BEN|MAL|HD)\]\s*$', '', title, flags=re.IGNORECASE).strip()

    vs_parts = re.split(r'\s+vs\.?\s+|\s+v\s+', base_title, flags=re.IGNORECASE)
    if len(vs_parts) >= 2:
        t1 = re.sub(r'\[.*?\]|\(.*?\)', '', vs_parts[0]).strip()
        t2 = re.sub(r'\[.*?\]|\(.*?\)|(\d+(?:st|nd|rd|th)\s+[a-z]+.*)', '', vs_parts[1], flags=re.IGNORECASE).strip()
        # Keep short prefix cleanup if t1 has "Event - Match - Team A"
        if " - " in t1:
            t1 = t1.split(" - ")[-1].strip()
        if " - " in t2:
            t2 = t2.split(" - ")[0].strip()
        clean_title = f"{t1} vs {t2}" if (t1 and t2 and t1.lower() != t2.lower()) else base_title
        norm_pair = sorted([re.sub(r'[^a-z0-9]', '', t1.lower())[:14], re.sub(r'[^a-z0-9]', '', t2.lower())[:14]])
        key = f"{norm_pair[0]}_vs_{norm_pair[1]}" if (norm_pair[0] and norm_pair[1] and norm_pair[0] != norm_pair[1]) else re.sub(r'[^a-z0-9]', '', base_title.lower())[:28]
        return key, clean_title, t1, t2, _normalize_sport(sport_hint, base_title)

    clean_title = re.sub(r'\[.*?\]', '', base_title).strip()
    key = re.sub(r'[^a-z0-9]', '', clean_title.lower())[:28]
    return key, clean_title, clean_title, "", _normalize_sport(sport_hint, clean_title)


def _fetch_all_sources_parallel() -> dict:
    source_urls = {
        "sports_data": "https://raw.githubusercontent.com/sm-monirulislam/Upcoming-and-Live-Sports-Data/main/Sports_data.json",
        "willow_json": "https://raw.githubusercontent.com/srhady/willow-event/refs/heads/main/live_sports.json",
        "willow_m3u": "https://raw.githubusercontent.com/srhady/willow-event/refs/heads/main/live_sports.m3u",
        "primevideo_m3u": "https://raw.githubusercontent.com/srhady/willow-event/main/primevideo_sports.m3u",
        "drmlive_sonyliv_json": "https://raw.githubusercontent.com/drmlive/sliv-live-events/main/sonyliv.json",
        "drmlive_sonyliv_m3u": "https://raw.githubusercontent.com/drmlive/sliv-live-events/refs/heads/main/sonyliv.m3u",
        "sm_sonyliv_json": "https://raw.githubusercontent.com/sm-monirulislam/SonyLiv_Event_Playlist/main/sonyLiv_data.json",
        "drmlive_fancode_json": "https://raw.githubusercontent.com/drmlive/fancode-live-events/main/fancode.json",
        "kajju_fancode_json": "https://raw.githubusercontent.com/kajju027/Fancode-Events-Json/main/fancode.json",
        "tapmad_json": "https://raw.githubusercontent.com/sm-monirulislam/Tapmad_Auto_Update_Playlist/main/tapmad_data.json",
        "toffee_json": "https://raw.githubusercontent.com/sm-monirulislam/Toffee-Auto-Update/main/toffee_data.json",
        "aynaott_json": "https://raw.githubusercontent.com/sm-monirulislam/AynaOTT_Auto_Update_Playlist/main/aynaott_data.json",
    }

    def _safe_fetch(pair):
        name, url = pair
        try:
            return name, _fetch_url(url, timeout=8)
        except Exception as e:
            logger.debug(f"Sports source [{name}] fetch error: {e}")
            return name, None

    with ThreadPoolExecutor(max_workers=len(source_urls)) as ex:
        return dict(ex.map(_safe_fetch, source_urls.items()))


def fetch_aggregated_sports_sync() -> dict:
    grouped = {}
    channels_24x7 = {}  # Dedicated live sports broadcast channels (shown right after live matches!)

    def ensure_item(
        target_dict, key, title, t1, t2, sport,
        thumbnail="", league="", status="live", match_time="LIVE NOW",
        team1_logo="", team2_logo="", is_channel=False
    ):
        norm_sport = _normalize_sport(sport, title, league)
        default_img = _DEFAULT_SPORTS_THUMB.get(norm_sport, _DEFAULT_SPORTS_THUMB["Sports"])
        clean_thumb = (thumbnail or "").strip()
        if not clean_thumb.startswith("http"):
            clean_thumb = ""

        if key not in target_dict:
            target_dict[key] = {
                "id": len(target_dict) + 1,
                "key": key,
                "title": title,
                "match_title": title,
                "team1_name": t1,
                "team2_name": t2,
                "team1_logo": team1_logo or "",
                "team2_logo": team2_logo or "",
                "league": league or "International Sports",
                "sport": norm_sport,
                "status": status.lower(),
                "status_display": "LIVE" if status.lower() == "live" else "UPCOMING",
                "match_time": match_time or ("LIVE NOW" if status.lower() == "live" else "UPCOMING"),
                "thumbnail": clean_thumb or default_img,
                "cover_image": clean_thumb or default_img,
                "logo": clean_thumb or default_img,
                "stream_links": [],
                "server_urls": [],
                "_is_channel": is_channel,
            }
        else:
            ev = target_dict[key]
            # Upgrade metadata if better info arrives from another feed
            if clean_thumb and ("unsplash.com" in ev.get("thumbnail", "") or not ev.get("cover_image")):
                ev["thumbnail"] = clean_thumb
                ev["cover_image"] = clean_thumb
                ev["logo"] = clean_thumb
            if team1_logo and not ev.get("team1_logo"):
                ev["team1_logo"] = team1_logo
            if team2_logo and not ev.get("team2_logo"):
                ev["team2_logo"] = team2_logo
            if norm_sport != "Sports" and ev.get("sport") == "Sports":
                ev["sport"] = norm_sport
            if status.lower() == "live" and ev.get("status") != "live":
                ev["status"] = "live"
                ev["status_display"] = "LIVE"
                ev["match_time"] = "LIVE NOW"
        return target_dict[key]

    def add_stream(item, url, label, license_key="", headers=None):
        u = (url or "").strip()
        if not u or not u.startswith(("http://", "https://")):
            return
        if u in item["server_urls"]:
            return
        item["server_urls"].append(u)
        entry = {"label": label, "url": u}
        if license_key and ":" in license_key:
            entry["license_key"] = license_key.strip()
        if headers and isinstance(headers, dict):
            entry["headers"] = headers
        item["stream_links"].append(entry)

    raw_sources = _fetch_all_sources_parallel()

    # ── 1. Upcoming-and-Live-Sports-Data (Cricket, Football, Boxing, Multi-Sport DASH+ClearKey) ──
    if raw_sources.get("sports_data"):
        try:
            sd = json.loads(raw_sources["sports_data"])
            for m in sd.get("matches", []):
                st = (m.get("status") or "").strip().lower()
                if st in ("completed", "ended", "finished"):
                    continue
                ev_info = m.get("eventInfo") or {}
                ev_name = (m.get("event_name") or "").strip()
                tour_name = (ev_info.get("eventName") or "").strip()
                t1_raw = (ev_info.get("teamA") or "").strip()
                t2_raw = (ev_info.get("teamB") or "").strip()
                if t1_raw and t2_raw and t1_raw.lower() != t2_raw.lower():
                    display_title = f"{t1_raw} vs {t2_raw}"
                elif tour_name and (not ev_name or ev_name.lower().count("vs") and ev_name.split("Vs")[0].strip().lower() == ev_name.split("Vs")[-1].strip().lower()):
                    display_title = tour_name
                else:
                    display_title = ev_name or tour_name
                if not display_title:
                    continue

                cat = (m.get("Category") or m.get("category") or "").strip()
                key, clean_title, t1, t2, sport = extract_teams_and_key(display_title, cat)
                thumb = ev_info.get("event_logo") or ev_info.get("teamAFlag") or ""
                t1_logo = ev_info.get("teamAFlag") or ""
                t2_logo = ev_info.get("teamBFlag") or ""
                start_t = ev_info.get("startTime") or ("LIVE NOW" if st == "live" else "UPCOMING")
                status_val = "live" if st == "live" else "upcoming"

                item = ensure_item(
                    grouped, key, clean_title, t1, t2, sport,
                    thumb, tour_name or f"{sport} Live", status_val, start_t,
                    team1_logo=t1_logo, team2_logo=t2_logo
                )
                for s in (m.get("streams") or []):
                    if not isinstance(s, dict):
                        continue
                    s_url = (s.get("stream_url") or s.get("url") or "").strip()
                    kid = (s.get("kid") or "").strip()
                    kval = (s.get("key") or "").strip()
                    lic = f"{kid}:{kval}" if (kid and kval) else (s.get("drm_key") or s.get("license_key") or "").strip()
                    ch_name = (s.get("channel_name") or "HD").strip()
                    add_stream(item, s_url, f"Server {len(item['stream_links']) + 1} ({ch_name})", license_key=lic)
        except Exception as e:
            logger.debug(f"Sports_data parse error: {e}")

    # ── 2. Willow Live Sports JSON & M3U + Prime Video Sports (Multi-CDN DASH+ClearKey) ──
    if raw_sources.get("willow_json"):
        try:
            w_data = json.loads(raw_sources["willow_json"])
            for m in w_data.get("Matches", []):
                st = (m.get("status") or "").lower()
                if st in ("completed", "ended", "finished"):
                    continue
                title = (m.get("title") or "").strip()
                if not title:
                    continue
                key, clean_title, t1, t2, sport = extract_teams_and_key(title, "Cricket")
                thumb = m.get("cover_image", "")
                match_time = "LIVE NOW" if st == "live" else (m.get("time") or "UPCOMING")
                drm_key = (m.get("drm_key") or "").strip()
                item = ensure_item(grouped, key, clean_title, t1, t2, sport, thumb, "Willow Cricket HD", st if st else "live", match_time)
                stream_dict = m.get("stream_url_alpha") or {}
                if isinstance(stream_dict, dict):
                    for srv_name, srv_url in stream_dict.items():
                        add_stream(item, srv_url, f"Server {len(item['stream_links']) + 1} (Willow {srv_name})", license_key=drm_key)
        except Exception as e:
            logger.debug(f"Willow JSON parse error: {e}")

    for m3u_key, league_name, srv_tag in (
        ("willow_m3u", "Willow Cricket HD", "Willow HD"),
        ("primevideo_m3u", "Prime Video Sports", "Prime Video HD"),
    ):
        if raw_sources.get(m3u_key):
            try:
                cur_title, cur_logo, cur_key = None, "", ""
                for line in raw_sources[m3u_key].splitlines():
                    line = line.strip()
                    if line.startswith("#EXTINF"):
                        m_logo = re.search(r'tvg-logo="([^"]*)"', line)
                        cur_logo = m_logo.group(1) if m_logo else ""
                        cur_title = line.split(",")[-1].strip()
                    elif "license_key=" in line:
                        cur_key = line.split("license_key=")[-1].strip()
                    elif line.startswith("http"):
                        if cur_title:
                            key, clean_title, t1, t2, sport = extract_teams_and_key(cur_title, "Cricket")
                            item = ensure_item(grouped, key, clean_title, t1, t2, sport, cur_logo, league_name, "live")
                            add_stream(item, line, f"Server {len(item['stream_links']) + 1} ({srv_tag})", license_key=cur_key)
                        cur_title, cur_key = None, ""
            except Exception as e:
                logger.debug(f"{m3u_key} parse error: {e}")

    # ── 3. SonyLIV Live Events (drmlive JSON + M3U + sm-monirulislam JSON — Cricket & Football!) ──
    for sl_key in ("drmlive_sonyliv_json", "sm_sonyliv_json"):
        if raw_sources.get(sl_key):
            try:
                sl_data = json.loads(raw_sources[sl_key])
                for m in sl_data.get("matches", []):
                    is_live = bool(m.get("isLive")) or str(m.get("status", "")).lower() == "live"
                    title = (m.get("match_name") or m.get("title") or m.get("event_name") or "").strip()
                    if not title:
                        continue
                    cat = (m.get("event_category") or "").strip()
                    league = (m.get("event_name") or m.get("broadcast_channel") or "SonyLIV Sports").strip()
                    thumb = (m.get("src") or m.get("poster") or "").strip()
                    lang = (m.get("audioLanguageName") or "HD").strip()
                    key, clean_title, t1, t2, sport = extract_teams_and_key(title, cat)
                    item = ensure_item(
                        grouped, key, clean_title, t1, t2, sport,
                        thumb, league, "live" if is_live else "upcoming",
                        "LIVE NOW" if is_live else "UPCOMING"
                    )
                    if is_live:
                        for u_field, tag in (("dai_url", f"SonyLIV {lang}"), ("pub_url", f"SonyLIV CDN {lang}"), ("video_url", f"SonyLIV Backup {lang}")):
                            s_url = (m.get(u_field) or "").strip()
                            if s_url:
                                add_stream(item, s_url, f"Server {len(item['stream_links']) + 1} ({tag})")
            except Exception as e:
                logger.debug(f"{sl_key} parse error: {e}")

    if raw_sources.get("drmlive_sonyliv_m3u"):
        try:
            cur_title, cur_logo = None, ""
            for line in raw_sources["drmlive_sonyliv_m3u"].splitlines():
                line = line.strip()
                if line.startswith("#EXTINF"):
                    m_logo = re.search(r'tvg-logo="([^"]*)"', line)
                    cur_logo = m_logo.group(1) if m_logo else ""
                    cur_title = line.split(",")[-1].strip()
                elif line.startswith("http"):
                    if cur_title:
                        key, clean_title, t1, t2, sport = extract_teams_and_key(cur_title)
                        lang = "HD"
                        for l in ("ENG", "HIN", "TAM", "TEL", "KAN", "BEN"):
                            if f"[{l}]" in cur_title or f"/{l}/" in line:
                                lang = l
                                break
                        item = ensure_item(grouped, key, clean_title, t1, t2, sport, cur_logo, "SonyLIV Sports", "live")
                        add_stream(item, line, f"Server {len(item['stream_links']) + 1} (SonyLIV {lang})")
                    cur_title = None
        except Exception as e:
            logger.debug(f"drmlive_sonyliv_m3u error: {e}")

    # ── 4. FanCode Live Events (drmlive + kajju027 — Cricket, Football, Hockey, Golf HLS!) ──
    if raw_sources.get("drmlive_fancode_json"):
        try:
            fc = json.loads(raw_sources["drmlive_fancode_json"])
            for m in fc.get("matches", []):
                st = (m.get("status") or "").strip().upper()
                if st in ("COMPLETED", "ENDED", "FINISHED"):
                    continue
                title = (m.get("match_name") or m.get("title") or "").strip()
                if not title:
                    continue
                cat = (m.get("event_category") or "").strip()
                league = (m.get("event_name") or "FanCode Live").strip()
                thumb = (m.get("src") or "").strip()
                start_t = "LIVE NOW" if st == "LIVE" else (m.get("startTime") or "UPCOMING")
                key, clean_title, t1, t2, sport = extract_teams_and_key(title, cat)
                item = ensure_item(
                    grouped, key, clean_title, t1, t2, sport,
                    thumb, league, "live" if st == "LIVE" else "upcoming", start_t
                )
                for u_field, tag in (("adfree_url", "FanCode AdFree HD"), ("dai_url", "FanCode HD"), ("stream_url", "FanCode Stream")):
                    s_url = (m.get(u_field) or "").strip()
                    if s_url:
                        add_stream(item, s_url, f"Server {len(item['stream_links']) + 1} ({tag})")
        except Exception as e:
            logger.debug(f"drmlive_fancode_json error: {e}")

    if raw_sources.get("kajju_fancode_json"):
        try:
            kf = json.loads(raw_sources["kajju_fancode_json"])
            for m in kf.get("matches", []):
                st = (m.get("status") or "").strip().upper()
                if st in ("COMPLETED", "ENDED", "FINISHED"):
                    continue
                title = (m.get("title") or m.get("match_name") or "").strip()
                if not title:
                    continue
                cat = (m.get("category") or m.get("event_category") or "").strip()
                league = (m.get("tournament") or m.get("event_name") or "FanCode Live").strip()
                thumb = (m.get("image") or m.get("src") or "").strip()
                start_t = "LIVE NOW" if st == "LIVE" else (m.get("startTime") or "UPCOMING")
                key, clean_title, t1, t2, sport = extract_teams_and_key(title, cat)
                item = ensure_item(
                    grouped, key, clean_title, t1, t2, sport,
                    thumb, league, "live" if st == "LIVE" else "upcoming", start_t
                )
                st_obj = m.get("streams") or {}
                if isinstance(st_obj, dict):
                    # Prefer BD CDN first, then primary/fancode_cdn
                    for u_field, tag in (
                        ("fancode_bd_cdn", "FanCode BD HD"),
                        ("primary", "FanCode HD"),
                        ("fancode_cdn", "FanCode CDN"),
                    ):
                        s_url = (st_obj.get(u_field) or "").strip()
                        if s_url:
                            add_stream(item, s_url, f"Server {len(item['stream_links']) + 1} ({tag})")
        except Exception as e:
            logger.debug(f"kajju_fancode_json error: {e}")

    # ── 5. Tapmad Live Sports (BD Football League, Saudi Pro League, La Liga, Cricket) ──
    if raw_sources.get("tapmad_json"):
        try:
            t_data = json.loads(raw_sources["tapmad_json"])
            for m in t_data.get("matches", []):
                st = (m.get("status") or "").upper()
                if st in ("COMPLETED", "ENDED", "FINISHED"):
                    continue
                title = (m.get("title") or "").strip()
                if not title:
                    continue
                stream_url = (m.get("stream_url") or "").strip()
                key, clean_title, t1, t2, sport = extract_teams_and_key(title, m.get("category") or "")
                is_live = (st == "LIVE")
                item = ensure_item(
                    grouped, key, clean_title, t1, t2, sport,
                    m.get("thumbnail") or "", "Tapmad Sports",
                    "live" if is_live else "upcoming",
                    "LIVE NOW" if is_live else (m.get("time") or "UPCOMING")
                )
                if stream_url:
                    add_stream(
                        item, stream_url,
                        f"Server {len(item['stream_links']) + 1} (Tapmad {m.get('quality', 'HD')})",
                        headers={"Referer": "https://www.tapmad.com/"}
                    )
        except Exception as e:
            logger.debug(f"Tapmad error: {e}")

    # ── 6. 24/7 Playable LIVE HD Sports Broadcasts (Toffee BD + AynaOTT) ──
    # Ensures users ALWAYS have 15-20+ instant-play LIVE Football & Cricket channels right inside Live Events!
    if raw_sources.get("toffee_json"):
        try:
            tf = json.loads(raw_sources["toffee_json"])
            for c in tf.get("response", []):
                cname = (c.get("name") or "").strip()
                ccat = (c.get("category_name") or "").strip().lower()
                link = (c.get("link") or "").strip()
                if not cname or not link:
                    continue
                if ccat == "sports" or any(k in cname.lower() for k in ("sony ten", "sony sports", "t sports", "eurosport", "star sports", "ten sports", "cricket", "fifa", "wc match")):
                    sport_cat = "Cricket" if any(k in cname.lower() for k in ("cricket",)) else ("Football" if any(k in cname.lower() for k in ("wc match", "fifa", "football")) else "Sports")
                    ch_key = "ch_" + re.sub(r'[^a-z0-9]', '', cname.lower())
                    hdrs = {}
                    if c.get("cookie"):
                        hdrs["Cookie"] = c["cookie"]
                    if isinstance(c.get("headers"), dict):
                        hdrs.update(c["headers"])
                    item = ensure_item(
                        channels_24x7, ch_key, f"{cname} (Live Sports)", cname, "", sport_cat,
                        c.get("logo") or "", "Live Sports Broadcast HD", "live", "LIVE 24/7",
                        is_channel=True
                    )
                    add_stream(item, link, f"Server {len(item['stream_links']) + 1} (Toffee BD HD)", headers=hdrs or None)
        except Exception as e:
            logger.debug(f"Toffee sports error: {e}")

    if raw_sources.get("aynaott_json"):
        try:
            ay = json.loads(raw_sources["aynaott_json"])
            for c in ay.get("response", []):
                cname = (c.get("name") or c.get("title") or "").strip()
                link = (c.get("url") or c.get("link") or "").strip()
                if not cname or not link:
                    continue
                clow = cname.lower()
                if not any(w in clow for w in _AYNA_SPORTS_WHITELIST):
                    continue
                if any(k in clow for k in ("cricket", "willow", "ptv sports", "t sports")):
                    sport_cat = "Cricket"
                elif any(k in clow for k in ("bein", "fifa", "goal", "tnt sport", "talk sport")):
                    sport_cat = "Football"
                else:
                    sport_cat = "Sports"
                ch_key = "ch_" + re.sub(r'[^a-z0-9]', '', clow)
                item = ensure_item(
                    channels_24x7, ch_key, f"{cname} (Live Sports)", cname, "", sport_cat,
                    c.get("logo") or "", "Live Sports Broadcast HD", "live", "LIVE 24/7",
                    is_channel=True
                )
                add_stream(item, link, f"Server {len(item['stream_links']) + 1} (HD Live)")
        except Exception as e:
            logger.debug(f"AynaOTT sports error: {e}")

    # ── 7. Parallel stream validation (global CDNs checked live; regional BD CDNs trusted) ──
    all_items = list(grouped.values()) + list(channels_24x7.values())
    all_unique_streams = {}
    for ev in all_items:
        for sl in ev.get("stream_links", []):
            u = sl.get("url")
            if u and u not in all_unique_streams:
                all_unique_streams[u] = sl.get("headers")

    if all_unique_streams:
        logger.info(f"Validating {len(all_unique_streams)} sports streams...")
        with ThreadPoolExecutor(max_workers=24) as executor:
            check_results = dict(executor.map(
                lambda item: (item[0], is_stream_alive(item[0], item[1])),
                all_unique_streams.items()
            ))

        for ev in all_items:
            alive_links = []
            for sl in ev.get("stream_links", []):
                u = sl.get("url")
                if check_results.get(u, False):
                    alive_links.append(sl)

            for idx, sl in enumerate(alive_links):
                m_sub = re.search(r'\((.*?)\)', sl.get("label", ""))
                sub_label = f" ({m_sub.group(1)})" if m_sub else ""
                sl["label"] = f"Server {idx + 1}{sub_label}"

            ev["stream_links"] = alive_links
            ev["server_urls"] = [sl["url"] for sl in alive_links]

            if not alive_links:
                ev["status"] = "upcoming"
                ev["status_display"] = "UPCOMING"
                if ev.get("match_time") == "LIVE NOW":
                    ev["match_time"] = "UPCOMING"
            else:
                ev["status"] = "live"
                ev["status_display"] = "LIVE"
                if not ev.get("_is_channel"):
                    ev["match_time"] = "LIVE NOW"

    # Drop any 24/7 broadcast channel that has 0 alive links; keep matches (both LIVE and UPCOMING)
    live_matches = [e for e in grouped.values() if e["status"] == "live" and e["stream_links"]]
    live_channels = [e for e in channels_24x7.values() if e["status"] == "live" and e["stream_links"]]
    upcoming_matches = [e for e in grouped.values() if e["status"] != "live"]

    live_matches.sort(key=lambda x: -len(x["stream_links"]))
    # Prioritize top BD-loved sports channels first (T Sports, Sony Ten, Willow, beIN, PTV, TNT, ESPN, FIFA+)
    def _ch_priority(ev):
        tl = ev["title"].lower()
        for idx, kw in enumerate(("t sports", "sony ten sports 1", "sony ten sports 2", "sony ten sports 5", "sony ten cricket", "willow tv", "bein sports", "tnt sport", "ptv sports", "espn", "fifa+", "eurosport")):
            if kw in tl:
                return idx
        return 50
    live_channels.sort(key=_ch_priority)
    # Sort upcoming so Football & Cricket come first
    upcoming_matches.sort(key=lambda x: (0 if x["sport"] in ("Cricket", "Football") else 1, x["title"]))

    events = live_matches + live_channels + upcoming_matches

    for i, ev in enumerate(events):
        ev.pop("_is_channel", None)
        ev["id"] = i + 1

    live_count = sum(1 for e in events if e["status"] == "live")
    upcoming_count = sum(1 for e in events if e["status"] == "upcoming")

    result = {
        "code": 0,
        "total_matches": len(events),
        "live_count": live_count,
        "upcoming_count": upcoming_count,
        "matches": [
            {
                "match_id": str(e["id"]),
                "title": e["title"],
                "teams": f"{e['team1_name']} vs {e['team2_name']}" if e["team2_name"] else e["title"],
                "league": e["league"],
                "sport": e["sport"],
                "status": e["status"],
                "status_display": e["status_display"],
                "match_time": e["match_time"],
                "thumbnail": e["thumbnail"],
                "cover_image": e.get("cover_image") or e.get("thumbnail") or "",
                "team1_logo": e.get("team1_logo") or "",
                "team2_logo": e.get("team2_logo") or "",
                "server_urls": e["server_urls"],
                "stream_links": e["stream_links"]
            }
            for e in events
        ],
        "list": events
    }

    try:
        import os
        pub_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public", "live_events.json")
        with open(pub_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.debug(f"Save live_events.json error: {e}")

    return result


def get_live_sports_data(force_refresh: bool = False) -> dict:
    global _cached_sports
    now = time.time()
    if not force_refresh and _cached_sports["data"] and (now - _cached_sports["timestamp"] < 600):
        return dict(_cached_sports["data"])

    try:
        fresh_data = fetch_aggregated_sports_sync()
        if fresh_data and fresh_data.get("total_matches", 0) > 0:
            _cached_sports = {
                "data": fresh_data,
                "timestamp": now
            }
            return fresh_data
    except Exception as e:
        logger.error(f"Error fetching aggregated live sports: {e}")

    if _cached_sports["data"]:
        return _cached_sports["data"]
    return {"code": 0, "total_matches": 0, "live_count": 0, "upcoming_count": 0, "matches": [], "list": []}


async def get_live_sports_data_async(pool=None, force_refresh: bool = False) -> dict:
    global _cached_sports
    now = time.time()

    if not force_refresh and _cached_sports["data"] and (now - _cached_sports["timestamp"] < 600):
        data = dict(_cached_sports["data"])
    else:
        try:
            import asyncio
            fresh_data = await asyncio.to_thread(fetch_aggregated_sports_sync)
            if fresh_data and fresh_data.get("total_matches", 0) > 0:
                _cached_sports = {
                    "data": fresh_data,
                    "timestamp": now
                }
                data = dict(fresh_data)
            else:
                data = _cached_sports.get("data") or {"code": 0, "total_matches": 0, "matches": [], "list": []}
        except Exception as e:
            logger.error(f"Error fetching aggregated live sports async: {e}")
            data = _cached_sports.get("data") or {"code": 0, "total_matches": 0, "matches": [], "list": []}

    # Merge with manual DB entries if pool provided
    if pool:
        try:
            import aiomysql
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("SELECT * FROM live_sports ORDER BY created_at DESC")
                    rows = await cur.fetchall()
                    if rows:
                        custom_items = []
                        for r in rows:
                            try:
                                links = json.loads(r["stream_links"]) if isinstance(r["stream_links"], str) else (r["stream_links"] or [])
                            except Exception:
                                links = []
                            custom_items.append({
                                "id": r["id"],
                                "title": r["title"],
                                "match_title": r["title"],
                                "team1_name": r["team1_name"] or "",
                                "team2_name": r["team2_name"] or "",
                                "team1_logo": r["team1_logo"] or "",
                                "team2_logo": r["team2_logo"] or "",
                                "league": "Custom Sports",
                                "sport": _normalize_sport("", r["title"]),
                                "status": "live",
                                "status_display": "LIVE",
                                "match_time": "LIVE NOW",
                                "thumbnail": r["logo"] or "",
                                "logo": r["logo"] or "",
                                "stream_links": links,
                                "server_urls": [l.get("url") for l in links if isinstance(l, dict) and l.get("url")]
                            })
                        merged_list = custom_items + [it for it in data.get("list", []) if it.get("title") not in [c["title"] for c in custom_items]]
                        merged_matches = custom_items + [it for it in data.get("matches", []) if it.get("title") not in [c["title"] for c in custom_items]]
                        data["list"] = merged_list
                        data["matches"] = merged_matches
                        data["total_matches"] = len(merged_list)
                        data["live_count"] = sum(1 for it in merged_list if it.get("status") == "live")
        except Exception as e:
            logger.debug(f"DB merge sports error: {e}")

    return data


if __name__ == "__main__":
    print("=" * 60)
    print("Running sports updater cycle (10m crontab)...")
    res = get_live_sports_data(force_refresh=True)
    total = res.get("total_matches", 0)
    live = res.get("live_count", 0)
    upcoming = res.get("upcoming_count", 0)
    print(f"Cycle completed successfully. Total: {total} (Live: {live}, Upcoming: {upcoming})")
    print("=" * 60)
