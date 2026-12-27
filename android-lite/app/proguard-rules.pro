-dontwarn org.json.**
-optimizationpasses 5
-allowaccessmodification
-repackageclasses 'a'
-keepattributes *Annotation*
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
