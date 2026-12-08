package br.confia.professor.nativeapp
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONObject
import kotlinx.coroutines.runBlocking
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody

class SessionContractTest {
 private class Memory:SessionStorage {var value:JSONObject?=null;override fun read()=value;override fun write(value:JSONObject){this.value=value};override fun clear(){value=null}}
 private fun session()=JSONObject().put("token","t".repeat(43)).put("csrf","c".repeat(43)).put("expires_at",System.currentTimeMillis()/1000+3600).put("base","http://localhost:8891").put("user",JSONObject().put("role","TEACHER").put("display_name","Teste"))
 private fun client(handler:(Request)->Pair<Int,String>)=TeacherRepository.nativeHttp().newBuilder().addInterceptor {chain ->
  val (code,body)=handler(chain.request());Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(code).message("test").header("Content-Type","application/json").body(body.toResponseBody("application/json".toMediaType())).build()
 }.build()
 @Test fun loginUsesExistingContractAndDoesNotPersistPassword()=runBlocking {
  val store=Memory();val repo=TeacherRepository(store,client {r ->
   assertEquals("/mobile-api/v1/auth/login",r.url.encodedPath);assertNull(r.header("Authorization"));assertNull(r.header("Cookie"));assertEquals("https://localhost",r.header("Origin"));assertEquals("android",r.header("X-Confia-Client"));200 to session().toString()
  });assertEquals("Teste",repo.login("test","test-only-secret").name);assertNotNull(store.value);assertFalse(store.value.toString().contains("test-only-secret"))
 }
 @Test fun expiryClearsStorageWithoutNetwork()=runBlocking {
  val store=Memory();store.value=session().put("expires_at",1);val repo=TeacherRepository(store,client {error("Unexpected network")});try{repo.restore();fail()}catch(e:ApiFailure){assertEquals(401,e.status)};assertNull(store.value)
 }
 @Test fun differentEnvironmentCannotReuseToken()=runBlocking {
  val store=Memory();store.value=session().put("base","https://other.example");val repo=TeacherRepository(store,client {error("Unexpected network")});try{repo.restore();fail()}catch(e:ApiFailure){assertEquals(401,e.status)};assertNull(store.value)
 }
 @Test fun forbiddenSessionClearsLocalAccess()=runBlocking {
  val store=Memory();store.value=session();val repo=TeacherRepository(store,client {403 to "{}"});try{repo.restore();fail()}catch(e:ApiFailure){assertEquals(403,e.status)};assertNull(store.value)
 }
 @Test fun logoutClearsBeforeRemoteCallAndUsesProof()=runBlocking {
  val store=Memory();store.value=session();var logout=false
  val repo=TeacherRepository(store,client {r -> if(r.url.encodedPath.endsWith("/auth/me"))200 to session().toString() else {logout=true;assertNull(store.value);assertEquals("c".repeat(43),r.header("X-Confia-CSRF"));assertEquals("Bearer "+"t".repeat(43),r.header("Authorization"));204 to ""}})
  repo.restore();assertTrue(repo.logout());assertTrue(logout);assertNull(store.value)
 }
 @Test fun noRedirectCookieOrAutomaticReplay(){val http=TeacherRepository.nativeHttp();assertFalse(http.followRedirects);assertFalse(http.followSslRedirects);assertFalse(http.retryOnConnectionFailure);assertSame(CookieJar.NO_COOKIES,http.cookieJar)}
 @Test fun networkFailureKeepsSessionForExplicitRetry()=runBlocking {
  val store=Memory();store.value=session();var calls=0
  val repo=TeacherRepository(store,client {r ->calls++;assertEquals("close",r.header("Connection"));if(calls==1)throw java.io.IOException("test-only network failure");200 to session().toString()})
  try{repo.restore();fail()}catch(e:ApiFailure){assertEquals(0,e.status)};assertNotNull(store.value);assertEquals("Teste",repo.restore().name);assertEquals(2,calls)
 }
}
