import java.util.Properties
import org.jetbrains.kotlin.gradle.dsl.JvmTarget
plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
val props = Properties().apply { rootDir.resolve("local.properties").takeIf { it.isFile }?.inputStream()?.use { load(it) } }
android {
    namespace = "io.lifecanvas.wearables"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.lifecanvas.wearables"
        minSdk = 31
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        manifestPlaceholders["mwdat_application_id"] = props.getProperty("mwdat_application_id", "0")
        manifestPlaceholders["mwdat_client_token"] = props.getProperty("mwdat_client_token", "0")
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    packaging { resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" } }
}
kotlin { compilerOptions { jvmTarget = JvmTarget.JVM_17 } }
dependencies {
    implementation("com.meta.wearable:mwdat-core:1.1.0")
    implementation("com.meta.wearable:mwdat-camera:1.1.0")
    implementation("androidx.activity:activity-ktx:1.13.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.10.0")
    implementation("androidx.core:core-ktx:1.17.0")
}
