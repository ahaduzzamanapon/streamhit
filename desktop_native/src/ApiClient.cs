using System;
using System.Collections;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;

namespace NxlyDesktop
{
    public class ApiClient
    {
        public const string BaseUrl = "https://nxly.online";
        public const string AppVersion = "1.0.36";

        private readonly HttpClient _http;
        private readonly string _deviceId;
        private readonly string _deviceModel;
        private readonly string _osVersion;

        // Fast in-memory session cache (0ms re-open)
        private List<HomeSectionItem> _cachedHome;
        private List<SportEventItem> _cachedSports;
        private List<TvChannelItem> _cachedTv;

        public ApiClient(string deviceId)
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
            _deviceId = deviceId;
            string host = Environment.MachineName ?? "PC";
            if (host.Length > 18) host = host.Substring(0, 18);
            _deviceModel = string.Format("Windows PC ({0})", host);

            var ver = Environment.OSVersion.Version;
            _osVersion = (ver.Major == 10 && ver.Build >= 22000)
                ? string.Format("Windows 11 ({0})", ver)
                : string.Format("Windows {0}.{1} ({2})", ver.Major, ver.Minor, ver.Build);

            var handler = new HttpClientHandler { AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate };
            _http = new HttpClient(handler);
            _http.Timeout = TimeSpan.FromSeconds(20);
            _http.DefaultRequestHeaders.TryAddWithoutValidation("User-Agent", "StreamfitDesktop/1.0.36 (Windows)");
            _http.DefaultRequestHeaders.TryAddWithoutValidation("Accept", "application/json");
            _http.DefaultRequestHeaders.TryAddWithoutValidation("X-App-Device-Id", _deviceId);
            _http.DefaultRequestHeaders.TryAddWithoutValidation("X-App-Model", _deviceModel);
            _http.DefaultRequestHeaders.TryAddWithoutValidation("X-App-OS", _osVersion);
            _http.DefaultRequestHeaders.TryAddWithoutValidation("X-App-Version", AppVersion + " (Desktop)");
        }

        public string DeviceModel { get { return _deviceModel; } }
        public string OsVersion { get { return _osVersion; } }
        public string AppVersionLabel { get { return AppVersion + " (Desktop)"; } }

        private async Task<string> GetStringAsync(string path)
        {
            string url = path.StartsWith("http") ? path : BaseUrl + path;
            var resp = await _http.GetAsync(url);
            resp.EnsureSuccessStatusCode();
            return await resp.Content.ReadAsStringAsync();
        }

        private async Task<string> PostJsonAsync(string path, object payload)
        {
            string url = path.StartsWith("http") ? path : BaseUrl + path;
            string body = JsonHelper.Serialize(payload);
            var content = new StringContent(body, Encoding.UTF8, "application/json");
            var resp = await _http.PostAsync(url, content);
            resp.EnsureSuccessStatusCode();
            return await resp.Content.ReadAsStringAsync();
        }

        public async Task<List<HomeSectionItem>> GetHomeFeedAsync(bool forceRefresh = false)
        {
            if (!forceRefresh && _cachedHome != null && _cachedHome.Count > 0) return _cachedHome;

            string json = await GetStringAsync("/api/home?page=1&tabId=0");
            var root = JsonHelper.ParseDict(json);
            var data = JsonHelper.Dict(root, "data");
            var list = JsonHelper.Arr(data, "operatingList") ?? JsonHelper.Arr(data, "items");
            var sections = new List<HomeSectionItem>();

            if (list != null)
            {
                foreach (object obj in list)
                {
                    var secDict = obj as Dictionary<string, object>;
                    if (secDict == null) continue;
                    var subjectsArr = JsonHelper.Arr(secDict, "subjects");
                    if (subjectsArr == null || subjectsArr.Count == 0) continue;

                    var sec = new HomeSectionItem { Title = JsonHelper.Str(secDict, "title", "Featured") };
                    foreach (object sObj in subjectsArr)
                    {
                        var item = ParseMediaItem(sObj as Dictionary<string, object>);
                        if (item != null) sec.Subjects.Add(item);
                    }
                    if (sec.Subjects.Count > 0) sections.Add(sec);
                }
            }
            _cachedHome = sections;
            return sections;
        }

