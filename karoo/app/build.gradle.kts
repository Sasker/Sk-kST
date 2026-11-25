import java.util.Properties

plugins {
    // AGP 9 incluye Kotlin: no se aplica org.jetbrains.kotlin.android (igual que Barberfish y Headwind).
    alias(libs.plugins.android.application)
}

// Firma: SIEMPRE la misma clave (debug y release), para que actualizar nunca obligue a desinstalar.
// Se lee de ~/.sk-kst/signing/signing.properties o de la ruta en SKKST_SIGNING_PROPERTIES (CI).
val signingProps = Properties().also { props ->
    val path = System.getenv("SKKST_SIGNING_PROPERTIES")
        ?: "${System.getProperty("user.home")}/.sk-kst/signing/signing.properties"
    file(path).takeIf { it.exists() }?.inputStream()?.use { props.load(it) }
}
val hasSigning = signingProps.getProperty("signing.store.file") != null

val appVersionCode = 2
val appVersionName = "0.3.0"
val repoUrl = "https://github.com/Sasker/Sk-kST"

android {
    namespace = "io.github.sasker.skkst"
    compileSdk = 37

    defaultConfig {
        applicationId = "io.github.sasker.skkst"
        minSdk = 26
        targetSdk = 34
        versionCode = appVersionCode
        versionName = appVersionName
        manifestPlaceholders["manifestUrl"] = "$repoUrl/releases/latest/download/manifest.json"
    }

    signingConfigs {
        if (hasSigning) {
            create("skkst") {
                storeFile = file(signingProps.getProperty("signing.store.file"))
                storePassword = signingProps.getProperty("signing.store.password")
                keyAlias = signingProps.getProperty("signing.key.alias")
                keyPassword = signingProps.getProperty("signing.key.password")
            }
        }
    }

    buildTypes {
        debug {
            if (hasSigning) signingConfig = signingConfigs.getByName("skkst")
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (hasSigning) signingConfig = signingConfigs.getByName("skkst")
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// Sin clave no se publica: un APK firmado con otra clave obligaría a desinstalar en el Karoo.
gradle.taskGraph.whenReady {
    if (!hasSigning && allTasks.any { it.name.contains("Release") }) {
        throw GradleException(
            "Falta la clave de firma (~/.sk-kst/signing/signing.properties o SKKST_SIGNING_PROPERTIES)"
        )
    }
}

tasks.register("generateManifest") {
    description = "Genera manifest.json para el sistema de actualizaciones del Karoo"
    group = "build"
    doLast {
        val baseUrl = "$repoUrl/releases/latest/download"
        val manifest = mapOf(
            "label" to "Sk-kST",
            "packageName" to "io.github.sasker.skkst",
            "iconUrl" to "$baseUrl/skkst.png",
            "latestApkUrl" to "$baseUrl/skkst.apk",
            "latestVersion" to appVersionName,
            "latestVersionCode" to appVersionCode,
            "developer" to "github.com/Sasker",
            "description" to "Karoo Segment Tracker: tus propios segmentos con PR, delta y proyección en tiempo real.",
            "releaseNotes" to (System.getenv("RELEASE_NOTES") ?: ""),
            "tags" to listOf("performance"),
        )
        file("$projectDir/manifest.json").writeText(groovy.json.JsonBuilder(manifest).toPrettyString())
        println("manifest.json generado: $appVersionName ($appVersionCode)")
    }
}

dependencies {
    implementation(project(":core"))
    implementation(libs.hammerhead.karoo.ext)
    implementation(libs.androidx.core.ktx)
    implementation(libs.kotlinx.coroutines.android)
}
