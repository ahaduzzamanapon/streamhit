using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace NxlyDesktop
{
    public static class ImageLoader
    {
        private static readonly HttpClient _http;
        private static readonly SemaphoreSlim _sem = new SemaphoreSlim(8, 8);
        private static readonly Dictionary<string, BitmapImage> _cache = new Dictionary<string, BitmapImage>();
        private static readonly object _cacheLock = new object();

        static ImageLoader()
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
            var handler = new HttpClientHandler
            {
                AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate,
                AllowAutoRedirect = true
            };
            _http = new HttpClient(handler);
            _http.Timeout = TimeSpan.FromSeconds(14);
            _http.DefaultRequestHeaders.TryAddWithoutValidation("User-Agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36");
            _http.DefaultRequestHeaders.TryAddWithoutValidation("Accept", "image/jpeg,image/png,image/*;q=0.8");
        }

        public static void Load(Image target, string url, int decodeWidth = 220, FrameworkElement hideOnSuccess = null)
        {
            if (target == null) return;
            target.Source = null;
            target.Tag = url ?? "";
            if (hideOnSuccess != null) hideOnSuccess.Visibility = Visibility.Visible;
            if (string.IsNullOrEmpty(url)) return;

            string normUrl = NormalizeUrl(url);
            BitmapImage cached = null;
            lock (_cacheLock)
            {
                _cache.TryGetValue(normUrl, out cached);
            }
            if (cached != null)
            {
                target.Source = cached;
                if (hideOnSuccess != null) hideOnSuccess.Visibility = Visibility.Collapsed;
                return;
            }

            string capturedTag = url;
            Task.Run(async () =>
            {
                BitmapImage bmp = await FetchAndDecodeAsync(normUrl, decodeWidth);
                if (bmp == null && !normUrl.Contains("nxly.online/fetch"))
                {
                    // Retry once via backend fetch proxy if CDN blocked direct Win client
                    string proxy = ApiClient.BaseUrl + "/fetch?source_url=" + Uri.EscapeDataString(normUrl);
                    bmp = await FetchAndDecodeAsync(proxy, decodeWidth);
                }

                if (bmp == null) return;

                lock (_cacheLock)
                {
                    if (_cache.Count > 450) _cache.Clear();
                    _cache[normUrl] = bmp;
                }

                try
                {
                    target.Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(delegate
                    {
                        if (Convert.ToString(target.Tag) != capturedTag) return;
                        target.Source = bmp;
                        if (hideOnSuccess != null) hideOnSuccess.Visibility = Visibility.Collapsed;
                    }));
                }
                catch { }
            });
        }

        private static string NormalizeUrl(string url)
        {
            string u = url.Trim();
            if (u.StartsWith("//")) u = "https:" + u;
            // Convert Toffee/Cloudinary auto-webp transformation URLs to PNG so WPF WIC always decodes cleanly
            if (u.Contains("f_webp,")) u = u.Replace("f_webp,", "f_png,");
            else if (u.Contains("f_webp")) u = u.Replace("f_webp", "f_png");
            return u;
        }

        private static async Task<BitmapImage> FetchAndDecodeAsync(string url, int decodeWidth)
        {
            if (string.IsNullOrEmpty(url) || url.EndsWith(".svg", StringComparison.OrdinalIgnoreCase)) return null;
            bool entered = false;
            try
            {
                await _sem.WaitAsync();
                entered = true;
                byte[] bytes = await _http.GetByteArrayAsync(url);
                if (bytes == null || bytes.Length < 32) return null;

                using (var ms = new MemoryStream(bytes))
                {
                    var bmp = new BitmapImage();
                    bmp.BeginInit();
                    bmp.StreamSource = ms;
                    if (decodeWidth > 0) bmp.DecodePixelWidth = decodeWidth;
                    bmp.CacheOption = BitmapCacheOption.OnLoad;
                    bmp.CreateOptions = BitmapCreateOptions.IgnoreColorProfile;
                    bmp.EndInit();
                    bmp.Freeze();
                    return bmp;
                }
            }
            catch
            {
                return null;
            }
            finally
            {
                if (entered) _sem.Release();
            }
        }

        public static void ApplyRoundedClip(FrameworkElement element, double radius)
        {
            if (element == null) return;
            element.SizeChanged += delegate
            {
                if (element.ActualWidth > 0 && element.ActualHeight > 0)
                {
                    var clip = new RectangleGeometry(new Rect(0, 0, element.ActualWidth, element.ActualHeight), radius, radius);
                    clip.Freeze();
                    element.Clip = clip;
                }
            };
        }
    }
}