        public async Task<List<MediaItem>> FilterCatalogAsync(int page, int subjectType, string genre, string year, string sort)
        {
            var req = new Dictionary<string, object>
            {
                { "page", page },
                { "pageSize", 24 },
                { "subjectType", subjectType },
                { "genre", genre },
                { "year", year },
                { "sort", sort }
            };
            string json = await PostJsonAsync("/api/filter", req);
            return ParseItemsList(json);
        }

        public async Task<List<MediaItem>> SearchCatalogAsync(string keyword)
        {
            var req = new Dictionary<string, object>
            {
                { "keyword", keyword },
                { "page", 1 },
                { "perPage", 30 },
                { "subjectType", 0 }
            };
            string json = await PostJsonAsync("/api/search", req);
            return ParseItemsList(json);
        }

        private List<MediaItem> ParseItemsList(string json)
        {
            var root = JsonHelper.ParseDict(json);
            var data = JsonHelper.Dict(root, "data");
            var arr = JsonHelper.Arr(data, "items");
            var res = new List<MediaItem>();
            if (arr != null)
            {
                foreach (object obj in arr)
                {
                    var item = ParseMediaItem(obj as Dictionary<string, object>);
                    if (item != null) res.Add(item);
                }
            }
            return res;
        }

        private MediaItem ParseMediaItem(Dictionary<string, object> d)
        {
            if (d == null) return null;
            string sid = JsonHelper.Str(d, "subjectId");
            if (string.IsNullOrEmpty(sid)) sid = JsonHelper.Str(d, "id");
            string dPath = JsonHelper.Str(d, "detailPath");
            if (string.IsNullOrEmpty(dPath)) dPath = sid;

            string rel = JsonHelper.Str(d, "releaseDate");
            string year = rel.Contains("-") ? rel.Split('-')[0] : (rel.Length >= 4 ? rel.Substring(0, 4) : "HD");

            return new MediaItem
            {
                SubjectId = sid,
                DetailPath = dPath,
                Title = JsonHelper.Str(d, "title", "Untitled"),
                CoverUrl = JsonHelper.ExtractCover(d.ContainsKey("cover") ? d["cover"] : null),
                Rating = JsonHelper.Str(d, "imdbRatingValue", "7.5"),
                Year = year,
                SubjectType = JsonHelper.IntVal(d, "subjectType", 1)
            };
        }

