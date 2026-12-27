plugins {
    id("com.android.application")
}

android {
    namespace = "com.nxly.lite"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.nxly.lite"
        minSdk = 21
        targetSdk = 34
        versionCode = 3
        versionName = "1.0.2-lite"
    }

    signingConfigs {
        create("release") {
            storeFile = file("${rootDir}/release.keystore")
            storePassword = "streamhit_secure_key"
            keyAlias = "streamhit"
            keyPassword = "streamhit_secure_key"
            enableV1Signing = true
            enableV2Signing = true
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.getByName("release")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    // Zero external dependencies -> Ultra-lite (<500 KB) & <25 MB RAM for GT-S7580 (Android 7.1.2)
}

