// Núcleo de Sk-kST en Kotlin puro (sin Android): se prueba en el PC con `gradlew :core:test`.
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}

dependencies {
    api(libs.kotlinx.serialization.json)
    testImplementation(libs.kotlin.test.junit)
    testImplementation(libs.junit)
}

tasks.test {
    useJUnit()
    // Contrato y fixtures compartidos con la herramienta Python (tests de paridad).
    systemProperty("skkst.shared", rootProject.file("../shared/format").absolutePath)
}
