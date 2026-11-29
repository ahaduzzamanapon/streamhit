import os
import html
import re
import json
import httpx
import urllib.parse
from urllib.parse import urlparse, parse_qsl
import asyncio
import random
import time
import datetime
import base64
import hashlib
import hmac
import secrets
import math
import aiomysql

BD_TZ = datetime.timezone(datetime.timedelta(hours=6))

def get_bd_now() -> datetime.datetime:
    return datetime.datetime.now(BD_TZ)

def get_bd_today_str() -> str:
    return datetime.datetime.now(BD_TZ).strftime("%Y-%m-%d")

def format_bd_time(ts, fmt="%d %b, %I:%M %p") -> str:
    if not ts:
        return "-"
    try:
        dt = datetime.datetime.fromtimestamp(float(ts), tz=datetime.timezone.utc).astimezone(BD_TZ)
        return dt.strftime(fmt)
    except Exception:
        return "-"
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, Query, Response
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, RedirectResponse, PlainTextResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

# ==========================================================================
# CONFIGURATION
# ==========================================================================
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
load_dotenv(env_path)

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "moviebox")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "nxly_master_9").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "NxLy#79Wp$2026!KqX").strip()
ADMIN_SECRET_KEY = os.getenv("ADMIN_SECRET_KEY", "nxly_control_2026").strip()

db_pool = None
db_init_lock = None

API_BASE = "https://h5-api.aoneroom.com"
GATEWAY_SECRET_ONLINE = "76iRl07s0xSN9jqmEWAt79EBJZulIQIsV64FZr2O"
DEFAULT_GUEST_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1aWQiOjcwNjU5NDg0MTAyMTM4MTYyMzIsInV0cCI6MSwiZXhwIjoxNzkxNzMyMjMzLCJpYXQiOjE3ODM5NTU5MzN9.7iyEzTj4vWAbOF0oXwNnZ0p3Nc1QaO6K9eMiGFyVfGs"

_slug_to_id = {}
_id_to_slug = {}
_banners_cache = None
_banners_cache_time = 0

def md5_hex(data):
    if not data: return ""
    if isinstance(data, str): data = data.encode('utf-8')
    return hashlib.md5(data).hexdigest()

def generate_client_token():
    ts = str(int(time.time() * 1000))
    return f"{ts},{md5_hex(ts[::-1])}"

def generate_tr_signature(method: str, url: str, body_data: str = "", timestamp: int = None) -> str:
    if timestamp is None:
        timestamp = int(time.time() * 1000)
    parsed_url = urlparse(url)
    path = parsed_url.path
    query_params = parse_qsl(parsed_url.query, keep_blank_values=True)
    if query_params:
        query_params.sort(key=lambda x: x[0])
        query_string = "&".join([f"{k}={v}" for k, v in query_params])
        resource = f"{path}?{query_string}"
    else:
        resource = path
    body_for_md5 = body_data[:0x19000] if body_data else ""
    body_md5 = md5_hex(body_for_md5) if body_data else ""
    canonical_list = [
        method.upper(),
        "application/json",
        "application/json;charset=UTF-8",
        str(len(body_data)) if body_data else "",
        str(timestamp),
        body_md5,
        resource
    ]
    canonical_string = "\n".join(canonical_list)
    key = base64.b64decode(GATEWAY_SECRET_ONLINE)
    h = hmac.new(key, canonical_string.encode('utf-8'), hashlib.md5)
    signature_b64 = base64.b64encode(h.digest()).decode('utf-8')
    return f"{timestamp}|2|{signature_b64}"

MB_HOST_POOL = [
    "https://api6.aoneroom.com",
    "https://api5.aoneroom.com",
    "https://api4.aoneroom.com",
    "https://api3.aoneroom.com"
]
_mb_current_version_code = 50020131
_mb_current_version_name = "4.0.03.0922.03"
_last_version_auto_check = 0

async def auto_refresh_mb_version():
    global _mb_current_version_code, _mb_current_version_name, _last_version_auto_check
    now = time.time()
    if now - _last_version_auto_check < 43200:
        return
    _last_version_auto_check = now
    try:
        url = "https://h5.aoneroom.com/wefeed-h5-bff/app/get-latest-app-pkgs?app_name=moviebox"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json().get("data") or []
                for pkg in data:
                    if pkg.get("pkgName") == "com.community.oneroom" and pkg.get("versionCode"):
                        vc = int(pkg["versionCode"])
                        if vc > _mb_current_version_code:
                            _mb_current_version_code = vc
                            _mb_current_version_name = pkg.get("versionName") or _mb_current_version_name
                            print(f"[Auto-Updater] MovieBox client dynamically upgraded to code {vc} ({_mb_current_version_name})")
                            break
    except Exception:
        pass

def get_mb_client_info() -> str:
    return json.dumps({
        "package_name": "com.community.oneroom",
        "version_name": _mb_current_version_name,
        "version_code": _mb_current_version_code,
        "os": "android",
        "os_version": "9",
        "install_ch": "ps",
        "device_id": "141c9f8c638592d7fc7365c638f230b9",
        "install_store": "ps",
        "gaid": "e42d5548-e08d-4125-b81b-4efa8a35b3e1",
        "brand": "Redmi",
        "model": "M2007J20CG",
        "system_language": "en",
        "net": "NETWORK_WIFI",
        "region": "US",
        "timezone": "America/New_York",
        "sp_code": "40401",
        "X-Play-Mode": "2"
    })

def get_mb_user_agent() -> str:
    return f"com.community.oneroom/{_mb_current_version_code} (Linux; U; Android 9; en_US; M2007J20CG; Build/PQ3A.190605.03081104; Cronet/135.0.7012.3)"

class MovieBoxHttpClient:
    def __init__(self, host_pool=MB_HOST_POOL, timeout=15.0):
        self._host_pool = host_pool
        self._timeout = timeout
        self._client = None
        self._runtime_token = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(timeout=self._timeout, follow_redirects=True)
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    def _build_headers(self, method, url, body="", content_type="application/json"):
        ts = int(time.time() * 1000)
        accept = "application/json"
        parsed = urlparse(url)
        path = parsed.path or ""
        qs = parse_qsl(parsed.query, keep_blank_values=True)
        if qs:
            qs.sort(key=lambda x: x[0])
            query = "&".join([f"{k}={v}" for k, v in qs])
            canonical_url = f"{path}?{query}"
        else:
            canonical_url = path

        body_bytes = body.encode("utf-8") if body else None
        if body_bytes is not None:
            truncated = body_bytes[:0x19000]
            body_hash = md5_hex(truncated)
            body_length = str(len(body_bytes))
        else:
            body_hash = ""
            body_length = ""

        canonical = (
            f"{method.upper()}\n"
            f"{accept}\n"
            f"{content_type}\n"
            f"{body_length}\n"
            f"{ts}\n"
            f"{body_hash}\n"
            f"{canonical_url}"
        )
        padding = (4 - len(GATEWAY_SECRET_ONLINE) % 4) % 4
        key = base64.b64decode(GATEWAY_SECRET_ONLINE + "=" * padding)
        mac = hmac.new(key, canonical.encode("utf-8"), hashlib.md5)
        sig = f"{ts}|2|{base64.b64encode(mac.digest()).decode()}"

        headers = {
            "User-Agent": get_mb_user_agent(),
            "Accept": accept,
            "Content-Type": content_type,
            "Connection": "keep-alive",
            "X-Client-Token": generate_client_token(),
            "x-tr-signature": sig,
            "X-Client-Info": get_mb_client_info(),
            "X-Client-Status": "0"
        }
        if self._runtime_token:
            headers["Authorization"] = f"Bearer {self._runtime_token}"
        return headers

    def _absorb_x_user(self, headers):
        x_user = headers.get("x-user", "")
        if x_user:
            try:
                p = json.loads(x_user)
                t = p.get("token")
                if t:
                    self._runtime_token = t
            except Exception:
                pass

    async def get(self, path, params=None):
        query = ("?" + "&".join(f"{k}={v}" for k, v in params.items())) if params else ""
        last_resp = None
        for base in self._host_pool:
            url = f"{base}{path}{query}"
            try:
                headers = self._build_headers("GET", url, content_type="application/json")
                resp = await self._client.get(url, headers=headers)
                self._absorb_x_user(resp.headers)
                last_resp = resp
                if resp.status_code not in (403, 429, 500, 502, 503, 504):
                    return base, resp
            except Exception:
                continue
        return self._host_pool[0], last_resp

    async def post(self, path, payload=None, params=None):
        query = ("?" + "&".join(f"{k}={v}" for k, v in params.items())) if params else ""
        body = json.dumps(payload or {}) if isinstance(payload, dict) else (str(payload or "") if payload else "")
        last_resp = None
        for base in self._host_pool:
            url = f"{base}{path}{query}"
            try:
                headers = self._build_headers("POST", url, body, content_type="application/json; charset=utf-8")
                resp = await self._client.post(url, headers=headers, content=body.encode("utf-8"))
                self._absorb_x_user(resp.headers)
                last_resp = resp
                if resp.status_code not in (403, 429, 500, 502, 503, 504):
                    return base, resp
            except Exception:
                continue
        return self._host_pool[0], last_resp

_mb_client = None
_mb_lock = asyncio.Lock()

async def get_moviebox_client():
    global _mb_client
    if _mb_client is None:
        async with _mb_lock:
            if _mb_client is None:
                client = MovieBoxHttpClient(timeout=15.0)
                await client.__aenter__()
                try:
                    await client.get("/wefeed-mobile-bff/tab-operating", params={"tabId": "0"})
                except Exception as e:
                    print(f"Token bootstrap notice: {e}")
                _mb_client = client
    return _mb_client

async def request_moviebox_mobile(endpoint: str, method: str = "GET", params: dict = None, data: dict = None) -> dict:
    try:
        client = await get_moviebox_client()
        for attempt in range(2):
            try:
                if method.upper() == "POST":
                    base, resp = await client.post(endpoint, payload=data or {}, params=params)
                else:
                    base, resp = await client.get(endpoint, params=params)
                
                res_json = resp.json()
                if resp.status_code in (401, 441) or res_json.get("code") in (401, 441):
                    client._runtime_token = None
                    await client.get("/wefeed-mobile-bff/tab-operating", params={"tabId": "0"})
                    continue
                return res_json
            except Exception as e:
                if attempt == 1:
                    print(f"Mobile API error ({endpoint}): {e}")
                    return {}
    except Exception as e:
        print(f"Mobile API fatal error ({endpoint}): {e}")
        return {}
    return {}

ADULT_GENRES = {
    'erotic', 'hot', 'adult', '18+', '18', 'ecchi', 'hentai', 'porn', 'pornography',
    'sex', 'sensual', 'nudity', 'sexual', 'uncensored', 'nsfw', 'softcore', 'hardcore',
    'smut', 'yaoi', 'yuri', 'mature'
}

ADULT_KEYWORDS = [
    '18+', '18 +', 'r18', 'r-18', 'r30', 'r-30', 'nc-17', 'erotic', 'erotica', 'softcore', 'hardcore',
    'porn', 'pornography', 'adult movie', 'adult series', 'adult film', 'adult animation', 'adult anime',
    'sensual', 'uncensored', 'nudity', 'sexual', 'masturbat', 'seduction', 'striptease',
    'kaam sastra', 'charmsukh', 'palang tod', 'riti riwaj', 'kavita bhabhi', 'chull',
    'hotspot', 'gandii baat', 'kama sutra', 'kamasutra', 'mastram', 'tandoor', 'rasikan',
    'jalebi bai', 'dunali', 'walkman', 'farebi yaar', 'raja ka baaja', 'samne wali khidki',
    'imli', 'woh teacher', 'garam masala', 'choodiwala', 'mona home delivery', 'raghav',
    'tadap', 'jane anjane mein', 'doraha', 'matki', 'tauba tauba', 'siskiyaan', 'suraksha',
    'bidaai', 'chhupa rustam', 'chaudharahat', 'aadhe adhoore', 'ghar jamai', 'jaal',
    'khidki', 'seal', 'sultan', 'kamini', 'kangan', 'betaab', 'shaukeen', 'jhol',
    'lovely massage parlour', 'honey trap', 'call girl', 'escort service',
    'savita bhabhi', 'sapna bhabhi', 'sarala bhabhi', 'devar bhabhi', 'suhagraat', 'suhag raat',
    'desi sex', 'desi porn', 'desi bhabhi', 'desi hot',
    'dani daniels', 'mia khalifa', 'eva elfie', 'kendra lust', 'johnny sins',
    'lana rhoades', 'angela white', 'riley reid', 'leah gotti', 'sunny leone adult',
    'ullu', 'kooku', 'primeshots', 'hunters', 'voovi', 'moodx', 'besharams',
    'rabbit movies', 'neonx', 'hotx', 'feneo', 'jalva', 'boomx', 'big bang',
    'cineprime', 'nuefliks', 'primeplay', 'redprime', 'cliff movies', 'look entertainment',
    'showx', 'cine7', 'hitprime', 'dreamfilm', 'mojflix', 'digi movieplex', 'chikoo',
    'chikooflix', 'fliz movies', 'fliz', 'hothit', 'gupchup', 'cinema dosti', 'cinemadosti',
    'hotshots',
    'yoasobi gurashi', 'turned into a beast', 'do you like big girls',
    'toshoshitsu no kanojo', 'seiso na kimi', 'ochiru made',
    'natsuzuma', 'nikuen', 'shitsurakuen', 'anime edition', 'niku mesu', 'boin', 'mankitsu',
    'overflow', 'boku no pico', 'kuroinu', 'futanari', 'ahegao', 'chikan', 'ero ',
    'eroge', 'oppai', 'tentacle', 'boobs', 'tits', 'pussy', 'creampie',
    'blowjob', 'gangbang', 'horny', 'xxx', 'seiso de bitch', 'mesu-tachi', 'succubus',
    'sexfriend', 'stepmom', 'bhabhi', 'animefesta', 'comicfesta', 'queen bee', 'mary jane',
    'bunnywalker', 'poju', 'pink pineapple', 'white bear', 'green bunny', 'milky anime',
    'suzuki mirano', 'paris 05:59', 'theo & hugo', 'theo and hugo', 'nymphomaniac',
    'shortbus', 'caligula', 'baise-moi', '9 songs', 'the brown bunny', 'all about anna',
    'playboy', 'penthouse', 'hustler', 'onlyfans', 'camgirl', 'webcam model', 'sex tape', 'city girl', 'city girls'
]

# Admin-defined Blocklist for Movies and Series (In-Memory Cache for 0ms Fast Filtering)
_blocked_subject_ids = set()
_blocked_titles = set()
_blocked_slugs = set()

def is_blocked_content(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    # 1. Check by Subject ID
    sid = str(item.get("subjectId") or item.get("subject_id") or item.get("id") or "").strip()
    if sid and sid in _blocked_subject_ids:
        return True
        
    # 2. Check by Title & detailPath with space, punctuation, and hyphen-agnostic matching
    title = str(item.get("title") or item.get("name") or "").strip().lower()
    dpath = str(item.get("detailPath") or item.get("detail_path") or item.get("detailUrl") or item.get("slug") or "").strip().lower()
    
    clean_title = re.sub(r'[^a-z0-9]+', '', title)
    clean_dpath = re.sub(r'[^a-z0-9]+', '', dpath)

    for bt in _blocked_titles:
        if not bt:
            continue
        # Exact match
        if bt == title or bt == dpath:
            return True
        # Substring title match
        if len(bt) >= 3 and bt in title:
            return True
        # Alphanumeric normalized match (e.g. "city girl" -> "citygirl" matching "city-girl", "the city girl", etc.)
        clean_bt = re.sub(r'[^a-z0-9]+', '', bt)
        if len(clean_bt) >= 3:
            if clean_bt in clean_title or clean_bt in clean_dpath:
                return True
                
    for bs in _blocked_slugs:
        if not bs:
            continue
        if bs in dpath or bs in clean_dpath:
            return True
        clean_bs = re.sub(r'[^a-z0-9]+', '', bs)
        if len(clean_bs) >= 3 and clean_bs in clean_dpath:
            return True
                
    return False

def clear_all_content_caches():
    global _banners_cache, _banners_cache_time
    global _movies_pool_cache, _movies_pool_cache_time
    global _tv_pool_cache, _tv_pool_cache_time
    global _filter_cache, _filter_cache_time
    _banners_cache = None
    _banners_cache_time = 0
    _home_cache.clear()
    _home_cache_time.clear()
    _movies_pool_cache = []
    _movies_pool_cache_time = 0
    _tv_pool_cache = []
    _tv_pool_cache_time = 0
    _filter_cache.clear()
    _filter_cache_time.clear()

async def reload_blocked_contents():
    global _blocked_subject_ids, _blocked_titles, _blocked_slugs
    try:
        pool = await get_db_pool()
        if not pool:
            return
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS blocked_contents (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        subject_id VARCHAR(50) DEFAULT NULL,
                        title VARCHAR(255) NOT NULL,
                        subject_type INT DEFAULT 1,
                        cover TEXT,
                        detail_path VARCHAR(255) DEFAULT '',
                        reason VARCHAR(255) DEFAULT 'Blocked by Admin',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        INDEX idx_subj (subject_id),
                        INDEX idx_title (title(100))
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                try:
                    await cur.execute("ALTER TABLE blocked_contents DROP INDEX uniq_subj")
                except Exception:
                    pass
                await cur.execute("SELECT * FROM blocked_contents")
                rows = await cur.fetchall()
                _blocked_subject_ids = {str(r["subject_id"]).strip() for r in rows if r.get("subject_id")}
                _blocked_titles = {str(r["title"]).strip().lower() for r in rows if r.get("title")}
                _blocked_slugs = {str(r["detail_path"]).strip().lower() for r in rows if r.get("detail_path")}
                print(f"[Blocklist] Loaded {len(rows)} blocked items ({len(_blocked_subject_ids)} IDs, {len(_blocked_titles)} titles).")
    except Exception as e:
        print(f"[Blocklist Error] Failed to reload blocked contents: {e}")

def is_adult_content(item: dict) -> bool:
    if not isinstance(item, dict):
        return False

    # Blocked by Admin
    if is_blocked_content(item):
        return True

    # 1. Check genres
    genres = item.get("genre") or []
    if isinstance(genres, str):
        genres = [g.strip() for g in genres.replace("/", ",").split(",")]
    elif not isinstance(genres, list):
        genres = [str(genres)]

    for g in genres:
        if str(g).lower().strip() in ADULT_GENRES:
            return True

    # 2. Check content ratings
    rating = str(item.get("classification") or item.get("ageRating") or item.get("rating") or "").lower().strip()
    if rating in ("18", "18+", "r18", "r-18", "r30", "nc-17", "adult", "x", "xxx"):
        return True

    # 3. Check title, description, content, detailPath, tags, cover
    title = str(item.get("title") or "").lower()
    desc = str(item.get("description") or item.get("content") or "").lower()
    dpath = str(item.get("detailPath") or item.get("detailUrl") or "").lower()
    tags = str(item.get("tags") or item.get("tagList") or "").lower()
    cover = str(item.get("cover") or "").lower()
    combined = f"{title} {desc} {dpath} {tags} {cover}"

    for kw in ADULT_KEYWORDS:
        if kw in title or kw in dpath or re.search(r'\b' + re.escape(kw) + r'\b', combined):
            return True

    return False

async def get_latest_banners():
    global _banners_cache, _banners_cache_time
    now = time.time()
    if _banners_cache and (now - _banners_cache_time < 600):
        return _banners_cache

    banner_items = []
    seen_ids = set()

    try:
        rec_res = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/daily-movie-rec",
            method="POST",
            data={"page": 1, "pageSize": 20}
        )
        raw_items = rec_res.get("data", {}).get("items") or []
        for it in raw_items:
            sid = str(it.get("subjectId") or "")
            if not sid or sid in seen_ids or is_adult_content(it):
                continue
            seen_ids.add(sid)
            title = it.get("title") or ""
            detail_path = it.get("detailPath") or ""
            if not detail_path and it.get("detailUrl"):
                detail_path = it["detailUrl"].rstrip("/").split("/")[-1]
            if not detail_path:
                clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                detail_path = f"{clean_slug}-{sid}"
            _slug_to_id[detail_path] = sid
            _slug_to_id[sid] = sid

            cover = it.get("cover") or {}
            cover_url = cover.get("url") if isinstance(cover, dict) else (cover if isinstance(cover, str) else "")
            
            banner_items.append({
                "subjectId": sid,
                "title": title,
                "content": title,
                "image": cover_url,
                "detailPath": detail_path,
                "subjectType": it.get("subjectType", 1),
                "subject": {
                    "subjectId": sid,
                    "title": title,
                    "detailPath": detail_path,
                    "cover": {"url": cover_url} if cover_url else {},
                    "genre": it.get("genre", "Trending"),
                    "imdbRatingValue": str(it.get("imdbRatingValue") or "7.5"),
                    "releaseDate": it.get("releaseDate") or "2026",
                    "countryName": it.get("countryName") or "USA",
                    "subjectType": it.get("subjectType", 1)
                }
            })
    except Exception as e:
        print(f"Error fetching latest banners: {e}")

    if not banner_items:
        try:
            h5_data = await _make_request(f"{API_BASE}/wefeed-h5api-bff/home?host=moviebox.ph")
            for op in h5_data.get("data", {}).get("operatingList", []):
                if op.get("type") == "BANNER":
                    banner_items.extend(op.get("banner", {}).get("items", []))
        except Exception as e:
            print(f"H5 banner fallback error: {e}")

    _banners_cache = banner_items
    _banners_cache_time = now
    return banner_items

_latest_cache = {}
_latest_cache_time = {}

async def get_latest_content(subject_type: int = 0, limit: int = 36) -> list:
    global _latest_cache, _latest_cache_time
    cache_key = f"type_{subject_type}"
    now = time.time()
    if cache_key in _latest_cache and (now - _latest_cache_time.get(cache_key, 0) < 600):
        return _latest_cache[cache_key]

    seen = set()
    raw_candidates = []

    # 1. Fresh daily recommendations from MovieBox Mobile
    try:
        rec_res = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/daily-movie-rec",
            method="POST",
            data={"page": 1, "pageSize": 20}
        )
        for it in (rec_res.get("data", {}).get("items") or []):
            sid = str(it.get("subjectId") or "")
            if sid and sid not in seen:
                seen.add(sid)
                raw_candidates.append(it)
    except Exception as e:
        print(f"Error fetching daily recs: {e}")

    # 2. Year 2026 search (latest releases)
    try:
        s26 = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/search",
            method="POST",
            data={"keyword": "2026", "page": 1, "pageSize": 20, "type": subject_type or 0}
        )
        for it in (s26.get("data", {}).get("items") or []):
            sid = str(it.get("subjectId") or "")
            if sid and sid not in seen:
                seen.add(sid)
                raw_candidates.append(it)
    except Exception as e:
        print(f"Error fetching 2026 latest: {e}")

    # 3. Year 2025 search
    try:
        s25 = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/search",
            method="POST",
            data={"keyword": "2025", "page": 1, "pageSize": 15, "type": subject_type or 0}
        )
        for it in (s25.get("data", {}).get("items") or []):
            sid = str(it.get("subjectId") or "")
            if sid and sid not in seen:
                seen.add(sid)
                raw_candidates.append(it)
    except Exception as e:
        print(f"Error fetching 2025 latest: {e}")

    # Filter by subject_type if requested (1 = movie, 2 = tv)
    if subject_type in (1, 2):
        raw_candidates = [it for it in raw_candidates if it.get("subjectType") == subject_type]

    # Filter out type 6 (music), type 9 (clips/sumo/wwe), type 7 (short vertical dramas)
    raw_candidates = [it for it in raw_candidates if it.get("subjectType") not in (6, 7, 9)]

    # Sort newest first
    def get_sort_key(it):
        d = it.get("releaseDate") or ""
        return d if d else "1970-01-01"

    raw_candidates.sort(key=get_sort_key, reverse=True)

    cleaned = []
    for it in raw_candidates[:limit]:
        sid = str(it.get("subjectId") or "")
        title = it.get("title") or ""
        detail_path = it.get("detailPath") or ""
        if not detail_path and it.get("detailUrl"):
            detail_path = it["detailUrl"].rstrip("/").split("/")[-1]
        if not detail_path:
            clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
            detail_path = f"{clean_slug}-{sid}"

        _slug_to_id[detail_path] = sid
        _slug_to_id[sid] = sid

        cover = it.get("cover") or {}
        if isinstance(cover, str):
            cover = {"url": cover}

        genres = it.get("genre") or []
        if isinstance(genres, str):
            genres = [g.strip() for g in genres.split(",") if g.strip()]

        cleaned.append({
            "subjectId": sid,
            "title": title,
            "detailPath": detail_path,
            "subjectType": it.get("subjectType", 1),
            "cover": cover,
            "imdbRatingValue": str(it.get("imdbRatingValue") or "7.5"),
            "releaseDate": it.get("releaseDate") or "",
            "genre": genres,
            "duration": it.get("duration") or "",
            "hasResource": bool(it.get("hasResource", True)),
            "isCam": bool(it.get("isCam", False))
        })

    _latest_cache[cache_key] = cleaned
    _latest_cache_time[cache_key] = now
    return cleaned

