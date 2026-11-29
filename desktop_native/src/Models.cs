using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Web.Script.Serialization;

namespace NxlyDesktop
{
    public class StreamServerItem
    {
        public string Label { get; set; }
        public string Url { get; set; }
        public string LicenseKey { get; set; }
        public Dictionary<string, string> Headers { get; set; }

        public StreamServerItem()
        {
            Label = "Server";
            Url = "";
            LicenseKey = "";
            Headers = new Dictionary<string, string>();
        }
    }

    public class SportEventItem
    {
        public string Title { get; set; }
        public string League { get; set; }
        public bool IsLive { get; set; }
        public string MatchTime { get; set; }
        public List<StreamServerItem> Servers { get; set; }

        public SportEventItem()
        {
            Servers = new List<StreamServerItem>();
        }
    }

    public class TvChannelItem
    {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Logo { get; set; }
        public string Category { get; set; }
        public List<StreamServerItem> Servers { get; set; }

        public TvChannelItem()
        {
            Category = "General";
            Servers = new List<StreamServerItem>();
        }
    }

    public class MediaItem
    {
        public string SubjectId { get; set; }
        public string DetailPath { get; set; }
        public string Title { get; set; }
        public string CoverUrl { get; set; }
        public string Rating { get; set; }
        public string Year { get; set; }
        public int SubjectType { get; set; }
    }

    public class HomeSectionItem
    {
        public string Title { get; set; }
        public List<MediaItem> Subjects { get; set; }

        public HomeSectionItem()
        {
            Subjects = new List<MediaItem>();
        }
    }

    public class SeasonData
    {
        public int SeasonNumber { get; set; }
        public List<int> Episodes { get; set; }

        public SeasonData()
        {
            Episodes = new List<int>();
        }
    }

    public class DubData
    {
        public string Name { get; set; }
        public string Language { get; set; }
        public bool IsOriginal { get; set; }
        public string SubjectId { get; set; }
        public string DetailPath { get; set; }
    }

    public class MediaDetail
    {
        public string SubjectId { get; set; }
        public string DetailPath { get; set; }
        public string Title { get; set; }
        public string CoverUrl { get; set; }
        public string Description { get; set; }
        public string Rating { get; set; }
        public string Year { get; set; }
        public string Country { get; set; }
        public int SubjectType { get; set; }
        public List<SeasonData> Seasons { get; set; }
        public List<DubData> Dubs { get; set; }

        public MediaDetail()
        {
            Seasons = new List<SeasonData>();
            Dubs = new List<DubData>();
        }
    }

    public class StreamResourceItem
    {
        public int Resolution { get; set; }
        public string QualityLabel { get; set; }
        public long Size { get; set; }
        public string Url { get; set; }
        public string ProxyUrl { get; set; }
    }

    public class CaptionTrackItem
    {
        public string Label { get; set; }
        public string Lang { get; set; }
        public string Url { get; set; }
    }

    public class VipStatus
    {
        public bool IsPremium { get; set; }
        public string ReferralCode { get; set; }
        public int DaysLeft { get; set; }
        public int TotalReferrals { get; set; }

        public VipStatus()
        {
            ReferralCode = "------";
        }
    }

    public class AdPlacementCfg
    {
        public bool Enabled { get; set; }
        public string Url { get; set; }
        public int IntervalMinutes { get; set; }
    }

    public class AdConfigData
    {
        public bool Enabled { get; set; }
        public string SponsorUrl { get; set; }
        public int DurationSeconds { get; set; }
        public int PlaybackIntervalMinutes { get; set; }
        public string DialogTitle { get; set; }
        public string DialogMessage { get; set; }
        public Dictionary<string, AdPlacementCfg> Placements { get; set; }

        public AdConfigData()
        {
            Enabled = true;
            SponsorUrl = "https://uplcm.com/4/12189723";
            DurationSeconds = 10;
            PlaybackIntervalMinutes = 25;
            DialogTitle = "VIP Sponsor Center";
            DialogMessage = "Support NXLY Stream! Open the sponsor page or wait for the countdown to continue.";
            Placements = new Dictionary<string, AdPlacementCfg>();
        }
    }

    public class NoticePopupData
    {
        public bool Enabled { get; set; }
        public string Title { get; set; }
        public string Message { get; set; }
        public string ActionUrl { get; set; }
        public string ButtonText { get; set; }
    }

    public class DownloadEntry
    {
        public string Id { get; set; }
        public string Title { get; set; }
        public string Quality { get; set; }
        public string CoverUrl { get; set; }
        public string Url { get; set; }
        public string FilePath { get; set; }
        public long DownloadedBytes { get; set; }
        public long TotalBytes { get; set; }
        public int Progress { get; set; }
        public string Status { get; set; }
        public string Error { get; set; }
    }

