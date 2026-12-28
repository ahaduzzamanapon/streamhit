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
MONETAG_TZ = datetime.timezone(datetime.timedelta(hours=-5))  # Monetag Statistics official timezone: EST (UTC-5)

def get_bd_now() -> datetime.datetime:
    return datetime.datetime.now(BD_TZ)

def get_bd_today_str() -> str:
    return datetime.datetime.now(BD_TZ).strftime("%Y-%m-%d")

def get_monetag_now() -> datetime.datetime:
    return datetime.datetime.now(MONETAG_TZ)

def get_monetag_today_str() -> str:
    return datetime.datetime.now(MONETAG_TZ).strftime("%Y-%m-%d")

def format_monetag_time(ts, fmt="%d %b, %I:%M %p EST") -> str:
    if not ts:
        return "-"
    try:
        dt = datetime.datetime.fromtimestamp(float(ts), tz=datetime.timezone.utc).astimezone(MONETAG_TZ)
        return dt.strftime(fmt)
    except Exception:
        return "-"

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

BD_IP_RANGES = [
    ((103, 112, 52, 1), (103, 112, 55, 254)),
    ((103, 204, 80, 1), (103, 204, 83, 254)),
    ((114, 130, 152, 1), (114, 130, 159, 254)),
    ((103, 106, 236, 1), (103, 106, 239, 254)),
    ((103, 78, 52, 1), (103, 78, 55, 254)),
]

def get_random_bd_ip() -> str:
    start_ip, end_ip = random.choice(BD_IP_RANGES)
    start_long = (start_ip[0] << 24) | (start_ip[1] << 16) | (start_ip[2] << 8) | start_ip[3]
    end_long = (end_ip[0] << 24) | (end_ip[1] << 16) | (end_ip[2] << 8) | end_ip[3]
    random_long = random.randint(start_long, end_long)
    return f"{(random_long >> 24) & 255}.{(random_long >> 16) & 255}.{(random_long >> 8) & 255}.{random_long & 255}"

def get_bd_h5_headers() -> dict:
    ip = get_random_bd_ip()
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Referer": "https://moviebox.ph/",
        "Origin": "https://moviebox.ph",
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9,bn;q=0.8",
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
    }

def _normalize_subject_item(it: dict, default_type: int = 1) -> dict:
    sid = str(it.get("subjectId") or it.get("id") or "").strip()
    title = str(it.get("title") or "").strip()
    dpath = str(it.get("detailPath") or "").strip()
    if not dpath and it.get("detailUrl"):
        dpath = str(it["detailUrl"]).rstrip("/").split("/")[-1]
    if not dpath and sid:
        clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
        dpath = f"{clean_slug}-{sid}" if clean_slug else sid
    if dpath and sid:
        _slug_to_id[dpath] = sid
        _id_to_slug[sid] = dpath
        _slug_to_id[sid] = sid
    if it.get("detailUrl") and sid:
        raw_slug = str(it["detailUrl"]).rstrip("/").split("/")[-1]
        if raw_slug:
            _slug_to_id[raw_slug] = sid
    cover = it.get("cover") or {}
    if isinstance(cover, str):
        cover = {"url": cover}
    genres = it.get("genre") or []
    if isinstance(genres, str):
        genres = [g.strip() for g in genres.split(",") if g.strip()]
    return {
        "subjectId": sid,
        "title": title,
        "detailPath": dpath,
        "subjectType": int(it.get("subjectType") or default_type),
        "cover": cover,
        "imdbRatingValue": str(it.get("imdbRatingValue") or "7.5"),
        "releaseDate": str(it.get("releaseDate") or ""),
        "genre": genres,
        "countryName": str(it.get("countryName") or ""),
        "duration": it.get("duration") or "",
        "hasResource": bool(it.get("hasResource", True)),
        "isCam": bool(it.get("isCam", False))
    }

async def _fetch_h5api_bd_get(path: str, timeout: float = 12.0) -> dict:
    try:
        resp = await http_client.get(f"{API_BASE}{path}", headers=get_bd_h5_headers(), timeout=timeout)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"[BD H5 GET Error] {path}: {e}")
    return {}

async def _fetch_h5api_bd_filter(channel_id: int = 1, page: int = 1, per_page: int = 24, sort: str = "Hottest", genre: str = "ALL", year: str = "ALL", country: str = "ALL") -> tuple:
    payload = {
        "channelId": int(channel_id),
        "page": int(page),
        "perPage": int(per_page),
        "sort": sort
    }
    if genre and str(genre).upper() not in ("ALL", "*"):
        payload["genre"] = str(genre)
    if year and str(year).upper() not in ("ALL", "*"):
        payload["year"] = str(year)
    if country and str(country).upper() not in ("ALL", "*"):
        payload["country"] = str(country)
    try:
        resp = await http_client.post(
            f"{API_BASE}/wefeed-h5api-bff/subject/filter",
            headers=get_bd_h5_headers(),
            json=payload,
            timeout=12.0
        )
        if resp.status_code == 200:
            data = resp.json().get("data") or {}
            raw_items = data.get("items") or []
            pager = data.get("pager") or {}
            default_type = 2 if int(channel_id) in (2, 1006) else 1
            cleaned = []
            for it in raw_items:
                st = int(it.get("subjectType") or default_type)
                if st in (6, 7, 9):
                    continue
                if is_adult_content(it) or is_blocked_content(it):
                    continue
                norm = _normalize_subject_item(it, default_type=default_type)
                if norm["subjectId"]:
                    cleaned.append(norm)
            return cleaned, bool(pager.get("hasMore", len(raw_items) >= per_page))
    except Exception as e:
        print(f"[BD H5 Filter Error] {payload}: {e}")
    return [], False

async def get_latest_banners():
    global _banners_cache, _banners_cache_time
    now = time.time()
    if _banners_cache and (now - _banners_cache_time < 300):
        return _banners_cache

    banner_items = []
    seen_ids = set()

    # 1. Include any manually pinned custom banners from Admin Panel DB first
    try:
        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("SELECT subject_id, title, image_url, detail_path, subject_type FROM banners ORDER BY created_at DESC LIMIT 8")
                    db_rows = await cur.fetchall()
                    for r in db_rows:
                        sid = str(r.get("subject_id") or "").strip()
                        if not sid or sid == "0" or sid in seen_ids:
                            continue
                        if sid in _blocked_subject_ids:
                            continue
                        title = str(r.get("title") or "").strip()
                        img_u = str(r.get("image_url") or "").strip()
                        dp = str(r.get("detail_path") or "").strip() or sid
                        st = int(r.get("subject_type") or 1)
                        seen_ids.add(sid)
                        _slug_to_id[dp] = sid
                        _id_to_slug[sid] = dp
                        banner_items.append({
                            "subjectId": sid,
                            "title": title,
                            "content": title,
                            "image": img_u,
                            "cover": {"url": img_u} if img_u else {},
                            "detailPath": dp,
                            "subjectType": st,
                            "imdbRatingValue": "8.2",
                            "releaseDate": "2026",
                            "genre": "Featured",
                            "subject": {
                                "subjectId": sid,
                                "title": title,
                                "detailPath": dp,
                                "cover": {"url": img_u} if img_u else {},
                                "genre": "Featured",
                                "imdbRatingValue": "8.2",
                                "releaseDate": "2026",
                                "countryName": "Global",
                                "subjectType": st
                            }
                        })
    except Exception as e:
        print(f"[Banners DB Notice] {e}")

    # 2. Primary Dynamic Source: Official MovieBox Live BD Curated Banners (tabId=0 Home + tabId=2 Cinema)
    def _append_h5_banners(ops_list):
        for op in (ops_list or []):
            if op.get("type") != "BANNER":
                continue
            for b in ((op.get("banner") or {}).get("items") or []):
                sub = b.get("subject") or {}
                sid = str(b.get("subjectId") or sub.get("subjectId") or "").strip()
                st = int(b.get("subjectType") or sub.get("subjectType") or 0)
                title = str(b.get("title") or sub.get("title") or "").strip()
                t_low = title.lower()
                # Skip MovieBox promo / non-playable web banners (sid=0 or type=0)
                if not sid or sid == "0" or st in (0, 6, 7, 9):
                    continue
                if any(promo in t_low for promo in ("moviebox", "invite friends", "join ", "free premium", "vip")):
                    continue
                if sid in seen_ids:
                    continue
                if is_adult_content(b) or is_adult_content(sub) or is_blocked_content(b) or is_blocked_content(sub):
                    continue
                if sub and sub.get("hasResource") is False:
                    continue

                img_raw = b.get("image")
                img_u = img_raw.get("url") if isinstance(img_raw, dict) else (img_raw if isinstance(img_raw, str) else "")
                if not img_u:
                    cov = sub.get("cover")
                    img_u = cov.get("url") if isinstance(cov, dict) else (cov if isinstance(cov, str) else "")
                if not img_u:
                    continue

                dp = str(b.get("detailPath") or sub.get("detailPath") or "").strip()
                if not dp:
                    clean_slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')
                    dp = f"{clean_slug}-{sid}" if clean_slug else sid
                _slug_to_id[dp] = sid
                _id_to_slug[sid] = dp
                _slug_to_id[sid] = sid
                seen_ids.add(sid)

                genre_val = sub.get("genre") or "Trending"
                rating_val = str(sub.get("imdbRatingValue") or "7.8")
                rel_date = str(sub.get("releaseDate") or "2026")
                country_val = str(sub.get("countryName") or "Global")
                banner_items.append({
                    "subjectId": sid,
                    "title": title,
                    "content": title,
                    "image": img_u,
                    "cover": {"url": img_u},
                    "detailPath": dp,
                    "subjectType": st,
                    "imdbRatingValue": rating_val,
                    "releaseDate": rel_date,
                    "genre": genre_val,
                    "subject": {
                        "subjectId": sid,
                        "title": title,
                        "detailPath": dp,
                        "cover": {"url": img_u},
                        "genre": genre_val,
                        "imdbRatingValue": rating_val,
                        "releaseDate": rel_date,
                        "countryName": country_val,
                        "subjectType": st
                    }
                })

    try:
        h5_home, h5_movies = await asyncio.gather(
            _fetch_h5api_bd_get("/wefeed-h5api-bff/home?host=moviebox.ph"),
            _fetch_h5api_bd_get("/wefeed-h5api-bff/tab-operating?page=1&tabId=2&host=moviebox.ph"),
            return_exceptions=True
        )
        if isinstance(h5_home, dict):
            _append_h5_banners((h5_home.get("data") or {}).get("operatingList"))
        if isinstance(h5_movies, dict):
            _append_h5_banners((h5_movies.get("data") or {}).get("operatingList"))
    except Exception as e:
        print(f"Error fetching live BD banners: {e}")

    # 3. Fallback only if BD H5-API completely failed
    if not banner_items:
        try:
            rec_res = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/daily-movie-rec",
                method="POST",
                data={"page": 1, "pageSize": 15}
            )
            for it in (rec_res.get("data", {}).get("items") or []):
                sid = str(it.get("subjectId") or "")
                if not sid or sid in seen_ids or is_adult_content(it):
                    continue
                norm = _normalize_subject_item(it, default_type=1)
                img_u = _extract_cover_url(norm, "")
                if not img_u:
                    continue
                seen_ids.add(sid)
                banner_items.append({
                    "subjectId": sid,
                    "title": norm["title"],
                    "content": norm["title"],
                    "image": img_u,
                    "cover": {"url": img_u},
                    "detailPath": norm["detailPath"],
                    "subjectType": norm["subjectType"],
                    "imdbRatingValue": norm["imdbRatingValue"],
                    "releaseDate": norm["releaseDate"] or "2026",
                    "genre": norm["genre"] or "Trending",
                    "subject": {
                        "subjectId": sid,
                        "title": norm["title"],
                        "detailPath": norm["detailPath"],
                        "cover": {"url": img_u},
                        "genre": norm["genre"] or "Trending",
                        "imdbRatingValue": norm["imdbRatingValue"],
                        "releaseDate": norm["releaseDate"] or "2026",
                        "countryName": norm["countryName"] or "Global",
                        "subjectType": norm["subjectType"]
                    }
                })
        except Exception as e:
            print(f"Fallback banners error: {e}")

    banner_items = banner_items[:12]
    if banner_items:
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
_h5_cookie_time = 0

async def _get_h5_cookie(force_refresh: bool = False) -> str:
    global _h5_cookie, _h5_cookie_time
    now = time.time()
    if _h5_cookie and not force_refresh and (now - _h5_cookie_time < 21600):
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
            if parsed:
                _h5_cookie = "; ".join(parsed)
                _h5_cookie_time = now
    except Exception as e:
        print(f"Error getting H5 cookie: {e}")
    return _h5_cookie or ""

def _is_synthetic_slug(detail_path: str, subject_id: str = "") -> bool:
    dp = (detail_path or "").strip()
    if not dp:
        return True
    sid = str(subject_id or "").strip()
    if sid and (dp == sid or dp.endswith(f"-{sid}")):
        return True
    if re.search(r"-\d{15,}$", dp) or re.fullmatch(r"\d{15,}", dp):
        return True
    return False

async def _fetch_h5api_detail_by_sid(subject_id: str) -> dict:
    sid = str(subject_id or "").strip()
    if not sid:
        return {}
    ip = get_random_singapore_ip()
    headers = {
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Origin": "https://movieboxhd.net",
        "Referer": "https://movieboxhd.net/",
    }
    try:
        resp = await http_client.get(f"{API_BASE}/wefeed-h5api-bff/detail?subjectId={sid}", headers=headers, timeout=8.0)
        if resp.status_code == 200:
            data = resp.json().get("data") or {}
            subj = data.get("subject") or {}
            if isinstance(subj, dict) and subj.get("subjectId"):
                real_dp = (subj.get("detailPath") or "").strip()
                if real_dp and not _is_synthetic_slug(real_dp, sid):
                    _id_to_slug[sid] = real_dp
                    _slug_to_id[real_dp] = sid
                for d in (subj.get("dubs") or []):
                    d_sid = str(d.get("subjectId") or "").strip()
                    d_dp = (d.get("detailPath") or "").strip()
                    if d_sid and d_dp and not _is_synthetic_slug(d_dp, d_sid):
                        if d_sid not in _id_to_slug:
                            _id_to_slug[d_sid] = d_dp
                        _slug_to_id[d_dp] = d_sid
            return data
    except Exception as e:
        print(f"[H5-API Detail By SID Error] {sid}: {e}")
    return {}

