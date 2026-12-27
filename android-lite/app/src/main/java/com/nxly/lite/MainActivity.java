package com.nxly.lite;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.GridView;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * Ultra-lite Home, Movies, TV Series & Search screen built with pure Android Views.
 * Optimized for 768 MB RAM & 480x800 WVGA displays (Samsung GT-S7580 / Android 7.1.2).
 */
public class MainActivity extends Activity {

    private static final int MODE_HOME = 0;
    private static final int MODE_MOVIES = 1;
    private static final int MODE_SERIES = 2;
    private static final int MODE_SEARCH = 3;

    private static final int COL_BG = 0xFF070B14;
    private static final int COL_CARD = 0xFF10182C;
    private static final int COL_INPUT = 0xFF131D35;
    private static final int COL_ACCENT = 0xFF10F5C4;
    private static final int COL_TEXT = 0xFFF8FAFC;
    private static final int COL_MUTED = 0xFF94A3B8;

    private EditText searchInput;
    private TextView clearSearchBtn;
    private TextView tabHome;
    private TextView tabMovies;
    private TextView tabSeries;
    private LinearLayout continueSection;
    private LinearLayout continueRow;
    private TextView statusLabel;
    private GridView gridView;
    private ProgressBar progressBar;
    private LinearLayout errorBox;
    private TextView errorText;
    private Button loadMoreBtn;

    private final List<Models.MediaItem> items = new ArrayList<>();
    private MediaGridAdapter adapter;

