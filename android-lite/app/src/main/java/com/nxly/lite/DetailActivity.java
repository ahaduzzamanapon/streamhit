package com.nxly.lite;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/**
 * Ultra-lite Movie & TV Series Details screen:
 * - Supports Audio / Dub switching
 * - Supports Movie playback with 360p/480p/720p/1080p quality picker
 * - Supports TV Series Seasons + Episodes grid with direct episode playback
 */
public class DetailActivity extends Activity {

    private static final int COL_BG = 0xFF070B14;
    private static final int COL_CARD = 0xFF10182C;
    private static final int COL_ACCENT = 0xFF10F5C4;
    private static final int COL_TEXT = 0xFFF8FAFC;
    private static final int COL_MUTED = 0xFF94A3B8;

    private String subjectId = "";
    private String detailPath = "";
    private String initialTitle = "";
    private String initialCover = "";
    private int initialType = 1;

    private Models.MediaDetail currentDetail;
    private int selectedSeasonIndex = 0;

    private ImageView posterView;
    private TextView titleView;
    private TextView metaView;
    private TextView descView;
    private ProgressBar loadingBar;
    private LinearLayout dubSection;
    private LinearLayout dubRow;
    private Button continueBtn;
    private LinearLayout moviePlaySection;
    private Button playMovieBtn;
    private LinearLayout seriesSection;
    private LinearLayout seasonRow;
    private LinearLayout episodeGridContainer;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent in = getIntent();
        subjectId = safeStr(in.getStringExtra("subjectId"));
        detailPath = safeStr(in.getStringExtra("detailPath"));
        initialTitle = safeStr(in.getStringExtra("title"));
        initialCover = safeStr(in.getStringExtra("coverUrl"));
        initialType = in.getIntExtra("subjectType", 1);

        buildUi();
        loadDetails(detailPath, subjectId);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (currentDetail != null) {
            updateContinueButton(currentDetail);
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

    private void buildUi() {
        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setBackgroundColor(COL_BG);

        // Top Bar
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setPadding(dp(8), dp(8), dp(12), dp(8));
        topBar.setBackgroundColor(0xFF0A1020);

        TextView backBtn = new TextView(this);
        backBtn.setText("← Back");
        backBtn.setTextColor(COL_ACCENT);
        backBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        backBtn.setTypeface(null, Typeface.BOLD);
        backBtn.setPadding(dp(8), dp(6), dp(12), dp(6));
        backBtn.setOnClickListener(v -> finish());

        TextView topTitle = new TextView(this);
        topTitle.setText("Details");
        topTitle.setTextColor(COL_TEXT);
        topTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        topTitle.setTypeface(null, Typeface.BOLD);

        topBar.addView(backBtn);
        topBar.addView(topTitle);
        outer.addView(topBar);

        ScrollView scroll = new ScrollView(this);
        scroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(12), dp(12), dp(12), dp(24));

        // Poster + Info Header Row
        LinearLayout heroRow = new LinearLayout(this);
        heroRow.setOrientation(LinearLayout.HORIZONTAL);

        posterView = new ImageView(this);
        posterView.setScaleType(ImageView.ScaleType.CENTER_CROP);
        posterView.setBackgroundColor(COL_CARD);
        LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(dp(105), dp(152));
        posterView.setLayoutParams(pLp);
        if (!initialCover.isEmpty()) {
            ImageLoader.load(posterView, initialCover, dp(105), dp(152));
        }

        LinearLayout infoCol = new LinearLayout(this);
        infoCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams icLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f
        );
        icLp.leftMargin = dp(12);
        infoCol.setLayoutParams(icLp);

        titleView = new TextView(this);
        titleView.setText(initialTitle);
        titleView.setTextColor(COL_TEXT);
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        titleView.setTypeface(null, Typeface.BOLD);

        metaView = new TextView(this);
        metaView.setTextColor(COL_MUTED);
        metaView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        metaView.setPadding(0, dp(6), 0, dp(6));

        loadingBar = new ProgressBar(this);
        LinearLayout.LayoutParams lbLp = new LinearLayout.LayoutParams(dp(28), dp(28));
        lbLp.topMargin = dp(8);
        loadingBar.setLayoutParams(lbLp);

        infoCol.addView(titleView);
        infoCol.addView(metaView);
        infoCol.addView(loadingBar);

        heroRow.addView(posterView);
        heroRow.addView(infoCol);
        body.addView(heroRow);

