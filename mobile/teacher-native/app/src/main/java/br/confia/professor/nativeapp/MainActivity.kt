package br.confia.professor.nativeapp

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.BackHandler
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.runtime.*

class MainActivity:ComponentActivity() {
 private lateinit var model:TeacherViewModel
 private var backgrounded=false
 override fun onCreate(savedInstanceState:Bundle?) {
  super.onCreate(savedInstanceState)
  window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
  enableEdgeToEdge()
  model=ViewModelProvider(this,object:ViewModelProvider.Factory {
   @Suppress("UNCHECKED_CAST") override fun <T:ViewModel> create(modelClass:Class<T>):T=TeacherViewModel(TeacherRepository(applicationContext)) as T
  })[TeacherViewModel::class.java]
  setContent {ConfiaTheme {
   val state by model.state.collectAsStateWithLifecycle()
   LaunchedEffect(state.teacher!=null) {
    while(state.teacher!=null) {kotlinx.coroutines.delay(60_000);model.restore()}
   }
   BackHandler(state.destination!=Destination.HOME) {model.navigate(Destination.HOME)}
   TeacherApp(state,model::navigate,model::login,model::restore,model::refresh,model::logout)
  }}
 }
 override fun onStop() {super.onStop(); if(!isChangingConfigurations){backgrounded=true;model.conceal()}}
 override fun onStart() {super.onStart();if(backgrounded){backgrounded=false;model.restore()}}
}