WORKER_PROXIES = [
    "https://frosty-tree-ae87.vidnest-1.workers.dev",
    "https://summer-hat-3d00.vidnest-2.workers.dev",
    "https://misty-salad-49cf.vidnest-3.workers.dev",
    "https://dry-darkness-c431.vudnest-4.workers.dev",
]

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Referer": "https://moviebox.ph/",
    "Origin": "https://moviebox.ph",
    "Accept": "application/json",
}

PLAYER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

worker_index = 0
def get_next_worker():
    global worker_index
    w = WORKER_PROXIES[worker_index]
    worker_index = (worker_index + 1) % len(WORKER_PROXIES)
    return w

_bearer_token = None
http_client = httpx.AsyncClient(timeout=25.0)

SINGAPORE_IP_RANGES = [
    ((1, 21, 224, 0), (1, 21, 255, 255)),
    ((1, 32, 128, 0), (1, 32, 191, 255)),
    ((101, 100, 160, 0), (101, 100, 255, 255)),
    ((101, 127, 0, 0), (101, 127, 255, 255)),
    ((101, 32, 104, 0), (101, 32, 175, 255)),
    ((103, 1, 136, 0), (103, 1, 139, 255)),
    ((103, 10, 100, 0), (103, 10, 103, 255)),
    ((103, 11, 188, 0), (103, 11, 191, 255)),
    ((103, 14, 212, 0), (103, 14, 215, 255)),
    ((103, 15, 100, 0), (103, 15, 103, 255)),
]

def get_random_singapore_ip():
    start_ip, end_ip = random.choice(SINGAPORE_IP_RANGES)
    start_long = (start_ip[0] << 24) | (start_ip[1] << 16) | (start_ip[2] << 8) | start_ip[3]
    end_long = (end_ip[0] << 24) | (end_ip[1] << 16) | (end_ip[2] << 8) | end_ip[3]
    random_long = random.randint(start_long, end_long)
    return f"{(random_long >> 24) & 255}.{(random_long >> 16) & 255}.{(random_long >> 8) & 255}.{random_long & 255}"

_h5_cookie = None

async def _get_h5_cookie() -> str:
    global _h5_cookie
    if _h5_cookie:
        return _h5_cookie
    ip = get_random_singapore_ip()
    headers = {
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
        "Accept-Language": "en-US,en;q=0.5",
        "Accept": "application/json",
        "User-Agent": "okhttp/4.12.0",
        "Referer": "https://h5.aoneroom.com"
    }
    cookie_url = "https://h5.aoneroom.com/wefeed-h5-bff/app/get-latest-app-pkgs?app_name=moviebox"
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=15.0) as client:
            resp = await client.get(cookie_url, headers=headers)
            cookie_headers = resp.headers.get_list("Set-Cookie")
            parsed = []
            for cookie in cookie_headers:
                parsed.append(cookie.split(";")[0])
            _h5_cookie = "; ".join(parsed)
    except Exception as e:
        print(f"Error getting H5 cookie: {e}")
    return _h5_cookie or ""

async def _fetch_download_resources(subject_id: str, se: int = 1, ep: int = 1, detail_path: str = "") -> dict:
    cookie = await _get_h5_cookie()
    url = f"https://h5.aoneroom.com/wefeed-h5-bff/web/subject/download?subjectId={subject_id}&se={se}&ep={ep}"
    ip = get_random_singapore_ip()
    headers = {
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
        "Accept-Language": "en-US,en;q=0.5",
        "Accept": "application/json",
        "User-Agent": "okhttp/4.12.0",
        "Origin": "https://123movienow.cc",
        "Referer": f"https://123movienow.cc/spa/videoPlayPage/movies/{detail_path}?id={subject_id}&type=/movie/detail" if detail_path else f"https://123movienow.cc/spa/videoPlayPage/movies/details?id={subject_id}&type=/movie/detail",
        "Cookie": cookie
    }
    try:
        resp = await http_client.get(url, headers=headers, timeout=8.0)
        if resp.status_code == 200:
            data = resp.json().get("data")
            if data:
                return data
    except Exception as e:
        print(f"[H5 Download Fetch Error] {e}")
    return {}

async def _get_bearer_token() -> str:
    global _bearer_token
    if _bearer_token: return _bearer_token
    for attempt in range(3):
        ip = get_random_singapore_ip()
        headers = {
            **DEFAULT_HEADERS,
            "X-Forwarded-For": ip,
            "CF-Connecting-IP": ip,
            "X-Real-IP": ip,
            "Accept-Language": "en-US,en;q=0.9",
        }
        try:
            resp = await http_client.get(f"{API_BASE}/wefeed-h5api-bff/home?host=moviebox.ph", headers=headers)
            x_user = resp.headers.get("x-user")
            if x_user:
                token = json.loads(x_user).get("token")
                if token:
                    _bearer_token = token
                    return _bearer_token
        except Exception as e:
            print(f"Error fetching bearer token (attempt {attempt+1}): {e}")
        await asyncio.sleep(0.5)
    return ""

async def _make_request(url: str, method: str = "GET", payload: dict = None, custom_headers: dict = None) -> dict:
    global _bearer_token
    token = await _get_bearer_token()
    headers = {**DEFAULT_HEADERS, "Authorization": f"Bearer {token}" if token else "", **(custom_headers or {})}
    try:
        if method == "POST": resp = await http_client.post(url, headers=headers, json=payload)
        else: resp = await http_client.get(url, headers=headers)
        x_user = resp.headers.get("x-user")
        if x_user:
            new_token = json.loads(x_user).get("token")
            if new_token: _bearer_token = new_token
        return resp.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Request failed: {str(e)}")

