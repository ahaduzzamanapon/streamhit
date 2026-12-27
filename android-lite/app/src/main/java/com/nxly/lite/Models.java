package com.nxly.lite;

import java.util.ArrayList;
import java.util.List;

public final class Models {

    public static final class MediaItem {
        public String subjectId = "";
        public String detailPath = "";
        public String title = "";
        public String coverUrl = "";
        public String rating = "";
        public String year = "";
        public String genre = "";
        public int subjectType = 1; // 1 = Movie, 2 = TV Series
        public boolean hasResource = true;

        public boolean isSeries() {
            return subjectType == 2;
        }
    }

    public static final class Season {
        public int seasonNumber = 1;
        public List<Integer> episodes = new ArrayList<>();
    }

    public static final class Dub {
        public String name = "";
        public String subjectId = "";
        public String detailPath = "";
    }

    public static final class MediaDetail {
        public String subjectId = "";
        public String detailPath = "";
        public String title = "";
        public String coverUrl = "";
        public String description = "";
        public String rating = "";
        public String year = "";
        public String genre = "";
        public String country = "";
        public int subjectType = 1;
        public List<Season> seasons = new ArrayList<>();
        public List<Dub> dubs = new ArrayList<>();

        public boolean isSeries() {
            return subjectType == 2 || !seasons.isEmpty();
        }
    }

    public static final class StreamSource {
        public String resourceId = "";
        public int resolution = 360;
        public long sizeBytes = 0L;
        public String directUrl = "";
        public String proxyUrl = "";

        public String getLabel() {
            String res = resolution > 0 ? (resolution + "p") : "SD";
            if (sizeBytes > 0L) {
                long mb = sizeBytes / (1024L * 1024L);
                if (mb >= 1024L) {
                    return res + " (" + String.format(java.util.Locale.US, "%.1f GB", mb / 1024.0) + ")";
                }
                return res + " (" + mb + " MB)";
            }
            return res;
        }
    }
}

