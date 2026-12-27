package com.nxly.lite;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.SurfaceTexture;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Multi-renderer video player engineered for Samsung GT-S7580 (Android 7.1.2, Broadcom VC4):
 * - Primary: TextureView + MediaPlayer (bypasses broken Broadcom HWC SurfaceView overlay black screen!)
 * - Fallback 1 ("Web" button): Built-in HTML5 <video> WebView (Chromium software decoder fallback)
 * - Fallback 2 ("Ext" button): External player (MX Player / VLC) via direct/proxy MP4 URL
 * - Always streams via LocalStreamProxy with &dl=1 + seamless Range chaining
 */
public class PlayerActivity extends Activity implements TextureView.SurfaceTextureListener {

    private static final int COL_ACCENT = 0xFF10F5C4;
    private static final int COL_TEXT = 0xFFF8FAFC;
    private static final String PREFS_POS = "nxly_lite_pos";
    private static final String KEY_USE_WEB = "prefer_web_player";

    private String subjectId = "";
    private String detailPath = "";
    private String baseTitle = "";
    private String coverUrl = "";
    private boolean isSeries = false;
    private int currentSeason = 0;
    private int currentEpisode = 0;
    private int[] episodeList = null;
    private int initialResumeMs = 0;
    private volatile int webLastPosMs = 0;
    private volatile int webLastDurMs = 0;
    private long lastPeriodicSaveMs = 0L;

    private final List<Models.StreamSource> sources = new ArrayList<>();
    private int selectedSourceIndex = 0;
    private boolean preferProxyOnly = false;
    private boolean fillScreen = false;
    private boolean useWebPlayer = false;

    private LocalStreamProxy proxy;
    private MediaPlayer mediaPlayer;
    private TextureView textureView;
    private Surface activeSurface;
    private WebView webVideoView;
    private boolean surfaceReady = false;
    private boolean playerPrepared = false;
    private int pendingSeekMs = 0;
    private int videoWidth = 16;
    private int videoHeight = 9;
    private boolean autoTriedProxyFallback = false;

    // UI elements
    private FrameLayout rootLayout;
    private FrameLayout videoHost;
    private FrameLayout controlsOverlay;
    private LinearLayout webTopBar;
    private TextView webTitleLabel;
    private TextView titleLabel;
    private TextView qualityBtn;
    private TextView renderBtn;
    private TextView modeBtn;
    private TextView fitBtn;
    private TextView playPauseBtn;
    private TextView prevEpBtn;
    private TextView nextEpBtn;
    private TextView currentTimeView;
    private TextView totalTimeView;
    private SeekBar seekBar;
    private TextView loadingText;
    private LinearLayout loadingBox;
    private LinearLayout errorBox;
    private TextView errorMsgView;

    private boolean controlsVisible = true;
    private boolean isDraggingSeek = false;
    private final Handler handler = new Handler(Looper.getMainLooper());

    private final Runnable hideControlsRunnable = () -> setControlsVisible(false);
    private final Runnable progressRunnable = new Runnable() {
        @Override
        public void run() {
            updateProgressUi();
            handler.postDelayed(this, 500L);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);

        Intent in = getIntent();
        subjectId = safeStr(in.getStringExtra("subjectId"));
        detailPath = safeStr(in.getStringExtra("detailPath"));
        baseTitle = safeStr(in.getStringExtra("title"));
        coverUrl = safeStr(in.getStringExtra("coverUrl"));
        isSeries = in.getBooleanExtra("isSeries", false);
        currentSeason = in.getIntExtra("season", isSeries ? 1 : 0);
        currentEpisode = in.getIntExtra("episode", isSeries ? 1 : 0);
        episodeList = in.getIntArrayExtra("episodes");
        initialResumeMs = in.getIntExtra("resumePositionMs", 0);

        useWebPlayer = getSharedPreferences(PREFS_POS, Context.MODE_PRIVATE).getBoolean(KEY_USE_WEB, false);

        proxy = new LocalStreamProxy();
        try {
            proxy.start();
        } catch (Exception e) {
            Toast.makeText(this, "Local proxy start error: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }

        buildUi();
        applyImmersiveFullscreen();
        loadEpisodeStreams(true);
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyImmersiveFullscreen();
        handler.removeCallbacks(progressRunnable);
        handler.post(progressRunnable);
        if (webVideoView != null) {
            try { webVideoView.onResume(); } catch (Exception ignored) {}
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        saveCurrentPosition();
        handler.removeCallbacks(progressRunnable);
        handler.removeCallbacks(hideControlsRunnable);
        if (mediaPlayer != null && playerPrepared) {
            try {
                if (mediaPlayer.isPlaying()) {
                    mediaPlayer.pause();
                    updatePlayPauseIcon();
                }
            } catch (Exception ignored) {}
        }
        if (webVideoView != null) {
            try { webVideoView.onPause(); } catch (Exception ignored) {}
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        saveCurrentPosition();
        handler.removeCallbacksAndMessages(null);
        releasePlayer();
        destroyWebPlayer();
        if (activeSurface != null) {
            try { activeSurface.release(); } catch (Exception ignored) {}
            activeSurface = null;
        }
        if (proxy != null) {
            proxy.stop();
            proxy = null;
        }
    }

    private static String safeStr(String s) {
        return s == null ? "" : s.trim();
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()
        ));
    }

    private GradientDrawable pillBg(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(fillColor);
        gd.setCornerRadius(dp(radiusDp));
        if (strokeColor != 0) gd.setStroke(dp(1), strokeColor);
        return gd;
    }

    private void applyImmersiveFullscreen() {
        try {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
            );
        } catch (Exception ignored) {}
    }

    private void buildUi() {
        rootLayout = new FrameLayout(this);
        rootLayout.setBackgroundColor(Color.BLACK);

        videoHost = new FrameLayout(this);
        videoHost.setBackgroundColor(Color.BLACK);
        videoHost.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ));
        rootLayout.addView(videoHost);

