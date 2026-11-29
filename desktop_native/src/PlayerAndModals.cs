using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Forms.Integration;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

namespace NxlyDesktop
{
    public partial class MainWindow
    {
        private Grid _detailsOverlay;
        private StackPanel _detailsContent;
        private MediaDetail _activeDetail;
        private int _detailSeason = 1;

        private Grid _pickerOverlay;
        private TextBlock _pickerTitleTxt;
        private StackPanel _pickerListStack;

        private Grid _sponsorOverlay;
        private TextBlock _sponsorTitleTxt;
        private TextBlock _sponsorMsgTxt;
        private TextBlock _sponsorTimerTxt;
        private Button _sponsorContinueBtn;
        private string _sponsorActiveUrl = "";
        private Action _sponsorOnDone;
        private DispatcherTimer _sponsorTimer;
        private int _sponsorLeftSec = 10;

        private Grid _noticeOverlay;
        private TextBlock _noticeTitleTxt;
        private TextBlock _noticeMsgTxt;
        private Button _noticeActBtn;
        private string _noticeActUrl = "";
        private bool _noticeShownOnce = false;

        // Native libmpv Player
        private Grid _playerOverlay;
        private WindowsFormsHost _videoHost;
        private System.Windows.Forms.Panel _videoSurface;
        private MpvPlayer _mpv;
        private TextBlock _playerTitleTxt;
        private TextBlock _playerTagTxt;
        private TextBlock _playerTimeTxt;
        private Slider _seekSlider;
        private Slider _volSlider;
        private Button _btnPlayPause;
        private Button _btnNextEp;
        private ComboBox _cbQuality;
        private ComboBox _cbSubtitle;
        private DispatcherTimer _playerPollTimer;
        private DispatcherTimer _intervalAdTimer;

        private bool _isSeekingDrag = false;
        private bool _isFullscreen = false;
        private WindowState _prevWinState;
        private WindowStyle _prevWinStyle;

        private string _playingTitle = "";
        private string _playingDetailPath = "";
        private string _playingSubjectId = "";
        private int _playingSeason = 1;
        private int _playingEpisode = 1;
        private bool _playingIsSeries = false;
        private bool _playingIsLive = false;
        private string _playingUrl = "";
        private string _playingProxyUrl = "";
        private string _playingLicenseKey = "";
        private Dictionary<string, string> _playingHeaders;
        private bool _triedProxy = false;
        private List<StreamResourceItem> _playingResources = new List<StreamResourceItem>();
        private List<CaptionTrackItem> _playingCaptions = new List<CaptionTrackItem>();

        private void InitModalsAndPlayer()
        {
            _detailsOverlay = BuildDetailsOverlay();
            _pickerOverlay = BuildPickerOverlay();
            _sponsorOverlay = BuildSponsorOverlay();
            _noticeOverlay = BuildNoticeOverlay();
            _playerOverlay = BuildPlayerOverlay();

            _detailsOverlay.Visibility = Visibility.Collapsed;
            _pickerOverlay.Visibility = Visibility.Collapsed;
            _sponsorOverlay.Visibility = Visibility.Collapsed;
            _noticeOverlay.Visibility = Visibility.Collapsed;
            _playerOverlay.Visibility = Visibility.Collapsed;

            _rootGrid.Children.Add(_detailsOverlay);
            _rootGrid.Children.Add(_pickerOverlay);
            _rootGrid.Children.Add(_sponsorOverlay);
            _rootGrid.Children.Add(_noticeOverlay);
            _rootGrid.Children.Add(_playerOverlay);
        }

        // ── DETAILS MODAL ────────────────────────────────────────────────────
        private Grid BuildDetailsOverlay()
        {
            var bg = new Grid { Background = BrushHex("#E602040A") };
            var card = new Border
            {
                MaxWidth = 880, MaxHeight = 640, CornerRadius = new CornerRadius(16),
                Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#24FFFFFF"), BorderThickness = new Thickness(1.5),
                Padding = new Thickness(24), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center
            };
            var dp = new DockPanel();
            var closeBtn = MakeDarkButton("✕ Close", delegate { _detailsOverlay.Visibility = Visibility.Collapsed; });
            DockPanel.SetDock(closeBtn, Dock.Top);
            closeBtn.HorizontalAlignment = HorizontalAlignment.Right;
            closeBtn.Margin = new Thickness(0, 0, 0, 10);
            dp.Children.Add(closeBtn);

            _detailsContent = new StackPanel();
            var sc = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _detailsContent };
            dp.Children.Add(sc);
            card.Child = dp;
            bg.Children.Add(card);
            return bg;
        }

