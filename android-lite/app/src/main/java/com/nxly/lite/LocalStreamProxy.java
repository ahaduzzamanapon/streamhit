package com.nxly.lite;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Bulletproof 127.0.0.1 HTTP Range proxy for Android 7.1.2 (API 25) MediaPlayer:
 * - Uses exact winning CDN headers (Origin/Referer: https://123movienow.cc) for direct MP4
 * - Appends &dl=1 to /fetch proxy URLs so server does not cap streams to 2MB chunks
 * - Transparently chains multiple upstream Range chunks on a single MediaPlayer socket
 *   so Stagefright NEVER hits premature EOF (1/-1004 MEDIA_ERROR_IO) after 3 seconds!
 */
public final class LocalStreamProxy {

    private ServerSocket serverSocket;
    private volatile boolean running = false;
    private Thread acceptThread;
    private final ExecutorService workers = Executors.newCachedThreadPool();

    private volatile List<Candidate> candidates = new ArrayList<>();
    private volatile int stickyCandidateIndex = -1;
    private volatile long cachedTotalLength = -1L;
    private volatile String cachedContentType = "video/mp4";

    private static final class Candidate {
        final String url;
        final boolean isDirectCdn;

        Candidate(String url, boolean isDirectCdn) {
            this.url = url;
            this.isDirectCdn = isDirectCdn;
        }
    }

    public synchronized void start() throws IOException {
        if (running && serverSocket != null && !serverSocket.isClosed()) return;
        serverSocket = new ServerSocket(0, 12, InetAddress.getByName("127.0.0.1"));
        running = true;
        acceptThread = new Thread(() -> {
            while (running) {
                try {
                    final Socket client = serverSocket.accept();
                    workers.execute(() -> handleClient(client));
                } catch (IOException e) {
                    if (!running) break;
                }
            }
        }, "NxlyLiteProxyAccept");
        acceptThread.start();
    }

    private static String appendFullDownloadParam(String url) {
        if (url == null || url.isEmpty()) return "";
        if (!url.contains("/fetch?")) return url;
        if (url.contains("dl=1")) return url;
        return url + "&dl=1";
    }

    public synchronized String setTarget(String directUrl, String proxyUrl, boolean preferProxyOnly) {
        List<Candidate> list = new ArrayList<>();
        if (!preferProxyOnly && directUrl != null && !directUrl.isEmpty()) {
            list.add(new Candidate(directUrl, true));
        }
        if (proxyUrl != null && !proxyUrl.isEmpty()) {
            String activeProxy = appendFullDownloadParam(ApiClient.rewriteToActiveHost(proxyUrl));
            list.add(new Candidate(activeProxy, false));
            String fallbackProxy = appendFullDownloadParam(ApiClient.rewriteToFallbackHost(proxyUrl));
            if (!fallbackProxy.equals(activeProxy)) {
                list.add(new Candidate(fallbackProxy, false));
            }
        }
        if (preferProxyOnly && directUrl != null && !directUrl.isEmpty()) {
            list.add(new Candidate(directUrl, true));
        }
        this.candidates = list;
        this.stickyCandidateIndex = -1;
        this.cachedTotalLength = -1L;
        this.cachedContentType = "video/mp4";
        int port = (serverSocket != null) ? serverSocket.getLocalPort() : 0;
        return "http://127.0.0.1:" + port + "/stream_" + System.currentTimeMillis() + ".mp4";
    }

    public synchronized void stop() {
        running = false;
        try {
            if (serverSocket != null) serverSocket.close();
        } catch (Exception ignored) {}
        serverSocket = null;
        try {
            workers.shutdownNow();
        } catch (Exception ignored) {}
    }

    private static long[] parseClientRange(String rangeHeader) {
        // Returns {start, end} where end == -1 means open-ended to EOF
        if (rangeHeader == null || !rangeHeader.startsWith("bytes=")) return null;
        String spec = rangeHeader.substring(6).trim();
        int comma = spec.indexOf(',');
        if (comma > 0) spec = spec.substring(0, comma).trim();
        int dash = spec.indexOf('-');
        if (dash < 0) return null;
        try {
            String sStr = spec.substring(0, dash).trim();
            String eStr = spec.substring(dash + 1).trim();
            long start = sStr.isEmpty() ? 0L : Long.parseLong(sStr);
            long end = eStr.isEmpty() ? -1L : Long.parseLong(eStr);
            return new long[] { start, end };
        } catch (Exception e) {
            return null;
        }
    }

    private static long parseTotalFromContentRange(String contentRange) {
        if (contentRange == null) return -1L;
        int slash = contentRange.lastIndexOf('/');
        if (slash < 0 || slash + 1 >= contentRange.length()) return -1L;
        String totalStr = contentRange.substring(slash + 1).trim();
        if ("*".equals(totalStr)) return -1L;
        try {
            return Long.parseLong(totalStr);
        } catch (Exception e) {
            return -1L;
        }
    }

    private static long parseContentLength(HttpURLConnection conn) {
        String cl = conn.getHeaderField("Content-Length");
        if (cl != null && !cl.isEmpty()) {
            try { return Long.parseLong(cl.trim()); } catch (Exception ignored) {}
        }
        return -1L;
    }

    private void handleClient(Socket client) {
        HttpURLConnection upstream = null;
        try {
            client.setSoTimeout(30000);
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(client.getInputStream(), StandardCharsets.US_ASCII)
            );
            String requestLine = reader.readLine();
            if (requestLine == null || requestLine.isEmpty()) return;

            boolean isHead = requestLine.startsWith("HEAD ");
            String rangeHeader = null;
            String line;
            while ((line = reader.readLine()) != null && !line.isEmpty()) {
                if (line.regionMatches(true, 0, "Range:", 0, 6)) {
                    rangeHeader = line.substring(6).trim();
                }
            }

            List<Candidate> current = this.candidates;
            if (current == null || current.isEmpty()) {
                sendSimpleError(client.getOutputStream(), "404 Not Found");
                return;
            }

            long[] parsedRange = parseClientRange(rangeHeader);
            boolean clientRequestedRange = (parsedRange != null);
            long reqStart = clientRequestedRange ? parsedRange[0] : 0L;
            long reqEnd = clientRequestedRange ? parsedRange[1] : -1L;

            // Always send Range to upstream so we reliably get 206 + Content-Range total size
            String firstUpstreamRange = (reqEnd >= reqStart)
                    ? ("bytes=" + reqStart + "-" + reqEnd)
                    : ("bytes=" + reqStart + "-");

            upstream = openBestUpstream(current, firstUpstreamRange, isHead);
            if (upstream == null) {
                sendSimpleError(client.getOutputStream(), "502 Bad Gateway");
                return;
            }

            int upStatus = upstream.getResponseCode();
            String ct = upstream.getContentType();
            if (ct != null && !ct.isEmpty() && !ct.toLowerCase().contains("text/html")) {
                cachedContentType = ct;
            }

            long totalSize = parseTotalFromContentRange(upstream.getHeaderField("Content-Range"));
            if (totalSize <= 0L) {
                long cl = parseContentLength(upstream);
                if (upStatus == 200 && cl > 0L) {
                    totalSize = cl;
                } else if (cachedTotalLength > 0L) {
                    totalSize = cachedTotalLength;
                }
            } else {
                cachedTotalLength = totalSize;
            }

            long targetEnd = reqEnd;
            if (totalSize > 0L) {
                if (targetEnd < 0L || targetEnd >= totalSize) {
                    targetEnd = totalSize - 1L;
                }
            }

            long expectedLength = (targetEnd >= reqStart) ? (targetEnd - reqStart + 1L) : parseContentLength(upstream);

            // Build clean HTTP response headers for MediaPlayer
            StringBuilder headers = new StringBuilder();
            if (clientRequestedRange && totalSize > 0L && targetEnd >= reqStart) {
                headers.append("HTTP/1.1 206 Partial Content\r\n");
                headers.append("Content-Range: bytes ").append(reqStart).append('-')
                        .append(targetEnd).append('/').append(totalSize).append("\r\n");
            } else if (clientRequestedRange && upStatus == 206) {
                headers.append("HTTP/1.1 206 Partial Content\r\n");
                String upCr = upstream.getHeaderField("Content-Range");
                if (upCr != null && !upCr.isEmpty()) {
                    headers.append("Content-Range: ").append(upCr).append("\r\n");
                }
            } else {
                headers.append("HTTP/1.1 200 OK\r\n");
            }
            headers.append("Content-Type: ").append(cachedContentType).append("\r\n");
            headers.append("Accept-Ranges: bytes\r\n");
            if (expectedLength > 0L) {
                headers.append("Content-Length: ").append(expectedLength).append("\r\n");
            }
            headers.append("Connection: close\r\n\r\n");

            OutputStream out = client.getOutputStream();
            out.write(headers.toString().getBytes(StandardCharsets.US_ASCII));
            out.flush();

            if (isHead) return;

            // Stream bytes + transparently chain next Range chunks if upstream closes early!
            long currentOffset = reqStart;
            long remaining = expectedLength; // -1 if unknown
            byte[] buffer = new byte[32768];
            int consecutiveFailures = 0;

            while (running && (remaining < 0L || remaining > 0L)) {
                if (upstream == null) {
                    String nextRange = (targetEnd >= currentOffset)
                            ? ("bytes=" + currentOffset + "-" + targetEnd)
                            : ("bytes=" + currentOffset + "-");
                    upstream = openBestUpstream(current, nextRange, false);
                    if (upstream == null) {
                        consecutiveFailures++;
                        if (consecutiveFailures >= 3) break;
                        try { Thread.sleep(400L); } catch (InterruptedException ie) { break; }
                        continue;
                    }
                    int st = upstream.getResponseCode();
                    // If server ignored Range and returned 200 from byte 0 while we need >0, abort safely
                    if (st == 200 && currentOffset > 0L) {
                        upstream.disconnect();
                        upstream = null;
                        break;
                    }
                }

                long readInThisConn = 0L;
                boolean clientDisconnected = false;
                try {
                    InputStream in = upstream.getInputStream();
                    int n;
                    while (running) {
                        int toRead = buffer.length;
                        if (remaining > 0L && remaining < toRead) {
                            toRead = (int) remaining;
                        }
                        n = in.read(buffer, 0, toRead);
                        if (n == -1) break;
                        try {
                            out.write(buffer, 0, n);
                        } catch (IOException writeErr) {
                            clientDisconnected = true;
                            break;
                        }
                        currentOffset += n;
                        readInThisConn += n;
                        if (remaining > 0L) {
                            remaining -= n;
                            if (remaining <= 0L) break;
                        }
                    }
                    if (!clientDisconnected) {
                        try { out.flush(); } catch (IOException writeErr) { clientDisconnected = true; }
                    }
                    in.close();
                } catch (IOException ioe) {
                    // Upstream socket dropped mid-stream -> reconnect on next loop iteration
                } finally {
                    try { upstream.disconnect(); } catch (Exception ignored) {}
                    upstream = null;
                }

                if (clientDisconnected) break;

                if (readInThisConn > 0L) {
                    consecutiveFailures = 0;
                } else {
                    consecutiveFailures++;
                    if (consecutiveFailures >= 3) break;
                }

                // If total length was unknown, EOF from upstream means stream finished
                if (remaining < 0L) break;
            }
        } catch (Throwable ignored) {
            // Expected when MediaPlayer cancels socket on seek/close
        } finally {
            if (upstream != null) {
                try { upstream.disconnect(); } catch (Exception ignored) {}
            }
            try { client.close(); } catch (Exception ignored) {}
        }
    }

    private HttpURLConnection openBestUpstream(List<Candidate> list, String rangeHeader, boolean isHead) {
        int size = list.size();
        int start = (stickyCandidateIndex >= 0 && stickyCandidateIndex < size) ? stickyCandidateIndex : 0;

        for (int attempt = 0; attempt < size; attempt++) {
            int idx = (start + attempt) % size;
            Candidate cand = list.get(idx);
            HttpURLConnection conn = null;
            try {
                conn = openFollowingRedirects(cand.url, cand.isDirectCdn, rangeHeader, isHead);
                int code = conn.getResponseCode();
                String ct = conn.getContentType();
                boolean looksLikeHtml = ct != null && ct.toLowerCase().contains("text/html");
                if ((code == 200 || code == 206) && !looksLikeHtml) {
                    stickyCandidateIndex = idx;
                    return conn;
                }
                conn.disconnect();
            } catch (Throwable e) {
                if (conn != null) {
                    try { conn.disconnect(); } catch (Exception ignored) {}
                }
            }
        }
        return null;
    }

    private HttpURLConnection openFollowingRedirects(String rawUrl, boolean isDirectCdn, String rangeHeader, boolean isHead) throws IOException {
        String currentUrl = rawUrl;
        for (int hops = 0; hops < 5; hops++) {
            URL url = new URL(currentUrl);
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(25000);
            conn.setRequestMethod(isHead ? "HEAD" : "GET");
            if (isDirectCdn) {
                conn.setRequestProperty("Origin", "https://123movienow.cc");
                conn.setRequestProperty("Referer", "https://123movienow.cc/");
                conn.setRequestProperty("User-Agent", "okhttp/4.12.0");
            } else {
                conn.setRequestProperty("User-Agent", "NxlyLite/1.0 (Android 7.1.2)");
            }
            conn.setRequestProperty("Accept", "*/*");
            conn.setRequestProperty("Accept-Encoding", "identity");
            if (rangeHeader != null && !rangeHeader.isEmpty()) {
                conn.setRequestProperty("Range", rangeHeader);
            }

            int code = conn.getResponseCode();
            if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                String loc = conn.getHeaderField("Location");
                conn.disconnect();
                if (loc == null || loc.isEmpty()) throw new IOException("Empty redirect");
                currentUrl = new URL(url, loc).toString();
                continue;
            }
            return conn;
        }
        throw new IOException("Too many redirects");
    }

    private void sendSimpleError(OutputStream out, String status) {
        try {
            String resp = "HTTP/1.1 " + status + "\r\nConnection: close\r\nContent-Length: 0\r\n\r\n";
            out.write(resp.getBytes(StandardCharsets.US_ASCII));
            out.flush();
        } catch (Exception ignored) {}
    }
}
