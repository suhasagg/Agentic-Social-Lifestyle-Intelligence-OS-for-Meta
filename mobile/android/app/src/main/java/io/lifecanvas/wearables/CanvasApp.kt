package io.lifecanvas.wearables
import android.app.Application
import android.util.Log
import com.meta.wearable.dat.core.Wearables
class CanvasApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Wearables.initialize(this).onFailure { _, _ -> Log.e("LifeCanvas", "Wearables initialization failed") }
    }
}