        private async void OpenDetailsModal(string detailPath, string subjectId)
        {
            _detailsOverlay.Visibility = Visibility.Visible;
            _detailsContent.Children.Clear();
            _detailsContent.Children.Add(new TextBlock { Text = "Loading details...", Foreground = BrushHex("#94A3B8"), Margin = new Thickness(40) });
            try
            {
                _activeDetail = await _api.GetDetailAsync(detailPath, subjectId);
                if (_activeDetail == null)
                {
                    _detailsContent.Children.Clear();
                    _detailsContent.Children.Add(new TextBlock { Text = "Details unavailable.", Foreground = BrushHex("#EF4444") });
                    return;
                }
                _detailSeason = _activeDetail.Seasons.Count > 0 ? _activeDetail.Seasons[0].SeasonNumber : 1;
                RenderDetailsModal();
            }
            catch (Exception ex)
            {
                _detailsContent.Children.Clear();
                _detailsContent.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444") });
            }
        }

        private void RenderDetailsModal()
        {
            _detailsContent.Children.Clear();
            var d = _activeDetail;
            bool isSeries = (d.SubjectType == 2 || d.Seasons.Count > 0);

            var topGrid = new Grid();
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(200) });
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(22) });
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            var posterBorder = new Border { Height = 285, CornerRadius = new CornerRadius(12), ClipToBounds = true, Background = BrushHex("#0B101D") };
            var img = new Image { Stretch = Stretch.UniformToFill };
            LoadImageAsync(img, d.CoverUrl);
            posterBorder.Child = img;
            Grid.SetColumn(posterBorder, 0);
            topGrid.Children.Add(posterBorder);

            var info = new StackPanel();
            info.Children.Add(new TextBlock { Text = d.Title, FontSize = 24, FontWeight = FontWeights.Black, TextWrapping = TextWrapping.Wrap });
            info.Children.Add(new TextBlock { Text = string.Format("★ {0}   •   {1}   •   {2}", d.Rating, d.Year, d.Country), FontSize = 13, FontWeight = FontWeights.Bold, Foreground = BrushHex("#FFD700"), Margin = new Thickness(0, 6, 0, 12) });
            info.Children.Add(new TextBlock { Text = d.Description, FontSize = 13, Foreground = BrushHex("#CBD5E1"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 14) });

            if (d.Dubs.Count > 1)
            {
                info.Children.Add(new TextBlock { Text = "AUDIO / DUBBING:", FontSize = 11, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"), Margin = new Thickness(0, 0, 0, 6) });
                var dubWrap = new WrapPanel { Margin = new Thickness(0, 0, 0, 14) };
                foreach (var dub in d.Dubs)
                {
                    var dubCopy = dub;
                    var db = MakeTabPill(dubCopy.Name, dubCopy.SubjectId == d.SubjectId);
                    db.Click += delegate { OpenDetailsModal(string.IsNullOrEmpty(dubCopy.DetailPath) ? d.DetailPath : dubCopy.DetailPath, dubCopy.SubjectId); };
                    dubWrap.Children.Add(db);
                }
                info.Children.Add(dubWrap);
            }

            var btns = new StackPanel { Orientation = Orientation.Horizontal };
            var playNowBtn = MakeGreenButton(isSeries ? string.Format("▶ Play S{0} E1", _detailSeason) : "▶ Watch Now in HD", delegate { PreparePlayEpisode(_detailSeason, 1); });
            playNowBtn.Margin = new Thickness(0, 0, 10, 0);
            btns.Children.Add(playNowBtn);
            btns.Children.Add(MakeDarkButton("📥 Download MP4", delegate { PrepareDownloadEpisode(_detailSeason, 1); }));
            info.Children.Add(btns);

            Grid.SetColumn(info, 2);
            topGrid.Children.Add(info);
            _detailsContent.Children.Add(topGrid);

            if (isSeries && d.Seasons.Count > 0)
            {
                _detailsContent.Children.Add(new TextBlock { Text = "Seasons & Episodes", FontSize = 16, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 18, 0, 8) });
                var seWrap = new WrapPanel { Margin = new Thickness(0, 0, 0, 10) };
                SeasonData activeSe = d.Seasons[0];
                foreach (var s in d.Seasons)
                {
                    var sCopy = s;
                    if (s.SeasonNumber == _detailSeason) activeSe = s;
                    var sb = MakeTabPill("Season " + sCopy.SeasonNumber, sCopy.SeasonNumber == _detailSeason);
                    sb.Click += delegate { _detailSeason = sCopy.SeasonNumber; RenderDetailsModal(); };
                    seWrap.Children.Add(sb);
                }
                _detailsContent.Children.Add(seWrap);

                var epWrap = new WrapPanel();
                foreach (int ep in activeSe.Episodes)
                {
                    int epNum = ep;
                    var epBox = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 8, 8) };
                    var bPlay = MakeDarkButton("▶ Ep " + epNum, delegate { PreparePlayEpisode(_detailSeason, epNum); });
                    var bDl = MakeDarkButton("📥", delegate { PrepareDownloadEpisode(_detailSeason, epNum); });
                    bDl.Margin = new Thickness(2, 0, 0, 0);
                    epBox.Children.Add(bPlay);
                    epBox.Children.Add(bDl);
                    epWrap.Children.Add(epBox);
                }
                _detailsContent.Children.Add(epWrap);
            }
        }

        private async void PreparePlayEpisode(int se, int ep)
        {
            if (_activeDetail == null) return;
            var d = _activeDetail;
            try
            {
                var resources = await _api.GetResourcesAsync(d.SubjectId, d.DetailPath, se, ep);
                if (resources.Count == 0) { MessageBox.Show("No playable video stream found yet.", "NXLY Stream"); return; }

                bool isSeries = (d.SubjectType == 2 || d.Seasons.Count > 0);
                string title = isSeries ? string.Format("{0} — S{1}E{2}", d.Title, se, ep) : d.Title;
                StreamResourceItem pref = resources[0];
                foreach (var r in resources) { if (r.Resolution == 720) { pref = r; break; } }

                CheckSponsorGate("player_start", title, delegate
                {
                    _detailsOverlay.Visibility = Visibility.Collapsed;
                    SaveWatchHistory(d, se, ep, isSeries);
                    LaunchNativePlayer(title, pref.Url, pref.ProxyUrl, "", null, resources, d.SubjectId, d.DetailPath, se, ep, isSeries, false);
                });
            }
            catch (Exception ex) { MessageBox.Show("Stream error: " + ex.Message, "NXLY Stream"); }
        }

        private async void PrepareDownloadEpisode(int se, int ep)
        {
            if (_activeDetail == null) return;
            var d = _activeDetail;
            try
            {
                var resources = await _api.GetResourcesAsync(d.SubjectId, d.DetailPath, se, ep);
                if (resources.Count == 0) { MessageBox.Show("Download link unavailable.", "NXLY Stream"); return; }
                bool isSeries = (d.SubjectType == 2 || d.Seasons.Count > 0);
                string title = isSeries ? string.Format("{0} S{1}E{2}", d.Title, se, ep) : d.Title;

                var opts = new List<PickerOpt>();
                foreach (var r in resources)
                {
                    var rCopy = r;
                    double mb = rCopy.Size / (1024.0 * 1024.0);
                    string sz = rCopy.Size > 0 ? string.Format("{0:0.0} MB", mb) : "Download";
                    opts.Add(new PickerOpt
                    {
                        Left = rCopy.QualityLabel + " MP4",
                        Right = sz,
                        Action = delegate
                        {
                            CheckSponsorGate("download_single", title, delegate
                            {
                                StartDownloadTask(title, rCopy.QualityLabel, d.CoverUrl, string.IsNullOrEmpty(rCopy.Url) ? rCopy.ProxyUrl : rCopy.Url, rCopy.Size);
                                RefreshDownloadsUi();
                                OpenScreen(_downloadsScreen);
                            });
                        }
                    });
                }
                ShowPicker("Download: " + title, opts);
            }
            catch (Exception ex) { MessageBox.Show("Error: " + ex.Message, "NXLY Stream"); }
        }

        private void SaveWatchHistory(MediaDetail d, int se, int ep, bool isSeries)
        {
            _state.WatchHistory.RemoveAll(x => x.DetailPath == d.DetailPath);
            _state.WatchHistory.Insert(0, new WatchHistoryEntry
            {
                SubjectId = d.SubjectId, DetailPath = d.DetailPath, Title = d.Title,
                CoverUrl = d.CoverUrl, SeasonNum = se, EpisodeNum = ep, IsSeries = isSeries
            });
            if (_state.WatchHistory.Count > 25) _state.WatchHistory.RemoveRange(25, _state.WatchHistory.Count - 25);
            StateStore.Save(_state);
        }

        // ── DOWNLOAD WORKER ──────────────────────────────────────────────────
        private void StartDownloadTask(string title, string quality, string coverUrl, string url, long expectedSize)
        {
            string safe = title;
            foreach (char c in Path.GetInvalidFileNameChars()) safe = safe.Replace(c, ' ');
            string filePath = Path.Combine(StateStore.DownloadsDir, string.Format("{0} [{1}].mp4", safe.Trim(), quality));

            var dl = new DownloadEntry
            {
                Id = "dl_" + DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
                Title = title, Quality = quality, CoverUrl = coverUrl, Url = url, FilePath = filePath,
                TotalBytes = expectedSize, Progress = 0, Status = "downloading"
            };
            _state.Downloads.Insert(0, dl);
            StateStore.Save(_state);

            Task.Run(async delegate
            {
                try
                {
                    using (var handler = new HttpClientHandler { AllowAutoRedirect = true })
                    using (var client = new HttpClient(handler))
                    {
                        client.Timeout = TimeSpan.FromHours(2);
                        client.DefaultRequestHeaders.TryAddWithoutValidation("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0");
                        if (url.ToLower().Contains("bcdnxw")) client.DefaultRequestHeaders.TryAddWithoutValidation("Referer", "https://123movienow.cc/");

                        using (var resp = await client.GetAsync(url, HttpCompletionOption.ResponseHeadersRead))
                        {
                            resp.EnsureSuccessStatusCode();
                            long total = resp.Content.Headers.ContentLength ?? expectedSize;
                            if (total > 0) dl.TotalBytes = total;

                            using (var netStream = await resp.Content.ReadAsStreamAsync())
                            using (var fs = new FileStream(filePath, FileMode.Create, FileAccess.Write, FileShare.None, 65536))
                            {
                                byte[] buf = new byte[65536];
                                long done = 0;
                                DateTime lastUi = DateTime.UtcNow;
                                int read;
                                while ((read = await netStream.ReadAsync(buf, 0, buf.Length)) > 0)
                                {
                                    await fs.WriteAsync(buf, 0, read);
                                    done += read;
                                    dl.DownloadedBytes = done;
                                    if (dl.TotalBytes > 0) dl.Progress = (int)Math.Min(100, (done * 100L) / dl.TotalBytes);
                                    if ((DateTime.UtcNow - lastUi).TotalMilliseconds >= 450)
                                    {
                                        lastUi = DateTime.UtcNow;
                                        RefreshDownloadsUi();
                                    }
                                }
                            }
                        }
                    }
                    dl.Status = "completed";
                    dl.Progress = 100;
                    StateStore.Save(_state);
                    RefreshDownloadsUi();
                }
                catch (Exception ex)
                {
                    dl.Status = "failed";
                    dl.Error = ex.Message;
                    StateStore.Save(_state);
                    RefreshDownloadsUi();
                }
            });
        }

        // ── SERVER PICKER MODAL ──────────────────────────────────────────────
        private class PickerOpt { public string Left; public string Right; public Action Action; }

        private Grid BuildPickerOverlay()
        {
            var bg = new Grid { Background = BrushHex("#E002040A") };
            var card = new Border { Width = 420, CornerRadius = new CornerRadius(14), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#24FFFFFF"), BorderThickness = new Thickness(1.5), Padding = new Thickness(20), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var st = new StackPanel();
            var head = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
            var xBtn = MakeDarkButton("✕", delegate { _pickerOverlay.Visibility = Visibility.Collapsed; });
            DockPanel.SetDock(xBtn, Dock.Right);
            head.Children.Add(xBtn);
            _pickerTitleTxt = new TextBlock { Text = "Select", FontSize = 15, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis };
            head.Children.Add(_pickerTitleTxt);
            st.Children.Add(head);
            _pickerListStack = new StackPanel();
            st.Children.Add(_pickerListStack);
            card.Child = st;
            bg.Children.Add(card);
            return bg;
        }

        private void ShowPicker(string title, List<PickerOpt> options)
        {
            _pickerTitleTxt.Text = title;
            _pickerListStack.Children.Clear();
            foreach (var o in options)
            {
                var optCopy = o;
                var b = new Button
                {
                    Background = BrushHex("#162035"), Foreground = Brushes.White, BorderBrush = BrushHex("#1CFFFFFF"), BorderThickness = new Thickness(1),
                    Padding = new Thickness(14, 10, 14, 10), Margin = new Thickness(0, 0, 0, 8), HorizontalContentAlignment = HorizontalAlignment.Stretch, Cursor = Cursors.Hand
                };
                var dp = new DockPanel();
                var rTxt = new TextBlock { Text = optCopy.Right, Foreground = BrushHex("#10B981"), FontWeight = FontWeights.Bold };
                DockPanel.SetDock(rTxt, Dock.Right);
                dp.Children.Add(rTxt);
                dp.Children.Add(new TextBlock { Text = optCopy.Left, FontWeight = FontWeights.Bold });
                b.Content = dp;
                b.Click += delegate { _pickerOverlay.Visibility = Visibility.Collapsed; optCopy.Action(); };
                _pickerListStack.Children.Add(b);
            }
            _pickerOverlay.Visibility = Visibility.Visible;
        }

        private void OnPickLiveServers(string title, List<StreamServerItem> servers)
        {
            if (servers == null || servers.Count == 0) return;
            if (servers.Count == 1)
            {
                var s = servers[0];
                CheckSponsorGate("livetv", title, delegate { PlayUrlDirectly(title, s.Url, s.LicenseKey, s.Headers, true); });
                return;
            }
            var opts = new List<PickerOpt>();
            foreach (var srv in servers)
            {
                var sCopy = srv;
                opts.Add(new PickerOpt
                {
                    Left = sCopy.Label, Right = "▶ Watch",
                    Action = delegate { CheckSponsorGate("livetv", title, delegate { PlayUrlDirectly(title, sCopy.Url, sCopy.LicenseKey, sCopy.Headers, true); }); }
                });
            }
            ShowPicker(title + " — Select Server", opts);
        }

        // ── NATIVE SPONSOR DIALOG & NOTICE POPUP ─────────────────────────────
        private Grid BuildSponsorOverlay()
        {
            var bg = new Grid { Background = BrushHex("#E602040A") };
            var card = new Border { Width = 480, CornerRadius = new CornerRadius(16), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#66FFD700"), BorderThickness = new Thickness(1.5), Padding = new Thickness(24), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var st = new StackPanel();
            _sponsorTitleTxt = new TextBlock { Text = "👑 VIP Sponsor Center", FontSize = 18, FontWeight = FontWeights.Bold, Foreground = BrushHex("#FFD700") };
            st.Children.Add(_sponsorTitleTxt);
            _sponsorMsgTxt = new TextBlock { Text = "Wait a few seconds or click Open Sponsor to unlock HD playback.", FontSize = 13.5, Foreground = BrushHex("#CBD5E1"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 10, 0, 14) };
            st.Children.Add(_sponsorMsgTxt);
            _sponsorTimerTxt = new TextBlock { Text = "Wait 10s...", FontSize = 14, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981"), Margin = new Thickness(0, 0, 0, 16) };
            st.Children.Add(_sponsorTimerTxt);

            var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
            var cancelBtn = MakeDarkButton("Cancel", delegate
            {
                if (_sponsorTimer != null) _sponsorTimer.Stop();
                _sponsorOverlay.Visibility = Visibility.Collapsed;
                _sponsorOnDone = null;
                _api.RecordAdEventFireAndForget("cancel", "sponsor_cancelled");
            });
            cancelBtn.Margin = new Thickness(0, 0, 8, 0);
            row.Children.Add(cancelBtn);

            var openBrowserBtn = MakeDarkButton("🌐 Open Sponsor Link", delegate
            {
                try { Process.Start(_sponsorActiveUrl); } catch { }
                _api.RecordAdEventFireAndForget("click", "sponsor_browser_open");
                if (_sponsorTimer != null) _sponsorTimer.Stop();
                _sponsorTimerTxt.Text = "✅ Unlocked!";
                _sponsorContinueBtn.IsEnabled = true;
            });
            openBrowserBtn.Margin = new Thickness(0, 0, 8, 0);
            row.Children.Add(openBrowserBtn);

            _sponsorContinueBtn = MakeGreenButton("Continue ▶", delegate
            {
                if (_sponsorTimer != null) _sponsorTimer.Stop();
                _sponsorOverlay.Visibility = Visibility.Collapsed;
                _lastAdUnlockUtc = DateTime.UtcNow;
                _api.RecordAdEventFireAndForget("click", "ad_timeout_unlocked");
                var cb = _sponsorOnDone;
                _sponsorOnDone = null;
                if (cb != null) cb();
            });
            _sponsorContinueBtn.IsEnabled = false;
            row.Children.Add(_sponsorContinueBtn);

            st.Children.Add(row);
            card.Child = st;
            bg.Children.Add(card);
            return bg;
        }

        private void CheckSponsorGate(string placement, string title, Action onProceed)
        {
            if (_vipStatus != null && _vipStatus.IsPremium) { onProceed(); return; }
            if (_adConfig == null || !_adConfig.Enabled) { onProceed(); return; }
            AdPlacementCfg pl;
            if (_adConfig.Placements.TryGetValue(placement, out pl) && !pl.Enabled) { onProceed(); return; }
            if (placement == "player_start" && _lastAdUnlockUtc != DateTime.MinValue)
            {
                if ((DateTime.UtcNow - _lastAdUnlockUtc).TotalMinutes < _adConfig.PlaybackIntervalMinutes) { onProceed(); return; }
            }

            string url = (pl != null && !string.IsNullOrEmpty(pl.Url) && pl.Url.StartsWith("http")) ? pl.Url : _adConfig.SponsorUrl;
            _sponsorActiveUrl = url;
            _sponsorOnDone = onProceed;
            _sponsorTitleTxt.Text = _adConfig.DialogTitle;
            _sponsorMsgTxt.Text = _adConfig.DialogMessage;
            _sponsorLeftSec = Math.Max(3, _adConfig.DurationSeconds);
            _sponsorContinueBtn.IsEnabled = false;
            _sponsorTimerTxt.Text = string.Format("Wait {0}s...", _sponsorLeftSec);

            if (_sponsorTimer != null) _sponsorTimer.Stop();
            _sponsorTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
            _sponsorTimer.Tick += delegate
            {
                _sponsorLeftSec--;
                if (_sponsorLeftSec <= 0)
                {
                    _sponsorTimer.Stop();
                    _sponsorTimerTxt.Text = "✅ Ready to Continue!";
                    _sponsorContinueBtn.IsEnabled = true;
                }
                else _sponsorTimerTxt.Text = string.Format("Wait {0}s...", _sponsorLeftSec);
            };
            _sponsorTimer.Start();
            _sponsorOverlay.Visibility = Visibility.Visible;
            _api.RecordAdEventFireAndForget("impression", title);
        }

        private Grid BuildNoticeOverlay()
        {
            var bg = new Grid { Background = BrushHex("#D902040A") };
            var card = new Border { Width = 440, CornerRadius = new CornerRadius(14), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#6610B981"), BorderThickness = new Thickness(1.5), Padding = new Thickness(22), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var st = new StackPanel();
            _noticeTitleTxt = new TextBlock { Text = "📢 Notice", FontSize = 17, FontWeight = FontWeights.Bold };
            st.Children.Add(_noticeTitleTxt);
            _noticeMsgTxt = new TextBlock { Text = "", FontSize = 13.5, Foreground = BrushHex("#CBD5E1"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 10, 0, 16) };
            st.Children.Add(_noticeMsgTxt);
            var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
            var closeB = MakeDarkButton("Close", delegate { _noticeOverlay.Visibility = Visibility.Collapsed; });
            closeB.Margin = new Thickness(0, 0, 8, 0);
            row.Children.Add(closeB);
            _noticeActBtn = MakeGreenButton("Open", delegate { try { Process.Start(_noticeActUrl); } catch { } _noticeOverlay.Visibility = Visibility.Collapsed; });
            row.Children.Add(_noticeActBtn);
            st.Children.Add(row);
            card.Child = st;
            bg.Children.Add(card);
            return bg;
        }

        private void ShowNoticePopup(NoticePopupData pop)
        {
            _noticeTitleTxt.Text = string.IsNullOrEmpty(pop.Title) ? "📢 Notice" : pop.Title;
            _noticeMsgTxt.Text = pop.Message ?? "";
            _noticeActUrl = pop.ActionUrl ?? "";
            _noticeActBtn.Visibility = string.IsNullOrEmpty(_noticeActUrl) ? Visibility.Collapsed : Visibility.Visible;
            if (!string.IsNullOrEmpty(pop.ButtonText)) _noticeActBtn.Content = pop.ButtonText;
            _noticeOverlay.Visibility = Visibility.Visible;
        }

        // ── NATIVE LIBMPV PLAYER OVERLAY ─────────────────────────────────────
        private Grid BuildPlayerOverlay()
        {
            var g = new Grid { Background = Brushes.Black };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });

            // Top bar
            var top = new Border { Background = BrushHex("#060913"), Padding = new Thickness(16, 10, 16, 10) };
            var topDp = new DockPanel();
            var left = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(left, Dock.Left);
            var backB = MakeDarkButton("← Back (Esc)", delegate { ClosePlayer(); });
            backB.Margin = new Thickness(0, 0, 14, 0);
            left.Children.Add(backB);
            var tStack = new StackPanel();
            _playerTitleTxt = new TextBlock { Text = "Playing", FontSize = 15, FontWeight = FontWeights.Bold };
            _playerTagTxt = new TextBlock { Text = "HD STREAM", FontSize = 11, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981") };
            tStack.Children.Add(_playerTitleTxt);
            tStack.Children.Add(_playerTagTxt);
            left.Children.Add(tStack);
            topDp.Children.Add(left);

            var right = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(right, Dock.Right);
            _cbQuality = new ComboBox { Width = 100, Margin = new Thickness(0, 0, 8, 0), Visibility = Visibility.Collapsed };
            _cbQuality.SelectionChanged += OnQualityChanged;
            right.Children.Add(_cbQuality);
            _cbSubtitle = new ComboBox { Width = 130, Margin = new Thickness(0, 0, 8, 0), Visibility = Visibility.Collapsed };
            _cbSubtitle.SelectionChanged += OnSubtitleChanged;
            right.Children.Add(_cbSubtitle);
            _btnNextEp = MakeDarkButton("Next Ep ⏭", delegate { PlayNextEpisode(); });
            _btnNextEp.Margin = new Thickness(0, 0, 8, 0);
            _btnNextEp.Visibility = Visibility.Collapsed;
            right.Children.Add(_btnNextEp);
            right.Children.Add(MakeDarkButton("⛶ Fullscreen (F)", delegate { ToggleFullscreen(); }));
            topDp.Children.Add(right);
            top.Child = topDp;
            Grid.SetRow(top, 0);
            g.Children.Add(top);

            // Center Video HWND
            _videoSurface = new System.Windows.Forms.Panel { BackColor = System.Drawing.Color.Black, Dock = System.Windows.Forms.DockStyle.Fill };
            _videoHost = new WindowsFormsHost { Child = _videoSurface, Background = Brushes.Black };
            Grid.SetRow(_videoHost, 1);
            g.Children.Add(_videoHost);

            // Bottom Control Bar
            var bot = new Border { Background = BrushHex("#060913"), Padding = new Thickness(18, 10, 18, 12) };
            var botDp = new DockPanel();

            _btnPlayPause = MakeGreenButton("⏸ Pause", delegate { TogglePausePlayer(); });
            _btnPlayPause.Margin = new Thickness(0, 0, 12, 0);
            DockPanel.SetDock(_btnPlayPause, Dock.Left);
            botDp.Children.Add(_btnPlayPause);

            var volPanel = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(12, 0, 0, 0) };
            DockPanel.SetDock(volPanel, Dock.Right);
            volPanel.Children.Add(new TextBlock { Text = "🔊", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) });
            _volSlider = new Slider { Minimum = 0, Maximum = 100, Value = 100, Width = 90, VerticalAlignment = VerticalAlignment.Center };
            _volSlider.ValueChanged += delegate { if (_mpv != null) _mpv.SetVolume((int)_volSlider.Value); };
            volPanel.Children.Add(_volSlider);
            botDp.Children.Add(volPanel);

            _playerTimeTxt = new TextBlock { Text = "00:00 / 00:00", FontSize = 12, Foreground = BrushHex("#CBD5E1"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 6, 0) };
            DockPanel.SetDock(_playerTimeTxt, Dock.Right);
            botDp.Children.Add(_playerTimeTxt);

            _seekSlider = new Slider { Minimum = 0, Maximum = 100, Value = 0, VerticalAlignment = VerticalAlignment.Center };
            _seekSlider.PreviewMouseDown += delegate { _isSeekingDrag = true; };
            _seekSlider.PreviewMouseUp += delegate
            {
                _isSeekingDrag = false;
                if (_mpv != null) _mpv.SeekAbsolute(_seekSlider.Value);
            };
            botDp.Children.Add(_seekSlider);
            bot.Child = botDp;
            Grid.SetRow(bot, 2);
            g.Children.Add(bot);

            return g;
        }

        private void PlayUrlDirectly(string title, string url, string licenseKey, Dictionary<string, string> headers, bool isLive)
        {
            string proxy = url.StartsWith("http") ? (ApiClient.BaseUrl + "/fetch?source_url=" + Uri.EscapeDataString(url)) : "";
            LaunchNativePlayer(title, url, proxy, licenseKey, headers, new List<StreamResourceItem>(), "", "", 1, 1, false, isLive);
        }

        private async void LaunchNativePlayer(string title, string url, string proxyUrl, string licenseKey, Dictionary<string, string> headers,
            List<StreamResourceItem> resources, string subjectId, string detailPath, int se, int ep, bool isSeries, bool isLive)
        {
            _playingTitle = title;
            _playingUrl = url;
            _playingProxyUrl = proxyUrl;
            _playingLicenseKey = licenseKey ?? "";
            _playingHeaders = headers;
            _triedProxy = false;
            _playingResources = resources ?? new List<StreamResourceItem>();
            _playingSubjectId = subjectId ?? "";
            _playingDetailPath = detailPath ?? "";
            _playingSeason = se;
            _playingEpisode = ep;
            _playingIsSeries = isSeries;
            _playingIsLive = isLive;

            _playerTitleTxt.Text = title;
            _playerTagTxt.Text = isLive ? "🔴 LIVE STREAM (Hardware Accelerated)" : "HD STREAM (Hardware Accelerated)";
            _btnNextEp.Visibility = isSeries ? Visibility.Visible : Visibility.Collapsed;

            _cbQuality.SelectionChanged -= OnQualityChanged;
            _cbQuality.Items.Clear();
            if (_playingResources.Count > 1)
            {
                int selIdx = 0;
                for (int i = 0; i < _playingResources.Count; i++)
                {
                    _cbQuality.Items.Add(_playingResources[i].QualityLabel);
                    if (_playingResources[i].Url == url) selIdx = i;
                }
                _cbQuality.SelectedIndex = selIdx;
                _cbQuality.Visibility = Visibility.Visible;
            }
            else _cbQuality.Visibility = Visibility.Collapsed;
            _cbQuality.SelectionChanged += OnQualityChanged;

            _cbSubtitle.Visibility = Visibility.Collapsed;
            _playerOverlay.Visibility = Visibility.Visible;

            try
            {
                if (_mpv == null) _mpv = new MpvPlayer(_videoSurface.Handle);
                _mpv.SetVolume((int)_volSlider.Value);
                _mpv.LoadMedia(url, _playingLicenseKey, _playingHeaders);
                _btnPlayPause.Content = "⏸ Pause";
            }
            catch (Exception ex)
            {
                MessageBox.Show("Player init error: " + ex.Message, "NXLY Stream");
                ClosePlayer();
                return;
            }

            StartPlayerTimers();
            SendCurrentHeartbeat();

            if (!isLive && !string.IsNullOrEmpty(subjectId))
            {
                _playingCaptions = await _api.GetCaptionsAsync(subjectId, detailPath, se, ep);
                if (_playingCaptions.Count > 0)
                {
                    _cbSubtitle.SelectionChanged -= OnSubtitleChanged;
                    _cbSubtitle.Items.Clear();
                    _cbSubtitle.Items.Add("Subtitles: Off");
                    foreach (var c in _playingCaptions) _cbSubtitle.Items.Add(c.Label);
                    _cbSubtitle.SelectedIndex = 0;
                    _cbSubtitle.Visibility = Visibility.Visible;
                    _cbSubtitle.SelectionChanged += OnSubtitleChanged;
                }
            }
        }

        private void StartPlayerTimers()
        {
            if (_playerPollTimer != null) _playerPollTimer.Stop();
            _playerPollTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
            _playerPollTimer.Tick += delegate
            {
                if (_mpv == null || _playerOverlay.Visibility != Visibility.Visible) return;
                double pos = _mpv.GetTimePos();
                double dur = _mpv.GetDuration();
                if (dur > 0 && !_isSeekingDrag)
                {
                    _seekSlider.Maximum = dur;
                    _seekSlider.Value = Math.Min(dur, Math.Max(0, pos));
                }
                _playerTimeTxt.Text = string.Format("{0} / {1}", FmtSec(pos), dur > 0 ? FmtSec(dur) : "LIVE");
                if (dur <= 0 && _mpv.IsIdle() && !_triedProxy && !string.IsNullOrEmpty(_playingProxyUrl) && _playingUrl != _playingProxyUrl)
                {
                    // Auto fallback to server proxy if direct link idle
                }
            };
            _playerPollTimer.Start();

            if (_intervalAdTimer != null) _intervalAdTimer.Stop();
            _intervalAdTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(30) };
            _intervalAdTimer.Tick += delegate
            {
                if (_playerOverlay.Visibility != Visibility.Visible) return;
                if (_vipStatus != null && _vipStatus.IsPremium) return;
                AdPlacementCfg pl;
                if (_adConfig != null && _adConfig.Enabled && _adConfig.Placements.TryGetValue("player_interval", out pl) && pl.Enabled)
                {
                    int mins = pl.IntervalMinutes > 0 ? pl.IntervalMinutes : _adConfig.PlaybackIntervalMinutes;
                    if (_lastAdUnlockUtc == DateTime.MinValue) _lastAdUnlockUtc = DateTime.UtcNow;
                    if ((DateTime.UtcNow - _lastAdUnlockUtc).TotalMinutes >= mins)
                    {
                        if (_mpv != null) _mpv.SetPaused(true);
                        CheckSponsorGate("player_interval", _playingTitle, delegate
                        {
                            if (_mpv != null) _mpv.SetPaused(false);
                        });
                    }
                }
            };
            _intervalAdTimer.Start();
        }

        private void OnQualityChanged(object sender, SelectionChangedEventArgs e)
        {
            int idx = _cbQuality.SelectedIndex;
            if (idx < 0 || idx >= _playingResources.Count || _mpv == null) return;
            var r = _playingResources[idx];
            double pos = _mpv.GetTimePos();
            _mpv.LoadMedia(r.Url, _playingLicenseKey, _playingHeaders);
            if (pos > 2) _mpv.SeekAbsolute(pos);
        }

        private void OnSubtitleChanged(object sender, SelectionChangedEventArgs e)
        {
            int idx = _cbSubtitle.SelectedIndex;
            if (_mpv == null) return;
            if (idx <= 0) _mpv.ClearSubtitles();
            else if (idx - 1 < _playingCaptions.Count) _mpv.AddSubtitle(_playingCaptions[idx - 1].Url);
        }

        private async void PlayNextEpisode()
        {
            if (_activeDetail == null) return;
            int nextEp = _playingEpisode + 1;
            var resources = await _api.GetResourcesAsync(_playingSubjectId, _playingDetailPath, _playingSeason, nextEp);
            if (resources.Count == 0) { MessageBox.Show("No next episode available.", "NXLY Stream"); return; }
            var pref = resources[0];
            LaunchNativePlayer(string.Format("{0} — S{1}E{2}", _activeDetail.Title, _playingSeason, nextEp),
                pref.Url, pref.ProxyUrl, "", null, resources, _playingSubjectId, _playingDetailPath, _playingSeason, nextEp, true, false);
        }

        private void TogglePausePlayer()
        {
            if (_mpv == null) return;
            _mpv.TogglePause();
            _btnPlayPause.Content = _mpv.IsPaused() ? "▶ Play" : "⏸ Pause";
        }

        private void ToggleFullscreen()
        {
            if (!_isFullscreen)
            {
                _prevWinState = WindowState;
                _prevWinStyle = WindowStyle;
                WindowStyle = WindowStyle.None;
                WindowState = WindowState.Maximized;
                _isFullscreen = true;
            }
            else
            {
                WindowStyle = _prevWinStyle;
                WindowState = _prevWinState;
                _isFullscreen = false;
            }
        }

        private void ClosePlayer()
        {
            if (_isFullscreen) ToggleFullscreen();
            if (_playerPollTimer != null) _playerPollTimer.Stop();
            if (_intervalAdTimer != null) _intervalAdTimer.Stop();
            if (_mpv != null) _mpv.Stop();
            _playerOverlay.Visibility = Visibility.Collapsed;
            SendCurrentHeartbeat();
        }

        private void CleanupPlayer()
        {
            if (_mpv != null) { _mpv.Dispose(); _mpv = null; }
        }

        private static string FmtSec(double s)
        {
            if (s < 0 || double.IsNaN(s)) s = 0;
            var ts = TimeSpan.FromSeconds(s);
            return ts.TotalHours >= 1 ? ts.ToString(@"h\:mm\:ss") : ts.ToString(@"mm\:ss");
        }
    }
}
