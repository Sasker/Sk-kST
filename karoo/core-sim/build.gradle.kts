// Ejecutor del motor en el PC: lo usa `sk-kst sim` (tools/) para ver cómo reaccionaría el Karoo.
// Se instala con `gradlew :core-sim:installDist` → build/install/core-sim/lib/*.jar
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
    application
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}

application {
    mainClass.set("io.github.sasker.skkst.sim.MainKt")
}

dependencies {
    implementation(project(":core"))
}
