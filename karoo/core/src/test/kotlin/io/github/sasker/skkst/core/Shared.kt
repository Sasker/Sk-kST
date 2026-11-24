package io.github.sasker.skkst.core

import java.io.File

/** Carpeta shared/format del repositorio (la fija core/build.gradle.kts). */
val sharedDir: File = File(
    System.getProperty("skkst.shared") ?: error("Falta la propiedad skkst.shared (ejecuta los tests con Gradle)")
)
