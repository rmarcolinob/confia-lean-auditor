package br.confia.professor.nativeapp

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class ApiFailure(val status: Int, message: String) : Exception(message)
data class Teacher(val name: String)
data class Priority(val id: String, val exam: String, val question: String, val status: String, val demo: Boolean)
data class Progress(val exam: String, val completed: Int, val known: Int, val percent: Float)
data class HomeSummary(val counts: Map<String, Int>, val priority: List<Priority>, val progress: List<Progress>) {
 companion object {
  fun parse(json: JSONObject): HomeSummary {
   val c=json.getJSONObject("counts")
   val counts=listOf("pending","in_progress","inconclusive","finalized").associateWith { c.getInt(it).also { n -> require(n>=0) } }
   val q=json.getJSONArray("priority_cases")
   val priority=(0 until q.length()).map { i -> q.getJSONObject(i).let { Priority(it.getString("case_id"),it.getString("exam_code"),it.getString("question_label"),it.getString("operational_status"),it.optString("data_origin")=="synthetic_demo") } }
   val p=json.getJSONArray("exam_progress")
   val progress=(0 until p.length()).map { i -> p.getJSONObject(i).let { Progress(it.getString("exam_code"),it.getInt("completed_items"),it.getInt("known_items"),it.getDouble("percent").toFloat()).also { v -> require(v.known>=v.completed && v.completed>=0 && v.percent in 0f..100f) } } }
   return HomeSummary(counts,priority,progress)
  }
 }
}
interface TeacherData {
 suspend fun restore(): Teacher
 suspend fun login(login: String, password: String): Teacher
 suspend fun home(period: String): HomeSummary
 suspend fun logout(): Boolean
}
/** Same opaque mobile session contract; no cookies, no plaintext persistence, no WebView. */
interface SessionStorage {
 fun read():JSONObject?
 fun write(value:JSONObject)
 fun clear()
}
private class AndroidSessionStorage(context:Context):SessionStorage {
 private val vault=SessionVault(context.applicationContext)
 override fun read()=vault.read()
 override fun write(value:JSONObject)=vault.write(value)
 override fun clear()=vault.clear()
}
class TeacherRepository internal constructor(private val vault:SessionStorage,private val client:OkHttpClient=nativeHttp(),private val base:String=BuildConfig.API_BASE_URL) : TeacherData {
 constructor(context:Context):this(AndroidSessionStorage(context))
 private val mutex=Mutex()
 private var session: JSONObject?=null
 private var loaded=false
 private val policy=NativePolicy(base,BuildConfig.DEBUG,listOf(
  arrayOf("POST","/auth/login"),arrayOf("POST","/auth/logout"),arrayOf("GET","/auth/me"),arrayOf("GET","/tme/home-summary")))
 // Close each connection: avoids stale pooled sockets observed in I06, without replaying POST.
 companion object { internal fun nativeHttp()=OkHttpClient.Builder().cookieJar(CookieJar.NO_COOKIES).followRedirects(false)
  .followSslRedirects(false).retryOnConnectionFailure(false).connectTimeout(10,TimeUnit.SECONDS)
  .readTimeout(15,TimeUnit.SECONDS).callTimeout(25,TimeUnit.SECONDS).build()
 }
 private fun clear() { session=null; vault.clear() }
 private fun active(): JSONObject {
  if(!loaded) { loaded=true; session=try {vault.read()} catch(_:Exception){null} }
  val value=session
  if(value==null || value.optString("base")!=base || value.optLong("expires_at")<=System.currentTimeMillis()/1000 ||
   !value.optString("token").matches(Regex("[A-Za-z0-9_-]{43}")) || !value.optString("csrf").matches(Regex("[A-Za-z0-9_-]{43}"))) {
   clear(); throw ApiFailure(401,"Entre com sua conta docente.")
  }
  return value
 }
 private fun exchange(path:String, method:String="GET", payload:JSONObject?=null, credentials:JSONObject?=null):JSONObject {
  val request=Request.Builder().url(policy.target(path,method).toURL()).header("Origin","https://localhost")
   .header("X-Confia-Client","android").header("Connection","close")
  credentials?.let {request.header("Authorization","Bearer "+it.getString("token")); if(method!="GET")request.header("X-Confia-CSRF",it.getString("csrf"))}
  request.method(method,if(method=="GET") null else (payload?.toString()?:"").toRequestBody("application/json; charset=utf-8".toMediaType()))
  try {
   client.newCall(request.build()).execute().use { response ->
    NativePolicy.checkResponse(response.code)
    if(response.code==401 || response.code==403) { if(path!="/auth/login")clear(); throw ApiFailure(response.code,if(response.code==401)"Sessão expirada ou credenciais inválidas." else "Acesso exclusivo de professor autorizado.") }
    if(!response.isSuccessful) throw ApiFailure(response.code,"Serviço indisponível. Tente novamente.")
    if(response.code==204)return JSONObject()
    require(response.header("Content-Type","")!!.substringBefore(';')=="application/json")
    val bytes=response.body!!.byteStream().use {input -> val out=java.io.ByteArrayOutputStream(); val buffer=ByteArray(8192); var total=0; while(true) {val n=input.read(buffer); if(n<0)break;total+=n;require(total<=1024*1024);out.write(buffer,0,n)};out.toByteArray()}
    require(bytes.size<=1024*1024)
    return JSONObject(String(bytes,Charsets.UTF_8))
   }
  } catch(e:ApiFailure) {throw e} catch(_:Exception) {throw ApiFailure(0,"Não foi possível conectar. Verifique a conexão e tente novamente.")}
 }
 private fun teacher(value:JSONObject):Teacher {
  if(value.getString("role")!="TEACHER") {clear();throw ApiFailure(403,"Acesso exclusivo do professor.")}
  return Teacher(value.getString("display_name"))
 }
 override suspend fun restore():Teacher=withContext(Dispatchers.IO) {mutex.withLock {teacher(exchange("/auth/me",credentials=active()).getJSONObject("user"))}}
 override suspend fun login(login:String,password:String):Teacher=withContext(Dispatchers.IO) {mutex.withLock {
  clear();loaded=true
  val received=exchange("/auth/login","POST",JSONObject().put("login",login).put("password",password))
  try {
   require(received.getString("token").matches(Regex("[A-Za-z0-9_-]{43}")) && received.getString("csrf").matches(Regex("[A-Za-z0-9_-]{43}")))
   require(received.getLong("expires_at")>System.currentTimeMillis()/1000)
   val user=teacher(received.getJSONObject("user"));received.put("base",base);vault.write(received);session=received;user
  } catch(_:Exception) {try {exchange("/auth/logout","POST",credentials=received)}catch(_:Exception){};clear();throw ApiFailure(0,"Não foi possível armazenar a sessão com segurança.")}
 }}
 override suspend fun home(period:String):HomeSummary=withContext(Dispatchers.IO) {mutex.withLock {
  require(period in listOf("today","7d","30d","all"));HomeSummary.parse(exchange("/tme/home-summary?period=$period",credentials=active()))
 }}
 override suspend fun logout():Boolean=withContext(Dispatchers.IO) {mutex.withLock {
  val previous=session;clear();loaded=true
  if(previous==null) true else try {exchange("/auth/logout","POST",credentials=previous);true} catch(e:ApiFailure){e.status==401} catch(_:Exception){false}
 }}
}
