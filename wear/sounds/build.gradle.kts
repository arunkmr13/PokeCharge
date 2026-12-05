// :wear:sounds — "PokéCharge Companion": full-time charging screen + sound effects while charging.
//
// Flavours:
//   public   – original sounds in src/public/res/raw (committed, safe to share; CI builds this)
//   personal – your own clips from sfx-local/res/raw (gitignored, only ever built on your Mac).
//              If the clips aren't there yet, personal falls back to the public sounds.
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

val sfxNames = listOf("sfx_catch", "sfx_wobble", "sfx_caught")
val localSfx = file("sfx-local/res/raw")
val hasLocalSfx = sfxNames.all { n -> localSfx.listFiles()?.any { it.nameWithoutExtension == n } == true }
if (!hasLocalSfx) {
    logger.lifecycle("wear:sounds — no personal clips in sfx-local/res/raw; the personal flavour uses the public sounds (run tools/prep_sfx.py).")
}

android {
    namespace = "dev.arun.chargecatch.sounds"
    compileSdk = 36

    defaultConfig {
        applicationId = "dev.arun.chargecatch.sounds"
        minSdk = 30
        targetSdk = 36
        versionCode = 2
        versionName = "1.1.0"
    }

    flavorDimensions += "sfx"
    productFlavors {
        create("public") { dimension = "sfx" }
        create("personal") {
            dimension = "sfx"
            versionNameSuffix = "-personal"
        }
    }
    sourceSets {
        getByName("personal").res.srcDir(if (hasLocalSfx) "sfx-local/res" else "src/public/res")
    }

    // Same PokéCharge release key as the phone app; local release builds use the debug key.
    val releaseKeystore = System.getenv("POKECHARGE_KEYSTORE")?.let { file(it) }?.takeIf { it.exists() }
    signingConfigs {
        if (releaseKeystore != null) {
            create("release") {
                storeFile = releaseKeystore
                storePassword = System.getenv("POKECHARGE_KEYSTORE_PASSWORD")
                keyAlias = "pokecharge"
                keyPassword = System.getenv("POKECHARGE_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (releaseKeystore != null) "release" else "debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.work.runtime.ktx)
    implementation(libs.kotlinx.coroutines.android)
}