        public async Task<MediaDetail> GetDetailAsync(string detailPath, string subjectId)
        {
            string url = string.Format("/api/detail?detailPath={0}&subjectId={1}",
                Uri.EscapeDataString(detailPath ?? ""),
                Uri.EscapeDataString(subjectId ?? ""));
            string json = await GetStringAsync(url);
            var root = JsonHelper.ParseDict(json);
            var d = JsonHelper.Dict(root, "data");
            if (d == null) return null;

            string rel = JsonHelper.Str(d, "releaseDate");
            string year = rel.Contains("-") ? rel.Split('-')[0] : (rel.Length >= 4 ? rel.Substring(0, 4) : "2026");

            var detail = new MediaDetail
            {
                SubjectId = JsonHelper.Str(d, "subjectId", JsonHelper.Str(d, "id")),
                DetailPath = JsonHelper.Str(d, "detailPath", detailPath),
                Title = JsonHelper.Str(d, "title", "Untitled"),
                CoverUrl = JsonHelper.ExtractCover(d.ContainsKey("cover") ? d["cover"] : null),
                Description = JsonHelper.Str(d, "description", "Watch in HD on NXLY Stream Desktop."),
                Rating = JsonHelper.Str(d, "imdbRatingValue", "7.5"),
                Year = year,
                Country = JsonHelper.Str(d, "countryName", "Global"),
                SubjectType = JsonHelper.IntVal(d, "subjectType", 1)
            };

            var seasonsArr = JsonHelper.Arr(d, "seasons");
            if (seasonsArr != null)
            {
                foreach (object sObj in seasonsArr)
                {
                    var sd = sObj as Dictionary<string, object>;
                    if (sd == null) continue;
                    int se = JsonHelper.IntVal(sd, "se", JsonHelper.IntVal(sd, "seasonNumber", 1));
                    var sData = new SeasonData { SeasonNumber = se };

                    var epArr = JsonHelper.Arr(sd, "episodes");
                    if (epArr != null && epArr.Count > 0)
                    {
                        foreach (object eObj in epArr)
                        {
                            var ed = eObj as Dictionary<string, object>;
                            if (ed != null) sData.Episodes.Add(JsonHelper.IntVal(ed, "ep", JsonHelper.IntVal(ed, "episodeNumber", 1)));
                        }
                    }
                    else
                    {
                        string allEp = JsonHelper.Str(sd, "allEp");
                        if (!string.IsNullOrEmpty(allEp))
                        {
                            foreach (string part in allEp.Split(','))
                            {
                                int n;
                                if (int.TryParse(part.Trim(), out n) && n > 0) sData.Episodes.Add(n);
                            }
                        }
                        if (sData.Episodes.Count == 0)
                        {
                            int maxEp = JsonHelper.IntVal(sd, "maxEp", JsonHelper.IntVal(sd, "episodeCount", 0));
                            for (int i = 1; i <= maxEp; i++) sData.Episodes.Add(i);
                        }
                    }
                    if (sData.Episodes.Count > 0) detail.Seasons.Add(sData);
                }
            }

            var dubsArr = JsonHelper.Arr(d, "dubs");
            if (dubsArr != null)
            {
                foreach (object dObj in dubsArr)
                {
                    var dd = dObj as Dictionary<string, object>;
                    if (dd == null) continue;
                    string dName = JsonHelper.Str(dd, "lanName");
                    if (string.IsNullOrEmpty(dName)) dName = JsonHelper.Str(dd, "name", JsonHelper.Str(dd, "language", "Audio"));
                    string dLang = JsonHelper.Str(dd, "language", dName);
                    bool isOrig = JsonHelper.BoolVal(dd, "original", dName.ToLower().Contains("original"));
                    detail.Dubs.Add(new DubData
                    {
                        Name = dName,
                        Language = dLang,
                        IsOriginal = isOrig,
                        SubjectId = JsonHelper.Str(dd, "subjectId"),
                        DetailPath = JsonHelper.Str(dd, "detailPath")
                    });
                }
            }

            return detail;
        }

        public async Task<List<StreamResourceItem>> GetResourcesAsync(string subjectId, string detailPath, int se, int ep)
        {
            long ts = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            string url = string.Format("/api/resource?subjectId={0}&detailPath={1}&se={2}&ep={3}&t={4}",
                Uri.EscapeDataString(subjectId ?? ""),
                Uri.EscapeDataString(detailPath ?? ""),
                se, ep, ts);
            string json = await GetStringAsync(url);
            var root = JsonHelper.ParseDict(json);
            var data = JsonHelper.Dict(root, "data");
            var arr = JsonHelper.Arr(data, "list");
            var res = new List<StreamResourceItem>();
            if (arr != null)
            {
                foreach (object obj in arr)
                {
                    var rd = obj as Dictionary<string, object>;
                    if (rd == null) continue;
                    string u = JsonHelper.Str(rd, "url");
                    if (string.IsNullOrEmpty(u)) u = JsonHelper.Str(rd, "resourceLink");
                    if (string.IsNullOrEmpty(u)) continue;
                    if (u.StartsWith("/")) u = BaseUrl + u;
                    string p = JsonHelper.Str(rd, "proxyUrl");
                    if (string.IsNullOrEmpty(p) && u.StartsWith("http"))
                        p = BaseUrl + "/fetch?source_url=" + Uri.EscapeDataString(u);
                    int rVal = JsonHelper.IntVal(rd, "resolution", 720);
                    res.Add(new StreamResourceItem
                    {
                        Resolution = rVal,
                        QualityLabel = rVal > 0 ? rVal + "p" : JsonHelper.Str(rd, "quality", "HD"),
                        Size = JsonHelper.LongVal(rd, "size", 0),
                        Url = u,
                        ProxyUrl = p
                    });
                }
            }
            res.Sort((a, b) => b.Resolution.CompareTo(a.Resolution));
            return res;
        }

