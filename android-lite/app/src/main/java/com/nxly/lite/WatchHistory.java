package com.nxly.lite;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Lightweight SharedPreferences JSON store for Continue Watching (max 12 recent items).
 * Persists exact playback position, season, episode, cover, and duration across restarts.
 */
public final class WatchHistory {

    private static final String PREFS = "nxly_lite_history";
    private static final String KEY_ITEMS = "items_json";
    private static final int MAX_ITEMS = 12;

    public static final class Entry {
        public String subjectId = "";
        public String detailPath = "";
        public String title = "";
        public String coverUrl = "";
        public boolean isSeries = false;
        public int season = 0;
        public int episode = 0;
        public int positionMs = 0;
        public int durationMs = 0;
        public long updatedAt = 0L;

        public int getPercent() {
            if (durationMs <= 0 || positionMs <= 0) return 0;
            int p = (int) ((positionMs * 100L) / durationMs);
            return Math.max(0, Math.min(100, p));
        }

        public String getSubtitle() {
            String t = formatTime(positionMs);
            if (isSeries && season > 0 && episode > 0) {
                return "S" + season + " E" + episode + " • " + t;
            }
            return t;
        }
    }

    public static synchronized List<Entry> getAll(Context ctx) {
        List<Entry> list = new ArrayList<>();
        if (ctx == null) return list;
        try {
            SharedPreferences sp = ctx.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String raw = sp.getString(KEY_ITEMS, "[]");
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                Entry e = new Entry();
                e.subjectId = o.optString("sid", "");
                e.detailPath = o.optString("dp", "");
                e.title = o.optString("t", "");
                e.coverUrl = o.optString("c", "");
                e.isSeries = o.optBoolean("s", false);
                e.season = o.optInt("se", 0);
                e.episode = o.optInt("ep", 0);
                e.positionMs = o.optInt("pos", 0);
                e.durationMs = o.optInt("dur", 0);
                e.updatedAt = o.optLong("ts", 0L);
                if (!e.subjectId.isEmpty() && !e.title.isEmpty()) {
                    list.add(e);
                }
            }
        } catch (Exception ignored) {}
        return list;
    }

    public static synchronized Entry findBySubject(Context ctx, String subjectId) {
        if (subjectId == null || subjectId.isEmpty()) return null;
        for (Entry e : getAll(ctx)) {
            if (subjectId.equals(e.subjectId)) return e;
        }
        return null;
    }

    public static synchronized void save(
            Context ctx,
            String subjectId,
            String detailPath,
            String title,
            String coverUrl,
            boolean isSeries,
            int season,
            int episode,
            int positionMs,
            int durationMs
    ) {
        if (ctx == null || subjectId == null || subjectId.isEmpty() || title == null || title.isEmpty()) return;
        if (positionMs < 3000) return; // Ignore accidental <3s taps

        List<Entry> all = getAll(ctx);
        String keptCover = (coverUrl != null && !coverUrl.isEmpty()) ? coverUrl : "";
        for (int i = all.size() - 1; i >= 0; i--) {
            if (subjectId.equals(all.get(i).subjectId)) {
                if (keptCover.isEmpty()) keptCover = all.get(i).coverUrl;
                all.remove(i);
            }
        }

        Entry e = new Entry();
        e.subjectId = subjectId;
        e.detailPath = detailPath != null ? detailPath : subjectId;
        e.title = title;
        e.coverUrl = keptCover;
        e.isSeries = isSeries;
        e.season = season;
        e.episode = episode;
        e.positionMs = positionMs;
        e.durationMs = Math.max(durationMs, 0);
        e.updatedAt = System.currentTimeMillis();

        all.add(0, e);
        while (all.size() > MAX_ITEMS) {
            all.remove(all.size() - 1);
        }
        writeAll(ctx, all);
    }

    public static synchronized void remove(Context ctx, String subjectId) {
        if (ctx == null || subjectId == null || subjectId.isEmpty()) return;
        List<Entry> all = getAll(ctx);
        boolean changed = false;
        for (int i = all.size() - 1; i >= 0; i--) {
            if (subjectId.equals(all.get(i).subjectId)) {
                all.remove(i);
                changed = true;
            }
        }
        if (changed) writeAll(ctx, all);
    }

    private static void writeAll(Context ctx, List<Entry> list) {
        try {
            JSONArray arr = new JSONArray();
            for (Entry e : list) {
                JSONObject o = new JSONObject();
                o.put("sid", e.subjectId);
                o.put("dp", e.detailPath);
                o.put("t", e.title);
                o.put("c", e.coverUrl);
                o.put("s", e.isSeries);
                o.put("se", e.season);
                o.put("ep", e.episode);
                o.put("pos", e.positionMs);
                o.put("dur", e.durationMs);
                o.put("ts", e.updatedAt);
                arr.put(o);
            }
            ctx.getApplicationContext()
                    .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .edit()
                    .putString(KEY_ITEMS, arr.toString())
                    .apply();
        } catch (Exception ignored) {}
    }

    public static String formatTime(int ms) {
        int totalSec = Math.max(0, ms / 1000);
        int h = totalSec / 3600;
        int m = (totalSec % 3600) / 60;
        int s = totalSec % 60;
        if (h > 0) return String.format(Locale.US, "%d:%02d:%02d", h, m, s);
        return String.format(Locale.US, "%02d:%02d", m, s);
    }
}

