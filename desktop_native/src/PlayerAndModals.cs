using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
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
        private TextBlock _detailsTypeBadge;
        private MediaDetail _activeDetail;
        private DubData _selectedDub;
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
        private Border _playerToastBorder;
        private TextBlock _playerToastTxt;
        private DispatcherTimer _playerToastTimer;
        private Grid _seekTrackGrid;
        private Border _seekBufferBorder;
        private Border _seekFillBorder;
        private Border _seekThumb;
        private Popup _bufferPopup;
        private TextBlock _bufferPopupTxt;
        private Slider _volSlider;
        private Button _btnPlayPause;
        private Button _btnQuality;
        private Button _btnLanguage;
        private Button _btnSubtitle;
        private Button _btnNextEp;
        private Popup _playerMenuPopup;
        private StackPanel _playerMenuStack;
        private TextBlock _playerMenuTitle;
        private DispatcherTimer _playerPollTimer;
        private DispatcherTimer _intervalAdTimer;

        private bool _isSeekingDrag = false;
        private bool _isFullscreen = false;
        private double _pendingSeekSeconds = 0;
        private double _seekDuration = 0;
        private double _seekPos = 0;
        private double _seekBufferedEnd = 0;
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
        private int _selectedSubIdx = 0;
        private int _selectedAudioTrackId = -1;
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
            bg.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e)
            {
                if (e.OriginalSource == bg) _detailsOverlay.Visibility = Visibility.Collapsed;
            };

            var card = new Border
            {
                Margin = new Thickness(34, 24, 34, 24),
                MaxWidth = 980,
                MaxHeight = 700,
                CornerRadius = new CornerRadius(16),
                Background = BrushHex("#0B101D"),
                BorderBrush = BrushHex("#22FFFFFF"),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(24),
                VerticalAlignment = VerticalAlignment.Center,
                HorizontalAlignment = HorizontalAlignment.Stretch
            };

            var dp = new DockPanel();

            var hdr = new DockPanel { Margin = new Thickness(0, 0, 0, 14) };
            DockPanel.SetDock(hdr, Dock.Top);

            var closeBtn = MakeDarkButton("✕  Close", delegate { _detailsOverlay.Visibility = Visibility.Collapsed; });
            DockPanel.SetDock(closeBtn, Dock.Right);
            hdr.Children.Add(closeBtn);

            var badgeBorder = new Border
            {
                CornerRadius = new CornerRadius(6),
                Background = BrushHex("#2410B981"),
                BorderBrush = BrushHex("#6610B981"),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(10, 4, 10, 4),
                HorizontalAlignment = HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Center
            };
            _detailsTypeBadge = new TextBlock { Text = "DETAILS", FontSize = 11, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981") };
            badgeBorder.Child = _detailsTypeBadge;
            hdr.Children.Add(badgeBorder);
            dp.Children.Add(hdr);

            _detailsContent = new StackPanel();
            var sc = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(0, 0, 6, 0), Content = _detailsContent };
            dp.Children.Add(sc);
            card.Child = dp;
            bg.Children.Add(card);
            return bg;
        }

        private async void OpenDetailsModal(string detailPath, string subjectId, List<DubData> preserveDubs = null)
        {
            _detailsOverlay.Visibility = Visibility.Visible;
            _detailsContent.Children.Clear();
            _detailsTypeBadge.Text = preserveDubs != null ? "SWITCHING AUDIO..." : "LOADING...";
            _detailsContent.Children.Add(new TextBlock
            {
                Text = preserveDubs != null ? "Switching language version..." : "Loading title details...",
                FontSize = 14,
                Foreground = BrushHex("#94A3B8"),
                Margin = new Thickness(12, 36, 12, 36)
            });

            try
            {
                var d = await _api.GetDetailAsync(detailPath ?? "", subjectId ?? "");
                if (d == null)
                {
                    _detailsContent.Children.Clear();
                    _detailsContent.Children.Add(new TextBlock { Text = "Details unavailable right now.", Foreground = BrushHex("#EF4444"), Margin = new Thickness(12) });
                    return;
                }

                if ((d.Dubs == null || d.Dubs.Count == 0) && preserveDubs != null && preserveDubs.Count > 0)
                {
                    d.Dubs = preserveDubs;
                }

                // Try restoring saved dub preference from WatchHistory on initial open
                if (preserveDubs == null && d.Dubs != null && d.Dubs.Count > 1)
                {
                    var hist = _state.WatchHistory.Find(h => h.DetailPath == d.DetailPath || h.SubjectId == d.SubjectId);
                    if (hist != null && !string.IsNullOrEmpty(hist.DubSubjectId) && hist.DubSubjectId != d.SubjectId)
                    {
                        var matched = d.Dubs.Find(x => x.SubjectId == hist.DubSubjectId);
                        if (matched != null)
                        {
                            _selectedDub = matched;
                            string dp = !string.IsNullOrEmpty(matched.DetailPath) ? matched.DetailPath : "";
                            var dubDet = await _api.GetDetailAsync(dp, matched.SubjectId);
                            if (dubDet != null)
                            {
                                if (dubDet.Dubs == null || dubDet.Dubs.Count == 0) dubDet.Dubs = d.Dubs;
                                d = dubDet;
                            }
                        }
                    }
                }

                _activeDetail = d;
                _selectedDub = null;
                if (d.Dubs != null && d.Dubs.Count > 0)
                {
                    _selectedDub = d.Dubs.Find(x => x.SubjectId == d.SubjectId)
                        ?? d.Dubs.Find(x => x.IsOriginal)
                        ?? d.Dubs[0];
                }

                bool hasCurSeason = d.Seasons.Exists(s => s.SeasonNumber == _detailSeason);
                if (!hasCurSeason)
                {
                    _detailSeason = d.Seasons.Count > 0 ? d.Seasons[0].SeasonNumber : 1;
                }

                RenderDetailsModal();
            }
            catch (Exception ex)
            {
                _detailsContent.Children.Clear();
                _detailsContent.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444"), Margin = new Thickness(12) });
            }
        }

        private Border MakeMetaChip(string text, string fgHex, string bgHex)
        {
            return new Border
            {
                CornerRadius = new CornerRadius(6),
                Background = BrushHex(bgHex),
                BorderBrush = BrushHex("#1AFFFFFF"),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(9, 4, 9, 4),
                Margin = new Thickness(0, 0, 8, 6),
                Child = new TextBlock { Text = text, FontSize = 11.5, FontWeight = FontWeights.Bold, Foreground = BrushHex(fgHex) }
            };
        }

        private void RenderDetailsModal()
        {
            _detailsContent.Children.Clear();
            var d = _activeDetail;
            bool isSeries = (d.SubjectType == 2 || d.Seasons.Count > 0);
            _detailsTypeBadge.Text = isSeries ? "TV SERIES / ANIME" : "HD MOVIE";

            var topBanner = new Border { CornerRadius = new CornerRadius(14), Background = BrushHex("#0E1526"), BorderBrush = BrushHex("#16FFFFFF"), BorderThickness = new Thickness(1) };
            var bannerWrap = new Grid();
            ImageLoader.ApplyRoundedClip(bannerWrap, 13);
            var bgBackdrop = new Image { Stretch = Stretch.UniformToFill, Opacity = 0.16 };
            ImageLoader.Load(bgBackdrop, d.CoverUrl, 120);
            bannerWrap.Children.Add(bgBackdrop);
            bannerWrap.Children.Add(new Border
            {
                Background = new LinearGradientBrush(Hex("#E00A101E"), Hex("#F20B101D"), 90)
            });

            var topGrid = new Grid { Margin = new Thickness(18) };
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(204) });
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(22) });
            topGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            var posterBorder = new Border
            {
                Width = 204, Height = 294,
                CornerRadius = new CornerRadius(12),
                Background = BrushHex("#131C31"),
                BorderBrush = BrushHex("#4010B981"),
                BorderThickness = new Thickness(1.5),
                VerticalAlignment = VerticalAlignment.Top
            };
            var posterGrid = new Grid();
            ImageLoader.ApplyRoundedClip(posterGrid, 11);
            var phTxt = new TextBlock
            {
                Text = d.Title,
                FontSize = 14,
                FontWeight = FontWeights.Bold,
                Foreground = BrushHex("#64748B"),
                TextWrapping = TextWrapping.Wrap,
                TextAlignment = TextAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(14)
            };
            posterGrid.Children.Add(phTxt);
            var img = new Image { Stretch = Stretch.UniformToFill };
            ImageLoader.Load(img, d.CoverUrl, 260, phTxt);
            posterGrid.Children.Add(img);
            posterBorder.Child = posterGrid;
            Grid.SetColumn(posterBorder, 0);
            topGrid.Children.Add(posterBorder);

            var info = new StackPanel();
            info.Children.Add(new TextBlock { Text = d.Title, FontSize = 23, FontWeight = FontWeights.Bold, TextWrapping = TextWrapping.Wrap });

            var metaRow = new WrapPanel { Margin = new Thickness(0, 10, 0, 10) };
            metaRow.Children.Add(MakeMetaChip("★ " + d.Rating, "#FFD700", "#1FFFD700"));
            if (!string.IsNullOrEmpty(d.Year)) metaRow.Children.Add(MakeMetaChip(d.Year, "#E2E8F0", "#14FFFFFF"));
            if (!string.IsNullOrEmpty(d.Country)) metaRow.Children.Add(MakeMetaChip(d.Country, "#38BDF8", "#1A38BDF8"));
            if (_selectedDub != null) metaRow.Children.Add(MakeMetaChip("Audio: " + _selectedDub.Name, "#10B981", "#2010B981"));
            info.Children.Add(metaRow);

            info.Children.Add(new TextBlock
            {
                Text = string.IsNullOrEmpty(d.Description) ? "Stream in Full HD on NXLY Stream." : d.Description,
                FontSize = 13, LineHeight = 19, Foreground = BrushHex("#CBD5E1"),
                TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 16)
            });

            if (d.Dubs != null && d.Dubs.Count > 1)
            {
                info.Children.Add(new TextBlock
                {
                    Text = "SELECT AUDIO / LANGUAGE VERSION",
                    FontSize = 11, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"),
                    Margin = new Thickness(0, 0, 0, 8)
                });
                var dubWrap = new WrapPanel { Margin = new Thickness(0, 0, 0, 10) };
                foreach (var dub in d.Dubs)
                {
                    var dubCopy = dub;
                    bool isSel = (!string.IsNullOrEmpty(dubCopy.SubjectId) && dubCopy.SubjectId == d.SubjectId)
                        || (_selectedDub != null && dubCopy.Name == _selectedDub.Name);
                    var db = MakeTabPill(dubCopy.Name, isSel);
                    db.Click += delegate
                    {
                        if (isSel) return;
                        // IMPORTANT: If dubCopy.DetailPath is empty, pass "" so backend resolves directly by dubCopy.SubjectId!
                        string nextPath = !string.IsNullOrEmpty(dubCopy.DetailPath)
                            ? dubCopy.DetailPath
                            : (dubCopy.SubjectId == d.SubjectId ? d.DetailPath : "");
                        OpenDetailsModal(nextPath, dubCopy.SubjectId, d.Dubs);
                    };
                    dubWrap.Children.Add(db);
                }
                info.Children.Add(dubWrap);
            }

            var btns = new WrapPanel { Margin = new Thickness(0, 6, 0, 0) };
            int startEp = (isSeries && d.Seasons.Count > 0 && d.Seasons[0].Episodes.Count > 0) ? d.Seasons[0].Episodes[0] : 1;
            var playNowBtn = MakeGreenButton(isSeries ? string.Format("▶  Play S{0} E{1}", _detailSeason, startEp) : "▶  Watch Now in HD",
                delegate { PreparePlayEpisode(_detailSeason, startEp); });
            playNowBtn.Padding = new Thickness(20, 10, 20, 10);
            playNowBtn.Margin = new Thickness(0, 0, 10, 8);
            btns.Children.Add(playNowBtn);

            var dlNowBtn = MakeDarkButton("↓  Download MP4", delegate { PrepareDownloadEpisode(_detailSeason, startEp); });
            dlNowBtn.Padding = new Thickness(16, 10, 16, 10);
            dlNowBtn.Margin = new Thickness(0, 0, 0, 8);
            btns.Children.Add(dlNowBtn);
            info.Children.Add(btns);

            Grid.SetColumn(info, 2);
            topGrid.Children.Add(info);
            bannerWrap.Children.Add(topGrid);
            topBanner.Child = bannerWrap;
            _detailsContent.Children.Add(topBanner);

            if (isSeries && d.Seasons.Count > 0)
            {
                _detailsContent.Children.Add(new Border { Height = 1, Background = BrushHex("#14FFFFFF"), Margin = new Thickness(0, 18, 0, 14) });
                _detailsContent.Children.Add(new TextBlock { Text = "Seasons & Episodes", FontSize = 15.5, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 0, 0, 10) });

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
                    var epCard = new Border
                    {
                        Width = 114,
                        CornerRadius = new CornerRadius(10),
                        Background = BrushHex("#131B2E"),
                        BorderBrush = BrushHex("#1CFFFFFF"),
                        BorderThickness = new Thickness(1),
                        Margin = new Thickness(0, 0, 10, 10),
                        Padding = new Thickness(10, 8, 8, 8)
                    };
                    var epDp = new DockPanel();

                    var dlIconBtn = new Border
                    {
                        Width = 26, Height = 26, CornerRadius = new CornerRadius(6),
                        Background = BrushHex("#14FFFFFF"), Cursor = Cursors.Hand,
                        ToolTip = "Download MP4",
                        Child = new TextBlock { Text = "↓", FontSize = 12, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }
                    };
                    dlIconBtn.MouseEnter += delegate { dlIconBtn.Background = BrushHex("#2810B981"); };
                    dlIconBtn.MouseLeave += delegate { dlIconBtn.Background = BrushHex("#14FFFFFF"); };
                    dlIconBtn.MouseLeftButtonUp += delegate(object s, MouseButtonEventArgs e)
                    {
                        e.Handled = true;
                        PrepareDownloadEpisode(_detailSeason, epNum);
                    };
                    DockPanel.SetDock(dlIconBtn, Dock.Right);
                    epDp.Children.Add(dlIconBtn);

                    var playArea = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Cursor = Cursors.Hand };
                    playArea.Children.Add(new TextBlock { Text = "▶", FontSize = 10, Foreground = BrushHex("#10B981"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) });
                    playArea.Children.Add(new TextBlock { Text = "Ep " + epNum, FontSize = 12.5, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, VerticalAlignment = VerticalAlignment.Center });
                    epDp.Children.Add(playArea);

                    epCard.Child = epDp;
                    epCard.MouseEnter += delegate { epCard.BorderBrush = BrushHex("#10B981"); epCard.Background = BrushHex("#14243B"); };
                    epCard.MouseLeave += delegate { epCard.BorderBrush = BrushHex("#1CFFFFFF"); epCard.Background = BrushHex("#131B2E"); };
                    epCard.MouseLeftButtonUp += delegate { PreparePlayEpisode(_detailSeason, epNum); };
                    epWrap.Children.Add(epCard);
                }
                _detailsContent.Children.Add(epWrap);
            }
        }

        private async Task<List<StreamResourceItem>> ResolveResourcesWithFallbackAsync(MediaDetail d, int se, int ep)
        {
            var resources = await _api.GetResourcesAsync(d.SubjectId, d.DetailPath, se, ep);
            if (resources.Count == 0 && d.Dubs != null)
            {
                foreach (var dub in d.Dubs)
                {
                    if (string.IsNullOrEmpty(dub.SubjectId) || dub.SubjectId == d.SubjectId) continue;
                    string dp = !string.IsNullOrEmpty(dub.DetailPath) ? dub.DetailPath : d.DetailPath;
                    resources = await _api.GetResourcesAsync(dub.SubjectId, dp, se, ep);
                    if (resources.Count > 0)
                    {
                        _selectedDub = dub;
                        break;
                    }
                }
            }
            return resources;
        }

        private async void PreparePlayEpisode(int se, int ep)
        {
            if (_activeDetail == null) return;
            var d = _activeDetail;
            try
            {
                var resources = await ResolveResourcesWithFallbackAsync(d, se, ep);
                if (resources.Count == 0) { MessageBox.Show("No playable video stream found for this episode/language yet.", "NXLY Stream"); return; }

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
                var resources = await ResolveResourcesWithFallbackAsync(d, se, ep);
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
            _state.WatchHistory.RemoveAll(x => x.DetailPath == d.DetailPath || x.SubjectId == d.SubjectId);
            _state.WatchHistory.Insert(0, new WatchHistoryEntry
            {
                SubjectId = d.SubjectId,
                DetailPath = d.DetailPath,
                Title = d.Title,
                CoverUrl = d.CoverUrl,
                SeasonNum = se,
                EpisodeNum = ep,
                IsSeries = isSeries,
                DubSubjectId = _selectedDub != null ? _selectedDub.SubjectId : d.SubjectId,
                DubName = _selectedDub != null ? _selectedDub.Name : "",
                DubLanguage = _selectedDub != null ? _selectedDub.Language : ""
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
            bg.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e)
            {
                if (e.OriginalSource == bg) _pickerOverlay.Visibility = Visibility.Collapsed;
            };
            var card = new Border
            {
                Width = 440, CornerRadius = new CornerRadius(14),
                Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#24FFFFFF"),
                BorderThickness = new Thickness(1), Padding = new Thickness(20),
                VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center
            };
            var st = new StackPanel();
            var head = new DockPanel { Margin = new Thickness(0, 0, 0, 14) };
            var xBtn = MakeDarkButton("✕", delegate { _pickerOverlay.Visibility = Visibility.Collapsed; });
            DockPanel.SetDock(xBtn, Dock.Right);
            head.Children.Add(xBtn);
            _pickerTitleTxt = new TextBlock { Text = "Select", FontSize = 15, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 0, 10, 0) };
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
                var rowCard = new Border
                {
                    Background = BrushHex("#151F35"), BorderBrush = BrushHex("#1CFFFFFF"), BorderThickness = new Thickness(1),
                    CornerRadius = new CornerRadius(10), Padding = new Thickness(14, 11, 14, 11),
                    Margin = new Thickness(0, 0, 0, 8), Cursor = Cursors.Hand
                };
                var dp = new DockPanel();
                var rTxt = new TextBlock { Text = optCopy.Right, Foreground = BrushHex("#10B981"), FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center };
                DockPanel.SetDock(rTxt, Dock.Right);
                dp.Children.Add(rTxt);
                dp.Children.Add(new TextBlock { Text = optCopy.Left, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, VerticalAlignment = VerticalAlignment.Center });
                rowCard.Child = dp;
                rowCard.MouseEnter += delegate { rowCard.Background = BrushHex("#1E2C4A"); rowCard.BorderBrush = BrushHex("#10B981"); };
                rowCard.MouseLeave += delegate { rowCard.Background = BrushHex("#151F35"); rowCard.BorderBrush = BrushHex("#1CFFFFFF"); };
                rowCard.MouseLeftButtonUp += delegate { _pickerOverlay.Visibility = Visibility.Collapsed; optCopy.Action(); };
                _pickerListStack.Children.Add(rowCard);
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
        private void SetVideoSurfaceVisible(bool visible)
        {
            if (_videoHost != null) _videoHost.Visibility = visible ? Visibility.Visible : Visibility.Hidden;
        }

        private Grid BuildSponsorOverlay()
        {
            var bg = new Grid { Background = BrushHex("#E602040A") };
            var card = new Border { Width = 480, CornerRadius = new CornerRadius(16), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#66FFD700"), BorderThickness = new Thickness(1.5), Padding = new Thickness(24), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var st = new StackPanel();
            _sponsorTitleTxt = new TextBlock { Text = "VIP Sponsor Center", FontSize = 18, FontWeight = FontWeights.Bold, Foreground = BrushHex("#FFD700") };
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
                SetVideoSurfaceVisible(true);
                _sponsorOnDone = null;
                _api.RecordAdEventFireAndForget("cancel", "sponsor_cancelled");
            });
            cancelBtn.Margin = new Thickness(0, 0, 8, 0);
            row.Children.Add(cancelBtn);

            var openBrowserBtn = MakeDarkButton("Open Sponsor Link", delegate
            {
                try { Process.Start(_sponsorActiveUrl); } catch { }
                _api.RecordAdEventFireAndForget("click", "sponsor_browser_open");
                if (_sponsorTimer != null) _sponsorTimer.Stop();
                _sponsorTimerTxt.Text = "✓ Unlocked!";
                _sponsorContinueBtn.IsEnabled = true;
            });
            openBrowserBtn.Margin = new Thickness(0, 0, 8, 0);
            row.Children.Add(openBrowserBtn);

            _sponsorContinueBtn = MakeGreenButton("Continue ▶", delegate
            {
                if (_sponsorTimer != null) _sponsorTimer.Stop();
                _sponsorOverlay.Visibility = Visibility.Collapsed;
                SetVideoSurfaceVisible(true);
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
                    _sponsorTimerTxt.Text = "✓ Ready to Continue!";
                    _sponsorContinueBtn.IsEnabled = true;
                }
                else _sponsorTimerTxt.Text = string.Format("Wait {0}s...", _sponsorLeftSec);
            };
            _sponsorTimer.Start();
            SetVideoSurfaceVisible(false);
            _sponsorOverlay.Visibility = Visibility.Visible;
            _api.RecordAdEventFireAndForget("impression", title);
        }

        private Grid BuildNoticeOverlay()
        {
            var bg = new Grid { Background = BrushHex("#D902040A") };
            var card = new Border { Width = 440, CornerRadius = new CornerRadius(14), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#6610B981"), BorderThickness = new Thickness(1.5), Padding = new Thickness(22), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var st = new StackPanel();
            _noticeTitleTxt = new TextBlock { Text = "Notice", FontSize = 17, FontWeight = FontWeights.Bold };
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
            _noticeTitleTxt.Text = string.IsNullOrEmpty(pop.Title) ? "Notice" : pop.Title;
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

            // Sleek Dark Top Control Bar
            var top = new Border { Background = BrushHex("#090E1A"), BorderBrush = BrushHex("#14FFFFFF"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(16, 10, 16, 10) };
            var topDp = new DockPanel();

            var right = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(right, Dock.Right);

            _btnLanguage = MakeDarkButton("Audio / Lang ▾", delegate { OpenLanguageMenu(); });
            _btnLanguage.Focusable = false;
            _btnLanguage.Margin = new Thickness(0, 0, 8, 0);
            right.Children.Add(_btnLanguage);

            _btnSubtitle = MakeDarkButton("CC Subtitles ▾", delegate { OpenSubtitleMenu(); });
            _btnSubtitle.Focusable = false;
            _btnSubtitle.Margin = new Thickness(0, 0, 8, 0);
            right.Children.Add(_btnSubtitle);

            _btnQuality = MakeDarkButton("HD Quality ▾", delegate { OpenQualityMenu(); });
            _btnQuality.Focusable = false;
            _btnQuality.Margin = new Thickness(0, 0, 8, 0);
            right.Children.Add(_btnQuality);

            _btnNextEp = MakeDarkButton("Next Ep ⏭", delegate { PlayNextEpisode(); });
            _btnNextEp.Focusable = false;
            _btnNextEp.Margin = new Thickness(0, 0, 8, 0);
            _btnNextEp.Visibility = Visibility.Collapsed;
            right.Children.Add(_btnNextEp);

            var fsBtn = MakeDarkButton("⛶ Fullscreen", delegate { ToggleFullscreen(); });
            fsBtn.Focusable = false;
            right.Children.Add(fsBtn);
            topDp.Children.Add(right);

            var left = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(left, Dock.Left);
            var backB = MakeDarkButton("← Back", delegate { ClosePlayer(); });
            backB.Focusable = false;
            backB.Margin = new Thickness(0, 0, 14, 0);
            left.Children.Add(backB);
            var tStack = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            _playerTitleTxt = new TextBlock { Text = "Playing", FontSize = 14.5, FontWeight = FontWeights.Bold, TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 420 };
            _playerTagTxt = new TextBlock { Text = "HD STREAM", FontSize = 11, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981") };
            tStack.Children.Add(_playerTitleTxt);
            tStack.Children.Add(_playerTagTxt);
            left.Children.Add(tStack);
            topDp.Children.Add(left);
            top.Child = topDp;
            Grid.SetRow(top, 0);
            g.Children.Add(top);

            // Center Video HWND + Status Toast + Popup Menu
            var centerContainer = new Grid { Background = Brushes.Black };
            _videoSurface = new System.Windows.Forms.Panel { BackColor = System.Drawing.Color.Black, Dock = System.Windows.Forms.DockStyle.Fill };
            _videoSurface.MouseClick += delegate(object s, System.Windows.Forms.MouseEventArgs e)
            {
                if (e.Button == System.Windows.Forms.MouseButtons.Left) TogglePausePlayer();
            };
            _videoHost = new WindowsFormsHost { Child = _videoSurface, Background = Brushes.Black };
            centerContainer.Children.Add(_videoHost);

            _playerToastBorder = new Border
            {
                CornerRadius = new CornerRadius(10),
                Background = BrushHex("#E60F172A"),
                BorderBrush = BrushHex("#6610B981"),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(14, 8, 14, 8),
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(0, 18, 0, 0),
                Visibility = Visibility.Collapsed
            };
            _playerToastTxt = new TextBlock { Text = "", FontSize = 12.5, FontWeight = FontWeights.SemiBold, Foreground = BrushHex("#10B981") };
            _playerToastBorder.Child = _playerToastTxt;
            centerContainer.Children.Add(_playerToastBorder);

            // Dark Popup Menu (renders cleanly ABOVE libmpv HWND because AllowsTransparency=true creates layered HWND)
            _playerMenuStack = new StackPanel { MinWidth = 220, MaxWidth = 300 };
            _playerMenuTitle = new TextBlock { Text = "Select", FontSize = 11.5, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"), Margin = new Thickness(6, 4, 6, 8) };
            var menuOuter = new StackPanel();
            menuOuter.Children.Add(_playerMenuTitle);
            menuOuter.Children.Add(new ScrollViewer { MaxHeight = 320, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _playerMenuStack });
            var menuCard = new Border
            {
                CornerRadius = new CornerRadius(12),
                Background = BrushHex("#0F1629"),
                BorderBrush = BrushHex("#4410B981"),
                BorderThickness = new Thickness(1.5),
                Padding = new Thickness(10),
                Child = menuOuter
            };
            _playerMenuPopup = new Popup
            {
                AllowsTransparency = true,
                StaysOpen = false,
                Placement = PlacementMode.Bottom,
                VerticalOffset = 6,
                Child = menuCard
            };

            Grid.SetRow(centerContainer, 1);
            g.Children.Add(centerContainer);

            // Bottom Control Bar
            var bot = new Border { Background = BrushHex("#090E1A"), BorderBrush = BrushHex("#14FFFFFF"), BorderThickness = new Thickness(0, 1, 0, 0), Padding = new Thickness(18, 10, 18, 12) };
            var botDp = new DockPanel();

            var transportLeft = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 12, 0) };
            DockPanel.SetDock(transportLeft, Dock.Left);

            var btnBack10 = MakeDarkButton("↺ 10s", delegate { if (_mpv != null) _mpv.SeekRelative(-10); });
            btnBack10.Focusable = false;
            btnBack10.Padding = new Thickness(10, 8, 10, 8);
            btnBack10.Margin = new Thickness(0, 0, 6, 0);
            transportLeft.Children.Add(btnBack10);

            _btnPlayPause = MakeGreenButton("⏸ Pause", delegate { TogglePausePlayer(); });
            _btnPlayPause.Focusable = false;
            _btnPlayPause.MinWidth = 96;
            _btnPlayPause.Margin = new Thickness(0, 0, 6, 0);
            transportLeft.Children.Add(_btnPlayPause);

            var btnFwd10 = MakeDarkButton("10s ↻", delegate { if (_mpv != null) _mpv.SeekRelative(10); });
            btnFwd10.Focusable = false;
            btnFwd10.Padding = new Thickness(10, 8, 10, 8);
            transportLeft.Children.Add(btnFwd10);

            botDp.Children.Add(transportLeft);

            var volPanel = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(12, 0, 0, 0) };
            DockPanel.SetDock(volPanel, Dock.Right);
            volPanel.Children.Add(new TextBlock { Text = "Vol", FontSize = 11.5, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) });
            _volSlider = new Slider { Minimum = 0, Maximum = 100, Value = 100, Width = 86, VerticalAlignment = VerticalAlignment.Center, IsMoveToPointEnabled = true, Focusable = false };
            _volSlider.ValueChanged += delegate { if (_mpv != null) _mpv.SetVolume((int)_volSlider.Value); };
            volPanel.Children.Add(_volSlider);
            botDp.Children.Add(volPanel);

            _playerTimeTxt = new TextBlock { Text = "00:00 / 00:00", FontSize = 12, FontFamily = new FontFamily("Consolas"), Foreground = BrushHex("#CBD5E1"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(12, 0, 6, 0) };
            DockPanel.SetDock(_playerTimeTxt, Dock.Right);
            botDp.Children.Add(_playerTimeTxt);

            // Custom Click/Drag Progress Bar + Buffer Indicator (jumps cleanly to exact clicked point anywhere on track)
            _seekTrackGrid = new Grid { Height = 26, VerticalAlignment = VerticalAlignment.Center, Background = Brushes.Transparent, Cursor = Cursors.Hand };
            var bgTrack = new Border { Height = 6, CornerRadius = new CornerRadius(3), Background = BrushHex("#24FFFFFF"), VerticalAlignment = VerticalAlignment.Center };
            _seekBufferBorder = new Border { Height = 6, Width = 0, CornerRadius = new CornerRadius(3), Background = BrushHex("#5538BDF8"), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center };
            _seekFillBorder = new Border { Height = 6, Width = 0, CornerRadius = new CornerRadius(3), Background = BrushHex("#10B981"), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center };
            _seekThumb = new Border { Width = 14, Height = 14, CornerRadius = new CornerRadius(7), Background = Brushes.White, BorderBrush = BrushHex("#10B981"), BorderThickness = new Thickness(2), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0) };
            _seekTrackGrid.Children.Add(bgTrack);
            _seekTrackGrid.Children.Add(_seekBufferBorder);
            _seekTrackGrid.Children.Add(_seekFillBorder);
            _seekTrackGrid.Children.Add(_seekThumb);

            // Centered Floating Buffer / Loading Indicator (renders on top of libmpv HWND)
            _bufferPopupTxt = new TextBlock { Text = "Loading video stream...", FontSize = 13.5, FontWeight = FontWeights.Bold, Foreground = Brushes.White, VerticalAlignment = VerticalAlignment.Center };
            var bufRow = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            bufRow.Children.Add(new Border { Width = 10, Height = 10, CornerRadius = new CornerRadius(5), Background = BrushHex("#10B981"), Margin = new Thickness(0, 0, 10, 0), VerticalAlignment = VerticalAlignment.Center });
            bufRow.Children.Add(_bufferPopupTxt);
            _bufferPopup = new Popup
            {
                AllowsTransparency = true,
                StaysOpen = true,
                PlacementTarget = _videoHost,
                Placement = PlacementMode.Center,
                Child = new Border
                {
                    CornerRadius = new CornerRadius(12),
                    Background = BrushHex("#E60B1222"),
                    BorderBrush = BrushHex("#6610B981"),
                    BorderThickness = new Thickness(1.5),
                    Padding = new Thickness(18, 11, 18, 11),
                    Child = bufRow
                }
            };

            _seekTrackGrid.SizeChanged += delegate { UpdateProgressBarVisual(_seekPos, _seekDuration, _seekBufferedEnd); };
            _seekTrackGrid.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e)
            {
                if (_seekDuration <= 0 || _mpv == null) return;
                _isSeekingDrag = true;
                _seekTrackGrid.CaptureMouse();
                SeekFromMouseX(e.GetPosition(_seekTrackGrid).X, false);
                e.Handled = true;
            };
            _seekTrackGrid.MouseMove += delegate(object s, MouseEventArgs e)
            {
                double w = _seekTrackGrid.ActualWidth;
                if (_seekDuration > 0 && w > 1)
                {
                    double hoverSec = Math.Max(0, Math.Min(1, e.GetPosition(_seekTrackGrid).X / w)) * _seekDuration;
                    _seekTrackGrid.ToolTip = FmtSec(hoverSec);
                }
                if (!_isSeekingDrag || _seekDuration <= 0) return;
                SeekFromMouseX(e.GetPosition(_seekTrackGrid).X, false);
            };
            _seekTrackGrid.MouseLeftButtonUp += delegate(object s, MouseButtonEventArgs e)
            {
                if (!_isSeekingDrag) return;
                _isSeekingDrag = false;
                _seekTrackGrid.ReleaseMouseCapture();
                SeekFromMouseX(e.GetPosition(_seekTrackGrid).X, true);
                e.Handled = true;
            };

            botDp.Children.Add(_seekTrackGrid);
            bot.Child = botDp;
            Grid.SetRow(bot, 2);
            g.Children.Add(bot);

            return g;
        }

        private void SeekFromMouseX(double x, bool commit)
        {
            double w = _seekTrackGrid != null ? _seekTrackGrid.ActualWidth : 0;
            if (w <= 1 || _seekDuration <= 0) return;
            double ratio = Math.Max(0.0, Math.Min(1.0, x / w));
            double target = ratio * _seekDuration;
            _seekPos = target;
            UpdateProgressBarVisual(target, _seekDuration, _seekBufferedEnd);
            _playerTimeTxt.Text = string.Format("{0} / {1}", FmtSec(target), FmtSec(_seekDuration));
            if (commit && _mpv != null)
            {
                _mpv.SeekAbsolute(target);
            }
        }

        private void UpdateProgressBarVisual(double pos, double dur, double bufferedEndSec)
        {
            if (_seekTrackGrid == null || _seekFillBorder == null || _seekThumb == null || _seekBufferBorder == null) return;
            double w = _seekTrackGrid.ActualWidth;
            if (w <= 0) return;
            double ratio = (dur > 0) ? Math.Max(0.0, Math.Min(1.0, pos / dur)) : 0.0;
            double bufRatio = (dur > 0) ? Math.Max(ratio, Math.Min(1.0, bufferedEndSec / dur)) : 0.0;
            double px = ratio * w;
            _seekBufferBorder.Width = bufRatio * w;
            _seekFillBorder.Width = px;
            double leftMargin = Math.Max(0, Math.Min(w - 14, px - 7));
            _seekThumb.Margin = new Thickness(leftMargin, 0, 0, 0);
        }

        private void ShowPlayerToast(string msg)
        {
            _playerToastTxt.Text = msg;
            _playerToastBorder.Visibility = Visibility.Visible;
            if (_playerToastTimer != null) _playerToastTimer.Stop();
            _playerToastTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3) };
            _playerToastTimer.Tick += delegate { _playerToastTimer.Stop(); _playerToastBorder.Visibility = Visibility.Collapsed; };
            _playerToastTimer.Start();
        }

        private void ShowPlayerMenu(UIElement targetBtn, string title, List<PickerOpt> items, string activeLabel)
        {
            _playerMenuTitle.Text = title.ToUpper();
            _playerMenuStack.Children.Clear();
            if (items.Count == 0)
            {
                _playerMenuStack.Children.Add(new TextBlock { Text = "No options available", FontSize = 12, Foreground = BrushHex("#64748B"), Margin = new Thickness(8, 6, 8, 6) });
            }
            else
            {
                foreach (var it in items)
                {
                    var opt = it;
                    bool active = !string.IsNullOrEmpty(activeLabel) && string.Equals(opt.Left, activeLabel, StringComparison.OrdinalIgnoreCase);
                    var row = new Border
                    {
                        CornerRadius = new CornerRadius(8),
                        Background = active ? BrushHex("#2410B981") : BrushHex("#0D1322"),
                        BorderBrush = active ? BrushHex("#6610B981") : Brushes.Transparent,
                        BorderThickness = new Thickness(1),
                        Padding = new Thickness(10, 8, 10, 8),
                        Margin = new Thickness(0, 0, 0, 4),
                        Cursor = Cursors.Hand
                    };
                    var dp = new DockPanel();
                    if (!string.IsNullOrEmpty(opt.Right))
                    {
                        var rt = new TextBlock { Text = opt.Right, FontSize = 11, FontWeight = FontWeights.Bold, Foreground = active ? BrushHex("#10B981") : BrushHex("#64748B"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 0, 0) };
                        DockPanel.SetDock(rt, Dock.Right);
                        dp.Children.Add(rt);
                    }
                    dp.Children.Add(new TextBlock
                    {
                        Text = (active ? "✓  " : "") + opt.Left,
                        FontSize = 12.5,
                        FontWeight = active ? FontWeights.Bold : FontWeights.SemiBold,
                        Foreground = active ? BrushHex("#10B981") : Brushes.White,
                        VerticalAlignment = VerticalAlignment.Center
                    });
                    row.Child = dp;
                    row.MouseEnter += delegate { if (!active) row.Background = BrushHex("#182238"); };
                    row.MouseLeave += delegate { if (!active) row.Background = BrushHex("#0D1322"); };
                    row.MouseLeftButtonUp += delegate { _playerMenuPopup.IsOpen = false; opt.Action(); };
                    _playerMenuStack.Children.Add(row);
                }
            }
            _playerMenuPopup.PlacementTarget = targetBtn;
            _playerMenuPopup.IsOpen = true;
        }

        private void OpenQualityMenu()
        {
            var opts = new List<PickerOpt>();
            string curLbl = Convert.ToString(_btnQuality.Tag ?? "");
            foreach (var r in _playingResources)
            {
                var rCopy = r;
                double mb = rCopy.Size / (1024.0 * 1024.0);
                string sz = rCopy.Size > 0 ? string.Format("{0:0} MB", mb) : "";
                opts.Add(new PickerOpt
                {
                    Left = rCopy.QualityLabel,
                    Right = sz,
                    Action = delegate
                    {
                        if (_mpv == null) return;
                        double pos = _mpv.GetTimePos();
                        if (pos > 2) _pendingSeekSeconds = pos;
                        _playingUrl = rCopy.Url;
                        _playingProxyUrl = rCopy.ProxyUrl;
                        _btnQuality.Content = "⚙ " + rCopy.QualityLabel + " ▾";
                        _btnQuality.Tag = rCopy.QualityLabel;
                        _mpv.LoadMedia(rCopy.Url, _playingLicenseKey, _playingHeaders);
                        ShowPlayerToast("Quality: " + rCopy.QualityLabel);
                    }
                });
            }
            ShowPlayerMenu(_btnQuality, "Video Quality", opts, curLbl);
        }

        private void OpenLanguageMenu()
        {
            var opts = new List<PickerOpt>();
            string activeLbl = "";

            // 1. Server Dubs / Language Versions (like English dub, Hindi dub, Original Audio)
            if (!_playingIsLive && _activeDetail != null && _activeDetail.Dubs != null && _activeDetail.Dubs.Count > 1)
            {
                activeLbl = _selectedDub != null ? _selectedDub.Name : "";
                foreach (var dub in _activeDetail.Dubs)
                {
                    var dubCopy = dub;
                    opts.Add(new PickerOpt
                    {
                        Left = dubCopy.Name,
                        Right = "Dub",
                        Action = delegate { SwitchPlayerDubAsync(dubCopy); }
                    });
                }
            }

            // 2. Embedded Audio Tracks inside the video container (aid)
            if (_mpv != null)
            {
                var audioTracks = _mpv.GetTracks("audio");
                if (audioTracks.Count > 1 || opts.Count == 0)
                {
                    foreach (var tr in audioTracks)
                    {
                        var trCopy = tr;
                        string lbl = "Track " + trCopy.Id + ": " + trCopy.Label;
                        if (trCopy.Selected && string.IsNullOrEmpty(activeLbl)) activeLbl = lbl;
                        opts.Add(new PickerOpt
                        {
                            Left = lbl,
                            Right = "Track",
                            Action = delegate
                            {
                                _selectedAudioTrackId = trCopy.Id;
                                _mpv.SetAudioTrack(trCopy.Id);
                                _btnLanguage.Content = "Audio: " + trCopy.Label + " ▾";
                                ShowPlayerToast("Audio Track: " + trCopy.Label);
                            }
                        });
                    }
                }
            }

            ShowPlayerMenu(_btnLanguage, "Audio / Dubbing Language", opts, activeLbl);
        }

        private async void SwitchPlayerDubAsync(DubData dub)
        {
            if (dub == null || _mpv == null) return;
            double pos = _mpv.GetTimePos();
            if (pos > 2) _pendingSeekSeconds = pos;

            _selectedDub = dub;
            _btnLanguage.Content = "Loading...";
            ShowPlayerToast("Switching audio to " + dub.Name + "...");

            try
            {
                string sid = !string.IsNullOrEmpty(dub.SubjectId) ? dub.SubjectId : _playingSubjectId;
                string dpath = !string.IsNullOrEmpty(dub.DetailPath) ? dub.DetailPath : (sid == _playingSubjectId ? _playingDetailPath : "");

                var prevDubs = _activeDetail != null ? _activeDetail.Dubs : null;
                var newDetail = await _api.GetDetailAsync(dpath, sid);
                if (newDetail != null)
                {
                    if ((newDetail.Dubs == null || newDetail.Dubs.Count == 0) && prevDubs != null) newDetail.Dubs = prevDubs;
                    _activeDetail = newDetail;
                    dpath = newDetail.DetailPath;
                }

                var resList = await _api.GetResourcesAsync(sid, dpath, _playingSeason, _playingEpisode);
                if (resList.Count == 0)
                {
                    _btnLanguage.Content = dub.Name + " ▾";
                    ShowPlayerToast("Unavailable in " + dub.Name);
                    return;
                }

                var pref = resList[0];
                foreach (var r in resList) { if (r.Resolution == 720) { pref = r; break; } }

                _playingResources = resList;
                _playingSubjectId = sid;
                _playingDetailPath = dpath;
                _playingUrl = pref.Url;
                _playingProxyUrl = pref.ProxyUrl;
                _playingTitle = _activeDetail != null
                    ? (_playingIsSeries ? string.Format("{0} — S{1}E{2}", _activeDetail.Title, _playingSeason, _playingEpisode) : _activeDetail.Title)
                    : _playingTitle;
                _playerTitleTxt.Text = _playingTitle;
                _btnLanguage.Content = dub.Name + " ▾";
                _btnQuality.Content = "⚙ " + pref.QualityLabel + " ▾";
                _btnQuality.Tag = pref.QualityLabel;
                _btnQuality.Visibility = resList.Count > 1 ? Visibility.Visible : Visibility.Collapsed;

                if (_activeDetail != null) SaveWatchHistory(_activeDetail, _playingSeason, _playingEpisode, _playingIsSeries);

                _mpv.LoadMedia(pref.Url, _playingLicenseKey, _playingHeaders);
                ShowPlayerToast("Audio switched: " + dub.Name);

                _playingCaptions = await _api.GetCaptionsAsync(sid, dpath, _playingSeason, _playingEpisode);
                UpdatePlayerSubtitleButtonState();
            }
            catch (Exception ex)
            {
                _btnLanguage.Content = dub.Name + " ▾";
                ShowPlayerToast("Switch failed: " + ex.Message);
            }
        }

        private void OpenSubtitleMenu()
        {
            var opts = new List<PickerOpt>();
            string activeLbl = _selectedSubIdx == 0 ? "Off" : "";

            opts.Add(new PickerOpt
            {
                Left = "Off",
                Right = "",
                Action = delegate
                {
                    _selectedSubIdx = 0;
                    if (_mpv != null) _mpv.ClearSubtitles();
                    _btnSubtitle.Content = "CC Off ▾";
                    ShowPlayerToast("Subtitles: Off");
                }
            });

            for (int i = 0; i < _playingCaptions.Count; i++)
            {
                int idx = i + 1;
                var cap = _playingCaptions[i];
                if (_selectedSubIdx == idx) activeLbl = cap.Label;
                opts.Add(new PickerOpt
                {
                    Left = cap.Label,
                    Right = cap.Lang.ToUpper(),
                    Action = delegate
                    {
                        _selectedSubIdx = idx;
                        if (_mpv != null) _mpv.AddSubtitle(cap.Url);
                        _btnSubtitle.Content = "CC " + cap.Label + " ▾";
                        ShowPlayerToast("Subtitle: " + cap.Label);
                    }
                });
            }

            if (_mpv != null)
            {
                foreach (var tr in _mpv.GetTracks("sub"))
                {
                    var trCopy = tr;
                    string lbl = "Embedded: " + trCopy.Label;
                    opts.Add(new PickerOpt
                    {
                        Left = lbl,
                        Right = "Track",
                        Action = delegate
                        {
                            _selectedSubIdx = 100 + trCopy.Id;
                            _mpv.SetSubtitleTrack(trCopy.Id);
                            _btnSubtitle.Content = "CC " + trCopy.Label + " ▾";
                            ShowPlayerToast("Subtitle: " + trCopy.Label);
                        }
                    });
                }
            }

            ShowPlayerMenu(_btnSubtitle, "Subtitles / Captions", opts, activeLbl);
        }

        private void UpdatePlayerLanguageButtonState()
        {
            bool hasDubs = !_playingIsLive && _activeDetail != null && _activeDetail.Dubs != null && _activeDetail.Dubs.Count > 1;
            if (hasDubs)
            {
                string nm = _selectedDub != null ? _selectedDub.Name : "Language";
                _btnLanguage.Content = nm + " ▾";
                _btnLanguage.Visibility = Visibility.Visible;
            }
            else if (!_playingIsLive)
            {
                _btnLanguage.Content = "Audio ▾";
                _btnLanguage.Visibility = Visibility.Visible;
            }
            else
            {
                _btnLanguage.Visibility = Visibility.Collapsed;
            }
        }

        private void UpdatePlayerSubtitleButtonState()
        {
            _selectedSubIdx = 0;
            bool hasCaps = !_playingIsLive && _playingCaptions != null && _playingCaptions.Count > 0;
            _btnSubtitle.Content = "CC Subtitles ▾";
            _btnSubtitle.Visibility = (_playingIsLive && !hasCaps) ? Visibility.Collapsed : Visibility.Visible;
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
            _pendingSeekSeconds = 0;
            _playingResources = resources ?? new List<StreamResourceItem>();
            _playingSubjectId = subjectId ?? "";
            _playingDetailPath = detailPath ?? "";
            _playingSeason = se;
            _playingEpisode = ep;
            _playingIsSeries = isSeries;
            _playingIsLive = isLive;

            _playerTitleTxt.Text = title;
            _playerTagTxt.Text = isLive ? "● LIVE STREAM • Hardware Accelerated" : "HD STREAM • Hardware Accelerated";
            _btnNextEp.Visibility = isSeries ? Visibility.Visible : Visibility.Collapsed;

            StreamResourceItem activeRes = null;
            foreach (var r in _playingResources) { if (r.Url == url) { activeRes = r; break; } }
            if (_playingResources.Count > 1 && activeRes != null)
            {
                _btnQuality.Content = "⚙ " + activeRes.QualityLabel + " ▾";
                _btnQuality.Tag = activeRes.QualityLabel;
                _btnQuality.Visibility = Visibility.Visible;
            }
            else _btnQuality.Visibility = Visibility.Collapsed;

            UpdatePlayerLanguageButtonState();
            _playingCaptions = new List<CaptionTrackItem>();
            UpdatePlayerSubtitleButtonState();

            SetVideoSurfaceVisible(true);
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
                UpdatePlayerSubtitleButtonState();
            }
        }

        private void StartPlayerTimers()
        {
            if (_playerPollTimer != null) _playerPollTimer.Stop();
            _playerPollTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(250) };
            _playerPollTimer.Tick += delegate
            {
                if (_mpv == null || _playerOverlay.Visibility != Visibility.Visible) return;
                double pos = _mpv.GetTimePos();
                double dur = _mpv.GetDuration();
                double bufAhead = _mpv.GetBufferedAheadSeconds();
                bool isBuffering = _mpv.IsBuffering();
                int bufPct = _mpv.GetBufferingPercent();
                bool isPaused = _mpv.IsPaused();

                if (dur > 0 && _pendingSeekSeconds > 2)
                {
                    double target = Math.Min(dur - 1, _pendingSeekSeconds);
                    _pendingSeekSeconds = 0;
                    _mpv.SeekAbsolute(target);
                }

                _seekDuration = dur;
                _seekBufferedEnd = pos + bufAhead;
                if (dur > 0 && !_isSeekingDrag)
                {
                    _seekPos = Math.Min(dur, Math.Max(0, pos));
                    UpdateProgressBarVisual(_seekPos, dur, _seekBufferedEnd);
                }
                else if (dur <= 0)
                {
                    UpdateProgressBarVisual(0, 0, 0);
                }

                _playerTimeTxt.Text = string.Format("{0} / {1}", FmtSec(_isSeekingDrag ? _seekPos : pos), dur > 0 ? FmtSec(dur) : "LIVE");
                _btnPlayPause.Content = isPaused ? "▶ Play" : "⏸ Pause";

                string bufStr = bufAhead >= 1 ? string.Format("Buffer +{0}s", (int)Math.Round(bufAhead)) : "Buffering...";
                bool showCenterLoader = (!isPaused && (dur <= 0 || isBuffering));
                if (showCenterLoader)
                {
                    _playerTagTxt.Text = bufPct > 0
                        ? string.Format("LOADING / BUFFERING {0}%", bufPct)
                        : "LOADING VIDEO STREAM...";
                    if (_bufferPopup != null && IsActive && _sponsorOverlay.Visibility != Visibility.Visible)
                    {
                        _bufferPopupTxt.Text = bufPct > 0
                            ? string.Format("Buffering video... {0}%", bufPct)
                            : "Loading video stream...";
                        _bufferPopup.IsOpen = true;
                    }
                }
                else
                {
                    if (_bufferPopup != null && _bufferPopup.IsOpen) _bufferPopup.IsOpen = false;
                    if (isPaused) _playerTagTxt.Text = "⏸ PAUSED  •  " + bufStr;
                    else if (_playingIsLive) _playerTagTxt.Text = "● LIVE  •  " + bufStr;
                    else _playerTagTxt.Text = "▶ HD STREAM  •  " + bufStr;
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
                        if (_bufferPopup != null) _bufferPopup.IsOpen = false;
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

        private async void PlayNextEpisode()
        {
            if (_activeDetail == null) return;
            int nextEp = _playingEpisode + 1;
            var resources = await ResolveResourcesWithFallbackAsync(_activeDetail, _playingSeason, nextEp);
            if (resources.Count == 0) { MessageBox.Show("No next episode available.", "NXLY Stream"); return; }
            var pref = resources[0];
            foreach (var r in resources) { if (r.Resolution == 720) { pref = r; break; } }
            SaveWatchHistory(_activeDetail, _playingSeason, nextEp, true);
            LaunchNativePlayer(string.Format("{0} — S{1}E{2}", _activeDetail.Title, _playingSeason, nextEp),
                pref.Url, pref.ProxyUrl, "", null, resources, _playingSubjectId, _playingDetailPath, _playingSeason, nextEp, true, false);
        }

        private void TogglePausePlayer()
        {
            if (_mpv == null) return;
            bool paused = _mpv.TogglePause();
            _btnPlayPause.Content = paused ? "▶ Play" : "⏸ Pause";
            ShowPlayerToast(paused ? "⏸ Paused" : "▶ Playing");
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
            if (_bufferPopup != null) _bufferPopup.IsOpen = false;
            if (_playerMenuPopup != null) _playerMenuPopup.IsOpen = false;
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