        public async Task<List<CaptionTrackItem>> GetCaptionsAsync(string subjectId, string detailPath, int se, int ep)
        {
            var res = new List<CaptionTrackItem>();
            try
            {
                string url = string.Format("/api/captions?subjectId={0}&detailPath={1}&se={2}&ep={3}",
                    Uri.EscapeDataString(subjectId ?? ""), Uri.EscapeDataString(detailPath ?? ""), se, ep);
                string json = await GetStringAsync(url);
                var root = JsonHelper.ParseDict(json);
                var data = JsonHelper.Dict(root, "data");
                var arr = JsonHelper.Arr(data, "list");
                if (arr != null)
                {
                    foreach (object obj in arr)
                    {
                        var cd = obj as Dictionary<string, object>;
                        if (cd == null) continue;
                        string cu = JsonHelper.Str(cd, "url");
                        if (!string.IsNullOrEmpty(cu))
                        {
                            res.Add(new CaptionTrackItem
                            {
                                Label = JsonHelper.Str(cd, "label", "Subtitle"),
                                Lang = JsonHelper.Str(cd, "lang", "en"),
                                Url = cu
                            });
                        }
                    }
                }
            }
            catch { }
            return res;
        }

        private const string AndroidTvM3uUrl = "https://raw.githubusercontent.com/saeidrahmanbd/BDIX-IPTV/main/IPTV-Playlist.m3u";
        private const string WorldSportsJsonUrl = "https://raw.githubusercontent.com/sportlive18/Sportlink-Live/main/api/world-sports.json";

        private async Task<string> GetExternalStringAsync(string url, string ua = "Mozilla/5.0 (Linux; Android 14)")
        {
            var req = new HttpRequestMessage(HttpMethod.Get, url);
            req.Headers.TryAddWithoutValidation("User-Agent", ua);
            var resp = await _http.SendAsync(req);
            resp.EnsureSuccessStatusCode();
            return await resp.Content.ReadAsStringAsync();
        }

        public async Task<List<SportEventItem>> GetLiveSportsAsync(bool forceRefresh = false)
        {
            if (!forceRefresh && _cachedSports != null && _cachedSports.Count > 0) return _cachedSports;
            var outList = new List<SportEventItem>();

            // Try primary Android World Sports feed + NXLY API
            string json = "";
            try { json = await GetStringAsync("/api/sports/live"); } catch { }
            ParseSportsJsonInto(json, outList);

            if (outList.Count == 0)
            {
                try
                {
                    string wsJson = await GetExternalStringAsync(WorldSportsJsonUrl);
                    ParseSportsJsonInto(wsJson, outList);
                }
                catch { }
            }

            _cachedSports = outList;
            return outList;
        }

        private void ParseSportsJsonInto(string json, List<SportEventItem> outList)
        {
            if (string.IsNullOrEmpty(json)) return;
            var root = JsonHelper.ParseDict(json);
            var arr = JsonHelper.Arr(root, "list");
            if (arr != null)
            {
                foreach (object obj in arr)
                {
                    var ed = obj as Dictionary<string, object>;
                    if (ed == null) continue;
                    string rootDrm = JsonHelper.Str(ed, "drm_key", JsonHelper.Str(ed, "drmKey"));
                    var linksArr = JsonHelper.Arr(ed, "streamLinks") ?? JsonHelper.Arr(ed, "stream_links");
                    var servers = ParseServers(linksArr, rootDrm);
                    if (servers.Count == 0) continue;
                    string mt = JsonHelper.Str(ed, "match_time", "LIVE");
                    outList.Add(new SportEventItem
                    {
                        Title = JsonHelper.Str(ed, "title", JsonHelper.Str(ed, "match_title", "Live Match")),
                        League = JsonHelper.Str(ed, "league", "International Sports"),
                        IsLive = mt.ToUpper().Contains("LIVE"),
                        MatchTime = mt,
                        Servers = servers
                    });
                }
            }

            var matches = JsonHelper.Arr(root, "matches");
            if (matches != null)
            {
                foreach (object obj in matches)
                {
                    var md = obj as Dictionary<string, object>;
                    if (md == null) continue;
                    var urlsArr = JsonHelper.Arr(md, "server_urls");
                    var servers = new List<StreamServerItem>();
                    if (urlsArr != null)
                    {
                        int idx = 1;
                        foreach (object uObj in urlsArr)
                        {
                            string u = Convert.ToString(uObj);
                            if (!string.IsNullOrEmpty(u))
                            {
                                servers.Add(new StreamServerItem { Label = "Server " + idx, Url = u });
                                idx++;
                            }
                        }
                    }
                    if (servers.Count == 0) continue;
                    string sd = JsonHelper.Str(md, "status_display", "LIVE");
                    string title = JsonHelper.Str(md, "teams");
                    if (string.IsNullOrEmpty(title)) title = JsonHelper.Str(md, "title", "Live Match");
                    outList.Add(new SportEventItem
                    {
                        Title = title,
                        League = JsonHelper.Str(md, "league", JsonHelper.Str(md, "sport", "Live Sports")),
                        IsLive = JsonHelper.Str(md, "status").ToLower() == "live" || sd.ToUpper() == "LIVE",
                        MatchTime = sd,
                        Servers = servers
                    });
                }
            }
        }