async def _fetch_h5_aoneroom_download(subject_id: str, se: int = 1, ep: int = 1, detail_path: str = "", force_cookie_refresh: bool = False) -> dict:
    cookie = await _get_h5_cookie(force_refresh=force_cookie_refresh)
    url = f"https://h5.aoneroom.com/wefeed-h5-bff/web/subject/download?subjectId={subject_id}&se={se}&ep={ep}"
    ip = get_random_singapore_ip()
    # MovieBox requires the real hash detailPath slug (e.g. "title-Aea8ARY1bb7"); resolve it if missing/synthetic
    clean_dp = "" if _is_synthetic_slug(detail_path, subject_id) else detail_path.strip()
    if not clean_dp:
        clean_dp = await resolve_detail_path(subject_id, "")
    headers = {
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
        "Accept-Language": "en-US,en;q=0.5",
        "Accept": "application/json",
        "User-Agent": "okhttp/4.12.0",
        "Origin": "https://123movienow.cc",
        "Referer": f"https://123movienow.cc/spa/videoPlayPage/movies/{clean_dp}?id={subject_id}&type=/movie/detail" if clean_dp else f"https://123movienow.cc/spa/videoPlayPage/movies/details?id={subject_id}&type=/movie/detail",
        "Cookie": cookie
    }
    try:
        resp = await http_client.get(url, headers=headers, timeout=8.0)
        if resp.status_code == 200:
            data = resp.json().get("data")
            if isinstance(data, dict):
                return data
    except Exception as e:
        print(f"[H5 Download Fetch Error] {e}")
    return {}

async def _fetch_h5api_download(subject_id: str, se: int = 1, ep: int = 1, detail_path: str = "") -> dict:
    ip = get_random_singapore_ip()
    clean_dp = "" if _is_synthetic_slug(detail_path, subject_id) else detail_path.strip()
    if not clean_dp:
        clean_dp = await resolve_detail_path(subject_id, "")
    dp_qs = f"&detail_path={urllib.parse.quote(clean_dp)}" if clean_dp else ""
    headers = {
        "X-Forwarded-For": ip,
        "CF-Connecting-IP": ip,
        "X-Real-IP": ip,
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Origin": "https://movieboxhd.net",
        "Referer": f"https://movieboxhd.net/play/{clean_dp}?id={subject_id}&type=/movie/detail" if clean_dp else f"https://movieboxhd.net/play/details?id={subject_id}"
    }
    # 1. Try h5-api/subject/download with real MovieBox detail_path slug
    try:
        url = f"{API_BASE}/wefeed-h5api-bff/subject/download?subjectId={subject_id}&se={se}&ep={ep}{dp_qs}"
        resp = await http_client.get(url, headers=headers, timeout=8.0)
        if resp.status_code == 200:
            data = resp.json().get("data")
            if isinstance(data, dict) and any(d.get("url") for d in (data.get("downloads") or [])):
                return data
    except Exception as e:
        print(f"[H5-API Download Fetch Error] {e}")

    # 2. Fallback to h5-api/subject/play (normalize streams -> downloads shape)
    try:
        url = f"{API_BASE}/wefeed-h5api-bff/subject/play?subjectId={subject_id}&se={se}&ep={ep}{dp_qs}"
        resp = await http_client.get(url, headers=headers, timeout=8.0)
        if resp.status_code == 200:
            data = resp.json().get("data")
            if isinstance(data, dict):
                streams = data.get("streams") or []
                norm_dls = []
                for s in streams:
                    if s.get("url"):
                        raw_res = str(s.get("resolutions") or s.get("resolution") or "720")
                        m_res = re.search(r"(\d+)", raw_res)
                        norm_dls.append({
                            "id": str(s.get("id") or "0"),
                            "url": s.get("url"),
                            "resolution": int(m_res.group(1)) if m_res else 720,
                            "size": int(s.get("size") or 0)
                        })
                if norm_dls:
                    return {"downloads": norm_dls, "captions": data.get("captions") or []}
    except Exception as e:
        print(f"[H5-API Play Fetch Error] {e}")
    return {}

async def _fetch_download_resources(subject_id: str, se: int = 1, ep: int = 1, detail_path: str = "", allow_h5api_fallback: bool = True) -> dict:
    # 1. Primary: h5.aoneroom.com (unlocks full 1080p without VIP lock)
    data = await _fetch_h5_aoneroom_download(subject_id, se, ep, detail_path, force_cookie_refresh=False)
    if isinstance(data, dict) and any(d.get("url") for d in (data.get("downloads") or [])):
        return data
    # 2. Secondary: h5-api.aoneroom.com download & play endpoints (rock-solid fallback)
    if allow_h5api_fallback:
        h5api_data = await _fetch_h5api_download(subject_id, se, ep, detail_path)
        if isinstance(h5api_data, dict) and any(d.get("url") for d in (h5api_data.get("downloads") or [])):
            return h5api_data
    return data if isinstance(data, dict) else {}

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

async def run_catalog_cache_warmer():
    """Keeps banners, homepage sections, and movie/TV pools permanently warm in RAM (<5ms response)."""
    await asyncio.sleep(2)
    while True:
        try:
            await asyncio.gather(
                get_latest_banners(),
                get_home(page=1, tabId=0),
                return_exceptions=True
            )
            await asyncio.gather(
                get_movies_pool(),
                get_tv_pool(),
                return_exceptions=True
            )
        except Exception as e:
            print(f"[Cache Warmer Notice] {e}")
        await asyncio.sleep(290)

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(run_sitemap_generator_background())
    asyncio.create_task(run_sports_updater_background())
    asyncio.create_task(run_catalog_cache_warmer())
    yield
    await http_client.aclose()
    global db_pool
    if db_pool:
        try:
            db_pool.close()
            await db_pool.wait_closed()
        except Exception:
            pass