    private int currentMode = MODE_HOME;
    private int currentPage = 1;
    private String currentQuery = "";
    private boolean isLoading = false;
    private int requestSeq = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
        loadHome();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshContinueWatching();
    }

    @Override
    public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        if (level >= TRIM_MEMORY_MODERATE) {
            ImageLoader.clearMemory();
        }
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

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(COL_BG);

        // Top Brand Header
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(12), dp(10), dp(12), dp(6));

        TextView brand = new TextView(this);
        brand.setText("NXLY ");
        brand.setTextColor(COL_TEXT);
        brand.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        brand.setTypeface(null, Typeface.BOLD);

        TextView brandAccent = new TextView(this);
        brandAccent.setText("LITE");
        brandAccent.setTextColor(COL_ACCENT);
        brandAccent.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        brandAccent.setTypeface(null, Typeface.BOLD);

        TextView badge = new TextView(this);
        badge.setText("Movies & Series");
        badge.setTextColor(COL_MUTED);
        badge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        LinearLayout.LayoutParams badgeLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f
        );
        badge.setGravity(Gravity.END);
        badge.setLayoutParams(badgeLp);

        header.addView(brand);
        header.addView(brandAccent);
        header.addView(badge);
        root.addView(header);

        // Search Row
        LinearLayout searchRow = new LinearLayout(this);
        searchRow.setOrientation(LinearLayout.HORIZONTAL);
        searchRow.setGravity(Gravity.CENTER_VERTICAL);
        searchRow.setPadding(dp(10), dp(2), dp(10), dp(8));

        LinearLayout inputWrap = new LinearLayout(this);
        inputWrap.setOrientation(LinearLayout.HORIZONTAL);
        inputWrap.setGravity(Gravity.CENTER_VERTICAL);
        inputWrap.setBackground(pillBg(COL_INPUT, 0x33FFFFFF, 22));
        inputWrap.setPadding(dp(12), dp(2), dp(6), dp(2));
        LinearLayout.LayoutParams inputWrapLp = new LinearLayout.LayoutParams(
                0, dp(40), 1f
        );
        inputWrap.setLayoutParams(inputWrapLp);

        searchInput = new EditText(this);
        searchInput.setHint("Search movies, series...");
        searchInput.setHintTextColor(COL_MUTED);
        searchInput.setTextColor(COL_TEXT);
        searchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        searchInput.setSingleLine(true);
        searchInput.setBackgroundColor(Color.TRANSPARENT);
        searchInput.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        searchInput.setLayoutParams(new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.MATCH_PARENT, 1f
        ));
        searchInput.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH ||
                    (event != null && event.getKeyCode() == KeyEvent.KEYCODE_ENTER && event.getAction() == KeyEvent.ACTION_DOWN)) {
                triggerSearch();
                return true;
            }
            return false;
        });

        clearSearchBtn = new TextView(this);
        clearSearchBtn.setText("✕");
        clearSearchBtn.setTextColor(COL_MUTED);
        clearSearchBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        clearSearchBtn.setPadding(dp(8), dp(4), dp(8), dp(4));
        clearSearchBtn.setVisibility(View.GONE);
        clearSearchBtn.setOnClickListener(v -> {
            searchInput.setText("");
            clearSearchBtn.setVisibility(View.GONE);
            if (currentMode == MODE_SEARCH) {
                loadHome();
            }
        });

        inputWrap.addView(searchInput);
        inputWrap.addView(clearSearchBtn);

        TextView searchBtn = new TextView(this);
        searchBtn.setText("Search");
        searchBtn.setTextColor(0xFF041019);
        searchBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        searchBtn.setTypeface(null, Typeface.BOLD);
        searchBtn.setGravity(Gravity.CENTER);
        searchBtn.setBackground(pillBg(COL_ACCENT, 0, 20));
        searchBtn.setPadding(dp(14), 0, dp(14), 0);
        LinearLayout.LayoutParams sBtnLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(40)
        );
        sBtnLp.leftMargin = dp(6);
        searchBtn.setLayoutParams(sBtnLp);
        searchBtn.setOnClickListener(v -> triggerSearch());

        searchRow.addView(inputWrap);
        searchRow.addView(searchBtn);
        root.addView(searchRow);

        // Tabs Row: Home | Movies | TV Series
        LinearLayout tabsRow = new LinearLayout(this);
        tabsRow.setOrientation(LinearLayout.HORIZONTAL);
        tabsRow.setPadding(dp(10), 0, dp(10), dp(8));

        tabHome = makeTab("Home");
        tabMovies = makeTab("Movies");
        tabSeries = makeTab("TV Series");

        tabHome.setOnClickListener(v -> loadHome());
        tabMovies.setOnClickListener(v -> loadBrowse(MODE_MOVIES, 1, false));
        tabSeries.setOnClickListener(v -> loadBrowse(MODE_SERIES, 1, false));

        tabsRow.addView(tabHome);
        tabsRow.addView(tabMovies);
        tabsRow.addView(tabSeries);
        root.addView(tabsRow);

        // Continue Watching Strip (visible on Home when watch history exists)
        continueSection = new LinearLayout(this);
        continueSection.setOrientation(LinearLayout.VERTICAL);
        continueSection.setPadding(dp(10), 0, dp(10), dp(6));
        continueSection.setVisibility(View.GONE);

        TextView cwHeader = new TextView(this);
        cwHeader.setText("▶ Continue Watching");
        cwHeader.setTextColor(COL_ACCENT);
        cwHeader.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        cwHeader.setTypeface(null, Typeface.BOLD);
        cwHeader.setPadding(dp(2), 0, 0, dp(5));
        continueSection.addView(cwHeader);

        HorizontalScrollView cwScroll = new HorizontalScrollView(this);
        cwScroll.setHorizontalScrollBarEnabled(false);
        continueRow = new LinearLayout(this);
        continueRow.setOrientation(LinearLayout.HORIZONTAL);
        cwScroll.addView(continueRow);
        continueSection.addView(cwScroll);
        root.addView(continueSection);

        statusLabel = new TextView(this);
        statusLabel.setTextColor(COL_MUTED);
        statusLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        statusLabel.setPadding(dp(12), 0, dp(12), dp(6));
        root.addView(statusLabel);

        // Main content container (Grid + Loading + Error)
        FrameLayout contentFrame = new FrameLayout(this);
        contentFrame.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ));

        int screenWidthDp = getResources().getConfiguration().screenWidthDp;
        int cols = screenWidthDp >= 520 ? 3 : 2;

        gridView = new GridView(this);
        gridView.setNumColumns(cols);
        gridView.setHorizontalSpacing(dp(8));
        gridView.setVerticalSpacing(dp(10));
        gridView.setPadding(dp(10), dp(2), dp(10), dp(10));
        gridView.setClipToPadding(false);
        gridView.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        adapter = new MediaGridAdapter();
        gridView.setAdapter(adapter);
        gridView.setOnItemClickListener((parent, view, position, id) -> {
            if (position >= 0 && position < items.size()) {
                openDetail(items.get(position));
            }
        });
        contentFrame.addView(gridView);

        progressBar = new ProgressBar(this);
        FrameLayout.LayoutParams pbLp = new FrameLayout.LayoutParams(dp(40), dp(40));
        pbLp.gravity = Gravity.CENTER;
        progressBar.setLayoutParams(pbLp);
        progressBar.setVisibility(View.GONE);
        contentFrame.addView(progressBar);

        errorBox = new LinearLayout(this);
        errorBox.setOrientation(LinearLayout.VERTICAL);
        errorBox.setGravity(Gravity.CENTER);
        errorBox.setPadding(dp(24), dp(24), dp(24), dp(24));
        errorBox.setVisibility(View.GONE);

        errorText = new TextView(this);
        errorText.setTextColor(COL_MUTED);
        errorText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        errorText.setGravity(Gravity.CENTER);

        Button retryBtn = new Button(this);
        retryBtn.setText("Retry");
        retryBtn.setTextColor(0xFF041019);
        retryBtn.setBackground(pillBg(COL_ACCENT, 0, 18));
        LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(38)
        );
        rLp.topMargin = dp(12);
        retryBtn.setLayoutParams(rLp);
        retryBtn.setPadding(dp(22), 0, dp(22), 0);
        retryBtn.setOnClickListener(v -> reloadCurrent());

        errorBox.addView(errorText);
        errorBox.addView(retryBtn);
        contentFrame.addView(errorBox);

        root.addView(contentFrame);

        // Bottom Load More button
        loadMoreBtn = new Button(this);
        loadMoreBtn.setText("Load More");
        loadMoreBtn.setTextColor(COL_ACCENT);
        loadMoreBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        loadMoreBtn.setBackground(pillBg(COL_CARD, 0x4410F5C4, 0));
        loadMoreBtn.setVisibility(View.GONE);
        loadMoreBtn.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42)
        ));
        loadMoreBtn.setOnClickListener(v -> loadNextPage());
        root.addView(loadMoreBtn);

        setContentView(root);
        updateTabStyles();
    }

    private TextView makeTab(String title) {
        TextView tv = new TextView(this);
        tv.setText(title);
        tv.setGravity(Gravity.CENTER);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tv.setTypeface(null, Typeface.BOLD);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(34), 1f);
        lp.leftMargin = dp(3);
        lp.rightMargin = dp(3);
        tv.setLayoutParams(lp);
        return tv;
    }

    private void updateTabStyles() {
        styleTab(tabHome, currentMode == MODE_HOME);
        styleTab(tabMovies, currentMode == MODE_MOVIES);
        styleTab(tabSeries, currentMode == MODE_SERIES);
        refreshContinueWatching();
    }

    private void refreshContinueWatching() {
        if (continueSection == null || continueRow == null) return;
        if (currentMode != MODE_HOME) {
            continueSection.setVisibility(View.GONE);
            return;
        }
        List<WatchHistory.Entry> history = WatchHistory.getAll(this);
        continueRow.removeAllViews();
        if (history.isEmpty()) {
            continueSection.setVisibility(View.GONE);
            return;
        }
        continueSection.setVisibility(View.VISIBLE);
        for (final WatchHistory.Entry e : history) {
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setBackground(pillBg(COL_CARD, 0x3310F5C4, 10));
            card.setPadding(dp(5), dp(5), dp(5), dp(6));
            LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(dp(132), ViewGroup.LayoutParams.WRAP_CONTENT);
            cLp.rightMargin = dp(8);
            card.setLayoutParams(cLp);

            FrameLayout thumbBox = new FrameLayout(this);
            thumbBox.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(76)));
            thumbBox.setBackgroundColor(0xFF0A1020);

            ImageView img = new ImageView(this);
            img.setScaleType(ImageView.ScaleType.CENTER_CROP);
            img.setLayoutParams(new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
            ));
            ImageLoader.load(img, e.coverUrl, dp(132), dp(76));
            thumbBox.addView(img);

            TextView playIcon = new TextView(this);
            playIcon.setText("▶");
            playIcon.setTextColor(0xFF041019);
            playIcon.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            playIcon.setGravity(Gravity.CENTER);
            playIcon.setBackground(pillBg(0xDD10F5C4, 0, 14));
            FrameLayout.LayoutParams piLp = new FrameLayout.LayoutParams(dp(26), dp(26));
            piLp.gravity = Gravity.CENTER;
            playIcon.setLayoutParams(piLp);
            thumbBox.addView(playIcon);

            TextView removeBtn = new TextView(this);
            removeBtn.setText("✕");
            removeBtn.setTextColor(COL_TEXT);
            removeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10);
            removeBtn.setGravity(Gravity.CENTER);
            removeBtn.setBackground(pillBg(0xBB060913, 0, 9));
            FrameLayout.LayoutParams rmLp = new FrameLayout.LayoutParams(dp(20), dp(20));
            rmLp.gravity = Gravity.TOP | Gravity.END;
            rmLp.setMargins(0, dp(3), dp(3), 0);
            removeBtn.setLayoutParams(rmLp);
            removeBtn.setOnClickListener(v -> {
                WatchHistory.remove(MainActivity.this, e.subjectId);
                refreshContinueWatching();
            });
            thumbBox.addView(removeBtn);

            // Progress bar along bottom of thumbnail
            int pct = e.getPercent();
            if (pct > 0) {
                FrameLayout barTrack = new FrameLayout(this);
                barTrack.setBackgroundColor(0x66FFFFFF);
                FrameLayout.LayoutParams btLp = new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, dp(3)
                );
                btLp.gravity = Gravity.BOTTOM;
                barTrack.setLayoutParams(btLp);

                View barFill = new View(this);
                barFill.setBackgroundColor(COL_ACCENT);
                int fillPx = Math.max(dp(6), (dp(122) * pct) / 100);
                barFill.setLayoutParams(new FrameLayout.LayoutParams(fillPx, dp(3)));
                barTrack.addView(barFill);
                thumbBox.addView(barTrack);
            }

            card.addView(thumbBox);

            TextView titleTv = new TextView(this);
            titleTv.setText(e.title);
            titleTv.setTextColor(COL_TEXT);
            titleTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
            titleTv.setTypeface(null, Typeface.BOLD);
            titleTv.setSingleLine(true);
            titleTv.setEllipsize(TextUtils.TruncateAt.END);
            titleTv.setPadding(dp(2), dp(5), dp(2), dp(1));
            card.addView(titleTv);

            TextView subTv = new TextView(this);
            subTv.setText(e.getSubtitle());
            subTv.setTextColor(COL_ACCENT);
            subTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10f);
            subTv.setSingleLine(true);
            subTv.setPadding(dp(2), 0, dp(2), 0);
            card.addView(subTv);

            card.setOnClickListener(v -> {
                Intent pIntent = new Intent(MainActivity.this, PlayerActivity.class);
                pIntent.putExtra("subjectId", e.subjectId);
                pIntent.putExtra("detailPath", e.detailPath);
                pIntent.putExtra("title", e.title);
                pIntent.putExtra("coverUrl", e.coverUrl);
                pIntent.putExtra("isSeries", e.isSeries);
                pIntent.putExtra("season", e.season);
                pIntent.putExtra("episode", e.episode);
                pIntent.putExtra("resumePositionMs", e.positionMs);
                startActivity(pIntent);
            });

            continueRow.addView(card);
        }
    }

    private void styleTab(TextView tv, boolean active) {
        if (active) {
            tv.setBackground(pillBg(0x2A10F5C4, COL_ACCENT, 16));
            tv.setTextColor(COL_ACCENT);
        } else {
            tv.setBackground(pillBg(COL_CARD, 0x1FFFFFFF, 16));
            tv.setTextColor(COL_MUTED);
        }
    }

    private void hideKeyboard() {
        try {
            InputMethodManager imm = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            if (imm != null && searchInput != null) {
                imm.hideSoftInputFromWindow(searchInput.getWindowToken(), 0);
            }
        } catch (Exception ignored) {}
    }

    private void triggerSearch() {
        String q = searchInput.getText() != null ? searchInput.getText().toString().trim() : "";
        if (q.isEmpty()) {
            loadHome();
            return;
        }
        hideKeyboard();
        clearSearchBtn.setVisibility(View.VISIBLE);
        currentQuery = q;
        loadSearch(q, 1, false);
    }

    private void reloadCurrent() {
        if (currentMode == MODE_HOME) loadHome();
        else if (currentMode == MODE_MOVIES) loadBrowse(MODE_MOVIES, 1, false);
        else if (currentMode == MODE_SERIES) loadBrowse(MODE_SERIES, 1, false);
        else if (currentMode == MODE_SEARCH && !currentQuery.isEmpty()) loadSearch(currentQuery, 1, false);
    }

    private void loadNextPage() {
        if (isLoading) return;
        int next = currentPage + 1;
        if (currentMode == MODE_MOVIES) loadBrowse(MODE_MOVIES, next, true);
        else if (currentMode == MODE_SERIES) loadBrowse(MODE_SERIES, next, true);
        else if (currentMode == MODE_SEARCH) loadSearch(currentQuery, next, true);
    }

    private void setLoadingState(boolean loading, boolean append) {
        isLoading = loading;
        if (loading) {
            errorBox.setVisibility(View.GONE);
            if (!append) {
                progressBar.setVisibility(View.VISIBLE);
                loadMoreBtn.setVisibility(View.GONE);
            } else {
                loadMoreBtn.setText("Loading...");
                loadMoreBtn.setEnabled(false);
            }
        } else {
            progressBar.setVisibility(View.GONE);
            loadMoreBtn.setText("Load More");
            loadMoreBtn.setEnabled(true);
        }
    }

    private void loadHome() {
        currentMode = MODE_HOME;
        currentPage = 1;
        updateTabStyles();
        statusLabel.setText("Trending Movies & TV Series");
        final int seq = ++requestSeq;
        setLoadingState(true, false);

        ApiClient.fetchHome(new ApiClient.Callback<List<Models.MediaItem>>() {
            @Override
            public void onSuccess(List<Models.MediaItem> result) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, false);
                items.clear();
                items.addAll(result);
                adapter.notifyDataSetChanged();
                gridView.setSelection(0);
                loadMoreBtn.setVisibility(View.GONE);
                if (items.isEmpty()) {
                    showError("No items found. Tap Retry.");
                } else {
                    statusLabel.setText("Trending (" + items.size() + " titles)");
                }
            }

            @Override
            public void onError(String message) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, false);
                showError("Connection error: " + message);
            }
        });
    }

    private void loadBrowse(final int mode, final int page, final boolean append) {
        currentMode = mode;
        currentPage = page;
        updateTabStyles();
        final int subjectType = (mode == MODE_SERIES) ? 2 : 1;
        final String label = (mode == MODE_SERIES) ? "TV Series" : "Movies";
        if (!append) statusLabel.setText("Loading " + label + "...");
        final int seq = ++requestSeq;
        setLoadingState(true, append);

        ApiClient.fetchBrowse(subjectType, page, new ApiClient.Callback<List<Models.MediaItem>>() {
            @Override
            public void onSuccess(List<Models.MediaItem> result) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, append);
                if (!append) {
                    items.clear();
                    gridView.setSelection(0);
                }
                items.addAll(result);
                adapter.notifyDataSetChanged();
                statusLabel.setText(label + " • " + items.size() + " loaded");
                loadMoreBtn.setVisibility(result.size() >= 12 ? View.VISIBLE : View.GONE);
                if (items.isEmpty()) {
                    showError("No " + label + " found.");
                }
            }

            @Override
            public void onError(String message) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, append);
                if (!append) showError("Failed to load " + label + ": " + message);
            }
        });
    }

    private void loadSearch(final String query, final int page, final boolean append) {
        currentMode = MODE_SEARCH;
        currentPage = page;
        updateTabStyles();
        if (!append) statusLabel.setText("Searching \"" + query + "\"...");
        final int seq = ++requestSeq;
        setLoadingState(true, append);

        ApiClient.search(query, page, 0, new ApiClient.Callback<List<Models.MediaItem>>() {
            @Override
            public void onSuccess(List<Models.MediaItem> result) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, append);
                if (!append) {
                    items.clear();
                    gridView.setSelection(0);
                }
                items.addAll(result);
                adapter.notifyDataSetChanged();
                statusLabel.setText("Results for \"" + query + "\" (" + items.size() + ")");
                loadMoreBtn.setVisibility(result.size() >= 12 ? View.VISIBLE : View.GONE);
                if (items.isEmpty()) {
                    showError("No movies or series found for \"" + query + "\".");
                }
            }

            @Override
            public void onError(String message) {
                if (seq != requestSeq || isFinishing()) return;
                setLoadingState(false, append);
                if (!append) showError("Search failed: " + message);
            }
        });
    }

    private void showError(String msg) {
        errorText.setText(msg);
        errorBox.setVisibility(View.VISIBLE);
    }

    private void openDetail(Models.MediaItem item) {
        Intent intent = new Intent(this, DetailActivity.class);
        intent.putExtra("subjectId", item.subjectId);
        intent.putExtra("detailPath", item.detailPath);
        intent.putExtra("title", item.title);
        intent.putExtra("coverUrl", item.coverUrl);
        intent.putExtra("subjectType", item.subjectType);
        startActivity(intent);
    }

    private final class MediaGridAdapter extends BaseAdapter {
        @Override
        public int getCount() {
            return items.size();
        }

        @Override
        public Object getItem(int position) {
            return items.get(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            ViewHolder h;
            if (convertView == null) {
                LinearLayout card = new LinearLayout(MainActivity.this);
                card.setOrientation(LinearLayout.VERTICAL);
                card.setBackground(pillBg(COL_CARD, 0x1AFFFFFF, 10));
                card.setPadding(dp(5), dp(5), dp(5), dp(7));

                FrameLayout imgBox = new FrameLayout(MainActivity.this);
                imgBox.setLayoutParams(new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, dp(175)
                ));
                imgBox.setBackgroundColor(0xFF0A1020);

                ImageView poster = new ImageView(MainActivity.this);
                poster.setScaleType(ImageView.ScaleType.CENTER_CROP);
                poster.setLayoutParams(new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
                ));
                imgBox.addView(poster);

                TextView typeBadge = new TextView(MainActivity.this);
                typeBadge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 9.5f);
                typeBadge.setTypeface(null, Typeface.BOLD);
                typeBadge.setPadding(dp(5), dp(2), dp(5), dp(2));
                FrameLayout.LayoutParams tbLp = new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
                );
                tbLp.gravity = Gravity.TOP | Gravity.START;
                tbLp.setMargins(dp(4), dp(4), 0, 0);
                typeBadge.setLayoutParams(tbLp);
                imgBox.addView(typeBadge);

                TextView ratingBadge = new TextView(MainActivity.this);
                ratingBadge.setTextColor(0xFFFFC107);
                ratingBadge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10);
                ratingBadge.setTypeface(null, Typeface.BOLD);
                ratingBadge.setBackground(pillBg(0xCC060913, 0, 4));
                ratingBadge.setPadding(dp(5), dp(1), dp(5), dp(1));
                FrameLayout.LayoutParams rbLp = new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
                );
                rbLp.gravity = Gravity.TOP | Gravity.END;
                rbLp.setMargins(0, dp(4), dp(4), 0);
                ratingBadge.setLayoutParams(rbLp);
                imgBox.addView(ratingBadge);

                card.addView(imgBox);

                TextView title = new TextView(MainActivity.this);
                title.setTextColor(COL_TEXT);
                title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
                title.setTypeface(null, Typeface.BOLD);
                title.setMaxLines(2);
                title.setEllipsize(TextUtils.TruncateAt.END);
                title.setPadding(dp(3), dp(6), dp(3), dp(2));
                card.addView(title);

                TextView meta = new TextView(MainActivity.this);
                meta.setTextColor(COL_MUTED);
                meta.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f);
                meta.setSingleLine(true);
                meta.setPadding(dp(3), 0, dp(3), 0);
                card.addView(meta);

                h = new ViewHolder(poster, typeBadge, ratingBadge, title, meta);
                card.setTag(h);
                convertView = card;
            } else {
                h = (ViewHolder) convertView.getTag();
            }

            Models.MediaItem item = items.get(position);
            h.title.setText(item.title);
            StringBuilder metaText = new StringBuilder();
            if (!item.year.isEmpty()) metaText.append(item.year);
            if (!item.genre.isEmpty()) {
                if (metaText.length() > 0) metaText.append(" • ");
                metaText.append(item.genre);
            }
            h.meta.setText(metaText.toString());

            if (item.isSeries()) {
                h.typeBadge.setText("SERIES");
                h.typeBadge.setTextColor(0xFF041019);
                h.typeBadge.setBackground(pillBg(0xFF00E5FF, 0, 4));
            } else {
                h.typeBadge.setText("MOVIE");
                h.typeBadge.setTextColor(0xFF041019);
                h.typeBadge.setBackground(pillBg(COL_ACCENT, 0, 4));
            }

            if (!item.rating.isEmpty() && !"0".equals(item.rating)) {
                h.ratingBadge.setText("★ " + item.rating);
                h.ratingBadge.setVisibility(View.VISIBLE);
            } else {
                h.ratingBadge.setVisibility(View.GONE);
            }

            ImageLoader.load(h.poster, item.coverUrl, dp(120), dp(175));
            return convertView;
        }
    }

    private static final class ViewHolder {
        final ImageView poster;
        final TextView typeBadge;
        final TextView ratingBadge;
        final TextView title;
        final TextView meta;

        ViewHolder(ImageView poster, TextView typeBadge, TextView ratingBadge, TextView title, TextView meta) {
            this.poster = poster;
            this.typeBadge = typeBadge;
            this.ratingBadge = ratingBadge;
            this.title = title;
            this.meta = meta;
        }
    }
}

