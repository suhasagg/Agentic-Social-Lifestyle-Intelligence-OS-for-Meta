package io.lifecanvas.wearables

import android.Manifest
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.lifecycle.lifecycleScope
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.core.selectors.AutoDeviceSelector
import com.meta.wearable.dat.core.session.DeviceSession
import com.meta.wearable.dat.core.session.DeviceSessionState
import com.meta.wearable.dat.camera.Camera
import com.meta.wearable.dat.camera.addCamera
import com.meta.wearable.dat.camera.types.PhotoData
import com.meta.wearable.dat.camera.types.StreamConfiguration
import com.meta.wearable.dat.camera.types.VideoQuality
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first
import java.io.ByteArrayOutputStream
import java.io.File

class MainActivity : ComponentActivity() {
    private lateinit var status: TextView
    private lateinit var preview: ImageView
    private lateinit var base: EditText
    private lateinit var token: EditText
    private lateinit var note: EditText
    private var session: DeviceSession? = null
    private var camera: Camera? = null
    private var connectJob: Job? = null
    private var errorsJob: Job? = null
    private var streamErrors: Job? = null
    private var captureJob: Job? = null
    private var captured: ByteArray? = null
    private var mediaId: String? = null
    private var networkJob: Job? = null
    private val bluetooth = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if(granted) Wearables.startRegistration(this) else message("Bluetooth permission denied")
    }
    private val cameraPermission = registerForActivityResult(Wearables.RequestPermissionContract()) { result ->
        result.onSuccess { s ->
            if(s==PermissionStatus.Granted) startCamera() else message("Glasses camera permission denied")
        }.onFailure { _,_ -> message("Camera permission request failed") }
    }
    private fun message(text:String) { status.text=text }
    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        val page=LinearLayout(this).apply {orientation=LinearLayout.VERTICAL;setPadding(28,24,28,28)}
        val scroll=ScrollView(this);scroll.addView(page);setContentView(scroll)
        fun button(text:String, action:()->Unit) { page.addView(Button(this).apply {this.text=text;setOnClickListener{action()}}) }
        page.addView(TextView(this).apply {text="LifeCanvas · AI glasses";textSize=26f})
        status=TextView(this);page.addView(status)
        base=EditText(this).apply {hint="https://your-lifecanvas-host";inputType=InputType.TYPE_TEXT_VARIATION_URI};page.addView(base)
        token=EditText(this).apply {hint="LifeCanvas access token";inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD};page.addView(token)
        note=EditText(this).apply {hint="Private memory note or scene question"};page.addView(note)
        button("Register glasses with Meta AI") {
            if(ContextCompat.checkSelfPermission(this,Manifest.permission.BLUETOOTH_CONNECT)==PackageManager.PERMISSION_GRANTED) Wearables.startRegistration(this)
            else bluetooth.launch(Manifest.permission.BLUETOOTH_CONNECT)
        }
        button("Start camera session") {
            if(ContextCompat.checkSelfPermission(this,Manifest.permission.BLUETOOTH_CONNECT)!=PackageManager.PERMISSION_GRANTED) {message("Register and grant Bluetooth first");return@button}
            confirm("Start camera?","Use glasses camera in a visible foreground session. No images are uploaded automatically.") {
                lifecycleScope.launch {
                    Wearables.checkPermissionStatus(Permission.CAMERA).onSuccess { s ->
                        if(s==PermissionStatus.Granted) startCamera() else cameraPermission.launch(Permission.CAMERA)
                    }.onFailure{_,_->message("Camera permission check failed")}
                }
            }
        }
        button("Capture photo") { takePhoto() }
        preview=ImageView(this).apply {adjustViewBounds=true;maxHeight=500};page.addView(preview)
        button("Stop camera / disconnect") { stopCamera() }
        button("Upload reviewed photo privately") {
            val bytes=captured
            if(bytes==null) message("Capture a photo first")
            else confirm("Upload photo?","Send the displayed photo to your LifeCanvas server. Confirm the people and content are authorized.") {
                network { mediaId=api().upload(bytes);message("Private photo saved: "+mediaId) }
            }
        }
        button("Ask Muse about uploaded photo") {
            val id=mediaId
            if(id==null) message("Upload photo first") else confirm("Send photo to Meta Muse?","This separately authorizes external model processing.") {
                network { message(api().describe(id,note.text.toString().ifBlank{"Describe the scene"})) }
            }
        }
        button("Save uploaded photo as memory") {
            val id=mediaId;val text=note.text.toString().trim()
            if(id==null||text.isBlank())message("Upload and enter a memory note first")
            else confirm("Save private memory?","Store the image reference and your note for future retrieval.") {
                network { message("Memory saved: "+api().remember(id,"Glasses memory",text)) }
            }
        }
        button("Share reviewed photo via Android") {
            val bytes=captured
            if(bytes==null)message("Capture first") else confirm("Share photo?","Choose a compatible receiving app. Sharing is not a Vibes upload API.") {
                val dir=File(cacheDir,"shared").apply{mkdirs()}
                val file=File(dir,"capture.jpg");file.writeBytes(bytes)
                val uri=FileProvider.getUriForFile(this,"io.lifecanvas.wearables.share",file)
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="image/jpeg";putExtra(Intent.EXTRA_STREAM,uri);addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)},"Share photo"))
            }
        }
        button("Open official Vibes") { startActivity(Intent(Intent.ACTION_VIEW,Uri.parse("https://ai.meta.com/vibes/"))) }
        button("Clear local capture") { captured=null;mediaId=null;preview.setImageDrawable(null);File(cacheDir,"shared/capture.jpg").delete();message("Local capture cleared") }
        lifecycleScope.launch { Wearables.registrationState.collect { message("Registration: $it") } }
    }
    private fun api()=CanvasApi(base.text.toString().trim(),token.text.toString())
    private fun confirm(title:String,body:String,yes:()->Unit) {
        AlertDialog.Builder(this).setTitle(title).setMessage(body).setNegativeButton("Cancel",null).setPositiveButton("Continue"){_,_->yes()}.show()
    }
    private fun network(action:suspend ()->Unit) {
        if(networkJob?.isActive==true){message("Request already running");return}
        networkJob=lifecycleScope.launch{try{action()}catch(e:CancellationException){throw e}catch(_:Exception){message("Request failed; verify HTTPS server, token and configuration")}}
    }
    private fun startCamera() {
        if(session!=null||connectJob?.isActive==true){message("Session already active");return}
        Wearables.createSession(AutoDeviceSelector()).fold(
            onSuccess={ s ->
                session=s
                errorsJob=lifecycleScope.launch{s.errors.collect{message("Device session error")}}
                connectJob=lifecycleScope.launch{
                    try{
                        withTimeout(30000){s.state.first{it==DeviceSessionState.STARTED}}
                        s.addCamera(StreamConfiguration(videoQuality=VideoQuality.LOW,frameRate=7)).fold(
                            onSuccess={ c ->
                                camera=c
                                streamErrors=lifecycleScope.launch{c.stream.errorStream.collect{message("Camera stream error")}}
                                c.stream.start().onSuccess{message("Camera started; capture when ready")}.onFailure{_,_->message("Camera start failed");stopCamera()}
                            },onFailure={_,_->message("Camera unavailable");stopCamera()})
                    }catch(_:TimeoutCancellationException){stopCamera();message("Connection timed out")}
                }
                s.start()
            },onFailure={_,_->message("No eligible registered glasses")})
    }
    private fun takePhoto() {
        val c=camera?:run{message("Start camera first");return}
        if(captureJob?.isActive==true||networkJob?.isActive==true){message("Wait for current operation");return}
        captureJob=lifecycleScope.launch{
            c.stream.capturePhoto().onSuccess{photo->
                try{
                    val bmp=when(photo){
                        is PhotoData.Bitmap->photo.bitmap
                        is PhotoData.HEIC->ImageDecoder.decodeBitmap(ImageDecoder.createSource(photo.data.duplicate())){decoder,_,_->decoder.allocator=ImageDecoder.ALLOCATOR_SOFTWARE}
                    }
                    val scale=minOf(1f,2160f/maxOf(bmp.width,bmp.height))
                    val small=Bitmap.createScaledBitmap(bmp,(bmp.width*scale).toInt().coerceAtLeast(1),(bmp.height*scale).toInt().coerceAtLeast(1),true)
                    val bytes=ByteArrayOutputStream().apply{small.compress(Bitmap.CompressFormat.JPEG,88,this)}.toByteArray()
                    if(bytes.size>10*1024*1024){message("Photo too large");return@onSuccess}
                    captured=bytes;mediaId=null;preview.setImageBitmap(small);message("Photo ready for review; not uploaded")
                }catch(_:Exception){message("Photo decoding failed")}
            }.onFailure{_,_->message("Capture unavailable; wait for active stream")}
        }
    }
    private fun stopCamera(){
        captureJob?.cancel();connectJob?.cancel();errorsJob?.cancel();streamErrors?.cancel()
        camera?.stop();session?.stop();camera=null;session=null
    }
    override fun onStop(){stopCamera();super.onStop()}
    override fun onDestroy(){stopCamera();networkJob?.cancel();captured=null;super.onDestroy()}
}
