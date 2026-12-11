import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "app.parcelhub.helper"
    compileSdk = 35

    defaultConfig {
        applicationId = "app.parcelhub.helper"
        minSdk = 26        // Android 8
        targetSdk = 34
        versionCode = 3
        versionName = "0.3-test"
    }

    // Test builds made on GitHub are signed with one test key that is kept between builds
    // (see .github/workflows/helper-android.yml), so a newer build installs over the older one.
    // The key file is not in the repository. Without it, Android's own debug key is used.
    val testKey = rootProject.file("test-signing.keystore")
    if (testKey.exists()) {
        signingConfigs {
            getByName("debug") {
                storeFile = testKey
                storeType = "pkcs12"
                storePassword = "android"
                keyAlias = "helper"
                keyPassword = "android"
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        abortOnError = false
        checkReleaseBuilds = false
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

// No dependencies on purpose: everything used here is part of Android itself.
dependencies {
}