        // Resume / Continue Watching button (shown if user watched this title before)
        continueBtn = new Button(this);
        continueBtn.setTextColor(0xFF041019);
        continueBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        continueBtn.setTypeface(null, Typeface.BOLD);
        continueBtn.setBackground(pillBg(0xFF00E5FF, 0, 12));
        LinearLayout.LayoutParams cbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(44)
        );
        cbLp.topMargin = dp(12);
        continueBtn.setLayoutParams(cbLp);
        continueBtn.setVisibility(View.GONE);
        body.addView(continueBtn);

        // Movie Play Button Section
        moviePlaySection = new LinearLayout(this);
        moviePlaySection.setOrientation(LinearLayout.VERTICAL);
        moviePlaySection.setPadding(0, dp(14), 0, 0);
        moviePlaySection.setVisibility(View.GONE);

        playMovieBtn = new Button(this);
        playMovieBtn.setText("▶  PLAY MOVIE (360p / Auto)");
        playMovieBtn.setTextColor(0xFF041019);
        playMovieBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        playMovieBtn.setTypeface(null, Typeface.BOLD);
        playMovieBtn.setBackground(pillBg(COL_ACCENT, 0, 12));
        playMovieBtn.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(46)
        ));
        playMovieBtn.setOnClickListener(v -> {
            if (currentDetail != null) {
                launchPlayer(currentDetail, 0, 0, null);
            }
        });
        moviePlaySection.addView(playMovieBtn);
        body.addView(moviePlaySection);

        // Audio / Dub Switcher Section
        dubSection = new LinearLayout(this);
        dubSection.setOrientation(LinearLayout.VERTICAL);
        dubSection.setPadding(0, dp(14), 0, 0);
        dubSection.setVisibility(View.GONE);

        TextView dubLabel = new TextView(this);
        dubLabel.setText("Audio / Language");
        dubLabel.setTextColor(COL_TEXT);
        dubLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        dubLabel.setTypeface(null, Typeface.BOLD);
        dubLabel.setPadding(0, 0, 0, dp(6));

        HorizontalScrollView dubScroll = new HorizontalScrollView(this);
        dubScroll.setHorizontalScrollBarEnabled(false);
        dubRow = new LinearLayout(this);
        dubRow.setOrientation(LinearLayout.HORIZONTAL);
        dubScroll.addView(dubRow);

        dubSection.addView(dubLabel);
        dubSection.addView(dubScroll);
        body.addView(dubSection);

        // Series Seasons + Episodes Section
        seriesSection = new LinearLayout(this);
        seriesSection.setOrientation(LinearLayout.VERTICAL);
        seriesSection.setPadding(0, dp(14), 0, 0);
        seriesSection.setVisibility(View.GONE);

        TextView epTitle = new TextView(this);
        epTitle.setText("Seasons & Episodes");
        epTitle.setTextColor(COL_TEXT);
        epTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        epTitle.setTypeface(null, Typeface.BOLD);
        epTitle.setPadding(0, 0, 0, dp(8));
        seriesSection.addView(epTitle);

        HorizontalScrollView seasonScroll = new HorizontalScrollView(this);
        seasonScroll.setHorizontalScrollBarEnabled(false);
        seasonRow = new LinearLayout(this);
        seasonRow.setOrientation(LinearLayout.HORIZONTAL);
        seasonScroll.addView(seasonRow);
        seriesSection.addView(seasonScroll);

        episodeGridContainer = new LinearLayout(this);
        episodeGridContainer.setOrientation(LinearLayout.VERTICAL);
        episodeGridContainer.setPadding(0, dp(10), 0, 0);
        seriesSection.addView(episodeGridContainer);
        body.addView(seriesSection);

        // Synopsis
        descView = new TextView(this);
        descView.setTextColor(COL_MUTED);
        descView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        descView.setLineSpacing(dp(3), 1f);
        descView.setPadding(0, dp(14), 0, 0);
        body.addView(descView);

        scroll.addView(body);
        outer.addView(scroll);
        setContentView(outer);
    }

    private void loadDetails(String dpPath, String sid) {
        loadingBar.setVisibility(View.VISIBLE);
        ApiClient.fetchDetail(dpPath, sid, new ApiClient.Callback<Models.MediaDetail>() {
            @Override
            public void onSuccess(Models.MediaDetail detail) {
                if (isFinishing()) return;
                loadingBar.setVisibility(View.GONE);
                currentDetail = detail;
                subjectId = detail.subjectId;
                detailPath = detail.detailPath;
                selectedSeasonIndex = 0;
                renderDetail(detail);
            }

            @Override
            public void onError(String message) {
                if (isFinishing()) return;
                loadingBar.setVisibility(View.GONE);
                Toast.makeText(DetailActivity.this, "Load failed: " + message, Toast.LENGTH_LONG).show();
                // Allow direct fallback movie play even if detail call failed
                if (initialType != 2 && !subjectId.isEmpty()) {
                    Models.MediaDetail fallback = new Models.MediaDetail();
                    fallback.subjectId = subjectId;
                    fallback.detailPath = detailPath;
                    fallback.title = initialTitle;
                    fallback.subjectType = 1;
                    currentDetail = fallback;
                    moviePlaySection.setVisibility(View.VISIBLE);
                }
            }
        });
    }

    private void renderDetail(Models.MediaDetail d) {
        titleView.setText(d.title);
        if (!d.coverUrl.isEmpty()) {
            ImageLoader.load(posterView, d.coverUrl, dp(105), dp(152));
        }

        StringBuilder meta = new StringBuilder();
        meta.append(d.isSeries() ? "TV Series" : "Movie");
        if (!d.year.isEmpty()) meta.append("  •  ").append(d.year);
        if (!d.rating.isEmpty() && !"0".equals(d.rating)) meta.append("  •  ★ ").append(d.rating);
        if (!d.country.isEmpty()) meta.append("\n").append(d.country);
        if (!d.genre.isEmpty()) meta.append("\n").append(d.genre);
        metaView.setText(meta.toString());

        descView.setText(d.description.isEmpty() ? "" : d.description);
        updateContinueButton(d);

        // Render Dubs
        dubRow.removeAllViews();
        if (d.dubs.size() > 1) {
            dubSection.setVisibility(View.VISIBLE);
            for (final Models.Dub dub : d.dubs) {
                boolean active = (!dub.subjectId.isEmpty() && dub.subjectId.equals(d.subjectId))
                        || (!dub.detailPath.isEmpty() && dub.detailPath.equals(d.detailPath));
                TextView chip = new TextView(this);
                chip.setText(dub.name);
                chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                chip.setTypeface(null, Typeface.BOLD);
                chip.setPadding(dp(12), dp(7), dp(12), dp(7));
                if (active) {
                    chip.setTextColor(0xFF041019);
                    chip.setBackground(pillBg(COL_ACCENT, 0, 16));
                } else {
                    chip.setTextColor(COL_TEXT);
                    chip.setBackground(pillBg(COL_CARD, 0x33FFFFFF, 16));
                }
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
                );
                lp.rightMargin = dp(8);
                chip.setLayoutParams(lp);
                chip.setOnClickListener(v -> {
                    if (!active) {
                        loadDetails(dub.detailPath, dub.subjectId);
                    }
                });
                dubRow.addView(chip);
            }
        } else {
            dubSection.setVisibility(View.GONE);
        }

        // Render Movie vs TV Series controls
        if (d.isSeries()) {
            moviePlaySection.setVisibility(View.GONE);
            seriesSection.setVisibility(View.VISIBLE);
            if (d.seasons.isEmpty()) {
                // Create default Season 1 Ep 1 fallback so user can still try playing
                Models.Season s1 = new Models.Season();
                s1.seasonNumber = 1;
                s1.episodes.add(1);
                d.seasons.add(s1);
            }
            renderSeasonsAndEpisodes(d);
        } else {
            seriesSection.setVisibility(View.GONE);
            moviePlaySection.setVisibility(View.VISIBLE);
        }
    }

    private void renderSeasonsAndEpisodes(final Models.MediaDetail d) {
        seasonRow.removeAllViews();
        for (int i = 0; i < d.seasons.size(); i++) {
            final int idx = i;
            Models.Season s = d.seasons.get(i);
            boolean active = (i == selectedSeasonIndex);

            TextView chip = new TextView(this);
            chip.setText("Season " + s.seasonNumber);
            chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
            chip.setTypeface(null, Typeface.BOLD);
            chip.setPadding(dp(14), dp(7), dp(14), dp(7));
            if (active) {
                chip.setTextColor(0xFF041019);
                chip.setBackground(pillBg(COL_ACCENT, 0, 16));
            } else {
                chip.setTextColor(COL_TEXT);
                chip.setBackground(pillBg(COL_CARD, 0x33FFFFFF, 16));
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
            );
            lp.rightMargin = dp(8);
            chip.setLayoutParams(lp);
            chip.setOnClickListener(v -> {
                selectedSeasonIndex = idx;
                renderSeasonsAndEpisodes(d);
            });
            seasonRow.addView(chip);
        }

        episodeGridContainer.removeAllViews();
        if (selectedSeasonIndex < 0 || selectedSeasonIndex >= d.seasons.size()) return;
        final Models.Season season = d.seasons.get(selectedSeasonIndex);
        List<Integer> eps = season.episodes;

        int perRow = 4;
        LinearLayout row = null;
        for (int i = 0; i < eps.size(); i++) {
            if (i % perRow == 0) {
                row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
                );
                rLp.bottomMargin = dp(8);
                row.setLayoutParams(rLp);
                episodeGridContainer.addView(row);
            }
            final int epNum = eps.get(i);
            TextView epBtn = new TextView(this);
            epBtn.setText("EP " + epNum);
            epBtn.setGravity(Gravity.CENTER);
            epBtn.setTextColor(COL_TEXT);
            epBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
            epBtn.setTypeface(null, Typeface.BOLD);
            epBtn.setBackground(pillBg(COL_CARD, 0x3A10F5C4, 10));
            LinearLayout.LayoutParams bLp = new LinearLayout.LayoutParams(0, dp(42), 1f);
            bLp.leftMargin = dp(3);
            bLp.rightMargin = dp(3);
            epBtn.setLayoutParams(bLp);
            epBtn.setOnClickListener(v -> launchPlayer(d, season.seasonNumber, epNum, eps));
            row.addView(epBtn);
        }

        // Fill remaining cells in last row so button widths stay uniform
        if (row != null && eps.size() % perRow != 0) {
            int rem = perRow - (eps.size() % perRow);
            for (int r = 0; r < rem; r++) {
                View spacer = new View(this);
                LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(0, dp(42), 1f);
                sLp.leftMargin = dp(3);
                sLp.rightMargin = dp(3);
                spacer.setLayoutParams(sLp);
                row.addView(spacer);
            }
        }
    }

    private void updateContinueButton(final Models.MediaDetail d) {
        if (continueBtn == null || d == null) return;
        final WatchHistory.Entry saved = WatchHistory.findBySubject(this, d.subjectId);
        if (saved != null && saved.positionMs >= 3000) {
            continueBtn.setText("▶  CONTINUE (" + saved.getSubtitle() + ")");
            continueBtn.setVisibility(View.VISIBLE);
            continueBtn.setOnClickListener(v -> {
                List<Integer> eps = null;
                if (saved.isSeries && !d.seasons.isEmpty()) {
                    for (Models.Season s : d.seasons) {
                        if (s.seasonNumber == saved.season) {
                            eps = s.episodes;
                            break;
                        }
                    }
                }
                launchPlayer(d, saved.season, saved.episode, eps, saved.positionMs);
            });
        } else {
            continueBtn.setVisibility(View.GONE);
        }
    }

    private void launchPlayer(Models.MediaDetail d, int seasonNum, int episodeNum, List<Integer> episodeList) {
        launchPlayer(d, seasonNum, episodeNum, episodeList, 0);
    }

    private void launchPlayer(Models.MediaDetail d, int seasonNum, int episodeNum, List<Integer> episodeList, int resumeMs) {
        Intent intent = new Intent(this, PlayerActivity.class);
        intent.putExtra("subjectId", d.subjectId);
        intent.putExtra("detailPath", d.detailPath);
        intent.putExtra("title", d.title);
        intent.putExtra("coverUrl", !d.coverUrl.isEmpty() ? d.coverUrl : initialCover);
        intent.putExtra("isSeries", d.isSeries());
        intent.putExtra("season", seasonNum);
        intent.putExtra("episode", episodeNum);
        if (resumeMs > 0) {
            intent.putExtra("resumePositionMs", resumeMs);
        }
        if (episodeList != null && !episodeList.isEmpty()) {
            int[] arr = new int[episodeList.size()];
            for (int i = 0; i < episodeList.size(); i++) arr[i] = episodeList.get(i);
            intent.putExtra("episodes", arr);
        }
        startActivity(intent);
    }
}

