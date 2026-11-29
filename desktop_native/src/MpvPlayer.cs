using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace NxlyDesktop
{
    public class MpvPlayer : IDisposable
    {
        private const string DllName = "libmpv-2.dll";
        private const int MpvFormatString = 1;
        private const int MpvFormatFlag = 3;
        private const int MpvFormatInt64 = 4;
        private const int MpvFormatDouble = 5;

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern IntPtr mpv_create();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_initialize(IntPtr ctx);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern void mpv_terminate_destroy(IntPtr ctx);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_set_option_string(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name,
            [MarshalAs(UnmanagedType.LPStr)] string data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_set_property_string(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name,
            [MarshalAs(UnmanagedType.LPStr)] string data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern IntPtr mpv_get_property_string(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern void mpv_free(IntPtr data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_get_property(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name,
            int format,
            out double data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_get_property(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name,
            int format,
            out int data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_get_property(IntPtr ctx,
            [MarshalAs(UnmanagedType.LPStr)] string name,
            int format,
            out long data);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        private static extern int mpv_command(IntPtr ctx, IntPtr[] args);

        private IntPtr _mpv = IntPtr.Zero;
        private bool _paused = false;

        public MpvPlayer(IntPtr hwnd)
        {
            _mpv = mpv_create();
            if (_mpv == IntPtr.Zero) throw new Exception("Failed to initialize libmpv.");

            mpv_set_option_string(_mpv, "wid", hwnd.ToInt64().ToString());
            mpv_set_option_string(_mpv, "hwdec", "auto-safe");
            mpv_set_option_string(_mpv, "vo", "gpu");
            mpv_set_option_string(_mpv, "keep-open", "yes");
            mpv_set_option_string(_mpv, "osc", "no");
            mpv_set_option_string(_mpv, "input-default-bindings", "no");
            mpv_set_option_string(_mpv, "input-vo-keyboard", "no");
            mpv_set_option_string(_mpv, "cache", "yes");
            mpv_set_option_string(_mpv, "demuxer-max-bytes", "64MiB");
            mpv_set_option_string(_mpv, "network-timeout", "20");

            int res = mpv_initialize(_mpv);
            if (res < 0) throw new Exception("mpv_initialize failed: " + res);
        }

        private void DoCommand(params string[] args)
        {
            if (_mpv == IntPtr.Zero) return;
            IntPtr[] ptrs = new IntPtr[args.Length + 1];
            try
            {
                for (int i = 0; i < args.Length; i++)
                {
                    byte[] bytes = System.Text.Encoding.UTF8.GetBytes(args[i] + "\0");
                    ptrs[i] = Marshal.AllocHGlobal(bytes.Length);
                    Marshal.Copy(bytes, 0, ptrs[i], bytes.Length);
                }
                ptrs[args.Length] = IntPtr.Zero;
                mpv_command(_mpv, ptrs);
            }
            finally
            {
                for (int i = 0; i < args.Length; i++)
                {
                    if (ptrs[i] != IntPtr.Zero) Marshal.FreeHGlobal(ptrs[i]);
                }
            }
        }

        public void LoadMedia(string url, string licenseKey = "", Dictionary<string, string> customHeaders = null)
        {
            if (_mpv == IntPtr.Zero || string.IsNullOrEmpty(url)) return;

            string ua = "okhttp/4.12.0";
            string referer = "";
            var extraHdrs = new List<string>();

            string low = url.ToLower();
            if (low.Contains("tapmad"))
            {
                ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36";
                referer = "https://www.tapmad.com/";
            }
            else if (low.Contains("bcdnxw"))
            {
                referer = "https://123movienow.cc/";
                extraHdrs.Add("Origin: https://123movienow.cc");
            }

            if (customHeaders != null)
            {
                foreach (var kv in customHeaders)
                {
                    string k = (kv.Key ?? "").Trim();
                    string v = (kv.Value ?? "").Trim();
                    if (k.Equals("User-Agent", StringComparison.OrdinalIgnoreCase)) ua = v;
                    else if (k.Equals("Referer", StringComparison.OrdinalIgnoreCase)) referer = v;
                    else if (!string.IsNullOrEmpty(k) && !string.IsNullOrEmpty(v)) extraHdrs.Add(k + ": " + v);
                }
            }

            mpv_set_property_string(_mpv, "user-agent", ua);
            mpv_set_property_string(_mpv, "referrer", referer);
            mpv_set_property_string(_mpv, "http-header-fields", extraHdrs.Count > 0 ? string.Join(",", extraHdrs.ToArray()) : "");

            // ClearKey DRM (kid:key)
            if (!string.IsNullOrEmpty(licenseKey) && licenseKey.Contains(":"))
            {
                string[] parts = licenseKey.Split(':');
                if (parts.Length >= 2)
                {
                    string keyHex = parts[1].Trim().Replace("-", "");
                    mpv_set_property_string(_mpv, "demuxer-lavf-o", "cenc_decryption_key=" + keyHex);
                }
            }
            else
            {
                mpv_set_property_string(_mpv, "demuxer-lavf-o", "");
            }

            DoCommand("loadfile", url, "replace");
            SetPaused(false);
        }

        public void SetPaused(bool paused)
        {
            _paused = paused;
            if (_mpv != IntPtr.Zero) mpv_set_property_string(_mpv, "pause", paused ? "yes" : "no");
        }

        public bool IsPaused()
        {
            if (_mpv == IntPtr.Zero) return false;
            int val;
            if (mpv_get_property(_mpv, "pause", MpvFormatFlag, out val) >= 0)
            {
                _paused = (val != 0);
                return _paused;
            }
            return _paused;
        }

        public bool TogglePause()
        {
            bool next = !IsPaused();
            SetPaused(next);
            return next;
        }

        public void SeekAbsolute(double seconds)
        {
            if (_mpv == IntPtr.Zero) return;
            if (seconds < 0) seconds = 0;
            DoCommand("seek", seconds.ToString(System.Globalization.CultureInfo.InvariantCulture), "absolute");
        }

        public void SeekRelative(double deltaSeconds)
        {
            DoCommand("seek", deltaSeconds.ToString(System.Globalization.CultureInfo.InvariantCulture), "relative");
        }

        public void SetVolume(int percent)
        {
            if (_mpv != IntPtr.Zero) mpv_set_property_string(_mpv, "volume", Math.Max(0, Math.Min(130, percent)).ToString());
        }

        public void AddSubtitle(string url)
        {
            if (_mpv != IntPtr.Zero && !string.IsNullOrEmpty(url))
            {
                DoCommand("sub-add", url, "select");
            }
        }

        public class TrackItem
        {
            public int Id { get; set; }
            public string Type { get; set; }
            public string Label { get; set; }
            public bool Selected { get; set; }
        }

        public List<TrackItem> GetTracks(string trackType)
        {
            var list = new List<TrackItem>();
            if (_mpv == IntPtr.Zero) return list;
            IntPtr ptr = IntPtr.Zero;
            try
            {
                ptr = mpv_get_property_string(_mpv, "track-list");
                if (ptr == IntPtr.Zero) return list;
                string json = Marshal.PtrToStringAnsi(ptr);
                if (string.IsNullOrEmpty(json)) return list;
                var ser = new System.Web.Script.Serialization.JavaScriptSerializer();
                var arr = ser.DeserializeObject(json) as System.Collections.IEnumerable;
                if (arr == null) return list;
                foreach (object obj in arr)
                {
                    var d = obj as Dictionary<string, object>;
                    if (d == null) continue;
                    string t = JsonHelper.Str(d, "type");
                    if (!string.Equals(t, trackType, StringComparison.OrdinalIgnoreCase)) continue;
                    int id = JsonHelper.IntVal(d, "id", 0);
                    string lang = JsonHelper.Str(d, "lang");
                    string title = JsonHelper.Str(d, "title");
                    bool sel = JsonHelper.BoolVal(d, "selected", false);
                    string lbl = !string.IsNullOrEmpty(title) ? title : (!string.IsNullOrEmpty(lang) ? lang.ToUpper() : ("Track " + id));
                    if (!string.IsNullOrEmpty(title) && !string.IsNullOrEmpty(lang) && !title.ToLower().Contains(lang.ToLower()))
                        lbl = title + " (" + lang.ToUpper() + ")";
                    list.Add(new TrackItem { Id = id, Type = t, Label = lbl, Selected = sel });
                }
            }
            catch { }
            finally
            {
                if (ptr != IntPtr.Zero) mpv_free(ptr);
            }
            return list;
        }

        public void SetAudioTrack(int id)
        {
            if (_mpv != IntPtr.Zero && id > 0) mpv_set_property_string(_mpv, "aid", id.ToString());
        }

        public void SetSubtitleTrack(int id)
        {
            if (_mpv != IntPtr.Zero && id > 0) mpv_set_property_string(_mpv, "sid", id.ToString());
        }

        public void ClearSubtitles()
        {
            if (_mpv != IntPtr.Zero) mpv_set_property_string(_mpv, "sid", "no");
        }

        public double GetTimePos()
        {
            if (_mpv == IntPtr.Zero) return 0;
            double v;
            return mpv_get_property(_mpv, "time-pos", MpvFormatDouble, out v) >= 0 ? v : 0;
        }

        public double GetDuration()
        {
            if (_mpv == IntPtr.Zero) return 0;
            double v;
            return mpv_get_property(_mpv, "duration", MpvFormatDouble, out v) >= 0 ? v : 0;
        }

        public bool IsIdle()
        {
            if (_mpv == IntPtr.Zero) return true;
            int v;
            return mpv_get_property(_mpv, "core-idle", MpvFormatFlag, out v) >= 0 ? (v != 0) : false;
        }

        public double GetBufferedAheadSeconds()
        {
            if (_mpv == IntPtr.Zero) return 0;
            double v;
            return mpv_get_property(_mpv, "demuxer-cache-duration", MpvFormatDouble, out v) >= 0 ? Math.Max(0, v) : 0;
        }

        public bool IsBuffering()
        {
            if (_mpv == IntPtr.Zero) return false;
            int v;
            return mpv_get_property(_mpv, "paused-for-cache", MpvFormatFlag, out v) >= 0 ? (v != 0) : false;
        }

        public int GetBufferingPercent()
        {
            if (_mpv == IntPtr.Zero) return 0;
            long v;
            return mpv_get_property(_mpv, "cache-buffering-state", MpvFormatInt64, out v) >= 0 ? (int)Math.Max(0, Math.Min(100, v)) : 0;
        }

        public void Stop()
        {
            DoCommand("stop");
        }

        public void Dispose()
        {
            if (_mpv != IntPtr.Zero)
            {
                mpv_terminate_destroy(_mpv);
                _mpv = IntPtr.Zero;
            }
        }
    }
}