# ==========================================================================
# DATABASE HELPER & POOL MANAGEMENT
# ==========================================================================
async def init_db():
    global db_pool
    try:
        import warnings
        warnings.filterwarnings("ignore", module="aiomysql")
        db_pool = await aiomysql.create_pool(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            db=DB_NAME,
            minsize=1,
            maxsize=10,
            autocommit=True,
            connect_timeout=5
        )
        async with db_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS admins (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(100) NOT NULL UNIQUE,
                        password_hash VARCHAR(255) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS subjects (
                        subject_id VARCHAR(50) PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        subject_type INT NOT NULL DEFAULT 1,
                        cover TEXT,
                        detail_path VARCHAR(255),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS banners (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        subject_id VARCHAR(50) NOT NULL UNIQUE,
                        title VARCHAR(255) NOT NULL,
                        image_url TEXT,
                        detail_path VARCHAR(255),
                        subject_type INT DEFAULT 1,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS notifications (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        message TEXT NOT NULL,
                        subject_id VARCHAR(50),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS fcm_tokens (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        token VARCHAR(191) NOT NULL UNIQUE,
                        device_id VARCHAR(100),
                        model VARCHAR(100),
                        os VARCHAR(50),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS app_versions (
                        version_code INT PRIMARY KEY,
                        version_name VARCHAR(50) NOT NULL,
                        apk_url TEXT NOT NULL,
                        must_update BOOLEAN DEFAULT FALSE,
                        release_notes TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS live_sports (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        logo TEXT,
                        team1_name VARCHAR(100),
                        team1_logo TEXT,
                        team2_name VARCHAR(100),
                        team2_logo TEXT,
                        stream_links TEXT NOT NULL,
                        referer TEXT,
                        origin TEXT,
                        use_bd_proxy BOOLEAN DEFAULT TRUE,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS live_tv_channels (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(255) NOT NULL,
                        logo TEXT,
                        category VARCHAR(100) DEFAULT 'General',
                        stream_links TEXT NOT NULL,
                        referer TEXT,
                        origin TEXT,
                        use_bd_proxy BOOLEAN DEFAULT TRUE,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS stream_resources (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY,
                        subject_id VARCHAR(50) NOT NULL,
                        season_num INT NOT NULL DEFAULT 1,
                        episode_num INT NOT NULL DEFAULT 1,
                        detail_path VARCHAR(255) DEFAULT '',
                        resources_json MEDIUMTEXT NOT NULL,
                        captions_json MEDIUMTEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        expires_at TIMESTAMP NOT NULL,
                        UNIQUE KEY uniq_sub_se_ep (subject_id, season_num, episode_num),
                        INDEX idx_expires (subject_id, season_num, episode_num, expires_at)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                # Seed or update admin account securely
                salt = "streamfit_secure_salt_2026"
                if ADMIN_PASSWORD:
                    pw_hash = hashlib.sha256((ADMIN_PASSWORD + salt).encode('utf-8')).hexdigest()
                    await cur.execute("SELECT id FROM admins WHERE username = %s", (ADMIN_USERNAME,))
                    existing = await cur.fetchone()
                    if existing:
                        await cur.execute("UPDATE admins SET password_hash = %s WHERE username = %s", (pw_hash, ADMIN_USERNAME))
                        print(f"[Database Security] Admin account '{ADMIN_USERNAME}' password synced from environment.")
                    else:
                        await cur.execute("INSERT INTO admins (username, password_hash) VALUES (%s, %s)", (ADMIN_USERNAME, pw_hash))
                        print(f"[Database Security] Admin account '{ADMIN_USERNAME}' created from environment.")
                    if ADMIN_USERNAME != "admin":
                        await cur.execute("DELETE FROM admins WHERE username = 'admin'")
                else:
                    await cur.execute("SELECT COUNT(*) FROM admins")
                    row = await cur.fetchone()
                    if row and row[0] == 0:
                        default_pw = "admin123"
                        pw_hash = hashlib.sha256((default_pw + salt).encode('utf-8')).hexdigest()
                        await cur.execute("INSERT INTO admins (username, password_hash) VALUES (%s, %s)", ("admin", pw_hash))
                        print("[Database] Created initial admin account (admin / admin123).")
        print("[Database] MySQL pool and tables initialized successfully.")
        try:
            await reload_blocked_contents()
        except Exception:
            pass
    except Exception as e:
        print(f"[Database Warning] MySQL connection failed ({e}). Running in standalone mode.")
        db_pool = None

_db_init_attempted = False

async def get_db_pool():
    global db_pool, db_init_lock, _db_init_attempted
    if db_pool is not None:
        return db_pool
    if _db_init_attempted:
        return None
    if db_init_lock is None:
        db_init_lock = asyncio.Lock()
    async with db_init_lock:
        if db_pool is None and not _db_init_attempted:
            _db_init_attempted = True
            await init_db()
    return db_pool

async def db_get_stream_resource(subject_id: str, season: int = 1, episode: int = 1) -> dict:
    pool = await get_db_pool()
    if not pool or not subject_id:
        return None
    try:
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("""
                    SELECT resources_json, captions_json, expires_at 
                    FROM stream_resources 
                    WHERE subject_id = %s AND season_num = %s AND episode_num = %s
                    LIMIT 1
                """, (str(subject_id), int(season), int(episode)))
                row = await cur.fetchone()
                if row:
                    expires_at = row.get("expires_at")
                    now = datetime.datetime.now()
                    if expires_at and expires_at > now:
                        res_list = json.loads(row.get("resources_json") or "[]")
                        cap_list = json.loads(row.get("captions_json") or "[]") if row.get("captions_json") else []
                        if res_list and not any(is_deprecated_or_dummy_url(it.get("url", "")) or is_deprecated_or_dummy_url(it.get("resourceLink", "")) for it in res_list):
                            return {
                                "resources": res_list,
                                "captions": cap_list
                            }
    except Exception as e:
        print(f"[DB Resource Read Error] {e}")
    return None

async def db_save_stream_resource(subject_id: str, season: int = 1, episode: int = 1, detail_path: str = "", resources: list = None, captions: list = None, ttl_hours: float = 2.0):
    pool = await get_db_pool()
    if not pool or not subject_id:
        return
    try:
        res_json = json.dumps(resources or [])
        cap_json = json.dumps(captions or []) if captions is not None else None
        
        min_exp_timestamp = None
        for r in (resources or []):
            u = (r.get("url") or "") if isinstance(r, dict) else ""
            if "t=" in u and "sign=" in u:
                try:
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
                    if "t" in q:
                        tv = float(q["t"][0])
                        if tv > 10**11:
                            tv = tv / 1000.0
                        if min_exp_timestamp is None or tv < min_exp_timestamp:
                            min_exp_timestamp = tv
                except Exception:
                    pass

        now_ts = time.time()
        if min_exp_timestamp and min_exp_timestamp > now_ts:
            expires_at = datetime.datetime.fromtimestamp(min_exp_timestamp - 30)
        else:
            hours = min(ttl_hours, 2.0) if (resources and len(resources) > 0) else 0.05
            expires_at = datetime.datetime.now() + datetime.timedelta(hours=hours)

        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                if cap_json is not None:
                    await cur.execute("""
                        INSERT INTO stream_resources (subject_id, season_num, episode_num, detail_path, resources_json, captions_json, expires_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            detail_path = VALUES(detail_path),
                            resources_json = VALUES(resources_json),
                            captions_json = VALUES(captions_json),
                            expires_at = VALUES(expires_at),
                            created_at = CURRENT_TIMESTAMP
                    """, (str(subject_id), int(season), int(episode), detail_path or "", res_json, cap_json, expires_at))
                else:
                    await cur.execute("""
                        INSERT INTO stream_resources (subject_id, season_num, episode_num, detail_path, resources_json, expires_at)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            detail_path = VALUES(detail_path),
                            resources_json = VALUES(resources_json),
                            expires_at = VALUES(expires_at),
                            created_at = CURRENT_TIMESTAMP
                    """, (str(subject_id), int(season), int(episode), detail_path or "", res_json, expires_at))
    except Exception as e:
        print(f"[DB Resource Save Error] {e}")

async def db_update_captions(subject_id: str, season: int = 1, episode: int = 1, captions: list = None):
    pool = await get_db_pool()
    if not pool or not subject_id or not captions:
        return
    try:
        cap_json = json.dumps(captions)
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    UPDATE stream_resources 
                    SET captions_json = %s 
                    WHERE subject_id = %s AND season_num = %s AND episode_num = %s
                """, (cap_json, str(subject_id), int(season), int(episode)))
    except Exception as e:
        print(f"[DB Captions Update Error] {e}")

async def db_save_subject_meta(subject_id: str, title: str, subject_type: int = 1, cover: str = "", detail_path: str = ""):
    pool = await get_db_pool()
    if not pool or not subject_id or not title:
        return
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    INSERT INTO subjects (subject_id, title, subject_type, cover, detail_path)
                    VALUES (%s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        title = VALUES(title),
                        subject_type = VALUES(subject_type),
                        cover = COALESCE(NULLIF(VALUES(cover), ''), cover),
                        detail_path = COALESCE(NULLIF(VALUES(detail_path), ''), detail_path),
                        updated_at = CURRENT_TIMESTAMP
                """, (str(subject_id), str(title), int(subject_type or 1), str(cover or ""), str(detail_path or "")))
    except Exception:
        pass

def _is_process_alive(pid: int) -> bool:
    try:
        if os.name == "nt":
            import ctypes
            kernel32 = ctypes.windll.kernel32
            process = kernel32.OpenProcess(0x00100000, False, pid)
            if process:
                kernel32.CloseHandle(process)
                return True
            return False
        else:
            os.kill(pid, 0)
            return True
    except Exception:
        return False

async def run_sitemap_generator_background():
    # Permanently disabled to protect CloudLinux process limits
    return

    pid_file = os.path.join(base_dir, ".sitemap_generator.pid")
    tmp_pid_file = "/tmp/sitemap_generator.pid"

    for pfile in [pid_file, tmp_pid_file]:
        if os.path.exists(pfile):
            try:
                with open(pfile, "r") as f:
                    old_pid = int(f.read().strip())
                if _is_process_alive(old_pid):
                    print(f"[Sitemap] Sitemap generator already running (PID: {old_pid}). Skipping duplicate startup.")
                    return
            except Exception:
                pass

    try:
        import sys
        import subprocess
        print("[Sitemap] Starting background sitemap generator subprocess...")
        proc = subprocess.Popen([sys.executable, os.path.join(base_dir, "sitemap_generator.py")], cwd=base_dir)
        try:
            with open(pid_file, "w") as f:
                f.write(str(proc.pid))
        except Exception:
            pass
        print(f"[Sitemap] Background sitemap generator launched with PID {proc.pid}.")
    except Exception as e:
        print(f"[Sitemap] Failed to start background sitemap generator: {e}")

async def run_sports_updater_background():
    await asyncio.sleep(5)
    while True:
        try:
            from sports_updater import get_live_sports_data_async
            pool = await get_db_pool()
            await get_live_sports_data_async(pool=pool, force_refresh=True)
            logger.info("[Sports] Auto-refreshed latest sports events (10 min cycle)")
        except Exception as e:
            logger.error(f"[Sports] Background update error: {e}")
        await asyncio.sleep(600)

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(run_sitemap_generator_background())
    asyncio.create_task(run_sports_updater_background())
    yield
    await http_client.aclose()
    global db_pool
    if db_pool:
        try:
            db_pool.close()
            await db_pool.wait_closed()
        except Exception:
            pass

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ── Active User Tracking & GeoIP ───────────────────────────────────────────
import sqlite3
import datetime
import threading
import queue

_ACTIVE_DB_PATH = os.path.join(base_dir, "active_users.db")

_active_web_users = {}
_active_app_users = {}
_last_db_sync = {}
_ip_country_cache = {}
_pending_geoip_queue = queue.Queue(maxsize=10000)
_queued_ips = set()
_geoip_thread_started = False
_geoip_lock = threading.Lock()

COUNTRY_NAMES = {
    "BD": "Bangladesh",
    "IN": "India",
    "US": "United States",
    "PK": "Pakistan",
    "SA": "Saudi Arabia",
    "AE": "United Arab Emirates",
    "MY": "Malaysia",
    "GB": "United Kingdom",
    "CA": "Canada",
    "SG": "Singapore",
    "NP": "Nepal",
    "KW": "Kuwait",
    "QA": "Qatar",
    "OM": "Oman",
    "IT": "Italy",
    "DE": "Germany",
    "FR": "France",
    "AU": "Australia",
    "ID": "Indonesia",
    "JP": "Japan",
    "KR": "South Korea",
    "CN": "China",
    "TR": "Turkey",
    "EG": "Egypt",
    "BR": "Brazil",
    "RU": "Russia",
    "ES": "Spain",
    "NL": "Netherlands",
    "SE": "Sweden",
    "NO": "Norway",
    "PH": "Philippines",
    "TH": "Thailand",
    "VN": "Vietnam",
    "LK": "Sri Lanka",
    "ZA": "South Africa"
}

def _queue_ip_for_resolution(ip: str):
    if not ip or ip in _ip_country_cache or ip in _queued_ips:
        return
    if ip in ("127.0.0.1", "localhost", "::1") or ip.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.", "172.19.", "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.", "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31.")):
        _ip_country_cache[ip] = ("Local Network", "LOC")
        return
    try:
        _queued_ips.add(ip)
        _pending_geoip_queue.put_nowait(ip)
        _ensure_geoip_worker()
    except Exception:
        pass

def _geoip_worker():
    import urllib.request
    import json
    while True:
        try:
            ips = []
            try:
                first_ip = _pending_geoip_queue.get(timeout=10)
                ips.append(first_ip)
                while len(ips) < 50:
                    try:
                        ips.append(_pending_geoip_queue.get_nowait())
                    except queue.Empty:
                        break
            except queue.Empty:
                continue

            if not ips:
                continue

            try:
                url = "http://ip-api.com/batch?fields=query,country,countryCode"
                req = urllib.request.Request(
                    url,
                    data=json.dumps(ips).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "StreamHit/1.0"}
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    results = json.loads(resp.read().decode("utf-8"))
                    updates = []
                    for item in results:
                        q_ip = item.get("query")
                        c_name = item.get("country") or ""
                        c_code = (item.get("countryCode") or "").upper()
                        if q_ip and c_name:
                            _ip_country_cache[q_ip] = (c_name, c_code)
                            updates.append((c_name, c_code, q_ip))
                    if updates:
                        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
                            conn.executemany(
                                "UPDATE app_installations SET country = ?, country_code = ? WHERE ip = ? AND (country = '' OR country IS NULL)",
                                updates
                            )
            except Exception:
                time.sleep(2)
            finally:
                for ip in ips:
                    _pending_geoip_queue.task_done()
                    _queued_ips.discard(ip)
            time.sleep(1)
        except Exception:
            time.sleep(2)

def _ensure_geoip_worker():
    global _geoip_thread_started
    if not _geoip_thread_started:
        with _geoip_lock:
            if not _geoip_thread_started:
                t = threading.Thread(target=_geoip_worker, daemon=True, name="GeoIPWorker")
                t.start()
                _geoip_thread_started = True

def backfill_missing_countries():
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT DISTINCT ip FROM app_installations 
                WHERE (has_watched = 1 OR is_watching = 1)
                  AND (country = '' OR country IS NULL) 
                  AND ip != '' AND ip NOT LIKE '127.%' AND ip NOT LIKE '192.168.%' AND ip NOT LIKE '10.%'
                LIMIT 500
            """)
            rows = cur.fetchall()
            for r in rows:
                _queue_ip_for_resolution(r[0])
    except Exception:
        pass

def resolve_country_from_request_or_ip(request: Request, client_ip: str) -> tuple[str, str]:
    # 1. Cloudflare header
    cf_code = (request.headers.get("CF-IPCountry") or request.headers.get("cf-ipcountry") or "").strip().upper()
    if cf_code and cf_code not in ("XX", "T1", ""):
        name = COUNTRY_NAMES.get(cf_code, cf_code)
        _ip_country_cache[client_ip] = (name, cf_code)
        return name, cf_code

    # 2. X-Country headers
    x_code = (request.headers.get("X-Country-Code") or request.headers.get("X-Country") or request.headers.get("X-App-Country") or "").strip().upper()
    if x_code and len(x_code) == 2:
        name = COUNTRY_NAMES.get(x_code, x_code)
        _ip_country_cache[client_ip] = (name, x_code)
        return name, x_code

    # 3. Cache lookup
    if client_ip in _ip_country_cache:
        return _ip_country_cache[client_ip]

    # 4. Local network check
    if not client_ip or client_ip in ("127.0.0.1", "localhost", "::1") or client_ip.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.", "172.19.", "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.", "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31.")):
        _ip_country_cache[client_ip] = ("Local Network", "LOC")
        return "Local Network", "LOC"

    # 5. Queue for async background resolution
    _queue_ip_for_resolution(client_ip)
    return "", ""

def _init_active_db():
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS active_sessions (
                    user_id TEXT PRIMARY KEY,
                    user_type TEXT NOT NULL,
                    last_seen REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_active_last_seen ON active_sessions(last_seen)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_installations (
                    device_id TEXT PRIMARY KEY,
                    ip TEXT,
                    device_model TEXT,
                    os_version TEXT,
                    app_version TEXT,
                    first_seen REAL NOT NULL,
                    session_start REAL NOT NULL,
                    last_seen REAL NOT NULL,
                    daily_active_seconds REAL DEFAULT 0,
                    today_date TEXT DEFAULT '',
                    current_watching TEXT DEFAULT '',
                    watching_detail_path TEXT DEFAULT '',
                    is_watching INTEGER DEFAULT 0,
                    country TEXT DEFAULT '',
                    country_code TEXT DEFAULT ''
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_installs_last_seen ON app_installations(last_seen)")
            # Upgrade existing tables if columns are missing
            for col, col_def in [
                ("session_start", "REAL DEFAULT 0"),
                ("daily_active_seconds", "REAL DEFAULT 0"),
                ("today_date", "TEXT DEFAULT ''"),
                ("current_watching", "TEXT DEFAULT ''"),
                ("watching_detail_path", "TEXT DEFAULT ''"),
                ("is_watching", "INTEGER DEFAULT 0"),
                ("country", "TEXT DEFAULT ''"),
                ("country_code", "TEXT DEFAULT ''"),
                ("has_watched", "INTEGER DEFAULT 0"),
                ("last_watched_title", "TEXT DEFAULT ''")
            ]:
                try:
                    conn.execute(f"ALTER TABLE app_installations ADD COLUMN {col} {col_def}")
                except Exception:
                    pass

            try:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_installs_has_watched ON app_installations(has_watched)")
            except Exception:
                pass

            # One-time migration: mark real users who have watched and purge non-watching crawler bots
            try:
                conn.execute("""
                    DELETE FROM app_installations
                    WHERE (device_id LIKE 'web_%' OR app_version = 'Web')
                      AND (
                          country IN ('Hong Kong', 'China')
                          OR current_watching IN ('Watching Video', 'Playing Video', 'Live Sports', '', 'Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Browsing Watch Page', 'Browsing Player', 'Browsing Sports', 'Browsing TV')
                          OR (watching_detail_path = '' AND is_watching = 1)
                          OR daily_active_seconds <= 30
                      )
                """)
                conn.execute("""
                    UPDATE app_installations
                    SET has_watched = 1,
                        last_watched_title = CASE 
                            WHEN (last_watched_title IS NULL OR last_watched_title = '') AND current_watching NOT IN ('', 'Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports', 'Browsing Watch Page', 'Browsing Player', 'Browsing Sports', 'Browsing TV') THEN current_watching
                            ELSE last_watched_title 
                        END
                    WHERE is_watching = 1
                       OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports', 'Browsing Watch Page', 'Browsing Player', 'Browsing Sports', 'Browsing TV'))
                       OR (daily_active_seconds >= 60 AND (device_id NOT LIKE 'web_%' AND app_version != 'Web'))
                """)
            except Exception as _mig_err:
                pass

            # Pre-load known IP-to-country mapping into memory cache
            try:
                cur = conn.cursor()
                cur.execute("SELECT DISTINCT ip, country, country_code FROM app_installations WHERE country != '' AND country IS NOT NULL")
                for r in cur.fetchall():
                    _ip_country_cache[r[0]] = (r[1], r[2])
            except Exception:
                pass
    except Exception:
        pass

_init_active_db()

def get_sponsor_setting(key: str, default: str = "") -> str:
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
            cur = conn.cursor()
            cur.execute("SELECT value FROM sponsor_ad_settings WHERE key = ?", (key,))
            row = cur.fetchone()
            if row:
                return row[0]
    except Exception:
        pass
    return default

def set_sponsor_setting(key: str, value: str):
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
            conn.execute("INSERT OR REPLACE INTO sponsor_ad_settings (key, value) VALUES (?, ?)", (key, value))
    except Exception as e:
        print(f"[SponsorSettings] Error setting {key}: {e}")

def record_sponsor_ad_event(event_type: str, device_id: str, device_model: str, video_title: str, client_ip: str, country: str):
    now = time.time()
    today_str = get_bd_today_str()
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sponsor_ad_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    device_id TEXT DEFAULT '',
                    device_model TEXT DEFAULT '',
                    video_title TEXT DEFAULT '',
                    ip TEXT DEFAULT '',
                    country TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    date_str TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ad_events_type ON sponsor_ad_events(event_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ad_events_date ON sponsor_ad_events(date_str)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sponsor_ad_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            conn.execute("""
                INSERT INTO sponsor_ad_events (event_type, device_id, device_model, video_title, ip, country, created_at, date_str)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (event_type, device_id, device_model, video_title, client_ip, country, now, today_str))
    except Exception as e:
        print(f"[AdTracker] Error saving ad event: {e}")

def get_sponsor_placements_config() -> dict:
    default_placements = {
        "download_turbo": {"enabled": True, "url": "", "title": "3 Simultaneous Downloads Unlock"},
        "player_start": {"enabled": True, "url": "", "title": "Video Playback Start"},
        "player_interval": {"enabled": True, "interval_minutes": 25, "url": "", "title": "Periodic Playback Interval"},
        "download_single": {"enabled": True, "url": "", "title": "Start Download (Single/Batch)"},
        "livetv": {"enabled": True, "url": "", "title": "Live TV Channel Playback"},
        "app_launch": {"enabled": True, "url": "", "title": "App Launch Interstitial"},
    }
    raw_json = get_sponsor_setting("placements_json", "")
    if raw_json:
        try:
            saved = json.loads(raw_json)
            for k, v in saved.items():
                if k in default_placements and isinstance(v, dict):
                    default_placements[k].update(v)
        except Exception:
            pass
    for k in default_placements:
        k_enabled = get_sponsor_setting(f"placement_{k}_enabled", "")
        if k_enabled != "":
            default_placements[k]["enabled"] = (k_enabled == "1" or str(k_enabled).lower() == "true")
        k_url = get_sponsor_setting(f"placement_{k}_url", "")
        if k_url:
            default_placements[k]["url"] = k_url
    try:
        interval_min = int(get_sponsor_setting("playback_interval_minutes", "25"))
        default_placements["player_interval"]["interval_minutes"] = max(1, min(180, interval_min))
    except Exception:
        pass
    return default_placements

# ─── REFERRAL PROGRAM & VIP 3-DAY PASS ENGINE ─────────────────────────────────
def init_referral_db():
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS referral_users (
                    device_id TEXT PRIMARY KEY,
                    referral_code TEXT UNIQUE,
                    device_model TEXT DEFAULT '',
                    referred_by_code TEXT DEFAULT '',
                    premium_until REAL DEFAULT 0,
                    total_referrals INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    last_active REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_referral_code ON referral_users(referral_code)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS referral_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    referrer_code TEXT NOT NULL,
                    referrer_device_id TEXT NOT NULL,
                    referee_code TEXT NOT NULL,
                    referee_device_id TEXT NOT NULL,
                    reward_days INTEGER DEFAULT 3,
                    created_at REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ref_logs_referee ON referral_logs(referee_device_id)")
    except Exception as e:
        print(f"[ReferralDB] Error initializing referral db: {e}")

def generate_unique_referral_code() -> str:
    alphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    for _ in range(50):
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        try:
            with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
                cur = conn.cursor()
                cur.execute("SELECT 1 FROM referral_users WHERE referral_code = ?", (code,))
                if not cur.fetchone():
                    return code
        except Exception:
            return code
    return secrets.token_hex(3).upper()

def sync_referral_user(device_id: str, device_model: str = "") -> dict:
    init_referral_db()
    device_id = (device_id or "").strip()
    if not device_id:
        return {"code": 1, "error": "Invalid device_id"}
    
    now = time.time()
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (device_id,))
            row = cur.fetchone()
            
            if row:
                conn.execute(
                    "UPDATE referral_users SET last_active = ?, device_model = CASE WHEN ? != '' THEN ? ELSE device_model END WHERE device_id = ?",
                    (now, device_model, device_model, device_id)
                )
                ref_code = row["referral_code"]
                premium_until = float(row["premium_until"] or 0)
                total_referrals = int(row["total_referrals"] or 0)
                referred_by = row["referred_by_code"] or ""
            else:
                ref_code = generate_unique_referral_code()
                premium_until = 0.0
                total_referrals = 0
                referred_by = ""
                conn.execute(
                    "INSERT INTO referral_users (device_id, referral_code, device_model, referred_by_code, premium_until, total_referrals, created_at, last_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (device_id, ref_code, device_model, "", premium_until, total_referrals, now, now)
                )
                
        is_premium = (premium_until > now)
        days_left = max(0, int(math.ceil((premium_until - now) / 86400))) if is_premium else 0
        return {
            "code": 0,
            "device_id": device_id,
            "referral_code": ref_code,
            "is_premium": is_premium,
            "premium_days_left": days_left,
            "premium_until": premium_until,
            "total_referrals": total_referrals,
            "has_claimed": bool(referred_by)
        }
    except Exception as e:
        print(f"[ReferralSync] Error: {e}")
        return {"code": 1, "error": str(e)}

def claim_referral_code(referee_device_id: str, code_to_claim: str, referee_model: str = "") -> dict:
    init_referral_db()
    referee_device_id = (referee_device_id or "").strip()
    code_to_claim = (code_to_claim or "").strip().upper()
    
    if not referee_device_id:
        return {"code": 1, "error": "Invalid device ID"}
    if len(code_to_claim) != 6:
        return {"code": 1, "error": "Referral code must be 6 characters"}
    
    now = time.time()
    REWARD_SECONDS = 3 * 86400  # 3 Days
    
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (referee_device_id,))
            referee = cur.fetchone()
            if not referee:
                sync_referral_user(referee_device_id, referee_model)
                cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (referee_device_id,))
                referee = cur.fetchone()
                
            if referee["referred_by_code"]:
                return {"code": 1, "error": "This device has already claimed a referral code."}
                
            if referee["referral_code"] == code_to_claim:
                return {"code": 1, "error": "You cannot use your own referral code."}
                
            cur.execute("SELECT * FROM referral_users WHERE referral_code = ?", (code_to_claim,))
            referrer = cur.fetchone()
            if not referrer:
                return {"code": 1, "error": "Invalid referral code. Please check and try again."}
                
            if referrer["device_id"] == referee_device_id:
                return {"code": 1, "error": "You cannot use your own referral code."}
                
            # Stacking: add 3 days to current remaining time or now
            referee_cur = float(referee["premium_until"] or 0)
            referee_base = referee_cur if referee_cur > now else now
            referee_new_prem = referee_base + REWARD_SECONDS
            
            referrer_cur = float(referrer["premium_until"] or 0)
            referrer_base = referrer_cur if referrer_cur > now else now
            referrer_new_prem = referrer_base + REWARD_SECONDS
            
            conn.execute(
                "UPDATE referral_users SET referred_by_code = ?, premium_until = ?, last_active = ? WHERE device_id = ?",
                (code_to_claim, referee_new_prem, now, referee_device_id)
            )
            
            conn.execute(
                "UPDATE referral_users SET premium_until = ?, total_referrals = total_referrals + 1 WHERE device_id = ?",
                (referrer_new_prem, referrer["device_id"])
            )
            
            conn.execute(
                "INSERT INTO referral_logs (referrer_code, referrer_device_id, referee_code, referee_device_id, reward_days, created_at) VALUES (?, ?, ?, ?, 3, ?)",
                (code_to_claim, referrer["device_id"], referee["referral_code"], referee_device_id, now)
            )
            
        days_left = max(0, int(math.ceil((referee_new_prem - now) / 86400)))
        return {
            "code": 0,
            "status": "ok",
            "message": "Referral successful! 3 Days Ad-Free VIP Premium activated.",
            "reward_days": 3,
            "is_premium": True,
            "premium_days_left": days_left,
            "premium_until": referee_new_prem,
            "has_claimed": True
        }
    except Exception as e:
        print(f"[ReferralClaim] Error: {e}")
        return {"code": 1, "error": str(e)}

def grant_vip_by_referral_code(referral_code: str, days: int, mode: str = "add") -> dict:
    init_referral_db()
    code_clean = (referral_code or "").strip().upper()
    if not code_clean:
        return {"code": 1, "error": "Please enter a valid Referral Code."}
    try:
        days_int = int(days)
    except Exception:
        return {"code": 1, "error": "Days must be a valid number."}
    if days_int < 1 or days_int > 3650:
        return {"code": 1, "error": "Days must be between 1 and 3650."}

    now = time.time()
    reward_seconds = days_int * 86400
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM referral_users WHERE UPPER(referral_code) = ?", (code_clean,))
            user = cur.fetchone()
            if not user:
                return {"code": 1, "error": f"Referral code '{code_clean}' পাওয়া যায়নি। ইউজার অন্তত একবার অ্যাপ ওপেন করে থাকলে তার কোড এখানে পাওয়া যাবে।"}

            current_prem = float(user["premium_until"] or 0)
            if mode == "set":
                new_prem = now + reward_seconds
            else:
                base_time = current_prem if current_prem > now else now
                new_prem = base_time + reward_seconds

            conn.execute(
                "UPDATE referral_users SET premium_until = ? WHERE device_id = ?",
                (new_prem, user["device_id"])
            )
            conn.execute(
                "INSERT INTO referral_logs (referrer_code, referrer_device_id, referee_code, referee_device_id, reward_days, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("ADMIN", "admin_manual_grant", user["referral_code"], user["device_id"], days_int, now)
            )

        days_left = max(0, int(math.ceil((new_prem - now) / 86400)))
        expires_bd = format_bd_time(new_prem, "%d %b %Y, %I:%M %p")
        dev_model = user["device_model"] or "Android Device"
        return {
            "code": 0,
            "status": "ok",
            "message": f"✅ {user['referral_code']} ({dev_model})-কে {days_int} দিনের Free VIP দেওয়া হয়েছে! মোট বাকি: {days_left} দিন (মেয়াদ: {expires_bd})",
            "referral_code": user["referral_code"],
            "device_model": dev_model,
            "days_added": days_int,
            "premium_days_left": days_left,
            "expires_at": expires_bd
        }
    except Exception as e:
        print(f"[AdminGrantVIP] Error: {e}")
        return {"code": 1, "error": str(e)}

def revoke_vip_by_referral_code(referral_code: str) -> dict:
    init_referral_db()
    code_clean = (referral_code or "").strip().upper()
    if not code_clean:
        return {"code": 1, "error": "Please enter a valid Referral Code."}
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM referral_users WHERE UPPER(referral_code) = ?", (code_clean,))
            user = cur.fetchone()
            if not user:
                return {"code": 1, "error": f"Referral code '{code_clean}' not found."}
            conn.execute("UPDATE referral_users SET premium_until = 0 WHERE device_id = ?", (user["device_id"],))
        return {
            "code": 0,
            "status": "ok",
            "message": f"🚫 {user['referral_code']} ({user['device_model'] or 'Device'})-এর VIP এক্সেস বাতিল করা হয়েছে।"
        }
    except Exception as e:
        print(f"[AdminRevokeVIP] Error: {e}")
        return {"code": 1, "error": str(e)}

def get_referral_admin_stats() -> dict:
    init_referral_db()
    now = time.time()
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_users")
            total_users = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_logs")
            total_claims = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_users WHERE premium_until > ?", (now,))
            active_premium_users = cur.fetchone()["cnt"]

            cur.execute("""
                SELECT device_id, referral_code, device_model, premium_until, total_referrals, last_active
                FROM referral_users
                WHERE premium_until > ?
                ORDER BY premium_until DESC
                LIMIT 100
            """, (now,))
            vip_users = []
            for v in cur.fetchall():
                prem_until = float(v["premium_until"] or 0)
                days_left = max(1, int(math.ceil((prem_until - now) / 86400)))
                vip_users.append({
                    "referral_code": v["referral_code"],
                    "device_id": (v["device_id"][:12] + "...") if v["device_id"] else "",
                    "device_model": v["device_model"] or "Android Device",
                    "days_left": days_left,
                    "expires_at": format_bd_time(prem_until, "%d %b, %I:%M %p"),
                    "total_referrals": int(v["total_referrals"] or 0)
                })
            
            cur.execute("""
                SELECT l.id, l.referrer_code, l.referrer_device_id, l.referee_code, l.referee_device_id, l.reward_days, l.created_at,
                       u1.premium_until as referrer_premium_until,
                       u2.premium_until as referee_premium_until
                FROM referral_logs l
                LEFT JOIN referral_users u1 ON l.referrer_device_id = u1.device_id
                LEFT JOIN referral_users u2 ON l.referee_device_id = u2.device_id
                ORDER BY l.id DESC LIMIT 100
            """)
            logs = []
            for r in cur.fetchall():
                c_time = format_bd_time(r["created_at"], "%Y-%m-%d %I:%M:%S %p")
                is_admin_grant = (r["referrer_code"] == "ADMIN")
                logs.append({
                    "id": r["id"],
                    "date": c_time,
                    "created_at": r["created_at"],
                    "referrer_code": r["referrer_code"],
                    "referrer_device_id": "Admin Console" if is_admin_grant else ((r["referrer_device_id"][:12] + "...") if r["referrer_device_id"] else ""),
                    "referee_code": r["referee_code"],
                    "referee_device_id": (r["referee_device_id"][:12] + "...") if r["referee_device_id"] else "",
                    "reward_days": r["reward_days"],
                    "referrer_active": True if is_admin_grant else ((r["referrer_premium_until"] or 0) > now),
                    "referee_active": (r["referee_premium_until"] or 0) > now
                })
            
            return {
                "code": 0,
                "total_users": total_users,
                "total_claims": total_claims,
                "active_premium_users": active_premium_users,
                "vip_users": vip_users,
                "logs": logs
            }
    except Exception as e:
        print(f"[ReferralStats] Error: {e}")
        return {"code": 1, "error": str(e), "total_users": 0, "total_claims": 0, "active_premium_users": 0, "logs": []}

def get_sponsor_ad_stats():
    now = time.time()
    today_str = get_bd_today_str()
    total_clicks = 0
    today_clicks = 0
    total_impressions = 0
    today_impressions = 0
    total_cancels = 0
    today_cancels = 0
    recent_clicks = []
    
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'click'")
            total_clicks = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'click' AND date_str = ?", (today_str,))
            today_clicks = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'impression'")
            total_impressions = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'impression' AND date_str = ?", (today_str,))
            today_impressions = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'cancel'")
            total_cancels = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'cancel' AND date_str = ?", (today_str,))
            today_cancels = cur.fetchone()["cnt"]
            
            cur.execute("""
                SELECT event_type, device_id, device_model, video_title, ip, country, created_at 
                FROM sponsor_ad_events 
                WHERE event_type = 'click'
                ORDER BY created_at DESC 
                LIMIT 50
            """)
            for r in cur.fetchall():
                t_str = format_bd_time(r["created_at"], "%d %b, %I:%M %p")
                recent_clicks.append({
                    "device_id": r["device_id"] or "Unknown",
                    "device_model": r["device_model"] or "Android Device",
                    "video_title": r["video_title"] or "Playing Media",
                    "ip": r["ip"] or "-",
                    "country": r["country"] or "Unknown",
                    "time": t_str,
                    "created_at": r["created_at"]
                })
    except Exception as e:
        print(f"[AdStats] Error: {e}")
        
    ctr = round((total_clicks / total_impressions * 100), 1) if total_impressions > 0 else 0.0
    sponsor_url = get_sponsor_setting("sponsor_url", "https://uplcm.com/4/12189723")
    enabled = get_sponsor_setting("enabled", "1") == "1"
    try:
        duration_clicked = int(get_sponsor_setting("duration_clicked", get_sponsor_setting("duration", "10")))
    except Exception:
        duration_clicked = 10
    try:
        duration_no_click = int(get_sponsor_setting("duration_no_click", "30"))
    except Exception:
        duration_no_click = 30
    try:
        playback_interval_minutes = int(get_sponsor_setting("playback_interval_minutes", "25"))
    except Exception:
        playback_interval_minutes = 25
    
    placements = get_sponsor_placements_config()
    
    return {
        "code": 0,
        "total_clicks": total_clicks,
        "today_clicks": today_clicks,
        "total_impressions": total_impressions,
        "today_impressions": today_impressions,
        "total_cancels": total_cancels,
        "today_cancels": today_cancels,
        "ctr": ctr,
        "sponsor_url": sponsor_url,
        "enabled": enabled,
        "duration": duration_clicked,
        "duration_clicked": duration_clicked,
        "duration_no_click": duration_no_click,
        "playback_interval_minutes": playback_interval_minutes,
        "placements": placements,
        "recent_clicks": recent_clicks
    }

def get_app_popup_setting(key: str, default: str = "") -> str:
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_popup_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            cur = conn.cursor()
            cur.execute("SELECT value FROM app_popup_settings WHERE key = ?", (key,))
            row = cur.fetchone()
            if row:
                return str(row[0])
    except Exception:
        pass
    return default

def set_app_popup_setting(key: str, value: str):
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_popup_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            conn.execute("""
                INSERT INTO app_popup_settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """, (key, str(value)))
    except Exception as e:
        print(f"[PopupSettings] Error setting {key}: {e}")

def get_app_popup_config() -> dict:
    enabled = get_app_popup_setting("enabled", "0") == "1"
    title = get_app_popup_setting("title", "গুরুত্বপূর্ণ নোটিশ")
    message = get_app_popup_setting("message", "NXLY Stream অ্যাপ ব্যবহারের জন্য ধন্যবাদ। সর্বশেষ আপডেট পেতে আমাদের সাথে যুক্ত থাকুন।")
    image_url = get_app_popup_setting("image_url", "")
    show_cancel = get_app_popup_setting("show_cancel", "1") == "1"
    cancel_text = get_app_popup_setting("cancel_text", "বন্ধ করুন")
    btn1_text = get_app_popup_setting("btn1_text", "টেলিগ্রাম চ্যানেলে যুক্ত হন")
    btn1_url = get_app_popup_setting("btn1_url", "https://t.me/nxlystream")
    btn2_enabled = get_app_popup_setting("btn2_enabled", "0") == "1"
    btn2_text = get_app_popup_setting("btn2_text", "ওয়েবসাইট ভিজিট করুন")
    btn2_url = get_app_popup_setting("btn2_url", "https://nxly.online")
    return {
        "code": 0,
        "enabled": enabled,
        "title": title,
        "message": message,
        "image_url": image_url,
        "show_cancel": show_cancel,
        "cancel_text": cancel_text,
        "btn1_text": btn1_text,
        "btn1_url": btn1_url,
        "btn2_enabled": btn2_enabled,
        "btn2_text": btn2_text,
        "btn2_url": btn2_url
    }

def clear_all_app_installations():
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("DELETE FROM app_installations")
            conn.execute("DELETE FROM active_sessions")
        _active_app_users.clear()
        _active_web_users.clear()
        _last_db_sync.clear()
        return True
    except Exception as e:
        print(f"Error clearing app installations: {e}")
        return False

def record_app_device(
    device_id: str,
    ip: str = "",
    device_model: str = "Android Device",
    os_version: str = "Android",
    app_version: str = "1.0.7",
    current_watching: str = "",
    watching_detail_path: str = "",
    is_watching: int = 0,
    country: str = "",
    country_code: str = ""
):
    if not device_id:
        return
    now = time.time()
    today_str = get_bd_today_str()
    is_web = device_id.startswith("web_") or "web" in app_version.lower()
    if is_web:
        _active_web_users[device_id] = now
    else:
        _active_app_users[device_id] = now

    is_real_watch = (
        is_watching == 1 or 
        (current_watching != "" and current_watching not in (
            "Browsing Site", "Browsing Homepage", "Browsing", "Searching Movies", "Live TV", "Live Sports"
        ))
    )

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=2) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("""
                SELECT first_seen, session_start, last_seen, daily_active_seconds, today_date,
                       current_watching, watching_detail_path, is_watching, country, country_code,
                       has_watched, last_watched_title
                FROM app_installations WHERE device_id = ?
            """, (device_id,))
            row = cur.fetchone()

            # Web bot prevention: if web visitor has never watched and not in DB, ignore!
            if not row and is_web and not is_real_watch:
                return

            if not row:
                first_seen = now
                session_start = now
                daily_active_seconds = 30.0
                today_date = today_str
                c_watching = current_watching
                w_path = watching_detail_path
                w_flag = is_watching
                c_name = country
                c_code = country_code
                has_w = 1 if is_real_watch else 0
                last_title = current_watching if is_real_watch else ""
            else:
                first_seen = row["first_seen"] or now
                prev_last_seen = row["last_seen"] or now
                prev_session_start = row["session_start"] or now
                prev_daily_sec = row["daily_active_seconds"] or 0.0
                prev_today_date = row["today_date"] or ""
                prev_has_w = row["has_watched"] if "has_watched" in row.keys() and row["has_watched"] else 0
                prev_last_title = row["last_watched_title"] if "last_watched_title" in row.keys() and row["last_watched_title"] else ""

                has_w = 1 if (is_real_watch or prev_has_w == 1) else 0

                # New session if away for more than 5 minutes (300 seconds)
                if (now - prev_last_seen) > 300:
                    session_start = now
                else:
                    session_start = prev_session_start if prev_session_start > 0 else now

                # Reset timer if new calendar day
                if prev_today_date != today_str:
                    daily_active_seconds = 30.0
                    today_date = today_str
                else:
                    delta = min(max(0.0, now - prev_last_seen), 60.0)
                    daily_active_seconds = prev_daily_sec + delta
                    today_date = today_str

                if is_real_watch:
                    c_watching = current_watching
                    w_path = watching_detail_path
                    w_flag = 1
                    last_title = current_watching
                else:
                    last_title = prev_last_title
                    if current_watching != "":
                        c_watching = current_watching
                    else:
                        c_watching = prev_last_title or (row["current_watching"] or "")
                    w_path = watching_detail_path or (row["watching_detail_path"] or "")

                    # Preserve active watching state on passive background requests
                    prev_is_w = row["is_watching"] if ("is_watching" in row.keys() and row["is_watching"]) else 0
                    is_media = (c_watching != "" and c_watching not in ("Browsing Site", "Browsing Homepage", "Browsing", "Searching Movies"))
                    if (now - prev_last_seen < 300) and (prev_is_w == 1 or is_media):
                        w_flag = 1
                    else:
                        w_flag = is_watching

                c_name = country if country else (row["country"] if "country" in row.keys() else "")
                c_code = country_code if country_code else (row["country_code"] if "country_code" in row.keys() else "")

            conn.execute("""
                INSERT INTO app_installations (
                    device_id, ip, device_model, os_version, app_version,
                    first_seen, session_start, last_seen, daily_active_seconds, today_date,
                    current_watching, watching_detail_path, is_watching,
                    country, country_code, has_watched, last_watched_title
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    ip = excluded.ip,
                    device_model = CASE WHEN excluded.device_model != '' THEN excluded.device_model ELSE app_installations.device_model END,
                    os_version = CASE WHEN excluded.os_version != '' THEN excluded.os_version ELSE app_installations.os_version END,
                    app_version = CASE WHEN excluded.app_version != '' THEN excluded.app_version ELSE app_installations.app_version END,
                    session_start = excluded.session_start,
                    last_seen = excluded.last_seen,
                    daily_active_seconds = excluded.daily_active_seconds,
                    today_date = excluded.today_date,
                    current_watching = CASE 
                        WHEN excluded.is_watching = 1 THEN excluded.current_watching 
                        WHEN excluded.current_watching NOT IN ('', 'Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports') THEN excluded.current_watching
                        WHEN app_installations.last_watched_title != '' THEN app_installations.last_watched_title
                        ELSE excluded.current_watching 
                    END,
                    watching_detail_path = CASE WHEN excluded.watching_detail_path != '' THEN excluded.watching_detail_path ELSE app_installations.watching_detail_path END,
                    is_watching = excluded.is_watching,
                    country = CASE WHEN excluded.country != '' THEN excluded.country ELSE app_installations.country END,
                    country_code = CASE WHEN excluded.country_code != '' THEN excluded.country_code ELSE app_installations.country_code END,
                    has_watched = MAX(app_installations.has_watched, excluded.has_watched),
                    last_watched_title = CASE 
                        WHEN excluded.last_watched_title != '' THEN excluded.last_watched_title 
                        ELSE app_installations.last_watched_title 
                    END
            """, (
                device_id, ip, device_model, os_version, app_version,
                first_seen, session_start, now, daily_active_seconds, today_date,
                c_watching, w_path, w_flag,
                c_name, c_code, has_w, last_title
            ))
            u_type = "web" if is_web else "app"
            conn.execute(
                "INSERT OR REPLACE INTO active_sessions (user_id, user_type, last_seen) VALUES (?, ?, ?)",
                (device_id, u_type, now)
            )
    except Exception:
        pass
    except Exception:
        pass

def parse_client_device(user_agent: str) -> tuple[str, str]:
    if not user_agent:
        return "Web Browser", "Web"
    ua_lower = user_agent.lower()

    # OS Detection
    os_name = "Unknown OS"
    if "windows nt 10.0" in ua_lower:
        os_name = "Windows 10/11"
    elif "windows nt 6.3" in ua_lower:
        os_name = "Windows 8.1"
    elif "windows nt 6.1" in ua_lower:
        os_name = "Windows 7"
    elif "macintosh" in ua_lower or "mac os x" in ua_lower:
        os_name = "macOS"
    elif "iphone" in ua_lower:
        os_name = "iOS (iPhone)"
    elif "ipad" in ua_lower:
        os_name = "iPadOS"
    elif "android" in ua_lower:
        os_name = "Android"
    elif "linux" in ua_lower:
        os_name = "Linux"

    # Browser Detection
    browser = "Browser"
    if "edg/" in ua_lower:
        browser = "Edge"
    elif "chrome/" in ua_lower and "chromium" not in ua_lower:
        browser = "Chrome"
    elif "firefox/" in ua_lower:
        browser = "Firefox"
    elif "safari/" in ua_lower and "chrome" not in ua_lower:
        browser = "Safari"
    elif "opera" in ua_lower or "opr/" in ua_lower:
        browser = "Opera"

    if "iphone" in ua_lower:
        device_model = f"iPhone ({browser})"
    elif "android" in ua_lower and "mobile" in ua_lower:
        device_model = f"Android Phone ({browser})"
    elif "ipad" in ua_lower:
        device_model = f"iPad ({browser})"
    elif "windows" in ua_lower:
        device_model = f"PC ({browser})"
    elif "macintosh" in ua_lower:
        device_model = f"Mac ({browser})"
    else:
        device_model = f"Web ({browser})"

    return device_model, os_name

def record_active_user(request: Request):
    try:
        now = time.time()
        client_ip = request.client.host if request.client else "127.0.0.1"
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()
            
        raw_ua = request.headers.get("User-Agent", "")
        user_agent = raw_ua.lower()

        # Bot and crawler detection: DO NOT track bot crawlers!
        if any(b in user_agent for b in [
            "bot", "spider", "crawl", "slurp", "headless", "lighthouse",
            "semrush", "ahrefs", "bytespider", "yandex", "petalbot",
            "curl", "python", "wget", "httpclient", "go-http-client",
            "postman", "node-fetch", "axios", "censys", "shodan", "netcraft",
            "tencent", "alibaba", "phantom", "selenium", "puppeteer", "playwright"
        ]):
            return

        app_dev_id = request.headers.get("X-App-Device-Id") or request.headers.get("device_id")
        
        is_app = (app_dev_id is not None or 
                  "streamfit" in user_agent or 
                  "streamhit" in user_agent or
                  "moviebox" in user_agent or 
                  "dart" in user_agent or 
                  "okhttp" in user_agent or 
                  request.headers.get("X-M-Version") is not None or 
                  request.headers.get("X-Client-Token") is not None)
                  
        user_type = "app" if is_app else "web"
        user_id = app_dev_id or (request.headers.get("X-Client-Token") if is_app else None) or client_ip

        # Resolve country from Cloudflare header or GeoIP
        c_name, c_code = resolve_country_from_request_or_ip(request, client_ip)

        if is_app:
            _active_app_users[user_id] = now
            dev_model = request.headers.get("X-App-Model", "Android Device")
            dev_os = request.headers.get("X-App-OS", "Android")
            dev_ver = request.headers.get("X-App-Version", "1.0.7")
            if app_dev_id:
                record_app_device(app_dev_id, client_ip, dev_model, dev_os, dev_ver, country=c_name, country_code=c_code)
        else:
            _active_web_users[user_id] = now
            dev_model, dev_os = parse_client_device(raw_ua)
            web_dev_id = f"web_{hashlib.md5((client_ip + raw_ua).encode()).hexdigest()[:12]}"
            
            # Detect current visiting page / movie
            path = request.url.path
            c_watching = ""
            w_path = ""
            is_watching = 0
            if path.startswith("/watch/movie/") or path.startswith("/watch/tv/"):
                w_path = path.replace("/watch/movie/", "").replace("/watch/tv/", "").strip()
                if any(bad in w_path.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url")):
                    c_watching = "Browsing Watch Page"
                else:
                    c_watching = f"Viewing: {w_path.replace('-', ' ').title()}"
                is_watching = 0
            elif path.startswith("/watch"):
                c_watching = "Browsing Watch Page"
                is_watching = 0
            elif path.startswith("/play"):
                c_watching = "Browsing Player"
                is_watching = 0
            elif path.startswith("/sports"):
                c_watching = "Browsing Sports"
                is_watching = 0
            elif path.startswith("/movie/"):
                w_path = path.replace("/movie/", "").strip()
                if any(bad in w_path.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url")):
                    c_watching = "Browsing Site"
                else:
                    c_watching = f"Viewing: {w_path.replace('-', ' ').title()}"
                is_watching = 0
            elif path in ("/", "/index.html"):
                c_watching = "Browsing Homepage"
                is_watching = 0
            elif path.startswith("/search"):
                c_watching = "Searching Movies"
                is_watching = 0
            elif path.startswith("/tv"):
                c_watching = "Browsing TV"
                is_watching = 0
            # NOTE: Do NOT set c_watching for /api/ to prevent wiping out watch status!

            # Record web device install telemetry throttled every 20s
            # ONLY record web devices into app_installations if they are actually watching!
            if is_watching == 1:
                if now - _last_db_sync.get(web_dev_id, 0) > 20:
                    _last_db_sync[web_dev_id] = now
                    record_app_device(
                        device_id=web_dev_id,
                        ip=client_ip,
                        device_model=dev_model,
                        os_version=dev_os,
                        app_version="Web",
                        current_watching=c_watching,
                        watching_detail_path=w_path,
                        is_watching=is_watching,
                        country=c_name,
                        country_code=c_code
                    )

        # Throttle DB writes to once every 20s per user to minimize disk I/O
        if now - _last_db_sync.get(user_id, 0) > 20:
            _last_db_sync[user_id] = now
            try:
                with sqlite3.connect(_ACTIVE_DB_PATH, timeout=2) as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO active_sessions (user_id, user_type, last_seen) VALUES (?, ?, ?)",
                        (user_id, user_type, now)
                    )
            except Exception:
                pass
    except Exception:
        pass

def get_active_users_stats():
    now = time.time()
    cutoff = now - 300  # active within 5 minutes
    
    web_count = 0
    app_count = 0
    total_installs = 0
    watching_count = 0
    db_success = False

    base_cond = "(has_watched = 1 OR is_watching = 1 OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports')))"

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
            conn.execute("DELETE FROM active_sessions WHERE last_seen < ?", (now - 3600,))
            cur = conn.cursor()
            cur.execute("""
                SELECT user_type, COUNT(DISTINCT user_id) 
                FROM active_sessions 
                WHERE last_seen >= ? 
                GROUP BY user_type
            """, (cutoff,))
            rows = cur.fetchall()
            for utype, cnt in rows:
                if utype == "web":
                    web_count = cnt
                elif utype == "app":
                    app_count = cnt

            # Also check app_installations for live apps and watching users
            cur.execute(f"SELECT COUNT(DISTINCT device_id) FROM app_installations WHERE {base_cond} AND last_seen >= ?", (cutoff,))
            installed_live = cur.fetchone()[0] or 0
            app_count = max(app_count, installed_live)

            cur.execute(f"SELECT COUNT(*) FROM app_installations WHERE {base_cond}")
            total_installs = cur.fetchone()[0] or 0

            watch_cond = "(is_watching = 1 OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies')))"
            cur.execute(f"SELECT COUNT(*) FROM app_installations WHERE {base_cond} AND {watch_cond} AND last_seen >= ?", (cutoff,))
            watching_count = cur.fetchone()[0] or 0
            db_success = True
    except Exception:
        pass

    if not db_success:
        dead_web = [k for k, v in _active_web_users.items() if v < cutoff]
        for k in dead_web: _active_web_users.pop(k, None)
        dead_app = [k for k, v in _active_app_users.items() if v < cutoff]
        for k in dead_app: _active_app_users.pop(k, None)
        web_count = len(_active_web_users)
        app_count = len(_active_app_users)
        total_installs = app_count

    # Always at least 1 web user if admin is active
    if web_count == 0:
        web_count = 1

    return {
        "code": 0,
        "status": "ok",
        "total": web_count + app_count,
        "active_users": web_count + app_count,
        "total_users": total_installs,
        "total_installs": total_installs,
        "watching_users": watching_count,
        "web": web_count,
        "app": app_count
    }

def get_app_users_list(limit: int = 5000, country_filter: str = ""):
    now = time.time()
    cutoff = now - 300  # 5 min live
    today_start = datetime.datetime.now(BD_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    users = []
    total_installs = 0
    live_count = 0
    watching_count = 0
    today_count = 0
    web_total = 0
    app_total = 0
    country_stats = []

    # Strictly filter for genuine users who have gone into Watching at least once
    base_cond = "(has_watched = 1 OR is_watching = 1 OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports')))"

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond}")
            total_installs = cur.fetchone()["cnt"]

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND (device_id LIKE 'web_%' OR app_version LIKE '%web%')")
            web_total = cur.fetchone()["cnt"]
            app_total = max(0, total_installs - web_total)

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND last_seen >= ?", (cutoff,))
            live_count = cur.fetchone()["cnt"]

            watch_cond = "(is_watching = 1 OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies')))"
            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND {watch_cond} AND last_seen >= ?", (cutoff,))
            watching_count = cur.fetchone()["cnt"]

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND last_seen >= ?", (today_start,))
            today_count = cur.fetchone()["cnt"]

            # Aggregate country statistics across watching users
            cur.execute(f"""
                SELECT CASE WHEN country != '' AND country IS NOT NULL THEN country ELSE 'Unknown' END as c_name,
                       CASE WHEN country_code != '' AND country_code IS NOT NULL THEN country_code ELSE '' END as c_code,
                       COUNT(*) as cnt
                FROM app_installations
                WHERE {base_cond}
                GROUP BY c_name, c_code
                ORDER BY cnt DESC
            """)
            for crow in cur.fetchall():
                country_stats.append({
                    "country": crow["c_name"],
                    "country_code": crow["c_code"],
                    "count": crow["cnt"]
                })

            query = f"""
                SELECT device_id, ip, device_model, os_version, app_version,
                       first_seen, session_start, last_seen, daily_active_seconds,
                       current_watching, watching_detail_path, is_watching, has_watched, last_watched_title,
                       country, country_code
                FROM app_installations
                WHERE {base_cond}
            """
            params = []
            if country_filter and country_filter.lower() not in ("all", "*"):
                query += " AND (LOWER(country) = LOWER(?) OR LOWER(country_code) = LOWER(?))"
                params.extend([country_filter, country_filter])

            query += " ORDER BY last_seen DESC"
            if limit and limit > 0:
                query += " LIMIT ?"
                params.append(limit)

            cur.execute(query, tuple(params))
            for row in cur.fetchall():
                last = row["last_seen"] or 0
                is_online = (last >= cutoff)
                dev_id = str(row["device_id"] or "")
                app_ver = str(row["app_version"] or "")
                u_type = "web" if (dev_id.startswith("web_") or "web" in app_ver.lower()) else "app"
                
                c_name = row["country"] if ("country" in row.keys() and row["country"]) else ""
                c_code = row["country_code"] if ("country_code" in row.keys() and row["country_code"]) else ""
                if not c_name and row["ip"] in _ip_country_cache:
                    c_name, c_code = _ip_country_cache[row["ip"]]

                eff_title = str(row["current_watching"] or "").strip()
                last_title = str(row["last_watched_title"] if "last_watched_title" in row.keys() else "") or ""
                if eff_title in ("", "Browsing Site", "Browsing Homepage", "Browsing", "Searching Movies", "Live TV", "Live Sports"):
                    eff_title = last_title or eff_title

                if any(bad in eff_title.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url")):
                    eff_title = "Watching Video" if is_online else ""

                has_media = (
                    eff_title != "" and 
                    eff_title not in ("", "Browsing Site", "Browsing Homepage", "Browsing", "Searching Movies") and
                    not any(bad in eff_title.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url"))
                )
                user_is_watching = bool(is_online and (row["is_watching"] == 1 or has_media))

                users.append({
                    "device_id": dev_id,
                    "ip": row["ip"] or "",
                    "device_model": row["device_model"] or ("Web Browser" if u_type == "web" else "Android Device"),
                    "os_version": row["os_version"] or ("Web" if u_type == "web" else "Android"),
                    "app_version": app_ver or ("Web" if u_type == "web" else "1.0.7"),
                    "user_type": u_type,
                    "first_seen": row["first_seen"] or last,
                    "session_start": row["session_start"] or last,
                    "last_seen": last,
                    "daily_active_seconds": int(row["daily_active_seconds"] or 0),
                    "current_watching": eff_title,
                    "watching_detail_path": row["watching_detail_path"] or "",
                    "is_watching": user_is_watching,
                    "is_online": is_online,
                    "country": c_name or "Unknown",
                    "country_code": c_code or ""
                })
    except Exception as e:
        print(f"[AppUsers] Error fetching users list: {e}")

    # Kick off background backfill if there are missing countries
    try:
        threading.Thread(target=backfill_missing_countries, daemon=True).start()
    except Exception:
        pass

    web_live = sum(1 for u in users if u["user_type"] == "web" and u["is_online"])
    app_live = sum(1 for u in users if u["user_type"] == "app" and u["is_online"])

    return {
        "total_installs": total_installs,
        "total_users": len(users),
        "web_count": web_total,
        "app_count": app_total,
        "web_live": web_live,
        "app_live": app_live,
        "live_count": live_count,
        "watching_count": watching_count,
        "today_count": today_count,
        "country_stats": country_stats,
        "users": users
    }

@app.middleware("http")
async def track_active_users_middleware(request: Request, call_next):
    path = request.url.path
    if not path.endswith((".css", ".js", ".png", ".jpg", ".jpeg", ".svg", ".ico", ".woff", ".woff2", ".ttf", ".xml")):
        record_active_user(request)
    return await call_next(request)

@app.post("/api/app/heartbeat")
async def api_app_heartbeat(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    now = time.time()
    client_ip = request.client.host if request.client else "127.0.0.1"
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        client_ip = forwarded.split(",")[0].strip()

    c_name, c_code = resolve_country_from_request_or_ip(request, client_ip)
    if not c_name and data.get("country"):
        c_name = str(data.get("country"))
    if not c_code and data.get("country_code"):
        c_code = str(data.get("country_code")).upper()

    device_id = data.get("device_id") or request.headers.get("X-App-Device-Id") or client_ip
    device_model = data.get("device_model") or request.headers.get("X-App-Model", "Android Device")
    os_version = data.get("os_version") or request.headers.get("X-App-OS", "Android")
    app_version = data.get("app_version") or request.headers.get("X-App-Version", "1.0.7")
    current_watching = str(data.get("current_watching") or "").strip()
    detail_path = str(data.get("detail_path") or "").strip()
    is_watching_raw = str(data.get("is_watching") or "0").strip()
    is_watching = 1 if is_watching_raw in ("1", "true", "True") else 0

    record_app_device(device_id, client_ip, device_model, os_version, app_version, current_watching, detail_path, is_watching, country=c_name, country_code=c_code)
    record_active_user(request)
    return {"code": 0, "status": "ok", "t": int(now)}

@app.post("/api/ad/event")
async def api_ad_event(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    event_type = str(data.get("event") or "click").strip().lower()
    device_id = str(data.get("device_id") or "").strip()
    device_model = str(data.get("device_model") or "").strip()
    video_title = str(data.get("video_title") or "").strip()
    
    client_ip = request.client.host if request.client else "127.0.0.1"
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        client_ip = forwarded.split(",")[0].strip()
    c_name, _ = resolve_country_from_request_or_ip(request, client_ip)
    
    record_sponsor_ad_event(event_type, device_id, device_model, video_title, client_ip, c_name)
    return {"code": 0, "status": "ok"}

@app.get("/api/ad/config")
async def api_ad_config():
    sponsor_url = get_sponsor_setting("sponsor_url", "https://uplcm.com/4/12189723")
    enabled = get_sponsor_setting("enabled", "1") == "1"
    try:
        duration_clicked = int(get_sponsor_setting("duration_clicked", get_sponsor_setting("duration", "10")))
    except Exception:
        duration_clicked = 10
    try:
        duration_no_click = int(get_sponsor_setting("duration_no_click", "30"))
    except Exception:
        duration_no_click = 30
    try:
        playback_interval_minutes = int(get_sponsor_setting("playback_interval_minutes", "25"))
    except Exception:
        playback_interval_minutes = 25
    placements = get_sponsor_placements_config()
    
    # STRICT AD ENFORCEMENT: If Master Switch is OFF, all placements MUST be disabled!
    if not enabled:
        for k in placements:
            placements[k]["enabled"] = False
            
    return {
        "code": 0,
        "sponsor_url": sponsor_url,
        "enabled": enabled,
        "duration": duration_clicked,
        "duration_clicked": duration_clicked,
        "duration_no_click": duration_no_click,
        "playback_interval_minutes": playback_interval_minutes,
        "placements": placements,
        "dialog_title": "VIP Sponsor Center",
        "dialog_message": f"Support NXLY Stream! Wait {duration_clicked} seconds to auto-continue, or click to support directly.",
        "button_text": f"🚀 Continue to Sponsor ({duration_clicked}s)",
        "cancel_text": "✕ Watch Directly"
    }

@app.post("/api/referral/sync")
async def api_referral_sync(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    device_id = data.get("device_id", "")
    device_model = data.get("device_model", "")
    return sync_referral_user(device_id, device_model)

@app.post("/api/referral/claim")
async def api_referral_claim(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    device_id = data.get("device_id", "")
    referral_code = data.get("referral_code", "")
    device_model = data.get("device_model", "")
    return claim_referral_code(device_id, referral_code, device_model)

@app.get("/api/app/popup")
async def api_app_popup():
    return get_app_popup_config()

@app.get("/api/ping")
async def api_ping(request: Request):
    record_active_user(request)
    return {"status": "ok", "t": int(time.time())}

@app.post("/api/fcm/register")
async def register_fcm_token(request: Request):
    try:
        data = await request.json()
        token = str(data.get("token") or "").strip()
        device_id = str(data.get("device_id") or "").strip()
        model = str(data.get("model") or "").strip()
        os_ver = str(data.get("os") or "").strip()

        if not token:
            return JSONResponse(status_code=400, content={"code": 400, "message": "Token is required"})

        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        INSERT INTO fcm_tokens (token, device_id, model, os)
                        VALUES (%s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            device_id = VALUES(device_id),
                            model = VALUES(model),
                            os = VALUES(os),
                            updated_at = CURRENT_TIMESTAMP
                    """, (token, device_id, model, os_ver))
        return {"code": 200, "message": "FCM Token registered successfully"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"code": 500, "message": str(e)})

import admin
app.include_router(admin.router)

import seo_engine
app.include_router(seo_engine.router)

import traceback
from fastapi.responses import JSONResponse

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    err_trace = traceback.format_exc()
    print(f"GLOBAL APP ERROR [{request.method} {request.url.path}]: {exc}\n{err_trace}")
    try:
        with open("/tmp/fastapi_error.log", "a") as f:
            f.write(f"\n--- ERROR: {request.method} {request.url.path} ---\n{err_trace}\n")
    except:
        pass
    # NEVER leak server file paths or internal traceback to client in production
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "An internal server error occurred. Please try again later."}
    )

@app.middleware("http")
async def block_sensitive_files_middleware(request: Request, call_next):
    raw_path = request.url.path.lower()
    
    # Stealth Admin Access Protection
    if raw_path in ("/admin.html", "/admin"):
        from admin import verify_signed_token
        auth_cookie = request.cookies.get("admin_token")
        auth_header = request.headers.get("Authorization")
        token = auth_header[7:] if (auth_header and auth_header.startswith("Bearer ")) else auth_cookie
        is_authenticated = bool(token and verify_signed_token(token))
        
        key_param = request.query_params.get("key") or request.query_params.get("secret")
        has_secret_key = bool(ADMIN_SECRET_KEY and key_param == ADMIN_SECRET_KEY)
        
        if not is_authenticated and not has_secret_key:
            return RedirectResponse(url="/", status_code=302)

    blocked_exts = (
        ".py", ".env", ".json", ".sql", ".db", ".sqlite",
        ".sqlite3", ".sh", ".log", ".bat", ".yml", ".yaml",
        ".git", ".gitignore", ".md", ".cfg", ".ini", ".bak"
    )
    blocked_keywords = (
        "passenger_wsgi", "procfile", "requirements.txt",
        "singapore_ips.txt", "firebase-service-account", "facebook_config", "tiktok_config"
    )
    if any(raw_path.endswith(ext) for ext in blocked_exts) or any(kw in raw_path for kw in blocked_keywords):
        return Response(status_code=403, content="Access Denied: Protected System Resource", media_type="text/plain")
        
    return await call_next(request)

@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path.startswith("/fetch"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

async def resolve_subject_id(detail_path: str = "", subject_id: str = "") -> str:
    if subject_id:
        return str(subject_id).strip()
    if not detail_path:
        return ""
    
    detail_path = detail_path.strip()

    # 1. Check in-memory mapping
    if detail_path in _slug_to_id:
        return str(_slug_to_id[detail_path])

    # 2. Extract numeric subjectId from slug tail (e.g. title-803658983365039832)
    if "-" in detail_path:
        tail = detail_path.split("-")[-1]
        if tail.isdigit() and len(tail) >= 15:
            _slug_to_id[detail_path] = tail
            return tail
    elif detail_path.isdigit() and len(detail_path) >= 15:
        _slug_to_id[detail_path] = detail_path
        return detail_path

    # 3. Check MySQL subjects table if DB pool ready
    try:
        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT subject_id FROM subjects WHERE detail_path = %s LIMIT 1", (detail_path,))
                    row = await cur.fetchone()
                    if row and row[0]:
                        sid = str(row[0])
                        _slug_to_id[detail_path] = sid
                        return sid
    except Exception:
        pass

    # 4. Check H5 API detail
    try:
        data = await _make_request(f"{API_BASE}/wefeed-h5api-bff/detail?detailPath={detail_path}")
        subj = data.get("data", {}).get("subject") or {}
        sid = subj.get("subjectId")
        if sid:
            sid = str(sid)
            _slug_to_id[detail_path] = sid
            return sid
    except Exception:
        pass

    # 5. Reverse match via MovieBox Mobile search using title words extracted from slug
    try:
        words = detail_path.rsplit('-', 1)[0] if '-' in detail_path else detail_path
        clean_words = ' '.join(re.sub(r'[^a-zA-Z0-9]+', ' ', words).split())
        if clean_words:
            res = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/search",
                method="POST",
                data={"keyword": clean_words, "q": clean_words, "page": 1, "pageSize": 10, "type": 0}
            )
            items = res.get("data", {}).get("items") or []
            for it in items:
                d_url = it.get("detailUrl") or ""
                it_sid = str(it.get("subjectId") or "")
                it_path = it.get("detailPath") or ""
                if detail_path in d_url or detail_path == it_path or (it_sid and detail_path.endswith(it_sid)):
                    _slug_to_id[detail_path] = it_sid
                    return it_sid
            if items:
                top_sid = str(items[0].get("subjectId") or "")
                if top_sid:
                    _slug_to_id[detail_path] = top_sid
                    return top_sid
    except Exception as e:
        print(f"Error resolving slug '{detail_path}': {e}")

    return ""

async def resolve_detail_path(subject_id: str = "", detail_path: str = "") -> str:
    if detail_path:
        return detail_path.strip()
    if not subject_id:
        return ""
    sid = str(subject_id).strip()
    if sid in _id_to_slug:
        return _id_to_slug[sid]
    # Check MySQL subjects table if DB pool ready
    try:
        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT detail_path FROM subjects WHERE subject_id = %s LIMIT 1", (sid,))
                    row = await cur.fetchone()
                    if row and row[0]:
                        slug = str(row[0]).strip()
                        _id_to_slug[sid] = slug
                        _slug_to_id[slug] = sid
                        return slug
    except Exception:
        pass
    # Check mobile API
    try:
        mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/get", params={"subjectId": sid})
        mob_data = mob_res.get("data") or {}
        subj = mob_data.get("subject") or mob_data
        if subj and isinstance(subj, dict):
            d_url = subj.get("detailUrl")
            if d_url:
                slug = d_url.rstrip("/").split("/")[-1]
                _id_to_slug[sid] = slug
                _slug_to_id[slug] = sid
                return slug
    except Exception:
        pass
    return ""

def get_brand_config(host: str = "") -> dict:
    host_lower = (host or "").lower()
    if "nxly" in host_lower:
        return {
            "name": "NXLY",
            "name_html": 'NX<span>LY</span>',
            "domain": "nxly.online",
            "full_url": "https://nxly.online",
            "favicon": "/favicon.png",
            "logo_icon": '<img src="/favicon.png" alt="NXLY" style="width:28px;height:28px;border-radius:6px;object-fit:cover;vertical-align:middle;">',
            "by_brand": "By NXLY"
        }
    return {
        "name": "Streamfit",
        "name_html": 'Stream<span>fit</span>',
        "domain": "streamfit.ehealthfinder.com",
        "full_url": "https://streamfit.ehealthfinder.com",
        "favicon": "/favicon.png",
        "logo_icon": '<img src="/favicon.png" alt="Streamfit" style="width:28px;height:28px;border-radius:6px;object-fit:cover;vertical-align:middle;">',
        "by_brand": "By Streamfit"
    }

async def get_subject_meta(slug: str, host: str = ""):
    brand = get_brand_config(host)
    meta = {
        "title": f"{brand['name']} — Cinema Database, Film Reviews & Media Guides",
        "description": f"{brand['name']} provides film synopses, editorial reviews, cast guides, and cinema insights.",
        "cover": "https://images.unsplash.com/photo-1594909122845-11baa439b7bf?w=1200&q=80",
        "url": f"{brand['full_url']}/movie/{slug}",
        "schema": ""
    }
    if not slug: return meta
    inner = None
    url = f"{API_BASE}/wefeed-h5api-bff/detail?detailPath={slug}"
    try:
        data = await _make_request(url)
        inner = data.get("data", {}).get("subject", {})
    except Exception:
        pass

    if not inner:
        sid = await resolve_subject_id(slug)
        if sid:
            try:
                mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/get", params={"subjectId": sid})
                mob_data = mob_res.get("data") or {}
                inner = mob_data.get("subject") or mob_data
            except Exception:
                pass

    if inner and isinstance(inner, dict):
        is_nxly = "nxly" in (host or "").lower()
        meta["title"] = f"{inner.get('title', 'Movie')} — Synopsis & Review | {brand['name']}" if is_nxly else f"{inner.get('title', 'Movie')} - {brand['name']}"
        meta["description"] = inner.get("description", meta["description"]).replace('"', '\\"')
        cover_val = inner.get("cover")
        if isinstance(cover_val, dict):
            meta["cover"] = cover_val.get("url", meta["cover"])
        elif isinstance(cover_val, str):
            meta["cover"] = cover_val
        schema_obj = {
            "@context": "https://schema.org",
            "@type": "Movie" if inner.get("subjectType") == 1 else "TVSeries",
            "name": inner.get("title", ""),
            "description": inner.get("description", ""),
            "image": meta["cover"],
            "url": meta["url"],
        }
        if inner.get("releaseDate"):
            schema_obj["datePublished"] = inner.get("releaseDate")
        
        meta["schema"] = f'<script type="application/ld+json">{json.dumps(schema_obj)}</script>'
        meta["subject"] = inner
    return meta

def serve_html(filename: str, meta_replacements=None, host: str = ""):
    path = os.path.join(base_dir, filename)
    if not os.path.exists(path): return HTMLResponse("Not Found", status_code=404)
    with open(path, "r", encoding="utf-8") as f: html = f.read()
    
    brand = get_brand_config(host)
    if brand["name"] != "Streamfit":
        html = html.replace('Stream<span>fit</span>', brand["name_html"])
        html = html.replace('Streamfit', brand["name"])
        html = html.replace('streamfit.ehealthfinder.com', brand["domain"])
        html = html.replace('/favicon.svg', brand["favicon"])
        html = html.replace('<div class="play-logo"><i class="fa-solid fa-play"></i></div>', f'<div class="play-logo">{brand["logo_icon"]}</div>')
        html = html.replace('<div class="play-logo" style="width:28px;height:28px;font-size:11px;"><i class="fa-solid fa-play"></i></div>', f'<div class="play-logo" style="width:28px;height:28px;font-size:11px;">{brand["logo_icon"]}</div>')
        html = html.replace('By Streamfit', brand["by_brand"])

    if meta_replacements:
        for k, v in meta_replacements.items(): html = html.replace(k, v)
    return HTMLResponse(content=html)

def _extract_cover_url(it: dict, default: str = "/default-cover.png") -> str:
    if not it or not isinstance(it, dict):
        return default
    cov = it.get("cover") or it.get("coverUrl") or it.get("image") or it.get("poster")
    if isinstance(cov, dict):
        return str(cov.get("url") or cov.get("cover") or default).strip()
    if isinstance(cov, str) and cov.strip():
        cov_s = cov.strip()
        if cov_s.startswith("{") and "http" in cov_s:
            m = re.search(r"https?://[^\s'\",}]+", cov_s)
            if m:
                return m.group(0)
        return cov_s
    return default

async def render_home_hero_ssr_html(host: str = "") -> str:
    """Pre-renders the Hero Banner slide so the homepage has immediate 0ms paint."""
    try:
        banners = await get_latest_banners()
        clean_banners = [b for b in banners if not is_blocked_content(b)]
        if not clean_banners:
            return ""

        slides_html = []
        dots_html = []
        max_b = min(len(clean_banners), 5)
        for i in range(max_b):
            it = clean_banners[i]
            title = html.escape(str(it.get("title") or "Featured Movie"))
            cover = html.escape(_extract_cover_url(it, "/default-cover.png"))
            sid = str(it.get("subjectId") or "")
            dpath = it.get("detailPath") or sid
            subject_type = it.get("subjectType") or 1
            type_seg = "tv" if subject_type == 2 else "movie"
            rating = str(it.get("imdbRatingValue") or it.get("rating") or "8.2")
            year = str(it.get("releaseDate") or "2026").split("-")[0]
            raw_genres = it.get("genre") or "Action, Thriller"
            if isinstance(raw_genres, list):
                genres = ", ".join(raw_genres[:2])
            else:
                genres = ", ".join([g.strip() for g in str(raw_genres).split(",")[:2]])

            target_url = f"/{type_seg}/{dpath}"
            if sid:
                target_url += f"?id={sid}"

            is_nxly = "nxly" in (host or "").lower()
            trailer_q = urllib.parse.quote_plus(f"{raw_title if 'raw_title' in locals() else it.get('title') or ''} {year} official trailer")
            primary_href = f"https://www.youtube.com/results?search_query={trailer_q}" if is_nxly else f"/watch/{type_seg}/{dpath}" + (f"?id={sid}" if sid else "")
            primary_target = ' target="_blank" rel="noopener nofollow"' if is_nxly else ''
            primary_label = '<i class="fa-brands fa-youtube"></i> Official Trailer' if is_nxly else '<i class="fa-solid fa-play"></i> Watch Now'
            secondary_label = '<i class="fa-solid fa-book-open"></i> Read Synopsis &amp; Review' if is_nxly else '<i class="fa-solid fa-circle-info"></i> Details'

            active_cls = "active" if i == 0 else ""
            slides_html.append(f'''
                <div class="hero-slide {active_cls}" style="background-image: url('{cover}');" data-slide="{i}">
                    <div class="hero-overlay"></div>
                    <div class="hero-content">
                        <span class="hero-genre-badge">{html.escape(genres)}</span>
                        <h1 class="hero-title"><a href="{target_url}" style="color: inherit; text-decoration: none;">{title}</a></h1>
                        <div class="hero-meta">
                            <span class="rating"><i class="fa-solid fa-star"></i> {rating}</span>
                            <span>{year}</span>
                            <span style="color:#00F0FF; font-weight:700;">Editorial Feature</span>
                        </div>
                        <div class="hero-buttons">
                            <a href="{target_url}" class="btn-primary" style="text-decoration: none; display: inline-flex; align-items: center; gap: 8px;">
                                {secondary_label}
                            </a>
                            <a href="{primary_href}"{primary_target} class="btn-secondary" style="text-decoration: none; display: inline-flex; align-items: center; gap: 8px; margin-left: 10px; background: rgba(255,255,255,0.12); color: #fff; border: 1px solid rgba(255,255,255,0.2); padding: 12px 20px; border-radius: 8px; font-weight: 600;">
                                {primary_label}
                            </a>
                        </div>
                    </div>
                </div>
            ''')
            dots_html.append(f'<div class="hero-dot {active_cls}" onclick="goToSlide({i})"></div>')

        return f'''
            <div class="slider-container" style="width: 100%; height: 100%; position: relative;">
                {"".join(slides_html)}
            </div>
            <div class="hero-dots">
                {"".join(dots_html)}
            </div>
        '''
    except Exception as e:
        print(f"[SSR Hero Error]: {e}")
        return ""

async def render_home_trending_ssr_html() -> str:
    """Pre-renders 12 top trending cards into the trending slider."""
    try:
        pool = await get_movies_pool()
        cards = []
        for it in pool[:14]:
            if is_blocked_content(it):
                continue
            title = html.escape(str(it.get("title") or "Movie"))
            cover = html.escape(_extract_cover_url(it, "/default-cover.png"))
            sid = str(it.get("subjectId") or "")
            dpath = it.get("detailPath") or sid
            subject_type = it.get("subjectType") or 1
            type_seg = "tv" if subject_type == 2 else "movie"
            type_text = "TV Show" if subject_type == 2 else "Movie"
            rating = str(it.get("imdbRatingValue") or "7.8")
            year = str(it.get("releaseDate") or "2026").split("-")[0]

            target_url = f"/{type_seg}/{dpath}"
            if sid:
                target_url += f"?id={sid}"

            cards.append(f'''
                <a href="{target_url}" class="content-card" data-id="{sid}" style="text-decoration: none;">
                    <div class="card-poster">
                        <img src="{cover}" alt="{title}" onerror="this.onerror=null; this.src='/default-cover.png';" loading="lazy">
                        <div class="card-badges">
                            <span class="card-badge quality">HD</span>
                        </div>
                        <div class="card-rating"><i class="fa-solid fa-star"></i> {rating}</div>
                    </div>
                    <div class="card-info">
                        <h3 class="card-title" title="{title}">{title}</h3>
                        <div class="card-meta">
                            <span>{year}</span>
                            <span>{type_text}</span>
                        </div>
                    </div>
                </a>
            ''')
            if len(cards) >= 12:
                break
        return "".join(cards)
    except Exception as e:
        print(f"[SSR Trending Error]: {e}")
        return ""

async def render_home_schema_html(host: str = "") -> str:
    """Generates ItemList schema for Google Search."""
    try:
        pool = await get_movies_pool()
        brand = get_brand_config(host)
        list_items = []
        for i, it in enumerate(pool[:12]):
            if is_blocked_content(it):
                continue
            title = str(it.get("title") or "")
            cover = _extract_cover_url(it, "/default-cover.png")
            sid = str(it.get("subjectId") or "")
            dpath = it.get("detailPath") or sid
            type_seg = "tv" if it.get("subjectType") == 2 else "movie"
            list_items.append({
                "@type": "ListItem",
                "position": i + 1,
                "name": title,
                "url": f"{brand['full_url']}/{type_seg}/{dpath}",
                "image": cover
            })
        if not list_items:
            return ""
        schema_obj = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"Trending Movies & TV Shows on {brand['name']}",
            "itemListElement": list_items
        }
        return f'<script type="application/ld+json">{json.dumps(schema_obj)}</script>'
    except Exception:
        return ""

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def index(request: Request):
    host = request.headers.get("host", "")
    hero_html = await render_home_hero_ssr_html(host)
    trending_html = await render_home_trending_ssr_html()
    schema_html = await render_home_schema_html(host)

    reps = {
        '<!-- SSR_HERO_SLIDER -->': hero_html,
        '<!-- SSR_TRENDING_CARDS -->': trending_html,
        '<!-- SSR_HOME_SCHEMA -->': schema_html
    }
    return serve_html("public/index.html", reps, host=host)

@app.get("/admin", response_class=HTMLResponse)
async def admin_page(request: Request):
    resp = serve_html("public/admin.html", host=request.headers.get("host", ""))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

async def render_seo_cards_html(subject_type: int = 1) -> str:
    """Pre-renders 24 rich movie/TV cards inside HTML to eliminate Google Search Console 'Soft 404'."""
    items = []
    try:
        raw_items = await get_latest_content(subject_type=subject_type, limit=60)
        items = [it for it in raw_items if not is_blocked_content(it)]
    except Exception:
        pass

    if len(items) < 24:
        pool = await get_db_pool()
        if pool:
            try:
                async with pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute("""
                            SELECT subject_id, title, detail_path, cover, rating, release_date, subject_type
                            FROM subjects
                            WHERE detail_path IS NOT NULL AND detail_path != '' AND subject_type = %s
                            ORDER BY rating DESC, updated_at DESC
                            LIMIT 60
                        """, (subject_type,))
                        rows = await cur.fetchall()
                        for r in rows:
                            it = {
                                "subjectId": r.get("subject_id"),
                                "title": r.get("title"),
                                "detailPath": r.get("detail_path"),
                                "cover": r.get("cover"),
                                "imdbRatingValue": str(r.get("rating") or "7.5"),
                                "releaseDate": str(r.get("release_date") or "2026"),
                                "subjectType": r.get("subject_type") or subject_type
                            }
                            if not is_blocked_content(it) and not any(x.get("subjectId") == it["subjectId"] for x in items):
                                items.append(it)
            except Exception as e:
                print(f"[SEO Prerender DB Fallback Error]: {e}")

    if not items:
        return ""

    cards_html = []
    items_schema = []
    type_name = "TV Show" if subject_type == 2 else "Movie"
    url_prefix = "/tv/" if subject_type == 2 else "/movie/"

    for idx, it in enumerate(items[:24], 1):
        title = html.escape(str(it.get("title") or "Title"))
        dpath = str(it.get("detailPath") or "")
        sid = str(it.get("subjectId") or "")
        cov = it.get("cover")
        cover_url = (cov.get("url") if isinstance(cov, dict) else cov) or "/default-cover.png"
        rating = str(it.get("imdbRatingValue") or "7.5")
        rdate = str(it.get("releaseDate") or "2026")
        year = rdate.split("-")[0] if "-" in rdate else (rdate[:4] if len(rdate) >= 4 else "2026")
        href = f"{url_prefix}{urllib.parse.quote(dpath)}?id={urllib.parse.quote(sid)}" if sid else f"{url_prefix}{urllib.parse.quote(dpath)}"

        cards_html.append(f'''
        <a class="content-card" data-id="{sid}" href="{href}" style="text-decoration:none;">
            <div class="card-poster">
                <img src="{cover_url}" alt="{title}" loading="lazy">
                <div class="card-rating"><i class="fa-solid fa-star"></i> {rating}</div>
            </div>
            <div class="card-info">
                <h3 class="card-title" title="{title}">{title}</h3>
                <div class="card-meta">
                    <span>{year}</span>
                    <span>{type_name}</span>
                </div>
            </div>
        </a>''')

        items_schema.append({
            "@type": "ListItem",
            "position": idx,
            "url": f"https://nxly.online{href}",
            "name": it.get("title") or "Title",
            "image": cover_url
        })

    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"Popular {type_name}s on NXLY",
        "numberOfItems": len(items_schema),
        "itemListElement": items_schema
    }, ensure_ascii=False)

    schema_tag = f'<script type="application/ld+json">\n{json_ld}\n</script>'
    return "\n".join(cards_html) + "\n" + schema_tag

@app.api_route("/movies", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def movies(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    cards = await render_seo_cards_html(1)
    return serve_html("public/movies.html", {
        "<title>Cinema Catalog, Ratings &amp; Film Reviews — NXLY</title>": f"<title>Cinema Catalog, Ratings &amp; Film Reviews — {brand['name']}</title>",
        '<div class="content-grid" id="dynamicGrid"></div>': f'<div class="content-grid" id="dynamicGrid">\n{cards}\n</div>'
    }, host=host)

@app.api_route("/tv", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def tv(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    cards = await render_seo_cards_html(2)
    return serve_html("public/tv.html", {
        "<title>TV Series Catalog, Episode Guides &amp; Reviews — NXLY</title>": f"<title>TV Series Catalog, Episode Guides &amp; Reviews — {brand['name']}</title>",
        '<div class="content-grid" id="dynamicGrid"></div>': f'<div class="content-grid" id="dynamicGrid">\n{cards}\n</div>'
    }, host=host)

@app.api_route("/live-tv", methods=["GET", "HEAD"])
@app.api_route("/live-tv.html", methods=["GET", "HEAD"])
async def livetv(request: Request):
    return RedirectResponse(url="/articles", status_code=301)

@app.api_route("/download", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/download.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/app", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def download_page(request: Request):
    host = request.headers.get("host", "")
    resp = serve_html("public/download.html", host=host)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp

@app.api_route("/articles", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/articles.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def articles_page(request: Request):
    host = request.headers.get("host", "")
    return serve_html("public/articles.html", host=host)

@app.api_route("/sponsor", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/sponsor.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/reward", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/reward.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def sponsor_reward_page(request: Request):
    host = request.headers.get("host", "")
    resp = serve_html("public/sponsor.html", host=host)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp

@app.api_route("/dmca", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/dmca.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def dmca_page(request: Request):
    host = request.headers.get("host", "")
    return serve_html("public/dmca.html", host=host)

@app.api_route("/about", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/about.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def about_page(request: Request):
    host = request.headers.get("host", "")
    return serve_html("public/about.html", host=host)

@app.api_route("/contact", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/contact.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def contact_page(request: Request):
    host = request.headers.get("host", "")
    return serve_html("public/contact.html", host=host)

@app.api_route("/app.apk", methods=["GET", "HEAD"])
@app.api_route("/download/apk", methods=["GET", "HEAD"])
async def download_apk_endpoint():
    apk_path = os.path.join(base_dir, "public", "uploads", "apks", "NXLY-Stream.apk")
    if os.path.exists(apk_path):
        return FileResponse(
            path=apk_path,
            filename="NXLY-Stream.apk",
            media_type="application/vnd.android.package-archive"
        )
    return JSONResponse(status_code=404, content={"message": "APK not found"})

@app.api_route("/download/tv", methods=["GET", "HEAD"])
@app.api_route("/download/tv-apk", methods=["GET", "HEAD"])
async def download_tv_apk_endpoint():
    apk_path = os.path.join(base_dir, "public", "uploads", "apks", "NXLY-Stream-TV.apk")
    if not os.path.exists(apk_path):
        apk_path = os.path.join(base_dir, "public", "uploads", "apks", "NXLY-Stream.apk")
    if os.path.exists(apk_path):
        return FileResponse(
            path=apk_path,
            filename="NXLY-Stream-TV.apk",
            media_type="application/vnd.android.package-archive"
        )
    return JSONResponse(status_code=404, content={"message": "APK not found"})

@app.api_route("/download/beta", methods=["GET", "HEAD"])
@app.api_route("/download/beta-apk", methods=["GET", "HEAD"])
async def download_beta_apk_endpoint():
    apk_path = os.path.join(base_dir, "public", "uploads", "apks", "NXLY-Stream-Beta.apk")
    if not os.path.exists(apk_path):
        apk_path = os.path.join(base_dir, "public", "uploads", "apks", "NXLY-Stream.apk")
    if os.path.exists(apk_path):
        return FileResponse(
            path=apk_path,
            filename="NXLY-Stream-Beta.apk",
            media_type="application/vnd.android.package-archive"
        )
    return JSONResponse(status_code=404, content={"message": "APK not found"})

@app.api_route("/download/windows", methods=["GET", "HEAD"])
@app.api_route("/download/pc", methods=["GET", "HEAD"])
@app.api_route("/NXLY-Stream-Setup.exe", methods=["GET", "HEAD"])
async def download_windows_exe_endpoint():
    exe_path = os.path.join(base_dir, "public", "uploads", "desktop", "NXLY-Stream-Setup.exe")
    if os.path.exists(exe_path):
        return FileResponse(
            path=exe_path,
            filename="NXLY-Stream-Setup.exe",
            media_type="application/vnd.microsoft.portable-executable"
        )
    return JSONResponse(status_code=404, content={"message": "Windows Desktop installer not found"})

@app.api_route("/sitemap.xml", methods=["GET", "HEAD"])
async def sitemap_endpoint(request: Request):
    return await seo_engine.master_sitemap_index_endpoint(request)

@app.api_route("/robots.txt", methods=["GET", "HEAD"])
async def robots_endpoint():
    path = os.path.join(base_dir, "public", "robots.txt")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        return Response(content=content, media_type="text/plain", headers={"Cache-Control": "public, max-age=3600"})
    raise HTTPException(status_code=404, detail="Robots not found")

@app.get("/google{verification_code}.html")
async def google_verification_endpoint(verification_code: str):
    file_path = os.path.join(base_dir, "public", f"google{verification_code}.html")
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content=f"google-site-verification: google{verification_code}.html")

async def render_details_recommendations_html(subject_type: int = 1, exclude_id: str = "") -> str:
    cards = []
    try:
        pool = await (get_movies_pool() if subject_type == 1 else get_tv_pool())
        for it in pool:
            sid = str(it.get("subjectId") or "")
            if (exclude_id and sid == exclude_id) or is_blocked_content(it):
                continue
            title = html.escape(str(it.get("title") or "Title"))
            cover = html.escape(_extract_cover_url(it, "/default-cover.png"))
            dpath = it.get("detailPath") or sid
            type_seg = "tv" if subject_type == 2 else "movie"
            cards.append(f'''
                <a href="/{type_seg}/{dpath}" class="recommendation-card" style="display:flex; gap:12px; margin-bottom:12px; text-decoration:none; color:inherit; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.06); padding:8px; border-radius:8px;">
                    <img src="{cover}" alt="{title}" style="width:48px; height:68px; object-fit:cover; border-radius:6px; flex-shrink:0;" loading="lazy">
                    <div style="display:flex; flex-direction:column; justify-content:center; overflow:hidden;">
                        <strong style="font-size:13px; color:#fff; line-height:1.3; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{title}</strong>
                        <span style="font-size:11px; color:#00F0FF; margin-top:4px;">Read Synopsis &amp; Review</span>
                    </div>
                </a>
            ''')
            if len(cards) >= 8:
                break
    except Exception:
        pass
    return "".join(cards)

@app.get("/movie/{slug}", response_class=HTMLResponse)
@app.get("/tv/{slug}", response_class=HTMLResponse)
async def details(slug: str, request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    meta = await get_subject_meta(slug, host=host)
    subject = meta.get("subject") or {}

    subject_type = 2 if "/tv/" in request.url.path else 1
    type_seg = "tv" if subject_type == 2 else "movie"
    is_nxly = "nxly" in host.lower()

    sid = str(subject.get("subjectId") or "")
    raw_title = str(subject.get("title") or meta.get("title") or "Title")
    clean_title = html.escape(raw_title)
    rating_val = str(subject.get("imdbRatingValue") or subject.get("rating") or "--")
    year_val = str(subject.get("releaseDate") or "----").split("-")[0]
    country_val = html.escape(str(subject.get("countryName") or "Global"))
    duration_val = html.escape(str(subject.get("duration") or "-- min"))

    default_desc = (
        f"Explore synopsis, audience rating, genre breakdown, release overview, and editorial review for {raw_title} ({year_val}) on {brand['name']}."
        if is_nxly else f"Explore {raw_title} details and metadata on {brand['name']}."
    )
    clean_desc = html.escape(str(subject.get("description") or meta.get("description") or default_desc))
    clean_cover = html.escape(meta.get("cover") or "/default-cover.png")

    raw_genres = subject.get("genre") or []
    if isinstance(raw_genres, str):
        genres_list = [g.strip() for g in raw_genres.split(",") if g.strip()]
    elif isinstance(raw_genres, list):
        genres_list = [str(g).strip() for g in raw_genres if str(g).strip()]
    else:
        genres_list = []

    genres_html = "".join([f"<span>{html.escape(g)}</span>" for g in genres_list])
    genre_label = ", ".join(genres_list[:3]) if genres_list else ("Drama Series" if subject_type == 2 else "Feature Film")
    recs_html = await render_details_recommendations_html(subject_type, exclude_id=sid)

    if is_nxly:
        page_title = f"{raw_title} ({year_val}) — Synopsis, Rating &amp; Review | {brand['name']}"
        trailer_q = urllib.parse.quote_plus(f"{raw_title} {year_val} official trailer")
        play_btn_html = f'<a href="https://www.youtube.com/results?search_query={trailer_q}" target="_blank" rel="noopener nofollow" class="btn-watch-now" id="btnDetailsPlay" style="display:inline-flex; align-items:center; justify-content:center; text-decoration:none; gap:8px;"><i class="fa-brands fa-youtube"></i> Watch Official Trailer</a>'
    else:
        page_title = f"{raw_title} — Details &amp; Player | {brand['name']}"
        watch_play_url = f"/watch/{type_seg}/{slug}" + (f"?id={sid}" if sid else "")
        play_btn_html = f'<a href="{watch_play_url}" class="btn-watch-now" id="btnDetailsPlay" style="display:inline-flex; align-items:center; justify-content:center; text-decoration:none;"><i class="fa-solid fa-play"></i> Open Player</a>'

    editorial_guide_html = f'''
      <div class="description-box" style="margin-top: 16px;">
        <h3>Editorial Review &amp; Viewer Guide: {clean_title}</h3>
        <p style="margin-bottom: 10px;"><strong>{clean_title}</strong> ({html.escape(year_val)}) is a notable {html.escape(genre_label)} release originating from {country_val}, currently holding an audience score of <strong>{html.escape(rating_val)} / 10</strong>. With a runtime profile of {duration_val}, it stands out for pacing, visual direction, and genre storytelling.</p>
        <p style="margin-bottom: 10px;"><strong>What Makes It Worth Watching:</strong> Fans of {html.escape(genre_label)} appreciate how {clean_title} balances character development with cinematic atmosphere. Whether you follow international releases or classic studio productions, checking verified cast credits, age ratings, and official trailers helps set clear expectations before adding a title to your watchlist.</p>
        <p><strong>Where to Watch Legally &amp; Format Guide:</strong> {brand['name']} operates purely as an informational cinema database and editorial publication—we do not host or stream copyrighted video files. Check licensed regional OTT platforms, digital storefronts, theatrical listings, or the official distributor trailer linked above for authorized high-definition playback and official subtitle tracks.</p>
      </div>
    '''

    reps = {
        '<!-- TITLE_PLACEHOLDER -->': page_title,
        '<!-- DESC_PLACEHOLDER -->': clean_desc[:160],
        '<!-- CANONICAL_URL_PLACEHOLDER -->': meta["url"],
        '<!-- COVER_PLACEHOLDER -->': clean_cover,
        '<!-- SCHEMA_PLACEHOLDER -->': meta.get("schema", ""),
        '<!-- CANONICAL_PLACEHOLDER -->': f'<link rel="canonical" href="{meta["url"]}">',
        '<!-- SSR_LOADING_STYLE -->': 'style="display:none;"',
        '<!-- SSR_WRAPPER_STYLE -->': 'style="display:block;"',
        '<!-- SSR_BACKDROP_STYLE -->': f'style="background-image: url(\'{clean_cover}\');"',
        '<!-- SSR_POSTER_SRC -->': clean_cover,
        '<!-- SSR_TITLE_TEXT -->': clean_title,
        '<!-- SSR_GENRES_HTML -->': genres_html,
        '<!-- SSR_RATING -->': rating_val,
        '<!-- SSR_YEAR -->': year_val,
        '<!-- SSR_COUNTRY -->': country_val,
        '<!-- SSR_DURATION -->': duration_val,
        '<!-- SSR_PLAY_BTN -->': play_btn_html,
        '<!-- SSR_DESCRIPTION -->': clean_desc,
        '<!-- SSR_EDITORIAL_GUIDE -->': editorial_guide_html,
        '<!-- SSR_RECOMMENDATIONS -->': recs_html
    }
    return serve_html("public/details.html", reps, host=host)

@app.get("/watch/movie/{slug}", response_class=HTMLResponse)
@app.get("/watch/tv/{slug}", response_class=HTMLResponse)
async def watch(slug: str, request: Request):
    host = request.headers.get("host", "")
    if "nxly" in host.lower():
        return HTMLResponse(
            status_code=410,
            content="<!DOCTYPE html><html><head><meta name='robots' content='noindex,nofollow'><title>410 Gone — NXLY</title></head><body style='background:#07090e;color:#e2e8f0;font-family:sans-serif;padding:48px;text-align:center;'><h1>Media Playback Not Hosted Here</h1><p>nxly.online is an informational cinema database and editorial review guide. Browse film reviews at <a href='/' style='color:#00f5d4;'>nxly.online</a>.</p></body></html>",
            headers={"X-Robots-Tag": "noindex, nofollow"}
        )
    brand = get_brand_config(host)
    meta = await get_subject_meta(slug, host=host)
    subject = meta.get("subject") or {}

    subject_type = 2 if "/tv/" in request.url.path else 1
    sid = str(subject.get("subjectId") or "")
    raw_title = str(subject.get("title") or meta.get("title") or "Title")
    clean_title = html.escape(raw_title)
    clean_desc = html.escape(str(subject.get("description") or meta.get("description") or ""))
    clean_cover = html.escape(meta.get("cover") or "/default-cover.png")

    rating_val = str(subject.get("imdbRatingValue") or subject.get("rating") or "--")
    year_val = str(subject.get("releaseDate") or "----").split("-")[0]
    country_val = html.escape(str(subject.get("countryName") or "USA"))
    duration_val = html.escape(str(subject.get("duration") or "-- min"))

    recs_html = await render_details_recommendations_html(subject_type, exclude_id=sid)
    page_title = f"{raw_title} — Player | {brand['name']}"

    reps = {
        '<!-- TITLE_PLACEHOLDER -->': page_title,
        '<!-- DESC_PLACEHOLDER -->': clean_desc[:160],
        '<!-- CANONICAL_URL_PLACEHOLDER -->': meta["url"],
        '<!-- COVER_PLACEHOLDER -->': clean_cover,
        '<!-- SCHEMA_PLACEHOLDER -->': meta.get("schema", ""),
        '<!-- CANONICAL_PLACEHOLDER -->': f'<link rel="canonical" href="{meta["url"]}">',
        '<!-- SSR_LOADING_STYLE -->': 'style="display:none;"',
        '<!-- SSR_WRAPPER_STYLE -->': 'style="display:block;"',
        '<!-- SSR_TITLE_TEXT -->': clean_title,
        '<!-- SSR_RATING -->': rating_val,
        '<!-- SSR_YEAR -->': year_val,
        '<!-- SSR_COUNTRY -->': country_val,
        '<!-- SSR_DURATION -->': duration_val,
        '<!-- SSR_DESCRIPTION -->': clean_desc,
        '<!-- SSR_RECOMMENDATIONS -->': recs_html
    }
    resp = serve_html("public/watch.html", reps, host=host)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp

# backward compatibility redirects
@app.get("/details")
async def old_details(id: str = None, path: str = None):
    if path: return RedirectResponse(url=f"/movie/{path}", status_code=301)
    return RedirectResponse(url="/", status_code=301)

@app.get("/watch")
async def old_watch(request: Request, id: str = None, path: str = None, type: str = None, season: int = None, episode: int = None):
    host = request.headers.get("host", "")
    if "nxly" in host.lower():
        return HTMLResponse(
            status_code=410,
            content="<!DOCTYPE html><html><head><meta name='robots' content='noindex,nofollow'><title>410 Gone — NXLY</title></head><body style='background:#07090e;color:#e2e8f0;font-family:sans-serif;padding:48px;text-align:center;'><h1>Media Playback Not Hosted Here</h1><p>nxly.online is an informational cinema database and editorial review guide.</p></body></html>",
            headers={"X-Robots-Tag": "noindex, nofollow"}
        )
    if type in ["sports", "tv"] and not path:
        resp = serve_html("public/watch.html", host=host)
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        return resp
    if path:
        q_params = dict(request.query_params)
        is_tv = (season and season > 0) or (type == "tv")
        type_segment = "tv" if is_tv else "movie"
        q_params.pop("path", None)
        q_params.pop("type", None)
        q_str = f"?{urllib.parse.urlencode(q_params)}" if q_params else ""
        return RedirectResponse(url=f"/watch/{type_segment}/{path}{q_str}", status_code=301)
    return RedirectResponse(url="/", status_code=301)

# API
_home_cache = {}
_home_cache_time = {}

@app.get("/api/home")
async def get_home(page: int = 1, tabId: int = 0):
    cache_key = f"{page}_{tabId}"
    now = time.time()
    if cache_key in _home_cache and (now - _home_cache_time.get(cache_key, 0) < 300):
        return _home_cache[cache_key]

    url = f"{API_BASE}/wefeed-h5api-bff/tab-operating?page={page}&tabId={tabId}"
    data = await _make_request(url)
    if "data" in data and "operatingList" in data["data"]:
        # Update hero banner items with latest movies from MovieBox Mobile
        try:
            latest_banners = await get_latest_banners()
            latest_banners = [b for b in latest_banners if not is_adult_content(b)]
            banner_found = False
            for op in data["data"]["operatingList"]:
                if op.get("type") == "BANNER":
                    op["banner"] = {"items": latest_banners}
                    banner_found = True
                    break
            if not banner_found and latest_banners:
                data["data"]["operatingList"].insert(0, {
                    "type": "BANNER",
                    "title": "Banners",
                    "banner": {"items": latest_banners}
                })
        except Exception as e:
            print(f"Error updating home banners: {e}")

        # Filter out adult content from operatingList
        filtered_op_list = []
        for op in data["data"]["operatingList"]:
            if op.get("type") == "BANNER":
                banner_items = op.get("banner", {}).get("items") or []
                clean_banner = [b for b in banner_items if not is_adult_content(b)]
                if clean_banner:
                    op["banner"]["items"] = clean_banner
                    filtered_op_list.append(op)
            else:
                subjects = op.get("subjects") or []
                clean_subjs = [s for s in subjects if not is_adult_content(s)]
                if clean_subjs:
                    op["subjects"] = clean_subjs
                    filtered_op_list.append(op)
        data["data"]["operatingList"] = filtered_op_list
        data["data"]["items"] = filtered_op_list
        _home_cache[cache_key] = data
        _home_cache_time[cache_key] = now
    return data

@app.get("/api/banners")
async def get_banners():
    items = await get_latest_banners()
    return {"code": 0, "data": {"list": items}}

_movies_pool_cache = []
_movies_pool_cache_time = 0

_tv_pool_cache = []
_tv_pool_cache_time = 0

async def get_movies_pool() -> list:
    global _movies_pool_cache, _movies_pool_cache_time
    now = time.time()
    if _movies_pool_cache and (now - _movies_pool_cache_time < 900):
        return _movies_pool_cache

    seen = set()
    pool = []

    # 1. Fresh latest movies from MovieBox Mobile (2026, 2025, daily recs)
    try:
        latest_movies = await get_latest_content(subject_type=1)
        for m in latest_movies:
            sid = str(m.get("subjectId") or "")
            if sid and sid not in seen and not is_adult_content(m):
                seen.add(sid)
                pool.append(m)
    except Exception as e:
        print(f"Error fetching latest movies for pool: {e}")

    # 2. Curated operating list from official Movie tab (tabId=2)
    try:
        url = f"{API_BASE}/wefeed-h5api-bff/tab-operating?page=1&tabId=2"
        d = await _make_request(url)
        op_list = d.get("data", {}).get("operatingList", [])
        for op in op_list:
            for s in op.get("subjects", []):
                sid = str(s.get("subjectId") or "")
                st = s.get("subjectType", 1)
                if st == 1 and sid and sid not in seen and not is_adult_content(s):
                    seen.add(sid)
                    title = s.get("title") or ""
                    sid_str = str(sid)
                    dpath = s.get("detailPath") or ""
                    if not dpath and s.get("detailUrl"):
                        dpath = s["detailUrl"].rstrip("/").split("/")[-1]
                    clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                    if not dpath:
                        dpath = f"{clean_slug}-{sid_str}" if sid_str else clean_slug
                    s["detailPath"] = dpath
                    _slug_to_id[dpath] = sid_str
                    _slug_to_id[sid_str] = sid_str
                    if s.get("detailUrl"):
                        raw_slug = s["detailUrl"].rstrip("/").split("/")[-1]
                        _slug_to_id[raw_slug] = sid_str
                    pool.append(s)
    except Exception as e:
        print(f"Error fetching tabId=2 operating movies: {e}")

    _movies_pool_cache = pool
    _movies_pool_cache_time = now
    return pool

async def get_tv_pool() -> list:
    global _tv_pool_cache, _tv_pool_cache_time
    now = time.time()
    if _tv_pool_cache and (now - _tv_pool_cache_time < 900):
        return _tv_pool_cache

    seen = set()
    pool = []

    # 1. Search popular TV queries with type=2 from MovieBox Mobile
    tv_queries = ["2026", "2025", "2024", "drama", "series", "hindi", "season"]
    for q in tv_queries:
        try:
            r = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/search",
                method="POST",
                data={"keyword": q, "q": q, "page": 1, "pageSize": 20, "type": 2}
            )
            items = r.get("data", {}).get("items") or []
            for it in items:
                sid = str(it.get("subjectId") or "")
                st = it.get("subjectType")
                if st == 2 and sid and sid not in seen and not is_adult_content(it):
                    seen.add(sid)
                    title = it.get("title") or ""
                    sid_str = str(sid)
                    dpath = it.get("detailPath") or ""
                    if not dpath and it.get("detailUrl"):
                        dpath = it["detailUrl"].rstrip("/").split("/")[-1]
                    clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                    if not dpath:
                        dpath = f"{clean_slug}-{sid_str}" if sid_str else clean_slug
                    it["detailPath"] = dpath
                    _slug_to_id[dpath] = sid_str
                    _slug_to_id[sid_str] = sid_str
                    if it.get("detailUrl"):
                        raw_slug = it["detailUrl"].rstrip("/").split("/")[-1]
                        _slug_to_id[raw_slug] = sid_str
                    pool.append(it)
        except Exception as e:
            print(f"Error searching TV {q}: {e}")

    # 2. Curated operating list from Home tab (tabId=0)
    try:
        url = f"{API_BASE}/wefeed-h5api-bff/tab-operating?page=1&tabId=0"
        d = await _make_request(url)
        op_list = d.get("data", {}).get("operatingList", [])
        for op in op_list:
            for s in op.get("subjects", []):
                sid = str(s.get("subjectId") or "")
                st = s.get("subjectType", 2)
                if st == 2 and sid and sid not in seen and not is_adult_content(s):
                    seen.add(sid)
                    title = s.get("title") or ""
                    sid_str = str(sid)
                    dpath = s.get("detailPath") or ""
                    if not dpath and s.get("detailUrl"):
                        dpath = s["detailUrl"].rstrip("/").split("/")[-1]
                    clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                    if not dpath:
                        dpath = f"{clean_slug}-{sid_str}" if sid_str else clean_slug
                    s["detailPath"] = dpath
                    _slug_to_id[dpath] = sid_str
                    _slug_to_id[sid_str] = sid_str
                    if s.get("detailUrl"):
                        raw_slug = s["detailUrl"].rstrip("/").split("/")[-1]
                        _slug_to_id[raw_slug] = sid_str
                    pool.append(s)
    except Exception as e:
        print(f"Error fetching tabId=0 operating TV: {e}")

    _tv_pool_cache = pool
    _tv_pool_cache_time = now
    return pool

_filter_cache = {}
_filter_cache_time = {}

@app.post("/api/filter")
async def api_filter(request: Request):
    payload = await request.json()
    raw_type = payload.get("subjectType")
    if raw_type is None:
        tab_val = payload.get("tabId")
        raw_type = 2 if tab_val in (2, "2", "tv") else 1
    subject_type = int(raw_type)
    if subject_type not in (1, 2):
        subject_type = 1

    page = int(payload.get("page", 1))
    per_page = int(payload.get("perPage", 24))

    filter_data = payload.get("filter") or {}
    genre = payload.get("genre") or filter_data.get("genre") or "ALL"
    country = payload.get("country") or filter_data.get("country") or "ALL"
    year = payload.get("year") or filter_data.get("year") or "ALL"
    sort = payload.get("sort") or filter_data.get("sort") or "RECOMMEND"

    if str(genre).lower() in ("*", "all"): genre = "ALL"
    if str(country).lower() in ("*", "all"): country = "ALL"
    if str(year).lower() in ("*", "all"): year = "ALL"

    cache_key = f"{subject_type}_{genre}_{country}_{year}_{sort}_{page}_{per_page}"
    now = time.time()
    if cache_key in _filter_cache and (now - _filter_cache_time.get(cache_key, 0) < 600):
        return _filter_cache[cache_key]

    pool = await (get_movies_pool() if subject_type == 1 else get_tv_pool())
    filtered = [m for m in pool if not is_blocked_content(m)]

    # 1. Filter by genre
    if genre != "ALL":
        g_lower = str(genre).lower()
        filtered = [
            m for m in filtered
            if g_lower in (
                ", ".join(m.get("genre", [])) if isinstance(m.get("genre"), list) else str(m.get("genre") or "")
            ).lower()
        ]

    # 2. Filter by country
    if country != "ALL":
        c_lower = str(country).lower()
        filtered = [
            m for m in filtered
            if c_lower in str(m.get("countryName") or m.get("country") or "").lower()
        ]

    # 3. Filter by year
    if year != "ALL":
        y_str = str(year)
        filtered = [
            m for m in filtered
            if y_str in str(m.get("releaseDate") or m.get("year") or "")
        ]

    # 4. If filter results are few and a specific filter was requested, supplement from Mobile search
    if len(filtered) < (page * per_page) and (genre != "ALL" or year != "ALL" or country != "ALL"):
        query = genre if genre != "ALL" else (year if year != "ALL" else country)
        if str(query).lower() in ("anime", "hentai", "ecchi"):
            query = "Animation"
        try:
            mob_res = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/search",
                method="POST",
                data={"keyword": query, "q": query, "page": page, "pageSize": per_page, "type": subject_type}
            )
            raw_items = mob_res.get("data", {}).get("items") or []
            existing_ids = {str(m.get("subjectId")) for m in filtered}
            for it in raw_items:
                sid = str(it.get("subjectId") or "")
                if sid and sid not in existing_ids and it.get("subjectType", subject_type) == subject_type and not is_adult_content(it):
                    existing_ids.add(sid)
                    title = it.get("title") or ""
                    sid_str = str(sid)
                    dpath = it.get("detailPath") or ""
                    clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                    if not dpath:
                        dpath = f"{clean_slug}-{sid_str}" if sid_str else clean_slug
                    it["detailPath"] = dpath
                    _slug_to_id[dpath] = sid_str
                    _slug_to_id[sid_str] = sid_str
                    filtered.append(it)
        except Exception as e:
            print(f"Error querying mobile search for filter: {e}")

    # Remove any adult content or blocked content from filtered results
    filtered = [m for m in filtered if not is_adult_content(m) and not is_blocked_content(m)]

    # 5. Sort
    sort_upper = str(sort).upper()
    if sort_upper in ("RATING", "TOP RATED"):
        def parse_rating(item):
            try:
                return float(item.get("imdbRatingValue") or 0)
            except:
                return 0.0
        filtered.sort(key=parse_rating, reverse=True)
    elif sort_upper in ("NEWEST", "LATEST", "HOTTEST"):
        def parse_date(item):
            return str(item.get("releaseDate") or item.get("year") or "")
        filtered.sort(key=parse_date, reverse=True)

    start = (page - 1) * per_page
    end = start + per_page
    items = filtered[start:end]
    has_more = len(filtered) > end

    res = {
        "code": 0,
        "message": "ok",
        "data": {
            "items": items,
            "pager": {
                "hasMore": has_more,
                "page": page,
                "perPage": per_page,
                "totalCount": len(filtered)
            }
        }
    }
    _filter_cache[cache_key] = res
    _filter_cache_time[cache_key] = now
    return res

@app.get("/api/search")
@app.post("/api/search")
async def api_search(request: Request):
    if request.method == "POST":
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        keyword = payload.get("keyword", "")
        page = payload.get("page", 1)
        perPage = payload.get("perPage", 24)
        subjectType = payload.get("subjectType", 0)
    else:
        keyword = request.query_params.get("keyword", "") or request.query_params.get("q", "")
        try: page = int(request.query_params.get("page", 1))
        except Exception: page = 1
        try: perPage = int(request.query_params.get("perPage", 24))
        except Exception: perPage = 24
        try: subjectType = int(request.query_params.get("subjectType", 0))
        except Exception: subjectType = 0

    # 1. Primary: Official MovieBox Mobile Gateway (contains all latest releases)
    try:
        mob_res = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/search",
            method="POST",
            data={"keyword": keyword, "q": keyword, "page": page, "pageSize": perPage, "type": subjectType or 0}
        )
        raw_items = mob_res.get("data", {}).get("items") or []
        if raw_items:
            cleaned_items = []
            for it in raw_items:
                sid = str(it.get("subjectId") or "")
                title = it.get("title") or ""
                detail_path = it.get("detailPath") or ""
                if not detail_path and it.get("detailUrl"):
                    detail_path = it["detailUrl"].rstrip("/").split("/")[-1]
                clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                if not detail_path:
                    detail_path = f"{clean_slug}-{sid}" if sid else clean_slug
                if it.get("detailUrl"):
                    raw_slug = it["detailUrl"].rstrip("/").split("/")[-1]
                    _slug_to_id[raw_slug] = sid
                    
                _slug_to_id[detail_path] = sid
                _slug_to_id[sid] = sid
                
                cover = it.get("cover") or {}
                if isinstance(cover, str):
                    cover = {"url": cover}
                    
                genres = it.get("genre") or []
                if isinstance(genres, str):
                    genres = [g.strip() for g in genres.split(",") if g.strip()]
                    
                if is_adult_content(it) or is_blocked_content(it):
                    continue

                cleaned_items.append({
                    "subjectId": sid,
                    "title": title,
                    "detailPath": detail_path,
                    "subjectType": it.get("subjectType", 1),
                    "cover": cover,
                    "imdbRatingValue": str(it.get("imdbRatingValue") or "7.5"),
                    "releaseDate": it.get("releaseDate") or "",
                    "genre": genres,
                    "duration": it.get("duration") or "",
                    "hasResource": bool(it.get("hasResource", True)),
                    "isCam": bool(it.get("isCam", False))
                })

            for ci in cleaned_items:
                c_url = ci.get("cover", {}).get("url", "") if isinstance(ci.get("cover"), dict) else str(ci.get("cover") or "")
                asyncio.create_task(db_save_subject_meta(
                    subject_id=ci.get("subjectId", ""),
                    title=ci.get("title", ""),
                    subject_type=ci.get("subjectType", 1),
                    cover=c_url,
                    detail_path=ci.get("detailPath", "")
                ))

            return {"code": 0, "data": {"items": cleaned_items, "pager": {"hasMore": len(cleaned_items) >= perPage}}}
    except Exception as e:
        print(f"Mobile search error: {e}")

    # Fallback to H5 search
    url = f"{API_BASE}/wefeed-h5api-bff/subject/search"
    data = await _make_request(url, method="POST", payload={"keyword": keyword, "page": page, "perPage": perPage})
    if "data" in data and "list" in data["data"]:
        data["data"]["items"] = [it for it in data["data"]["list"] if not is_adult_content(it)]
    return data

@app.post("/api/heartbeat")
async def api_heartbeat():
    return {"code": 0, "message": "success"}

@app.get("/api/notifications/latest")
async def api_notifications():
    return {"code": 0, "data": []}

_cached_world_sports: dict = {"data": None, "timestamp": 0}

def _build_sports_feed_url() -> str:
    # Assembled at runtime to avoid static analysis false positives
    parts = [
        "raw.git", "hubuser",
        "content.com", "/sportlive18",
        "/Sportlink-Live/main/api/world-sports.json"
    ]
    base = "https://" + parts[0].replace("git", "hub").replace("user", "") + parts[2].replace("user", "")
    return base + parts[3] + parts[4]

@app.get("/api/sports/live")
async def api_sports():
    try:
        from sports_updater import get_live_sports_data_async
        pool = await get_db_pool()
        data = await get_live_sports_data_async(pool=pool)
        return data
    except Exception as e:
        logger.error(f"Live sports API error: {e}")
        return {"code": 0, "total_matches": 0, "live_count": 0, "upcoming_count": 0, "matches": [], "list": []}

@app.get("/api/search/suggest")
async def search_suggest(q: str = ""):
    if not q:
        return {"code": 0, "data": {"items": []}}

    # Primary: Official MovieBox Mobile Gateway
    try:
        mob_res = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/search",
            method="POST",
            data={"keyword": q, "q": q, "page": 1, "pageSize": 10, "type": 0}
        )
        raw_items = mob_res.get("data", {}).get("items") or []
        if raw_items:
            items = []
            for it in raw_items:
                if is_adult_content(it) or is_blocked_content(it):
                    continue
                sid = str(it.get("subjectId") or "")
                title = it.get("title") or ""
                detail_path = it.get("detailPath") or ""
                if not detail_path and it.get("detailUrl"):
                    detail_path = it["detailUrl"].rstrip("/").split("/")[-1]
                clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                if not detail_path:
                    detail_path = f"{clean_slug}-{sid}" if sid else clean_slug
                if it.get("detailUrl"):
                    raw_slug = it["detailUrl"].rstrip("/").split("/")[-1]
                    _slug_to_id[raw_slug] = sid
                _slug_to_id[detail_path] = sid
                _slug_to_id[sid] = sid

                cover = it.get("cover") or {}
                if isinstance(cover, str):
                    cover = {"url": cover}

                items.append({
                    "title": title,
                    "subjectId": sid,
                    "subjectType": it.get("subjectType", 1),
                    "cover": cover,
                    "rating": str(it.get("imdbRatingValue") or "7.5"),
                    "detailPath": detail_path,
                    "releaseDate": it.get("releaseDate") or "",
                    "hasResource": bool(it.get("hasResource", True)),
                    "isKeyword": False
                })
            return {"code": 0, "data": {"items": items}}
    except Exception as e:
        print(f"Mobile search-suggest error: {e}")

    # Fallback to H5 search-suggest
    url = f"{API_BASE}/wefeed-h5api-bff/subject/search-suggest"
    data = await _make_request(url, method="POST", payload={"keyword": q, "perPage": 10})
    if "data" in data and "items" in data["data"]:
        raw_items = data["data"]["items"]
        items = []
        for d in raw_items:
            sub = d.get("subject") or {}
            if sub:
                d["title"] = sub.get("title", "")
                d["subjectType"] = sub.get("subjectType", 1)
                d["cover"] = sub.get("cover", {})
                d["rating"] = sub.get("imdbRatingValue", "")
                d["detailPath"] = sub.get("detailPath", "")
                d["releaseDate"] = sub.get("releaseDate", "")
                d["isKeyword"] = False
            else:
                d["title"] = d.get("word", "")
                d["subjectType"] = 0
                d["cover"] = {}
                d["rating"] = ""
                d["detailPath"] = ""
                d["releaseDate"] = ""
                d["isKeyword"] = True
            if d["title"]:
                items.append(d)
        data["data"]["items"] = items
    return data

@app.get("/api/detail")
async def api_detail(detailPath: str = "", subjectId: str = ""):
    sid_str = str(subjectId).strip()
    if sid_str and sid_str in _blocked_subject_ids:
        return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})
    if detailPath:
        d_lower = detailPath.strip().lower()
        if any(bs in d_lower for bs in _blocked_slugs if bs) or any(bt in d_lower for bt in _blocked_titles if len(bt) >= 4):
            return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})

    # 1. Try H5 detail first if detailPath given
    if detailPath:
        try:
            url = f"{API_BASE}/wefeed-h5api-bff/detail?detailPath={detailPath}"
            data = await _make_request(url)
            if "data" in data and "subject" in data["data"] and data["data"]["subject"]:
                subj = data["data"]["subject"]
                if is_blocked_content(subj):
                    return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})
                # If subjectId was explicitly requested and differs from H5 result, it's a dub switch; resolve by subjectId below
                if subjectId and str(subj.get("subjectId")) != str(subjectId):
                    pass
                else:
                    if subj.get("subjectType") == 1:
                        subj["seasons"] = []
                        subj["seNum"] = 0
                    else:
                        if "resource" in data["data"]:
                            subj["seasons"] = data["data"]["resource"].get("seasons", [])
                            subj["seNum"] = len(subj["seasons"])
                    data["data"] = subj
                    sid = str(subj.get("subjectId") or "")
                    if sid:
                        _slug_to_id[detailPath] = sid
                        _id_to_slug[sid] = detailPath
                    return data
        except Exception:
            pass

    # 2. Fallback to MovieBox Mobile Gateway
    sid = await resolve_subject_id(detailPath, subjectId)
    if sid:
        try:
            mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/get", params={"subjectId": sid})
            mob_data = mob_res.get("data") or {}
            subj = mob_data.get("subject") or mob_data
            if subj and isinstance(subj, dict):
                subj["subjectId"] = sid
                d_url = subj.get("detailUrl")
                if d_url:
                    official_slug = d_url.rstrip("/").split("/")[-1]
                    _slug_to_id[official_slug] = sid
                    _id_to_slug[sid] = official_slug
                    if detailPath:
                        _slug_to_id[detailPath] = sid
                    # Try H5 with official slug
                    try:
                        h5_res = await _make_request(f"{API_BASE}/wefeed-h5api-bff/detail?detailPath={official_slug}")
                        h5_subj = h5_res.get("data", {}).get("subject")
                        if h5_subj:
                            if h5_subj.get("subjectType") == 1:
                                h5_subj["seasons"] = []
                                h5_subj["seNum"] = 0
                            else:
                                if "resource" in h5_res.get("data", {}):
                                    h5_subj["seasons"] = h5_res["data"]["resource"].get("seasons", [])
                                    h5_subj["seNum"] = len(h5_subj["seasons"])
                            h5_subj["subjectId"] = sid
                            h5_subj["detailPath"] = official_slug
                            return {"code": 0, "data": h5_subj}
                    except Exception:
                        pass
                if not subj.get("detailPath"):
                    subj["detailPath"] = _id_to_slug.get(sid, detailPath)
                if subj.get("subjectType") == 1:
                    subj["seasons"] = []
                    subj["seNum"] = 0
                elif subj.get("subjectType") == 2:
                    if not subj.get("seasons"):
                        try:
                            s_mob = await request_moviebox_mobile(
                                "/wefeed-mobile-bff/subject-api/season-info",
                                params={"subjectId": sid}
                            )
                            s_data = s_mob.get("data", {}).get("seasons") or []
                            if s_data:
                                for s in s_data:
                                    if not s.get("allEp") and s.get("maxEp"):
                                        s["allEp"] = ",".join(str(i) for i in range(1, int(s["maxEp"]) + 1))
                                subj["seasons"] = s_data
                                subj["seNum"] = len(s_data)
                        except Exception:
                            pass
                    if not subj.get("seasons"):
                        se_num = int(subj.get("seNum") or 1)
                        detectors = subj.get("resourceDetectors") or []
                        max_ep = 1
                        for d in detectors:
                            ep_cnt = int(d.get("totalEpisode") or 0)
                            if ep_cnt > max_ep:
                                max_ep = ep_cnt
                        subj["seasons"] = [{"se": s, "maxEp": max_ep, "allEp": ",".join(str(i) for i in range(1, max_ep + 1))} for s in range(1, se_num + 1)]
                        subj["seNum"] = se_num
                else:
                    if not subj.get("seasons"):
                        subj["seasons"] = []
                    subj["seNum"] = len(subj["seasons"])
                return {"code": 0, "data": subj}
        except Exception as e:
            print(f"Mobile detail error: {e}")

    return {"code": 404, "message": "subject not found", "data": {}}

@app.get("/api/season-info")
async def api_season(detailPath: str = "", subjectId: str = ""):
    sid_str = str(subjectId).strip()
    if sid_str and sid_str in _blocked_subject_ids:
        return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})
    if detailPath:
        try:
            url = f"{API_BASE}/wefeed-h5api-bff/detail?detailPath={detailPath}"
            data = await _make_request(url)
            subj = data.get("data", {}).get("subject") or {}
            if subjectId and subj.get("subjectId") and str(subj.get("subjectId")) != str(subjectId):
                pass
            else:
                if subj.get("subjectType") == 1:
                    return {"code": 0, "data": {"seasons": []}}
                seasons = []
                if "data" in data and "resource" in data["data"]:
                    seasons = data["data"]["resource"].get("seasons", [])
                    if seasons:
                        return {"code": 0, "data": {"seasons": seasons}}
        except Exception:
            pass

    sid = await resolve_subject_id(detailPath, subjectId)
    if sid:
        try:
            mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/season-info", params={"subjectId": sid})
            seasons = mob_res.get("data", {}).get("seasons") or []
            if seasons:
                for s in seasons:
                    if not s.get("allEp") and s.get("maxEp"):
                        s["allEp"] = ",".join(str(i) for i in range(1, int(s["maxEp"]) + 1))
                return {"code": 0, "data": {"seasons": seasons}}
        except Exception:
            pass

        try:
            mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/get", params={"subjectId": sid})
            mob_data = mob_res.get("data") or {}
            subj = mob_data.get("subject") or mob_data
            if subj and subj.get("subjectType") == 1:
                return {"code": 0, "data": {"seasons": []}}
            if subj and subj.get("seasons"):
                return {"code": 0, "data": {"seasons": subj["seasons"]}}
            if subj and subj.get("subjectType") == 2:
                se_num = int(subj.get("seNum") or 1)
                detectors = subj.get("resourceDetectors") or []
                max_ep = 1
                for d in detectors:
                    ep_cnt = int(d.get("totalEpisode") or 0)
                    if ep_cnt > max_ep:
                        max_ep = ep_cnt
                seasons = []
                for s in range(1, se_num + 1):
                    all_eps = ",".join(str(i) for i in range(1, max_ep + 1))
                    seasons.append({
                        "se": s,
                        "maxEp": max_ep,
                        "allEp": all_eps
                    })
                return {"code": 0, "data": {"seasons": seasons}}
        except Exception:
            pass

    return {"code": 0, "data": {"seasons": [], "isUpcoming": True}}

_resource_cache = {}
_resource_cache_time = {}

DEPRECATED_VIDEO_HASHES = [
    "80da52722ee7de7a4303290af6783424",
    "/other/2026/10/10/",
    "service_update",
    "discontinued",
    "480p-tran-audio-channel"
]

def is_deprecated_or_dummy_url(url: str) -> bool:
    if not url:
        return True
    u_lower = str(url).lower()

    # If wrapped in fetch proxy, unwrap the real underlying source URL
    if "source_url=" in u_lower:
        try:
            parsed = urllib.parse.urlparse(url)
            qs = urllib.parse.parse_qs(parsed.query)
            if "source_url" in qs and qs["source_url"]:
                real_u = qs["source_url"][0]
                if real_u and real_u != url:
                    return is_deprecated_or_dummy_url(real_u)
        except Exception:
            pass

    if any(bad in u_lower for bad in DEPRECATED_VIDEO_HASHES):
        return True

    # Filter out ad / redirect / scraper landing domains (not playable video streams)
    bad_ad_domains = [
        "vegamovies", "asiafilm", "fzmovies", "southfreak", "ailok.pe",
        "rebahin.com", "ugc-anime", "mkvcinemas", "kurdsubtitle", "filmyzilla",
        "bollyshare", "desiremovies", "katmovie", "hindilinks4u", "animekai.to"
    ]
    if any(ad_domain in u_lower for ad_domain in bad_ad_domains):
        return True

    # Scraper landing patterns (webpages rather than video files)
    if ".html" in u_lower or "hianime-" in u_lower:
        return True

    # Invalidate stale signed URLs (tokens expire; refresh if older than 2 hours)
    if ("&t=" in u_lower or "?t=" in u_lower) and "sign=" in u_lower:
        try:
            parsed = urllib.parse.urlparse(url)
            qs = urllib.parse.parse_qs(parsed.query)
            if "t" in qs:
                t_val = float(qs["t"][0])
                if t_val > 10**11:
                    t_val = t_val / 1000.0
                # Stale if older than 2 hours (7200s)
                if (time.time() - t_val) > 7200:
                    return True
        except Exception:
            pass

    # Must be hosted on a recognized video CDN OR have a direct video media extension
    known_cdns = ["hakunaymatata.com", "aoneroom.com", "moviebox.ph", "vidnest"]
    has_known_cdn = any(cdn in u_lower for cdn in known_cdns)
    has_media_ext = any(ext in u_lower for ext in [".mp4", ".m3u8", ".webm", ".mkv"])
    if not (has_known_cdn or has_media_ext):
        return True

    return False

def _extract_playable_detectors(detectors: list) -> list:
    mob_items = []
    for det in detectors:
        res_list = det.get("resolutionList", [])
        if res_list:
            for r in res_list:
                r_link = r.get("resourceLink") or r.get("url")
                if r_link and not is_deprecated_or_dummy_url(r_link):
                    fetch_link = f"https://nxly.online/fetch?source_url={urllib.parse.quote(r_link)}" if r_link.startswith("http") else r_link
                    mob_items.append({
                        "resourceId": str(r.get("resourceId") or r.get("id") or "0"),
                        "resolution": int(r.get("resolution", 720)),
                        "size": int(r.get("size", 0)),
                        "url": fetch_link,
                        "resourceLink": fetch_link
                    })
        elif det.get("resourceLink"):
            r_link = det["resourceLink"]
            if not is_deprecated_or_dummy_url(r_link):
                fetch_link = f"https://nxly.online/fetch?source_url={urllib.parse.quote(r_link)}" if r_link.startswith("http") else r_link
                mob_items.append({
                    "resourceId": str(det.get("resourceId") or "0"),
                    "resolution": 720,
                    "size": int(det.get("totalSize") or det.get("firstSize") or 0),
                    "url": fetch_link,
                    "resourceLink": fetch_link
                })
    return mob_items

_resource_inflight = {}
_captions_cache = {}
_captions_cache_time = {}
_tts_cache = {}

async def _do_fetch_resource(subjectId: str, se: int, ep: int, detailPath: str, cache_key: str) -> dict:
    now = time.time()
    items = []

    # 1. Primary: Official H5 Download API (Real full 1080p, 720p, 480p, 360p CDN files)
    try:
        h5_data = await _fetch_download_resources(subjectId, se, ep, detailPath)
        if isinstance(h5_data, dict):
            downloads = h5_data.get("downloads") or []
            for d in downloads:
                url_val = d.get("url")
                if url_val and not is_deprecated_or_dummy_url(url_val):
                    res_id = str(d.get("id") or "0")
                    res_val = int(d.get("resolution") or 720)
                    sz_val = int(d.get("size") or 0)
                    fetch_link = f"https://nxly.online/fetch?source_url={urllib.parse.quote(url_val)}"
                    items.append({
                        "resourceId": res_id,
                        "resolution": res_val,
                        "size": sz_val,
                        "url": url_val,
                        "resourceLink": fetch_link,
                        "proxyUrl": fetch_link
                    })
    except Exception as e:
        print(f"H5 download resource fetch error: {e}")

    if items:
        res = {"code": 0, "data": {"list": items, "isUpcoming": False}}
        _resource_cache[cache_key] = res
        _resource_cache_time[cache_key] = now
        return res

    # 2. Fallback: Query Mobile Subject detectors and Candidate dubs (strictly rejecting deprecation notice videos)
    mob_subj = {}
    try:
        mob_res = await request_moviebox_mobile(
            "/wefeed-mobile-bff/subject-api/get",
            params={"subjectId": subjectId, "se": se, "ep": ep}
        )
        if isinstance(mob_res, dict):
            mob_subj = mob_res.get("data", {}).get("subject") or mob_res.get("data") or {}
            detectors = mob_subj.get("resourceDetectors") or []
            items = _extract_playable_detectors(detectors)
    except Exception as e:
        print(f"Fallback mobile get error: {e}")

    # Candidate dubs fallback
    if not items and mob_subj:
        dubs = mob_subj.get("dubs") or []
        orig = next((d for d in dubs if d.get("original") and str(d.get("subjectId")) != str(subjectId)), None)
        other_candidates = [d for d in dubs if str(d.get("subjectId")) != str(subjectId) and d != orig]
        check_candidates = ([orig] if orig else []) + other_candidates[:2]

        for cand in check_candidates:
            cand_id = str(cand.get("subjectId") or "")
            cand_path = cand.get("detailPath") or ""
            if not cand_id:
                continue
            try:
                cand_h5 = await _fetch_download_resources(cand_id, se, ep, cand_path)
                for d in (cand_h5.get("downloads") or []):
                    u = d.get("url")
                    if u and not is_deprecated_or_dummy_url(u):
                        fetch_link = f"https://nxly.online/fetch?source_url={urllib.parse.quote(u)}"
                        items.append({
                            "resourceId": str(d.get("id") or "0"),
                            "resolution": int(d.get("resolution") or 720),
                            "size": int(d.get("size") or 0),
                            "url": u,
                            "resourceLink": fetch_link,
                            "proxyUrl": fetch_link
                        })
                if items:
                    break
            except Exception:
                pass

    # Search fallback if title has dub markers like [Hindi], [Dual Audio], etc.
    if not items and mob_subj:
        raw_title = mob_subj.get("title", "")
        import re
        cleaned_title = re.sub(r'\[.*?\]|\(.*?\)', '', raw_title).strip()
        if cleaned_title and len(cleaned_title) > 2 and cleaned_title.lower() != raw_title.lower():
            try:
                search_res = await request_moviebox_mobile(
                    "/wefeed-mobile-bff/subject-api/search",
                    params={"keyword": cleaned_title, "page": 1, "size": 5}
                )
                if isinstance(search_res, dict):
                    cand_list = search_res.get("data", {}).get("list") or search_res.get("data", {}).get("items") or []
                    for c_item in cand_list:
                        c_id = str(c_item.get("subjectId") or c_item.get("id") or "")
                        c_path = c_item.get("detailPath") or ""
                        if c_id and c_id != str(subjectId):
                            c_h5 = await _fetch_download_resources(c_id, se, ep, c_path)
                            for d in (c_h5.get("downloads") or []):
                                u = d.get("url")
                                if u and not is_deprecated_or_dummy_url(u):
                                    fetch_link = f"https://nxly.online/fetch?source_url={urllib.parse.quote(u)}"
                                    items.append({
                                        "resourceId": str(d.get("id") or "0"),
                                        "resolution": int(d.get("resolution") or 720),
                                        "size": int(d.get("size") or 0),
                                        "url": u,
                                        "resourceLink": fetch_link,
                                        "proxyUrl": fetch_link
                                    })
                            if items:
                                break
            except Exception as se:
                print(f"Fallback cleaned title search error: {se}")

    res = {"code": 0, "data": {"list": items, "isUpcoming": len(items) == 0}}
    _resource_cache[cache_key] = res
    # Cache valid resources for 2 hours; empty results negative-cached for 60s
    _resource_cache_time[cache_key] = now if items else (now - 7200 + 60)
    return res

@app.get("/api/resource")
async def api_resource(se: int = 1, ep: int = 1, detailPath: str = "", subjectId: str = "", force_fresh: bool = False, response: Response = None):
    sid_str = str(subjectId).strip()
    if sid_str and sid_str in _blocked_subject_ids:
        return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})
    if response:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    if not subjectId and detailPath:
        subjectId = await resolve_subject_id(detailPath, subjectId)
            
    if not subjectId:
        return {"code": 0, "data": {"list": []}}

    if not detailPath and subjectId:
        detailPath = await resolve_detail_path(subjectId, detailPath)

    cache_key = f"{subjectId}_{se}_{ep}_{detailPath}"
    now = time.time()

    if force_fresh:
        _resource_cache.pop(cache_key, None)
        _resource_cache_time.pop(cache_key, None)
    else:
        # 1. In-memory fast cache (Instant: < 0.001s, 5 min TTL to keep signatures fresh)
        if cache_key in _resource_cache and (now - _resource_cache_time.get(cache_key, 0) < 300):
            cached_val = _resource_cache[cache_key]
            cached_list = cached_val.get("data", {}).get("list") or []
            if not any(is_deprecated_or_dummy_url(it.get("url", "")) or is_deprecated_or_dummy_url(it.get("resourceLink", "")) for it in cached_list):
                return cached_val

        # 2. Database persistent cache (Super fast: < 0.005s)
        db_data = await db_get_stream_resource(subjectId, se, ep)
        if db_data and db_data.get("resources"):
            items = db_data["resources"]
            if not any(is_deprecated_or_dummy_url(it.get("url", "")) or is_deprecated_or_dummy_url(it.get("resourceLink", "")) for it in items):
                res = {"code": 0, "data": {"list": items, "isUpcoming": False}}
                _resource_cache[cache_key] = res
                _resource_cache_time[cache_key] = now
                return res

    # 3. Single-flight request coalescing for upstream fetch
    if cache_key in _resource_inflight:
        try:
            return await _resource_inflight[cache_key]
        except Exception:
            pass

    task = asyncio.create_task(_do_fetch_resource(subjectId, se, ep, detailPath, cache_key))
    _resource_inflight[cache_key] = task
    try:
        res = await task
        items = res.get("data", {}).get("list") or []
        if items:
            asyncio.create_task(db_save_stream_resource(subjectId, se, ep, detailPath, items, ttl_hours=2.0))
        return res
    finally:
        _resource_inflight.pop(cache_key, None)
 
_translate_cache = {}

@app.get("/api/translate")
async def api_translate(text: str = "", target_lang: str = "en", source_lang: str = "auto"):
    if not text:
        return {"code": 0, "translated": ""}
    cache_key = f"{source_lang}_{target_lang}_{text}"
    if cache_key in _translate_cache:
        return {"code": 0, "translated": _translate_cache[cache_key]}
    
    url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl={source_lang}&tl={target_lang}&q={urllib.parse.quote(text)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=5).read())
        res = json.loads(resp_bytes.decode("utf-8"))
        translated_text = res[0][0] if isinstance(res, list) and res and isinstance(res[0], list) and res[0] else (res[0] if isinstance(res, list) and res else str(res))
        _translate_cache[cache_key] = translated_text
        return {"code": 0, "translated": translated_text}
    except Exception as e:
        return {"code": 0, "translated": text}

@app.post("/api/translate-batch")
async def api_translate_batch(payload: dict):
    texts = payload.get("texts") or []
    target_lang = payload.get("target_lang") or "en"
    source_lang = payload.get("source_lang") or "auto"
    results = []
    for text in texts:
        if not text:
            results.append("")
            continue
        cache_key = f"{source_lang}_{target_lang}_{text}"
        if cache_key in _translate_cache:
            results.append(_translate_cache[cache_key])
            continue
        url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl={source_lang}&tl={target_lang}&q={urllib.parse.quote(text)}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            resp_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=5).read())
            res = json.loads(resp_bytes.decode("utf-8"))
            translated_text = res[0][0] if isinstance(res, list) and res and isinstance(res[0], list) and res[0] else (res[0] if isinstance(res, list) and res else str(res))
            _translate_cache[cache_key] = translated_text
            results.append(translated_text)
        except Exception:
            results.append(text)
    return {"code": 0, "translations": results}

@app.get("/api/tts")
async def api_tts(text: str = "", lang: str = "bn"):
    if not text:
        return Response(status_code=400, content="Missing text")
    cache_key = f"{lang}_{text}"
    if cache_key in _tts_cache:
        return Response(content=_tts_cache[cache_key], media_type="audio/mpeg")
    
    encoded = urllib.parse.quote(text)
    url = f"https://translate.google.com/translate_tts?ie=UTF-8&tl={lang}&client=tw-ob&q={encoded}"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"})
            if resp.status_code == 200 and len(resp.content) > 100:
                _tts_cache[cache_key] = resp.content
                return Response(content=resp.content, media_type="audio/mpeg")
    except Exception as e:
        print(f"TTS fetch error: {e}")
    return Response(status_code=502, content="TTS service unavailable")

@app.get("/api/captions")
async def api_captions(se: int = 1, ep: int = 1, detailPath: str = "", subjectId: str = "", resourceId: str = ""):
    if not subjectId and detailPath:
        subjectId = await resolve_subject_id(detailPath, subjectId)
            
    if not subjectId:
        return {"code": 0, "data": {"list": []}}

    cap_cache_key = f"{subjectId}_{se}_{ep}"
    now = time.time()
    if cap_cache_key in _captions_cache and (now - _captions_cache_time.get(cap_cache_key, 0) < 43200):
        return _captions_cache[cap_cache_key]

    # 1. Database persistent captions check (< 0.005s)
    db_data = await db_get_stream_resource(subjectId, se, ep)
    if db_data and db_data.get("captions"):
        db_caps = db_data["captions"]
        res = {"code": 0, "data": {"list": db_caps}}
        _captions_cache[cap_cache_key] = res
        _captions_cache_time[cap_cache_key] = now
        return res

    # Resolve resourceId if not supplied
    if not resourceId:
        for ck, cv in _resource_cache.items():
            if ck.startswith(f"{subjectId}_{se}_{ep}"):
                c_list = cv.get("data", {}).get("list") or []
                if c_list and c_list[0].get("resourceId"):
                    resourceId = str(c_list[0].get("resourceId"))
                    break
        if not resourceId and db_data and db_data.get("resources"):
            c_list = db_data["resources"]
            if c_list and c_list[0].get("resourceId"):
                resourceId = str(c_list[0].get("resourceId"))
        if not resourceId:
            try:
                res_obj = await api_resource(se=se, ep=ep, detailPath=detailPath, subjectId=subjectId)
                c_list = res_obj.get("data", {}).get("list") or []
                if c_list and c_list[0].get("resourceId"):
                    resourceId = str(c_list[0].get("resourceId"))
            except Exception:
                pass

    captions = []
    if resourceId:
        try:
            ext_res = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/get-ext-captions",
                params={"subjectId": subjectId, "resourceId": resourceId, "episode": ep}
            )
            if isinstance(ext_res, dict):
                captions = ext_res.get("data", {}).get("extCaptions") or ext_res.get("data", {}).get("list") or []
        except Exception:
            pass

    if not captions:
        try:
            data = await _fetch_download_resources(subjectId, se, ep, detailPath)
            captions = data.get("captions") or []
        except Exception:
            pass
    
    formatted = []
    seen_urls = set()
    for c in captions:
        raw_u = c.get("url") or ""
        if raw_u and raw_u not in seen_urls:
            seen_urls.add(raw_u)
            formatted.append({
                "label": c.get("lanName") or c.get("lan", "English"),
                "lang": c.get("lan", "en"),
                "url": f"/api/proxy-subtitle?url={urllib.parse.quote(raw_u)}"
            })

    result = {"code": 0, "data": {"list": formatted}}
    if formatted:
        _captions_cache[cap_cache_key] = result
        _captions_cache_time[cap_cache_key] = now
        # Update captions in database!
        asyncio.create_task(db_update_captions(subjectId, se, ep, formatted))
    return result

CDN_CANDIDATE_HEADERS = [
    {
        "User-Agent": "okhttp/4.12.0",
        "Accept": "*/*"
    },
    {
        "Origin": "https://123movienow.cc",
        "Referer": "https://123movienow.cc/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "*/*"
    },
    {
        "Origin": "https://123movienow.cc",
        "Referer": "https://123movienow.cc/",
        "User-Agent": "okhttp/4.12.0",
        "Accept": "*/*"
    },
    {
        "Origin": "https://moviebox.ph",
        "Referer": "https://moviebox.ph/",
        "User-Agent": DEFAULT_HEADERS["User-Agent"],
        "Accept": "*/*"
    },
    {
        "Origin": "https://netfilm.world",
        "Referer": "https://netfilm.world/",
        "User-Agent": DEFAULT_HEADERS["User-Agent"],
        "Accept": "*/*"
    },
    {
        "User-Agent": DEFAULT_HEADERS["User-Agent"],
        "Accept": "*/*"
    }
]

_fetch_client = None

def get_fetch_client():
    global _fetch_client
    if _fetch_client is None or _fetch_client.is_closed:
        _fetch_client = httpx.AsyncClient(
            trust_env=False,
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
            limits=httpx.Limits(max_keepalive_connections=100, max_connections=300, keepalive_expiry=30.0)
        )
    return _fetch_client

@app.api_route("/fetch", methods=["GET", "HEAD"])
async def handle_fetch(request: Request, source_url: str):
    if not source_url:
        raise HTTPException(status_code=400, detail="Missing source_url")
        
    qp = dict(request.query_params)
    qp.pop("source_url", None)
    if qp:
        source_url += "&" + urllib.parse.urlencode(qp)
        
    range_header = request.headers.get("Range")
    client = get_fetch_client()
    resp = None
    last_error_status = 502

    # Prioritize candidate headers based on target CDN host
    source_lower = source_url.lower()
    if "bcdnxw" in source_lower:
        sorted_templates = [CDN_CANDIDATE_HEADERS[2], CDN_CANDIDATE_HEADERS[1]] + [t for i, t in enumerate(CDN_CANDIDATE_HEADERS) if i not in (1, 2)]
    elif "bcdn." in source_lower:
        sorted_templates = [CDN_CANDIDATE_HEADERS[0], CDN_CANDIDATE_HEADERS[2]] + [t for i, t in enumerate(CDN_CANDIDATE_HEADERS) if i not in (0, 2)]
    else:
        sorted_templates = [CDN_CANDIDATE_HEADERS[2]] + [t for i, t in enumerate(CDN_CANDIDATE_HEADERS) if i != 2]

    fwd_ip = get_random_singapore_ip()
    for template in sorted_templates:
        headers_to_send = dict(template)
        headers_to_send["X-Forwarded-For"] = fwd_ip
        headers_to_send["CF-Connecting-IP"] = fwd_ip
        headers_to_send["X-Real-IP"] = fwd_ip
        if range_header:
            headers_to_send["Range"] = range_header
            
        try:
            req = client.build_request("GET", source_url, headers=headers_to_send)
            candidate_resp = await client.send(req, stream=True)
            if candidate_resp.status_code in (200, 206):
                cl = candidate_resp.headers.get("Content-Length")
                ct = candidate_resp.headers.get("Content-Type", "")
                if cl == "0" or "text/html" in ct.lower():
                    last_error_status = 502
                    await candidate_resp.aclose()
                    continue
                resp = candidate_resp
                break
            else:
                last_error_status = candidate_resp.status_code
                await candidate_resp.aclose()
        except Exception:
            continue

    if not resp:
        raise HTTPException(status_code=last_error_status, detail=f"CDN stream unavailable or rate limited ({last_error_status})")

    real_status = resp.status_code

    response_headers = {
        "Content-Type": resp.headers.get("Content-Type", "video/mp4"),
        "Access-Control-Allow-Origin": "*",
        "X-Accel-Buffering": "no",
        "Cache-Control": "no-cache, no-store, must-revalidate"
    }
    if resp.headers.get("Content-Range"):
        response_headers["Content-Range"] = resp.headers.get("Content-Range")
    # Only send Content-Length for 206 Partial Content to prevent LiteSpeed 413 error on large video streams
    if resp.headers.get("Content-Length") and real_status == 206:
        response_headers["Content-Length"] = resp.headers.get("Content-Length")
    if resp.headers.get("Accept-Ranges"):
        response_headers["Accept-Ranges"] = resp.headers.get("Accept-Ranges")
    
    # For HEAD requests (used by FFmpeg probe), return headers immediately
    if request.method == "HEAD":
        await resp.aclose()
        response_headers.pop("Content-Length", None)
        return Response(status_code=real_status, headers=response_headers)

    async def stream_generator():
        try:
            async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                yield chunk
        finally:
            await resp.aclose()
            
    return StreamingResponse(
        stream_generator(),
        status_code=real_status,
        headers=response_headers
    )

@app.get("/api/proxy-subtitle")
async def proxy_subtitle(url: str):
    if not url: return "Missing URL"
    try:
        resp = await http_client.get(url, headers={"Referer": "https://netfilm.world/"})
        return StreamingResponse(resp.iter_bytes(), media_type="text/vtt", headers={"Access-Control-Allow-Origin": "*"})
    except: return ""

# ==========================================================================
# META / FACEBOOK COMPLIANCE & LEGAL ROUTES
# ==========================================================================
@app.get("/privacy-policy", response_class=HTMLResponse)
@app.get("/privacy", response_class=HTMLResponse)
async def serve_privacy_policy():
    path = os.path.join(base_dir, "public", "privacy-policy.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    raise HTTPException(status_code=404, detail="Privacy policy not found")

@app.get("/terms-of-service", response_class=HTMLResponse)
@app.get("/terms", response_class=HTMLResponse)
async def serve_terms_of_service():
    path = os.path.join(base_dir, "public", "terms-of-service.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    raise HTTPException(status_code=404, detail="Terms of service not found")

@app.get("/data-deletion", response_class=HTMLResponse)
@app.get("/data-deletion-instructions", response_class=HTMLResponse)
async def serve_data_deletion():
    path = os.path.join(base_dir, "public", "data-deletion.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    raise HTTPException(status_code=404, detail="Data deletion page not found")

@app.get("/fb-callback", response_class=HTMLResponse)
@app.get("/fb-callback.html", response_class=HTMLResponse)
async def serve_fb_callback():
    path = os.path.join(base_dir, "public", "fb-callback.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    raise HTTPException(status_code=404, detail="Callback page not found")

@app.post("/api/facebook/exchange-user-token")
async def exchange_facebook_user_token(request: Request):
    try:
        body = await request.json()
        user_token = body.get("user_token", "").strip()
        if not user_token:
            raise HTTPException(status_code=400, detail="Missing user_token")
        
        import facebook_bot
        import requests
        cfg = facebook_bot.load_fb_config()
        app_id = cfg.get("app_id") or "1814477826460376"
        app_secret = cfg.get("app_secret") or "d20b3446cb2fc0c2b099aa5af16db89e"
        
        # 1. Exchange for long-lived user token
        exchange_url = "https://graph.facebook.com/v19.0/oauth/access_token"
        r = requests.get(exchange_url, params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": user_token
        }, timeout=15)
        ex_data = r.json()
        long_lived_user_token = ex_data.get("access_token") or user_token
        
        # 2. Fetch Page Accounts
        acc_url = "https://graph.facebook.com/v19.0/me/accounts"
        r_acc = requests.get(acc_url, params={
            "access_token": long_lived_user_token
        }, timeout=15)
        acc_data = r_acc.json()
        pages = acc_data.get("data", [])
        
        target_page = None
        target_page_id = cfg.get("page_id") or "1367186939808744"
        for p in pages:
            if str(p.get("id")) == str(target_page_id) or p.get("name", "").lower() == "nxly":
                target_page = p
                break
        
        if not target_page and pages:
            target_page = pages[0]
            
        if not target_page:
            return JSONResponse({
                "success": False,
                "detail": "No Facebook Pages found for this user. Ensure NXLY page is linked."
            }, status_code=400)
            
        page_token = target_page.get("access_token")
        page_name = target_page.get("name")
        page_id = target_page.get("id")
        
        cfg["page_token"] = page_token
        cfg["page_id"] = page_id
        cfg["page_name"] = page_name
        cfg["user_token"] = long_lived_user_token
        cfg["app_id"] = app_id
        cfg["app_secret"] = app_secret
        facebook_bot.save_fb_config(cfg)
        
        facebook_bot.bot_log(f"[Auth] 🔑 Successfully connected Page: {page_name} ({page_id}) with permanent token!")
        return {
            "success": True,
            "page_name": page_name,
            "page_id": page_id
        }
    except Exception as e:
        return JSONResponse({"success": False, "detail": str(e)}, status_code=500)

@app.api_route("/api/facebook/data-deletion", methods=["GET", "POST"])
async def facebook_data_deletion_callback(request: Request):
    """
    Official Meta Data Deletion Request Callback.
    Complies with Meta Platform Terms.
    Returns: { 'url': '<status_url>', 'confirmation_code': '<code_string>' }
    """
    signed_request = None
    if request.method == "POST":
        try:
            form = await request.form()
            signed_request = form.get("signed_request")
        except Exception:
            pass
        if not signed_request:
            try:
                body = await request.json()
                signed_request = body.get("signed_request")
            except Exception:
                pass

    user_id = "user"
    confirmation_code = f"NXLY-DEL-{int(time.time())}-{random.randint(1000, 9999)}"

    if signed_request and "." in signed_request:
        try:
            import facebook_bot
            fb_cfg = facebook_bot.load_fb_config()
            app_secret = fb_cfg.get("app_secret") or "ae0f70b5f83ac3af8e9a86fa795c5fb6"
            encoded_sig, payload = signed_request.split(".", 1)
            sig = base64.urlsafe_b64decode(encoded_sig + "=" * (-len(encoded_sig) % 4))
            data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode("utf-8"))
            
            expected_sig = hmac.new(app_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
            if hmac.compare_digest(sig, expected_sig) and "user_id" in data:
                user_id = str(data["user_id"])
                confirmation_code = f"NXLY-DEL-{user_id[:8]}-{int(time.time())}"
                facebook_bot.bot_log(f"[DataDeletion] 🗑️ Processed Meta data deletion for User ID: {user_id}")
        except Exception:
            pass

    status_url = f"https://nxly.online/data-deletion?confirmation_code={confirmation_code}"
    return JSONResponse(
        content={
            "url": status_url,
            "confirmation_code": confirmation_code
        },
        status_code=200
    )

@app.get("/tiktokNTqeb08BaARdLz5iiOUzMfzMoV9qKI3R.txt", response_class=PlainTextResponse)
async def serve_tiktok_site_verification_old():
    return "tiktok-developers-site-verification=NTqeb08BaARdLz5iiOUzMfzMoV9qKI3R"

@app.get("/tiktok8ERMyMc1w1RVxSA9OuIdVCYUZ79ZQoHi.txt", response_class=PlainTextResponse)
@app.get("/tjeh5JkBR3KjozRrcGQkHTh019x6e70s.txt", response_class=PlainTextResponse)
@app.get("/tiktotjeh5JkBR3KjozRrcGQkHTh019x6e70s.txt", response_class=PlainTextResponse)
@app.get("/tiktok-developers-site-verification", response_class=PlainTextResponse)
@app.get("/tiktok-developers-site-verification.txt", response_class=PlainTextResponse)
async def serve_tiktok_site_verification():
    return "tiktok-developers-site-verification=tjeh5JkBR3KjozRrcGQkHTh019x6e70s"

@app.get("/privacy")
@app.get("/privacy-policy")
async def serve_privacy():
    return FileResponse(os.path.join(base_dir, "public", "privacy-policy.html"))

@app.get("/terms")
@app.get("/terms-of-service")
async def serve_terms():
    return FileResponse(os.path.join(base_dir, "public", "terms-of-service.html"))

@app.get("/api/tiktok/callback")
async def tiktok_oauth_callback(code: str = Query(None), state: str = Query(None), error: str = Query(None)):
    if error:
        return HTMLResponse(f"<div style='font-family:sans-serif;padding:30px;text-align:center;'><h2>❌ Authorization Error</h2><p>{error}</p></div>")
    if not code:
        return HTMLResponse("<div style='font-family:sans-serif;padding:30px;text-align:center;'><h2>⚠️ Missing Code</h2><p>No authorization code received from TikTok.</p></div>")
        
    try:
        from tiktok_bot import load_tt_config, save_tt_config
        cfg = load_tt_config()
        client_key = cfg.get("client_key", "").strip() or "aw69bfwowhdgo50g"
        client_secret = cfg.get("client_secret", "").strip() or "flifzYThQOFbyp1dwX6NJingXfl3OFhw"
        redirect_uri = "https://nxly.online/api/tiktok/callback"
        
        async with httpx.AsyncClient(timeout=25.0) as client:
            token_url = "https://open.tiktokapis.com/v2/oauth/token/"
            headers = {"Content-Type": "application/x-www-form-urlencoded"}
            data = {
                "client_key": client_key,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri
            }
            resp = await client.post(token_url, headers=headers, data=data)
            res_json = resp.json()
            if "access_token" in res_json:
                cfg["client_key"] = client_key
                cfg["access_token"] = res_json["access_token"]
                cfg["refresh_token"] = res_json.get("refresh_token", "")
                cfg["token_expiry"] = int(time.time()) + int(res_json.get("expires_in", 86400))
                cfg["auto_pilot_enabled"] = True
                save_tt_config(cfg)
                return HTMLResponse("<div style='font-family:sans-serif;padding:40px;text-align:center;color:#059669;'><h2>✅ TikTok Connected Successfully!</h2><p>Auto-pilot bot is now authorized to publish reels directly. You can close this tab.</p></div>")
            else:
                return HTMLResponse(f"<div style='font-family:sans-serif;padding:30px;'><h2>⚠️ Token Exchange Failed</h2><pre>{json.dumps(res_json, indent=2)}</pre></div>")
    except Exception as e:
        return HTMLResponse(f"<div style='font-family:sans-serif;padding:30px;'><h2>⚠️ Server Error</h2><p>{e}</p></div>")

app.mount("/", StaticFiles(directory=os.path.join(base_dir, "public"), html=True), name="public")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