        public async Task<List<TvChannelItem>> GetLiveTvAsync(bool forceRefresh = false)
        {
            if (!forceRefresh && _cachedTv != null && _cachedTv.Count > 0) return _cachedTv;
            var outList = new List<TvChannelItem>();

            // Exact same primary M3U feed as Android LiveTvRepository.kt
            try
            {
                string m3u = await GetExternalStringAsync(AndroidTvM3uUrl);
                var parsed = ParseM3uPlaylist(m3u);
                if (parsed.Count > 0) outList = parsed;
            }
            catch { }

            // Fallback to /api/tv/channels if GitHub M3U unavailable
            if (outList.Count == 0)
            {
                try
                {
                    string json = await GetStringAsync("/api/tv/channels");
                    var root = JsonHelper.ParseDict(json);
                    var arr = JsonHelper.Arr(root, "list");
                    if (arr != null)
                    {
                        foreach (object obj in arr)
                        {
                            var cd = obj as Dictionary<string, object>;
                            if (cd == null) continue;
                            var sArr = JsonHelper.Arr(cd, "servers") ?? JsonHelper.Arr(cd, "streamLinks");
                            var servers = ParseServers(sArr, "");
                            if (servers.Count == 0) continue;
                            outList.Add(new TvChannelItem
                            {
                                Id = JsonHelper.Str(cd, "id"),
                                Name = JsonHelper.Str(cd, "name", "Live TV"),
                                Logo = JsonHelper.Str(cd, "logo"),
                                Category = JsonHelper.Str(cd, "category", "General"),
                                Servers = servers
                            });
                        }
                    }
                }
                catch { }
            }

            if (outList.Count > 0) _cachedTv = outList;
            return outList;
        }

        private class RawM3uCh
        {
            public string Name;
            public string Logo;
            public string Category;
            public string Url;
        }

        private static string ExtractM3uAttr(string line, string attr)
        {
            string key = attr + "=\"";
            int idx = line.IndexOf(key, StringComparison.OrdinalIgnoreCase);
            if (idx < 0) return "";
            int start = idx + key.Length;
            int end = line.IndexOf('"', start);
            if (end <= start) return "";
            return line.Substring(start, end - start).Trim();
        }

