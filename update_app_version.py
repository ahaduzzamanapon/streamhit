import os
import sys
import asyncio

async def update_version(must_update_flag: int = 1):
    try:
        from main import get_db_pool
        pool = await get_db_pool()
        if pool:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    notes = (
                        "⚡ জরুরি আপডেট v1.0.37: Android TV ও মোবাইলের হ্যাং এবং ক্র্যাশ সমস্যা সম্পূর্ণ ফিক্স করা হয়েছে!\n\n"
                        "🚀 আরও ফাস্ট ও হ্যাং-ফ্রি স্ট্রিমিং (লো-র‍্যাম অপ্টিমাইজড প্লেয়ার)।\n"
                        "📺 নতুন ও আধুনিক Android TV UI এবং স্মুথ রিমোট কন্ট্রোল।\n"
                        "🎬 প্লেয়ারে সহজ কোয়ালিটি সিলেক্টর (360p থেকে 1080p) এবং হরিজন্টাল এপিসোড স্ক্রল।\n"
                        "🎁 নতুন ডিভাইসে ইনস্টল করলেই পাচ্ছেন ১০ দিনের ফ্রি VIP!"
                    )
                    await cur.execute("""
                        INSERT INTO app_versions (version_code, version_name, apk_url, must_update, release_notes)
                        VALUES (37, '1.0.37', 'https://nxly.online/uploads/apks/NXLY-Stream-v1.0.37.apk', %s, %s)
                        ON DUPLICATE KEY UPDATE
                            version_name = VALUES(version_name),
                            apk_url = VALUES(apk_url),
                            must_update = VALUES(must_update),
                            release_notes = VALUES(release_notes)
                    """, (must_update_flag, notes))
                    print(f"Updated database app_versions table to v1.0.37 (code=37, must_update={must_update_flag})")
        else:
            print("Database pool not available for version update")
    except Exception as e:
        print("Version update notice:", e)

if __name__ == "__main__":
    force = 0 if ("--optional" in sys.argv or "0" in sys.argv) else 1
    asyncio.run(update_version(force))
