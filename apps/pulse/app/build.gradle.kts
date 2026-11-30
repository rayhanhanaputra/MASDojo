plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "org.masdojo.pulse"
    compileSdk = 34

    defaultConfig {
        applicationId = "org.masdojo.pulse"
        minSdk = 24
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"

        // The Pulse API (enrollment + telemetry), over cleartext HTTP. 10.0.2.2 is
        // the host loopback as seen from the Android emulator. The device token is
        // issued by the server per enrollment code; it is NOT baked into the APK.
        buildConfigField("String", "API_BASE", "\"http://10.0.2.2:8090\"")
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        getByName("release") {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
