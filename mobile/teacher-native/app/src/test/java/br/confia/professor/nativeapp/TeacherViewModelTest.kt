package br.confia.professor.nativeapp
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*

@OptIn(ExperimentalCoroutinesApi::class)
class TeacherViewModelTest {
 private val dispatcher=StandardTestDispatcher()
 @Before fun setup(){Dispatchers.setMain(dispatcher)}
 @After fun cleanup(){Dispatchers.resetMain()}
 private class Fake:TeacherData {
  var failure:ApiFailure?=null;var wait=false;var remote=true;var loggedOut=false
  override suspend fun restore():Teacher {if(wait)delay(1000);failure?.let{throw it};return Teacher("Teste automatizado")}
  override suspend fun login(login:String,password:String)=restore()
  override suspend fun home(period:String)=HomeSummary(mapOf("pending" to 0,"in_progress" to 0,"inconclusive" to 0,"finalized" to 0),emptyList(),emptyList())
  override suspend fun logout():Boolean {delay(100);loggedOut=true;return remote}
 }
 @Test fun restoredSessionLoadsRealRepositoryOutput()=runTest(dispatcher){val m=TeacherViewModel(Fake());advanceUntilIdle();assertNotNull(m.state.value.teacher);assertNotNull(m.state.value.home);assertFalse(m.state.value.checking)}
 @Test fun unauthorizedGoesToLogin()=runTest(dispatcher){val f=Fake();f.failure=ApiFailure(401,"Entre");val m=TeacherViewModel(f);advanceUntilIdle();assertNull(m.state.value.teacher);assertFalse(m.state.value.checking)}
 @Test fun networkFailureCanRecoverWithoutNewLogin()=runTest(dispatcher){val f=Fake();f.failure=ApiFailure(0,"Rede");val m=TeacherViewModel(f);advanceUntilIdle();assertTrue(m.state.value.checking);f.failure=null;m.restore();advanceUntilIdle();assertNotNull(m.state.value.teacher)}
 @Test fun backgroundCannotRevealLateData()=runTest(dispatcher){val f=Fake();f.wait=true;val m=TeacherViewModel(f);runCurrent();m.conceal();advanceUntilIdle();assertNull(m.state.value.teacher);assertNull(m.state.value.home);assertTrue(m.state.value.checking)}
 @Test fun logoutClearsUiEvenWhenRemoteUnconfirmed()=runTest(dispatcher){val f=Fake();f.remote=false;val m=TeacherViewModel(f);advanceUntilIdle();m.logout();advanceUntilIdle();assertNull(m.state.value.teacher);assertNull(m.state.value.home);assertTrue(m.state.value.error!!.contains("não confirmada"))}
 @Test fun navigationDoesNotAlterSummary()=runTest(dispatcher){val m=TeacherViewModel(Fake());advanceUntilIdle();val home=m.state.value.home;Destination.entries.forEach{m.navigate(it);assertEquals(it,m.state.value.destination);assertEquals(home,m.state.value.home)}}
 @Test fun logoutCompletesEvenIfAppBackgrounds()=runTest(dispatcher){val f=Fake();val m=TeacherViewModel(f);advanceUntilIdle();m.logout();m.conceal();advanceUntilIdle();assertTrue(f.loggedOut);assertNull(m.state.value.teacher);assertTrue(m.state.value.checking)}
}