        private static List<TvChannelItem> ParseM3uPlaylist(string content)
        {
            var result = new List<TvChannelItem>();
            if (string.IsNullOrEmpty(content)) return result;

            string[] lines = content.Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            var rawList = new List<RawM3uCh>();

            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (!line.StartsWith("#EXTINF", StringComparison.OrdinalIgnoreCase)) continue;

                string cat = ExtractM3uAttr(line, "group-title");
                if (string.IsNullOrEmpty(cat)) cat = "General";
                string logo = ExtractM3uAttr(line, "tvg-logo");
                string tvgName = ExtractM3uAttr(line, "tvg-name");
                int commaIdx = line.LastIndexOf(',');
                string commaName = commaIdx >= 0 && commaIdx + 1 < line.Length ? line.Substring(commaIdx + 1).Trim() : "";
                string chName = !string.IsNullOrEmpty(tvgName) ? tvgName : (!string.IsNullOrEmpty(commaName) ? commaName : "Live Channel");

                string streamUrl = "";
                for (int j = i + 1; j < lines.Length; j++)
                {
                    string nl = lines[j].Trim();
                    if (!string.IsNullOrEmpty(nl) && !nl.StartsWith("#"))
                    {
                        streamUrl = nl;
                        i = j;
                        break;
                    }
                }

                if (!string.IsNullOrEmpty(streamUrl))
                {
                    rawList.Add(new RawM3uCh { Name = chName, Logo = logo, Category = cat, Url = streamUrl });
                }
            }

            // Group channels with identical names into Server 1, Server 2, etc. (matching LiveTvRepository.kt)
            var grouped = new Dictionary<string, List<RawM3uCh>>();
            var orderKeys = new List<string>();
            foreach (var r in rawList)
            {
                string k = r.Name.ToLower().Trim();
                List<RawM3uCh> bucket;
                if (!grouped.TryGetValue(k, out bucket))
                {
                    bucket = new List<RawM3uCh>();
                    grouped[k] = bucket;
                    orderKeys.Add(k);
                }
                bucket.Add(r);
            }

