package br.confia.professor.nativeapp
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.activity.ComponentActivity
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import androidx.compose.ui.graphics.asAndroidBitmap
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk=[35],qualifiers="w411dp-h891dp-port")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ComposeScreenTest {
 @get:Rule val compose=createAndroidComposeRule<ComponentActivity>()
 private fun render(state:TeacherState,navigate:(Destination)->Unit={}) {compose.setContent {ConfiaTheme {TeacherApp(state,navigate,{_,_->},{},{},{})}}}
 @Test fun loginHasNoCredentialsAndNeedsBothFields(){render(TeacherState(checking=false));compose.onNodeWithText("Entrar").assertIsNotEnabled();compose.onNodeWithText("Login").assertExists();compose.onNodeWithText("Senha").assertExists();capture("login-phone-host.png")}
 @Test fun retryIsAvailableAfterNetworkFailure(){render(TeacherState(checking=true,error="Falha de rede"));compose.onNodeWithText("Tentar novamente").assertIsDisplayed()}
 @Test fun navigationSelectsNativeDestination(){var selected=Destination.HOME;render(TeacherState(checking=false,teacher=Teacher("Teste de interface"),home=HomeSummary(mapOf("pending" to 0,"in_progress" to 0,"inconclusive" to 0,"finalized" to 0),emptyList(),emptyList()))){selected=it};compose.onNodeWithText("Perfil").performClick();assertEquals(Destination.PROFILE,selected)}
 @Test fun unimplementedFlowIsExplicit(){render(TeacherState(checking=false,teacher=Teacher("Teste de interface"),destination=Destination.NEW));compose.onNodeWithText("Funcionalidade ainda não migrada").assertIsDisplayed()}
 @Test @Config(qualifiers="w1280dp-h800dp-land") fun tabletLandscapeHome(){render(TeacherState(checking=false,teacher=Teacher("Teste de interface"),home=HomeSummary(mapOf("pending" to 0,"in_progress" to 0,"inconclusive" to 0,"finalized" to 0),emptyList(),emptyList())));compose.onNodeWithText("Avaliação estruturada").assertIsDisplayed();capture("home-tablet-landscape-host-fixture.png")}
 @Test @Config(qualifiers="w800dp-h1280dp-port") fun tabletPortraitHome() {
  render(TeacherState(checking=false,teacher=Teacher("Teste de interface"),home=HomeSummary(mapOf("pending" to 0,"in_progress" to 0,"inconclusive" to 0,"finalized" to 0),emptyList(),emptyList())))
  compose.onNodeWithText("Avaliação estruturada").assertIsDisplayed();capture("home-tablet-portrait-host-fixture.png")
 }
 @Test fun phoneHomeScrollsToEmptyQueue() {
  render(TeacherState(checking=false,teacher=Teacher("Teste de interface"),home=HomeSummary(mapOf("pending" to 0,"in_progress" to 0,"inconclusive" to 0,"finalized" to 0),emptyList(),emptyList())))
  capture("home-phone-host-fixture.png")
  compose.onNode(hasScrollToIndexAction()).performScrollToNode(hasText("Nenhum caso prioritário disponível."))
  compose.onNodeWithText("Nenhum caso prioritário disponível.").assertIsDisplayed()
  capture("empty-queue-phone-host-fixture.png")
 }
 private fun capture(name:String) {compose.runOnIdle {
  val view=compose.activity.window.decorView
  val bitmap=android.graphics.Bitmap.createBitmap(view.width,view.height,android.graphics.Bitmap.Config.ARGB_8888)
  view.draw(android.graphics.Canvas(bitmap))
  val file=File("../../../docs/mobile/capturas-intervencao-07/$name");file.parentFile!!.mkdirs()
  file.outputStream().use{bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}
 }}
}
