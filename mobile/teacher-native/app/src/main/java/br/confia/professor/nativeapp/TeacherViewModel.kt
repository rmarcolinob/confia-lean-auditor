package br.confia.professor.nativeapp

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.CancellationException

enum class Destination(val label:String) { HOME("Início"), QUEUE("Fila"), NEW("Nova"), RESULTS("Resultados"), PROFILE("Perfil") }
data class TeacherState(val checking:Boolean=true,val busy:Boolean=false,val teacher:Teacher?=null,val home:HomeSummary?=null,val error:String?=null,val period:String="today",val destination:Destination=Destination.HOME)
class TeacherViewModel(private val repository:TeacherData):ViewModel() {
 private val mutable=MutableStateFlow(TeacherState())
 val state=mutable.asStateFlow()
 private var generation=0
 private var job:kotlinx.coroutines.Job?=null
 init { restore() }
 fun navigate(to:Destination) {mutable.value=mutable.value.copy(destination=to)}
 fun conceal() { generation++;job?.cancel();mutable.value=mutable.value.copy(checking=true,busy=false,home=null,teacher=null,error=null) }
 fun restore() { if(mutable.value.busy)return; perform { val teacher=repository.restore();mutable.value=mutable.value.copy(teacher=teacher,checking=false);loadHome() } }
 fun login(login:String,password:String) {if(mutable.value.busy)return;perform {val teacher=repository.login(login.trim(),password);mutable.value=mutable.value.copy(teacher=teacher,checking=false,destination=Destination.HOME);loadHome()}}
 fun refresh(period:String=state.value.period) {if(state.value.busy)return;mutable.value=state.value.copy(period=period,home=null);perform {loadHome()}}
 private suspend fun loadHome() {val home=repository.home(mutable.value.period);mutable.value=mutable.value.copy(home=home)}
 fun logout() {
  if(state.value.busy)return
  val ticket=++generation;job?.cancel();mutable.value=TeacherState(checking=false,busy=true)
  // A background transition must not cancel the user's request to revoke the session.
  job=viewModelScope.launch(start=kotlinx.coroutines.CoroutineStart.UNDISPATCHED) {
   val confirmed=kotlinx.coroutines.withContext(kotlinx.coroutines.NonCancellable){repository.logout()}
   if(ticket==generation)mutable.value=TeacherState(checking=false,error=if(confirmed)"Sessão encerrada." else "Acesso local encerrado; revogação remota não confirmada.")
  }
 }
 private fun perform(block:suspend ()->Unit) {
  val ticket=++generation;mutable.value=mutable.value.copy(busy=true,error=null)
  job=viewModelScope.launch {
   try {block()} catch(e:CancellationException){throw e} catch(e:Exception) {
    if(ticket==generation) {
     val expired=e is ApiFailure && e.status in listOf(401,403)
     mutable.value=if(expired)TeacherState(checking=false,error=e.message) else mutable.value.copy(error=if(e is ApiFailure)e.message else "Resposta indisponível. Tente novamente.")
    }
   } finally {if(ticket==generation)mutable.value=mutable.value.copy(busy=false)}
  }
 }
}