    public class WatchHistoryEntry
    {
        public string SubjectId { get; set; }
        public string DetailPath { get; set; }
        public string Title { get; set; }
        public string CoverUrl { get; set; }
        public int SeasonNum { get; set; }
        public int EpisodeNum { get; set; }
        public bool IsSeries { get; set; }
        public string DubSubjectId { get; set; }
        public string DubName { get; set; }
        public string DubLanguage { get; set; }
    }

    public class AppLocalState
    {
        public string DeviceId { get; set; }
        public List<DownloadEntry> Downloads { get; set; }
        public List<WatchHistoryEntry> WatchHistory { get; set; }
        public List<string> SearchHistory { get; set; }

        public AppLocalState()
        {
            Downloads = new List<DownloadEntry>();
            WatchHistory = new List<WatchHistoryEntry>();
            SearchHistory = new List<string>();
        }
    }

    public static class JsonHelper
    {
        private static readonly JavaScriptSerializer _ser = new JavaScriptSerializer { MaxJsonLength = 32 * 1024 * 1024 };

        public static Dictionary<string, object> ParseDict(string json)
        {
            if (string.IsNullOrEmpty(json)) return new Dictionary<string, object>();
            object obj = _ser.DeserializeObject(json);
            return obj as Dictionary<string, object> ?? new Dictionary<string, object>();
        }

        public static string Serialize(object obj)
        {
            return _ser.Serialize(obj);
        }

        public static T Deserialize<T>(string json) where T : new()
        {
            if (string.IsNullOrEmpty(json)) return new T();
            try
            {
                return _ser.Deserialize<T>(json);
            }
            catch
            {
                return new T();
            }
        }

        public static string Str(Dictionary<string, object> d, string key, string def = "")
        {
            if (d == null || !d.ContainsKey(key) || d[key] == null) return def;
            return Convert.ToString(d[key]) ?? def;
        }

        public static int IntVal(Dictionary<string, object> d, string key, int def = 0)
        {
            if (d == null || !d.ContainsKey(key) || d[key] == null) return def;
            int v;
            return int.TryParse(Convert.ToString(d[key]), out v) ? v : def;
        }

        public static long LongVal(Dictionary<string, object> d, string key, long def = 0)
        {
            if (d == null || !d.ContainsKey(key) || d[key] == null) return def;
            long v;
            return long.TryParse(Convert.ToString(d[key]), out v) ? v : def;
        }

        public static bool BoolVal(Dictionary<string, object> d, string key, bool def = false)
        {
            if (d == null || !d.ContainsKey(key) || d[key] == null) return def;
            object raw = d[key];
            if (raw is bool) return (bool)raw;
            string s = Convert.ToString(raw).Trim().ToLower();
            if (s == "1" || s == "true") return true;
            if (s == "0" || s == "false") return false;
            return def;
        }

        public static Dictionary<string, object> Dict(Dictionary<string, object> d, string key)
        {
            if (d == null || !d.ContainsKey(key)) return null;
            return d[key] as Dictionary<string, object>;
        }

        public static ArrayList Arr(Dictionary<string, object> d, string key)
        {
            if (d == null || !d.ContainsKey(key)) return null;
            object raw = d[key];
            if (raw is ArrayList) return (ArrayList)raw;
            if (raw is object[]) return new ArrayList((object[])raw);
            return null;
        }

        public static string ExtractCover(object raw)
        {
            if (raw == null) return "";
            if (raw is string) return (string)raw;
            var d = raw as Dictionary<string, object>;
            if (d != null) return Str(d, "url");
            return "";
        }
    }

    public static class StateStore
    {
        public static readonly string AppDataDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "NXLYStream"
        );
        public static readonly string StatePath = Path.Combine(AppDataDir, "state.json");
        public static readonly string DownloadsDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.MyVideos),
            "NXLY Stream"
        );

        public static AppLocalState Load()
        {
            if (!Directory.Exists(AppDataDir)) Directory.CreateDirectory(AppDataDir);
            if (!Directory.Exists(DownloadsDir)) Directory.CreateDirectory(DownloadsDir);

            AppLocalState st = null;
            if (File.Exists(StatePath))
            {
                try
                {
                    st = JsonHelper.Deserialize<AppLocalState>(File.ReadAllText(StatePath));
                }
                catch { }
            }
            if (st == null) st = new AppLocalState();
            if (string.IsNullOrEmpty(st.DeviceId))
            {
                st.DeviceId = "win-" + Guid.NewGuid().ToString();
                Save(st);
            }
            if (st.Downloads == null) st.Downloads = new List<DownloadEntry>();
            if (st.WatchHistory == null) st.WatchHistory = new List<WatchHistoryEntry>();
            if (st.SearchHistory == null) st.SearchHistory = new List<string>();
            foreach (var dl in st.Downloads)
            {
                if (dl.Status == "downloading") dl.Status = "failed";
            }
            return st;
        }

        public static void Save(AppLocalState state)
        {
            try
            {
                if (!Directory.Exists(AppDataDir)) Directory.CreateDirectory(AppDataDir);
                File.WriteAllText(StatePath, JsonHelper.Serialize(state));
            }
            catch { }
        }
    }
}

