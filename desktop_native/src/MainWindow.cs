using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Forms.Integration;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace NxlyDesktop
{
    public partial class MainWindow : Window
    {
        [DllImport("dwmapi.dll", PreserveSig = true)]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private readonly bool _smokeTest;
        private readonly AppLocalState _state;
        private readonly ApiClient _api;

        private VipStatus _vipStatus = new VipStatus();
        private AdConfigData _adConfig = new AdConfigData();
        private DateTime _lastAdUnlockUtc = DateTime.MinValue;

        // Navigation Screens
        private Grid _rootGrid;
        private Grid _splashOverlay;
        private Grid _hubScreen;
        private Grid _moviesScreen;
        private Grid _eventsScreen;
        private Grid _tvScreen;
        private Grid _searchScreen;
        private Grid _downloadsScreen;
        private Grid _accountScreen;

        // Hub Elements
        private List<Border> _hubCards = new List<Border>();
        private List<Border> _hubOkPills = new List<Border>();
        private List<Border> _hubIconCircles = new List<Border>();
        private int _focusedHubIndex = 0;
        private TextBlock _clockText;
        private Button _hubVipBtn;
        private Button _hubDlBtn;

        // Movies Screen
        private StackPanel _moviesHomeStack;
        private WrapPanel _moviesExploreWrap;
        private ScrollViewer _moviesScroll;
        private StackPanel _moviesFilterPanel;
        private Button _btnFilterGenre;
        private Button _btnFilterYear;
        private Button _btnFilterSort;
        private string _filterGenre = "All";
        private string _filterYear = "All";
        private string _filterSort = "recommend";
        private Button _btnMoreMovies;
        private List<Button> _movieTabBtns = new List<Button>();
        private string _activeMoviesTab = "home";
        private bool _moviesLoaded = false;
        private int _explorePage = 1;

        // Sports Screen
        private WrapPanel _eventsWrap;
        private List<SportEventItem> _allSports = new List<SportEventItem>();
        private string _sportsFilter = "All";
        private List<Button> _sportsChips = new List<Button>();

        // Live TV Screen
        private WrapPanel _tvChannelsWrap;
        private WrapPanel _tvCatWrap;
        private TextBox _tvSearchBox;
        private TextBlock _tvCountBadge;
        private List<TvChannelItem> _allTv = new List<TvChannelItem>();
        private string _tvCategory = "All";

        // Search Screen
        private TextBox _searchBox;
        private WrapPanel _searchRecentWrap;
        private WrapPanel _searchResultsWrap;

        // Downloads & Account
        private StackPanel _downloadsStack;
        private TextBlock _accVipBadge;
        private TextBlock _accVipTitle;
        private TextBlock _accMyCode;
        private TextBlock _accRefCount;
        private TextBox _claimInput;
        private TextBlock _claimStatus;

        // Timers
        private DispatcherTimer _clockTimer;
        private DispatcherTimer _heartbeatTimer;
        private DispatcherTimer _configTimer;

        // Colors & Vector Icons
        private static Color Hex(string h) { return (Color)ColorConverter.ConvertFromString(h); }
        private static SolidColorBrush BrushHex(string h) { var b = new SolidColorBrush(Hex(h)); b.Freeze(); return b; }

        private static UIElement MakeSvgIcon(string pathData, string hexColor, double size)
        {
            var p = new System.Windows.Shapes.Path
            {
                Data = Geometry.Parse(pathData),
                Fill = BrushHex(hexColor),
                Stretch = Stretch.Uniform,
                Width = size,
                Height = size,
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center
            };
            return p;
        }

        public MainWindow(bool smokeTest = false)
        {
            _smokeTest = smokeTest;
            _state = StateStore.Load();
            _api = new ApiClient(_state.DeviceId);

            var wa = SystemParameters.WorkArea;
            Title = "NXLY Stream — PC Edition";
            Width = Math.Min(1200, Math.Max(860, wa.Width * 0.90));
            Height = Math.Min(720, Math.Max(560, wa.Height * 0.90));
            MinWidth = 840;
            MinHeight = 540;
            WindowStartupLocation = WindowStartupLocation.CenterScreen;
            Background = BrushHex("#04060C");
            Foreground = Brushes.White;
            FontFamily = new FontFamily("Segoe UI");

            SourceInitialized += delegate
            {
                try
                {
                    IntPtr hwnd = new WindowInteropHelper(this).Handle;
                    int dark = 1;
                    DwmSetWindowAttribute(hwnd, 20, ref dark, sizeof(int));
                }
                catch { }
            };

            BuildLayout();
            ApplyDarkScrollBarTheme();
            InitModalsAndPlayer();
            PreviewKeyDown += MainWindow_PreviewKeyDown;
            Deactivated += delegate { if (_bufferPopup != null) _bufferPopup.IsOpen = false; };
            Closing += delegate { CleanupPlayer(); };
            Loaded += MainWindow_Loaded;
        }

        private void ApplyDarkScrollBarTheme()
        {
            try
            {
                const string xaml = @"
<ResourceDictionary xmlns=""http://schemas.microsoft.com/winfx/2006/xaml/presentation""
                    xmlns:x=""http://schemas.microsoft.com/winfx/2006/xaml"">
    <Style TargetType=""{x:Type ScrollBar}"">
        <Setter Property=""Background"" Value=""Transparent""/>
        <Setter Property=""BorderThickness"" Value=""0""/>
        <Setter Property=""Width"" Value=""7""/>
        <Setter Property=""MinWidth"" Value=""7""/>
        <Setter Property=""Template"">
            <Setter.Value>
                <ControlTemplate TargetType=""{x:Type ScrollBar}"">
                    <Grid Background=""Transparent"" Margin=""1"">
                        <Track x:Name=""PART_Track"" IsDirectionReversed=""True"">
                            <Track.Thumb>
                                <Thumb>
                                    <Thumb.Template>
                                        <ControlTemplate TargetType=""{x:Type Thumb}"">
                                            <Border x:Name=""bd"" CornerRadius=""3.5"" Background=""#28FFFFFF""/>
                                            <ControlTemplate.Triggers>
                                                <Trigger Property=""IsMouseOver"" Value=""True"">
                                                    <Setter TargetName=""bd"" Property=""Background"" Value=""#8810B981""/>
                                                </Trigger>
                                                <Trigger Property=""IsDragging"" Value=""True"">
                                                    <Setter TargetName=""bd"" Property=""Background"" Value=""#10B981""/>
                                                </Trigger>
                                            </ControlTemplate.Triggers>
                                        </ControlTemplate>
                                    </Thumb.Template>
                                </Thumb>
                            </Track.Thumb>
                        </Track>
                    </Grid>
                    <ControlTemplate.Triggers>
                        <Trigger Property=""Orientation"" Value=""Horizontal"">
                            <Setter Property=""Width"" Value=""Auto""/>
                            <Setter Property=""MinWidth"" Value=""0""/>
                            <Setter Property=""Height"" Value=""6""/>
                            <Setter Property=""MinHeight"" Value=""6""/>
                            <Setter TargetName=""PART_Track"" Property=""IsDirectionReversed"" Value=""False""/>
                        </Trigger>
                    </ControlTemplate.Triggers>
                </ControlTemplate>
            </Setter.Value>
        </Setter>
    </Style>
</ResourceDictionary>";
                var rd = (ResourceDictionary)System.Windows.Markup.XamlReader.Parse(xaml);
                Resources.MergedDictionaries.Add(rd);
            }
            catch { }
        }

        private async void MainWindow_Loaded(object sender, RoutedEventArgs e)
        {
            // Fast 550ms splash fade
            var splashTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(550) };
            splashTimer.Tick += delegate
            {
                splashTimer.Stop();
                _splashOverlay.Visibility = Visibility.Collapsed;
            };
            splashTimer.Start();

            // Clock
            UpdateClock();
            _clockTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(15) };
            _clockTimer.Tick += delegate { UpdateClock(); };
            _clockTimer.Start();

            // Sync configs in background
            await SyncAllConfigsAsync();
            _api.SendHeartbeatFireAndForget("", "", false);

            _heartbeatTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(30) };
            _heartbeatTimer.Tick += delegate { SendCurrentHeartbeat(); };
            _heartbeatTimer.Start();

            _configTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(25) };
            _configTimer.Tick += async delegate { await SyncAllConfigsAsync(); };
            _configTimer.Start();

            if (_smokeTest)
            {
                await RunSmokeTestAndExitAsync();
            }
        }

        private async Task RunSmokeTestAndExitAsync()
        {
            try
            {
                var sections = await _api.GetHomeFeedAsync();
                await LoadMoviesHomeAsync();
                await LoadEventsAsync(false);
                await LoadTvAsync(false);
                if (_moviesHomeStack.Children.Count == 0 || (_moviesHomeStack.Children[0] is TextBlock && Convert.ToString(((TextBlock)_moviesHomeStack.Children[0]).Text).StartsWith("Error:")))
                    throw new Exception("MoviesHome UI error: " + (_moviesHomeStack.Children.Count > 0 ? ((TextBlock)_moviesHomeStack.Children[0]).Text : "empty"));
                var tv = _allTv;
                var narutoSearch = await _api.SearchCatalogAsync("Naruto Shippuden");
                int dubSwitchCount = 0;
                if (narutoSearch.Count > 0)
                {
                    var d0 = await _api.GetDetailAsync(narutoSearch[0].DetailPath, narutoSearch[0].SubjectId);
                    if (d0 != null && d0.Dubs.Count > 1)
                    {
                        var dDub = await _api.GetDetailAsync(d0.Dubs[1].DetailPath ?? "", d0.Dubs[1].SubjectId);
                        if (dDub != null) dubSwitchCount = 1;
                    }
                }
                var mpvTest = new MpvPlayer(_videoSurface.Handle);
                mpvTest.SetPaused(true);
                bool p1 = mpvTest.IsPaused();
                bool p2 = mpvTest.TogglePause();
                bool p3 = mpvTest.IsPaused();
                mpvTest.Dispose();
                if (!p1 || p2 || p3) throw new Exception(string.Format("Pause flag test failed: p1={0} p2={1} p3={2}", p1, p2, p3));
                string msg = string.Format("NATIVE_SMOKE_OK hubCards={0} sections={1} liveTv={2} dubSwitch={3} pauseToggle=OK refCode={4} mpv=OK deviceId={5}",
                    _hubCards.Count, sections.Count, tv.Count, dubSwitchCount, _vipStatus.ReferralCode, _state.DeviceId);
                File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "smoke_result.txt"), msg);
                Application.Current.Shutdown(0);
            }
            catch (Exception ex)
            {
                File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "smoke_result.txt"), "NATIVE_SMOKE_FAIL: " + ex.ToString());
                Application.Current.Shutdown(1);
            }
        }

        private async Task SyncAllConfigsAsync()
        {
            try { _vipStatus = await _api.SyncReferralAsync(); UpdateVipUi(); } catch { }
            try { _adConfig = await _api.GetAdConfigAsync(); } catch { }
            try
            {
                if (!_noticeShownOnce)
                {
                    var pop = await _api.GetPopupNoticeAsync();
                    if (pop != null && pop.Enabled && (!string.IsNullOrEmpty(pop.Title) || !string.IsNullOrEmpty(pop.Message)))
                    {
                        _noticeShownOnce = true;
                        ShowNoticePopup(pop);
                    }
                }
            }
            catch { }
        }

        private void UpdateClock()
        {
            if (_clockText != null) _clockText.Text = DateTime.Now.ToString("hh:mm tt");
        }

        private void SendCurrentHeartbeat()
        {
            bool watching = _playerOverlay != null && _playerOverlay.Visibility == Visibility.Visible;
            _api.SendHeartbeatFireAndForget(watching ? _playingTitle : "", watching ? _playingDetailPath : "", watching);
        }

        private void BuildLayout()
        {
            _rootGrid = new Grid { Background = BrushHex("#04060C") };

            _hubScreen = BuildHubScreen();
            _moviesScreen = BuildMoviesScreen();
            _eventsScreen = BuildEventsScreen();
            _tvScreen = BuildTvScreen();
            _searchScreen = BuildSearchScreen();
            _downloadsScreen = BuildDownloadsScreen();
            _accountScreen = BuildAccountScreen();

            _moviesScreen.Visibility = Visibility.Collapsed;
            _eventsScreen.Visibility = Visibility.Collapsed;
            _tvScreen.Visibility = Visibility.Collapsed;
            _searchScreen.Visibility = Visibility.Collapsed;
            _downloadsScreen.Visibility = Visibility.Collapsed;
            _accountScreen.Visibility = Visibility.Collapsed;

            _rootGrid.Children.Add(_hubScreen);
            _rootGrid.Children.Add(_moviesScreen);
            _rootGrid.Children.Add(_eventsScreen);
            _rootGrid.Children.Add(_tvScreen);
            _rootGrid.Children.Add(_searchScreen);
            _rootGrid.Children.Add(_downloadsScreen);
            _rootGrid.Children.Add(_accountScreen);

            _splashOverlay = BuildSplashOverlay();
            _rootGrid.Children.Add(_splashOverlay);

            Content = _rootGrid;
        }

        private Grid BuildSplashOverlay()
        {
            var g = new Grid
            {
                Background = new RadialGradientBrush(Hex("#0F231D"), Hex("#030509"))
            };
            var stack = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            var circle = new Border
            {
                Width = 112, Height = 112, CornerRadius = new CornerRadius(56),
                BorderBrush = BrushHex("#10B981"), BorderThickness = new Thickness(2.5),
                Background = BrushHex("#1A10B981"),
                HorizontalAlignment = HorizontalAlignment.Center,
                Child = new TextBlock { Text = "▶", FontSize = 44, Foreground = BrushHex("#10B981"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(6, 0, 0, 0) }
            };
            stack.Children.Add(circle);
            stack.Children.Add(new TextBlock { Text = "NXLY STREAM", FontSize = 30, FontWeight = FontWeights.Black, Foreground = Brushes.White, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 20, 0, 6) });
            stack.Children.Add(new TextBlock { Text = "Windows 10 & 11 Edition • 4K & Ultra HD", FontSize = 13.5, FontWeight = FontWeights.SemiBold, Foreground = BrushHex("#10B981"), HorizontalAlignment = HorizontalAlignment.Center });
            g.Children.Add(stack);
            return g;
        }

        // ── 1. ANDROID TV HUB (Exact TvPortalScreen.kt Layout) ───────────────
        private Grid BuildHubScreen()
        {
            var g = new Grid
            {
                Background = new LinearGradientBrush(Hex("#090D1A"), Hex("#020306"), 90)
            };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });

            // Top Bar
            var topBar = new DockPanel { Margin = new Thickness(44, 26, 44, 10) };
            var leftBrand = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(leftBrand, Dock.Left);

            var logoBox = new Border
            {
                Width = 36, Height = 36, CornerRadius = new CornerRadius(10),
                Background = new LinearGradientBrush(Hex("#10B981"), Hex("#06B6D4"), 45),
                Child = new TextBlock { Text = "▶", Foreground = BrushHex("#022C22"), FontSize = 17, FontWeight = FontWeights.Black, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2, 0, 0, 0) }
            };
            leftBrand.Children.Add(logoBox);
            leftBrand.Children.Add(new TextBlock { Text = "NXLY STREAM", FontSize = 20, FontWeight = FontWeights.Black, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(12, 0, 10, 0) });
            leftBrand.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(6),
                Background = BrushHex("#3310B981"), BorderBrush = BrushHex("#8010B981"), BorderThickness = new Thickness(1),
                Padding = new Thickness(8, 3, 8, 3), VerticalAlignment = VerticalAlignment.Center,
                Child = new TextBlock { Text = "DESKTOP EDITION", Foreground = BrushHex("#10B981"), FontSize = 11, FontWeight = FontWeights.Bold }
            });
            topBar.Children.Add(leftBrand);

            var rightActions = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Right };
            DockPanel.SetDock(rightActions, Dock.Right);

            var searchBtn = MakeDarkButton("Search", delegate { OpenScreen(_searchScreen); });
            searchBtn.Margin = new Thickness(0, 0, 8, 0);
            rightActions.Children.Add(searchBtn);

            _hubDlBtn = MakeDarkButton("↓ Downloads", delegate { RefreshDownloadsUi(); OpenScreen(_downloadsScreen); });
            _hubDlBtn.Margin = new Thickness(0, 0, 8, 0);
            rightActions.Children.Add(_hubDlBtn);

            _hubVipBtn = MakeDarkButton("★ Free VIP", delegate { OpenScreen(_accountScreen); });
            _hubVipBtn.Foreground = BrushHex("#FFD700");
            _hubVipBtn.BorderBrush = BrushHex("#66FFD700");
            _hubVipBtn.Margin = new Thickness(0, 0, 14, 0);
            rightActions.Children.Add(_hubVipBtn);

            _clockText = new TextBlock { Text = "12:00 PM", FontSize = 15, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8"), VerticalAlignment = VerticalAlignment.Center };
            rightActions.Children.Add(_clockText);
            topBar.Children.Add(rightActions);

            Grid.SetRow(topBar, 0);
            g.Children.Add(topBar);

            // Center Content: 3 Massive Android TV Cards
            var centerStack = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(44, 0, 44, 0) };
            centerStack.Children.Add(new TextBlock { Text = "Select What You Want to Watch", FontSize = 26, FontWeight = FontWeights.Bold, HorizontalAlignment = HorizontalAlignment.Center });
            centerStack.Children.Add(new TextBlock { Text = "Navigate with ◀ / ▶ or Mouse and press Enter", FontSize = 14, Foreground = BrushHex("#64748B"), HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 6, 0, 28) });

            var tilesGrid = new Grid { MaxWidth = 1140 };
            tilesGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            tilesGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(20) });
            tilesGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            tilesGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(20) });
            tilesGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            const string svgFilm = "M18,4L20,8H17L15,4H13L15,8H12L10,4H8L10,8H7L5,4H4C2.9,4 2,4.9 2,6V18C2,19.1 2.9,20 4,20H20C21.1,20 22,19.1 22,18V4H18Z";
            const string svgTrophy = "M19,5H17V3H7V5H5C3.9,5 3,5.9 3,7V8C3,10.55 4.92,12.63 7.39,12.94C8.02,14.44 9.37,15.57 11,15.9V19H7V21H17V19H13V15.9C14.63,15.57 15.98,14.44 16.61,12.94C19.08,12.63 21,10.55 21,8V7C21,5.9 20.1,5 19,5ZM5,8V7H7V10.82C5.84,10.4 5,9.3 5,8ZM19,8C19,9.3 18.16,10.4 17,10.82V7H19V8Z";
            const string svgTv = "M21,3H3C1.9,3 1,3.9 1,5V17C1,18.1 1.9,19 3,19H8V21H16V19H21C22.1,19 23,18.1 23,17V5C23,3.9 22.1,3 21,3ZM21,17H3V5H21V17Z";

            var c0 = CreateTvHubCard(0, "Movies & Series", "Thousands of HD Movies, Hollywood, Bollywood & Dubbed Cinema", "CINEMA & SERIES", "#3B82F6", svgFilm, "#1E3A8A", "#0F172A", false, delegate { OpenMoviesBrowser(); });
            Grid.SetColumn(c0, 0);
            tilesGrid.Children.Add(c0);

            var c1 = CreateTvHubCard(1, "Live Events", "Live Cricket, Football & Global Sports Streaming", "LIVE SPORTS", "#EF4444", svgTrophy, "#7F1D1D", "#1A0A0A", true, delegate { OpenEventsScreen(); });
            Grid.SetColumn(c1, 2);
            tilesGrid.Children.Add(c1);

            var c2 = CreateTvHubCard(2, "Live TV", "All Local & International News, Sports & Entertainment", "LIVE NOW", "#10B981", svgTv, "#064E3B", "#09141D", true, delegate { OpenLiveTvScreen(); });
            Grid.SetColumn(c2, 4);
            tilesGrid.Children.Add(c2);

            centerStack.Children.Add(tilesGrid);
            Grid.SetRow(centerStack, 1);
            g.Children.Add(centerStack);

            // Bottom Remote Key Hints
            var hints = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 24) };
            hints.Children.Add(MakeKeyHint("◄ ►", "Select"));
            hints.Children.Add(MakeKeyHint("ENTER", "Open"));
            hints.Children.Add(MakeKeyHint("ESC", "Back"));
            hints.Children.Add(MakeKeyHint("CTRL+K", "Search"));
            Grid.SetRow(hints, 2);
            g.Children.Add(hints);

            SetHubFocus(0);
            return g;
        }

        private Border CreateTvHubCard(int index, string title, string subtitle, string badge, string badgeHex, string svgPath, string gradTopHex, string gradBotHex, bool isLive, Action onClick)
        {
            var card = new Border
            {
                Height = 245,
                CornerRadius = new CornerRadius(20),
                Padding = new Thickness(24),
                BorderThickness = new Thickness(1.5),
                BorderBrush = BrushHex("#14FFFFFF"),
                Background = new LinearGradientBrush(Hex("#73" + gradTopHex.TrimStart('#')), Hex("#0B101D"), 90),
                Cursor = Cursors.Hand,
                RenderTransformOrigin = new Point(0.5, 0.5),
                RenderTransform = new ScaleTransform(1.0, 1.0),
                Tag = new string[] { gradTopHex, gradBotHex }
            };

            var root = new DockPanel();

            // Header row
            var top = new DockPanel();
            DockPanel.SetDock(top, Dock.Top);

            var badgeStack = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            if (isLive)
            {
                badgeStack.Children.Add(new Border { Width = 7, Height = 7, CornerRadius = new CornerRadius(3.5), Background = BrushHex(badgeHex), Margin = new Thickness(0, 0, 6, 0) });
            }
            badgeStack.Children.Add(new TextBlock { Text = badge, Foreground = BrushHex(badgeHex), FontSize = 11, FontWeight = FontWeights.Bold });
            var badgeBorder = new Border
            {
                CornerRadius = new CornerRadius(6),
                Background = BrushHex("#33" + badgeHex.TrimStart('#')),
                BorderBrush = BrushHex("#80" + badgeHex.TrimStart('#')),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(10, 4, 10, 4),
                VerticalAlignment = VerticalAlignment.Center,
                Child = badgeStack
            };
            DockPanel.SetDock(badgeBorder, Dock.Left);
            top.Children.Add(badgeBorder);

            var iconCircle = new Border
            {
                Width = 44, Height = 44, CornerRadius = new CornerRadius(12),
                Background = BrushHex("#14FFFFFF"),
                HorizontalAlignment = HorizontalAlignment.Right,
                Child = MakeSvgIcon(svgPath, "#FFFFFF", 20)
            };
            DockPanel.SetDock(iconCircle, Dock.Right);
            top.Children.Add(iconCircle);
            root.Children.Add(top);

            // Bottom content
            var bot = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom };
            DockPanel.SetDock(bot, Dock.Bottom);
            bot.Children.Add(new TextBlock { Text = title, FontSize = 24, FontWeight = FontWeights.Bold, Foreground = Brushes.White });
            bot.Children.Add(new TextBlock { Text = subtitle, FontSize = 13, Foreground = BrushHex("#94A3B8"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 12) });

            var okPill = new Border
            {
                CornerRadius = new CornerRadius(8),
                Background = BrushHex("#10B981"),
                Padding = new Thickness(12, 6, 12, 6),
                HorizontalAlignment = HorizontalAlignment.Left,
                Visibility = Visibility.Hidden,
                Child = new TextBlock { Text = "▶ Click or Press Enter", FontSize = 12, FontWeight = FontWeights.Bold, Foreground = BrushHex("#022C22") }
            };
            bot.Children.Add(okPill);
            root.Children.Add(bot);

            card.Child = root;
            card.MouseEnter += delegate { SetHubFocus(index); };
            card.MouseLeftButtonUp += delegate { onClick(); };

            _hubCards.Add(card);
            _hubOkPills.Add(okPill);
            _hubIconCircles.Add(iconCircle);
            return card;
        }

        private void SetHubFocus(int idx)
        {
            _focusedHubIndex = idx;
            for (int i = 0; i < _hubCards.Count; i++)
            {
                bool active = (i == idx);
                var card = _hubCards[i];
                var grads = (string[])card.Tag;
                var scale = (ScaleTransform)card.RenderTransform;
                scale.ScaleX = active ? 1.04 : 1.0;
                scale.ScaleY = active ? 1.04 : 1.0;
                card.BorderThickness = new Thickness(active ? 3.0 : 1.5);
                card.BorderBrush = active ? BrushHex("#10B981") : BrushHex("#14FFFFFF");
                card.Background = new LinearGradientBrush(
                    Hex((active ? "#F0" : "#73") + grads[0].TrimStart('#')),
                    Hex(active ? grads[1] : "#0B101D"), 90);
                _hubOkPills[i].Visibility = active ? Visibility.Visible : Visibility.Hidden;
                _hubIconCircles[i].Background = active ? BrushHex("#10B981") : BrushHex("#14FFFFFF");
            }
        }

        private StackPanel MakeKeyHint(string key, string desc)
        {
            var s = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(10, 0, 10, 0), VerticalAlignment = VerticalAlignment.Center };
            s.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(6),
                Background = BrushHex("#1FFFFFFF"), BorderBrush = BrushHex("#33FFFFFF"), BorderThickness = new Thickness(1),
                Padding = new Thickness(8, 2, 8, 2),
                Child = new TextBlock { Text = key, FontSize = 11, FontWeight = FontWeights.Bold, Foreground = Brushes.White }
            });
            s.Children.Add(new TextBlock { Text = desc, FontSize = 12, Foreground = BrushHex("#64748B"), Margin = new Thickness(6, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center });
            return s;
        }

        // ── 2. MOVIES & SERIES SCREEN ────────────────────────────────────────
        private Grid BuildMoviesScreen()
        {
            var g = new Grid { Background = BrushHex("#04060C") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

            var rightTabs = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            string[] tabs = new string[] { "home:Trending Home", "1:Movies", "2:TV Series", "7:Anime" };
            foreach (string t in tabs)
            {
                string[] parts = t.Split(':');
                string key = parts[0];
                string lbl = parts[1];
                var btn = MakeTabPill(lbl, key == "home");
                btn.Margin = new Thickness(0, 0, 8, 0);
                btn.Tag = key;
                btn.Click += delegate { SwitchMoviesTab(key); };
                _movieTabBtns.Add(btn);
                rightTabs.Children.Add(btn);
            }
            var srch = MakeDarkButton("Search", delegate { OpenScreen(_searchScreen); });
            srch.Margin = new Thickness(4, 0, 0, 0);
            rightTabs.Children.Add(srch);

            var hdr = MakeSubHeader("CINEMA & SERIES", "HD Movies, Web Series & Dubbed Content", rightTabs);
            g.Children.Add(hdr);

            var bodyStack = new StackPanel();
            _moviesFilterPanel = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 16), Visibility = Visibility.Collapsed };

            _btnFilterGenre = MakeDarkButton("Genre: All ▾", delegate
            {
                ShowFilterPopup(_btnFilterGenre, "Select Genre",
                    new string[] { "All", "Action", "Adventure", "Animation", "Comedy", "Crime", "Drama", "Horror", "Romance", "Sci-Fi", "Thriller" },
                    _filterGenre, async delegate(string val) { _filterGenre = val; _btnFilterGenre.Content = "Genre: " + val + " ▾"; await LoadExploreGridAsync(true); });
            });
            _btnFilterGenre.Margin = new Thickness(0, 0, 8, 0);

            _btnFilterYear = MakeDarkButton("Year: All ▾", delegate
            {
                ShowFilterPopup(_btnFilterYear, "Release Year",
                    new string[] { "All", "2026", "2025", "2024", "2023", "2022" },
                    _filterYear, async delegate(string val) { _filterYear = val; _btnFilterYear.Content = "Year: " + val + " ▾"; await LoadExploreGridAsync(true); });
            });
            _btnFilterYear.Margin = new Thickness(0, 0, 8, 0);

            _btnFilterSort = MakeDarkButton("Sort: recommend ▾", delegate
            {
                ShowFilterPopup(_btnFilterSort, "Sort By",
                    new string[] { "recommend", "hottest", "latest", "rating" },
                    _filterSort, async delegate(string val) { _filterSort = val; _btnFilterSort.Content = "Sort: " + val + " ▾"; await LoadExploreGridAsync(true); });
            });

            _moviesFilterPanel.Children.Add(_btnFilterGenre);
            _moviesFilterPanel.Children.Add(_btnFilterYear);
            _moviesFilterPanel.Children.Add(_btnFilterSort);
            bodyStack.Children.Add(_moviesFilterPanel);

            _moviesHomeStack = new StackPanel();
            bodyStack.Children.Add(_moviesHomeStack);

            _moviesExploreWrap = new WrapPanel { Visibility = Visibility.Collapsed };
            bodyStack.Children.Add(_moviesExploreWrap);

            _btnMoreMovies = MakeDarkButton("Load More", async delegate { await LoadExploreGridAsync(false); });
            _btnMoreMovies.Visibility = Visibility.Collapsed;
            _btnMoreMovies.HorizontalAlignment = HorizontalAlignment.Center;
            _btnMoreMovies.Margin = new Thickness(0, 14, 0, 14);
            bodyStack.Children.Add(_btnMoreMovies);

            _moviesScroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(28, 18, 28, 28), Content = bodyStack };
            Grid.SetRow(_moviesScroll, 1);
            g.Children.Add(_moviesScroll);
            return g;
        }

        private async void OpenMoviesBrowser()
        {
            OpenScreen(_moviesScreen);
            if (!_moviesLoaded) await LoadMoviesHomeAsync();
        }

        private async void SwitchMoviesTab(string tab)
        {
            _activeMoviesTab = tab;
            foreach (var b in _movieTabBtns) StyleTabPill(b, (string)b.Tag == tab);
            bool isHome = (tab == "home");
            _moviesHomeStack.Visibility = isHome ? Visibility.Visible : Visibility.Collapsed;
            _moviesFilterPanel.Visibility = isHome ? Visibility.Collapsed : Visibility.Visible;
            _moviesExploreWrap.Visibility = isHome ? Visibility.Collapsed : Visibility.Visible;
            _btnMoreMovies.Visibility = Visibility.Collapsed;
            if (isHome) { if (!_moviesLoaded) await LoadMoviesHomeAsync(); }
            else await LoadExploreGridAsync(true);
        }

        private async Task LoadMoviesHomeAsync()
        {
            _moviesHomeStack.Children.Clear();
            _moviesHomeStack.Children.Add(new TextBlock { Text = "Loading catalog...", Foreground = BrushHex("#64748B"), Margin = new Thickness(0, 20, 0, 0) });
            try
            {
                var sections = await _api.GetHomeFeedAsync();
                _moviesLoaded = true;
                _moviesHomeStack.Children.Clear();

                var spotlight = BuildHeroSpotlight(sections);
                if (spotlight != null) _moviesHomeStack.Children.Add(spotlight);

                if (_state.WatchHistory.Count > 0)
                {
                    var histItems = new List<MediaItem>();
                    foreach (var h in _state.WatchHistory)
                    {
                        histItems.Add(new MediaItem
                        {
                            SubjectId = h.SubjectId, DetailPath = h.DetailPath, Title = h.Title, CoverUrl = h.CoverUrl,
                            Rating = h.IsSeries ? ("S" + h.SeasonNum + "E" + h.EpisodeNum) : "Resume",
                            Year = "History", SubjectType = h.IsSeries ? 2 : 1
                        });
                    }
                    _moviesHomeStack.Children.Add(BuildCarouselRow("Continue Watching", histItems));
                }

                int maxSec = Math.Min(10, sections.Count);
                for (int i = 0; i < maxSec; i++)
                {
                    _moviesHomeStack.Children.Add(BuildCarouselRow(sections[i].Title, sections[i].Subjects));
                }
            }
            catch (Exception ex)
            {
                _moviesHomeStack.Children.Clear();
                _moviesHomeStack.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444") });
            }
        }

        private void ShowFilterPopup(UIElement target, string title, string[] options, string current, Action<string> onPick)
        {
            var opts = new List<PickerOpt>();
            foreach (string op in options)
            {
                string val = op;
                opts.Add(new PickerOpt { Left = val, Right = "", Action = delegate { onPick(val); } });
            }
            ShowPlayerMenu(target, title, opts, current);
        }

        private Border BuildHeroSpotlight(List<HomeSectionItem> sections)
        {
            var pool = new List<MediaItem>();
            foreach (var sec in sections)
            {
                foreach (var it in sec.Subjects)
                {
                    if (!string.IsNullOrEmpty(it.CoverUrl) && pool.Count < 6 && !pool.Exists(x => x.SubjectId == it.SubjectId))
                        pool.Add(it);
                }
                if (pool.Count >= 6) break;
            }
            if (pool.Count == 0) return null;

            int curIdx = 0;
            var heroCard = new Border
            {
                Height = 278,
                CornerRadius = new CornerRadius(16),
                Margin = new Thickness(0, 0, 0, 24),
                BorderBrush = BrushHex("#28FFFFFF"),
                BorderThickness = new Thickness(1),
                Background = BrushHex("#080D19")
            };

            var root = new Grid();
            ImageLoader.ApplyRoundedClip(root, 15);

            // Atmospheric faded ambient backdrop + dark cinema vignette
            var bgImg = new Image { Stretch = Stretch.UniformToFill, Opacity = 0.24 };
            root.Children.Add(bgImg);
            var vignette = new Border
            {
                Background = new LinearGradientBrush(
                    new GradientStopCollection
                    {
                        new GradientStop(Hex("#FA060A14"), 0.0),
                        new GradientStop(Hex("#CC0A1121"), 0.55),
                        new GradientStop(Hex("#EA060A14"), 1.0)
                    }, 0)
            };
            root.Children.Add(vignette);

            var g = new Grid { Margin = new Thickness(28, 22, 28, 22) };
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(24) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(168) });

            var left = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            var badgeRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
            badgeRow.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(5), Background = BrushHex("#3010B981"), BorderBrush = BrushHex("#8010B981"), BorderThickness = new Thickness(1),
                Padding = new Thickness(9, 3, 9, 3), Margin = new Thickness(0, 0, 10, 0),
                Child = new TextBlock { Text = "FEATURED SPOTLIGHT", FontSize = 10.5, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981") }
            });
            var metaTxt = new TextBlock { Text = "", FontSize = 12, FontWeight = FontWeights.Bold, Foreground = BrushHex("#FFD700"), VerticalAlignment = VerticalAlignment.Center };
            badgeRow.Children.Add(metaTxt);
            left.Children.Add(badgeRow);

            var titleTxt = new TextBlock { Text = "", FontSize = 27, FontWeight = FontWeights.Black, TextWrapping = TextWrapping.Wrap, MaxHeight = 76, TextTrimming = TextTrimming.CharacterEllipsis };
            left.Children.Add(titleTxt);

            var subTxt = new TextBlock { Text = "Ultra HD stream with multi-language dubbing & custom subtitle support.", FontSize = 13, Foreground = BrushHex("#CBD5E1"), Margin = new Thickness(0, 8, 0, 16) };
            left.Children.Add(subTxt);

            var btnRow = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            var watchBtn = MakeGreenButton("▶  Watch Now", delegate { OpenDetailsModal(pool[curIdx].DetailPath, pool[curIdx].SubjectId); });
            watchBtn.Padding = new Thickness(20, 10, 20, 10);
            watchBtn.Margin = new Thickness(0, 0, 12, 0);
            btnRow.Children.Add(watchBtn);

            var prevBtn = MakeDarkButton("◀", null);
            prevBtn.Padding = new Thickness(11, 9, 11, 9);
            prevBtn.Margin = new Thickness(0, 0, 6, 0);
            var nextBtn = MakeDarkButton("▶", null);
            nextBtn.Padding = new Thickness(11, 9, 11, 9);
            nextBtn.Margin = new Thickness(0, 0, 12, 0);
            btnRow.Children.Add(prevBtn);
            btnRow.Children.Add(nextBtn);

            var dotsPanel = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            var dots = new List<Border>();
            for (int i = 0; i < pool.Count; i++)
            {
                var d = new Border { Width = 8, Height = 8, CornerRadius = new CornerRadius(4), Background = BrushHex("#38FFFFFF"), Margin = new Thickness(0, 0, 6, 0) };
                dots.Add(d);
                dotsPanel.Children.Add(d);
            }
            btnRow.Children.Add(dotsPanel);
            left.Children.Add(btnRow);

            Grid.SetColumn(left, 0);
            g.Children.Add(left);

            var posterBox = new Border
            {
                Width = 160, Height = 230, CornerRadius = new CornerRadius(12),
                Background = BrushHex("#0E1526"), BorderBrush = BrushHex("#4410B981"), BorderThickness = new Thickness(1.5),
                Cursor = Cursors.Hand
            };
            var posterGrid = new Grid();
            ImageLoader.ApplyRoundedClip(posterGrid, 11);
            var posterImg = new Image { Stretch = Stretch.UniformToFill };
            posterGrid.Children.Add(posterImg);
            posterBox.Child = posterGrid;
            posterBox.MouseLeftButtonUp += delegate { OpenDetailsModal(pool[curIdx].DetailPath, pool[curIdx].SubjectId); };
            Grid.SetColumn(posterBox, 2);
            g.Children.Add(posterBox);
            root.Children.Add(g);

            Action renderSlide = delegate
            {
                var item = pool[curIdx];
                titleTxt.Text = item.Title;
                metaTxt.Text = string.Format("★ {0}   •   {1}   •   {2}", item.Rating, item.Year, item.SubjectType == 2 ? "Series" : "Movie");
                for (int i = 0; i < dots.Count; i++)
                {
                    dots[i].Width = (i == curIdx) ? 20 : 8;
                    dots[i].Background = (i == curIdx) ? BrushHex("#10B981") : BrushHex("#38FFFFFF");
                }
                ImageLoader.Load(bgImg, item.CoverUrl, 120);
                ImageLoader.Load(posterImg, item.CoverUrl, 220);
            };
            prevBtn.Click += delegate { curIdx = (curIdx - 1 + pool.Count) % pool.Count; renderSlide(); };
            nextBtn.Click += delegate { curIdx = (curIdx + 1) % pool.Count; renderSlide(); };
            renderSlide();

            var autoTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(6) };
            autoTimer.Tick += delegate
            {
                if (_moviesScreen.Visibility == Visibility.Visible && _activeMoviesTab == "home" && _detailsOverlay.Visibility != Visibility.Visible)
                {
                    curIdx = (curIdx + 1) % pool.Count;
                    renderSlide();
                }
            };
            autoTimer.Start();

            heroCard.Child = root;
            return heroCard;
        }

        private StackPanel BuildCarouselRow(string title, List<MediaItem> items)
        {
            var sec = new StackPanel { Margin = new Thickness(0, 0, 0, 24) };
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            int count = Math.Min(16, items.Count);
            for (int i = 0; i < count; i++) row.Children.Add(BuildMediaCard(items[i]));

            var hScroll = new ScrollViewer
            {
                HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
                VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
                Padding = new Thickness(0, 0, 0, 6),
                Content = row
            };

            // IMPORTANT: Nested ScrollViewer steals MouseWheel; forward vertical wheel directly to _moviesScroll!
            hScroll.PreviewMouseWheel += delegate(object s, MouseWheelEventArgs e)
            {
                if ((Keyboard.Modifiers & ModifierKeys.Shift) == ModifierKeys.Shift)
                {
                    hScroll.ScrollToHorizontalOffset(hScroll.HorizontalOffset - e.Delta);
                    e.Handled = true;
                }
                else if (_moviesScroll != null)
                {
                    _moviesScroll.ScrollToVerticalOffset(_moviesScroll.VerticalOffset - e.Delta * 0.75);
                    e.Handled = true;
                }
            };

            var hdrDp = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
            var navBtns = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(navBtns, Dock.Right);
            var btnPrev = MakeDarkButton("◀", delegate { hScroll.ScrollToHorizontalOffset(Math.Max(0, hScroll.HorizontalOffset - 480)); });
            btnPrev.Padding = new Thickness(9, 4, 9, 4);
            btnPrev.Margin = new Thickness(0, 0, 6, 0);
            var btnNext = MakeDarkButton("▶", delegate { hScroll.ScrollToHorizontalOffset(hScroll.HorizontalOffset + 480); });
            btnNext.Padding = new Thickness(9, 4, 9, 4);
            navBtns.Children.Add(btnPrev);
            navBtns.Children.Add(btnNext);
            hdrDp.Children.Add(navBtns);
            hdrDp.Children.Add(new TextBlock { Text = title, FontSize = 17, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center });

            sec.Children.Add(hdrDp);
            sec.Children.Add(hScroll);
            return sec;
        }

        private async Task LoadExploreGridAsync(bool reset)
        {
            if (reset)
            {
                _explorePage = 1;
                _moviesExploreWrap.Children.Clear();
            }
            int typeVal;
            int.TryParse(_activeMoviesTab, out typeVal);
            if (typeVal == 0) typeVal = 1;
            try
            {
                var items = await _api.FilterCatalogAsync(_explorePage, typeVal, _filterGenre, _filterYear, _filterSort);
                foreach (var it in items) _moviesExploreWrap.Children.Add(BuildMediaCard(it));
                _explorePage++;
                _btnMoreMovies.Visibility = items.Count >= 18 ? Visibility.Visible : Visibility.Collapsed;
            }
            catch { }
        }

        private Border BuildMediaCard(MediaItem item)
        {
            var card = new Border
            {
                Width = 166,
                CornerRadius = new CornerRadius(12),
                Background = BrushHex("#0D1322"),
                BorderBrush = BrushHex("#1AFFFFFF"),
                BorderThickness = new Thickness(1.5),
                Margin = new Thickness(0, 4, 14, 12),
                Cursor = Cursors.Hand,
                RenderTransformOrigin = new Point(0.5, 0.5),
                RenderTransform = new ScaleTransform(1.0, 1.0)
            };
            var stack = new StackPanel();
            var imgGrid = new Grid { Height = 232, Background = BrushHex("#131C31") };
            ImageLoader.ApplyRoundedClip(imgGrid, 10);

            var phTxt = new TextBlock
            {
                Text = item.Title,
                FontSize = 12,
                FontWeight = FontWeights.Bold,
                Foreground = BrushHex("#64748B"),
                TextWrapping = TextWrapping.Wrap,
                TextAlignment = TextAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(12)
            };
            imgGrid.Children.Add(phTxt);

            var img = new Image { Stretch = Stretch.UniformToFill };
            ImageLoader.Load(img, item.CoverUrl, 210, phTxt);
            imgGrid.Children.Add(img);

            // Bottom dark vignette inside poster for smooth transition
            imgGrid.Children.Add(new Border
            {
                Height = 54,
                VerticalAlignment = VerticalAlignment.Bottom,
                Background = new LinearGradientBrush(Colors.Transparent, Hex("#D90D1322"), 90)
            });

            // Top-left Type badge
            bool isSeries = (item.SubjectType == 2);
            imgGrid.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(5),
                Background = isSeries ? BrushHex("#CC059669") : BrushHex("#CC1D4ED8"),
                Padding = new Thickness(6, 2, 6, 2),
                HorizontalAlignment = HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(7),
                Child = new TextBlock { Text = isSeries ? "SERIES" : "MOVIE", FontSize = 9.5, FontWeight = FontWeights.Black, Foreground = Brushes.White }
            });

            // Top-right Rating pill
            imgGrid.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(5), Background = BrushHex("#E6060913"),
                BorderBrush = BrushHex("#55FFD700"), BorderThickness = new Thickness(1),
                Padding = new Thickness(6, 2, 6, 2), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(7),
                Child = new TextBlock { Text = "★ " + item.Rating, FontSize = 10, FontWeight = FontWeights.Bold, Foreground = BrushHex("#FFD700") }
            });
            stack.Children.Add(imgGrid);

            var meta = new StackPanel { Margin = new Thickness(10, 8, 10, 10) };
            meta.Children.Add(new TextBlock { Text = item.Title, FontSize = 12.5, FontWeight = FontWeights.Bold, TextTrimming = TextTrimming.CharacterEllipsis });
            meta.Children.Add(new TextBlock { Text = item.Year + "  •  " + (isSeries ? "Series" : "Movie"), FontSize = 11, Foreground = BrushHex("#94A3B8"), Margin = new Thickness(0, 2, 0, 0) });
            stack.Children.Add(meta);
            card.Child = stack;

            card.MouseEnter += delegate
            {
                var sc = (ScaleTransform)card.RenderTransform;
                sc.ScaleX = 1.03; sc.ScaleY = 1.03;
                card.BorderBrush = BrushHex("#10B981");
                card.Background = BrushHex("#141F38");
            };
            card.MouseLeave += delegate
            {
                var sc = (ScaleTransform)card.RenderTransform;
                sc.ScaleX = 1.0; sc.ScaleY = 1.0;
                card.BorderBrush = BrushHex("#1AFFFFFF");
                card.Background = BrushHex("#0D1322");
            };
            card.MouseLeftButtonUp += delegate { OpenDetailsModal(item.DetailPath, item.SubjectId); };
            return card;
        }

        // ── 3. LIVE EVENTS SCREEN ────────────────────────────────────────────
        private Grid BuildEventsScreen()
        {
            var g = new Grid { Background = BrushHex("#020408") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

            var right = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            string[] filters = new string[] { "All", "Live Now", "Cricket", "Football" };
            foreach (string f in filters)
            {
                string flt = f;
                var b = MakeTabPill(f, f == "All");
                b.Margin = new Thickness(0, 0, 8, 0);
                b.Tag = flt;
                b.Click += delegate { _sportsFilter = flt; RenderEventsGrid(); };
                _sportsChips.Add(b);
                right.Children.Add(b);
            }
            var refBtn = MakeDarkButton("↻ Refresh", async delegate { await LoadEventsAsync(true); });
            refBtn.Margin = new Thickness(4, 0, 0, 0);
            right.Children.Add(refBtn);

            g.Children.Add(MakeSubHeader("LIVE & UPCOMING EVENTS", "Live Cricket, Football & Global Sports Streaming", right));

            _eventsWrap = new WrapPanel();
            var scroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(28, 18, 28, 28), Content = _eventsWrap };
            Grid.SetRow(scroll, 1);
            g.Children.Add(scroll);
            return g;
        }

        private async void OpenEventsScreen()
        {
            OpenScreen(_eventsScreen);
            if (_allSports.Count == 0) await LoadEventsAsync(false);
        }

        private async Task LoadEventsAsync(bool force)
        {
            _eventsWrap.Children.Clear();
            _eventsWrap.Children.Add(new TextBlock { Text = "Loading live sports matches...", Foreground = BrushHex("#94A3B8") });
            try
            {
                _allSports = await _api.GetLiveSportsAsync(force);
                RenderEventsGrid();
            }
            catch (Exception ex)
            {
                _eventsWrap.Children.Clear();
                _eventsWrap.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444") });
            }
        }

        private void RenderEventsGrid()
        {
            foreach (var b in _sportsChips) StyleTabPill(b, (string)b.Tag == _sportsFilter);
            _eventsWrap.Children.Clear();

            foreach (var ev in _allSports)
            {
                string hay = (ev.League + " " + ev.Title).ToLower();
                if (_sportsFilter == "Live Now" && !ev.IsLive) continue;
                if (_sportsFilter == "Cricket" && !(hay.Contains("cricket") || hay.Contains("ipl") || hay.Contains("t20") || hay.Contains("odi") || hay.Contains("test") || hay.Contains("vs"))) continue;
                if (_sportsFilter == "Football" && !(hay.Contains("football") || hay.Contains("soccer") || hay.Contains("epl") || hay.Contains("fc") || hay.Contains("uefa"))) continue;

                var evCopy = ev;
                string accentHex = evCopy.IsLive ? "#EF4444" : "#38BDF8";
                var card = new Border
                {
                    Width = 368, CornerRadius = new CornerRadius(14),
                    Background = BrushHex("#0D1322"), BorderBrush = BrushHex("#1CFFFFFF"), BorderThickness = new Thickness(1.5),
                    Margin = new Thickness(0, 0, 14, 14), Cursor = Cursors.Hand
                };
                var outerStack = new StackPanel();
                outerStack.Children.Add(new Border
                {
                    Height = 3, CornerRadius = new CornerRadius(14, 14, 0, 0),
                    Background = BrushHex(accentHex), Margin = new Thickness(12, 0, 12, 0)
                });

                var st = new StackPanel { Margin = new Thickness(16, 13, 16, 15) };
                var top = new DockPanel();
                var lg = new Border
                {
                    CornerRadius = new CornerRadius(5), Background = BrushHex("#14FFFFFF"), Padding = new Thickness(8, 3, 8, 3),
                    Child = new TextBlock { Text = evCopy.League, FontSize = 11, FontWeight = FontWeights.SemiBold, Foreground = BrushHex("#CBD5E1") }
                };
                DockPanel.SetDock(lg, Dock.Left);
                top.Children.Add(lg);

                var statusPill = new Border
                {
                    CornerRadius = new CornerRadius(5), Padding = new Thickness(8, 3, 8, 3), HorizontalAlignment = HorizontalAlignment.Right,
                    Background = evCopy.IsLive ? BrushHex("#38EF4444") : BrushHex("#2038BDF8"),
                    BorderBrush = BrushHex("#55" + accentHex.TrimStart('#')), BorderThickness = new Thickness(1),
                    Child = new TextBlock { Text = evCopy.IsLive ? "● LIVE NOW" : evCopy.MatchTime, FontSize = 10, FontWeight = FontWeights.Black, Foreground = BrushHex(accentHex) }
                };
                DockPanel.SetDock(statusPill, Dock.Right);
                top.Children.Add(statusPill);
                st.Children.Add(top);

                st.Children.Add(new TextBlock { Text = evCopy.Title, FontSize = 15.5, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 12, 0, 14), TextWrapping = TextWrapping.Wrap, MinHeight = 42 });

                var foot = new DockPanel();
                var srvTxt = new TextBlock { Text = evCopy.Servers.Count + " Server(s) Available", FontSize = 11.5, Foreground = BrushHex("#94A3B8"), FontWeight = FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center };
                DockPanel.SetDock(srvTxt, Dock.Left);
                foot.Children.Add(srvTxt);
                var watchPill = new Border
                {
                    CornerRadius = new CornerRadius(7), Background = BrushHex("#1E293B"), Padding = new Thickness(11, 5, 11, 5), HorizontalAlignment = HorizontalAlignment.Right,
                    Child = new TextBlock { Text = "▶ Watch", FontSize = 11.5, FontWeight = FontWeights.Bold, Foreground = Brushes.White }
                };
                DockPanel.SetDock(watchPill, Dock.Right);
                foot.Children.Add(watchPill);
                st.Children.Add(foot);
                outerStack.Children.Add(st);

                card.Child = outerStack;
                card.MouseEnter += delegate { card.BorderBrush = BrushHex(accentHex); card.Background = BrushHex("#141C30"); watchPill.Background = BrushHex("#10B981"); ((TextBlock)watchPill.Child).Foreground = BrushHex("#022C22"); };
                card.MouseLeave += delegate { card.BorderBrush = BrushHex("#1CFFFFFF"); card.Background = BrushHex("#0D1322"); watchPill.Background = BrushHex("#1E293B"); ((TextBlock)watchPill.Child).Foreground = Brushes.White; };
                card.MouseLeftButtonUp += delegate { OnPickLiveServers(evCopy.Title, evCopy.Servers); };
                _eventsWrap.Children.Add(card);
            }
            if (_eventsWrap.Children.Count == 0)
            {
                _eventsWrap.Children.Add(new TextBlock { Text = "No live sports matches found.", Foreground = BrushHex("#64748B") });
            }
        }

        // ── 4. LIVE TV SCREEN ────────────────────────────────────────────────
        private Grid BuildTvScreen()
        {
            var g = new Grid { Background = BrushHex("#04060C") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

            var right = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            var searchWrap = new Border
            {
                Width = 220, CornerRadius = new CornerRadius(8),
                Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#24FFFFFF"), BorderThickness = new Thickness(1),
                Margin = new Thickness(0, 0, 8, 0)
            };
            var searchGrid = new Grid();
            var ph = new TextBlock { Text = "Search channels...", Foreground = BrushHex("#64748B"), FontSize = 12.5, Margin = new Thickness(11, 0, 10, 0), VerticalAlignment = VerticalAlignment.Center, IsHitTestVisible = false };
            _tvSearchBox = new TextBox { Padding = new Thickness(10, 6, 10, 6), FontSize = 12.5, Background = Brushes.Transparent, Foreground = Brushes.White, BorderThickness = new Thickness(0), CaretBrush = Brushes.White, VerticalAlignment = VerticalAlignment.Center };
            _tvSearchBox.TextChanged += delegate
            {
                ph.Visibility = string.IsNullOrEmpty(_tvSearchBox.Text) ? Visibility.Visible : Visibility.Collapsed;
                RenderTvGrid();
            };
            searchGrid.Children.Add(ph);
            searchGrid.Children.Add(_tvSearchBox);
            searchWrap.Child = searchGrid;
            right.Children.Add(searchWrap);
            right.Children.Add(MakeDarkButton("↻ Refresh", async delegate { await LoadTvAsync(true); }));

            g.Children.Add(MakeSubHeader("LIVE TV CHANNELS", "Bangla, Sports, Movies, News & Entertainment", right));

            var stack = new StackPanel();
            _tvCountBadge = new TextBlock { Text = "", FontSize = 12, Foreground = BrushHex("#64748B"), Margin = new Thickness(0, 0, 0, 10) };
            stack.Children.Add(_tvCountBadge);
            _tvCatWrap = new WrapPanel { Margin = new Thickness(0, 0, 0, 12) };
            stack.Children.Add(_tvCatWrap);
            _tvChannelsWrap = new WrapPanel();
            stack.Children.Add(_tvChannelsWrap);

            var scroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(28, 18, 28, 28), Content = stack };
            Grid.SetRow(scroll, 1);
            g.Children.Add(scroll);
            return g;
        }

        private async void OpenLiveTvScreen()
        {
            OpenScreen(_tvScreen);
            if (_allTv.Count == 0) await LoadTvAsync(false);
        }

        private async Task LoadTvAsync(bool force)
        {
            _tvChannelsWrap.Children.Clear();
            _tvCountBadge.Text = "Fetching channel playlist...";
            _tvChannelsWrap.Children.Add(new TextBlock { Text = "Loading Live TV channels...", Foreground = BrushHex("#94A3B8") });
            try
            {
                _allTv = await _api.GetLiveTvAsync(force);
                var uniqueCats = new List<string>();
                foreach (var c in _allTv)
                {
                    if (!string.IsNullOrEmpty(c.Category) && !uniqueCats.Contains(c.Category)) uniqueCats.Add(c.Category);
                }
                uniqueCats.Sort(StringComparer.OrdinalIgnoreCase);
                var cats = new List<string> { "All" };
                cats.AddRange(uniqueCats);

                if (!cats.Contains(_tvCategory)) _tvCategory = "All";

                _tvCatWrap.Children.Clear();
                foreach (string cat in cats)
                {
                    string catCopy = cat;
                    var b = MakeTabPill(cat, cat == _tvCategory);
                    b.Click += delegate { _tvCategory = catCopy; RenderTvCatChips(cats); RenderTvGrid(); };
                    _tvCatWrap.Children.Add(b);
                }
                RenderTvGrid();
            }
            catch (Exception ex)
            {
                _tvChannelsWrap.Children.Clear();
                _tvChannelsWrap.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444") });
            }
        }

        private void RenderTvCatChips(List<string> cats)
        {
            foreach (Button b in _tvCatWrap.Children) StyleTabPill(b, Convert.ToString(b.Content) == _tvCategory);
        }

        private void RenderTvGrid()
        {
            _tvChannelsWrap.Children.Clear();
            string q = (_tvSearchBox.Text ?? "").Trim().ToLower();
            var filtered = new List<TvChannelItem>();
            bool searchingAll = false;

            foreach (var ch in _allTv)
            {
                if (_tvCategory != "All" && !string.Equals(ch.Category, _tvCategory, StringComparison.OrdinalIgnoreCase)) continue;
                if (!string.IsNullOrEmpty(q) && !ch.Name.ToLower().Contains(q)) continue;
                filtered.Add(ch);
            }

            // User-friendly search: if typing search while in a category yielded 0 hits, search across All categories!
            if (filtered.Count == 0 && !string.IsNullOrEmpty(q) && _tvCategory != "All")
            {
                searchingAll = true;
                foreach (var ch in _allTv)
                {
                    if (ch.Name.ToLower().Contains(q)) filtered.Add(ch);
                }
            }

            _tvCountBadge.Text = searchingAll
                ? string.Format("No '{0}' in {1} — showing {2} match(es) from All Categories", q, _tvCategory, filtered.Count)
                : string.Format("{0} channel(s) available ({1})", filtered.Count, _tvCategory);

            if (filtered.Count == 0)
            {
                _tvChannelsWrap.Children.Add(new TextBlock { Text = "No channels matched your search.", Foreground = BrushHex("#64748B"), Margin = new Thickness(0, 12, 0, 0) });
                return;
            }

            foreach (var ch in filtered)
            {
                var chCopy = ch;
                var card = new Border
                {
                    Width = 178, CornerRadius = new CornerRadius(14), Padding = new Thickness(14),
                    Background = BrushHex("#0D1322"), BorderBrush = BrushHex("#1CFFFFFF"), BorderThickness = new Thickness(1.5),
                    Margin = new Thickness(0, 4, 12, 12), Cursor = Cursors.Hand,
                    RenderTransformOrigin = new Point(0.5, 0.5),
                    RenderTransform = new ScaleTransform(1.0, 1.0)
                };
                var cardStack = new StackPanel();
                var topRow = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
                var livePill = new Border
                {
                    CornerRadius = new CornerRadius(4), Background = BrushHex("#22EF4444"), Padding = new Thickness(6, 2, 6, 2),
                    Child = new TextBlock { Text = "● LIVE", FontSize = 9, FontWeight = FontWeights.Black, Foreground = BrushHex("#EF4444") }
                };
                DockPanel.SetDock(livePill, Dock.Left);
                topRow.Children.Add(livePill);
                if (chCopy.Servers.Count > 1)
                {
                    var srvPill = new Border
                    {
                        CornerRadius = new CornerRadius(4), Background = BrushHex("#18FFFFFF"), Padding = new Thickness(6, 2, 6, 2), HorizontalAlignment = HorizontalAlignment.Right,
                        Child = new TextBlock { Text = chCopy.Servers.Count + " srv", FontSize = 9, FontWeight = FontWeights.Bold, Foreground = BrushHex("#94A3B8") }
                    };
                    DockPanel.SetDock(srvPill, Dock.Right);
                    topRow.Children.Add(srvPill);
                }
                cardStack.Children.Add(topRow);

                var st = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
                var logoBox = new Border
                {
                    Width = 70, Height = 70, CornerRadius = new CornerRadius(14),
                    Background = BrushHex("#17233B"), BorderBrush = BrushHex("#24FFFFFF"), BorderThickness = new Thickness(1),
                    Padding = new Thickness(7), HorizontalAlignment = HorizontalAlignment.Center
                };
                var logoGrid = new Grid();
                ImageLoader.ApplyRoundedClip(logoGrid, 10);
                string init = chCopy.Name.Length >= 2 ? chCopy.Name.Substring(0, 2).ToUpper() : "TV";
                var initTxt = new TextBlock { Text = init, FontSize = 19, FontWeight = FontWeights.Black, Foreground = BrushHex("#10B981"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
                logoGrid.Children.Add(initTxt);
                var img = new Image { Stretch = Stretch.Uniform };
                ImageLoader.Load(img, chCopy.Logo, 130, initTxt);
                logoGrid.Children.Add(img);
                logoBox.Child = logoGrid;
                st.Children.Add(logoBox);

                st.Children.Add(new TextBlock { Text = chCopy.Name, FontSize = 13, FontWeight = FontWeights.Bold, TextAlignment = TextAlignment.Center, Margin = new Thickness(0, 10, 0, 3), TextTrimming = TextTrimming.CharacterEllipsis });
                st.Children.Add(new TextBlock
                {
                    Text = chCopy.Category,
                    FontSize = 10.5, Foreground = BrushHex("#10B981"), FontWeight = FontWeights.SemiBold, TextAlignment = TextAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis
                });
                cardStack.Children.Add(st);
                card.Child = cardStack;

                card.MouseEnter += delegate { var sc = (ScaleTransform)card.RenderTransform; sc.ScaleX = 1.03; sc.ScaleY = 1.03; card.BorderBrush = BrushHex("#10B981"); card.Background = BrushHex("#0F2420"); };
                card.MouseLeave += delegate { var sc = (ScaleTransform)card.RenderTransform; sc.ScaleX = 1.0; sc.ScaleY = 1.0; card.BorderBrush = BrushHex("#1CFFFFFF"); card.Background = BrushHex("#0D1322"); };
                card.MouseLeftButtonUp += delegate { OnPickLiveServers(chCopy.Name, chCopy.Servers); };
                _tvChannelsWrap.Children.Add(card);
            }
        }

        // ── 5. SEARCH, 6. DOWNLOADS, 7. ACCOUNT SCREENS ──────────────────────
        private Grid BuildSearchScreen()
        {
            var g = new Grid { Background = BrushHex("#04060C") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
            g.Children.Add(MakeSubHeader("SEARCH CATALOG", "Search any movie, series, or anime", null));

            var stack = new StackPanel();
            var bar = new DockPanel { Margin = new Thickness(0, 0, 0, 14) };
            var goBtn = MakeGreenButton("Search", async delegate { await ExecuteSearchAsync(); });
            DockPanel.SetDock(goBtn, Dock.Right);
            goBtn.Margin = new Thickness(10, 0, 0, 0);
            bar.Children.Add(goBtn);

            _searchBox = new TextBox { Padding = new Thickness(14, 10, 14, 10), FontSize = 14, Background = BrushHex("#0F1524"), Foreground = Brushes.White, BorderBrush = BrushHex("#22FFFFFF"), CaretBrush = Brushes.White };
            _searchBox.KeyDown += async delegate(object s, KeyEventArgs e) { if (e.Key == Key.Enter) await ExecuteSearchAsync(); };
            bar.Children.Add(_searchBox);
            stack.Children.Add(bar);

            _searchRecentWrap = new WrapPanel { Margin = new Thickness(0, 0, 0, 14) };
            stack.Children.Add(_searchRecentWrap);
            RefreshRecentSearchUi();

            _searchResultsWrap = new WrapPanel();
            stack.Children.Add(_searchResultsWrap);

            var scroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(28, 18, 28, 28), Content = stack };
            Grid.SetRow(scroll, 1);
            g.Children.Add(scroll);
            return g;
        }

        private async Task ExecuteSearchAsync()
        {
            string q = (_searchBox.Text ?? "").Trim();
            if (string.IsNullOrEmpty(q)) return;
            _state.SearchHistory.RemoveAll(x => x.Equals(q, StringComparison.OrdinalIgnoreCase));
            _state.SearchHistory.Insert(0, q);
            if (_state.SearchHistory.Count > 12) _state.SearchHistory.RemoveRange(12, _state.SearchHistory.Count - 12);
            StateStore.Save(_state);
            RefreshRecentSearchUi();

            _searchResultsWrap.Children.Clear();
            _searchResultsWrap.Children.Add(new TextBlock { Text = "Searching...", Foreground = BrushHex("#94A3B8") });
            try
            {
                var list = await _api.SearchCatalogAsync(q);
                _searchResultsWrap.Children.Clear();
                if (list.Count == 0) _searchResultsWrap.Children.Add(new TextBlock { Text = "No results found.", Foreground = BrushHex("#64748B") });
                else foreach (var it in list) _searchResultsWrap.Children.Add(BuildMediaCard(it));
            }
            catch (Exception ex)
            {
                _searchResultsWrap.Children.Clear();
                _searchResultsWrap.Children.Add(new TextBlock { Text = "Error: " + ex.Message, Foreground = BrushHex("#EF4444") });
            }
        }

        private void RefreshRecentSearchUi()
        {
            _searchRecentWrap.Children.Clear();
            foreach (string kw in _state.SearchHistory)
            {
                string kwCopy = kw;
                var b = MakeTabPill(kw, false);
                b.Click += async delegate { _searchBox.Text = kwCopy; await ExecuteSearchAsync(); };
                _searchRecentWrap.Children.Add(b);
            }
        }

        private Grid BuildDownloadsScreen()
        {
            var g = new Grid { Background = BrushHex("#04060C") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

            var openDir = MakeDarkButton("Open Folder", delegate { Process.Start("explorer.exe", StateStore.DownloadsDir); });
            g.Children.Add(MakeSubHeader("OFFLINE DOWNLOADS", "Saved in: " + StateStore.DownloadsDir, openDir));

            _downloadsStack = new StackPanel();
            var scroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(28, 18, 28, 28), Content = _downloadsStack };
            Grid.SetRow(scroll, 1);
            g.Children.Add(scroll);
            RefreshDownloadsUi();
            return g;
        }

        private void RefreshDownloadsUi()
        {
            Dispatcher.Invoke(delegate
            {
                _downloadsStack.Children.Clear();
                if (_state.Downloads.Count == 0)
                {
                    _downloadsStack.Children.Add(new TextBlock { Text = "No downloads yet. Open any Movie or Series to download MP4!", Foreground = BrushHex("#64748B") });
                    return;
                }
                foreach (var dl in _state.Downloads)
                {
                    var dlCopy = dl;
                    var row = new Border { Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#14FFFFFF"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(12), Padding = new Thickness(14), Margin = new Thickness(0, 0, 0, 10) };
                    var dp = new DockPanel();
                    var btns = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
                    DockPanel.SetDock(btns, Dock.Right);
                    if (dlCopy.Status == "completed" && File.Exists(dlCopy.FilePath))
                    {
                        var playBtn = MakeGreenButton("▶ Play Offline", delegate { PlayUrlDirectly(dlCopy.Title + " (Offline)", dlCopy.FilePath, "", null, false); });
                        playBtn.Margin = new Thickness(0, 0, 8, 0);
                        btns.Children.Add(playBtn);
                    }
                    btns.Children.Add(MakeDarkButton("Delete", delegate
                    {
                        try { if (File.Exists(dlCopy.FilePath)) File.Delete(dlCopy.FilePath); } catch { }
                        _state.Downloads.Remove(dlCopy);
                        StateStore.Save(_state);
                        RefreshDownloadsUi();
                    }));
                    dp.Children.Add(btns);

                    var info = new StackPanel { Margin = new Thickness(0, 0, 16, 0) };
                    info.Children.Add(new TextBlock { Text = dlCopy.Title + " (" + dlCopy.Quality + ")", FontSize = 14, FontWeight = FontWeights.Bold });
                    string stTxt = dlCopy.Status == "completed" ? "✓ Ready Offline" : (dlCopy.Status == "failed" ? "! " + dlCopy.Error : string.Format("↓ {0}%", dlCopy.Progress));
                    info.Children.Add(new TextBlock { Text = stTxt, FontSize = 12, Foreground = BrushHex("#94A3B8"), Margin = new Thickness(0, 3, 0, 4) });
                    if (dlCopy.Status == "downloading")
                    {
                        info.Children.Add(new ProgressBar { Value = dlCopy.Progress, Maximum = 100, Height = 6, Foreground = BrushHex("#10B981"), Background = BrushHex("#1E293B") });
                    }
                    dp.Children.Add(info);
                    row.Child = dp;
                    _downloadsStack.Children.Add(row);
                }
            });
        }

        private Grid BuildAccountScreen()
        {
            var g = new Grid { Background = BrushHex("#04060C") };
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

            var syncBtn = MakeDarkButton("↻ Sync VIP", async delegate { await SyncAllConfigsAsync(); });
            g.Children.Add(MakeSubHeader("VIP PASS & ACCOUNT", "Ad-Free VIP status synced with NXLY Server", syncBtn));

            var grid = new Grid { Margin = new Thickness(28, 22, 28, 28), VerticalAlignment = VerticalAlignment.Top };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(20) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            // Left VIP Card
            var leftCard = new Border { CornerRadius = new CornerRadius(16), Padding = new Thickness(22), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#55FFD700"), BorderThickness = new Thickness(1.5) };
            var ls = new StackPanel();
            _accVipBadge = new TextBlock { Text = "FREE PLAN", FontSize = 11, FontWeight = FontWeights.Black, Foreground = BrushHex("#FFD700") };
            ls.Children.Add(_accVipBadge);
            _accVipTitle = new TextBlock { Text = "Unlock 3-Day Ad-Free VIP", FontSize = 20, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 6, 0, 6) };
            ls.Children.Add(_accVipTitle);
            ls.Children.Add(new TextBlock { Text = "Share your code or send this code to Admin to unlock VIP:", FontSize = 12.5, Foreground = BrushHex("#94A3B8"), TextWrapping = TextWrapping.Wrap });

            var codeBox = new Border { CornerRadius = new CornerRadius(10), Background = BrushHex("#55000000"), BorderBrush = BrushHex("#44FFD700"), BorderThickness = new Thickness(1), Padding = new Thickness(14), Margin = new Thickness(0, 14, 0, 12) };
            var cdp = new DockPanel();
            var cpBtn = MakeGreenButton("Copy Code", delegate { if (!string.IsNullOrEmpty(_vipStatus.ReferralCode)) Clipboard.SetText(_vipStatus.ReferralCode); });
            DockPanel.SetDock(cpBtn, Dock.Right);
            cdp.Children.Add(cpBtn);
            _accMyCode = new TextBlock { Text = "------", FontFamily = new FontFamily("Consolas"), FontSize = 24, FontWeight = FontWeights.Black, Foreground = BrushHex("#FFD700"), VerticalAlignment = VerticalAlignment.Center };
            cdp.Children.Add(_accMyCode);
            codeBox.Child = cdp;
            ls.Children.Add(codeBox);

            _accRefCount = new TextBlock { Text = "Total Friends Invited: 0", FontSize = 12.5, Foreground = BrushHex("#94A3B8") };
            ls.Children.Add(_accRefCount);
            leftCard.Child = ls;
            Grid.SetColumn(leftCard, 0);
            grid.Children.Add(leftCard);

            // Right Claim + Telemetry Card
            var rightCard = new Border { CornerRadius = new CornerRadius(16), Padding = new Thickness(22), Background = BrushHex("#0F1524"), BorderBrush = BrushHex("#14FFFFFF"), BorderThickness = new Thickness(1) };
            var rs = new StackPanel();
            rs.Children.Add(new TextBlock { Text = "★ Claim Friend's Code", FontSize = 18, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 0, 0, 8) });
            var claimDp = new DockPanel();
            var claimBtn = MakeGreenButton("Claim VIP", async delegate
            {
                string c = (_claimInput.Text ?? "").Trim().ToUpper();
                if (c.Length < 4) { _claimStatus.Text = "Enter valid 6-digit code."; return; }
                string r = await _api.ClaimReferralAsync(c);
                _claimStatus.Text = r.StartsWith("OK:") ? r.Substring(3) : r.Substring(4);
                _claimStatus.Foreground = r.StartsWith("OK:") ? BrushHex("#10B981") : BrushHex("#EF4444");
                await SyncAllConfigsAsync();
            });
            DockPanel.SetDock(claimBtn, Dock.Right);
            claimBtn.Margin = new Thickness(10, 0, 0, 0);
            claimDp.Children.Add(claimBtn);
            _claimInput = new TextBox { Padding = new Thickness(10, 8, 10, 8), FontSize = 14, FontFamily = new FontFamily("Consolas"), Background = BrushHex("#060913"), Foreground = Brushes.White, BorderBrush = BrushHex("#22FFFFFF"), CaretBrush = Brushes.White };
            claimDp.Children.Add(_claimInput);
            rs.Children.Add(claimDp);

            _claimStatus = new TextBlock { Text = "", FontSize = 12.5, Margin = new Thickness(0, 8, 0, 14), TextWrapping = TextWrapping.Wrap };
            rs.Children.Add(_claimStatus);

            rs.Children.Add(new TextBlock { Text = "Windows Device Telemetry", FontSize = 13.5, FontWeight = FontWeights.Bold, Foreground = BrushHex("#10B981"), Margin = new Thickness(0, 8, 0, 6) });
            rs.Children.Add(new TextBlock { Text = "Model: " + _api.DeviceModel, FontSize = 12, Foreground = BrushHex("#CBD5E1") });
            rs.Children.Add(new TextBlock { Text = "OS: " + _api.OsVersion, FontSize = 12, Foreground = BrushHex("#CBD5E1") });
            rs.Children.Add(new TextBlock { Text = "App: " + _api.AppVersionLabel, FontSize = 12, Foreground = BrushHex("#CBD5E1") });
            rs.Children.Add(new TextBlock { Text = "ID: " + _state.DeviceId, FontSize = 11.5, Foreground = BrushHex("#64748B") });
            rightCard.Child = rs;
            Grid.SetColumn(rightCard, 2);
            grid.Children.Add(rightCard);

            Grid.SetRow(grid, 1);
            g.Children.Add(grid);
            return g;
        }

        private void UpdateVipUi()
        {
            if (_vipStatus == null) return;
            _accMyCode.Text = _vipStatus.ReferralCode;
            _accRefCount.Text = "Total Friends Invited: " + _vipStatus.TotalReferrals;
            if (_vipStatus.IsPremium)
            {
                _hubVipBtn.Content = string.Format("★ VIP ({0}d)", _vipStatus.DaysLeft);
                _accVipBadge.Text = string.Format("★ VIP ACTIVE ({0} DAYS LEFT)", _vipStatus.DaysLeft);
                _accVipTitle.Text = "Ad-Free VIP Experience Active";
            }
            else
            {
                _hubVipBtn.Content = _vipStatus.ReferralCode != "------" ? "CODE: " + _vipStatus.ReferralCode : "★ Free VIP";
                _accVipBadge.Text = "FREE PLAN";
                _accVipTitle.Text = "Unlock 3-Day Ad-Free VIP";
            }
        }

        // ── NAVIGATION & UI FACTORIES ────────────────────────────────────────
        private void OpenScreen(Grid target)
        {
            _hubScreen.Visibility = Visibility.Collapsed;
            _moviesScreen.Visibility = Visibility.Collapsed;
            _eventsScreen.Visibility = Visibility.Collapsed;
            _tvScreen.Visibility = Visibility.Collapsed;
            _searchScreen.Visibility = Visibility.Collapsed;
            _downloadsScreen.Visibility = Visibility.Collapsed;
            _accountScreen.Visibility = Visibility.Collapsed;
            target.Visibility = Visibility.Visible;
        }

        private Border MakeSubHeader(string title, string sub, UIElement rightEl)
        {
            var border = new Border { Background = BrushHex("#060913"), BorderBrush = BrushHex("#12FFFFFF"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(24, 14, 24, 14) };
            var dp = new DockPanel();
            if (rightEl != null)
            {
                var wrap = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center };
                wrap.Children.Add(rightEl);
                DockPanel.SetDock(wrap, Dock.Right);
                dp.Children.Add(wrap);
            }

            var left = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            DockPanel.SetDock(left, Dock.Left);
            var back = MakeDarkButton("← Hub", delegate { OpenScreen(_hubScreen); });
            back.Margin = new Thickness(0, 0, 14, 0);
            left.Children.Add(back);
            var ts = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            ts.Children.Add(new TextBlock { Text = title, FontSize = 17, FontWeight = FontWeights.Black });
            ts.Children.Add(new TextBlock { Text = sub, FontSize = 11.5, Foreground = BrushHex("#94A3B8"), TextTrimming = TextTrimming.CharacterEllipsis });
            left.Children.Add(ts);
            dp.Children.Add(left);

            border.Child = dp;
            Grid.SetRow(border, 0);
            return border;
        }

        private static ControlTemplate BuildFlatButtonTemplate(double radius)
        {
            var borderFactory = new FrameworkElementFactory(typeof(Border));
            borderFactory.SetBinding(Border.BackgroundProperty, new System.Windows.Data.Binding("Background") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
            borderFactory.SetBinding(Border.BorderBrushProperty, new System.Windows.Data.Binding("BorderBrush") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
            borderFactory.SetBinding(Border.BorderThicknessProperty, new System.Windows.Data.Binding("BorderThickness") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
            borderFactory.SetBinding(Border.PaddingProperty, new System.Windows.Data.Binding("Padding") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
            borderFactory.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));

            var cpFactory = new FrameworkElementFactory(typeof(ContentPresenter));
            cpFactory.SetValue(ContentPresenter.HorizontalAlignmentProperty, HorizontalAlignment.Center);
            cpFactory.SetValue(ContentPresenter.VerticalAlignmentProperty, VerticalAlignment.Center);
            borderFactory.AppendChild(cpFactory);

            var tpl = new ControlTemplate(typeof(Button));
            tpl.VisualTree = borderFactory;
            return tpl;
        }

        private Button MakeDarkButton(string text, RoutedEventHandler onClick)
        {
            var b = new Button
            {
                Content = text, Background = BrushHex("#14FFFFFF"), Foreground = BrushHex("#E2E8F0"),
                BorderBrush = BrushHex("#24FFFFFF"), BorderThickness = new Thickness(1),
                Padding = new Thickness(13, 7, 13, 7), FontSize = 12.5, FontWeight = FontWeights.SemiBold,
                Cursor = Cursors.Hand, Template = BuildFlatButtonTemplate(8)
            };
            b.MouseEnter += delegate { b.Background = BrushHex("#2410B981"); b.BorderBrush = BrushHex("#10B981"); };
            b.MouseLeave += delegate { b.Background = BrushHex("#14FFFFFF"); b.BorderBrush = BrushHex("#24FFFFFF"); };
            if (onClick != null) b.Click += onClick;
            return b;
        }

        private Button MakeGreenButton(string text, RoutedEventHandler onClick)
        {
            var b = new Button
            {
                Content = text, Background = BrushHex("#10B981"), Foreground = BrushHex("#022C22"),
                BorderBrush = BrushHex("#10B981"), BorderThickness = new Thickness(0),
                Padding = new Thickness(15, 8, 15, 8), FontSize = 12.5, FontWeight = FontWeights.Bold,
                Cursor = Cursors.Hand, Template = BuildFlatButtonTemplate(8)
            };
            b.MouseEnter += delegate { b.Background = BrushHex("#34D399"); };
            b.MouseLeave += delegate { b.Background = BrushHex("#10B981"); };
            if (onClick != null) b.Click += onClick;
            return b;
        }

        private Button MakeTabPill(string text, bool active)
        {
            var b = new Button
            {
                Content = text, Padding = new Thickness(14, 6, 14, 6), FontSize = 12, FontWeight = FontWeights.Bold,
                Margin = new Thickness(0, 0, 8, 8), Cursor = Cursors.Hand, BorderThickness = new Thickness(1),
                Template = BuildFlatButtonTemplate(8)
            };
            StyleTabPill(b, active);
            b.MouseEnter += delegate { if (b.Foreground != BrushHex("#022C22")) b.BorderBrush = BrushHex("#8010B981"); };
            b.MouseLeave += delegate { if (b.Foreground != BrushHex("#022C22")) b.BorderBrush = BrushHex("#18FFFFFF"); };
            return b;
        }

        private void StyleTabPill(Button b, bool active)
        {
            b.Background = active ? BrushHex("#10B981") : BrushHex("#11192C");
            b.Foreground = active ? BrushHex("#022C22") : BrushHex("#CBD5E1");
            b.BorderBrush = active ? BrushHex("#10B981") : BrushHex("#18FFFFFF");
        }

        private void MainWindow_PreviewKeyDown(object sender, KeyEventArgs e)
        {
            if ((Keyboard.Modifiers & ModifierKeys.Control) == ModifierKeys.Control && e.Key == Key.K)
            {
                OpenScreen(_searchScreen);
                _searchBox.Focus();
                e.Handled = true;
                return;
            }

            if (_playerOverlay != null && _playerOverlay.Visibility == Visibility.Visible)
            {
                if (e.Key == Key.Escape) { ClosePlayer(); e.Handled = true; }
                else if (e.Key == Key.Space) { TogglePausePlayer(); e.Handled = true; }
                else if (e.Key == Key.Right && _mpv != null) { _mpv.SeekRelative(10); e.Handled = true; }
                else if (e.Key == Key.Left && _mpv != null) { _mpv.SeekRelative(-10); e.Handled = true; }
                else if (e.Key == Key.F) { ToggleFullscreen(); e.Handled = true; }
                return;
            }

            if (e.Key == Key.Escape)
            {
                if (_pickerOverlay.Visibility == Visibility.Visible) { _pickerOverlay.Visibility = Visibility.Collapsed; e.Handled = true; }
                else if (_detailsOverlay.Visibility == Visibility.Visible) { _detailsOverlay.Visibility = Visibility.Collapsed; e.Handled = true; }
                else if (_hubScreen.Visibility != Visibility.Visible) { OpenScreen(_hubScreen); e.Handled = true; }
                return;
            }

            if (_hubScreen.Visibility == Visibility.Visible && _detailsOverlay.Visibility != Visibility.Visible)
            {
                if (e.Key == Key.Right) { SetHubFocus((_focusedHubIndex + 1) % 3); e.Handled = true; }
                else if (e.Key == Key.Left) { SetHubFocus((_focusedHubIndex + 2) % 3); e.Handled = true; }
                else if (e.Key == Key.Enter)
                {
                    if (_focusedHubIndex == 0) OpenMoviesBrowser();
                    else if (_focusedHubIndex == 1) OpenEventsScreen();
                    else OpenLiveTvScreen();
                    e.Handled = true;
                }
            }
        }
    }
}

