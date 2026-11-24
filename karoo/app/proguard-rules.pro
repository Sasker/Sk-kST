# karoo-ext no publica reglas propias: sus modelos viajan como JSON (kotlinx.serialization) entre
# procesos, así que se conservan enteros. Es la opción segura que usan el ejemplo oficial y Barberfish.
-keep class io.hammerhead.karooext.** { *; }

# kotlinx.serialization: anotaciones y serializers generados (también para nuestras clases futuras).
-keepattributes *Annotation*, InnerClasses, Signature
-keep @kotlinx.serialization.Serializable class io.github.sasker.skkst.** { <fields>; *** Companion; }
-keep class io.github.sasker.skkst.**$$serializer { *; }
-keepclassmembers enum * { values(); valueOf(java.lang.String); }

# Trazas legibles si algo falla en el Karoo.
-keepattributes SourceFile, LineNumberTable
