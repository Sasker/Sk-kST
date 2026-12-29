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

// Versión: VERSION en la raíz del repositorio (la misma para la app y la herramienta del PC).
// En GitHub Actions, la etiqueta vX.Y.Z debe coincidir.
// versionCode = X·10000 + Y·100 + Z, así siempre crece. La variante Dev suma el nº de compilación
// La variante Dev usa 1000000 + nº de compilación de CI (DEV_BUILD): cada compilación es una actualización.
val appVersionName = rootProject.projectDir.parentFile.resolve("VERSION").readText().trim()
val appVersionCode = appVersionName.split(".").map { it.toInt() }.let { (a, b, c) -> a * 10000 + b * 100 + c }
val devBuild = System.getenv("DEV_BUILD")?.toIntOrNull() ?: 0
val repoUrl = "https://github.com/Sasker/Sk-kST"
val stableBase = "$repoUrl/releases/latest/download"
val devBase = "$repoUrl/releases/download/dev"

android {
    namespace = "io.github.sasker.skkst"
    compileSdk = 37

    defaultConfig {
        applicationId = "io.github.sasker.skkst"
        minSdk = 26
        targetSdk = 34
        versionCode = appVersionCode
        versionName = appVersionName
    }

    // Dos variantes que pueden convivir en el Karoo (paquetes y extensiones distintos, datos aparte):
    //  - stable: la que se publica. Sin herramientas de prueba.
    //  - dev: desarrollo. Modo pruebas, extensión "skkstdev" ("Sk-kST Dev" en el editor de páginas)
    //    y actualizaciones desde la pre-release "dev".
    flavorDimensions += "channel"
    productFlavors {
        create("stable") {
            dimension = "channel"
            buildConfigField("String", "EXTENSION_ID", "\"skkst\"")
            buildConfigField("boolean", "TEST_TOOLS", "false")
            manifestPlaceholders["manifestUrl"] = "$stableBase/manifest.json"
        }
        create("dev") {
            dimension = "channel"
            applicationIdSuffix = ".dev"
            versionCode = 1_000_000 + devBuild // siempre crece, aunque cambie VERSION
            versionNameSuffix = if (devBuild > 0) "-dev.$devBuild" else "-dev"
            buildConfigField("String", "EXTENSION_ID", "\"skkstdev\"")
            buildConfigField("boolean", "TEST_TOOLS", "true")
            manifestPlaceholders["manifestUrl"] = "$devBase/manifest-dev.json"
        }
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

// extension_info.xml de la variante Dev: el de main con id="skkstdev" (una sola lista de campos que mantener).
abstract class DevExtensionInfoTask : DefaultTask() {
    @get:InputFile abstract val source: RegularFileProperty
    @get:OutputDirectory abstract val outputDir: DirectoryProperty

    @TaskAction
    fun generate() {
        val text = source.get().asFile.readText()
        check(text.contains("id=\"skkst\"")) { "extension_info.xml: no se encuentra id=\"skkst\"" }
        val out = outputDir.get().file("xml/extension_info.xml").asFile
        out.parentFile.mkdirs()
        out.writeText(text.replaceFirst("id=\"skkst\"", "id=\"skkstdev\""))
    }
}
val devExtensionInfo = tasks.register<DevExtensionInfoTask>("devExtensionInfo") {
    source.set(file("src/main/res/xml/extension_info.xml"))
}
androidComponents {
    onVariants(selector().withFlavor("channel" to "dev")) { variant ->
        variant.sources.res?.addGeneratedSourceDirectory(devExtensionInfo, DevExtensionInfoTask::outputDir)
    }
}

// manifest.json para las actualizaciones automáticas del Karoo (formato de las extensiones publicadas).
// Se suben a la release junto al APK: stable → manifest.json + skkst.apk; dev → manifest-dev.json + skkst-dev.apk.
tasks.register("generateManifests") {
    description = "Genera manifest.json (stable) y manifest-dev.json (dev) para las actualizaciones del Karoo"
    group = "build"
    doLast {
        fun manifest(label: String, pkg: String, base: String, apk: String, version: String, code: Int) = mapOf(
            "label" to label,
            "packageName" to pkg,
            "iconUrl" to "$base/skkst.png",
            "latestApkUrl" to "$base/$apk",
            "latestVersion" to version,
            "latestVersionCode" to code,
            "developer" to "github.com/Sasker",
            "description" to "Karoo Segment Tracker: tus propios segmentos, con PR, Media 6, delta y proyección en tiempo real.",
            "releaseNotes" to (System.getenv("RELEASE_NOTES") ?: ""),
            // Una sola captura: el aviso de versión nueva del Karoo las enseña todas antes de las notas.
            "screenshotUrls" to listOf("$base/screenshot1.png"),
            "tags" to listOf("performance"),
        )
        val outDir = layout.buildDirectory.dir("release").get().asFile.apply { mkdirs() }
        val devVersion = appVersionName + if (devBuild > 0) "-dev.$devBuild" else "-dev"
        File(outDir, "manifest.json").writeText(groovy.json.JsonBuilder(
            manifest("Sk-kST", "io.github.sasker.skkst", stableBase, "skkst.apk", appVersionName, appVersionCode)
        ).toPrettyString())
        File(outDir, "manifest-dev.json").writeText(groovy.json.JsonBuilder(
            manifest("Sk-kST Dev", "io.github.sasker.skkst.dev", devBase, "skkst-dev.apk", devVersion,
                1_000_000 + devBuild)
        ).toPrettyString())
        println("Manifiestos en $outDir: $appVersionName ($appVersionCode) y $devVersion")
    }
}

dependencies {
    implementation(project(":core"))
    implementation(libs.hammerhead.karoo.ext)
    implementation(libs.androidx.core.ktx)
    implementation(libs.kotlinx.coroutines.android)
    testImplementation(libs.kotlin.test.junit)
    testImplementation(libs.junit)
}
