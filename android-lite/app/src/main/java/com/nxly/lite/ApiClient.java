package com.nxly.lite;

import android.net.Uri;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class ApiClient {

    // Primary + ISP-proof / Android 7.1.2 Sectigo-trusted fallback host
    private static final String[] HOSTS = new String[] {
            "https://nxly.online",
            "https://streamhit.lc-synergy.ltd"
    };

    private static volatile int activeHostIndex = 0;

    private static final ExecutorService EXECUTOR = Executors.newFixedThreadPool(3);
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    public interface Callback<T> {
        void onSuccess(T result);
        void onError(String message);
    }

    public static String getActiveBaseUrl() {
        return HOSTS[activeHostIndex];
    }

    public static String getFallbackBaseUrl() {
        return HOSTS[(activeHostIndex + 1) % HOSTS.length];
    }

    public static void runAsync(Runnable task) {
        EXECUTOR.execute(task);
    }

    public static void postMain(Runnable task) {
        MAIN.post(task);
    }

    private static String requestRaw(String pathAndQuery, String jsonBody) throws Exception {
        Exception lastErr = null;
        int startIdx = activeHostIndex;
        for (int attempt = 0; attempt < HOSTS.length; attempt++) {
            int idx = (startIdx + attempt) % HOSTS.length;
            String fullUrl = HOSTS[idx] + pathAndQuery;
            HttpURLConnection conn = null;
            try {
                URL url = new URL(fullUrl);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(15000);
                conn.setInstanceFollowRedirects(true);
                conn.setRequestProperty("User-Agent", "NxlyLite/1.0 (Android 7.1.2; GT-S7580)");
                conn.setRequestProperty("Accept", "application/json");

                if (jsonBody != null) {
                    conn.setRequestMethod("POST");
                    conn.setDoOutput(true);
                    conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                    byte[] bytes = jsonBody.getBytes(StandardCharsets.UTF_8);
                    conn.setFixedLengthStreamingMode(bytes.length);
                    OutputStream os = conn.getOutputStream();
                    os.write(bytes);
                    os.flush();
                    os.close();
                } else {
                    conn.setRequestMethod("GET");
                }

                int code = conn.getResponseCode();
                InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
                StringBuilder sb = new StringBuilder();
                if (is != null) {
                    BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8));
                    String line;
                    while ((line = br.readLine()) != null) {
                        sb.append(line);
                    }
                    br.close();
                }
                if (code >= 200 && code < 300) {
                    activeHostIndex = idx;
                    return sb.toString();
                }
                lastErr = new Exception("HTTP " + code);
            } catch (Exception e) {
                lastErr = e;
            } finally {
                if (conn != null) conn.disconnect();
            }
        }
        throw lastErr != null ? lastErr : new Exception("Network unavailable");
    }

    private static String enc(String val) {
        try {
            return URLEncoder.encode(val == null ? "" : val, "UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    private static String extractCover(JSONObject obj) {
        if (obj == null) return "";
        Object cov = obj.opt("cover");
        if (cov instanceof JSONObject) {
            String u = ((JSONObject) cov).optString("url", "");
            if (!u.isEmpty()) return u;
        } else if (cov instanceof String && !((String) cov).isEmpty()) {
            return (String) cov;
        }
        Object img = obj.opt("image");
        if (img instanceof JSONObject) {
            String u = ((JSONObject) img).optString("url", "");
            if (!u.isEmpty()) return u;
        } else if (img instanceof String && !((String) img).isEmpty()) {
            return (String) img;
        }
        return "";
    }

    private static String extractGenre(JSONObject obj) {
        if (obj == null) return "";
        Object g = obj.opt("genre");
        if (g instanceof String) return (String) g;
        if (g instanceof JSONArray) {
            JSONArray arr = (JSONArray) g;
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < arr.length(); i++) {
                String s = arr.optString(i, "").trim();
                if (!s.isEmpty()) {
                    if (sb.length() > 0) sb.append(", ");
                    sb.append(s);
                }
            }
            return sb.toString();
        }
        return "";
    }

    private static String extractYear(JSONObject obj) {
        String rd = obj.optString("releaseDate", "").trim();
        if (rd.length() >= 4) return rd.substring(0, 4);
        String y = obj.optString("year", "").trim();
        return y.length() >= 4 ? y.substring(0, 4) : "";
    }

    private static Models.MediaItem parseSummary(JSONObject o) {
        Models.MediaItem item = new Models.MediaItem();
        String sid = o.optString("subjectId", "").trim();
        if (sid.isEmpty()) sid = o.optString("id", "").trim();
        item.subjectId = sid;
        String dp = o.optString("detailPath", "").trim();
        item.detailPath = dp.isEmpty() ? sid : dp;
        item.title = o.optString("title", "").trim();
        item.coverUrl = extractCover(o);
        item.rating = o.optString("imdbRatingValue", "").trim();
        if (item.rating.isEmpty() || "null".equals(item.rating)) item.rating = "";
        item.year = extractYear(o);
        item.genre = extractGenre(o);
        item.subjectType = o.optInt("subjectType", 1);
        item.hasResource = o.optBoolean("hasResource", true);
        return item;
    }

    public static void fetchHome(final Callback<List<Models.MediaItem>> cb) {
        runAsync(() -> {
            try {
                String raw = requestRaw("/api/home?page=1&tabId=0", null);
                JSONObject root = new JSONObject(raw);
                JSONObject data = root.optJSONObject("data");
                Map<String, Models.MediaItem> unique = new LinkedHashMap<>();
                if (data != null) {
                    JSONArray sections = data.optJSONArray("operatingList");
                    if (sections == null || sections.length() == 0) {
                        sections = data.optJSONArray("items");
                    }
                    if (sections != null) {
                        for (int i = 0; i < sections.length(); i++) {
                            JSONObject sec = sections.optJSONObject(i);
                            if (sec == null) continue;
                            JSONArray subs = sec.optJSONArray("subjects");
                            if (subs != null) {
                                for (int j = 0; j < subs.length(); j++) {
                                    JSONObject s = subs.optJSONObject(j);
                                    if (s == null) continue;
                                    Models.MediaItem m = parseSummary(s);
                                    if (!m.title.isEmpty() && !m.subjectId.isEmpty()) {
                                        unique.put(m.subjectId, m);
                                    }
                                }
                            }
                            JSONObject banner = sec.optJSONObject("banner");
                            if (banner != null) {
                                JSONArray bitems = banner.optJSONArray("items");
                                if (bitems != null) {
                                    for (int j = 0; j < bitems.length(); j++) {
                                        JSONObject b = bitems.optJSONObject(j);
                                        if (b == null) continue;
                                        JSONObject sub = b.optJSONObject("subject");
                                        Models.MediaItem m = parseSummary(sub != null ? sub : b);
                                        if (m.coverUrl.isEmpty()) m.coverUrl = extractCover(b);
                                        if (m.title.isEmpty()) m.title = b.optString("title", "").trim();
                                        if (!m.title.isEmpty() && !m.subjectId.isEmpty() && !unique.containsKey(m.subjectId)) {
                                            unique.put(m.subjectId, m);
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                final List<Models.MediaItem> list = new ArrayList<>(unique.values());
                postMain(() -> cb.onSuccess(list));
            } catch (Exception e) {
                final String msg = e.getMessage() != null ? e.getMessage() : "Failed to load home";
                postMain(() -> cb.onError(msg));
            }
        });
    }

    public static void fetchBrowse(final int subjectType, final int page, final Callback<List<Models.MediaItem>> cb) {
        runAsync(() -> {
            try {
                JSONObject req = new JSONObject();
                req.put("page", page);
                req.put("pageSize", 24);
                req.put("perPage", 24);
                req.put("subjectType", subjectType);
                req.put("genre", "ALL");
                req.put("sort", "RECOMMEND");
                req.put("year", "ALL");

                String raw = requestRaw("/api/filter", req.toString());
                JSONObject root = new JSONObject(raw);
                JSONObject data = root.optJSONObject("data");
                final List<Models.MediaItem> list = new ArrayList<>();
                if (data != null) {
                    JSONArray arr = data.optJSONArray("items");
                    if (arr != null) {
                        for (int i = 0; i < arr.length(); i++) {
                            JSONObject o = arr.optJSONObject(i);
                            if (o == null) continue;
                            Models.MediaItem m = parseSummary(o);
                            if (!m.title.isEmpty() && !m.subjectId.isEmpty()) {
                                list.add(m);
                            }
                        }
                    }
                }
                postMain(() -> cb.onSuccess(list));
            } catch (Exception e) {
                final String msg = e.getMessage() != null ? e.getMessage() : "Failed to load catalog";
                postMain(() -> cb.onError(msg));
            }
        });
    }

    public static void search(final String keyword, final int page, final int subjectType, final Callback<List<Models.MediaItem>> cb) {
        runAsync(() -> {
            try {
                String path = "/api/search?keyword=" + enc(keyword)
                        + "&page=" + page
                        + "&perPage=24&subjectType=" + subjectType;
                String raw = requestRaw(path, null);
                JSONObject root = new JSONObject(raw);
                JSONObject data = root.optJSONObject("data");
                final List<Models.MediaItem> list = new ArrayList<>();
                if (data != null) {
                    JSONArray arr = data.optJSONArray("items");
                    if (arr != null) {
                        for (int i = 0; i < arr.length(); i++) {
                            JSONObject o = arr.optJSONObject(i);
                            if (o == null) continue;
                            Models.MediaItem m = parseSummary(o);
                            if (!m.title.isEmpty() && !m.subjectId.isEmpty()) {
                                list.add(m);
                            }
                        }
                    }
                }
                postMain(() -> cb.onSuccess(list));
            } catch (Exception e) {
                final String msg = e.getMessage() != null ? e.getMessage() : "Search failed";
                postMain(() -> cb.onError(msg));
            }
        });
    }

    private static List<Models.Season> parseSeasons(JSONArray arr) {
        List<Models.Season> result = new ArrayList<>();
        if (arr == null) return result;
        for (int i = 0; i < arr.length(); i++) {
            JSONObject sObj = arr.optJSONObject(i);
            if (sObj == null) continue;
            Models.Season s = new Models.Season();
            s.seasonNumber = sObj.optInt("se", sObj.optInt("seasonNumber", i + 1));
            if (s.seasonNumber <= 0) s.seasonNumber = i + 1;

            JSONArray epArr = sObj.optJSONArray("episodes");
            if (epArr != null && epArr.length() > 0) {
                for (int j = 0; j < epArr.length(); j++) {
                    JSONObject eObj = epArr.optJSONObject(j);
                    if (eObj != null) {
                        int epNum = eObj.optInt("ep", eObj.optInt("episodeNumber", j + 1));
                        if (epNum > 0) s.episodes.add(epNum);
                    }
                }
            }
            if (s.episodes.isEmpty()) {
                String allEp = sObj.optString("allEp", "").trim();
                if (!allEp.isEmpty()) {
                    String[] parts = allEp.split(",");
                    for (String p : parts) {
                        try {
                            int epNum = Integer.parseInt(p.trim());
                            if (epNum > 0) s.episodes.add(epNum);
                        } catch (Exception ignored) {}
                    }
                }
            }
            if (s.episodes.isEmpty()) {
                int maxEp = sObj.optInt("maxEp", sObj.optInt("episodeCount", 0));
                for (int e = 1; e <= maxEp; e++) {
                    s.episodes.add(e);
                }
            }
            if (!s.episodes.isEmpty()) {
                result.add(s);
            }
        }
        return result;
    }

    public static void fetchDetail(final String detailPath, final String subjectId, final Callback<Models.MediaDetail> cb) {
        runAsync(() -> {
            try {
                String path = "/api/detail?detailPath=" + enc(detailPath) + "&subjectId=" + enc(subjectId);
                String raw = requestRaw(path, null);
                JSONObject root = new JSONObject(raw);
                JSONObject d = root.optJSONObject("data");
                if (d == null) throw new Exception("Details not found");

                // Handle wrapped {subject: {...}} or flat detail JSON
                JSONObject sub = d.optJSONObject("subject");
                JSONObject src = sub != null ? sub : d;

                final Models.MediaDetail detail = new Models.MediaDetail();
                String sid = src.optString("subjectId", "").trim();
                if (sid.isEmpty()) sid = src.optString("id", subjectId).trim();
                detail.subjectId = sid.isEmpty() ? subjectId : sid;
                String dp = src.optString("detailPath", detailPath).trim();
                detail.detailPath = dp.isEmpty() ? detailPath : dp;
                detail.title = src.optString("title", "Untitled").trim();
                detail.coverUrl = extractCover(src);
                detail.description = src.optString("description", "").trim();
                detail.rating = src.optString("imdbRatingValue", "").trim();
                if ("null".equals(detail.rating)) detail.rating = "";
                detail.year = extractYear(src);
                detail.genre = extractGenre(src);
                detail.country = src.optString("countryName", "").trim();
                detail.subjectType = src.optInt("subjectType", 1);

                JSONArray seasonsArr = d.optJSONArray("seasons");
                if (seasonsArr == null) seasonsArr = src.optJSONArray("seasons");
                detail.seasons = parseSeasons(seasonsArr);

                // Fallback to /api/season-info for TV series if seasons missing
                if (detail.subjectType == 2 && detail.seasons.isEmpty()) {
                    try {
                        String sRaw = requestRaw(
                                "/api/season-info?detailPath=" + enc(detail.detailPath) + "&subjectId=" + enc(detail.subjectId),
                                null
                        );
                        JSONObject sRoot = new JSONObject(sRaw);
                        JSONObject sData = sRoot.optJSONObject("data");
                        if (sData != null) {
                            detail.seasons = parseSeasons(sData.optJSONArray("seasons"));
                        }
                    } catch (Exception ignored) {}
                }

                JSONArray dubsArr = d.optJSONArray("dubs");
                if (dubsArr == null) dubsArr = src.optJSONArray("dubs");
                if (dubsArr != null) {
                    for (int i = 0; i < dubsArr.length(); i++) {
                        JSONObject dubObj = dubsArr.optJSONObject(i);
                        if (dubObj == null) continue;
                        Models.Dub dub = new Models.Dub();
                        String nm = dubObj.optString("lanName", dubObj.optString("name", "")).trim();
                        dub.name = nm.isEmpty() ? "Audio " + (i + 1) : nm;
                        dub.subjectId = dubObj.optString("subjectId", "").trim();
                        dub.detailPath = dubObj.optString("detailPath", "").trim();
                        if (!dub.subjectId.isEmpty() || !dub.detailPath.isEmpty()) {
                            detail.dubs.add(dub);
                        }
                    }
                }

                postMain(() -> cb.onSuccess(detail));
            } catch (Exception e) {
                final String msg = e.getMessage() != null ? e.getMessage() : "Failed to load details";
                postMain(() -> cb.onError(msg));
            }
        });
    }

    public static void fetchResources(
            final String subjectId,
            final String detailPath,
            final int season,
            final int episode,
            final Callback<List<Models.StreamSource>> cb
    ) {
        runAsync(() -> {
            try {
                String path = "/api/resource?subjectId=" + enc(subjectId)
                        + "&detailPath=" + enc(detailPath)
                        + "&se=" + season
                        + "&ep=" + episode
                        + "&t=" + System.currentTimeMillis();
                String raw = requestRaw(path, null);
                JSONObject root = new JSONObject(raw);
                JSONObject data = root.optJSONObject("data");
                final List<Models.StreamSource> list = new ArrayList<>();
                if (data != null) {
                    JSONArray arr = data.optJSONArray("list");
                    if (arr != null) {
                        for (int i = 0; i < arr.length(); i++) {
                            JSONObject o = arr.optJSONObject(i);
                            if (o == null) continue;
                            Models.StreamSource s = new Models.StreamSource();
                            s.resourceId = o.optString("resourceId", "");
                            s.resolution = o.optInt("resolution", 360);
                            s.sizeBytes = o.optLong("size", 0L);

                            String rawUrl = o.optString("url", "").trim();
                            String resLink = o.optString("resourceLink", "").trim();
                            String proxy = o.optString("proxyUrl", "").trim();

                            // Extract direct URL cleanly
                            String direct = !rawUrl.isEmpty() ? rawUrl : resLink;
                            if (direct.contains("source_url=")) {
                                try {
                                    String extracted = Uri.parse(direct).getQueryParameter("source_url");
                                    if (extracted != null && extracted.startsWith("http")) {
                                        direct = extracted;
                                    }
                                } catch (Exception ignored) {}
                            }
                            s.directUrl = direct;

                            // Ensure proxy URL points to currently working host
                            if (!proxy.isEmpty()) {
                                s.proxyUrl = rewriteToActiveHost(proxy);
                            } else if (resLink.contains("/fetch?")) {
                                s.proxyUrl = rewriteToActiveHost(resLink);
                            } else if (!direct.isEmpty()) {
                                s.proxyUrl = getActiveBaseUrl() + "/fetch?source_url=" + enc(direct);
                            }

                            if (!s.directUrl.isEmpty() || !s.proxyUrl.isEmpty()) {
                                list.add(s);
                            }
                        }
                    }
                }
                // Sort ascending (360p -> 480p -> 720p -> 1080p) — best for GT-S7580
                Collections.sort(list, new Comparator<Models.StreamSource>() {
                    @Override
                    public int compare(Models.StreamSource a, Models.StreamSource b) {
                        return Integer.compare(a.resolution, b.resolution);
                    }
                });
                postMain(() -> cb.onSuccess(list));
            } catch (Exception e) {
                final String msg = e.getMessage() != null ? e.getMessage() : "No stream sources found";
                postMain(() -> cb.onError(msg));
            }
        });
    }

    public static String rewriteToActiveHost(String url) {
        if (url == null || url.isEmpty()) return "";
        String base = getActiveBaseUrl();
        if (url.startsWith("/")) return base + url;
        for (String h : HOSTS) {
            if (url.startsWith(h)) {
                return base + url.substring(h.length());
            }
        }
        return url;
    }

    public static String rewriteToFallbackHost(String url) {
        if (url == null || url.isEmpty()) return "";
        String fb = getFallbackBaseUrl();
        if (url.startsWith("/")) return fb + url;
        for (String h : HOSTS) {
            if (url.startsWith(h)) {
                return fb + url.substring(h.length());
            }
        }
        return url;
    }
}