            foreach (string k in orderKeys)
            {
                var grp = grouped[k];
                var first = grp[0];
                string bestLogo = "";
                string bestCat = first.Category;
                var seenUrls = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                var servers = new List<StreamServerItem>();

                foreach (var item in grp)
                {
                    if (string.IsNullOrEmpty(bestLogo) && !string.IsNullOrEmpty(item.Logo)) bestLogo = item.Logo;
                    if (!string.IsNullOrEmpty(item.Category) &&
                        !item.Category.Equals("Backup", StringComparison.OrdinalIgnoreCase) &&
                        !item.Category.Equals("General", StringComparison.OrdinalIgnoreCase))
                    {
                        bestCat = item.Category;
                    }
                    string u = item.Url.Trim();
                    if (!string.IsNullOrEmpty(u) && seenUrls.Add(u))
                    {
                        servers.Add(new StreamServerItem
                        {
                            Label = "Server " + (servers.Count + 1),
                            Url = u
                        });
                    }
                }

                if (servers.Count > 0)
                {
                    result.Add(new TvChannelItem
                    {
                        Id = first.Name.GetHashCode().ToString(),
                        Name = first.Name,
                        Logo = bestLogo,
                        Category = bestCat,
                        Servers = servers
                    });
                }
            }
            return result;
        }

        private List<StreamServerItem> ParseServers(ArrayList arr, string fallbackDrm)
        {
            var list = new List<StreamServerItem>();
            if (arr == null) return list;
            int idx = 1;
            foreach (object obj in arr)
            {
                var d = obj as Dictionary<string, object>;
                if (d == null) continue;
                string u = JsonHelper.Str(d, "url");
                if (string.IsNullOrEmpty(u)) continue;
                string key = JsonHelper.Str(d, "licenseKey", JsonHelper.Str(d, "license_key", JsonHelper.Str(d, "drm_key", fallbackDrm)));
                var hdrs = new Dictionary<string, string>();
                var hd = JsonHelper.Dict(d, "headers");
                if (hd != null)
                {
                    foreach (var kv in hd)
                    {
                        if (kv.Value != null) hdrs[kv.Key] = Convert.ToString(kv.Value);
                    }
                }
                list.Add(new StreamServerItem
                {
                    Label = JsonHelper.Str(d, "label", "Server " + idx),
                    Url = u,
                    LicenseKey = key,
                    Headers = hdrs
                });
                idx++;
            }
            return list;
        }

        public async Task<VipStatus> SyncReferralAsync()
        {
            var payload = new Dictionary<string, object> { { "device_id", _deviceId }, { "device_model", _deviceModel } };
            string json = await PostJsonAsync("/api/referral/sync", payload);
            var root = JsonHelper.ParseDict(json);
            return new VipStatus
            {
                IsPremium = JsonHelper.BoolVal(root, "is_premium", false),
                ReferralCode = JsonHelper.Str(root, "referral_code", "------"),
                DaysLeft = JsonHelper.IntVal(root, "premium_days_left", 0),
                TotalReferrals = JsonHelper.IntVal(root, "total_referrals", 0)
            };
        }

        public async Task<string> ClaimReferralAsync(string code)
        {
            var payload = new Dictionary<string, object> {
                { "device_id", _deviceId }, { "referral_code", code }, { "device_model", _deviceModel }
            };
            string json = await PostJsonAsync("/api/referral/claim", payload);
            var root = JsonHelper.ParseDict(json);
            if (JsonHelper.IntVal(root, "code", 1) == 0)
                return "OK:" + JsonHelper.Str(root, "message", "3 Days Free VIP activated!");
            return "ERR:" + JsonHelper.Str(root, "error", "Could not claim code.");
        }

        public async Task<AdConfigData> GetAdConfigAsync()
        {
            string json = await GetStringAsync("/api/ad/config");
            var root = JsonHelper.ParseDict(json);
            var cfg = new AdConfigData
            {
                Enabled = JsonHelper.BoolVal(root, "enabled", true),
                SponsorUrl = JsonHelper.Str(root, "sponsor_url", "https://uplcm.com/4/12189723"),
                DurationSeconds = Math.Max(3, JsonHelper.IntVal(root, "duration_clicked", JsonHelper.IntVal(root, "duration", 10))),
                PlaybackIntervalMinutes = Math.Max(1, JsonHelper.IntVal(root, "playback_interval_minutes", 25)),
                DialogTitle = JsonHelper.Str(root, "dialog_title", "VIP Sponsor Center"),
                DialogMessage = JsonHelper.Str(root, "dialog_message", "Support NXLY Stream! Open sponsor or wait for the countdown.")
            };
            var pDict = JsonHelper.Dict(root, "placements");
            if (pDict != null)
            {
                foreach (var kv in pDict)
                {
                    var pd = kv.Value as Dictionary<string, object>;
                    if (pd != null)
                    {
                        cfg.Placements[kv.Key] = new AdPlacementCfg
                        {
                            Enabled = JsonHelper.BoolVal(pd, "enabled", true),
                            Url = JsonHelper.Str(pd, "url", ""),
                            IntervalMinutes = JsonHelper.IntVal(pd, "interval_minutes", 25)
                        };
                    }
                }
            }
            return cfg;
        }

        public async Task<NoticePopupData> GetPopupNoticeAsync()
        {
            try
            {
                string json = await GetStringAsync("/api/app/popup");
                var root = JsonHelper.ParseDict(json);
                return new NoticePopupData
                {
                    Enabled = JsonHelper.BoolVal(root, "enabled", false),
                    Title = JsonHelper.Str(root, "title"),
                    Message = JsonHelper.Str(root, "message"),
                    ActionUrl = JsonHelper.Str(root, "action_url"),
                    ButtonText = JsonHelper.Str(root, "button_text", "Open")
                };
            }
            catch { return null; }
        }

        public void RecordAdEventFireAndForget(string eventType, string title)
        {
            Task.Run(async () =>
            {
                try
                {
                    await PostJsonAsync("/api/ad/event", new Dictionary<string, object> {
                        { "event", eventType }, { "device_id", _deviceId },
                        { "device_model", _deviceModel }, { "video_title", title ?? "PC Media" }
                    });
                }
                catch { }
            });
        }

        public void SendHeartbeatFireAndForget(string title, string detailPath, bool isWatching)
        {
            Task.Run(async () =>
            {
                try
                {
                    await PostJsonAsync("/api/app/heartbeat", new Dictionary<string, object> {
                        { "device_id", _deviceId },
                        { "device_model", _deviceModel },
                        { "os_version", _osVersion },
                        { "app_version", AppVersion + " (Desktop)" },
                        { "current_watching", isWatching ? (title ?? "") : "" },
                        { "detail_path", isWatching ? (detailPath ?? "") : "" },
                        { "is_watching", isWatching ? "1" : "0" }
                    });
                }
                catch { }
            });
        }
    }
}