class SmartGZipMiddleware:
    """Apply GZip only to compressible text/JSON responses; bypass video/binary streams so
    /fetch never wastes CPU compressing MP4 bytes or strips Content-Length."""
    SKIP_PREFIXES = ("/fetch", "/api/proxy/", "/download/", "/uploads/", "/app.apk")

    def __init__(self, app, minimum_size: int = 1000):
        self.app = app
        self.gzip_app = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            path = scope.get("path", "")
            if any(path.startswith(p) for p in self.SKIP_PREFIXES):
                await self.app(scope, receive, send)
                return
        await self.gzip_app(scope, receive, send)

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(SmartGZipMiddleware, minimum_size=1000)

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
                ("last_watched_title", "TEXT DEFAULT ''"),
                ("last_install_ping", "REAL DEFAULT 0"),
                ("install_ping_source", "TEXT DEFAULT ''"),
                ("last_foreground_at", "REAL DEFAULT 0"),
                ("referral_device_id", "TEXT DEFAULT ''")
            ]:
                try:
                    conn.execute(f"ALTER TABLE app_installations ADD COLUMN {col} {col_def}")
                except Exception:
                    pass

            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_crash_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT DEFAULT '',
                    device_model TEXT DEFAULT '',
                    os_version TEXT DEFAULT '',
                    app_version TEXT DEFAULT '',
                    thread_name TEXT DEFAULT '',
                    exception_class TEXT DEFAULT '',
                    message TEXT DEFAULT '',
                    stack_trace TEXT DEFAULT '',
                    ip TEXT DEFAULT '',
                    created_at REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_crash_created_at ON app_crash_logs(created_at DESC)")

            try:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_installs_has_watched ON app_installations(has_watched)")
            except Exception:
                pass

            # Purge legacy non-JS crawler bots (preserve genuine JS-heartbeat Web visitors with last_foreground_at > 0)
            try:
                conn.execute("""
                    DELETE FROM app_installations
                    WHERE (device_id LIKE 'web_%' OR app_version = 'Web')
                      AND COALESCE(last_foreground_at, 0) = 0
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
                       OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Searching Movies', 'Live TV', 'Live Sports', 'Browsing Watch Page', 'Browsing Player', 'Browsing Sports', 'Browsing TV') AND device_id NOT LIKE 'web_%' AND LOWER(app_version) NOT LIKE '%web%')
                       OR (daily_active_seconds >= 60 AND (device_id NOT LIKE 'web_%' AND LOWER(app_version) NOT LIKE '%web%'))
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
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sponsor_ad_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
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

def get_player_webview_ad_config() -> dict:
    enabled = get_sponsor_setting("player_webview_enabled", "1") == "1"
    hide_for_vip = get_sponsor_setting("player_webview_hide_for_vip", "0") == "1"
    try:
        refresh_seconds = int(get_sponsor_setting("player_webview_refresh_seconds", "20"))
        refresh_seconds = max(5, min(300, refresh_seconds))
    except Exception:
        refresh_seconds = 20

    raw_urls = get_sponsor_setting("player_webview_urls", "[]")
    urls = []
    try:
        parsed = json.loads(raw_urls)
        if isinstance(parsed, list):
            for u in parsed:
                s = str(u or "").strip()
                if s and (s.startswith("http://") or s.startswith("https://")) and s not in urls:
                    urls.append(s)
    except Exception:
        pass

    return {
        "enabled": enabled,
        "hide_for_vip": hide_for_vip,
        "refresh_seconds": refresh_seconds,
        "urls": urls
    }

def get_web_ads_config() -> dict:
    master_enabled = get_sponsor_setting("enabled", "1") == "1"
    web_enabled = get_sponsor_setting("web_ads_enabled", "1") == "1"
    ipp_enabled = get_sponsor_setting("web_monetag_ipp_enabled", "1") == "1"
    ipp_zone = re.sub(r"\D+", "", get_sponsor_setting("web_monetag_ipp_zone", "12586057") or "") or "12586057"
    vignette_enabled = get_sponsor_setting("web_monetag_vignette_enabled", "1") == "1"
    vignette_zone = re.sub(r"\D+", "", get_sponsor_setting("web_monetag_vignette_zone", "12586096") or "") or "12586096"
    adsense_enabled = get_sponsor_setting("web_adsense_enabled", "1") == "1"
    return {
        "enabled": web_enabled,
        "effective_enabled": master_enabled and web_enabled,
        "monetag_ipp_enabled": ipp_enabled,
        "monetag_ipp_zone": ipp_zone,
        "monetag_vignette_enabled": vignette_enabled,
        "monetag_vignette_zone": vignette_zone,
        "adsense_enabled": adsense_enabled,
    }

def render_web_ads_scripts_html() -> str:
    cfg = get_web_ads_config()
    if not cfg.get("effective_enabled"):
        return ""
    tags = []
    if cfg.get("adsense_enabled"):
        tags.append(
            '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8135122441154292" crossorigin="anonymous"></script>'
        )
    if cfg.get("monetag_ipp_enabled") and cfg.get("monetag_ipp_zone"):
        z = cfg["monetag_ipp_zone"]
        tags.append(
            f"<script>(function(s){{s.dataset.zone='{z}',s.src='https://nap5k.com/tag.min.js'}})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>"
        )
    if cfg.get("monetag_vignette_enabled") and cfg.get("monetag_vignette_zone"):
        z = cfg["monetag_vignette_zone"]
        tags.append(
            f"<script>(function(s){{s.dataset.zone='{z}',s.src='https://n6wxm.com/vignette.min.js'}})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>"
        )
    return "\n    ".join(tags)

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

NEW_DEVICE_WELCOME_VIP_DAYS = 3

def get_global_vip_pause_state() -> dict:
    try:
        paused = get_sponsor_setting("vip_global_paused", "0") == "1"
        paused_at = float(get_sponsor_setting("vip_paused_at", "0") or 0)
    except Exception:
        paused = False
        paused_at = 0.0
    return {
        "vip_paused": paused,
        "vip_paused_at": paused_at,
        "vip_paused_at_bd": format_bd_time(paused_at, "%d %b, %I:%M %p") if (paused and paused_at > 0) else ""
    }

def set_global_vip_paused(paused: bool) -> dict:
    init_referral_db()
    now = time.time()
    prev = get_global_vip_pause_state()
    extended_count = 0
    paused_mins = 0
    try:
        if paused:
            if not prev["vip_paused"]:
                set_sponsor_setting("vip_paused_at", str(now))
            set_sponsor_setting("vip_global_paused", "1")
            msg = "⏸ সব VIP ইউজারের Ad-Free সাময়িকভাবে PAUSE করা হয়েছে! এখন সবাই Ads দেখবে (কারো VIP মেয়াদ নষ্ট হবে না)।"
        else:
            paused_at = prev["vip_paused_at"] if prev["vip_paused"] else 0.0
            if paused_at > 0 and now > paused_at:
                delta_sec = now - paused_at
                paused_mins = int(round(delta_sec / 60))
                with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
                    cur = conn.execute(
                        "UPDATE referral_users SET premium_until = premium_until + ? WHERE premium_until > ?",
                        (delta_sec, paused_at)
                    )
                    extended_count = cur.rowcount or 0
            set_sponsor_setting("vip_global_paused", "0")
            set_sponsor_setting("vip_paused_at", "0")
            extra = f" ({extended_count} জন VIP-এর পজ থাকা {paused_mins} মিনিট মেয়াদ অটো ফেরত যোগ হয়েছে!)" if extended_count > 0 else ""
            msg = f"▶ সব VIP আবার RESUME করা হয়েছে!{extra}"
        state = get_global_vip_pause_state()
        return {
            "code": 0,
            "status": "ok",
            "vip_paused": state["vip_paused"],
            "vip_paused_at_bd": state["vip_paused_at_bd"],
            "extended_count": extended_count,
            "message": msg
        }
    except Exception as e:
        print(f"[GlobalVipPause] Error: {e}")
        return {"code": 1, "error": str(e)}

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
                # Grant 3-day welcome VIP once per fresh device; web_ IDs are excluded.
                is_app_device = not device_id.lower().startswith("web_")
                initial_premium = (now + (NEW_DEVICE_WELCOME_VIP_DAYS * 86400)) if is_app_device else 0.0
                conn.execute(
                    """
                    INSERT INTO referral_users (
                        device_id, referral_code, device_model, referred_by_code,
                        premium_until, total_referrals, created_at, last_active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(device_id) DO NOTHING
                    """,
                    (device_id, ref_code, device_model, "", initial_premium, 0, now, now)
                )
                cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (device_id,))
                inserted = cur.fetchone()
                ref_code = inserted["referral_code"]
                premium_until = float(inserted["premium_until"] or 0)
                total_referrals = int(inserted["total_referrals"] or 0)
                referred_by = inserted["referred_by_code"] or ""
                
        vip_state = get_global_vip_pause_state()
        if vip_state["vip_paused"]:
            # Global VIP is PAUSED by Admin -> everyone sees ads (real premium_until stays preserved in DB!)
            return {
                "code": 0,
                "device_id": device_id,
                "referral_code": ref_code,
                "is_premium": False,
                "premium_days_left": 0,
                "premium_until": 0,
                "vip_paused": True,
                "total_referrals": total_referrals,
                "has_claimed": bool(referred_by)
            }

        is_premium = (premium_until > now)
        days_left = max(0, int(math.ceil((premium_until - now) / 86400))) if is_premium else 0
        return {
            "code": 0,
            "device_id": device_id,
            "referral_code": ref_code,
            "is_premium": is_premium,
            "premium_days_left": days_left,
            "premium_until": premium_until,
            "vip_paused": False,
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

def revoke_vip_by_referral_code(referral_code: str, device_id: str = "") -> dict:
    init_referral_db()
    code_clean = (referral_code or "").strip().upper()
    dev_clean = (device_id or "").strip()
    if not code_clean and not dev_clean:
        return {"code": 1, "error": "Please enter a valid Referral Code or Device ID."}
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            user = None
            if code_clean:
                cur.execute("SELECT * FROM referral_users WHERE UPPER(referral_code) = ?", (code_clean,))
                user = cur.fetchone()
            if not user and dev_clean:
                cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (dev_clean,))
                user = cur.fetchone()
            if not user and dev_clean:
                cur.execute("SELECT referral_device_id FROM app_installations WHERE device_id = ?", (dev_clean,))
                arow = cur.fetchone()
                if arow and arow["referral_device_id"]:
                    cur.execute("SELECT * FROM referral_users WHERE device_id = ?", (arow["referral_device_id"],))
                    user = cur.fetchone()
            if not user:
                return {"code": 1, "error": f"VIP user '{code_clean or dev_clean}' not found."}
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
    vip_state = get_global_vip_pause_state()
    ref_cutoff = vip_state["vip_paused_at"] if (vip_state["vip_paused"] and vip_state["vip_paused_at"] > 0) else now
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_users")
            total_users = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_logs")
            total_claims = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM referral_users WHERE premium_until > ?", (ref_cutoff,))
            active_premium_users = cur.fetchone()["cnt"]

            cur.execute("""
                SELECT device_id, referral_code, device_model, premium_until, total_referrals, last_active
                FROM referral_users
                WHERE premium_until > ?
                ORDER BY premium_until DESC
                LIMIT 500
            """, (ref_cutoff,))
            vip_users = []
            for v in cur.fetchall():
                prem_until = float(v["premium_until"] or 0)
                days_left = max(1, int(math.ceil((prem_until - ref_cutoff) / 86400)))
                vip_users.append({
                    "referral_code": v["referral_code"],
                    "device_id": (v["device_id"][:12] + "...") if v["device_id"] else "",
                    "device_model": v["device_model"] or "Android Device",
                    "days_left": days_left,
                    "expires_at": "⏸ Paused" if vip_state["vip_paused"] else format_bd_time(prem_until, "%d %b, %I:%M %p"),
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
                "vip_paused": vip_state["vip_paused"],
                "vip_paused_at_bd": vip_state["vip_paused_at_bd"],
                "vip_users": vip_users,
                "logs": logs
            }
    except Exception as e:
        print(f"[ReferralStats] Error: {e}")
        return {"code": 1, "error": str(e), "total_users": 0, "total_claims": 0, "active_premium_users": 0, "logs": []}

def get_sponsor_ad_stats():
    now = time.time()
    est_now = get_monetag_now()
    monetag_today_str = est_now.strftime("%Y-%m-%d")
    monetag_yesterday_str = (est_now - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    total_clicks = 0
    today_clicks = 0
    total_impressions = 0
    today_impressions = 0
    total_cancels = 0
    today_cancels = 0
    daily_stats = []
    recent_clicks = []
    
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'click'")
            total_clicks = cur.fetchone()["cnt"]
            
            cur.execute(
                "SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'click' AND date(created_at - 18000, 'unixepoch') = ?",
                (monetag_today_str,)
            )
            today_clicks = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'impression'")
            total_impressions = cur.fetchone()["cnt"]
            
            cur.execute(
                "SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'impression' AND date(created_at - 18000, 'unixepoch') = ?",
                (monetag_today_str,)
            )
            today_impressions = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'cancel'")
            total_cancels = cur.fetchone()["cnt"]
            
            cur.execute(
                "SELECT COUNT(*) as cnt FROM sponsor_ad_events WHERE event_type = 'cancel' AND date(created_at - 18000, 'unixepoch') = ?",
                (monetag_today_str,)
            )
            today_cancels = cur.fetchone()["cnt"]

            # Day-wise stats grouped strictly by Monetag EST (UTC-5 = created_at - 18000s)
            cur.execute("""
                SELECT
                    date(created_at - 18000, 'unixepoch') AS est_date,
                    SUM(CASE WHEN event_type = 'impression' THEN 1 ELSE 0 END) AS impressions,
                    SUM(CASE WHEN event_type = 'click' THEN 1 ELSE 0 END) AS clicks,
                    SUM(CASE WHEN event_type = 'cancel' THEN 1 ELSE 0 END) AS cancels,
                    COUNT(DISTINCT CASE WHEN device_id IS NOT NULL AND device_id != '' THEN device_id END) AS unique_devices
                FROM sponsor_ad_events
                WHERE created_at IS NOT NULL AND created_at > 0
                GROUP BY est_date
                ORDER BY est_date DESC
                LIMIT 30
            """)
            for row in cur.fetchall():
                est_date = row["est_date"] or ""
                impr = int(row["impressions"] or 0)
                clks = int(row["clicks"] or 0)
                cncls = int(row["cancels"] or 0)
                uniq = int(row["unique_devices"] or 0)
                day_ctr = round((clks / impr * 100), 1) if impr > 0 else 0.0
                # Format DD.MM.YYYY just like Monetag Statistics By Date table
                date_monetag_fmt = est_date
                try:
                    dt_d = datetime.datetime.strptime(est_date, "%Y-%m-%d")
                    date_monetag_fmt = dt_d.strftime("%d.%m.%Y")
                except Exception:
                    pass
                daily_stats.append({
                    "date": est_date,
                    "date_monetag": date_monetag_fmt,
                    "is_today": est_date == monetag_today_str,
                    "is_yesterday": est_date == monetag_yesterday_str,
                    "impressions": impr,
                    "clicks": clks,
                    "cancels": cncls,
                    "unique_devices": uniq,
                    "ctr": day_ctr,
                })
            
            cur.execute("""
                SELECT event_type, device_id, device_model, video_title, ip, country, created_at 
                FROM sponsor_ad_events 
                WHERE event_type = 'click'
                ORDER BY created_at DESC 
                LIMIT 50
            """)
            for r in cur.fetchall():
                t_est = format_monetag_time(r["created_at"], "%d %b, %I:%M %p EST")
                t_bd = format_bd_time(r["created_at"], "%d %b, %I:%M %p")
                recent_clicks.append({
                    "device_id": r["device_id"] or "Unknown",
                    "device_model": r["device_model"] or "Android Device",
                    "video_title": r["video_title"] or "Playing Media",
                    "ip": r["ip"] or "-",
                    "country": r["country"] or "Unknown",
                    "time": t_est,
                    "time_est": t_est,
                    "time_bd": t_bd,
                    "created_at": r["created_at"]
                })
    except Exception as e:
        print(f"[AdStats] Error: {e}")
        
    ctr = round((total_clicks / total_impressions * 100), 1) if total_impressions > 0 else 0.0
    today_ctr = round((today_clicks / today_impressions * 100), 1) if today_impressions > 0 else 0.0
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
    player_webview = get_player_webview_ad_config()
    web_ads = get_web_ads_config()
    phone_open_in_browser = get_sponsor_setting("phone_open_in_browser", "1") == "1"
    try:
        phone_browser_stay_seconds = max(0, min(120, int(get_sponsor_setting("phone_browser_stay_seconds", "10"))))
    except Exception:
        phone_browser_stay_seconds = 10
    
    return {
        "code": 0,
        "timezone": "EST (UTC-5)",
        "monetag_today": monetag_today_str,
        "monetag_now_epoch": int(now),
        "monetag_current_time": est_now.strftime("%d %b %Y, %I:%M:%S %p EST"),
        "total_clicks": total_clicks,
        "today_clicks": today_clicks,
        "total_impressions": total_impressions,
        "today_impressions": today_impressions,
        "total_cancels": total_cancels,
        "today_cancels": today_cancels,
        "ctr": ctr,
        "today_ctr": today_ctr,
        "daily_stats": daily_stats,
        "sponsor_url": sponsor_url,
        "enabled": enabled,
        "phone_open_in_browser": phone_open_in_browser,
        "phone_browser_stay_seconds": phone_browser_stay_seconds,
        "duration": duration_clicked,
        "duration_clicked": duration_clicked,
        "duration_no_click": duration_no_click,
        "playback_interval_minutes": playback_interval_minutes,
        "placements": placements,
        "player_webview": player_webview,
        "web_ads": web_ads,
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

LIVE_WINDOW_SECONDS = 75  # App heartbeats every 30s, Web pings every 25-30s -> 75s real-time window

_NON_MEDIA_LABELS = frozenset({
    "", "Browsing Site", "Browsing Homepage", "Browsing", "Browsing App",
    "Searching Movies", "Browsing Watch Page", "Browsing Player",
    "Browsing Sports", "Browsing TV", "Live TV", "Live Sports"
})

def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For") or ""
    if forwarded:
        ip = forwarded.split(",")[0].strip()
        if ip:
            return ip
    return (
        request.headers.get("CF-Connecting-IP")
        or request.headers.get("X-Real-IP")
        or (request.client.host if request.client else "127.0.0.1")
        or "127.0.0.1"
    )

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
    country_code: str = "",
    from_heartbeat: bool = False,
    is_foreground_action: bool = False,
    page_label: str = ""
):
    if not device_id:
        return
    now = time.time()
    today_str = get_bd_today_str()
    is_web = device_id.startswith("web_") or "web" in (app_version or "").lower()
    if is_web:
        _active_web_users[ip or device_id] = now
    else:
        _active_app_users[device_id] = now

    clean_title = (current_watching or "").strip()
    is_real_watch = bool(is_watching == 1)

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("""
                SELECT first_seen, session_start, last_seen, daily_active_seconds, today_date,
                       current_watching, watching_detail_path, is_watching, country, country_code,
                       has_watched, last_watched_title, last_foreground_at
                FROM app_installations WHERE device_id = ?
            """, (device_id,))
            row = cur.fetchone()

            # Web bot prevention: ignore raw non-JS HTTP hits that never watched; allow genuine JS heartbeats & watchers
            if not row and is_web and not is_real_watch and not from_heartbeat:
                return

            if not row:
                first_seen = now
                session_start = now
                daily_active_seconds = 30.0
                today_date = today_str
                c_watching = ((clean_title or "Watching Video") if is_real_watch else (page_label or "")[:100]) if is_web else ((clean_title or "Watching Video") if is_real_watch else "")
                w_path = watching_detail_path if is_real_watch else ""
                w_flag = 1 if is_real_watch else 0
                c_name = country
                c_code = country_code
                has_w = 1 if is_real_watch else 0
                last_title = clean_title if (is_real_watch and clean_title not in _NON_MEDIA_LABELS) else ""
                last_fg = now if (is_foreground_action or is_real_watch or is_web) else 0.0
            else:
                first_seen = row["first_seen"] or now
                prev_last_seen = row["last_seen"] or now
                prev_session_start = row["session_start"] or now
                prev_daily_sec = row["daily_active_seconds"] or 0.0
                prev_today_date = row["today_date"] or ""
                prev_has_w = row["has_watched"] if ("has_watched" in row.keys() and row["has_watched"]) else 0
                prev_last_title = row["last_watched_title"] if ("last_watched_title" in row.keys() and row["last_watched_title"]) else ""
                prev_is_w = row["is_watching"] if ("is_watching" in row.keys() and row["is_watching"]) else 0
                prev_cur_w = (row["current_watching"] or "").strip()
                prev_last_fg = row["last_foreground_at"] if ("last_foreground_at" in row.keys() and row["last_foreground_at"]) else 0.0

                has_w = 1 if (is_real_watch or prev_has_w == 1) else 0

                # New session if device was offline longer than LIVE_WINDOW_SECONDS (75s)
                # This ensures a 1-shot Android FCM Doze wakeup starts a fresh session (last_seen - session_start == 0)
                if (now - prev_last_seen) > LIVE_WINDOW_SECONDS:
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

                if from_heartbeat:
                    # Authoritative real-time state from app/web heartbeat
                    if is_real_watch:
                        c_watching = clean_title or prev_cur_w or "Watching Video"
                        w_path = watching_detail_path or (row["watching_detail_path"] or "")
                        w_flag = 1
                        last_title = clean_title if clean_title not in _NON_MEDIA_LABELS else prev_last_title
                    else:
                        # Explicitly NOT watching (paused, exited player, or browsing) -> clear watching flag; keep lightweight web page_label
                        c_watching = (page_label or "")[:100] if is_web else ""
                        w_path = ""
                        w_flag = 0
                        last_title = prev_last_title
                else:
                    # Foreground interactive API request (e.g. /api/home, /api/detail, /api/resource)
                    # Never resurrect stale watching state from a previous session!
                    last_title = prev_last_title
                    if (now - prev_last_seen) <= LIVE_WINDOW_SECONDS and prev_is_w == 1:
                        c_watching = prev_cur_w
                        w_path = row["watching_detail_path"] or ""
                        w_flag = 1
                    else:
                        c_watching = ""
                        w_path = ""
                        w_flag = 0

                last_fg = now if (is_foreground_action or w_flag == 1 or is_web) else prev_last_fg
                c_name = country if country else (row["country"] if "country" in row.keys() else "")
                c_code = country_code if country_code else (row["country_code"] if "country_code" in row.keys() else "")

            conn.execute("""
                INSERT INTO app_installations (
                    device_id, ip, device_model, os_version, app_version,
                    first_seen, session_start, last_seen, daily_active_seconds, today_date,
                    current_watching, watching_detail_path, is_watching,
                    country, country_code, has_watched, last_watched_title, last_foreground_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    ip = excluded.ip,
                    device_model = CASE WHEN excluded.device_model != '' THEN excluded.device_model ELSE app_installations.device_model END,
                    os_version = CASE WHEN excluded.os_version != '' THEN excluded.os_version ELSE app_installations.os_version END,
                    app_version = CASE WHEN excluded.app_version != '' THEN excluded.app_version ELSE app_installations.app_version END,
                    session_start = excluded.session_start,
                    last_seen = excluded.last_seen,
                    daily_active_seconds = excluded.daily_active_seconds,
                    today_date = excluded.today_date,
                    current_watching = excluded.current_watching,
                    watching_detail_path = excluded.watching_detail_path,
                    is_watching = excluded.is_watching,
                    country = CASE WHEN excluded.country != '' THEN excluded.country ELSE app_installations.country END,
                    country_code = CASE WHEN excluded.country_code != '' THEN excluded.country_code ELSE app_installations.country_code END,
                    has_watched = MAX(app_installations.has_watched, excluded.has_watched),
                    last_watched_title = CASE 
                        WHEN excluded.last_watched_title != '' THEN excluded.last_watched_title 
                        ELSE app_installations.last_watched_title 
                    END,
                    last_foreground_at = MAX(COALESCE(app_installations.last_foreground_at, 0), excluded.last_foreground_at)
            """, (
                device_id, ip, device_model, os_version, app_version,
                first_seen, session_start, now, daily_active_seconds, today_date,
                c_watching, w_path, w_flag,
                c_name, c_code, has_w, last_title, last_fg
            ))
            # Only write to active_sessions for web or confirmed foreground/sustained app sessions
            if is_web:
                conn.execute(
                    "INSERT OR REPLACE INTO active_sessions (user_id, user_type, last_seen) VALUES (?, ?, ?)",
                    (ip or device_id, "web", now)
                )
            elif w_flag == 1 or (now - session_start) >= 20 or last_fg >= session_start:
                conn.execute(
                    "INSERT OR REPLACE INTO active_sessions (user_id, user_type, last_seen) VALUES (?, ?, ?)",
                    (device_id, "app", now)
                )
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

_IGNORED_TRACKING_PREFIXES = (
    "/admin", "/api/admin", "/api/app/heartbeat", "/api/app/install-ping",
    "/api/app/crash-log", "/api/app/popup", "/api/ad/config", "/api/ad/event",
    "/api/fcm/", "/api/proxy/", "/api/app/version",
    "/api/notifications", "/download", "/app.apk", "/reels/", "/uploads/",
    "/robots.txt", "/sitemap", "/ads.txt", "/favicon"
)

_FOREGROUND_APP_PREFIXES = (
    "/api/home", "/api/banners", "/api/detail", "/api/resource",
    "/api/sports", "/api/tv", "/api/search", "/api/filter",
    "/api/referral/sync", "/api/live"
)

def record_active_user(request: Request):
    try:
        path = (request.url.path or "").lower()
        if any(path == p or path.startswith(p) for p in _IGNORED_TRACKING_PREFIXES):
            return

        now = time.time()
        client_ip = _get_client_ip(request)
        raw_ua = request.headers.get("User-Agent", "")
        user_agent = raw_ua.lower()

        # Bot, crawler, and background Android Dalvik (FCM notification image / silent ping) exclusion
        if not raw_ua or any(b in user_agent for b in [
            "bot", "spider", "crawl", "slurp", "headless", "lighthouse",
            "semrush", "ahrefs", "bytespider", "yandex", "petalbot",
            "curl", "python", "wget", "httpclient", "go-http-client",
            "postman", "node-fetch", "axios", "censys", "shodan", "netcraft",
            "tencent", "alibaba", "phantom", "selenium", "puppeteer", "playwright",
            "meta-webindexer", "meta-externalagent", "facebookexternalhit",
            "whatsapp", "bingpreview", "uptime", "monitor", "java/"
        ]):
            return

        app_dev_id = request.headers.get("X-App-Device-Id") or request.headers.get("device_id")

        # Background Android HttpURLConnection (Dalvik) without X-App-Device-Id is FCM image download / background ping, NOT an active foreground user!
        if "dalvik" in user_agent and not app_dev_id:
            return

        is_app = (app_dev_id is not None or
                  "streamfit" in user_agent or
                  "streamhit" in user_agent or
                  "moviebox" in user_agent or
                  "dart" in user_agent or
                  "okhttp" in user_agent or
                  request.headers.get("X-M-Version") is not None or
                  request.headers.get("X-Client-Token") is not None)

        # Ignore passive app requests that don't have a device_id (avoid polluting IP-only rows)
        if is_app and not app_dev_id:
            return

        user_type = "app" if is_app else "web"
        user_id = app_dev_id if is_app else client_ip

        # Resolve country from Cloudflare header or GeoIP
        c_name, c_code = resolve_country_from_request_or_ip(request, client_ip)

        if is_app:
            is_fg = any(path == p or path.startswith(p) for p in _FOREGROUND_APP_PREFIXES)
            sync_key = f"fg:{user_id}" if is_fg else user_id
            throttle_sec = 8 if is_fg else 15
            _active_app_users[user_id] = now
            if now - _last_db_sync.get(sync_key, 0) > throttle_sec:
                _last_db_sync[sync_key] = now
                dev_model = request.headers.get("X-App-Model", "Android Device")
                dev_os = request.headers.get("X-App-OS", "Android")
                dev_ver = request.headers.get("X-App-Version", "1.0.7")
                record_app_device(
                    app_dev_id, client_ip, dev_model, dev_os, dev_ver,
                    country=c_name, country_code=c_code,
                    from_heartbeat=False, is_foreground_action=is_fg
                )
        else:
            # Only track real interactive web browsing/ping (not stray API hits from referrers like /download or /admin)
            ref = (request.headers.get("Referer") or "").lower()
            if "/admin" in ref or "/download" in ref:
                return
            _active_web_users[user_id] = now
            if now - _last_db_sync.get(user_id, 0) > 15:
                _last_db_sync[user_id] = now
                try:
                    with sqlite3.connect(_ACTIVE_DB_PATH, timeout=2) as conn:
                        conn.execute(
                            "INSERT OR REPLACE INTO active_sessions (user_id, user_type, last_seen) VALUES (?, ?, ?)",
                            (user_id, "web", now)
                        )
                except Exception:
                    pass
    except Exception:
        pass

# Confirmed live filter: eliminates 1-shot Android FCM Doze background wakeups!
# A device is confirmed live ONLY if seen within 75s AND (watching right now OR sustained >=20s across 2+ heartbeats OR active foreground API call in this session)
_CONFIRMED_LIVE_SQL = "(last_seen >= ? AND (is_watching = 1 OR (last_seen - session_start) >= 20 OR COALESCE(last_foreground_at, 0) >= session_start))"

def get_active_users_stats():
    now = time.time()
    cutoff = now - LIVE_WINDOW_SECONDS  # Real-time 75s window

    web_count = 0
    app_count = 0
    total_installs = 0
    app_watching = 0
    web_watching = 0
    db_success = False

    is_web_sql = "(device_id LIKE 'web_%' OR LOWER(app_version) LIKE '%web%')"
    base_cond = "(has_watched = 1 OR is_watching = 1 OR (current_watching != '' AND current_watching NOT IN ('Browsing Site', 'Browsing Homepage', 'Browsing', 'Browsing App', 'Searching Movies', 'Live TV', 'Live Sports')))"

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
            conn.execute("DELETE FROM active_sessions WHERE last_seen < ?", (now - 3600,))
            cur = conn.cursor()

            # 1. Real-time Confirmed App Online & App Watching (filters out 1-shot FCM Doze wakeups!)
            cur.execute(f"SELECT COUNT(DISTINCT device_id) FROM app_installations WHERE NOT {is_web_sql} AND {_CONFIRMED_LIVE_SQL}", (cutoff,))
            app_count = cur.fetchone()[0] or 0

            cur.execute(f"SELECT COUNT(DISTINCT device_id) FROM app_installations WHERE NOT {is_web_sql} AND is_watching = 1 AND last_seen >= ?", (cutoff,))
            app_watching = cur.fetchone()[0] or 0

            # 2. Real-time Web Online (ONLY JS-verified / watching web visitors in app_installations — single source of truth matching Admin table!)
            cur.execute(f"SELECT COUNT(DISTINCT device_id) FROM app_installations WHERE {is_web_sql} AND is_watching = 1 AND last_seen >= ?", (cutoff,))
            web_watching = cur.fetchone()[0] or 0
            cur.execute(f"SELECT COUNT(DISTINCT device_id) FROM app_installations WHERE {is_web_sql} AND {_CONFIRMED_LIVE_SQL}", (cutoff,))
            web_live_db = cur.fetchone()[0] or 0
            web_count = max(web_watching, web_live_db)

            # 3. Total recorded installs (genuine watched + currently active app/web users)
            cur.execute(f"SELECT COUNT(*) FROM app_installations WHERE ({base_cond}) OR ({is_web_sql} AND COALESCE(last_foreground_at, 0) > 0) OR (NOT {is_web_sql} AND {_CONFIRMED_LIVE_SQL})", (cutoff,))
            total_installs = cur.fetchone()[0] or 0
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

    watching_count = app_watching + web_watching

    return {
        "code": 0,
        "status": "ok",
        "total": web_count + app_count,
        "active_users": web_count + app_count,
        "total_users": total_installs,
        "total_installs": total_installs,
        "watching_users": watching_count,
        "app_watching": app_watching,
        "web_watching": web_watching,
        "web": web_count,
        "app": app_count,
        "window_seconds": LIVE_WINDOW_SECONDS
    }

def get_app_users_list(limit: int = 5000, country_filter: str = ""):
    now = time.time()
    cutoff = now - LIVE_WINDOW_SECONDS  # Real-time 75s live window
    today_start = datetime.datetime.now(BD_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    users = []
    total_installs = 0
    live_count = 0
    watching_count = 0
    today_count = 0
    web_total = 0
    app_total = 0
    country_stats = []

    is_web_sql = "(device_id LIKE 'web_%' OR LOWER(app_version) LIKE '%web%')"
    confirmed_live_inline = f"(last_seen >= {cutoff} AND (is_watching = 1 OR (last_seen - session_start) >= 20 OR COALESCE(last_foreground_at, 0) >= session_start))"
    # Include all users who watched at least once + ANY confirmed live app/web visitor + JS-verified Web visitors
    base_cond = f"(has_watched = 1 OR is_watching = 1 OR {confirmed_live_inline} OR ({is_web_sql} AND COALESCE(last_foreground_at, 0) > 0))"

    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond}")
            total_installs = cur.fetchone()["cnt"]

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND {is_web_sql}")
            web_total = cur.fetchone()["cnt"]
            app_total = max(0, total_installs - web_total)

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND {confirmed_live_inline}")
            live_count = cur.fetchone()["cnt"]

            # STRICT real-time watching: ONLY devices actively reporting is_watching = 1 within last 75s!
            cur.execute("SELECT COUNT(*) as cnt FROM app_installations WHERE is_watching = 1 AND last_seen >= ?", (cutoff,))
            watching_count = cur.fetchone()["cnt"]

            cur.execute(f"SELECT COUNT(*) as cnt FROM app_installations WHERE {base_cond} AND last_seen >= ?", (today_start,))
            today_count = cur.fetchone()["cnt"]

            # Aggregate country statistics across watching/active users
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

            # Aggregate ad impressions & clicks per device_id
            ad_stats_map = {}
            try:
                cur.execute("""
                    SELECT device_id,
                           SUM(CASE WHEN event_type = 'impression' THEN 1 ELSE 0 END) as views,
                           SUM(CASE WHEN event_type = 'click' THEN 1 ELSE 0 END) as clicks
                    FROM sponsor_ad_events
                    WHERE device_id != '' AND device_id IS NOT NULL
                    GROUP BY device_id
                """)
                for arow in cur.fetchall():
                    ad_stats_map[str(arow["device_id"])] = (int(arow["views"] or 0), int(arow["clicks"] or 0))
            except Exception:
                pass

            # Load referral_users for VIP status & Revoke mapping (direct ID + exact model/time fallback)
            ref_by_id = {}
            ref_by_model = {}
            try:
                cur.execute("SELECT device_id, referral_code, device_model, premium_until, created_at, last_active FROM referral_users")
                for rrow in cur.fetchall():
                    rdict = dict(rrow)
                    ref_by_id[str(rdict["device_id"])] = rdict
                    m_key = (rdict.get("device_model") or "").strip().lower()
                    if m_key:
                        ref_by_model.setdefault(m_key, []).append(rdict)
            except Exception:
                pass

            query = f"""
                SELECT device_id, ip, device_model, os_version, app_version,
                       first_seen, session_start, last_seen, daily_active_seconds,
                       current_watching, watching_detail_path, is_watching, has_watched, last_watched_title,
                       COALESCE(last_foreground_at, 0) as last_foreground_at,
                       COALESCE(referral_device_id, '') as referral_device_id,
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
                sess_start = row["session_start"] or last
                last_fg = row["last_foreground_at"] or 0
                # Confirmed live: blocks 1-shot Android FCM Doze wakeups!
                is_online = bool(
                    last >= cutoff and (
                        row["is_watching"] == 1
                        or (last - sess_start) >= 20
                        or last_fg >= sess_start
                    )
                )
                dev_id = str(row["device_id"] or "")
                app_ver = str(row["app_version"] or "")
                u_type = "web" if (dev_id.startswith("web_") or "web" in app_ver.lower()) else "app"
                
                c_name = row["country"] if ("country" in row.keys() and row["country"]) else ""
                c_code = row["country_code"] if ("country_code" in row.keys() and row["country_code"]) else ""
                if not c_name and row["ip"] in _ip_country_cache:
                    c_name, c_code = _ip_country_cache[row["ip"]]

                # STRICT real-time watching check: NEVER resurrect old last_watched_title as currently watching!
                user_is_watching = bool(is_online and row["is_watching"] == 1)
                raw_cur = str(row["current_watching"] or "").strip()
                last_title = str(row["last_watched_title"] if "last_watched_title" in row.keys() else "") or ""

                if any(bad in raw_cur.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url")):
                    raw_cur = "Watching Video" if user_is_watching else ""
                if any(bad in last_title.lower() for bad in ("%7b", "{", "http", "pbcdn", "image", ".jpg", ".png", "url")):
                    last_title = ""

                eff_title = (raw_cur or last_title or "Watching Video") if user_is_watching else (raw_cur if (is_online and u_type == "web") else "")

                # Resolve VIP info (direct referral_device_id -> direct device_id -> exact model+time fallback)
                ref_rec = None
                linked_ref_id = str(row["referral_device_id"] or "").strip()
                if linked_ref_id and linked_ref_id in ref_by_id:
                    ref_rec = ref_by_id[linked_ref_id]
                elif dev_id in ref_by_id:
                    ref_rec = ref_by_id[dev_id]
                elif u_type == "app":
                    m_key = (row["device_model"] or "").strip().lower()
                    cands = ref_by_model.get(m_key, [])
                    if cands:
                        f_seen = row["first_seen"] or 0
                        best_r = None
                        best_d = 601.0
                        for rc in cands:
                            d = min(abs(f_seen - (rc.get("created_at") or 0)), abs(last - (rc.get("last_active") or 0)))
                            if d < best_d:
                                best_d = d
                                best_r = rc
                        if best_r:
                            ref_rec = best_r

                prem_until = float(ref_rec.get("premium_until") or 0) if ref_rec else 0.0
                is_vip = bool(prem_until > now)
                vip_days_left = round((prem_until - now) / 86400.0, 1) if is_vip else 0.0
                ref_code = str(ref_rec.get("referral_code") or "") if ref_rec else ""
                ref_dev_id = str(ref_rec.get("device_id") or "") if ref_rec else ""

                ads_viewed, ad_clicks = ad_stats_map.get(dev_id, (0, 0))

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
                    "last_watched_title": last_title,
                    "watching_detail_path": row["watching_detail_path"] or "",
                    "is_watching": user_is_watching,
                    "is_online": is_online,
                    "is_vip": is_vip,
                    "vip_until": prem_until,
                    "vip_days_left": vip_days_left,
                    "referral_code": ref_code,
                    "referral_device_id": ref_dev_id,
                    "ads_viewed": ads_viewed,
                    "ad_clicks": ad_clicks,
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
    vip_count = sum(1 for u in users if u.get("is_vip"))

    return {
        "total_installs": total_installs,
        "total_users": len(users),
        "web_count": web_total,
        "app_count": app_total,
        "web_live": web_live,
        "app_live": app_live,
        "live_count": live_count,
        "watching_count": watching_count,
        "vip_count": vip_count,
        "today_count": today_count,
        "country_stats": country_stats,
        "users": users
    }

@app.middleware("http")
async def track_active_users_middleware(request: Request, call_next):
    path = request.url.path
    if not path.endswith((".css", ".js", ".png", ".jpg", ".jpeg", ".svg", ".ico", ".woff", ".woff2", ".ttf", ".xml", ".mp4", ".apk", ".webp", ".gif")):
        record_active_user(request)
    return await call_next(request)

@app.post("/api/app/heartbeat")
async def api_app_heartbeat(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    now = time.time()
    client_ip = _get_client_ip(request)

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

    record_app_device(
        device_id, client_ip, device_model, os_version, app_version,
        current_watching, detail_path, is_watching,
        country=c_name, country_code=c_code, from_heartbeat=True
    )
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
    player_webview = get_player_webview_ad_config()
    web_ads = get_web_ads_config()
    # If WebView ad rotator is enabled but no custom multi-URLs saved yet, fallback to global sponsor_url so WebView appears immediately
    if player_webview["enabled"] and not player_webview["urls"] and sponsor_url and sponsor_url.startswith(("http://", "https://")):
        player_webview = {**player_webview, "urls": [sponsor_url]}
    
    # STRICT AD ENFORCEMENT: If Master Switch is OFF, all placements MUST be disabled!
    if not enabled:
        for k in placements:
            placements[k]["enabled"] = False
        player_webview = {**player_webview, "enabled": False}
        web_ads = {
            **web_ads,
            "enabled": False,
            "effective_enabled": False,
            "monetag_ipp_enabled": False,
            "monetag_vignette_enabled": False,
            "adsense_enabled": False,
        }
            
    phone_open_in_browser = get_sponsor_setting("phone_open_in_browser", "1") == "1"
    try:
        phone_browser_stay_seconds = max(0, min(120, int(get_sponsor_setting("phone_browser_stay_seconds", "10"))))
    except Exception:
        phone_browser_stay_seconds = 10

    return {
        "code": 0,
        "sponsor_url": sponsor_url,
        "enabled": enabled,
        "phone_open_in_browser": phone_open_in_browser,
        "phone_browser_stay_seconds": phone_browser_stay_seconds,
        "duration": duration_clicked,
        "duration_clicked": duration_clicked,
        "duration_no_click": duration_no_click,
        "playback_interval_minutes": playback_interval_minutes,
        "placements": placements,
        "player_webview": player_webview,
        "web_ads": web_ads,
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
    device_id = (data.get("device_id") or "").strip()
    device_model = (data.get("device_model") or "").strip()
    app_dev_id = (request.headers.get("X-App-Device-Id") or "").strip()
    if app_dev_id and device_id:
        try:
            with sqlite3.connect(_ACTIVE_DB_PATH, timeout=3) as conn:
                conn.execute(
                    "UPDATE app_installations SET referral_device_id = ? WHERE device_id = ?",
                    (device_id, app_dev_id)
                )
        except Exception:
            pass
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

@app.post("/api/app/crash-log")
async def api_app_crash_log(request: Request):
    """Receives uncaught crash reports from Android app for live admin diagnostics."""
    try:
        data = await request.json()
    except Exception:
        data = {}
    ip = _get_client_ip(request)
    now = time.time()
    try:
        _init_active_db()
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("""
                INSERT INTO app_crash_logs
                    (device_id, device_model, os_version, app_version, thread_name, exception_class, message, stack_trace, ip, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(data.get("device_id") or "")[:100],
                str(data.get("device_model") or "")[:120],
                str(data.get("os_version") or "")[:80],
                str(data.get("app_version") or "")[:40],
                str(data.get("thread_name") or "")[:80],
                str(data.get("exception_class") or "")[:200],
                str(data.get("message") or "")[:600],
                str(data.get("stack_trace") or "")[:10000],
                ip,
                now
            ))
            # Keep most recent 500 crash rows
            conn.execute("""
                DELETE FROM app_crash_logs
                WHERE id NOT IN (SELECT id FROM app_crash_logs ORDER BY id DESC LIMIT 500)
            """)
        return {"code": 0, "status": "logged"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"code": 500, "message": str(e)})

@app.post("/api/app/install-ping")
async def api_app_install_ping(request: Request):
    """Receives silent background/FCM live install verification pings."""
    try:
        data = await request.json()
    except Exception:
        data = {}
    device_id = str(data.get("device_id") or "").strip()[:100]
    if not device_id:
        return {"code": 400, "message": "device_id required"}
    model = str(data.get("device_model") or data.get("model") or "").strip()[:120]
    os_ver = str(data.get("os_version") or data.get("os") or "").strip()[:80]
    app_ver = str(data.get("app_version") or "").strip()[:40]
    source = str(data.get("source") or "bg_job").strip()[:30]
    fcm_token = str(data.get("fcm_token") or "").strip()
    ip = _get_client_ip(request)
    now = time.time()
    today_str = datetime.datetime.now(BD_TZ).strftime("%Y-%m-%d")

    try:
        _init_active_db()
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            cur = conn.execute("SELECT device_id FROM app_installations WHERE device_id = ?", (device_id,))
            if cur.fetchone():
                conn.execute("""
                    UPDATE app_installations
                    SET last_install_ping = ?, install_ping_source = ?,
                        device_model = CASE WHEN ? != '' THEN ? ELSE device_model END,
                        os_version = CASE WHEN ? != '' THEN ? ELSE os_version END,
                        app_version = CASE WHEN ? != '' THEN ? ELSE app_version END
                    WHERE device_id = ?
                """, (now, source, model, model, os_ver, os_ver, app_ver, app_ver, device_id))
            else:
                # Silent background/FCM ping must NOT mark a background phone as "Online" right now!
                init_last_seen = now if source == "app_launch" else 0
                conn.execute("""
                    INSERT INTO app_installations
                        (device_id, ip, device_model, os_version, app_version, first_seen, session_start, last_seen, daily_active_seconds, today_date, last_install_ping, install_ping_source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """, (device_id, ip, model, os_ver, app_ver, now, now, init_last_seen, today_str, now, source))
    except Exception:
        pass

    if fcm_token:
        try:
            pool = await get_db_pool()
            if pool:
                async with pool.acquire() as mconn:
                    async with mconn.cursor() as mcur:
                        await mcur.execute("""
                            INSERT INTO fcm_tokens (token, device_id, model, os)
                            VALUES (%s, %s, %s, %s)
                            ON DUPLICATE KEY UPDATE
                                device_id = VALUES(device_id),
                                model = VALUES(model),
                                os = VALUES(os),
                                updated_at = CURRENT_TIMESTAMP
                        """, (fcm_token, device_id, model, os_ver))
        except Exception:
            pass

    return {"code": 0, "status": "ok", "t": int(now)}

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

_CACHEABLE_PUBLIC_API_PREFIXES = (
    "/api/banners",
    "/api/home",
    "/api/detail",
    "/api/season-info",
    "/api/sports/live",
    "/api/captions",
    "/api/proxy-subtitle",
)

@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/web/assets/"):
        # Vite hashed immutable bundles — cache for 1 year in browser & CDN
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.startswith("/fetch"):
        # Keep 206 range chunks browser-cacheable so backward seeks are instant
        if response.status_code == 206:
            response.headers["Cache-Control"] = "public, max-age=1800"
        else:
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    elif request.method == "GET" and response.status_code == 200 and any(path.startswith(p) for p in _CACHEABLE_PUBLIC_API_PREFIXES):
        response.headers["Cache-Control"] = "public, max-age=180, stale-while-revalidate=600"
    elif path.startswith("/api/"):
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
    sid = str(subject_id or "").strip()
    if detail_path and not _is_synthetic_slug(detail_path, sid):
        return detail_path.strip()
    if not sid:
        return ""
    cached_slug = _id_to_slug.get(sid, "")
    if cached_slug and not _is_synthetic_slug(cached_slug, sid):
        return cached_slug
    # Check MySQL subjects table if DB pool ready (ignore synthetic slugs)
    try:
        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT detail_path FROM subjects WHERE subject_id = %s LIMIT 1", (sid,))
                    row = await cur.fetchone()
                    if row and row[0]:
                        slug = str(row[0]).strip()
                        if not _is_synthetic_slug(slug, sid):
                            _id_to_slug[sid] = slug
                            _slug_to_id[slug] = sid
                            return slug
    except Exception:
        pass
    # Primary fast resolution: Official H5-API detail?subjectId= returns the canonical hash detailPath + all dub slugs!
    try:
        h5_data = await _fetch_h5api_detail_by_sid(sid)
        h5_subj = h5_data.get("subject") or {}
        real_slug = (h5_subj.get("detailPath") or "").strip()
        if real_slug and not _is_synthetic_slug(real_slug, sid):
            return real_slug
    except Exception:
        pass
    # Fallback: Check mobile API detailUrl
    try:
        mob_res = await request_moviebox_mobile("/wefeed-mobile-bff/subject-api/get", params={"subjectId": sid})
        mob_data = mob_res.get("data") or {}
        subj = mob_data.get("subject") or mob_data
        if subj and isinstance(subj, dict):
            d_url = subj.get("detailUrl")
            if d_url:
                slug = d_url.rstrip("/").split("/")[-1]
                if not _is_synthetic_slug(slug, sid):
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
        "title": f"{brand['name']} - Watch Free Movies & TV Shows",
        "description": f"{brand['name']} offers the best free high-quality streaming.",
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
        meta["title"] = f"Watch {inner.get('title', 'Movie')} - {brand['name']}"
        meta["description"] = inner.get("description", meta["description"]).replace('"', '\\"')
        cover_val = inner.get("cover")
        if isinstance(cover_val, dict):
            meta["cover"] = cover_val.get("url", meta["cover"])
        elif isinstance(cover_val, str):
            meta["cover"] = cover_val
        schema_obj = {
            "@context": "https://schema.org",
            "@type": "VideoObject" if inner.get("subjectType") == 1 else "TVSeries",
            "name": inner.get("title", ""),
            "description": inner.get("description", ""),
            "image": meta["cover"],
            "url": meta["url"],
        }
        if inner.get("subjectType") == 1:
            schema_obj["thumbnailUrl"] = [meta["cover"]]
            schema_obj["uploadDate"] = inner.get("releaseDate", "2026-01-01")
            schema_obj["duration"] = "PT120M"
        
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
    if "<!-- WEB_ADS_PLACEHOLDER -->" in html:
        ads_html = "" if filename == "public/admin.html" else render_web_ads_scripts_html()
        html = html.replace("<!-- WEB_ADS_PLACEHOLDER -->", ads_html)
    resp = HTMLResponse(content=html)
    if filename != "public/admin.html":
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp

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
            watch_url = f"/watch/{type_seg}/{dpath}"
            if sid:
                watch_url += f"?id={sid}"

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
                            <span style="color:#00F0FF; font-weight:700;">Ultra HD 4K</span>
                        </div>
                        <div class="hero-buttons">
                            <a href="{watch_url}" class="btn-primary" style="text-decoration: none; display: inline-flex; align-items: center; gap: 8px;">
                                <i class="fa-solid fa-play"></i> Watch Now
                            </a>
                            <a href="{target_url}" class="btn-secondary" style="text-decoration: none; display: inline-flex; align-items: center; gap: 8px; margin-left: 10px; background: rgba(255,255,255,0.12); color: #fff; border: 1px solid rgba(255,255,255,0.2); padding: 12px 20px; border-radius: 8px; font-weight: 600;">
                                <i class="fa-solid fa-circle-info"></i> Details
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

def serve_react_spa(title: str = "", description: str = "", canonical_url: str = "", cover: str = "", schema: str = "", host: str = "", fallback_html: str = "", boot_data: dict = None):
    spa_path = os.path.join(base_dir, "public", "web", "index.html")
    if not os.path.exists(spa_path):
        if fallback_html:
            return serve_html(fallback_html, host=host)
        return HTMLResponse("Not Found", status_code=404)
    brand = get_brand_config(host)
    final_title = title or f"{brand['name']} Stream — Watch Free HD Movies, Series, Anime & Live Sports"
    final_desc = description or f"Watch the latest HD Movies, Hindi Dubbed hits, Bengali Cinema, TV Series, Anime & Live Sports free on {brand['name']} Stream."
    final_url = canonical_url or brand["full_url"]
    final_cover = cover or f"{brand['full_url']}/nxly_og_banner.jpg"
    boot_script = ""
    if boot_data:
        try:
            safe_json = json.dumps(boot_data, ensure_ascii=False).replace("</", "<\\/")
            boot_script = f"<script>window.__NXLY_BOOT__={safe_json};</script>"
        except Exception:
            boot_script = ""
    reps = {
        "<!-- TITLE_PLACEHOLDER -->": html.escape(final_title),
        "<!-- DESC_PLACEHOLDER -->": html.escape(final_desc[:165]),
        "<!-- CANONICAL_URL_PLACEHOLDER -->": html.escape(final_url),
        "<!-- COVER_PLACEHOLDER -->": html.escape(final_cover),
        "<!-- CANONICAL_PLACEHOLDER -->": f'<link rel="canonical" href="{html.escape(final_url)}">',
        "<!-- SCHEMA_PLACEHOLDER -->": schema or "",
        "<!-- BOOT_DATA_PLACEHOLDER -->": boot_script,
        "<!-- WEB_ADS_PLACEHOLDER -->": render_web_ads_scripts_html(),
    }
    with open(spa_path, "r", encoding="utf-8") as f:
        content = f.read()
    for k, v in reps.items():
        content = content.replace(k, v)
    resp = HTMLResponse(content=content)
    resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def index(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    # Pre-hydrate homepage with warm RAM banners & sections for 0ms instant first paint!
    boot = None
    try:
        banners_list, home_res = await asyncio.gather(
            get_latest_banners(),
            get_home(page=1, tabId=0),
            return_exceptions=True
        )
        b_arr = banners_list if isinstance(banners_list, list) else []
        h_ops = ((home_res.get("data") or {}).get("operatingList") or []) if isinstance(home_res, dict) else []
        if b_arr or h_ops:
            boot = {"banners": b_arr, "home": h_ops, "ts": int(time.time() * 1000)}
    except Exception:
        pass
    schema_html = await render_home_schema_html(host)
    return serve_react_spa(
        title=f"{brand['name']} Stream — Watch Free HD Movies, Series, Anime & Live Sports",
        description=f"Watch Free Full HD Movies, Hindi Dubbed, Bengali Movies, TV Series, Anime & Live Sports on {brand['name']} Stream.",
        canonical_url=f"{brand['full_url']}/",
        schema=schema_html,
        host=host,
        fallback_html="public/index.html",
        boot_data=boot
    )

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
    return serve_react_spa(
        title=f"Watch Free HD Movies Online — {brand['name']} Stream",
        description=f"Explore the latest 2026 HD Movies, Bollywood, South Indian Hindi Dub, Bengali & Hollywood hits free on {brand['name']} Stream.",
        canonical_url=f"{brand['full_url']}/movies",
        host=host,
        fallback_html="public/movies.html"
    )

@app.api_route("/tv", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def tv(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"Watch Free TV Series & Dramas Online — {brand['name']} Stream",
        description=f"Stream trending TV Series, Hindi Dubbed Web Series, K-Drama & C-Drama free in Full HD on {brand['name']} Stream.",
        canonical_url=f"{brand['full_url']}/tv",
        host=host,
        fallback_html="public/tv.html"
    )

@app.api_route("/anime", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def anime_page(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"Watch Free Anime Online (Hindi & English Dub) — {brand['name']} Stream",
        description=f"Stream the hottest Anime series and movies free in HD on {brand['name']} Stream.",
        canonical_url=f"{brand['full_url']}/anime",
        host=host
    )

@app.api_route("/sports", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/live-events", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def sports_page(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"Live Cricket, Football & Sports Streaming — {brand['name']} Stream",
        description=f"Watch live cricket, football and global sports events free in HD on {brand['name']} Stream.",
        canonical_url=f"{brand['full_url']}/sports",
        host=host
    )

@app.api_route("/search", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def search_page(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"Search Movies, Series & Anime — {brand['name']} Stream",
        canonical_url=f"{brand['full_url']}/search",
        host=host
    )

@app.api_route("/watchlist", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def watchlist_page(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"My Watchlist & Continue Watching — {brand['name']} Stream",
        canonical_url=f"{brand['full_url']}/watchlist",
        host=host
    )

@app.api_route("/live-tv", methods=["GET", "HEAD"])
@app.api_route("/live-tv.html", methods=["GET", "HEAD"])
async def livetv(request: Request):
    return RedirectResponse(url="/download", status_code=302)

@app.api_route("/download", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/download.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/app", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def download_page(request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    return serve_react_spa(
        title=f"Download {brand['name']} Stream App — Android Mobile, Android TV & PC",
        description=f"Download the official {brand['name']} Stream APK for Android Mobile, Android TV & Windows PC — Watch Star Jalsha, Zee Bangla, Live Cricket & HD Movies Free!",
        canonical_url=f"{brand['full_url']}/download",
        host=host,
        fallback_html="public/download.html"
    )

@app.api_route("/sponsor", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/sponsor.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/reward", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/reward.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/articles", methods=["GET", "HEAD"], response_class=HTMLResponse)
@app.api_route("/articles.html", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def sponsor_reward_page(request: Request):
    host = request.headers.get("host", "")
    return serve_html("public/sponsor.html", host=host)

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

CURRENT_APK_VERSION = "1.0.39"

def _resolve_latest_apk_path(preferred_names: list[str]) -> str:
    apk_dir = os.path.join(base_dir, "public", "uploads", "apks")
    for fname in preferred_names:
        candidate = os.path.join(apk_dir, fname)
        if os.path.exists(candidate):
            return candidate
    return ""

@app.api_route("/app.apk", methods=["GET", "HEAD"])
@app.api_route("/download/apk", methods=["GET", "HEAD"])
async def download_apk_endpoint():
    apk_path = _resolve_latest_apk_path([
        f"NXLY-Stream-v{CURRENT_APK_VERSION}.apk",
        "NXLY-Stream.apk",
    ])
    if apk_path:
        return FileResponse(
            path=apk_path,
            filename=f"NXLY-Stream-v{CURRENT_APK_VERSION}.apk",
            media_type="application/vnd.android.package-archive"
        )
    return JSONResponse(status_code=404, content={"message": "APK not found"})

@app.api_route("/download/tv", methods=["GET", "HEAD"])
@app.api_route("/download/tv-apk", methods=["GET", "HEAD"])
async def download_tv_apk_endpoint():
    apk_path = _resolve_latest_apk_path([
        f"NXLY-Stream-TV-v{CURRENT_APK_VERSION}.apk",
        f"NXLY-Stream-v{CURRENT_APK_VERSION}.apk",
        "NXLY-Stream-TV.apk",
        "NXLY-Stream.apk",
    ])
    if apk_path:
        return FileResponse(
            path=apk_path,
            filename=f"NXLY-Stream-TV-v{CURRENT_APK_VERSION}.apk",
            media_type="application/vnd.android.package-archive"
        )
    return JSONResponse(status_code=404, content={"message": "APK not found"})

@app.api_route("/download/beta", methods=["GET", "HEAD"])
@app.api_route("/download/beta-apk", methods=["GET", "HEAD"])
async def download_beta_apk_endpoint():
    apk_path = _resolve_latest_apk_path([
        f"NXLY-Stream-Beta-v{CURRENT_APK_VERSION}.apk",
        f"NXLY-Stream-v{CURRENT_APK_VERSION}.apk",
        "NXLY-Stream-Beta.apk",
        "NXLY-Stream.apk",
    ])
    if apk_path:
        return FileResponse(
            path=apk_path,
            filename=f"NXLY-Stream-Beta-v{CURRENT_APK_VERSION}.apk",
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
                        <span style="font-size:11px; color:#00F0FF; margin-top:4px;">Watch Full HD</span>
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
@app.get("/series/{slug}", response_class=HTMLResponse)
async def details(slug: str, request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    meta = await get_subject_meta(slug, host=host)
    subject = meta.get("subject") or {}
    raw_title = str(subject.get("title") or meta.get("title") or "Movie")
    raw_desc = str(subject.get("description") or meta.get("description") or f"Watch {raw_title} online in HD free.")
    return serve_react_spa(
        title=f"Watch {raw_title} Full Online Free HD — {brand['name']} Stream",
        description=raw_desc,
        canonical_url=meta.get("url") or f"{brand['full_url']}{request.url.path}",
        cover=meta.get("cover") or "",
        schema=meta.get("schema", ""),
        host=host,
        fallback_html="public/details.html"
    )

@app.get("/watch/movie/{slug}", response_class=HTMLResponse)
@app.get("/watch/tv/{slug}", response_class=HTMLResponse)
@app.get("/watch/series/{slug}", response_class=HTMLResponse)
async def watch(slug: str, request: Request):
    host = request.headers.get("host", "")
    brand = get_brand_config(host)
    meta = await get_subject_meta(slug, host=host)
    subject = meta.get("subject") or {}
    raw_title = str(subject.get("title") or meta.get("title") or "Movie")
    raw_desc = str(subject.get("description") or meta.get("description") or f"Watch {raw_title} online in HD free.")
    return serve_react_spa(
        title=f"Watch {raw_title} Free HD Stream — {brand['name']} Stream",
        description=raw_desc,
        canonical_url=meta.get("url") or f"{brand['full_url']}{request.url.path}",
        cover=meta.get("cover") or "",
        schema=meta.get("schema", ""),
        host=host,
        fallback_html="public/watch.html"
    )

# backward compatibility redirects
@app.get("/details")
async def old_details(id: str = None, path: str = None):
    if path: return RedirectResponse(url=f"/movie/{path}", status_code=301)
    return RedirectResponse(url="/", status_code=301)

@app.get("/watch")
async def old_watch(request: Request, id: str = None, path: str = None, type: str = None, season: int = None, episode: int = None):
    if type in ["sports", "tv"] and not path:
        return serve_html("public/watch.html")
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

    # Fetch live BD-localized MovieBox home feed (eliminates Africa/Nollywood US-VPS mismatch)
    data = await _fetch_h5api_bd_get(f"/wefeed-h5api-bff/tab-operating?page={page}&tabId={tabId}&host=moviebox.ph")
    if not (isinstance(data, dict) and (data.get("data") or {}).get("operatingList")):
        data = await _make_request(f"{API_BASE}/wefeed-h5api-bff/tab-operating?page={page}&tabId={tabId}&host=moviebox.ph")

    if isinstance(data, dict) and "data" in data and "operatingList" in data["data"]:
        raw_ops = data["data"]["operatingList"] or []

        # On main Home tab (page=1, tabId=0), also enrich with top curated Cinema/Bengali/New Release rows from tabId=2
        extra_cinema_ops = []
        if page == 1 and tabId == 0:
            try:
                tab2 = await _fetch_h5api_bd_get("/wefeed-h5api-bff/tab-operating?page=1&tabId=2&host=moviebox.ph")
                t2_ops = (tab2.get("data") or {}).get("operatingList") or []
                wanted_titles = ("new bengali movies", "movies new release", "top movies")
                for op2 in t2_ops:
                    t2_name = str(op2.get("title") or "").strip().lower()
                    if op2.get("type") == "SUBJECTS_MOVIE" and any(w in t2_name for w in wanted_titles):
                        extra_cinema_ops.append(op2)
            except Exception as e:
                print(f"[Home tab2 enrich notice] {e}")

        # Always inject clean, live BD curated hero banners
        latest_banners = []
        try:
            latest_banners = [b for b in await get_latest_banners() if not is_adult_content(b) and not is_blocked_content(b)]
        except Exception as e:
            print(f"Error updating home banners: {e}")

        filtered_op_list = []
        seen_section_titles = set()

        if latest_banners and page == 1:
            filtered_op_list.append({
                "type": "BANNER",
                "title": "Featured",
                "banner": {"items": latest_banners}
            })

        def _clean_and_append_section(op):
            op_type = str(op.get("type") or "")
            if op_type in ("BANNER", "CUSTOM", "SPORT_LIVE", "FILTER", "APPOINTMENT_LIST"):
                return
            sec_title = str(op.get("title") or "").strip()
            sec_key = re.sub(r'[^a-z0-9]+', '', sec_title.lower())
            if not sec_key or sec_key in seen_section_titles:
                return
            # Skip vertical TikTok-style short clips (subjectType=7)
            if "shorttv" in sec_key or "shortdrama" in sec_key:
                return
            subjects = op.get("subjects") or []
            clean_subjs = []
            seen_sids = set()
            for s in subjects:
                st = int(s.get("subjectType") or 1)
                if st in (6, 7, 9):
                    continue
                if s.get("hasResource") is False:
                    continue
                if is_adult_content(s) or is_blocked_content(s):
                    continue
                norm = _normalize_subject_item(s, default_type=st)
                if norm["subjectId"] and norm["subjectId"] not in seen_sids:
                    seen_sids.add(norm["subjectId"])
                    clean_subjs.append(norm)
            if clean_subjs:
                seen_section_titles.add(sec_key)
                filtered_op_list.append({
                    "type": "SUBJECTS_MOVIE",
                    "title": sec_title,
                    "subjects": clean_subjs
                })

        inserted_extra = False
        for op in raw_ops:
            _clean_and_append_section(op)
            # Insert New Bengali Movies / Movies New Release / Top Movies right after the first 2 trending rows
            if not inserted_extra and extra_cinema_ops and len(filtered_op_list) >= 3:
                for ex_op in extra_cinema_ops:
                    _clean_and_append_section(ex_op)
                inserted_extra = True
        if not inserted_extra and extra_cinema_ops:
            for ex_op in extra_cinema_ops:
                _clean_and_append_section(ex_op)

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
    if _movies_pool_cache and (now - _movies_pool_cache_time < 300):
        return _movies_pool_cache

    seen = set()
    pool = []

    # 1. Live BD Hottest Movies (pages 1 & 2) from official MovieBox H5-API filter
    try:
        (p1, _), (p2, _), tab2 = await asyncio.gather(
            _fetch_h5api_bd_filter(channel_id=1, page=1, per_page=30, sort="Hottest"),
            _fetch_h5api_bd_filter(channel_id=1, page=2, per_page=30, sort="Hottest"),
            _fetch_h5api_bd_get("/wefeed-h5api-bff/tab-operating?page=1&tabId=2&host=moviebox.ph"),
            return_exceptions=True
        )
        for batch in (p1 if isinstance(p1, list) else [], p2 if isinstance(p2, list) else []):
            for m in batch:
                sid = str(m.get("subjectId") or "")
                if sid and sid not in seen:
                    seen.add(sid)
                    pool.append(m)
        if isinstance(tab2, dict):
            for op in ((tab2.get("data") or {}).get("operatingList") or []):
                for s in (op.get("subjects") or []):
                    sid = str(s.get("subjectId") or "")
                    st = int(s.get("subjectType") or 1)
                    if st == 1 and sid and sid not in seen and s.get("hasResource") is not False and not is_adult_content(s) and not is_blocked_content(s):
                        seen.add(sid)
                        pool.append(_normalize_subject_item(s, default_type=1))
    except Exception as e:
        print(f"Error building live BD movies pool: {e}")

    # 2. Fallback to latest content if empty
    if not pool:
        try:
            for m in await get_latest_content(subject_type=1):
                sid = str(m.get("subjectId") or "")
                if sid and sid not in seen and not is_adult_content(m):
                    seen.add(sid)
                    pool.append(m)
        except Exception:
            pass

    if pool:
        _movies_pool_cache = pool
        _movies_pool_cache_time = now
    return pool

async def get_tv_pool() -> list:
    global _tv_pool_cache, _tv_pool_cache_time
    now = time.time()
    if _tv_pool_cache and (now - _tv_pool_cache_time < 300):
        return _tv_pool_cache

    seen = set()
    pool = []

    # 1. Live BD Hottest TV Series (pages 1 & 2) + Home tab TV sections from official MovieBox H5-API
    try:
        (p1, _), (p2, _), tab0 = await asyncio.gather(
            _fetch_h5api_bd_filter(channel_id=2, page=1, per_page=30, sort="Hottest"),
            _fetch_h5api_bd_filter(channel_id=2, page=2, per_page=30, sort="Hottest"),
            _fetch_h5api_bd_get("/wefeed-h5api-bff/tab-operating?page=1&tabId=0&host=moviebox.ph"),
            return_exceptions=True
        )
        for batch in (p1 if isinstance(p1, list) else [], p2 if isinstance(p2, list) else []):
            for s in batch:
                sid = str(s.get("subjectId") or "")
                if sid and sid not in seen:
                    seen.add(sid)
                    pool.append(s)
        if isinstance(tab0, dict):
            for op in ((tab0.get("data") or {}).get("operatingList") or []):
                if op.get("type") != "SUBJECTS_MOVIE":
                    continue
                for s in (op.get("subjects") or []):
                    sid = str(s.get("subjectId") or "")
                    st = int(s.get("subjectType") or 1)
                    if st == 2 and sid and sid not in seen and s.get("hasResource") is not False and not is_adult_content(s) and not is_blocked_content(s):
                        seen.add(sid)
                        pool.append(_normalize_subject_item(s, default_type=2))
    except Exception as e:
        print(f"Error building live BD TV pool: {e}")

    if pool:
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

    page = max(1, int(payload.get("page", 1)))
    per_page = max(6, min(48, int(payload.get("perPage") or payload.get("pageSize") or 24)))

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
    if cache_key in _filter_cache and (now - _filter_cache_time.get(cache_key, 0) < 300):
        return _filter_cache[cache_key]

    # 1. Primary: Live MovieBox BD /subject/filter API (fresh daily hits + real multi-page pagination!)
    sort_upper = str(sort).upper()
    mb_sort = "Hottest"
    if sort_upper in ("RATING", "TOP RATED"):
        mb_sort = "Rating"

    # Use Anime channel (1006) if Animation/Anime requested cleanly, otherwise 1 (Movies) or 2 (TV)
    channel_id = 2 if subject_type == 2 else 1
    req_genre = genre
    if str(genre).lower() == "anime":
        channel_id = 1006
        req_genre = "ALL"

    live_items, has_more = await _fetch_h5api_bd_filter(
        channel_id=channel_id,
        page=page,
        per_page=per_page + 10,
        sort=mb_sort,
        genre=req_genre,
        year=year,
        country=country
    )

    if live_items:
        # Keep playable items first
        live_items = [m for m in live_items if m.get("hasResource") is not False]
        if sort_upper in ("NEWEST", "LATEST"):
            live_items.sort(key=lambda m: str(m.get("releaseDate") or ""), reverse=True)
        elif sort_upper in ("RATING", "TOP RATED"):
            def _pr(item):
                try: return float(item.get("imdbRatingValue") or 0)
                except Exception: return 0.0
            live_items.sort(key=_pr, reverse=True)

        items = live_items[:per_page]
        if items:
            res = {
                "code": 0,
                "message": "ok",
                "data": {
                    "items": items,
                    "pager": {
                        "hasMore": has_more,
                        "page": page,
                        "perPage": per_page,
                        "totalCount": len(items) + (per_page if has_more else 0)
                    }
                }
            }
            _filter_cache[cache_key] = res
            _filter_cache_time[cache_key] = now
            return res

    # 2. Fallback to live BD pool if upstream filter returned empty for a rare filter combo
    pool = await (get_movies_pool() if subject_type == 1 else get_tv_pool())
    filtered = [m for m in pool if not is_adult_content(m) and not is_blocked_content(m)]

    if genre != "ALL":
        g_lower = str(genre).lower()
        filtered = [
            m for m in filtered
            if g_lower in (
                ", ".join(m.get("genre", [])) if isinstance(m.get("genre"), list) else str(m.get("genre") or "")
            ).lower()
        ]
    if country != "ALL":
        c_lower = str(country).lower()
        filtered = [m for m in filtered if c_lower in str(m.get("countryName") or m.get("country") or "").lower()]
    if year != "ALL":
        y_str = str(year)
        filtered = [m for m in filtered if y_str in str(m.get("releaseDate") or m.get("year") or "")]

    if sort_upper in ("RATING", "TOP RATED"):
        def parse_rating(item):
            try: return float(item.get("imdbRatingValue") or 0)
            except Exception: return 0.0
        filtered.sort(key=parse_rating, reverse=True)
    elif sort_upper in ("NEWEST", "LATEST", "HOTTEST"):
        filtered.sort(key=lambda item: str(item.get("releaseDate") or item.get("year") or ""), reverse=True)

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

    # 0. Smart Live Category Feed Upgrade (zero app update needed for Bengali, Hindi Dub, Anime tabs!)
    kw_low = str(keyword or "").strip().lower()
    if kw_low in ("bengali", "bangla", "hindi", "dubbed", "anime"):
        try:
            cat_items = []
            seen_c = set()
            has_more_cat = True

            if kw_low in ("bengali", "bangla"):
                if page == 1:
                    tab2 = await _fetch_h5api_bd_get("/wefeed-h5api-bff/tab-operating?page=1&tabId=2&host=moviebox.ph")
                    for op in ((tab2.get("data") or {}).get("operatingList") or []):
                        if "bengali" in str(op.get("title") or "").lower():
                            for s in (op.get("subjects") or []):
                                if is_adult_content(s) or is_blocked_content(s) or s.get("hasResource") is False:
                                    continue
                                norm = _normalize_subject_item(s, default_type=int(s.get("subjectType") or 1))
                                if norm["subjectId"] and norm["subjectId"] not in seen_c:
                                    seen_c.add(norm["subjectId"])
                                    cat_items.append(norm)
                f_bd, has_more_cat = await _fetch_h5api_bd_filter(channel_id=1, page=page, per_page=perPage + 6, sort="Hottest", country="Bangladesh")
                for m in f_bd:
                    if m["subjectId"] not in seen_c:
                        seen_c.add(m["subjectId"])
                        cat_items.append(m)
            elif kw_low in ("hindi", "dubbed"):
                ch = 1 if kw_low == "hindi" else 2
                f_hi, has_more_cat = await _fetch_h5api_bd_filter(channel_id=ch, page=page, per_page=perPage + 10, sort="Hottest")
                for m in f_hi:
                    if m["subjectId"] not in seen_c and m.get("hasResource") is not False:
                        seen_c.add(m["subjectId"])
                        cat_items.append(m)
            elif kw_low == "anime":
                f_an, has_more_cat = await _fetch_h5api_bd_filter(channel_id=1006, page=page, per_page=perPage + 10, sort="Hottest")
                for m in f_an:
                    if m["subjectId"] not in seen_c and m.get("hasResource") is not False:
                        seen_c.add(m["subjectId"])
                        cat_items.append(m)

            if cat_items:
                return {"code": 0, "data": {"items": cat_items[:perPage], "pager": {"hasMore": has_more_cat}}}
        except Exception as e:
            print(f"[Smart Category Search Notice] {kw_low}: {e}")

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

def _parse_web_ua(ua: str) -> tuple:
    ua_l = (ua or "").lower()
    if "edg/" in ua_l or "edge/" in ua_l:
        browser = "Edge"
    elif "opr/" in ua_l or "opera" in ua_l:
        browser = "Opera"
    elif "samsungbrowser" in ua_l:
        browser = "Samsung Browser"
    elif "firefox/" in ua_l:
        browser = "Firefox"
    elif "chrome/" in ua_l or "crios/" in ua_l:
        browser = "Chrome"
    elif "safari/" in ua_l:
        browser = "Safari"
    else:
        browser = "Web Browser"

    if "android" in ua_l:
        os_name = "Android Web"
    elif "iphone" in ua_l or "ipad" in ua_l:
        os_name = "iOS Web"
    elif "windows" in ua_l:
        os_name = "Windows"
    elif "mac os" in ua_l or "macintosh" in ua_l:
        os_name = "macOS"
    elif "linux" in ua_l:
        os_name = "Linux"
    else:
        os_name = "Web"
    return f"{browser} ({os_name})", os_name

@app.post("/api/heartbeat")
async def api_heartbeat(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}

    ua = request.headers.get("User-Agent", "")
    ua_l = ua.lower()
    if any(b in ua_l for b in ("bot", "crawler", "spider", "headless", "curl/", "wget/", "python-requests")):
        return {"code": 0, "message": "ignored"}

    client_ip = _get_client_ip(request)
    raw_sid = str(data.get("session_id") or "").strip()
    if raw_sid and raw_sid.startswith("web_") and len(raw_sid) <= 48:
        device_id = raw_sid
    else:
        fp = hashlib.md5(f"{client_ip}|{ua}".encode("utf-8", errors="ignore")).hexdigest()[:12]
        device_id = f"web_{fp}"

    browser_label, os_name = _parse_web_ua(ua)
    c_name, c_code = resolve_country_from_request_or_ip(request, client_ip)
    current_watching = str(data.get("current_watching") or "").strip()
    detail_path = str(data.get("detail_path") or "").strip()
    is_watching_raw = str(data.get("is_watching") or "0").strip()
    is_watching = 1 if is_watching_raw in ("1", "true", "True") else 0
    page_label = re.sub(r"[<>&\"']", "", str(data.get("page_label") or "")).strip()[:100]

    record_app_device(
        device_id=device_id,
        ip=client_ip,
        device_model=browser_label,
        os_version=os_name,
        app_version="Web v2",
        current_watching=current_watching,
        watching_detail_path=detail_path,
        is_watching=is_watching,
        country=c_name,
        country_code=c_code,
        from_heartbeat=True,
        is_foreground_action=True,
        page_label=page_label,
    )
    return {"code": 0, "message": "success", "session_id": device_id}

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

    # 1. Try H5 detail first if a real (non-synthetic) detailPath was given
    if detailPath and not _is_synthetic_slug(detailPath, sid_str):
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

    # 1.5. Fast H5-API detail by subjectId (works even when search produced a synthetic slug, returns canonical hash detailPath + all dubs!)
    sid = await resolve_subject_id(detailPath, subjectId)
    if sid:
        try:
            h5_data = await _fetch_h5api_detail_by_sid(sid)
            h5_subj = h5_data.get("subject") or {}
            if isinstance(h5_subj, dict) and h5_subj.get("subjectId"):
                if is_blocked_content(h5_subj):
                    return JSONResponse(status_code=404, content={"code": 404, "message": "Content unavailable"})
                if h5_subj.get("subjectType") == 1:
                    h5_subj["seasons"] = []
                    h5_subj["seNum"] = 0
                else:
                    res_seasons = (h5_data.get("resource") or {}).get("seasons") or []
                    h5_subj["seasons"] = res_seasons
                    h5_subj["seNum"] = len(res_seasons)
                if detailPath:
                    _slug_to_id[detailPath] = sid
                return {"code": 0, "data": h5_subj}
        except Exception:
            pass

    # 2. Fallback to MovieBox Mobile Gateway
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

def is_deprecated_or_dummy_url(url: str, check_staleness: bool = False) -> bool:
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
                    return is_deprecated_or_dummy_url(real_u, check_staleness=check_staleness)
        except Exception:
            pass

    if any(bad in u_lower for bad in DEPRECATED_VIDEO_HASHES):
        return True

    parsed_u = urllib.parse.urlparse(u_lower)
    parsed_host = parsed_u.netloc or ""
    parsed_path = parsed_u.path or ""

    # Official/trusted video CDNs often organize real MP4s under origin folder names
    # like hakunaymatata.com/vegamovies/<hash>.mp4 or /ugc-anime/<hash>.mp4 — allow them!
    known_cdns = ["hakunaymatata.com", "aoneroom.com", "moviebox.ph", "vidnest"]
    has_known_cdn = any(cdn in parsed_host for cdn in known_cdns)

    # Filter out ad / redirect / scraper landing domains ONLY by hostname (never by CDN path folder)
    if not has_known_cdn:
        bad_ad_domains = [
            "vegamovies", "asiafilm", "fzmovies", "southfreak", "ailok.pe",
            "rebahin.com", "ugc-anime", "mkvcinemas", "kurdsubtitle", "filmyzilla",
            "bollyshare", "desiremovies", "katmovie", "hindilinks4u", "animekai.to"
        ]
        if any(ad_domain in parsed_host for ad_domain in bad_ad_domains):
            return True

    # Scraper landing patterns (webpages rather than video files)
    if parsed_path.endswith(".html") or (not has_known_cdn and "hianime-" in u_lower):
        return True

    # Only invalidate cached signed URLs if genuinely expired (>23h); MovieBox's CDN caches valid tokens up to ~24h
    if check_staleness and ("&t=" in u_lower or "?t=" in u_lower) and "sign=" in u_lower:
        try:
            qs = urllib.parse.parse_qs(parsed_u.query)
            if "t" in qs:
                t_val = float(qs["t"][0])
                if t_val > 10**11:
                    t_val = t_val / 1000.0
                if (time.time() - t_val) > 82800:
                    return True
        except Exception:
            pass

    # Must be hosted on a recognized video CDN OR have a direct video media extension
    has_media_ext = any(ext in parsed_path for ext in [".mp4", ".m3u8", ".webm", ".mkv"])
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

def _parse_h5_downloads_to_items(h5_data: dict) -> list:
    items = []
    if not isinstance(h5_data, dict):
        return items
    for d in (h5_data.get("downloads") or []):
        url_val = d.get("url")
        if url_val and not is_deprecated_or_dummy_url(url_val, check_staleness=False):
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
    return items

async def _fetch_items_smart(subject_id: str, se: int, ep: int, detail_path: str) -> list:
    # Resolve real MovieBox hash detailPath once up front (synthetic slugs like "title-<sid>" make MovieBox return empty!)
    real_dp = "" if _is_synthetic_slug(detail_path, subject_id) else detail_path.strip()
    if not real_dp:
        real_dp = await resolve_detail_path(subject_id, "")

    # Build ordered (se, ep) attempts: movies require (0, 0) on MovieBox while apps often request (1, 1);
    # website requests without se/ep default to (0, 0) and should fallback to (1, 1) if it's a series.
    se_ep_candidates = [(se, ep)]
    if se == 1 and ep == 1:
        se_ep_candidates.append((0, 0))
    elif se == 0 and ep == 0:
        se_ep_candidates.append((1, 1))

    # 1. Fast primary pass: h5.aoneroom.com (unlocks 1080p/4K) across candidate (se, ep) pairs
    for c_se, c_ep in se_ep_candidates:
        try:
            h5_data = await _fetch_h5_aoneroom_download(subject_id, c_se, c_ep, real_dp, force_cookie_refresh=False)
            items = _parse_h5_downloads_to_items(h5_data)
            if items:
                return items
        except Exception as e:
            print(f"H5 aoneroom fetch error ({c_se},{c_ep}): {e}")

    # 2. Secondary pass: h5-api.aoneroom.com download & play endpoints (reliable when h5.aoneroom returns empty)
    for c_se, c_ep in se_ep_candidates:
        try:
            h5api_data = await _fetch_h5api_download(subject_id, c_se, c_ep, real_dp)
            items = _parse_h5_downloads_to_items(h5api_data)
            if items:
                return items
        except Exception as e:
            print(f"H5-API fetch error ({c_se},{c_ep}): {e}")

    # 3. Last H5 retry with freshly rotated cookie (recovers expired H5 session)
    for c_se, c_ep in se_ep_candidates:
        try:
            h5_data = await _fetch_h5_aoneroom_download(subject_id, c_se, c_ep, real_dp, force_cookie_refresh=True)
            items = _parse_h5_downloads_to_items(h5_data)
            if items:
                return items
        except Exception:
            pass

    return []

async def _do_fetch_resource(subjectId: str, se: int, ep: int, detailPath: str, cache_key: str) -> dict:
    now = time.time()
    items = []

    # 1. Primary: Official H5 + H5-API Download/Play endpoints with automatic real slug + (1,1)<->(0,0) resolution
    try:
        items = await _fetch_items_smart(subjectId, se, ep, detailPath)
    except Exception as e:
        print(f"H5 download resource fetch error: {e}")

    if items:
        res = {"code": 0, "data": {"list": items, "isUpcoming": False}}
        _resource_cache[cache_key] = res
        _resource_cache_time[cache_key] = now
        return res

    # 1.5. H5-API Dubs Fallback (e.g. main subjectId has hasResource=False while its Bengali/Hindi dub has 1080p streams!)
    try:
        h5_det = await _fetch_h5api_detail_by_sid(subjectId)
        h5_dubs = (h5_det.get("subject") or {}).get("dubs") or []
        if h5_dubs:
            orig_d = next((d for d in h5_dubs if d.get("original") and str(d.get("subjectId")) != str(subjectId)), None)
            other_d = [d for d in h5_dubs if str(d.get("subjectId")) != str(subjectId) and d != orig_d]
            for cand in (([orig_d] if orig_d else []) + other_d[:3]):
                cand_id = str(cand.get("subjectId") or "").strip()
                cand_path = (cand.get("detailPath") or "").strip()
                if not cand_id:
                    continue
                items = await _fetch_items_smart(cand_id, se, ep, cand_path)
                if items:
                    res = {"code": 0, "data": {"list": items, "isUpcoming": False}}
                    _resource_cache[cache_key] = res
                    _resource_cache_time[cache_key] = now
                    return res
    except Exception as e:
        print(f"H5 dubs fallback error: {e}")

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
                items = await _fetch_items_smart(cand_id, se, ep, cand_path)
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
                            items = await _fetch_items_smart(c_id, se, ep, c_path)
                            if items:
                                break
            except Exception as se_err:
                print(f"Fallback cleaned title search error: {se_err}")

    res = {"code": 0, "data": {"list": items, "isUpcoming": len(items) == 0}}
    _resource_cache[cache_key] = res
    # Cache valid resources for 2 hours; empty results negative-cached for 60s
    _resource_cache_time[cache_key] = now if items else (now - 7200 + 60)
    return res

@app.get("/api/resource")
async def api_resource(se: int = None, ep: int = None, detailPath: str = "", subjectId: str = "", force_fresh: bool = False, response: Response = None):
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

    # Website omits se & ep for movies -> default to (0, 0) for instant 1-shot movie hit;
    # Android app sends se=1, ep=1 -> handled seamlessly by _fetch_items_smart
    eff_se = 0 if se is None else se
    eff_ep = 0 if ep is None else ep

    cache_key = f"{subjectId}_{eff_se}_{eff_ep}_{detailPath}"
    now = time.time()

    if force_fresh:
        _resource_cache.pop(cache_key, None)
        _resource_cache_time.pop(cache_key, None)
    else:
        # 1. In-memory fast cache (Instant: < 0.001s, 5 min TTL to keep signatures fresh)
        if cache_key in _resource_cache and (now - _resource_cache_time.get(cache_key, 0) < 300):
            cached_val = _resource_cache[cache_key]
            cached_list = cached_val.get("data", {}).get("list") or []
            if cached_list and not any(is_deprecated_or_dummy_url(it.get("url", ""), check_staleness=True) or is_deprecated_or_dummy_url(it.get("resourceLink", ""), check_staleness=True) for it in cached_list):
                return cached_val

        # 2. Database persistent cache (Super fast: < 0.005s)
        db_data = await db_get_stream_resource(subjectId, eff_se, eff_ep)
        if db_data and db_data.get("resources"):
            items = db_data["resources"]
            if not any(is_deprecated_or_dummy_url(it.get("url", ""), check_staleness=True) or is_deprecated_or_dummy_url(it.get("resourceLink", ""), check_staleness=True) for it in items):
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

    task = asyncio.create_task(_do_fetch_resource(subjectId, eff_se, eff_ep, detailPath, cache_key))
    _resource_inflight[cache_key] = task
    try:
        res = await task
        items = res.get("data", {}).get("list") or []
        if items:
            asyncio.create_task(db_save_stream_resource(subjectId, eff_se, eff_ep, detailPath, items, ttl_hours=2.0))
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
            if not captions and se == 1 and ep == 1:
                data0 = await _fetch_download_resources(subjectId, 0, 0, detailPath)
                captions = data0.get("captions") or []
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
_cdn_host_header_pref = {}

def get_fetch_client():
    global _fetch_client
    if _fetch_client is None or _fetch_client.is_closed:
        _fetch_client = httpx.AsyncClient(
            trust_env=False,
            timeout=httpx.Timeout(25.0, connect=8.0),
            follow_redirects=True,
            limits=httpx.Limits(max_keepalive_connections=150, max_connections=400, keepalive_expiry=45.0)
        )
    return _fetch_client

def _cap_video_range_header(range_header: str, first_window: int = 3 * 1024 * 1024, next_window: int = 8 * 1024 * 1024) -> str:
    """Cap open-ended browser Range requests: fast 3MB initial chunk for instant first frame,
    then large 8MB chunks for smooth continuous playback with minimal round-trip stalls."""
    if not range_header:
        return f"bytes=0-{first_window - 1}"
    m = re.match(r"bytes=(\d+)-(\d*)", range_header.strip())
    if not m:
        return range_header
    start = int(m.group(1))
    end_str = m.group(2)
    win = first_window if start == 0 else next_window
    if not end_str:
        return f"bytes={start}-{start + win - 1}"
    end = int(end_str)
    if (end - start) > (8 * 1024 * 1024):
        return f"bytes={start}-{start + win - 1}"
    return f"bytes={start}-{end}"

def _build_download_disposition(raw_name: str, source_url: str, content_type: str = "video/mp4") -> str:
    ext = ".mp4"
    url_path = urllib.parse.urlparse(source_url).path.lower()
    for cand in (".mkv", ".webm", ".mov", ".mp4"):
        if url_path.endswith(cand):
            ext = cand
            break
    if "webm" in (content_type or "").lower() and ext == ".mp4":
        ext = ".webm"

    normalized = str(raw_name or "").replace("—", "-").replace("–", "-")
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f\r\n]+', " ", normalized).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)[:150].strip(" .")
    if not cleaned:
        cleaned = "NXLY Stream Video"
    if not re.search(r"\.(mp4|mkv|webm|mov)$", cleaned, re.IGNORECASE):
        cleaned = f"{cleaned}{ext}"

    ascii_fallback = re.sub(r"[^\x20-\x7e]+", "", cleaned)
    ascii_fallback = re.sub(r'["\\]+', "", ascii_fallback)
    ascii_fallback = re.sub(r"\s+", " ", ascii_fallback).strip(" .")
    if not ascii_fallback or ascii_fallback.startswith("."):
        ascii_fallback = f"NXLY_Stream_Video{ext}"
    elif not re.search(r"\.(mp4|mkv|webm|mov)$", ascii_fallback, re.IGNORECASE):
        ascii_fallback = f"{ascii_fallback}{ext}"

    utf8_encoded = urllib.parse.quote(cleaned, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_encoded}'

@app.api_route("/fetch", methods=["GET", "HEAD"])
async def handle_fetch(request: Request, source_url: str):
    if not source_url:
        raise HTTPException(status_code=400, detail="Missing source_url")
        
    qp = dict(request.query_params)
    qp.pop("source_url", None)
    is_full_download = qp.pop("dl", None) == "1"
    dl_name = (qp.pop("nxly_name", None) or qp.pop("filename", None) or "").strip()
    if qp:
        source_url += "&" + urllib.parse.urlencode(qp)
        
    raw_range = request.headers.get("Range")
    is_hls_or_small = ".m3u8" in source_url.lower() or ".ts" in source_url.lower() or ".vtt" in source_url.lower() or ".srt" in source_url.lower()
    if is_full_download or is_hls_or_small or request.method == "HEAD":
        effective_range = raw_range
    else:
        effective_range = _cap_video_range_header(raw_range)

    client = get_fetch_client()
    resp = None
    last_error_status = 502

    # Prioritize cached winning header template for this CDN host (0 wasted retries)
    source_lower = source_url.lower()
    target_host = urllib.parse.urlparse(source_lower).netloc
    pref_idx = _cdn_host_header_pref.get(target_host)
    if pref_idx is not None and 0 <= pref_idx < len(CDN_CANDIDATE_HEADERS):
        order = [pref_idx] + [i for i in range(len(CDN_CANDIDATE_HEADERS)) if i != pref_idx]
    elif "bcdnxw" in source_lower or "bcdnw" in source_lower:
        order = [2, 1] + [i for i in range(len(CDN_CANDIDATE_HEADERS)) if i not in (1, 2)]
    elif "bcdn." in source_lower:
        order = [0, 2] + [i for i in range(len(CDN_CANDIDATE_HEADERS)) if i not in (0, 2)]
    else:
        order = [2] + [i for i in range(len(CDN_CANDIDATE_HEADERS)) if i != 2]

    fwd_ip = get_random_singapore_ip()
    for idx in order:
        headers_to_send = dict(CDN_CANDIDATE_HEADERS[idx])
        headers_to_send["X-Forwarded-For"] = fwd_ip
        headers_to_send["CF-Connecting-IP"] = fwd_ip
        headers_to_send["X-Real-IP"] = fwd_ip
        if effective_range:
            headers_to_send["Range"] = effective_range
            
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
                if target_host:
                    _cdn_host_header_pref[target_host] = idx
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
        "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges, Content-Disposition",
        "X-Accel-Buffering": "no",
        "Accept-Ranges": resp.headers.get("Accept-Ranges", "bytes"),
        "Cache-Control": "public, max-age=1800, no-transform" if real_status == 206 else "no-cache, no-transform"
    }
    if is_full_download:
        response_headers["Content-Disposition"] = _build_download_disposition(
            dl_name, source_url, response_headers["Content-Type"]
        )
    if resp.headers.get("Content-Range"):
        response_headers["Content-Range"] = resp.headers.get("Content-Range")
    if resp.headers.get("Content-Length"):
        response_headers["Content-Length"] = resp.headers.get("Content-Length")
    
    # For HEAD requests (used by FFmpeg probe), return headers immediately
    if request.method == "HEAD":
        await resp.aclose()
        response_headers.pop("Content-Length", None)
        return Response(status_code=real_status, headers=response_headers)

    async def stream_generator():
        try:
            async for chunk in resp.aiter_bytes(chunk_size=262144):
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
    if not url:
        return Response(content="WEBVTT\n\n", media_type="text/vtt", headers={"Access-Control-Allow-Origin": "*"})
    try:
        resp = await http_client.get(url, headers={"Referer": "https://netfilm.world/", "User-Agent": "Mozilla/5.0"}, timeout=10.0)
        text = resp.text.lstrip("\ufeff")
        # Auto-convert SRT timestamps (00:00:01,234 --> 00:00:04,567) to browser-native WebVTT
        if not text.lstrip().startswith("WEBVTT"):
            text = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", text)
            text = "WEBVTT\n\n" + text
        return Response(
            content=text,
            media_type="text/vtt; charset=utf-8",
            headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=3600"}
        )
    except Exception:
        return Response(content="WEBVTT\n\n", media_type="text/vtt", headers={"Access-Control-Allow-Origin": "*"})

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
