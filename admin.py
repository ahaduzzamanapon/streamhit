import os
import re
import json
import httpx
import time
import datetime
import asyncio
import secrets
import hashlib
import hmac
import urllib.parse
import aiomysql
from fastapi import APIRouter, Request, HTTPException, Response, UploadFile, File
from fastapi.responses import RedirectResponse, JSONResponse
from dotenv import load_dotenv

# Load env variables independently to prevent circular dependency loops
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
load_dotenv(env_path)

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "moviebox")
DEPLOY_SECRET = os.getenv("DEPLOY_SECRET", "streamhit_secret_update_2026")

router = APIRouter()

def generate_signed_token(username: str) -> str:
    expires = int(time.time()) + 86400  # 1 day
    payload = f"{username}:{expires}"
    sig = hmac.new(DEPLOY_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"

def verify_signed_token(token: str) -> str:
    if not token or "." not in token:
        return None
    try:
        payload, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(DEPLOY_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        username, expires_str = payload.split(":", 1)
        expires = int(expires_str)
        if time.time() > expires:
            return None
        return username
    except Exception:
        return None

def check_admin_auth(request: Request):
    token = request.headers.get("Authorization")
    if token and token.startswith("Bearer "):
        token = token[7:]
    else:
        token = request.cookies.get("admin_token")
        
    username = verify_signed_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    return {"username": username}

_login_failures = {} # client_ip -> {"count": int, "locked_until": float, "reset_time": float}

@router.post("/api/admin/login")
async def admin_login(data: dict, request: Request, response: Response):
    client_ip = (
        request.headers.get("cf-connecting-ip")
        or request.headers.get("x-real-ip")
        or (request.headers.get("x-forwarded-for", "").split(",")[0].strip())
        or (request.client.host if request.client else "unknown")
    )
    now = time.time()
    
    # Check brute force lockout
    lock_data = _login_failures.get(client_ip)
    if lock_data:
        if lock_data.get("locked_until", 0) > now:
            remaining = int(lock_data["locked_until"] - now)
            raise HTTPException(status_code=429, detail=f"Too many failed login attempts. IP locked out for {remaining} seconds.")
        elif lock_data.get("reset_time", 0) < now:
            _login_failures.pop(client_ip, None)

    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    
    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required")
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not available")
        
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM admins WHERE username = %s", (username,))
            admin = await cur.fetchone()
            
    salt = "streamfit_secure_salt_2026"
    h = hashlib.sha256((password + salt).encode('utf-8')).hexdigest()
    
    if not admin or admin["password_hash"] != h:
        entry = _login_failures.setdefault(client_ip, {"count": 0, "locked_until": 0, "reset_time": now + 900})
        entry["count"] += 1
        if entry["count"] >= 5:
            entry["locked_until"] = now + 900 # 15 min lock
            raise HTTPException(status_code=429, detail="Too many failed login attempts. Your IP has been locked out for 15 minutes.")
        
        # 1-second delay to defeat dictionary/brute-force scripts
        await asyncio.sleep(1.0)
        remaining = 5 - entry["count"]
        raise HTTPException(status_code=401, detail=f"Invalid username or password. ({remaining} attempts remaining)")
        
    # Successful login: reset attempts
    _login_failures.pop(client_ip, None)
    
    # Generate token
    token = generate_signed_token(username)
    
    response.set_cookie(key="admin_token", value=token, max_age=86400, httponly=True)
    return {"code": 0, "token": token, "message": "Login successful"}

@router.post("/api/admin/change-password")
async def admin_change_password(data: dict, request: Request):
    user_info = check_admin_auth(request)
    username = user_info["username"]
    
    current_pw = (data.get("current_password") or "").strip()
    new_pw = (data.get("new_password") or "").strip()
    
    if not current_pw or not new_pw:
        raise HTTPException(status_code=400, detail="Current and new passwords are required")
        
    if len(new_pw) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters long")
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not available")
        
    salt = "streamfit_secure_salt_2026"
    curr_hash = hashlib.sha256((current_pw + salt).encode('utf-8')).hexdigest()
    new_hash = hashlib.sha256((new_pw + salt).encode('utf-8')).hexdigest()
    
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM admins WHERE username = %s", (username,))
            admin = await cur.fetchone()
            if not admin or admin["password_hash"] != curr_hash:
                raise HTTPException(status_code=400, detail="Current password is incorrect")
                
            await cur.execute("UPDATE admins SET password_hash = %s WHERE username = %s", (new_hash, username))
            
    return {"code": 0, "message": "Password changed successfully"}

@router.post("/api/admin/logout")
async def admin_logout(request: Request, response: Response):
    response.delete_cookie("admin_token")
    return {"code": 0, "message": "Logged out successfully"}

@router.get("/api/admin/subjects/search")
async def admin_search_subjects(q: str, request: Request):
    check_admin_auth(request)
    q_clean = q.strip()
    if not q_clean:
        return {"list": [], "items": []}

    from main import get_db_pool, request_moviebox_mobile
    items = []
    existing_ids = set()
    pool = await get_db_pool()

    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("""
                        SELECT subject_id, title, cover, detail_path, subject_type 
                        FROM subjects 
                        WHERE title LIKE %s 
                        LIMIT 50
                    """, (f"%{q_clean}%",))
                    rows = await cur.fetchall()
                    for r in rows:
                        s_id = str(r["subject_id"])
                        items.append({
                            "subjectId": s_id,
                            "subject_id": s_id,
                            "title": r["title"],
                            "coverUrl": r.get("cover") or "",
                            "cover": r.get("cover") or "",
                            "detailPath": r.get("detail_path") or "",
                            "detail_path": r.get("detail_path") or "",
                            "subjectType": r.get("subject_type", 1),
                            "subject_type": r.get("subject_type", 1)
                        })
                        existing_ids.add(s_id)
        except Exception as dbe:
            print(f"DB search error: {dbe}")

    # Fallback to online search if DB has fewer than 5 items (so Naruto, Anime, etc. all show up)
    if len(items) < 5:
        try:
            search_res = await request_moviebox_mobile(
                "/wefeed-mobile-bff/subject-api/search",
                params={"keyword": q_clean, "page": 1, "pageSize": 20}
            )
            online_items = search_res.get("data", {}).get("items", []) or []
            for it in online_items:
                s_id = str(it.get("subjectId") or "")
                if s_id and s_id not in existing_ids:
                    cover_val = it.get("cover", {})
                    cover_url = cover_val.get("url") if isinstance(cover_val, dict) else str(cover_val or "")
                    items.append({
                        "subjectId": s_id,
                        "subject_id": s_id,
                        "title": it.get("title") or "Title",
                        "coverUrl": cover_url,
                        "cover": cover_url,
                        "detailPath": it.get("detailPath") or "",
                        "detail_path": it.get("detailPath") or "",
                        "subjectType": it.get("subjectType", 1),
                        "subject_type": it.get("subjectType", 1)
                    })
                    existing_ids.add(s_id)
        except Exception as se:
            print(f"Online search error: {se}")

    try:
        from main import _blocked_subject_ids, _blocked_titles
        for it in items:
            s_id = str(it.get("subjectId") or "")
            t_low = str(it.get("title") or "").strip().lower()
            it["isBlocked"] = (s_id in _blocked_subject_ids) or (t_low in _blocked_titles)
    except Exception:
        pass

    return {"list": items, "items": items}

# ── BLOCKED CONTENT MANAGEMENT (MOVIE & SERIES FILTER) ──────────────────
@router.get("/api/admin/blocked-contents")
async def admin_get_blocked_contents(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool:
        return {"code": 0, "items": []}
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
            await cur.execute("SELECT * FROM blocked_contents ORDER BY id DESC")
            rows = await cur.fetchall()
            for r in rows:
                if "created_at" in r and r["created_at"]:
                    r["created_at"] = str(r["created_at"])
            return {"code": 0, "items": rows}

@router.post("/api/admin/blocked-contents")
async def admin_add_blocked_content(data: dict, request: Request):
    check_admin_auth(request)
    subject_id = str(data.get("subjectId") or data.get("subject_id") or "").strip()
    title = str(data.get("title") or "").strip()
    if not title and not subject_id:
        raise HTTPException(status_code=400, detail="Title or Subject ID is required")
    
    subject_type = int(data.get("subjectType") or data.get("subject_type") or 1)
    cover = str(data.get("cover") or data.get("coverUrl") or "").strip()
    detail_path = str(data.get("detailPath") or data.get("detail_path") or "").strip()
    reason = str(data.get("reason") or "Blocked by Admin").strip()
    
    from main import get_db_pool, reload_blocked_contents, clear_all_content_caches
    pool = await get_db_pool()
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not available")
        
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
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

            if subject_id:
                await cur.execute("SELECT id FROM blocked_contents WHERE subject_id = %s", (subject_id,))
                existing = await cur.fetchone()
                if existing:
                    eid = existing[0] if isinstance(existing, tuple) else existing["id"]
                    await cur.execute("""
                        UPDATE blocked_contents
                        SET title = %s, subject_type = %s, cover = %s, detail_path = %s, reason = %s
                        WHERE id = %s
                    """, (title, subject_type, cover, detail_path, reason, eid))
                else:
                    await cur.execute("""
                        INSERT INTO blocked_contents (subject_id, title, subject_type, cover, detail_path, reason)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (subject_id, title, subject_type, cover, detail_path, reason))
            else:
                clean_title = title.strip()
                await cur.execute("SELECT id FROM blocked_contents WHERE LOWER(title) = %s", (clean_title.lower(),))
                existing = await cur.fetchone()
                if existing:
                    eid = existing[0] if isinstance(existing, tuple) else existing["id"]
                    await cur.execute("UPDATE blocked_contents SET reason = %s WHERE id = %s", (reason, eid))
                else:
                    await cur.execute("""
                        INSERT INTO blocked_contents (subject_id, title, subject_type, cover, detail_path, reason)
                        VALUES (NULL, %s, %s, %s, %s, %s)
                    """, (clean_title, subject_type, cover, detail_path, reason))
            
    await reload_blocked_contents()
    clear_all_content_caches()
    return {"code": 0, "message": f"'{title or subject_id}' ব্লক করা হয়েছে। এটি অ্যাপ বা ওয়েবসাইট থেকে সম্পূর্ণ মুছে ফেলা হয়েছে।"}

@router.post("/api/admin/blocked-contents/delete")
async def admin_delete_blocked_content(data: dict, request: Request):
    check_admin_auth(request)
    item_id = data.get("id")
    subject_id = str(data.get("subjectId") or data.get("subject_id") or "").strip()
    title = str(data.get("title") or "").strip()
    
    from main import get_db_pool, reload_blocked_contents, clear_all_content_caches
    pool = await get_db_pool()
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not available")
        
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            if item_id:
                await cur.execute("DELETE FROM blocked_contents WHERE id = %s", (item_id,))
            elif subject_id:
                await cur.execute("DELETE FROM blocked_contents WHERE subject_id = %s", (subject_id,))
            elif title:
                await cur.execute("DELETE FROM blocked_contents WHERE title = %s", (title,))
                
    await reload_blocked_contents()
    clear_all_content_caches()
    return {"code": 0, "message": "মুভি/সিরিজ সফলভাবে আনব্লক করা হয়েছে।"}

@router.get("/api/admin/banners")
async def admin_get_banners(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: return {"list": []}
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM banners ORDER BY created_at DESC")
            rows = await cur.fetchall()
            items = []
            for r in rows:
                items.append({
                    "subjectId": r["subject_id"],
                    "title": r["title"],
                    "coverUrl": r["image_url"],
                    "detailPath": r["detail_path"],
                    "subjectType": r["subject_type"]
                })
            return {"list": items}

@router.post("/api/admin/banners")
async def admin_add_banner(data: dict, request: Request):
    check_admin_auth(request)
    subject_id = data.get("subjectId")
    title = data.get("title")
    cover_url = data.get("coverUrl")
    detail_path = data.get("detailPath")
    subject_type = int(data.get("subjectType", 1))
    
    if not subject_id or not title:
        raise HTTPException(status_code=400, detail="Missing required parameters")
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("""
                INSERT INTO banners (subject_id, title, image_url, detail_path, subject_type)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    title=VALUES(title),
                    image_url=VALUES(image_url),
                    detail_path=VALUES(detail_path),
                    subject_type=VALUES(subject_type)
            """, (subject_id, title, cover_url, detail_path, subject_type))
            
    return {"code": 0, "message": "Banner added/updated successfully"}

@router.delete("/api/admin/banners/{subject_id}")
async def admin_delete_banner(subject_id: str, request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM banners WHERE subject_id = %s", (subject_id,))
    return {"code": 0, "message": "Banner deleted successfully"}

@router.get("/api/admin/notifications")
async def admin_get_notifications(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: return {"list": []}
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 50")
            rows = await cur.fetchall()
            items = []
            for r in rows:
                items.append({
                    "id": r["id"],
                    "title": r["title"],
                    "message": r["message"],
                    "subjectId": r["subject_id"],
                    "createdAt": r["createdAt"].isoformat() if hasattr(r, "createdAt") and hasattr(r["createdAt"], "isoformat") else str(r["created_at"])
                })
            return {"list": items}

@router.get("/api/notifications/latest")
async def public_get_latest_notification():
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: return {"notification": None}
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 1")
            row = await cur.fetchone()
            if not row:
                return {"notification": None}
            return {
                "notification": {
                    "id": row["id"],
                    "title": row["title"],
                    "message": row["message"],
                    "subjectId": row["subject_id"]
                }
            }

@router.post("/api/admin/version")
async def admin_update_version(data: dict, request: Request):
    check_admin_auth(request)
    version_code = int(data.get("versionCode") or data.get("version_code") or 0)
    version_name = data.get("versionName") or data.get("version_name")
    apk_url = data.get("apkUrl") or data.get("apk_url")
    must_update = bool(data.get("mustUpdate", data.get("must_update", False)))
    release_notes = data.get("releaseNotes") or data.get("release_notes", "")
    
    if not version_code or not version_name or not apk_url:
        raise HTTPException(status_code=400, detail="Version code, name and APK URL are required")
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS app_versions (
                    version_code INT PRIMARY KEY,
                    version_name VARCHAR(50) NOT NULL,
                    apk_url TEXT NOT NULL,
                    must_update BOOLEAN DEFAULT FALSE,
                    release_notes TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await cur.execute("""
                INSERT INTO app_versions (version_code, version_name, apk_url, must_update, release_notes)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    version_name=VALUES(version_name),
                    apk_url=VALUES(apk_url),
                    must_update=VALUES(must_update),
                    release_notes=VALUES(release_notes)
            """, (version_code, version_name, apk_url, must_update, release_notes))
            
    return {"code": 0, "message": "App version configuration saved"}

@router.post("/api/admin/version/upload")
async def admin_upload_apk(request: Request, file: UploadFile = File(...)):
    check_admin_auth(request)
    if not file.filename.endswith(".apk"):
        raise HTTPException(status_code=400, detail="Only APK files are allowed")
        
    upload_dir = os.path.join(base_dir, "public", "uploads", "apks")
    os.makedirs(upload_dir, exist_ok=True)
    
    filename = "app-release.apk"
    dest_path = os.path.join(upload_dir, filename)
    
    with open(dest_path, "wb") as f:
        while content := await file.read(1024 * 1024):
            f.write(content)
            
    apk_url = f"/uploads/apks/{filename}"
    return {"code": 0, "apkUrl": apk_url, "message": "APK uploaded successfully"}

@router.get("/api/app/version")
async def public_get_app_version():
    from main import get_db_pool
    default_version = {
        "versionCode": 39,
        "versionName": "1.0.39",
        "apkUrl": "https://nxly.online/uploads/apks/NXLY-Stream-v1.0.39.apk",
        "mustUpdate": True,
        "releaseNotes": "✨ জরুরি আপডেট v1.0.39:\n\n✅ ডাউনলোড কোয়ালিটি ফিক্স (360p সিলেক্ট করলে এখন সঠিক 360p ডাউনলোড হবে)।\n✅ Landscape প্লেয়ারে নোটিফিকেশন বার টানলে সাউন্ড/ব্রাইটনেস কমা ফিক্স।\n✅ ২০ মিনিটের ফোর্সড শেয়ার পপআপ রিমুভ ও প্লেয়ারের নিচের অ্যাডের সাউন্ড মিউট।\n✅ ফোনে স্পন্সর ব্রাউজার সাপোর্ট + ৪৫ সেকেন্ড অ্যাড কুলডাউন (র‍্যাম রিসেট ফিক্স)।\n✅ লাইভ ক্র্যাশ রিপোর্টারের DeadSystemException ফিক্স ও আরও স্মুথ পারফরম্যান্স।"
    }
    fallback_data = {
        "version": default_version,
        "version_code": default_version["versionCode"],
        "version_name": default_version["versionName"],
        "apk_url": default_version["apkUrl"],
        "must_update": default_version["mustUpdate"],
        "release_notes": default_version["releaseNotes"]
    }
    pool = await get_db_pool()
    if not pool: return fallback_data
    try:
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS app_versions (
                        version_code INT PRIMARY KEY,
                        version_name VARCHAR(50) NOT NULL,
                        apk_url TEXT NOT NULL,
                        must_update BOOLEAN DEFAULT FALSE,
                        release_notes TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await cur.execute("SELECT * FROM app_versions ORDER BY version_code DESC LIMIT 1")
                row = await cur.fetchone()
                if not row:
                    return fallback_data
                apk_url = row["apk_url"]
                if "app-release.apk" in apk_url:
                    apk_url = apk_url.replace("app-release.apk", "NXLY-Stream.apk")
                return {
                    "version": {
                        "versionCode": row["version_code"],
                        "versionName": row["version_name"],
                        "apkUrl": apk_url,
                        "mustUpdate": bool(row["must_update"]),
                        "releaseNotes": row["release_notes"]
                    },
                    "version_code": row["version_code"],
                    "version_name": row["version_name"],
                    "apk_url": apk_url,
                    "must_update": bool(row["must_update"]),
                    "release_notes": row["release_notes"]
                }
    except Exception:
        return fallback_data

@router.get("/api/app/download")
async def public_download_latest():
    # Direct access is blocked to prevent bot scraping; redirect to human verification download page
    return RedirectResponse(url="/download")

import json

@router.get("/api/admin/sports")
async def admin_get_sports(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    items = []
    if pool:
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT * FROM live_sports ORDER BY created_at DESC")
                rows = await cur.fetchall()
                for r in rows:
                    try:
                        links = json.loads(r["stream_links"])
                    except Exception:
                        links = []
                    items.append({
                        "id": r["id"],
                        "title": r["title"],
                        "logo": r["logo"] or "",
                        "team1Name": r["team1_name"] or "",
                        "team1Logo": r["team1_logo"] or "",
                        "team2Name": r["team2_name"] or "",
                        "team2Logo": r["team2_logo"] or "",
                        "streamLinks": links,
                        "referer": r["referer"] or "",
                        "origin": r["origin"] or "",
                        "useBdProxy": bool(r["use_bd_proxy"]),
                        "isCustom": True
                    })
    
    aggregated = []
    try:
        from sports_updater import get_live_sports_data_async
        agg_data = await get_live_sports_data_async(pool=None)
        aggregated = agg_data.get("list", [])
    except Exception as e:
        logger.debug(f"Admin fetch aggregated sports error: {e}")

    return {
        "list": items,
        "aggregated": aggregated,
        "total_matches": len(items) + len(aggregated),
        "live_count": len([x for x in aggregated if x.get("status") == "live"]) + len(items)
    }

@router.post("/api/admin/sports/sync")
async def admin_sync_sports(request: Request):
    check_admin_auth(request)
    try:
        from sports_updater import get_live_sports_data_async
        from main import get_db_pool
        pool = await get_db_pool()
        data = await get_live_sports_data_async(pool=pool, force_refresh=True)
        return {
            "success": True,
            "message": "Live sports synchronized successfully",
            "total": data.get("total_matches", 0),
            "live_count": data.get("live_count", 0),
            "upcoming_count": data.get("upcoming_count", 0)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/admin/sports")
async def admin_save_sport(data: dict, request: Request):
    check_admin_auth(request)
    sport_id = data.get("id")
    title = data.get("title")
    logo = data.get("logo")
    team1_name = data.get("team1Name")
    team1_logo = data.get("team1Logo")
    team2_name = data.get("team2Name")
    team2_logo = data.get("team2Logo")
    stream_links = data.get("streamLinks")
    referer = data.get("referer")
    origin = data.get("origin")
    use_bd_proxy = bool(data.get("useBdProxy", True))
    
    if not title or not stream_links:
        raise HTTPException(status_code=400, detail="Title and stream links are required")
        
    if isinstance(stream_links, (list, dict)):
        stream_links_str = json.dumps(stream_links)
    else:
        stream_links_str = str(stream_links)
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            if sport_id:
                await cur.execute("""
                    UPDATE live_sports 
                    SET title=%s, logo=%s, team1_name=%s, team1_logo=%s, team2_name=%s, team2_logo=%s, 
                        stream_links=%s, referer=%s, origin=%s, use_bd_proxy=%s
                    WHERE id=%s
                """, (title, logo, team1_name, team1_logo, team2_name, team2_logo, 
                      stream_links_str, referer, origin, use_bd_proxy, int(sport_id)))
            else:
                await cur.execute("""
                    INSERT INTO live_sports (title, logo, team1_name, team1_logo, team2_name, team2_logo, stream_links, referer, origin, use_bd_proxy)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (title, logo, team1_name, team1_logo, team2_name, team2_logo, 
                      stream_links_str, referer, origin, use_bd_proxy))
                      
    return {"code": 0, "message": "Live sport saved successfully"}

@router.delete("/api/admin/sports/{sport_id}")
async def admin_delete_sport(sport_id: int, request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM live_sports WHERE id = %s", (sport_id,))
    return {"code": 0, "message": "Live sport deleted successfully"}

@router.get("/api/admin/tv-channels")
async def admin_get_tv_channels(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: return {"list": []}
    
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM live_tv_channels ORDER BY created_at DESC")
            rows = await cur.fetchall()
            
            items = []
            for r in rows:
                try:
                    links = json.loads(r["stream_links"])
                except Exception:
                    links = []
                items.append({
                    "id": r["id"],
                    "name": r["name"],
                    "logo": r["logo"] or "",
                    "category": r["category"] or "General",
                    "streamLinks": links,
                    "referer": r["referer"] or "",
                    "origin": r["origin"] or "",
                    "useBdProxy": bool(r["use_bd_proxy"])
                })
            return {"list": items}

@router.get("/api/sports/list")
@router.get("/api/sports/live")
async def public_get_sports():
    try:
        from sports_updater import get_live_sports_data_async
        from main import get_db_pool
        pool = await get_db_pool()
        return await get_live_sports_data_async(pool=pool)
    except Exception as e:
        logger.error(f"Error fetching live sports: {e}")
        return {"code": 0, "total_matches": 0, "live_count": 0, "upcoming_count": 0, "matches": [], "list": []}

@router.get("/api/tv/channels")
async def public_get_tv_channels():
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: return {"code": 0, "list": []}
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM live_tv_channels ORDER BY created_at DESC")
            rows = await cur.fetchall()
            items = []
            for r in rows:
                try:
                    links = json.loads(r["stream_links"])
                except Exception:
                    links = []
                items.append({
                    "id": r["id"],
                    "name": r["name"],
                    "logo": r["logo"] or "",
                    "category": r["category"] or "General",
                    "streamLinks": links,
                    "referer": r["referer"] or "",
                    "origin": r["origin"] or "",
                    "useBdProxy": bool(r["use_bd_proxy"])
                })
            return {"code": 0, "list": items}

@router.post("/api/admin/tv-channels")
async def admin_save_tv_channel(data: dict, request: Request):
    check_admin_auth(request)
    channel_id = data.get("id")
    name = data.get("name")
    logo = data.get("logo")
    category = data.get("category") or "General"
    stream_links = data.get("streamLinks")
    referer = data.get("referer")
    origin = data.get("origin")
    use_bd_proxy = bool(data.get("useBdProxy", True))
    
    if not name or not stream_links:
        raise HTTPException(status_code=400, detail="Channel name and stream links are required")
        
    if isinstance(stream_links, (list, dict)):
        stream_links_str = json.dumps(stream_links)
    else:
        stream_links_str = str(stream_links)
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            if channel_id:
                await cur.execute("""
                    UPDATE live_tv_channels 
                    SET name=%s, logo=%s, category=%s, stream_links=%s, referer=%s, origin=%s, use_bd_proxy=%s
                    WHERE id=%s
                """, (name, logo, category, stream_links_str, referer, origin, use_bd_proxy, int(channel_id)))
            else:
                await cur.execute("""
                    INSERT INTO live_tv_channels (name, logo, category, stream_links, referer, origin, use_bd_proxy)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (name, logo, category, stream_links_str, referer, origin, use_bd_proxy))
                
    return {"code": 0, "message": "Live TV channel saved successfully"}

@router.delete("/api/admin/tv-channels/{channel_id}")
async def admin_delete_tv_channel(channel_id: int, request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM live_tv_channels WHERE id = %s", (channel_id,))
    return {"code": 0, "message": "Live TV channel deleted successfully"}

def parse_m3u_text(text: str) -> list:
    channels = []
    lines = text.splitlines()
    
    current_extinf = None
    
    tvg_name_regex = re.compile(r'tvg-name=["\']([^"\']+)["\']', re.IGNORECASE)
    tvg_logo_regex = re.compile(r'tvg-logo=["\']([^"\']+)["\']', re.IGNORECASE)
    group_title_regex = re.compile(r'group-title=["\']([^"\']+)["\']', re.IGNORECASE)
    
    for line in lines:
        line_strip = line.strip()
        if not line_strip:
            continue
            
        if line_strip.startswith("#EXTINF:"):
            name = ""
            if "," in line_strip:
                name = line_strip.rsplit(",", 1)[1].strip()
                
            tvg_name_match = tvg_name_regex.search(line_strip)
            tvg_logo_match = tvg_logo_regex.search(line_strip)
            group_title_match = group_title_regex.search(line_strip)
            
            tvg_name = tvg_name_match.group(1).strip() if tvg_name_match else name
            logo = tvg_logo_match.group(1).strip() if tvg_logo_match else ""
            category = group_title_match.group(1).strip() if group_title_match else "General"
            
            if not tvg_name and name:
                tvg_name = name
            if not tvg_name:
                tvg_name = "Unknown Channel"
                
            current_extinf = {
                "name": tvg_name,
                "logo": logo,
                "category": category
            }
        elif line_strip.startswith("#"):
            continue
        else:
            if current_extinf:
                current_extinf["url"] = line_strip
                channels.append(current_extinf)
                current_extinf = None
                
    return channels

@router.post("/api/admin/tv-channels/parse-m3u")
async def admin_parse_m3u_endpoint(data: dict, request: Request):
    check_admin_auth(request)
    url = data.get("url", "").strip()
    content = data.get("content", "").strip()
    
    if not url and not content:
        raise HTTPException(status_code=400, detail="M3U URL or content is required")
        
    if url:
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=15.0) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    raise HTTPException(status_code=400, detail=f"Failed to fetch M3U: Status {resp.status_code}")
                content = resp.text
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to fetch M3U URL: {e}")
            
    parsed = parse_m3u_text(content)
    return {"code": 0, "list": parsed}

@router.post("/api/admin/tv-channels/import")
async def admin_import_tv_channels(data: dict, request: Request):
    check_admin_auth(request)
    channels = data.get("channels")
    if not channels or not isinstance(channels, list):
        raise HTTPException(status_code=400, detail="Channels list is required")
        
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool: raise HTTPException(status_code=500, detail="DB Pool not ready")
    
    skipped = 0
    added = 0
    updated = 0
    
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            for ch in channels:
                name = ch.get("name", "").strip()
                logo = ch.get("logo", "").strip()
                category = ch.get("category", "").strip() or "General"
                url = ch.get("url", "").strip()
                
                if not name or not url:
                    continue
                    
                await cur.execute("SELECT * FROM live_tv_channels WHERE name = %s", (name,))
                existing = await cur.fetchone()
                
                if existing:
                    try:
                        links = json.loads(existing["stream_links"])
                    except Exception:
                        links = []
                        
                    has_url = any(l.get("url") == url for l in links)
                    if has_url:
                        skipped += 1
                        continue
                        
                    label = f"Link {len(links) + 1}"
                    links.append({"label": label, "url": url})
                    links_str = json.dumps(links)
                    
                    await cur.execute("""
                        UPDATE live_tv_channels 
                        SET stream_links = %s
                        WHERE id = %s
                    """, (links_str, existing["id"]))
                    updated += 1
                else:
                    links = [{"label": "Link 1", "url": url}]
                    links_str = json.dumps(links)
                    await cur.execute("""
                        INSERT INTO live_tv_channels (name, logo, category, stream_links, referer, origin, use_bd_proxy)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (name, logo, category, links_str, "", "", True))
                    added += 1
                    
    return {
        "code": 0,
        "message": f"Import completed successfully. Added: {added}, Updated (link added): {updated}, Skipped (duplicate): {skipped}"
    }

@router.get("/api/admin/ad/stats")
async def admin_ad_stats(request: Request):
    check_admin_auth(request)
    from main import get_sponsor_ad_stats
    return get_sponsor_ad_stats()

@router.post("/api/admin/ad/config")
async def admin_save_ad_config(request: Request):
    check_admin_auth(request)
    data = await request.json()
    from main import set_sponsor_setting
    import json
    if "sponsor_url" in data:
        set_sponsor_setting("sponsor_url", str(data["sponsor_url"]).strip())
    if "enabled" in data:
        set_sponsor_setting("enabled", "1" if data["enabled"] else "0")
    if "phone_open_in_browser" in data:
        set_sponsor_setting("phone_open_in_browser", "1" if data["phone_open_in_browser"] else "0")
    if "phone_browser_stay_seconds" in data:
        try:
            stay_sec = max(0, min(120, int(data["phone_browser_stay_seconds"])))
            set_sponsor_setting("phone_browser_stay_seconds", str(stay_sec))
        except Exception:
            pass
    if "duration" in data:
        try:
            dur = max(3, min(300, int(data["duration"])))
            set_sponsor_setting("duration", str(dur))
            set_sponsor_setting("duration_clicked", str(dur))
        except Exception:
            pass
    if "duration_clicked" in data:
        try:
            dur_c = max(3, min(300, int(data["duration_clicked"])))
            set_sponsor_setting("duration_clicked", str(dur_c))
            set_sponsor_setting("duration", str(dur_c))
        except Exception:
            pass
    if "duration_no_click" in data:
        try:
            dur_nc = max(5, min(300, int(data["duration_no_click"])))
            set_sponsor_setting("duration_no_click", str(dur_nc))
        except Exception:
            pass
    if "playback_interval_minutes" in data:
        try:
            p_int = max(1, min(180, int(data["playback_interval_minutes"])))
            set_sponsor_setting("playback_interval_minutes", str(p_int))
        except Exception:
            pass
    if "placements" in data and isinstance(data["placements"], dict):
        try:
            set_sponsor_setting("placements_json", json.dumps(data["placements"]))
            for k, v in data["placements"].items():
                if isinstance(v, dict):
                    if "enabled" in v:
                        set_sponsor_setting(f"placement_{k}_enabled", "1" if v["enabled"] else "0")
                    if "url" in v:
                        set_sponsor_setting(f"placement_{k}_url", str(v["url"]).strip())
                    if "interval_minutes" in v:
                        set_sponsor_setting(f"placement_{k}_interval", str(v["interval_minutes"]))
        except Exception as e:
            print(f"[AdminAdConfig] Placements save error: {e}")
    if "player_webview" in data and isinstance(data["player_webview"], dict):
        try:
            pw = data["player_webview"]
            if "enabled" in pw:
                set_sponsor_setting("player_webview_enabled", "1" if pw["enabled"] else "0")
            if "hide_for_vip" in pw:
                set_sponsor_setting("player_webview_hide_for_vip", "1" if pw["hide_for_vip"] else "0")
            if "refresh_seconds" in pw:
                rs = max(5, min(300, int(pw["refresh_seconds"])))
                set_sponsor_setting("player_webview_refresh_seconds", str(rs))
            if "urls" in pw:
                raw_list = pw["urls"]
                if isinstance(raw_list, str):
                    raw_list = raw_list.splitlines()
                cleaned_urls = []
                if isinstance(raw_list, list):
                    for item in raw_list:
                        u = str(item or "").strip()
                        if u and not u.startswith(("http://", "https://")):
                            u = "https://" + u
                        if u and (u.startswith("http://") or u.startswith("https://")) and u not in cleaned_urls:
                            cleaned_urls.append(u)
                set_sponsor_setting("player_webview_urls", json.dumps(cleaned_urls))
        except Exception as e:
            print(f"[AdminAdConfig] Player WebView save error: {e}")
    if "web_ads" in data and isinstance(data["web_ads"], dict):
        try:
            import re
            wa = data["web_ads"]
            if "enabled" in wa:
                set_sponsor_setting("web_ads_enabled", "1" if wa["enabled"] else "0")
            if "monetag_ipp_enabled" in wa:
                set_sponsor_setting("web_monetag_ipp_enabled", "1" if wa["monetag_ipp_enabled"] else "0")
            if "monetag_ipp_zone" in wa:
                z = re.sub(r"\D+", "", str(wa["monetag_ipp_zone"] or ""))
                if z:
                    set_sponsor_setting("web_monetag_ipp_zone", z)
            if "monetag_vignette_enabled" in wa:
                set_sponsor_setting("web_monetag_vignette_enabled", "1" if wa["monetag_vignette_enabled"] else "0")
            if "monetag_vignette_zone" in wa:
                z = re.sub(r"\D+", "", str(wa["monetag_vignette_zone"] or ""))
                if z:
                    set_sponsor_setting("web_monetag_vignette_zone", z)
            if "adsense_enabled" in wa:
                set_sponsor_setting("web_adsense_enabled", "1" if wa["adsense_enabled"] else "0")
        except Exception as e:
            print(f"[AdminAdConfig] Web Ads save error: {e}")
    return {"code": 0, "status": "ok"}

@router.post("/api/admin/vip/pause-toggle")
async def admin_toggle_global_vip_pause(request: Request):
    check_admin_auth(request)
    data = await request.json()
    paused = bool(data.get("paused", False))
    from main import set_global_vip_paused
    return set_global_vip_paused(paused)

@router.get("/api/admin/vip/pause-status")
async def admin_get_global_vip_pause_status(request: Request):
    check_admin_auth(request)
    from main import get_global_vip_pause_state
    st = get_global_vip_pause_state()
    return {"code": 0, **st}

@router.get("/api/admin/referrals/stats")
async def admin_referral_stats(request: Request):
    check_admin_auth(request)
    from main import get_referral_admin_stats
    return get_referral_admin_stats()

@router.post("/api/admin/referrals/grant-vip")
async def admin_grant_vip(request: Request):
    check_admin_auth(request)
    data = await request.json()
    referral_code = str(data.get("referral_code") or "").strip()
    action = str(data.get("action") or "grant").strip().lower()
    if action == "revoke":
        device_id = str(data.get("device_id") or data.get("referral_device_id") or "").strip()
        from main import revoke_vip_by_referral_code
        return revoke_vip_by_referral_code(referral_code, device_id=device_id)
    days = data.get("days", 3)
    mode = str(data.get("mode") or "add").strip().lower()
    from main import grant_vip_by_referral_code
    return grant_vip_by_referral_code(referral_code, days, mode=mode)

@router.get("/api/admin/popup")
async def admin_get_popup(request: Request):
    check_admin_auth(request)
    from main import get_app_popup_config
    return get_app_popup_config()

@router.post("/api/admin/popup")
async def admin_save_popup(request: Request):
    check_admin_auth(request)
    data = await request.json()
    from main import set_app_popup_setting
    if "enabled" in data:
        set_app_popup_setting("enabled", "1" if data["enabled"] else "0")
    if "title" in data:
        set_app_popup_setting("title", str(data["title"]).strip())
    if "message" in data:
        set_app_popup_setting("message", str(data["message"]).strip())
    if "image_url" in data:
        set_app_popup_setting("image_url", str(data["image_url"]).strip())
    if "show_cancel" in data:
        set_app_popup_setting("show_cancel", "1" if data["show_cancel"] else "0")
    if "cancel_text" in data:
        set_app_popup_setting("cancel_text", str(data["cancel_text"]).strip())
    if "btn1_text" in data:
        set_app_popup_setting("btn1_text", str(data["btn1_text"]).strip())
    if "btn1_url" in data:
        set_app_popup_setting("btn1_url", str(data["btn1_url"]).strip())
    if "btn2_enabled" in data:
        set_app_popup_setting("btn2_enabled", "1" if data["btn2_enabled"] else "0")
    if "btn2_text" in data:
        set_app_popup_setting("btn2_text", str(data["btn2_text"]).strip())
    if "btn2_url" in data:
        set_app_popup_setting("btn2_url", str(data["btn2_url"]).strip())
    return {"code": 0, "status": "ok"}

@router.get("/api/admin/active-users")
async def get_active_users(request: Request):
    check_admin_auth(request)
    from main import get_active_users_stats
    return get_active_users_stats()

@router.get("/api/admin/app-users")
async def get_app_users_admin(request: Request, limit: int = 5000, country: str = ""):
    check_admin_auth(request)
    from main import get_app_users_list
    return get_app_users_list(limit=limit, country_filter=country)

@router.post("/api/admin/clear-app-users")
async def clear_app_users_admin(request: Request):
    check_admin_auth(request)
    from main import clear_all_app_installations
    success = clear_all_app_installations()
    return {"code": 0 if success else 500, "status": "ok" if success else "failed"}

# ── Reels / Shorts Creator Endpoints ──────────────────────────────────────────
reel_generator = None
try:
    import reel_generator
except Exception as _rg_err:
    print(f"[Admin] Notice: reel_generator lazy load: {_rg_err}")

def _get_reel_generator():
    global reel_generator
    if reel_generator is None:
        try:
            import reel_generator as rg
            reel_generator = rg
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Reel engine error: {e}")
    return reel_generator

@router.get("/api/admin/reels/seasons")
async def admin_reels_seasons(request: Request, detailPath: str = "", subjectId: str = ""):
    check_admin_auth(request)
    from main import api_season
    res = await api_season(detailPath=detailPath, subjectId=subjectId)
    return res

@router.get("/api/admin/reels/stream-url")
async def admin_reels_stream_url(request: Request, subjectId: str = "", detailPath: str = "", se: int = 1, ep: int = 1):
    check_admin_auth(request)
    from main import api_resource
    res = await api_resource(se=se, ep=ep, detailPath=detailPath, subjectId=subjectId)
    
    items = res.get("data", {}).get("list") or []
    # Filter for direct playable links
    resolutions = []
    best_url = ""
    
    for it in items:
        link = it.get("url") or it.get("resourceLink") or ""
        # If wrapped in /fetch, extract source_url if direct access is better, or keep fetch
        clean_link = link
        if "source_url=" in link:
            try:
                clean_link = urllib.parse.unquote(link.split("source_url=")[-1])
            except Exception:
                clean_link = link
                
        if clean_link:
            resolutions.append({
                "resolution": it.get("resolution", 720),
                "size": it.get("size", 0),
                "url": clean_link
            })
            if not best_url:
                best_url = clean_link
                
    # Prioritize 1080p and 720p H.264 streams which avoid 429 rate limits on CDN
    h264_links = [r for r in resolutions if "h265" not in r["url"].lower()]
    if h264_links:
        h264_links.sort(key=lambda x: (x["resolution"] == 1080, x["resolution"] == 720, x["resolution"]), reverse=True)
        best_url = h264_links[0]["url"]
    elif resolutions:
        best_url = resolutions[0]["url"]
        
    return {
        "code": 0,
        "best_url": best_url,
        "resolutions": resolutions
    }

@router.post("/api/admin/reels/start")
async def admin_reels_start(request: Request, data: dict):
    check_admin_auth(request)
    title = data.get("title", "").strip()
    stream_url = data.get("stream_url", "").strip()
    start_time = data.get("start_time", "00:00").strip()
    part_duration = int(data.get("part_duration", 60))
    num_parts = int(data.get("num_parts", 1))
    start_part_num = int(data.get("start_part_num", 1))
    top_text = data.get("top_text", "").strip()
    bottom_text = data.get("bottom_text", "").strip()
    anti_copyright = bool(data.get("anti_copyright", True))
    
    if not title:
        raise HTTPException(status_code=400, detail="Movie or Series title is required")
    if not stream_url:
        raise HTTPException(status_code=400, detail="Direct video or stream URL is required")
    if num_parts < 1 or num_parts > 30:
        raise HTTPException(status_code=400, detail="Number of reels must be between 1 and 30")
    if part_duration < 10 or part_duration > 600:
        raise HTTPException(status_code=400, detail="Part duration must be between 10s and 600s")
        
    rg = _get_reel_generator()
    job_id = rg.start_reel_job(
        title=title,
        stream_url=stream_url,
        start_time_str=start_time,
        part_duration=part_duration,
        num_parts=num_parts,
        start_part_num=start_part_num,
        top_text_custom=top_text,
        bottom_text_custom=bottom_text,
        anti_copyright=anti_copyright
    )
    
    return {
        "code": 0,
        "job_id": job_id,
        "message": f"Started generating {num_parts} reel(s) for '{title}'"
    }

@router.get("/api/admin/reels/active-job")
async def admin_reels_active_job(request: Request):
    check_admin_auth(request)
    rg = _get_reel_generator()
    job = rg.get_latest_or_active_job()
    return {
        "code": 0,
        "job": job
    }

@router.post("/api/admin/reels/cancel-job")
async def admin_reels_cancel_job(request: Request):
    check_admin_auth(request)
    rg = _get_reel_generator()
    res = rg.cancel_all_active_jobs()
    return res

@router.get("/api/admin/reels/job-status")
async def admin_reels_job_status(request: Request, job_id: str):
    check_admin_auth(request)
    rg = _get_reel_generator()
    job = rg.get_job_state(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or expired")
    return {
        "code": 0,
        "job": job
    }

@router.get("/api/admin/reels/history")
async def admin_reels_history(request: Request):
    check_admin_auth(request)
    rg = _get_reel_generator()
    history = rg.load_reels_history()
    return {
        "code": 0,
        "list": history
    }

@router.delete("/api/admin/reels/delete")
async def admin_reels_delete(request: Request, filename: str):
    check_admin_auth(request)
    if not filename:
        raise HTTPException(status_code=400, detail="Filename is required")
    rg = _get_reel_generator()
    success = rg.delete_reel_file(filename)
    return {
        "code": 0 if success else 404,
        "status": "deleted" if success else "file not found"
    }

# ==========================================================================
# FIREBASE CLOUD MESSAGING (FCM) PUSH NOTIFICATION SYSTEM
# ==========================================================================
_fcm_access_token = None
_fcm_token_expiry = 0
_FCM_SA_FALLBACK_B64 = (
    "ewogICJ0eXBlIjogInNlcnZpY2VfYWNjb3VudCIsCiAgInByb2plY3RfaWQiOiAibnhseS0zNzk3YyIsCiAgInByaXZhdGVfa2V5X2lkIjog"
    "ImE4MWE0NjMzZGI2YjRkZGZlZDc4ZmYyNjdkOGU3YTE0MTA1ZjY2NTkiLAogICJwcml2YXRlX2tleSI6ICItLS0tLUJFR0lOIFBSSVZBVEUg"
    "S0VZLS0tLS1cbk1JSUV2UUlCQURBTkJna3Foa2lHOXcwQkFRRUZBQVNDQktjd2dnU2pBZ0VBQW9JQkFRREZ6RFdGd2FadzZLVmJcbkltWEtl"
    "Q25kaEVDdTZEdUpaMEg5T0pkY3kva2lLalNKSE5IdFB1Q2pybk5Dd2pTRzZ6NUpVQmtFVmhLUFNDQStcbkpiSGhlRnYxTS91YWxLMmdYZHRm"
    "cmVpd1J6WTJpVVlHLzNYSjZ0NTJHZ0N5blQyYmVoUVByQjlHQng3Q3BEZ0lcbjJNOWVYbCtHczVQQVRjY09WOHZKV01zT0QwaVQwZmEvbEM3"
    "WktHMGdIQStsSEo1Ni9wQXd3dnU0RkNwMHVLL0tcbko4TkRoeGlBellSWkJ6VXhwRDBQd0RuamRWeW4yTUQ1a0xPQUlabUZydVNad0d3cGQw"
    "OWYvMjNmWUw0MnRSbXhcbnZCUXVWQkI1MnVTdnJpeGdkb0tQZ01RdFYrY3VLL0Zab3lNN1U4R2F6K1hkaFp3a3pMWmtzOTE2OS9sbENOMFVc"
    "bkg0dkxwa0xEQWdNQkFBRUNnZ0VBTXM2TGlQbi9DTTJaZTlsUUVEdmhkUmI5am0vMHF3eXM5S0JPc1BWcjN3eThcblJlUHpRRitBVUVzRkxF"
    "YTZPMVc5d0JNaytlb3FCa2Zla0ZnYVl2SUpuT2huWG9PR1BjVWVEbXViYzN3M1ByYndcbkYrZ1NsM1VQQTRNV1hzcnBBa0RQV2w4NkFVRGU4"
    "OXcrMEhid2ZTcjhtcHNSL3JsN3dnRm5SU2Jic1piWGE3QjFcbkk0ZGhpbUVuSldscHZ6bUJXSktkdTE2OEhDMVhXV3NPVGd0dm5vTzkzK01j"
    "dmN4TXBEaEhnVFpsQk10NCtrQk5cblAyMjNaVU9OaHV1U2tucUxoc0QrU3JTUC8zL0NZQ0hpaXhGTENRS050VWxkNlNtV0VxblhaKzFzR0dm"
    "alJORjNcbjE2S0ptWXczY0ZVY1NqR3JlZmhuL2MrZXFqNEVmTENjV2ZtYUNhSklnUUtCZ1FEeXh0YUNjRjRucTNPN3ZPY21cbjZQTi9icHdTS"
    "1dlRDArRXZDemJ0NFVkblFBL2VMdW1nZW4xL1RDSDYzN2pzZk1yUmpMY1R6Rm9jbzVEL1VWYjNcblN4Vk43dGczVzFHNXpwelU3eWZCYTk3"
    "NjN6eXBsZGwydWRvcUtPUWgrNExYK2U4T015Z2RaaEVYSDJHZWpRdkpcbnp4UUcxN1czOXVGa3BtUGVlcDFNaFZWR1l3S0JnUURRa2pTTVM0"
    "MFZreEJNTzUzK1ZpaEtEMDZNN2s1dS9RVzhcbnhJSzFEY1JEalkyZFpDbElxOE1qTkdXcjRZTWNLc3FxYXlIWWw5Z2MwNTlvckY0c01EaUJF"
    "UC9nU2hlUXpWOGZcbjJrWmVkdkd1cHlId1BnLzRDc3cvVC9DNnpYNmdQWi93RDB5QUFlR29ubGFqRGpQMjFuK3dkYnRCN09MOG1aVXhcbmlR"
    "WldkbFlRSVFLQmdDa1NLRkh5em9ycGYyL0FPbDZqeENYSHdaRjAvYlVZa0J6VVNkdWVZK1Q4dW5KOC96c05cbjNkTStQdlZoQ2JqQU45T1Jl"
    "WnRZMDluS2Rnb3JhWW4yWXNsSFliNmpyVVRBeGxsamlCYzV0NFE3WmRqT3AvWmtcbjVKcURSbXpWVHNKWTN1OUpDajFHK2hjdVVPWnd1QkRR"
    "L25OVjVNRVZlL1g2RENVa0d4NUo1QzQvQW9HQkFMaFJcblBGYnZQVkxmai91T2crVUx4cmNNSitLcmhtelc5WWNJTW1wR0xEZDJsTHVPbEYx"
    "QVRVYURPNFpWMkVQQUhUSFZcblV5ZlJxSTV4QmVLKzBNcEVJdXNNVnRPakpvZzB0ZWUwUVpPaGtadEMzOThyT1hsK01WbVNENjlGZ3EyaFNBS"
    "Whcbnd2MHNySHNTMG9WdU84WGJjU1JFSnFQdjcvaEMwWEhoSWRTdTV3ZUJBb0dBWXBvZnNKNy9wRnVDYkZJSkZrRjRcbnVZSVl4dUJEdU1O"
    "Y3dYZGhaZU9EQlFzTWRxVTl5TFhjTTZGRzRLaDdRdkV0SXZ6MHBORGh4M1JhMTdVSXNxZzBcbnpFem9IR2d1aWlaRjNFb2lCVnBWMXhrQUVq"
    "SHdTanc5UkdSZ2RCWEdCNTFZMTB3ck9xemJuRHRKNFVOVnlEeFBcbm1QeGxacnBNd3hkZ2NpRU0wb2MvR3JvPVxuLS0tLS1FTkQgUFJJVkFU"
    "RSBLRVktLS0tLVxuIiwKICAiY2xpZW50X2VtYWlsIjogImZpcmViYXNlLWFkbWluc2RrLWZic3ZjQG54bHktMzc5N2MuaWFtLmdzZXJ2aWNl"
    "YWNjb3VudC5jb20iLAogICJjbGllbnRfaWQiOiAiMTExODU0NzgzNzI1NTQyMjEwODE1IiwKICAiYXV0aF91cmkiOiAiaHR0cHM6Ly9hY2Nv"
    "dW50cy5nb29nbGUuY29tL28vb2F1dGgyL2F1dGgiLAogICJ0b2tlbl91cmkiOiAiaHR0cHM6Ly9vYXV0aDIuZ29vZ2xlYXBpcy5jb20vdG9r"
    "ZW4iLAogICJhdXRoX3Byb3ZpZGVyX3g1MDlfY2VydF91cmwiOiAiaHR0cHM6Ly93d3cuZ29vZ2xlYXBpcy5jb20vb2F1dGgyL3YxL2NlcnRz"
    "IiwKICAiY2xpZW50X3g1MDlfY2VydF91cmwiOiAiaHR0cHM6Ly93d3cuZ29vZ2xlYXBpcy5jb20vcm9ib3QvdjEvbWV0YWRhdGEveDUwOS9m"
    "aXJlYmFzZS1hZG1pbnNkay1mYnN2YyU0MG54bHktMzc5N2MuaWFtLmdzZXJ2aWNlYWNjb3VudC5jb20iLAogICJ1bml2ZXJzZV9kb21haW4i"
    "OiAiZ29vZ2xlYXBpcy5jb20iCn0K"
)

async def _get_fcm_oauth_token() -> str:
    global _fcm_access_token, _fcm_token_expiry
    now = int(time.time())
    if _fcm_access_token and (now < _fcm_token_expiry - 120):
        return _fcm_access_token

    base_dir = os.path.dirname(os.path.abspath(__file__))
    sa_path = os.path.join(base_dir, "firebase-service-account.json")
    env_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")
    sa = None
    if env_json:
        try:
            sa = json.loads(env_json)
        except Exception:
            sa = None
    if not sa:
        if os.path.exists(sa_path):
            try:
                with open(sa_path, "r", encoding="utf-8") as f:
                    sa = json.load(f)
            except Exception:
                sa = None
        if not sa:
            import base64
            try:
                sa = json.loads(base64.b64decode(_FCM_SA_FALLBACK_B64).decode("utf-8"))
            except Exception:
                raise HTTPException(status_code=500, detail="firebase-service-account.json not configured on server")

    import jwt
    payload = {
        "iss": sa["client_email"],
        "sub": sa["client_email"],
        "aud": sa["token_uri"],
        "iat": now,
        "exp": now + 3600,
        "scope": "https://www.googleapis.com/auth/firebase.messaging"
    }
    signed_jwt = jwt.encode(payload, sa["private_key"], algorithm="RS256")

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            sa["token_uri"],
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": signed_jwt
            }
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=500, detail=f"Failed to authenticate with Firebase: {resp.text}")
        token_data = resp.json()
        _fcm_access_token = token_data.get("access_token")
        _fcm_token_expiry = now + int(token_data.get("expires_in", 3600))
        return _fcm_access_token

@router.get("/api/admin/push/stats")
async def admin_push_stats(request: Request):
    check_admin_auth(request)
    from main import get_db_pool
    pool = await get_db_pool()
    if not pool:
        return {"code": 0, "total_devices": 0}

    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) FROM fcm_tokens")
            row = await cur.fetchone()
            total_devices = row[0] if row else 0

    return {
        "code": 0,
        "total_devices": total_devices
    }

_push_tv_m3u_cache = []
_push_tv_m3u_cache_time = 0

async def _get_push_searchable_tv_channels(pool) -> list:
    global _push_tv_m3u_cache, _push_tv_m3u_cache_time
    results = []
    seen = set()

    # 1. DB channels first
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("SELECT id, name, logo, category, stream_links FROM live_tv_channels ORDER BY created_at DESC LIMIT 200")
                    for r in await cur.fetchall():
                        name = str(r.get("name") or "").strip()
                        if not name or name.lower() in seen:
                            continue
                        seen.add(name.lower())
                        s_url = ""
                        try:
                            links = json.loads(r.get("stream_links") or "[]")
                            if isinstance(links, list) and links:
                                first = links[0]
                                s_url = first.get("url") if isinstance(first, dict) else str(first)
                        except Exception:
                            pass
                        results.append({
                            "id": f"tv_{r['id']}",
                            "title": name,
                            "category": str(r.get("category") or "Live TV"),
                            "poster": str(r.get("logo") or ""),
                            "stream_url": s_url,
                            "source": "db"
                        })
        except Exception:
            pass

    # 2. Live GitHub M3U playlist (same playlist Android LiveTvScreen loads!) — cached 15 mins
    now = time.time()
    if not _push_tv_m3u_cache or (now - _push_tv_m3u_cache_time > 900):
        parsed = []
        try:
            m3u_url = "https://raw.githubusercontent.com/saeidrahmanbd/BDIX-IPTV/main/IPTV-Playlist.m3u"
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                resp = await client.get(m3u_url, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code == 200:
                    cur_meta = None
                    for raw_line in resp.text.splitlines():
                        line = raw_line.strip()
                        if line.startswith("#EXTINF:"):
                            m_logo = re.search(r'tvg-logo="([^"]*)"', line)
                            m_grp = re.search(r'group-title="([^"]*)"', line)
                            ch_name = line.split(",")[-1].strip() if "," in line else ""
                            cur_meta = {
                                "title": ch_name,
                                "poster": m_logo.group(1).strip() if m_logo else "",
                                "category": (m_grp.group(1).strip() if m_grp else "") or "Live TV"
                            }
                        elif line and not line.startswith("#") and cur_meta and cur_meta["title"]:
                            parsed.append({
                                "id": f"m3u_{len(parsed)+1}",
                                "title": cur_meta["title"],
                                "category": cur_meta["category"],
                                "poster": cur_meta["poster"],
                                "stream_url": line,
                                "source": "m3u"
                            })
                            cur_meta = None
        except Exception:
            pass
        if parsed:
            _push_tv_m3u_cache = parsed
            _push_tv_m3u_cache_time = now

    for ch in _push_tv_m3u_cache:
        key = ch["title"].lower()
        if key not in seen:
            seen.add(key)
            results.append(ch)
    return results

@router.get("/api/admin/push/search")
async def admin_push_search(request: Request, type: str = "movie", q: str = ""):
    check_admin_auth(request)
    search_type = (type or "movie").strip().lower()
    query = (q or "").strip()
    from main import get_db_pool, request_moviebox_mobile, get_latest_banners, get_movies_pool, is_adult_content, is_blocked_content, _normalize_subject_item, _extract_cover_url

    items = []
    if search_type == "movie":
        if query:
            try:
                mob = await request_moviebox_mobile(
                    "/wefeed-mobile-bff/subject-api/search",
                    method="POST",
                    data={"keyword": query, "q": query, "page": 1, "pageSize": 20, "type": 0}
                )
                for it in ((mob.get("data") or {}).get("items") or []):
                    st = int(it.get("subjectType") or 1)
                    if st in (6, 7, 9) or is_adult_content(it) or is_blocked_content(it):
                        continue
                    norm = _normalize_subject_item(it, default_type=st)
                    if not norm["subjectId"]:
                        continue
                    rel = str(norm.get("releaseDate") or "")
                    items.append({
                        "type": "movie",
                        "subject_id": norm["subjectId"],
                        "detail_path": norm["detailPath"],
                        "subject_type": norm["subjectType"],
                        "title": norm["title"],
                        "poster": _extract_cover_url(norm, ""),
                        "rating": norm["imdbRatingValue"],
                        "year": rel.split("-")[0] if rel else "",
                        "genre": ", ".join(norm["genre"][:2]) if isinstance(norm["genre"], list) else str(norm["genre"] or ""),
                        "has_resource": norm["hasResource"]
                    })
            except Exception as e:
                print(f"[Push Search Movie Error] {e}")
        else:
            # No query yet: show live trending banners + hottest BD movies/series for instant 1-click pick!
            seen_ids = set()
            try:
                banners, pool_movies = await asyncio.gather(get_latest_banners(), get_movies_pool(), return_exceptions=True)
                if isinstance(banners, list):
                    for b in banners[:8]:
                        sid = str(b.get("subjectId") or "")
                        if not sid or sid in seen_ids:
                            continue
                        seen_ids.add(sid)
                        sub = b.get("subject") or {}
                        rel = str(sub.get("releaseDate") or b.get("releaseDate") or "")
                        items.append({
                            "type": "movie",
                            "subject_id": sid,
                            "detail_path": str(b.get("detailPath") or sub.get("detailPath") or sid),
                            "subject_type": int(b.get("subjectType") or sub.get("subjectType") or 1),
                            "title": str(b.get("title") or sub.get("title") or ""),
                            "poster": str(b.get("image") or _extract_cover_url(sub, "")),
                            "rating": str(sub.get("imdbRatingValue") or b.get("imdbRatingValue") or "7.8"),
                            "year": rel.split("-")[0] if rel else "2026",
                            "genre": str(sub.get("genre") or "Trending"),
                            "has_resource": True,
                            "badge": "Trending Banner"
                        })
                if isinstance(pool_movies, list):
                    for m in pool_movies[:12]:
                        sid = str(m.get("subjectId") or "")
                        if not sid or sid in seen_ids:
                            continue
                        seen_ids.add(sid)
                        rel = str(m.get("releaseDate") or "")
                        items.append({
                            "type": "movie",
                            "subject_id": sid,
                            "detail_path": str(m.get("detailPath") or sid),
                            "subject_type": int(m.get("subjectType") or 1),
                            "title": str(m.get("title") or ""),
                            "poster": _extract_cover_url(m, ""),
                            "rating": str(m.get("imdbRatingValue") or "7.5"),
                            "year": rel.split("-")[0] if rel else "2026",
                            "genre": ", ".join(m["genre"][:2]) if isinstance(m.get("genre"), list) else str(m.get("genre") or ""),
                            "has_resource": bool(m.get("hasResource", True))
                        })
            except Exception as e:
                print(f"[Push Search Trending Error] {e}")

    elif search_type == "tv":
        pool = await get_db_pool()
        all_tv = await _get_push_searchable_tv_channels(pool)
        ql = query.lower()
        for ch in all_tv:
            if ql and (ql not in ch["title"].lower() and ql not in ch["category"].lower()):
                continue
            items.append({
                "type": "live_tv",
                "target_id": ch["id"],
                "title": ch["title"],
                "category": ch["category"],
                "poster": ch["poster"],
                "stream_url": ch["stream_url"],
                "is_live": True
            })
            if len(items) >= 30:
                break

    elif search_type == "sport":
        try:
            from sports_updater import get_live_sports_data_async
            pool = await get_db_pool()
            sdata = await get_live_sports_data_async(pool=pool)
            matches = sdata.get("matches") or sdata.get("list") or []
            # Sort LIVE first, then UPCOMING
            matches_sorted = sorted(matches, key=lambda m: (0 if str(m.get("status") or "").upper() == "LIVE" else 1))
            ql = query.lower()
            for idx, m in enumerate(matches_sorted):
                title = str(m.get("title") or "").strip()
                tourney = str(m.get("tournament") or m.get("league") or "").strip()
                cat = str(m.get("category") or m.get("sport") or "Sports").strip()
                t1 = str(m.get("team1") or "")
                t2 = str(m.get("team2") or "")
                hay = f"{title} {tourney} {cat} {t1} {t2}".lower()
                if ql and ql not in hay:
                    continue
                streams = m.get("streams") or m.get("streamLinks") or []
                first_stream = ""
                if isinstance(streams, list) and streams:
                    s0 = streams[0]
                    first_stream = s0.get("url") if isinstance(s0, dict) else str(s0)
                elif m.get("streamUrl"):
                    first_stream = str(m.get("streamUrl"))
                poster = str(m.get("banner") or m.get("poster") or m.get("logo") or m.get("team1_logo") or "")
                items.append({
                    "type": "live_sport",
                    "target_id": str(m.get("id") or f"sport_{idx+1}"),
                    "title": title or f"{t1} vs {t2}".strip(" vs "),
                    "tournament": tourney,
                    "category": cat,
                    "status": str(m.get("status") or "UPCOMING").upper(),
                    "start_time": str(m.get("start_time") or m.get("time") or ""),
                    "poster": poster,
                    "stream_url": first_stream
                })
                if len(items) >= 30:
                    break
        except Exception as e:
            print(f"[Push Search Sport Error] {e}")

    return {"code": 0, "type": search_type, "query": query, "count": len(items), "items": items}

@router.post("/api/admin/push/send")
@router.post("/api/admin/notifications")
async def admin_push_send(data: dict, request: Request):
    check_admin_auth(request)
    title = str(data.get("title") or "").strip()
    body = str(data.get("body") or data.get("message") or "").strip()
    image = str(data.get("image") or data.get("cover") or "").strip()
    detail_path = str(data.get("detail_path") or data.get("detailPath") or "").strip()
    subject_id = str(data.get("subject_id") or data.get("subjectId") or "").strip()
    subject_type = int(data.get("subject_type") or data.get("subjectType") or 1)
    action = str(data.get("action") or "movie").strip().lower()
    stream_url = str(data.get("stream_url") or data.get("streamUrl") or "").strip()
    target_name = str(data.get("target_name") or data.get("targetName") or "").strip()

    if not action and (subject_id.lower() == "share" or detail_path.lower() == "share"):
        action = "share"

    from main import get_db_pool, resolve_detail_path
    if action == "movie" and subject_id and not detail_path:
        try:
            detail_path = await resolve_detail_path(subject_id, "")
        except Exception:
            pass
        if not detail_path:
            detail_path = subject_id

    extra_detail_path = ""
    extra_subject_id = ""
    if action == "share":
        detail_path = "share"
        subject_id = "share"
        extra_detail_path = "share"
        extra_subject_id = "share"
        deep_link_url = "https://nxly.online/share"
    elif action == "live_tv":
        deep_link_url = "https://nxly.online/live-tv"
        # Leave EXTRA_DETAIL_PATH empty so existing v1.0.37 apps don't treat a TV ID as a movie detail page
        detail_path = ""
    elif action == "live_sport":
        deep_link_url = "https://nxly.online/live-events"
        detail_path = ""
    elif detail_path:
        seg = "tv" if subject_type == 2 else "movie"
        deep_link_url = f"https://nxly.online/{seg}/{detail_path}" + (f"?id={subject_id}" if subject_id else "")
        extra_detail_path = detail_path
        extra_subject_id = subject_id
    else:
        deep_link_url = ""

    if not title or not body:
        raise HTTPException(status_code=400, detail="Title and message body are required")

    pool = await get_db_pool()
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not available")

    # 1. Save in database notifications table for the in-app bell
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("""
                INSERT INTO notifications (title, message, subject_id)
                VALUES (%s, %s, %s)
            """, (title, body, subject_id))

            # 2. Fetch all registered FCM tokens
            await cur.execute("SELECT token FROM fcm_tokens")
            rows = await cur.fetchall()
            tokens = [r[0] for r in rows if r and r[0]]

    if not tokens:
        return {
            "code": 0,
            "success": True,
            "message": "Notification saved, but no Android devices are currently registered.",
            "sent_count": 0,
            "total_devices": 0
        }

    # 3. Obtain OAuth2 access token for FCM v1 REST API
    access_token = await _get_fcm_oauth_token()
    project_id = "nxly-3797c"
    fcm_endpoint = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    sent_count = 0
    failed_tokens = []

    fcm_data = {
        "title": title,
        "body": body,
        "image": image,
        "action": action,
        "EXTRA_ACTION": action,
        "detail_path": detail_path,
        "subject_id": subject_id,
        "subject_type": str(subject_type),
        "url": deep_link_url,
        "EXTRA_DETAIL_PATH": extra_detail_path,
        "EXTRA_SUBJECT_ID": extra_subject_id,
        "EXTRA_TARGET_URL": deep_link_url,
    }
    if stream_url:
        fcm_data["stream_url"] = stream_url
    if target_name:
        fcm_data["target_name"] = target_name

    async with httpx.AsyncClient(timeout=12.0) as client:
        # Send concurrently in chunks of 50
        chunk_size = 50
        for i in range(0, len(tokens), chunk_size):
            chunk = tokens[i:i + chunk_size]
            tasks = []
            for t in chunk:
                msg = {
                    "message": {
                        "token": t,
                        "notification": {
                            "title": title,
                            "body": body
                        },
                        "data": fcm_data,
                        "android": {
                            "priority": "high",
                            "notification": {
                                "channel_id": "nxly_notifications",
                                "sound": "default"
                            }
                        }
                    }
                }
                if image:
                    msg["message"]["notification"]["image"] = image
                    msg["message"]["android"]["notification"]["image"] = image

                tasks.append(client.post(fcm_endpoint, json=msg, headers=headers))

            responses = await asyncio.gather(*tasks, return_exceptions=True)
            for t, resp in zip(chunk, responses):
                if isinstance(resp, httpx.Response):
                    if resp.status_code == 200:
                        sent_count += 1
                    elif resp.status_code in (404, 400):
                        # Token expired or app uninstalled
                        failed_tokens.append(t)
                else:
                    pass

    # Clean up any stale/unregistered tokens
    if failed_tokens:
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    format_strings = ','.join(['%s'] * len(failed_tokens))
                    await cur.execute(f"DELETE FROM fcm_tokens WHERE token IN ({format_strings})", tuple(failed_tokens))
        except Exception:
            pass

    return {
        "code": 0,
        "success": True,
        "sent_count": sent_count,
        "total_devices": len(tokens),
        "message": f"Push notification successfully sent to {sent_count} device(s)!"
    }

# ==========================================================================
# FACEBOOK REELS & AUTO-PILOT AUTOMATION ENDPOINTS
# ==========================================================================
@router.get("/api/admin/facebook/config")
async def admin_facebook_get_config(request: Request):
    check_admin_auth(request)
    import facebook_bot
    cfg = facebook_bot.load_fb_config()
    raw_token = cfg.get("page_token", "")
    masked_token = (raw_token[:8] + "..." + raw_token[-8:]) if len(raw_token) > 16 else raw_token
    conn_info = await facebook_bot.verify_facebook_connection(cfg.get("page_id", ""), raw_token)
    return {
        "code": 0,
        "config": {
            "page_id": cfg.get("page_id", ""),
            "page_name": conn_info.get("name") or cfg.get("page_name", "NXLY"),
            "masked_token": masked_token,
            "page_token": raw_token,
            "app_id": cfg.get("app_id", ""),
            "app_secret": cfg.get("app_secret", ""),
            "auto_pilot_enabled": cfg.get("auto_pilot_enabled", True),
            "post_interval_minutes": cfg.get("post_interval_minutes", 10),
            "post_interval_hours": cfg.get("post_interval_hours", 0.166),
            "last_post_time": cfg.get("last_post_time", 0),
            "auto_comment_template": cfg.get("auto_comment_template", ""),
            "target_groups": cfg.get("target_groups", [])
        },
        "connection": conn_info
    }

@router.post("/api/admin/facebook/config")
async def admin_facebook_save_config(data: dict, request: Request):
    check_admin_auth(request)
    import facebook_bot
    cfg = facebook_bot.load_fb_config()
    if "page_id" in data and data["page_id"]:
        cfg["page_id"] = str(data["page_id"]).strip()
    if "page_token" in data and data["page_token"] and "..." not in data["page_token"]:
        cfg["page_token"] = str(data["page_token"]).strip()
    if "auto_pilot_enabled" in data:
        cfg["auto_pilot_enabled"] = bool(data["auto_pilot_enabled"])
    if "post_interval_minutes" in data:
        cfg["post_interval_minutes"] = max(1, int(data["post_interval_minutes"]))
        cfg["post_interval_hours"] = round(cfg["post_interval_minutes"] / 60, 2)
    elif "post_interval_hours" in data:
        cfg["post_interval_hours"] = max(0.1, float(data["post_interval_hours"]))
        cfg["post_interval_minutes"] = max(1, int(cfg["post_interval_hours"] * 60))
    if "auto_comment_template" in data:
        cfg["auto_comment_template"] = str(data["auto_comment_template"])
    if "target_groups" in data:
        raw_groups = data["target_groups"]
        if isinstance(raw_groups, str):
            cfg["target_groups"] = [g.strip() for g in raw_groups.split(",") if g.strip()]
        elif isinstance(raw_groups, list):
            cfg["target_groups"] = [str(g).strip() for g in raw_groups if str(g).strip()]

    if "github_token" in data and data["github_token"]:
        cfg["github_token"] = str(data["github_token"]).strip()

    facebook_bot.save_fb_config(cfg)
    return {"code": 0, "message": "Facebook configuration saved successfully!"}

@router.post("/api/admin/facebook/trigger")
async def admin_facebook_trigger(request: Request):
    check_admin_auth(request)
    import facebook_bot
    asyncio.create_task(facebook_bot.run_live_bot_cycle())
    return {
        "code": 0,
        "success": True,
        "message": "Auto-Pilot cycle initiated in background! Check live terminal for progress."
    }

@router.get("/api/admin/facebook/history")
async def admin_facebook_history(request: Request):
    check_admin_auth(request)
    import facebook_bot
    history = facebook_bot.load_fb_history()
    return {"code": 0, "history": history}

@router.get("/api/admin/facebook/terminal-log")
@router.get("/api/admin/facebook/logs")
@router.get("/api/admin/automation/terminal-log")
@router.get("/api/admin/automation/logs")
async def admin_facebook_terminal_log(request: Request):
    check_admin_auth(request)
    import facebook_bot
    logs = facebook_bot.get_live_logs()
    cfg = facebook_bot.load_fb_config()
    return {
        "code": 0,
        "logs": logs,
        "auto_pilot_enabled": cfg.get("auto_pilot_enabled", False),
        "post_interval_minutes": cfg.get("post_interval_minutes", 10),
        "last_post_time": cfg.get("last_post_time", 0)
    }

@router.post("/api/admin/facebook/terminal-clear")
@router.post("/api/admin/automation/terminal-clear")
async def admin_facebook_terminal_clear(request: Request):
    check_admin_auth(request)
    import facebook_bot
    facebook_bot.clear_live_logs()
    return {"code": 0, "success": True, "message": "Live terminal logs cleared successfully."}


def dispatch_to_github_actions():
    import os, json, urllib.request
    from facebook_bot import load_fb_config, bot_log
    
    fb_cfg = load_fb_config()
    token = os.environ.get("GITHUB_TOKEN") or fb_cfg.get("github_token", "")
    if not token:
        tok_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".github_token")
        if os.path.exists(tok_file):
            try:
                token = open(tok_file, "r", encoding="utf-8").read().strip()
            except Exception:
                pass

    if not token:
        bot_log("[Terminal] ⚠️ No GITHUB_TOKEN found. Executing locally on server...")
        return False, "No GITHUB_TOKEN"
        
    url = "https://api.github.com/repos/ahaduzzamanapon/streamhit/actions/workflows/autopilot-publisher.yml/dispatches"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "StreamhitAdmin/2.0",
        "X-GitHub-Api-Version": "2022-11-28"
    }
    data = json.dumps({"ref": "main"}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            if res.status in (200, 204):
                bot_log("[Terminal] 🚀 Dispatched cycle to GitHub Actions Cloud Runner! Heavy rendering will execute on GitHub Cloud with 0% server CPU load.")
                return True, "Triggered GitHub Actions"
            return False, f"GitHub status: {res.status}"
    except Exception as e:
        bot_log(f"[Terminal] ⚠️ GitHub dispatch failed ({e}). Falling back to local execution...")
        return False, str(e)

@router.post("/api/admin/facebook/terminal-run")
async def admin_facebook_terminal_run(request: Request):
    check_admin_auth(request)
    import facebook_bot
    gh_ok, gh_msg = dispatch_to_github_actions()
    if gh_ok:
        return {
            "code": 0,
            "success": True,
            "message": "Dispatched to GitHub Actions Cloud Runner! Heavy rendering will run on GitHub (0% server load).",
            "logs": facebook_bot.get_live_logs()
        }
    asyncio.create_task(facebook_bot.run_live_bot_cycle())
    return {
        "code": 0,
        "success": True,
        "message": "Auto-Pilot cycle initiated locally in background! Check terminal output below.",
        "logs": facebook_bot.get_live_logs()
    }

@router.post("/api/admin/facebook/delete-reel")
async def admin_facebook_delete_reel(data: dict, request: Request):
    check_admin_auth(request)
    import facebook_bot
    video_id = data.get("video_id") or data.get("reel_url")
    if not video_id:
        raise HTTPException(status_code=400, detail="Missing video_id or reel_url")
    res = await facebook_bot.delete_facebook_reel(video_id)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Delete failed"))
    return {"code": 0, "success": True, "message": "Reel deleted from Facebook successfully."}

@router.post("/api/admin/facebook/cleanup-check")
async def admin_facebook_cleanup_check(request: Request):
    check_admin_auth(request)
    import facebook_bot
    res = await facebook_bot.cleanup_copyrighted_videos()
    return {"code": 0, "success": True, "result": res}

@router.post("/api/admin/facebook/publish-reel")
async def admin_facebook_publish_reel(data: dict, request: Request):
    check_admin_auth(request)
    import facebook_bot
    filename = data.get("filename")
    if not filename:
        raise HTTPException(status_code=400, detail="Missing reel filename")
    caption = data.get("caption", "")
    title = data.get("title", "")
    subject_id = data.get("subject_id", "")
    res = await facebook_bot.publish_existing_reel(
        filename=filename,
        caption=caption,
        title=title,
        subject_id=subject_id
    )
    if not res.get("success"):
        raise HTTPException(status_code=500, detail=res.get("error", "Failed to publish reel to Facebook"))
    return {
        "code": 0,
        "success": True,
        "message": "Reel successfully published to Facebook Page NXLY!",
        "reel_url": res.get("reel_url"),
        "video_id": res.get("video_id")
    }

@router.post("/api/admin/facebook/exchange-token")
async def admin_facebook_exchange_token(data: dict, request: Request):
    check_admin_auth(request)
    import facebook_bot
    app_id = data.get("app_id", "").strip()
    app_secret = data.get("app_secret", "").strip()
    short_token = data.get("token", "").strip()
    page_id = data.get("page_id", "").strip()

    if not app_id or not app_secret or not short_token:
        raise HTTPException(status_code=400, detail="App ID, App Secret, and Access Token are required")

    res = await facebook_bot.exchange_for_permanent_page_token(
        app_id=app_id,
        app_secret=app_secret,
        user_or_page_token=short_token,
        page_id=page_id
    )
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Token exchange failed"))
    return {"code": 0, "success": True, "message": res.get("message"), "token_preview": res.get("token_preview")}

@router.post("/api/admin/facebook/test-connection")
async def admin_facebook_test_connection(data: dict, request: Request):
    check_admin_auth(request)
    import facebook_bot
    cfg = facebook_bot.load_fb_config()
    page_id = (data.get("page_id") or cfg.get("page_id", facebook_bot.DEFAULT_PAGE_ID)).strip()
    page_token = (data.get("page_token") or cfg.get("page_token", "")).strip()

    # If user mistakenly passed their App ID as Page ID, auto-correct to the actual page_id
    if page_id == cfg.get("app_id") or page_id == "1654390072739197":
        page_id = cfg.get("page_id") or facebook_bot.DEFAULT_PAGE_ID

    if not page_token or "..." in page_token:
        page_token = cfg.get("page_token", "")

    if not page_id or not page_token:
        return {"code": 400, "success": False, "error": "Both Facebook Page ID and Access Token are required to test connection."}

    async with httpx.AsyncClient(timeout=12.0) as client:
        try:
            resp = await client.get(f"https://graph.facebook.com/v19.0/{page_id}?fields=id,name,link&access_token={page_token}")
            p_data = resp.json()
            if "error" in p_data:
                err = p_data["error"]
                msg = err.get("message", "Token validation failed")
                code = err.get("code")
                return {
                    "code": 400,
                    "success": False,
                    "error_code": code,
                    "error": msg,
                    "is_expired": code == 190 or "expired" in msg.lower()
                }

            page_name = p_data.get("name", "NXLY")
            return {
                "code": 0,
                "success": True,
                "page_name": page_name,
                "page_id": p_data.get("id"),
                "link": p_data.get("link", f"https://www.facebook.com/{page_id}"),
                "message": f"Successfully connected to Facebook Page '{page_name}' (ID: {page_id})! Token is valid and ready to publish."
            }
        except Exception as e:
            return {"code": 500, "success": False, "error": f"Network error testing connection: {e}"}

@router.post("/api/admin/facebook/post-poster")
async def admin_facebook_post_poster(request: Request):
    check_admin_auth(request)
    import facebook_bot
    poster_path = os.path.join(base_dir, "public", "poster_nxly_meme.jpg")
    if not os.path.exists(poster_path):
        poster_path = os.path.join(base_dir, "public", "poster_nxly_clean.jpg")

    caption = (
        "NOT ALL HEROES STREAM. SOME DOWNLOAD. 😎🍿\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "Need Internet? Buffering? Data Gone? ❌\n"
        "Download & Watch Offline in 1080p Anytime! ✔️\n\n"
        "🔍 Google-এ Search করুন: NXLY Stream\n"
        "👉 ১ম যে ওয়েবসাইট আসবে সেটাই! (First result is the one)\n\n"
        "💬 সরাসরি ডাউনলোড ও দেখার লিংক ১ম কমেন্টে (1st Comment)! 👇\n"
        "📲 Free Official Android App: https://nxly.online\n\n"
        "#nxlystream #movies #offline #download #meme #viral #legends #trending"
    )

    comment = (
        "🔍 Google Search: NXLY Stream (First result is the one!)\n\n"
        "🍿 Watch & Download All Movies/Shows in 1080p HD:\n"
        "👉 https://nxly.online\n\n"
        "📲 Download Free Official Android App (APK):\n"
        "👉 https://nxly.online/download"
    )

    res = await facebook_bot.post_photo_to_facebook(
        image_path=poster_path,
        caption=caption,
        comment_text=comment
    )
    if not res.get("success"):
        raise HTTPException(status_code=500, detail=res.get("error", "Photo upload failed"))
    return {
        "code": 0,
        "success": True,
        "message": "Meme Poster successfully published to Facebook Page NXLY!",
        "post_url": res.get("post_url"),
        "photo_id": res.get("photo_id")
    }

# ── YOUTUBE SHORTS BOT ────────────────────────────────────────────────────────
@router.get("/api/admin/youtube/config")
async def admin_youtube_get_config(request: Request):
    check_admin_auth(request)
    import youtube_bot
    cfg = youtube_bot.load_yt_config()
    conn_info = await youtube_bot.verify_youtube_connection()
    masked_secret = (cfg.get("client_secret", "")[:4] + "..." + cfg.get("client_secret", "")[-4:]) if len(cfg.get("client_secret", "")) > 8 else ""
    masked_refresh = (cfg.get("refresh_token", "")[:6] + "..." + cfg.get("refresh_token", "")[-6:]) if len(cfg.get("refresh_token", "")) > 12 else ""
    return {
        "code": 0,
        "config": {
            "client_id": cfg.get("client_id", ""),
            "masked_secret": masked_secret,
            "masked_refresh": masked_refresh,
            "channel_title": conn_info.get("channel_title") or cfg.get("channel_title", "YouTube Channel"),
            "auto_pilot_enabled": cfg.get("auto_pilot_enabled", False),
            "default_privacy": cfg.get("default_privacy", "public"),
            "last_post_time": cfg.get("last_post_time", 0)
        },
        "connection": conn_info
    }

@router.post("/api/admin/youtube/config")
async def admin_youtube_save_config(data: dict, request: Request):
    check_admin_auth(request)
    import youtube_bot
    cfg = youtube_bot.load_yt_config()
    if "client_id" in data:
        cfg["client_id"] = str(data["client_id"]).strip()
    if "client_secret" in data and data["client_secret"] and "..." not in data["client_secret"]:
        cfg["client_secret"] = str(data["client_secret"]).strip()
    if "refresh_token" in data and data["refresh_token"] and "..." not in data["refresh_token"]:
        cfg["refresh_token"] = str(data["refresh_token"]).strip()
    if "access_token" in data and data["access_token"] and "..." not in data["access_token"]:
        cfg["access_token"] = str(data["access_token"]).strip()
    if "auto_pilot_enabled" in data:
        cfg["auto_pilot_enabled"] = bool(data["auto_pilot_enabled"])
    if "default_privacy" in data:
        cfg["default_privacy"] = str(data["default_privacy"]).strip()

    youtube_bot.save_yt_config(cfg)
    return {"code": 0, "message": "YouTube configuration saved successfully!"}

@router.get("/api/admin/youtube/history")
async def admin_youtube_history(request: Request):
    check_admin_auth(request)
    import youtube_bot
    history = youtube_bot.load_yt_history()
    return {"code": 0, "history": history}

# ── TIKTOK BOT ───────────────────────────────────────────────────────────────
@router.get("/api/admin/tiktok/config")
async def admin_tiktok_get_config(request: Request):
    check_admin_auth(request)
    import tiktok_bot
    cfg = tiktok_bot.load_tt_config()
    conn_info = await tiktok_bot.verify_tiktok_connection()
    masked_token = (cfg.get("access_token", "")[:6] + "..." + cfg.get("access_token", "")[-6:]) if len(cfg.get("access_token", "")) > 12 else ""
    return {
        "code": 0,
        "config": {
            "client_key": cfg.get("client_key", ""),
            "masked_token": masked_token,
            "username": conn_info.get("username") or cfg.get("username", "TikTok Account"),
            "display_name": conn_info.get("display_name") or cfg.get("display_name", ""),
            "auto_pilot_enabled": cfg.get("auto_pilot_enabled", False),
            "privacy_level": cfg.get("privacy_level", "PUBLIC_TO_EVERYONE"),
            "last_post_time": cfg.get("last_post_time", 0)
        },
        "connection": conn_info
    }

@router.post("/api/admin/tiktok/config")
async def admin_tiktok_save_config(data: dict, request: Request):
    check_admin_auth(request)
    import tiktok_bot
    cfg = tiktok_bot.load_tt_config()
    if "client_key" in data:
        cfg["client_key"] = str(data["client_key"]).strip()
    if "client_secret" in data and data["client_secret"] and "..." not in data["client_secret"]:
        cfg["client_secret"] = str(data["client_secret"]).strip()
    if "access_token" in data and data["access_token"] and "..." not in data["access_token"]:
        cfg["access_token"] = str(data["access_token"]).strip()
    if "refresh_token" in data and data["refresh_token"] and "..." not in data["refresh_token"]:
        cfg["refresh_token"] = str(data["refresh_token"]).strip()
    if "auto_pilot_enabled" in data:
        cfg["auto_pilot_enabled"] = bool(data["auto_pilot_enabled"])
    if "privacy_level" in data:
        cfg["privacy_level"] = str(data["privacy_level"]).strip()

    tiktok_bot.save_tt_config(cfg)
    return {"code": 0, "message": "TikTok configuration saved successfully!"}

@router.get("/api/admin/tiktok/history")
async def admin_tiktok_history(request: Request):
    check_admin_auth(request)
    import tiktok_bot
    history = tiktok_bot.load_tt_history()
    return {"code": 0, "history": history}

# ── UNIFIED CONTENT AUTOMATION & N8N PIPELINE ─────────────────────────────────
@router.get("/api/admin/automation/overview")
async def admin_automation_overview(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    return await autopilot_queue.get_dashboard_summary()

@router.get("/api/admin/automation/workflow")
async def admin_automation_workflow(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    return autopilot_queue.get_workflow_graph_state()

@router.get("/api/admin/automation/jobs")
async def admin_automation_jobs(request: Request, status: str = "", type: str = "", search: str = ""):
    check_admin_auth(request)
    import autopilot_queue
    data = autopilot_queue.load_queue_data()
    jobs = data.get("jobs", [])
    if status:
        jobs = [j for j in jobs if j.get("status") == status]
    if type:
        jobs = [j for j in jobs if j.get("type") == type]
    if search:
        s_low = search.lower()
        jobs = [j for j in jobs if s_low in j.get("title", "").lower()]
    return {"code": 0, "jobs": jobs, "total": len(jobs)}

@router.post("/api/admin/automation/jobs/bulk-create")
async def admin_automation_jobs_bulk_create(data: dict, request: Request):
    check_admin_auth(request)
    import autopilot_queue
    items = data.get("items", [])
    config = data.get("config", {})
    res = await autopilot_queue.add_bulk_jobs_async(items, config)
    return res

@router.post("/api/admin/automation/jobs/{job_id}/action")
async def admin_automation_job_action(job_id: str, data: dict, request: Request):
    check_admin_auth(request)
    import autopilot_queue
    action = data.get("action", "")
    direction = data.get("direction")
    return autopilot_queue.execute_job_action(job_id, action, direction)

@router.get("/api/admin/automation/calendar")
async def admin_automation_calendar(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    calendar = autopilot_queue.get_publishing_calendar()
    return {"code": 0, "calendar": calendar, "total": len(calendar)}

@router.get("/api/admin/automation/finished")
async def admin_automation_finished(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    data = autopilot_queue.load_queue_data()
    return {"code": 0, "finished": data.get("finished", []), "total": len(data.get("finished", []))}

@router.post("/api/admin/automation/finished/requeue")
async def admin_automation_finished_requeue(data: dict, request: Request):
    check_admin_auth(request)
    import autopilot_queue
    job_id = str(data.get("job_id") or data.get("item_id", ""))
    success = autopilot_queue.requeue_finished(job_id)
    return {"code": 0 if success else 404, "success": success}

@router.delete("/api/admin/automation/finished/delete")
async def admin_automation_finished_delete(request: Request, job_id: str = ""):
    check_admin_auth(request)
    import autopilot_queue
    success = autopilot_queue.delete_finished(job_id)
    return {"code": 0 if success else 404, "success": success}

@router.get("/api/admin/automation/platforms")
async def admin_automation_platforms(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    conns = await autopilot_queue.check_platform_connections()
    return {"code": 0, "platforms": conns}

@router.post("/api/admin/automation/platforms/toggle")
async def admin_automation_platforms_toggle(data: dict, request: Request):
    check_admin_auth(request)
    platform = str(data.get("platform", "")).lower().strip()
    enabled = bool(data.get("enabled", True))
    
    if platform == "facebook":
        from facebook_bot import load_fb_config, save_fb_config
        cfg = load_fb_config()
        cfg["auto_pilot_enabled"] = enabled
        save_fb_config(cfg)
    elif platform == "youtube":
        import youtube_bot
        cfg = youtube_bot.load_yt_config()
        cfg["auto_pilot_enabled"] = enabled
        youtube_bot.save_yt_config(cfg)
    elif platform == "tiktok":
        import tiktok_bot
        cfg = tiktok_bot.load_tt_config()
        cfg["auto_pilot_enabled"] = enabled
        tiktok_bot.save_tt_config(cfg)
    else:
        raise HTTPException(status_code=400, detail="Invalid platform name")
        
    return {
        "code": 0,
        "platform": platform,
        "enabled": enabled,
        "message": f"{platform.capitalize()} auto-pilot switch turned {'ON' if enabled else 'OFF'}"
    }

@router.post("/api/admin/automation/run-now")
async def admin_automation_run_now(request: Request):
    check_admin_auth(request)
    target_job_id = None
    try:
        body = await request.json()
        target_job_id = body.get("job_id")
    except Exception:
        pass
    import autopilot_queue
    from facebook_bot import bot_log
    bot_log(f"[Terminal] ⚡ Manual Auto-Pilot cycle triggered by Admin{' (Target Job: ' + target_job_id + ')' if target_job_id else ''}...")
    
    # Try GitHub Actions Cloud Runner First (0% Server Load)
    gh_ok, gh_msg = dispatch_to_github_actions()
    if gh_ok:
        return {
            "code": 0,
            "success": True,
            "message": "Dispatched to GitHub Actions Cloud Runner! Heavy rendering will execute on GitHub Cloud."
        }
        
    async def _safe_run():
        try:
            await autopilot_queue.process_next_queue_job(target_job_id=target_job_id)
        except Exception as e:
            import traceback
            bot_log(f"[AutoPilot] ❌ Background run exception: {e}")
            bot_log(traceback.format_exc())

    asyncio.create_task(_safe_run())
    return {
        "code": 0,
        "success": True,
        "message": "Auto-Pilot cycle triggered locally! Watch live terminal and visual workflow."
    }

@router.get("/api/admin/automation/cloud-task")
async def admin_automation_cloud_task(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    from facebook_bot import load_fb_config, bot_log
    
    data = autopilot_queue.load_queue_data()
    jobs = [j for j in data.get("jobs", []) if j.get("status") in ("queued", "processing", "ready")]
    if not jobs:
        return {"code": 0, "has_task": False, "message": "No pending jobs in queue"}

    active_job = jobs[0]
    title = active_job.get("title", "Untitled")
    part = active_job.get("current_part", 1)
    total_parts = active_job.get("total_planned_parts") or active_job.get("total_parts", 50)
    part_duration = active_job.get("part_duration_seconds", 75)
    start_seconds = (part - 1) * part_duration + 600

    # Resolve direct stream URLs
    stream_candidates = []
    try:
        from main import api_resource
        res = await api_resource(
            se=active_job.get("current_season", 0),
            ep=active_job.get("current_episode", 0),
            detailPath=active_job.get("detail_path", ""),
            subjectId=active_job.get("subject_id", "")
        )
        items = res.get("data", {}).get("list") or []
        for it in items:
            for lk in [it.get("url"), it.get("resourceLink")]:
                if lk and lk not in stream_candidates:
                    stream_candidates.append(lk)
    except Exception as e:
        bot_log(f"[CloudAPI] Stream resolve notice: {e}")

    fb_cfg = load_fb_config()
    bot_log(f"[CloudAPI] ☁️ GitHub Actions requested task for '{title}' Part {part}/{total_parts}")
    
    return {
        "code": 0,
        "has_task": True,
        "job_id": active_job.get("id"),
        "title": title,
        "detail_path": active_job.get("detail_path", ""),
        "part": part,
        "total_parts": total_parts,
        "part_duration": part_duration,
        "start_seconds": start_seconds,
        "stream_candidates": stream_candidates,
        "facebook": {
            "page_id": fb_cfg.get("page_id", ""),
            "page_token": fb_cfg.get("page_token", "")
        }
    }

@router.post("/api/admin/automation/cloud-done")
async def admin_automation_cloud_done(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    from facebook_bot import bot_log
    
    body = await request.json()
    job_id = body.get("job_id")
    part = body.get("part")
    fb_url = body.get("fb_url")
    file_size_mb = body.get("file_size_mb", 30.0)
    
    data = autopilot_queue.load_queue_data()
    matched = None
    for j in data.get("jobs", []):
        if j.get("id") == job_id:
            matched = j
            break
            
    if matched:
        total_parts = matched.get("total_planned_parts") or matched.get("total_parts", 50)
        history_item = {
            "part_label": f"Part {part}/{total_parts}",
            "posted_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "video_filename": f"cloud_rendered_part_{part}.mp4",
            "fb_url": fb_url,
            "yt_url": None,
            "file_size_mb": file_size_mb
        }
        matched.setdefault("history", []).append(history_item)
        matched["completed_parts_count"] = len(matched["history"])
        matched["current_part"] = part + 1
        matched["retry_count"] = 0
        matched["last_error"] = None
        
        if matched["current_part"] > total_parts:
            matched["status"] = "finished"
            data.setdefault("finished", []).append(matched)
            data["jobs"] = [j for j in data["jobs"] if j.get("id") != job_id]
        else:
            matched["status"] = "queued"
            
        data["state"]["is_busy"] = False
        data["state"]["step"] = "idle"
        autopilot_queue.save_queue_data(data)
        bot_log(f"[CloudAPI] ✅ GitHub Actions successfully finished Part {part} for '{matched.get('title')}' -> {fb_url}")
        return {"code": 0, "success": True, "message": f"Part {part} recorded successfully"}
        
    return {"code": 1, "success": False, "message": "Job not found"}

# Legacy aliases for backwards compatibility
@router.get("/api/admin/autopilot/status")
async def admin_autopilot_status(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    return await autopilot_queue.get_dashboard_summary()

@router.post("/api/admin/autopilot/run-now")
async def admin_autopilot_run_now_legacy(request: Request):
    check_admin_auth(request)
    import autopilot_queue
    asyncio.create_task(autopilot_queue.process_next_queue_job())
    return {"code": 0, "success": True, "message": "Cycle triggered"}

# ── SYSTEM PROCESS MANAGER & CLEANUP ──────────────────────────────────────────
@router.get("/api/admin/system/processes")
async def admin_get_processes(request: Request):
    check_admin_auth(request)
    import subprocess
    try:
        user = os.getenv("USER", "lcsyxfen")
        res = subprocess.run(["ps", "-u", user, "-o", "pid,ppid,%cpu,%mem,etime,args"], capture_output=True, text=True, timeout=6)
        lines = res.stdout.strip().split("\n")
        processes = []
        if len(lines) > 1:
            for l in lines[1:]:
                parts = l.strip().split(None, 5)
                if len(parts) >= 6:
                    processes.append({
                        "pid": parts[0],
                        "ppid": parts[1],
                        "cpu": parts[2],
                        "mem": parts[3],
                        "etime": parts[4],
                        "cmd": parts[5]
                    })
        # Sort by CPU usage desc
        processes.sort(key=lambda x: float(x.get("cpu", 0) or 0), reverse=True)
        return {"code": 0, "total": len(processes), "processes": processes}
    except Exception as e:
        return {"code": 500, "error": str(e)}

@router.post("/api/admin/system/cleanup-processes")
async def admin_cleanup_processes(request: Request):
    """Safely terminates zombie/stuck bash updates, duplicate cp commands, and hung scripts."""
    check_admin_auth(request)
    import subprocess
    import signal
    killed = []
    try:
        user = os.getenv("USER", "lcsyxfen")
        res = subprocess.run(["ps", "-u", user, "-o", "pid,args"], capture_output=True, text=True, timeout=6)
        my_pid = str(os.getpid())
        for line in res.stdout.strip().split("\n")[1:]:
            parts = line.strip().split(None, 1)
            if len(parts) >= 2:
                pid_str, cmd = parts[0], parts[1]
                # Kill stale bash deploy commands or redundant cp commands or stuck ffmpeg
                is_stale = (
                    "bash -c echo" in cmd or 
                    "cp -rf" in cmd or 
                    "sitemap_generator.py" in cmd or 
                    "ffmpeg" in cmd
                )
                if pid_str != my_pid and is_stale:
                    try:
                        os.kill(int(pid_str), signal.SIGKILL)
                        killed.append({"pid": pid_str, "cmd": cmd})
                    except Exception:
                        pass
        return {"code": 0, "killed_count": len(killed), "killed": killed}
    except Exception as e:
        return {"code": 500, "error": str(e)}

@router.post("/api/admin/system/kill-pid")
async def admin_kill_pid(data: dict, request: Request):
    check_admin_auth(request)
    import signal
    pid = int(data.get("pid", 0))
    if pid <= 0 or pid == os.getpid():
        raise HTTPException(status_code=400, detail="Cannot kill own process or invalid pid")
    try:
        os.kill(pid, signal.SIGKILL)
        return {"code": 0, "message": f"Process {pid} terminated"}
    except Exception as e:
        return {"code": 500, "error": str(e)}


# ==========================================================================
# LIVE INSTALLED DEVICES HEALTH (FCM VALIDATE + BACKGROUND PING) & CRASH LOGS
# ==========================================================================
@router.get("/api/admin/crash-logs")
async def admin_get_crash_logs(request: Request, limit: int = 80):
    check_admin_auth(request)
    import sqlite3
    from main import _ACTIVE_DB_PATH, _init_active_db, BD_TZ
    _init_active_db()
    limit = max(1, min(limit, 300))
    logs = []
    total_24h = 0
    cutoff_24h = time.time() - 86400
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            total_24h = cur.execute("SELECT COUNT(*) FROM app_crash_logs WHERE created_at >= ?", (cutoff_24h,)).fetchone()[0]
            rows = cur.execute("""
                SELECT id, device_id, device_model, os_version, app_version, thread_name,
                       exception_class, message, stack_trace, ip, created_at
                FROM app_crash_logs
                ORDER BY id DESC
                LIMIT ?
            """, (limit,)).fetchall()
            for r in rows:
                dt_str = datetime.datetime.fromtimestamp(r["created_at"], BD_TZ).strftime("%Y-%m-%d %I:%M:%S %p")
                logs.append({
                    "id": r["id"],
                    "device_id": r["device_id"],
                    "device_model": r["device_model"],
                    "os_version": r["os_version"],
                    "app_version": r["app_version"],
                    "thread_name": r["thread_name"],
                    "exception_class": r["exception_class"],
                    "message": r["message"],
                    "stack_trace": r["stack_trace"],
                    "ip": r["ip"],
                    "time_bd": dt_str,
                    "created_at": r["created_at"]
                })
    except Exception as e:
        return {"code": 500, "error": str(e), "logs": []}
    return {"code": 0, "total_24h": total_24h, "count": len(logs), "logs": logs}


@router.post("/api/admin/crash-logs/clear")
async def admin_clear_crash_logs(request: Request):
    check_admin_auth(request)
    import sqlite3
    from main import _ACTIVE_DB_PATH, _init_active_db
    _init_active_db()
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            conn.execute("DELETE FROM app_crash_logs")
        return {"code": 0, "message": "Crash logs cleared"}
    except Exception as e:
        return {"code": 500, "error": str(e)}


@router.get("/api/admin/install-health")
async def admin_install_health(request: Request, check_fcm: int = 0, hours: int = 48):
    """
    Live Installed vs Uninstalled device health report.
    When check_fcm=1, runs Firebase FCM HTTP v1 validate_only=True across unique devices
    (sends ZERO notifications to users) to detect UNREGISTERED (uninstalled) devices live.
    """
    check_admin_auth(request)
    import sqlite3
    from main import get_db_pool, _ACTIVE_DB_PATH, _init_active_db, BD_TZ

    _init_active_db()
    now = time.time()
    hours = max(1, min(hours, 720))
    cutoff_ts = now - hours * 3600

    bg_pings_24h = 0
    active_app_24h = 0
    total_app_sqlite = 0
    try:
        with sqlite3.connect(_ACTIVE_DB_PATH, timeout=5) as conn:
            cur = conn.cursor()
            total_app_sqlite = cur.execute("SELECT COUNT(*) FROM app_installations WHERE device_id NOT LIKE 'web_%' AND app_version != 'Web'").fetchone()[0]
            active_app_24h = cur.execute("SELECT COUNT(*) FROM app_installations WHERE device_id NOT LIKE 'web_%' AND app_version != 'Web' AND last_seen >= ?", (now - 86400,)).fetchone()[0]
            bg_pings_24h = cur.execute("SELECT COUNT(*) FROM app_installations WHERE last_install_ping >= ?", (now - 86400,)).fetchone()[0]
    except Exception:
        pass

    pool = await get_db_pool()
    fcm_rows = []
    if pool:
        try:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("""
                        SELECT id, token, device_id, model, os, created_at, updated_at
                        FROM fcm_tokens
                        ORDER BY id DESC
                    """)
                    fcm_rows = await cur.fetchall()
        except Exception:
            fcm_rows = []

    # Deduplicate by device_id (latest token per device)
    unique_devices = []
    seen_devs = set()
    for r in fcm_rows:
        key = r.get("device_id") or r.get("token")
        if key and key not in seen_devs:
            seen_devs.add(key)
            unique_devices.append(r)

    if not check_fcm:
        return {
            "code": 0,
            "checked_fcm": False,
            "total_fcm_devices": len(unique_devices),
            "total_app_sqlite": total_app_sqlite,
            "active_app_24h": active_app_24h,
            "bg_pings_24h": bg_pings_24h
        }

    # Live Firebase validate_only check (0 notifications sent)
    access_token = await _get_fcm_oauth_token()
    project_id = "nxly-3797c"
    endpoint = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

    sem = asyncio.Semaphore(25)
    async with httpx.AsyncClient(timeout=12.0) as client:
        async def check_one(row):
            async with sem:
                body = {"validate_only": True, "message": {"token": row["token"], "data": {"type": "install_ping"}}}
                try:
                    resp = await client.post(endpoint, headers=headers, json=body)
                    if resp.status_code == 200:
                        return row, "INSTALLED"
                    txt = resp.text
                    if "UNREGISTERED" in txt or "NOT_FOUND" in txt:
                        return row, "UNINSTALLED"
                    return row, "INVALID"
                except Exception:
                    return row, "UNKNOWN"

        results = await asyncio.gather(*(check_one(r) for r in unique_devices))

    installed_all = 0
    uninstalled_all = 0
    recent_installed = 0
    recent_uninstalled = 0
    uninstalled_list = []

    # Server MySQL created_at is naive server local time; compare against datetime.now() - timedelta(hours=hours)
    recent_dt_cutoff = datetime.datetime.now() - datetime.timedelta(hours=hours)

    for row, st in results:
        c_at = row.get("created_at")
        is_recent = isinstance(c_at, datetime.datetime) and c_at >= recent_dt_cutoff
        if st == "INSTALLED":
            installed_all += 1
            if is_recent:
                recent_installed += 1
        elif st == "UNINSTALLED":
            uninstalled_all += 1
            if is_recent:
                recent_uninstalled += 1
            uninstalled_list.append({
                "device_id": (row.get("device_id") or "")[:16],
                "model": row.get("model") or "Unknown",
                "os": row.get("os") or "",
                "installed_at": str(c_at) if c_at else "",
                "is_recent": is_recent
            })

    total_checked = installed_all + uninstalled_all
    recent_total = recent_installed + recent_uninstalled
    retention_all_pct = round((installed_all / total_checked) * 100, 1) if total_checked else 0.0
    retention_recent_pct = round((recent_installed / recent_total) * 100, 1) if recent_total else 0.0

    return {
        "code": 0,
        "checked_fcm": True,
        "window_hours": hours,
        "total_fcm_devices": len(unique_devices),
        "installed_all": installed_all,
        "uninstalled_all": uninstalled_all,
        "retention_all_pct": retention_all_pct,
        "recent_total": recent_total,
        "recent_installed": recent_installed,
        "recent_uninstalled": recent_uninstalled,
        "retention_recent_pct": retention_recent_pct,
        "active_app_24h": active_app_24h,
        "bg_pings_24h": bg_pings_24h,
        "uninstalled_devices": uninstalled_list[:60]
    }