        // Primary TextureView (fixes Broadcom HWC black overlay on GT-S7580 LineageOS 14.1)
        textureView = new TextureView(this);
        textureView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ));
        textureView.setSurfaceTextureListener(this);
        videoHost.addView(textureView);

        // Tap anywhere (in native TextureView mode) to toggle controls
        rootLayout.setOnClickListener(v -> {
            if (!useWebPlayer) {
                setControlsVisible(!controlsVisible);
            }
            applyImmersiveFullscreen();
        });

        // Loading Spinner Box
        loadingBox = new LinearLayout(this);
        loadingBox.setOrientation(LinearLayout.VERTICAL);
        loadingBox.setGravity(Gravity.CENTER);
        loadingBox.setBackground(pillBg(0xCC060913, 0x3310F5C4, 14));
        loadingBox.setPadding(dp(20), dp(14), dp(20), dp(14));
        FrameLayout.LayoutParams lbLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        lbLp.gravity = Gravity.CENTER;
        loadingBox.setLayoutParams(lbLp);

        ProgressBar loadingSpinner = new ProgressBar(this);
        loadingSpinner.setLayoutParams(new LinearLayout.LayoutParams(dp(36), dp(36)));
        loadingText = new TextView(this);
        loadingText.setText("Loading stream...");
        loadingText.setTextColor(COL_TEXT);
        loadingText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        loadingText.setPadding(0, dp(8), 0, 0);
        loadingBox.addView(loadingSpinner);
        loadingBox.addView(loadingText);
        rootLayout.addView(loadingBox);

        // Error Box
        errorBox = new LinearLayout(this);
        errorBox.setOrientation(LinearLayout.VERTICAL);
        errorBox.setGravity(Gravity.CENTER);
        errorBox.setBackground(pillBg(0xE6080D1A, 0x66FF2A54, 14));
        errorBox.setPadding(dp(20), dp(16), dp(20), dp(16));
        errorBox.setVisibility(View.GONE);
        FrameLayout.LayoutParams ebLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        ebLp.gravity = Gravity.CENTER;
        errorBox.setLayoutParams(ebLp);

        errorMsgView = new TextView(this);
        errorMsgView.setTextColor(COL_TEXT);
        errorMsgView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        errorMsgView.setGravity(Gravity.CENTER);

        LinearLayout errBtns = new LinearLayout(this);
        errBtns.setOrientation(LinearLayout.HORIZONTAL);
        errBtns.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams errBtnsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        errBtnsLp.topMargin = dp(12);
        errBtns.setLayoutParams(errBtnsLp);

        Button retryBtn = new Button(this);
        retryBtn.setText("Retry");
        retryBtn.setTextColor(0xFF041019);
        retryBtn.setBackground(pillBg(COL_ACCENT, 0, 14));
        retryBtn.setPadding(dp(14), 0, dp(14), 0);
        retryBtn.setOnClickListener(v -> {
            errorBox.setVisibility(View.GONE);
            loadEpisodeStreams(false);
        });

        Button webBtn = new Button(this);
        webBtn.setText("Try Web");
        webBtn.setTextColor(COL_TEXT);
        webBtn.setBackground(pillBg(0xFF1A2540, 0x5510F5C4, 14));
        webBtn.setPadding(dp(12), 0, dp(12), 0);
        LinearLayout.LayoutParams wbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        wbLp.leftMargin = dp(8);
        webBtn.setLayoutParams(wbLp);
        webBtn.setOnClickListener(v -> toggleRendererMode());

        Button extBtn = new Button(this);
        extBtn.setText("MX / VLC");
        extBtn.setTextColor(COL_TEXT);
        extBtn.setBackground(pillBg(0xFF1A2540, 0x55FFFFFF, 14));
        extBtn.setPadding(dp(12), 0, dp(12), 0);
        LinearLayout.LayoutParams exLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        exLp.leftMargin = dp(8);
        extBtn.setLayoutParams(exLp);
        extBtn.setOnClickListener(v -> openInExternalPlayer());

        errBtns.addView(retryBtn);
        errBtns.addView(webBtn);
        errBtns.addView(extBtn);
        errorBox.addView(errorMsgView);
        errorBox.addView(errBtns);
        rootLayout.addView(errorBox);

        // Native Controls Overlay (for TextureView + MediaPlayer)
        controlsOverlay = new FrameLayout(this);
        controlsOverlay.setBackgroundColor(0x55000000);
        controlsOverlay.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ));

        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(0xAA050811);
        topBar.setPadding(dp(8), dp(6), dp(8), dp(6));
        FrameLayout.LayoutParams tbLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        tbLp.gravity = Gravity.TOP;
        topBar.setLayoutParams(tbLp);

        TextView backBtn = makeChip("←", 0x33FFFFFF, COL_TEXT);
        backBtn.setOnClickListener(v -> finish());

        titleLabel = new TextView(this);
        titleLabel.setTextColor(COL_TEXT);
        titleLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        titleLabel.setTypeface(null, Typeface.BOLD);
        titleLabel.setSingleLine(true);
        LinearLayout.LayoutParams tlLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        tlLp.leftMargin = dp(6);
        tlLp.rightMargin = dp(4);
        titleLabel.setLayoutParams(tlLp);

        qualityBtn = makeChip("360p", 0x3310F5C4, COL_ACCENT);
        qualityBtn.setOnClickListener(v -> showQualityPicker());

        renderBtn = makeChip("Tex", 0x3300E5FF, 0xFF00E5FF);
        renderBtn.setOnClickListener(v -> toggleRendererMode());

        TextView extChip = makeChip("Ext", 0x33FFFFFF, COL_TEXT);
        extChip.setOnClickListener(v -> openInExternalPlayer());

        modeBtn = makeChip("Auto", 0x33FFFFFF, COL_TEXT);
        modeBtn.setOnClickListener(v -> {
            preferProxyOnly = !preferProxyOnly;
            updateModeBtn();
            Toast.makeText(this, preferProxyOnly ? "Mode: Proxy" : "Mode: Auto", Toast.LENGTH_SHORT).show();
            startSelectedSource(getCurrentPosSafe());
        });

        fitBtn = makeChip("Fit", 0x33FFFFFF, COL_TEXT);
        fitBtn.setOnClickListener(v -> {
            fillScreen = !fillScreen;
            fitBtn.setText(fillScreen ? "Fill" : "Fit");
            applyTextureTransform();
            scheduleHideControls();
        });

        topBar.addView(backBtn);
        topBar.addView(titleLabel);
        topBar.addView(qualityBtn);
        topBar.addView(renderBtn);
        topBar.addView(extChip);
        topBar.addView(modeBtn);
        topBar.addView(fitBtn);
        controlsOverlay.addView(topBar);

        // Center Transport Row
        LinearLayout centerRow = new LinearLayout(this);
        centerRow.setOrientation(LinearLayout.HORIZONTAL);
        centerRow.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams crLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        crLp.gravity = Gravity.CENTER;
        centerRow.setLayoutParams(crLp);

        prevEpBtn = makeControlCircle("⏮", 42);
        prevEpBtn.setOnClickListener(v -> stepEpisode(-1));

        TextView rewBtn = makeControlCircle("-10s", 48);
        rewBtn.setOnClickListener(v -> seekBy(-10000));

        playPauseBtn = makeControlCircle("❚❚", 58);
        playPauseBtn.setBackground(pillBg(0xDD10F5C4, 0, 29));
        playPauseBtn.setTextColor(0xFF041019);
        playPauseBtn.setOnClickListener(v -> togglePlayPause());

        TextView fwdBtn = makeControlCircle("+10s", 48);
        fwdBtn.setOnClickListener(v -> seekBy(10000));

        nextEpBtn = makeControlCircle("⏭", 42);
        nextEpBtn.setOnClickListener(v -> stepEpisode(1));

        centerRow.addView(prevEpBtn);
        centerRow.addView(rewBtn);
        centerRow.addView(playPauseBtn);
        centerRow.addView(fwdBtn);
        centerRow.addView(nextEpBtn);
        controlsOverlay.addView(centerRow);

        // Bottom SeekBar Row
        LinearLayout bottomBar = new LinearLayout(this);
        bottomBar.setOrientation(LinearLayout.HORIZONTAL);
        bottomBar.setGravity(Gravity.CENTER_VERTICAL);
        bottomBar.setBackgroundColor(0xAA050811);
        bottomBar.setPadding(dp(10), dp(6), dp(10), dp(8));
        FrameLayout.LayoutParams bbLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        bbLp.gravity = Gravity.BOTTOM;
        bottomBar.setLayoutParams(bbLp);

        currentTimeView = new TextView(this);
        currentTimeView.setText("00:00");
        currentTimeView.setTextColor(COL_TEXT);
        currentTimeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);

        seekBar = new SeekBar(this);
        seekBar.setMax(1000);
        LinearLayout.LayoutParams sbLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        sbLp.leftMargin = dp(8);
        sbLp.rightMargin = dp(8);
        seekBar.setLayoutParams(sbLp);
        seekBar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar sb, int progress, boolean fromUser) {
                if (fromUser && mediaPlayer != null && playerPrepared) {
                    int dur = mediaPlayer.getDuration();
                    if (dur > 0) {
                        int target = (int) ((dur * (long) progress) / 1000L);
                        currentTimeView.setText(formatTime(target));
                    }
                }
            }

            @Override
            public void onStartTrackingTouch(SeekBar sb) {
                isDraggingSeek = true;
                handler.removeCallbacks(hideControlsRunnable);
            }

            @Override
            public void onStopTrackingTouch(SeekBar sb) {
                isDraggingSeek = false;
                if (mediaPlayer != null && playerPrepared) {
                    int dur = mediaPlayer.getDuration();
                    if (dur > 0) {
                        int target = (int) ((dur * (long) sb.getProgress()) / 1000L);
                        try { mediaPlayer.seekTo(target); } catch (Exception ignored) {}
                    }
                }
                scheduleHideControls();
            }
        });

        totalTimeView = new TextView(this);
        totalTimeView.setText("00:00");
        totalTimeView.setTextColor(COL_TEXT);
        totalTimeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);

        bottomBar.addView(currentTimeView);
        bottomBar.addView(seekBar);
        bottomBar.addView(totalTimeView);
        controlsOverlay.addView(bottomBar);

        rootLayout.addView(controlsOverlay);

        // Compact Top Bar shown ONLY in Web HTML5 Video mode
        webTopBar = new LinearLayout(this);
        webTopBar.setOrientation(LinearLayout.HORIZONTAL);
        webTopBar.setGravity(Gravity.CENTER_VERTICAL);
        webTopBar.setBackgroundColor(0xBB050811);
        webTopBar.setPadding(dp(8), dp(5), dp(8), dp(5));
        webTopBar.setVisibility(View.GONE);
        FrameLayout.LayoutParams wtbLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        wtbLp.gravity = Gravity.TOP;
        webTopBar.setLayoutParams(wtbLp);

        TextView wBack = makeChip("←", 0x33FFFFFF, COL_TEXT);
        wBack.setOnClickListener(v -> finish());

        webTitleLabel = new TextView(this);
        webTitleLabel.setTextColor(COL_TEXT);
        webTitleLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        webTitleLabel.setTypeface(null, Typeface.BOLD);
        webTitleLabel.setSingleLine(true);
        LinearLayout.LayoutParams wtlLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        wtlLp.leftMargin = dp(6);
        webTitleLabel.setLayoutParams(wtlLp);

        TextView wQual = makeChip("Quality", 0x3310F5C4, COL_ACCENT);
        wQual.setOnClickListener(v -> showQualityPicker());

        TextView wPrev = makeChip("⏮", 0x33FFFFFF, COL_TEXT);
        wPrev.setOnClickListener(v -> stepEpisode(-1));

        TextView wNext = makeChip("⏭", 0x33FFFFFF, COL_TEXT);
        wNext.setOnClickListener(v -> stepEpisode(1));

        TextView wTex = makeChip("Tex", 0x3300E5FF, 0xFF00E5FF);
        wTex.setOnClickListener(v -> toggleRendererMode());

        TextView wExt = makeChip("Ext", 0x33FFFFFF, COL_TEXT);
        wExt.setOnClickListener(v -> openInExternalPlayer());

        webTopBar.addView(wBack);
        webTopBar.addView(webTitleLabel);
        webTopBar.addView(wQual);
        if (isSeries) {
            webTopBar.addView(wPrev);
            webTopBar.addView(wNext);
        }
        webTopBar.addView(wTex);
        webTopBar.addView(wExt);
        rootLayout.addView(webTopBar);

        setContentView(rootLayout);

        updateHeaderAndEpisodeButtons();
        updateModeBtn();
        updateRendererUi();
    }

    private TextView makeChip(String text, int bg, int fg) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(fg);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setBackground(pillBg(bg, 0x33FFFFFF, 12));
        tv.setPadding(dp(8), dp(4), dp(8), dp(4));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        lp.leftMargin = dp(4);
        tv.setLayoutParams(lp);
        return tv;
    }

    private TextView makeControlCircle(String text, int sizeDp) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(COL_TEXT);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeDp >= 54 ? 18 : 12.5f);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setGravity(Gravity.CENTER);
        tv.setBackground(pillBg(0x99060913, 0x55FFFFFF, sizeDp / 2));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(sizeDp), dp(sizeDp));
        lp.leftMargin = dp(8);
        lp.rightMargin = dp(8);
        tv.setLayoutParams(lp);
        return tv;
    }

    private void updateModeBtn() {
        modeBtn.setText(preferProxyOnly ? "Proxy" : "Auto");
    }

    private void updateRendererUi() {
        renderBtn.setText(useWebPlayer ? "Web" : "Tex");
        if (useWebPlayer) {
            textureView.setVisibility(View.GONE);
            controlsOverlay.setVisibility(View.GONE);
            webTopBar.setVisibility(View.VISIBLE);
        } else {
            webTopBar.setVisibility(View.GONE);
            textureView.setVisibility(View.VISIBLE);
            controlsOverlay.setVisibility(controlsVisible ? View.VISIBLE : View.GONE);
        }
    }

    private void toggleRendererMode() {
        int pos = getCurrentPosSafe();
        useWebPlayer = !useWebPlayer;
        getSharedPreferences(PREFS_POS, Context.MODE_PRIVATE).edit().putBoolean(KEY_USE_WEB, useWebPlayer).apply();
        errorBox.setVisibility(View.GONE);
        updateRendererUi();
        Toast.makeText(this, useWebPlayer ? "Switched to Web HTML5 Player" : "Switched to TextureView Player", Toast.LENGTH_SHORT).show();
        startSelectedSource(pos);
    }

    private void openInExternalPlayer() {
        if (sources.isEmpty() || selectedSourceIndex < 0 || selectedSourceIndex >= sources.size()) return;
        Models.StreamSource src = sources.get(selectedSourceIndex);
        String extUrl = (src.proxyUrl != null && !src.proxyUrl.isEmpty())
                ? ApiClient.rewriteToActiveHost(src.proxyUrl)
                : src.directUrl;
        if (extUrl != null && extUrl.contains("/fetch?") && !extUrl.contains("dl=1")) {
            extUrl += "&dl=1";
        }
        if (extUrl == null || extUrl.isEmpty()) return;
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(Uri.parse(extUrl), "video/mp4");
            intent.putExtra("title", titleLabel.getText().toString());
            startActivity(Intent.createChooser(intent, "Open video with MX Player / VLC"));
        } catch (Exception e) {
            Toast.makeText(this, "No external video player installed", Toast.LENGTH_SHORT).show();
        }
    }

    private void updateHeaderAndEpisodeButtons() {
        String label = isSeries
                ? (baseTitle + " • S" + currentSeason + " E" + currentEpisode)
                : baseTitle;
        titleLabel.setText(label);
        webTitleLabel.setText(label);
        if (isSeries) {
            prevEpBtn.setVisibility(hasEpisodeStep(-1) ? View.VISIBLE : View.GONE);
            nextEpBtn.setVisibility(hasEpisodeStep(1) ? View.VISIBLE : View.GONE);
        } else {
            prevEpBtn.setVisibility(View.GONE);
            nextEpBtn.setVisibility(View.GONE);
        }
    }

    private boolean hasEpisodeStep(int delta) {
        if (!isSeries || episodeList == null || episodeList.length <= 1) return false;
        int idx = findEpisodeIndex();
        return idx >= 0 && (idx + delta) >= 0 && (idx + delta) < episodeList.length;
    }

    private int findEpisodeIndex() {
        if (episodeList == null) return -1;
        for (int i = 0; i < episodeList.length; i++) {
            if (episodeList[i] == currentEpisode) return i;
        }
        return -1;
    }

    private void stepEpisode(int delta) {
        if (!hasEpisodeStep(delta)) return;
        saveCurrentPosition();
        int nextIdx = findEpisodeIndex() + delta;
        currentEpisode = episodeList[nextIdx];
        updateHeaderAndEpisodeButtons();
        loadEpisodeStreams(true);
    }

    private void loadEpisodeStreams(final boolean restoreSavedPosition) {
        releasePlayer();
        destroyWebPlayer();
        errorBox.setVisibility(View.GONE);
        loadingText.setText(isSeries
                ? ("Loading S" + currentSeason + " E" + currentEpisode + "...")
                : "Loading stream...");
        loadingBox.setVisibility(View.VISIBLE);
        autoTriedProxyFallback = false;

        int se = isSeries ? currentSeason : 0;
        int ep = isSeries ? currentEpisode : 0;

        ApiClient.fetchResources(subjectId, detailPath, se, ep, new ApiClient.Callback<List<Models.StreamSource>>() {
            @Override
            public void onSuccess(List<Models.StreamSource> result) {
                if (isFinishing()) return;
                sources.clear();
                sources.addAll(result);
                if (sources.isEmpty()) {
                    loadingBox.setVisibility(View.GONE);
                    showError("No playable sources found for this title.");
                    return;
                }
                selectedSourceIndex = pickBestLiteQualityIndex(sources);
                int resumeMs = restoreSavedPosition ? loadSavedPosition() : 0;
                startSelectedSource(resumeMs);
            }

            @Override
            public void onError(String message) {
                if (isFinishing()) return;
                loadingBox.setVisibility(View.GONE);
                showError("Failed to fetch stream:\n" + message);
            }
        });
    }

    private int pickBestLiteQualityIndex(List<Models.StreamSource> list) {
        for (int i = 0; i < list.size(); i++) {
            if (list.get(i).resolution == 360) return i;
        }
        for (int i = 0; i < list.size(); i++) {
            if (list.get(i).resolution > 0 && list.get(i).resolution <= 480) return i;
        }
        return 0;
    }

    private void startSelectedSource(int seekMs) {
        if (sources.isEmpty() || selectedSourceIndex < 0 || selectedSourceIndex >= sources.size()) return;
        Models.StreamSource src = sources.get(selectedSourceIndex);
        qualityBtn.setText(src.resolution > 0 ? (src.resolution + "p") : "SD");

        pendingSeekMs = Math.max(0, seekMs);
        errorBox.setVisibility(View.GONE);

        if (useWebPlayer) {
            releasePlayer();
            startWebHtml5Player(src);
            return;
        }

        destroyWebPlayer();
        loadingText.setText("Buffering " + qualityBtn.getText() + "...");
        loadingBox.setVisibility(View.VISIBLE);

        if (!surfaceReady || activeSurface == null) {
            return;
        }
        prepareMediaPlayer(src);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void startWebHtml5Player(Models.StreamSource src) {
        destroyWebPlayer();
        loadingBox.setVisibility(View.GONE);
        try {
            if (proxy == null) {
                proxy = new LocalStreamProxy();
                proxy.start();
            }
            String localUrl = proxy.setTarget(src.directUrl, src.proxyUrl, preferProxyOnly);

            WebView wv = new WebView(this);
            wv.setBackgroundColor(Color.BLACK);
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
            );
            lp.topMargin = dp(38); // Leave room for compact webTopBar
            wv.setLayoutParams(lp);

            WebSettings s = wv.getSettings();
            s.setJavaScriptEnabled(true);
            s.setMediaPlaybackRequiresUserGesture(false);
            s.setDomStorageEnabled(true);
            s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

            wv.setWebChromeClient(new WebChromeClient());
            wv.setWebViewClient(new WebViewClient());
            wv.addJavascriptInterface(new Object() {
                @JavascriptInterface
                public void onProgress(int posMs, int durMs) {
                    webLastPosMs = posMs;
                    webLastDurMs = durMs;
                    if (posMs > 3000) {
                        savePositionValues(posMs, durMs);
                    }
                }
            }, "NxlyBridge");

            int startSec = Math.max(0, pendingSeekMs / 1000);
            String html = "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                    + "<style>html,body{margin:0;padding:0;background:#000;width:100%;height:100%;overflow:hidden;display:flex;align-items:center;justify-content:center;}"
                    + "video{width:100%;height:100%;background:#000;object-fit:contain;}</style></head><body>"
                    + "<video id='v' controls autoplay playsinline preload='auto' src='" + localUrl + "'></video>"
                    + "<script>var v=document.getElementById('v'),lt=0;"
                    + "v.addEventListener('loadedmetadata',function(){if(" + startSec + ">3&&v.duration>" + startSec + "+3){v.currentTime=" + startSec + ";}v.play();});"
                    + "v.addEventListener('timeupdate',function(){var n=Date.now();if(n-lt>4000){lt=n;try{NxlyBridge.onProgress(Math.floor(v.currentTime*1000),Math.floor((v.duration||0)*1000));}catch(e){}}});"
                    + "v.addEventListener('pause',function(){try{NxlyBridge.onProgress(Math.floor(v.currentTime*1000),Math.floor((v.duration||0)*1000));}catch(e){}});"
                    + "</script></body></html>";

            videoHost.addView(wv);
            webVideoView = wv;
            wv.loadDataWithBaseURL("http://127.0.0.1/", html, "text/html", "UTF-8", null);
        } catch (Throwable e) {
            showError("Web player failed:\n" + e.getMessage());
        }
    }

    private void destroyWebPlayer() {
        if (webVideoView != null) {
            try {
                webVideoView.stopLoading();
                webVideoView.loadUrl("about:blank");
                videoHost.removeView(webVideoView);
                webVideoView.destroy();
            } catch (Exception ignored) {}
            webVideoView = null;
        }
    }

    private void prepareMediaPlayer(Models.StreamSource src) {
        releasePlayer();
        try {
            if (proxy == null) {
                proxy = new LocalStreamProxy();
                proxy.start();
            }
            String localUrl = proxy.setTarget(src.directUrl, src.proxyUrl, preferProxyOnly);

            MediaPlayer mp = new MediaPlayer();
            mp.setAudioStreamType(AudioManager.STREAM_MUSIC);
            mp.setSurface(activeSurface);
            mp.setScreenOnWhilePlaying(true);

            mp.setOnPreparedListener(p -> {
                if (isFinishing()) return;
                playerPrepared = true;
                loadingBox.setVisibility(View.GONE);
                videoWidth = p.getVideoWidth() > 0 ? p.getVideoWidth() : 16;
                videoHeight = p.getVideoHeight() > 0 ? p.getVideoHeight() : 9;
                applyTextureTransform();
                if (pendingSeekMs > 1500 && pendingSeekMs < p.getDuration() - 3000) {
                    try { p.seekTo(pendingSeekMs); } catch (Exception ignored) {}
                }
                pendingSeekMs = 0;
                p.start();
                updatePlayPauseIcon();
                scheduleHideControls();
            });

            mp.setOnVideoSizeChangedListener((p, w, h) -> {
                if (w > 0 && h > 0) {
                    videoWidth = w;
                    videoHeight = h;
                    applyTextureTransform();
                }
            });

            mp.setOnInfoListener((p, what, extra) -> {
                if (what == MediaPlayer.MEDIA_INFO_BUFFERING_START) {
                    loadingText.setText("Buffering...");
                    loadingBox.setVisibility(View.VISIBLE);
                } else if (what == MediaPlayer.MEDIA_INFO_BUFFERING_END || what == MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START) {
                    loadingBox.setVisibility(View.GONE);
                }
                return false;
            });

            mp.setOnBufferingUpdateListener((p, percent) -> {
                if (seekBar != null) {
                    seekBar.setSecondaryProgress(percent * 10);
                }
            });

            mp.setOnCompletionListener(p -> {
                clearSavedPosition();
                if (isSeries && hasEpisodeStep(1)) {
                    Toast.makeText(this, "Playing next episode...", Toast.LENGTH_SHORT).show();
                    stepEpisode(1);
                } else {
                    updatePlayPauseIcon();
                    setControlsVisible(true);
                }
            });

            mp.setOnErrorListener((p, what, extra) -> {
                playerPrepared = false;
                if (!preferProxyOnly && !autoTriedProxyFallback) {
                    autoTriedProxyFallback = true;
                    preferProxyOnly = true;
                    updateModeBtn();
                    loadingText.setText("Switching to Proxy...");
                    startSelectedSource(pendingSeekMs);
                    return true;
                }
                loadingBox.setVisibility(View.GONE);
                showError("Playback error (" + what + "/" + extra + ").\nTap Try Web or MX / VLC.");
                return true;
            });

            mp.setDataSource(localUrl);
            mp.prepareAsync();
            mediaPlayer = mp;
        } catch (Throwable e) {
            loadingBox.setVisibility(View.GONE);
            showError("Cannot start player:\n" + e.getMessage());
        }
    }

    private void releasePlayer() {
        playerPrepared = false;
        if (mediaPlayer != null) {
            try { mediaPlayer.stop(); } catch (Exception ignored) {}
            try { mediaPlayer.reset(); } catch (Exception ignored) {}
            try { mediaPlayer.release(); } catch (Exception ignored) {}
            mediaPlayer = null;
        }
    }

    private void applyTextureTransform() {
        int viewW = textureView.getWidth();
        int viewH = textureView.getHeight();
        if (viewW <= 0 || viewH <= 0 || videoWidth <= 0 || videoHeight <= 0) return;

        float viewRatio = (float) viewW / (float) viewH;
        float videoRatio = (float) videoWidth / (float) videoHeight;

        float scaleX = 1f;
        float scaleY = 1f;

        if (fillScreen) {
            if (videoRatio > viewRatio) {
                scaleX = videoRatio / viewRatio;
            } else {
                scaleY = viewRatio / videoRatio;
            }
        } else {
            if (videoRatio > viewRatio) {
                scaleY = viewRatio / videoRatio;
            } else {
                scaleX = videoRatio / viewRatio;
            }
        }

        Matrix matrix = new Matrix();
        matrix.setScale(scaleX, scaleY, viewW / 2f, viewH / 2f);
        textureView.setTransform(matrix);
    }

    private void showQualityPicker() {
        if (sources.isEmpty()) return;
        String[] labels = new String[sources.size()];
        for (int i = 0; i < sources.size(); i++) {
            labels[i] = sources.get(i).getLabel() + (i == selectedSourceIndex ? "  ✓" : "");
        }
        new AlertDialog.Builder(this)
                .setTitle("Select Quality (360p best for GT-S7580)")
                .setItems(labels, (dialog, which) -> {
                    if (which != selectedSourceIndex) {
                        int pos = getCurrentPosSafe();
                        selectedSourceIndex = which;
                        autoTriedProxyFallback = false;
                        startSelectedSource(pos);
                    }
                })
                .show();
    }

    private void togglePlayPause() {
        if (mediaPlayer == null || !playerPrepared) return;
        try {
            if (mediaPlayer.isPlaying()) {
                mediaPlayer.pause();
            } else {
                mediaPlayer.start();
            }
            updatePlayPauseIcon();
            scheduleHideControls();
        } catch (Exception ignored) {}
    }

    private void seekBy(int deltaMs) {
        if (mediaPlayer == null || !playerPrepared) return;
        try {
            int dur = mediaPlayer.getDuration();
            int next = mediaPlayer.getCurrentPosition() + deltaMs;
            if (next < 0) next = 0;
            if (dur > 0 && next > dur) next = dur;
            mediaPlayer.seekTo(next);
            updateProgressUi();
            scheduleHideControls();
        } catch (Exception ignored) {}
    }

    private void updatePlayPauseIcon() {
        boolean playing = false;
        try {
            playing = (mediaPlayer != null && playerPrepared && mediaPlayer.isPlaying());
        } catch (Exception ignored) {}
        playPauseBtn.setText(playing ? "❚❚" : "▶");
    }

    private void updateProgressUi() {
        if (useWebPlayer || mediaPlayer == null || !playerPrepared || isDraggingSeek) return;
        try {
            int pos = mediaPlayer.getCurrentPosition();
            int dur = mediaPlayer.getDuration();
            if (dur > 0) {
                currentTimeView.setText(formatTime(pos));
                totalTimeView.setText(formatTime(dur));
                seekBar.setProgress((int) ((pos * 1000L) / dur));
                long now = System.currentTimeMillis();
                if (pos > 3000 && (now - lastPeriodicSaveMs) >= 10000L) {
                    lastPeriodicSaveMs = now;
                    savePositionValues(pos, dur);
                }
            }
        } catch (Exception ignored) {}
    }

    private int getCurrentPosSafe() {
        if (useWebPlayer && webLastPosMs > 0) return webLastPosMs;
        if (mediaPlayer != null && playerPrepared) {
            try { return Math.max(0, mediaPlayer.getCurrentPosition()); } catch (Exception ignored) {}
        }
        return pendingSeekMs;
    }

    private int getCurrentDurSafe() {
        if (useWebPlayer && webLastDurMs > 0) return webLastDurMs;
        if (mediaPlayer != null && playerPrepared) {
            try { return Math.max(0, mediaPlayer.getDuration()); } catch (Exception ignored) {}
        }
        return 0;
    }

    private String positionKey() {
        return subjectId + "_" + currentSeason + "_" + currentEpisode;
    }

    private void savePositionValues(int pos, int dur) {
        if (pos > 3000 && !subjectId.isEmpty()) {
            SharedPreferences sp = getSharedPreferences(PREFS_POS, Context.MODE_PRIVATE);
            sp.edit().putInt(positionKey(), pos).apply();
            WatchHistory.save(
                    this,
                    subjectId,
                    detailPath,
                    baseTitle,
                    coverUrl,
                    isSeries,
                    currentSeason,
                    currentEpisode,
                    pos,
                    dur
            );
        }
    }

    private void saveCurrentPosition() {
        savePositionValues(getCurrentPosSafe(), getCurrentDurSafe());
    }

    private int loadSavedPosition() {
        if (initialResumeMs > 0) {
            int val = initialResumeMs;
            initialResumeMs = 0;
            return val;
        }
        if (subjectId.isEmpty()) return 0;
        SharedPreferences sp = getSharedPreferences(PREFS_POS, Context.MODE_PRIVATE);
        int epSaved = sp.getInt(positionKey(), 0);
        if (epSaved > 0) return epSaved;
        WatchHistory.Entry entry = WatchHistory.findBySubject(this, subjectId);
        if (entry != null && entry.season == currentSeason && entry.episode == currentEpisode) {
            return entry.positionMs;
        }
        return 0;
    }

    private void clearSavedPosition() {
        if (subjectId.isEmpty()) return;
        SharedPreferences sp = getSharedPreferences(PREFS_POS, Context.MODE_PRIVATE);
        sp.edit().remove(positionKey()).apply();
        if (!isSeries) {
            WatchHistory.remove(this, subjectId);
        }
    }

    private void setControlsVisible(boolean visible) {
        controlsVisible = visible;
        if (!useWebPlayer) {
            controlsOverlay.setVisibility(visible ? View.VISIBLE : View.GONE);
            if (visible) scheduleHideControls();
        }
    }

    private void scheduleHideControls() {
        handler.removeCallbacks(hideControlsRunnable);
        handler.postDelayed(hideControlsRunnable, 4000L);
    }

    private void showError(String msg) {
        errorMsgView.setText(msg);
        errorBox.setVisibility(View.VISIBLE);
        if (!useWebPlayer) setControlsVisible(true);
    }

    private static String formatTime(int ms) {
        int totalSec = Math.max(0, ms / 1000);
        int h = totalSec / 3600;
        int m = (totalSec % 3600) / 60;
        int s = totalSec % 60;
        if (h > 0) return String.format(Locale.US, "%d:%02d:%02d", h, m, s);
        return String.format(Locale.US, "%02d:%02d", m, s);
    }

    @Override
    public void onSurfaceTextureAvailable(SurfaceTexture surface, int width, int height) {
        surfaceReady = true;
        if (activeSurface != null) {
            try { activeSurface.release(); } catch (Exception ignored) {}
        }
        activeSurface = new Surface(surface);
        if (useWebPlayer) return;

        if (mediaPlayer != null) {
            try { mediaPlayer.setSurface(activeSurface); } catch (Exception ignored) {}
            applyTextureTransform();
        } else if (!sources.isEmpty() && selectedSourceIndex >= 0 && selectedSourceIndex < sources.size()) {
            prepareMediaPlayer(sources.get(selectedSourceIndex));
        }
    }

    @Override
    public void onSurfaceTextureSizeChanged(SurfaceTexture surface, int width, int height) {
        applyTextureTransform();
    }

    @Override
    public boolean onSurfaceTextureDestroyed(SurfaceTexture surface) {
        surfaceReady = false;
        if (mediaPlayer != null) {
            try { mediaPlayer.setSurface(null); } catch (Exception ignored) {}
        }
        if (activeSurface != null) {
            try { activeSurface.release(); } catch (Exception ignored) {}
            activeSurface = null;
        }
        return true;
    }

    @Override
    public void onSurfaceTextureUpdated(SurfaceTexture surface) {
        // Frame rendered cleanly to GPU texture
    }
}
