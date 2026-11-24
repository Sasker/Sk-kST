import java.util.Properties

pluginManagement {
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        mavenCentral()
        gradlePluginPortal()
    }
}

// Credenciales de GitHub Packages (karoo-ext es público, pero GitHub Packages siempre exige token).
// Orden: ~/.gradle/gradle.properties (gpr.user / gpr.key) → local.properties → variables GPR_USER / GPR_KEY (CI).
val localProperties = Properties().also { props ->
    rootDir.resolve("local.properties").takeIf { it.exists() }?.inputStream()?.use { props.load(it) }
}
fun credential(property: String, env: String): String? =
    providers.gradleProperty(property).orNull
        ?: localProperties.getProperty(property)
        ?: System.getenv(env)

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven {
            url = uri("https://maven.pkg.github.com/hammerheadnav/karoo-ext")
            credentials {
                username = credential("gpr.user", "GPR_USER")
                password = credential("gpr.key", "GPR_KEY")
            }
            content { includeGroup("io.hammerhead") }
        }
    }
}

rootProject.name = "sk-kst"
include(":core", ":core-sim", ":app")
