package br.confia.professor.nativeapp

import androidx.compose.foundation.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.Path
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.material.icons.automirrored.outlined.List
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.semantics.*


@Composable
fun ConfiaInstitutionalAccent() {
    Canvas(Modifier.width(106.dp).height(38.dp)) {
        val colors = listOf(
            Color(0xFF13B76A),
            Color(0xFFF5B51B),
            Color(0xFFF05252)
        )
        colors.forEachIndexed { i, color ->
            val start = 0.55f + i * 0.12f
            val end = 0.10f + i * 0.14f
            val path = Path().apply {
                moveTo(0f, size.height * start)
                cubicTo(
                    size.width * 0.43f, size.height * start,
                    size.width * 0.45f, size.height * end,
                    size.width, size.height * end
                )
            }
            drawPath(
                path = path,
                color = color,
                style = Stroke(
                    width = 2.dp.toPx(),
                    cap = StrokeCap.Round
                )
            )
        }
    }
}

@Composable
fun ConfiaHeader() {
    BoxWithConstraints(
        Modifier
            .fillMaxWidth()
            .background(Color.White)
            .statusBarsPadding()
    ) {
        val compact = maxWidth < 640.dp

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 72.dp)
                .padding(
                    horizontal = if (compact) 16.dp else 24.dp,
                    vertical = 12.dp
                ),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                buildAnnotatedString {
                    withStyle(SpanStyle(color = Color(0xFF091A61))) {
                        append("Conf")
                    }
                    withStyle(SpanStyle(color = Color(0xFF0875DF))) {
                        append("IA")
                    }
                },
                fontFamily = Manrope,
                fontWeight = FontWeight.Bold,
                fontSize = 30.sp,
                letterSpacing = (-1).sp
            )

            if (!compact) {
                Box(
                    Modifier
                        .width(1.dp)
                        .height(36.dp)
                        .background(Color(0xFF9BAAC7))
                )

                Text(
                    "Área do professor / Correção assistida",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color(0xFF172755)
                )
            }

            Spacer(Modifier.weight(1f))


            Box(
                Modifier
                    .size(42.dp)
                    .background(
                        Color(0xFFE8F3FF),
                        RoundedCornerShape(50)
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    Icons.Outlined.Person,
                    contentDescription = null,
                    tint = Color(0xFF064BA8),
                    modifier = Modifier.size(25.dp)
                )
            }
        }
    }
}

@Composable fun ConfiaBottomNavigation(selected:Destination,onSelect:(Destination)->Unit) {
 NavigationBar(containerColor=Color.White) {Destination.entries.forEach {item ->
  NavigationBarItem(selected=selected==item,onClick={onSelect(item)},icon={Icon(when(item){Destination.HOME->Icons.Outlined.Home;Destination.QUEUE->Icons.AutoMirrored.Outlined.List;Destination.NEW->Icons.Outlined.Add;Destination.RESULTS->Icons.Outlined.CheckCircle;Destination.PROFILE->Icons.Outlined.Person},contentDescription=null)},label={Text(item.label)})
 }}
}
@Composable fun ConfiaCard(content:@Composable ColumnScope.()->Unit) {
 Surface(shape=RoundedCornerShape(20.dp),border=BorderStroke(1.dp,Border),color=Color.White) {Column(Modifier.fillMaxWidth().padding(20.dp),verticalArrangement=Arrangement.spacedBy(10.dp),content=content)}
}

@Composable
fun ConfiaEngineCard(
    title: String,
    description: String,
    structured: Boolean
) {
    Surface(
        color = Color.White,
        shape = RoundedCornerShape(19.dp),
        border = BorderStroke(1.dp, Color(0xFFD1DCEA)),
        shadowElevation = 2.dp
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 108.dp)
                .padding(18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(58.dp)
                    .background(
                        Color(0xFFEAF4FF),
                        RoundedCornerShape(16.dp)
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    imageVector = if (structured)
                        Icons.Outlined.CheckCircle
                    else Icons.Outlined.Add,
                    contentDescription = null,
                    tint = Blue,
                    modifier = Modifier.size(34.dp)
                )
            }

            Box(
                Modifier
                    .width(1.dp)
                    .height(52.dp)
                    .background(Color(0xFFB1BED1))
            )

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    title,
                    style = MaterialTheme.typography.titleLarge,
                    color = Navy
                )

                Text(
                    description,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Muted
                )

                Text(
                    "Ainda não migrado",
                    style = MaterialTheme.typography.labelSmall,
                    color = Muted
                )
            }
        }
    }
}


@Composable
fun ConfiaActionCard(title: String, description: String) {
    val icon = when (title) {
        "Atividades, listas e provas" -> Icons.Outlined.Add
        "Correções e revisões" -> Icons.Outlined.CheckCircle
        "Resultados e devolutivas" -> Icons.AutoMirrored.Outlined.List
        else -> Icons.Outlined.Person
    }

    val iconBackground = when (title) {
        "Correções e revisões" -> Color(0xFFE4F8F0)
        "Resultados e devolutivas" -> Color(0xFFFFF5D7)
        else -> Color(0xFFE8F3FF)
    }

    val iconColor = when (title) {
        "Correções e revisões" -> Color(0xFF0B9452)
        "Resultados e devolutivas" -> Color(0xFFBA8100)
        else -> Color(0xFF0964C3)
    }

    Surface(
        color = Color.White,
        shape = RoundedCornerShape(17.dp),
        border = BorderStroke(1.dp, Color(0xFFD7E0EB)),
        shadowElevation = 1.dp
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 92.dp)
                .padding(14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Box(
                Modifier
                    .size(50.dp)
                    .background(
                        iconBackground,
                        RoundedCornerShape(15.dp)
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    icon,
                    contentDescription = null,
                    tint = iconColor,
                    modifier = Modifier.size(28.dp)
                )
            }

            Box(
                Modifier
                    .width(1.dp)
                    .height(46.dp)
                    .background(Color(0xFFB2C0D2))
            )

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Text(
                    title,
                    style = MaterialTheme.typography.titleMedium,
                    color = Navy
                )
                Text(
                    description,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Muted
                )
                Text(
                    "Ainda não migrado",
                    style = MaterialTheme.typography.labelSmall,
                    color = Muted
                )
            }
        }
    }
}

@Composable
fun ConfiaMetricCard(label: String, value: Int) {
    val (background, iconBackground) = when (label) {
        "Pendentes" -> Color(0xFFE8F3FF) to Color(0xFFD8E9FF)
        "Inconclusivos" -> Color(0xFFFFF7DC) to Color(0xFFFFF0B8)
        "Finalizados" -> Color(0xFFE4F9EE) to Color(0xFFC8F4DE)
        "Em andamento" -> Color(0xFFFDECF0) to Color(0xFFFFDDE4)
        else -> Color(0xFFE8F3FF) to Color(0xFFD8E9FF)
    }

    Surface(
        color = background,
        shape = RoundedCornerShape(17.dp)
    ) {
        Row(
            Modifier.fillMaxWidth()
                .heightIn(min = 94.dp)
                .padding(14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Box(
                Modifier.size(44.dp).background(
                    iconBackground,
                    RoundedCornerShape(50)
                ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    Icons.Outlined.CheckCircle,
                    contentDescription = null,
                    tint = Navy,
                    modifier = Modifier.size(22.dp)
                )
            }
            Column {
                Text(
                    value.toString(),
                    style = MaterialTheme.typography.headlineLarge,
                    color = Navy
                )
                Text(
                    label,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Muted
                )
            }
        }
    }
}
@Composable fun ConfiaLoadingState() {Column(Modifier.fillMaxWidth().padding(32.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(16.dp)){CircularProgressIndicator();Text("Carregando dados…")}}
@Composable fun ConfiaErrorState(message:String,retry:()->Unit) {ConfiaCard {Text(message,Modifier.semantics {liveRegion=LiveRegionMode.Polite});Button(onClick=retry){Text("Tentar novamente")}}}
@Composable fun ConfiaStatusIndicator(status:String) {Text(when(status){"pending"->"Pendente";"in_progress"->"Em andamento";"inconclusive"->"Inconclusivo";"finalized"->"Finalizado";else->"Estado não reconhecido"},color=Muted,style=MaterialTheme.typography.labelLarge)}
@Composable fun TeacherApp(state:TeacherState,navigate:(Destination)->Unit,login:(String,String)->Unit,restore:()->Unit,refresh:(String)->Unit,logout:()->Unit) {
 Scaffold(containerColor=Page,topBar={ConfiaHeader()},bottomBar={if(state.teacher!=null && !state.checking)ConfiaBottomNavigation(state.destination,navigate)}) {insets ->
  Box(Modifier.padding(insets).fillMaxSize().imePadding()) {
   when {
    state.checking -> Column(Modifier.padding(24.dp)) {if(state.error!=null)ConfiaErrorState(state.error,restore) else ConfiaLoadingState()}
    state.teacher==null -> LoginScreen(state,login)
    else -> when(state.destination) {
     Destination.HOME -> HomeScreen(state,refresh)
     Destination.PROFILE -> Column(Modifier.verticalScroll(rememberScrollState()).padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
      Text("Perfil",style=MaterialTheme.typography.headlineLarge,color=Navy);ConfiaCard {Text(state.teacher.name,style=MaterialTheme.typography.titleLarge);Text("Professor autorizado pelo ConfIA");Text("Ambiente: ${BuildConfig.API_BASE_URL}",style=MaterialTheme.typography.bodyMedium);Button(onClick=logout,enabled=!state.busy){Text("Encerrar sessão")}}
     }
     else -> Column(Modifier.verticalScroll(rememberScrollState()).padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
      Text(state.destination.label,style=MaterialTheme.typography.headlineLarge,color=Navy)
      ConfiaCard {Text("Funcionalidade ainda não migrada",style=MaterialTheme.typography.titleLarge);Text("Este incremento nativo oferece autenticação e consulta da página inicial. Este fluxo permanece disponível no aplicativo anterior.");OutlinedButton(onClick={navigate(Destination.HOME)}){Text("Voltar ao início")}}
     }
    }
   }
  }
 }
}
@Composable private fun LoginScreen(state:TeacherState,onLogin:(String,String)->Unit) {
 var username by rememberSaveable {mutableStateOf("")}
 // Deliberately not saveable: never put passwords in Bundle or SavedStateHandle.
 var password by remember {mutableStateOf("")}
 Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(20.dp)) {
  Spacer(Modifier.height(12.dp));Text("Bem-vindo ao ConfIA",style=MaterialTheme.typography.headlineLarge,color=Navy)
  Box(Modifier.widthIn(max=480.dp)) {ConfiaCard {
   Text("Entre com sua conta docente",style=MaterialTheme.typography.titleLarge)
   OutlinedTextField(username,{username=it},label={Text("Login")},singleLine=true,enabled=!state.busy,modifier=Modifier.fillMaxWidth())
   OutlinedTextField(password,{password=it},label={Text("Senha")},singleLine=true,enabled=!state.busy,visualTransformation=PasswordVisualTransformation(),keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password),modifier=Modifier.fillMaxWidth())
   state.error?.let {Text(it,Modifier.semantics {liveRegion=LiveRegionMode.Polite},color=Muted)}
   Button(onClick={val entered=password;password="";onLogin(username,entered)},enabled=!state.busy && username.isNotBlank() && password.isNotEmpty(),modifier=Modifier.fillMaxWidth().heightIn(min=48.dp)) {Text(if(state.busy)"Entrando…" else "Entrar")}
  }}
 }
}

@Composable
private fun ConfiaWelcomeCopy() {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            "Olá, professor!",
            style = MaterialTheme.typography.bodyLarge,
            color = Muted
        )
        Text(
            "Vamos continuar?",
            style = MaterialTheme.typography.headlineLarge,
            color = Navy
        )
        Text(
            "Acompanhe, corrija e analise soluções matemáticas com o apoio do ConfIA.",
            style = MaterialTheme.typography.bodyMedium,
            color = Color(0xFF253959)
        )
    }
}

@Composable
private fun ConfiaNextCorrectionCard() {
    Surface(
        shape = RoundedCornerShape(22.dp),
        color = Color.Transparent,
        shadowElevation = 3.dp
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 124.dp)
                .background(
                    Brush.horizontalGradient(
                        listOf(
                            Color(0xFF0677E6),
                            Color(0xFF0965CF),
                            Color(0xFF0846A9)
                        )
                    )
                )
                .padding(18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Box(
                Modifier
                    .size(50.dp)
                    .background(
                        Color.White.copy(alpha = 0.12f),
                        RoundedCornerShape(14.dp)
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    Icons.Outlined.CheckCircle,
                    contentDescription = null,
                    tint = Color.White,
                    modifier = Modifier.size(30.dp)
                )
            }

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(7.dp)
            ) {
                Text(
                    "Corrigir próxima",
                    style = MaterialTheme.typography.titleLarge,
                    color = Color.White
                )
                Text(
                    "Abertura da correção ainda não migrada",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color.White.copy(alpha = 0.9f)
                )
            }
        }
    }
}

@Composable
private fun ConfiaHeroIllustration() {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        ConfiaInstitutionalAccent()

        Box(
            Modifier
                .size(width = 125.dp, height = 95.dp)
                .background(
                    Color(0xFFE3EFFC),
                    RoundedCornerShape(20.dp)
                ),
            contentAlignment = Alignment.Center
        ) {
            Surface(
                color = Color.White,
                shape = RoundedCornerShape(12.dp),
                shadowElevation = 2.dp
            ) {
                Column(
                    Modifier
                        .width(65.dp)
                        .height(70.dp)
                        .padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    repeat(3) {
                        Box(
                            Modifier
                                .fillMaxWidth()
                                .height(4.dp)
                                .background(
                                    Color(0xFFA3C3E7),
                                    RoundedCornerShape(4.dp)
                                )
                        )
                    }
                }
            }

            Icon(
                Icons.Outlined.CheckCircle,
                contentDescription = null,
                tint = Color(0xFF16B75F),
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(6.dp)
                    .size(34.dp)
            )
        }
    }
}

@Composable private fun HomeScreen(state:TeacherState,refresh:(String)->Unit) {
 val width=with(LocalDensity.current) {LocalWindowInfo.current.containerSize.width.toDp().value}
 LazyVerticalGrid(columns=GridCells.Fixed(if(width>=1000)3 else if(width>=600)2 else 1),contentPadding=PaddingValues(24.dp),horizontalArrangement=Arrangement.spacedBy(16.dp),verticalArrangement=Arrangement.spacedBy(16.dp),modifier=Modifier.fillMaxSize()) {

  item(span = { GridItemSpan(maxLineSpan) }) {
    if (width >= 820f) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(Modifier.weight(0.42f)) {
                ConfiaWelcomeCopy()
            }
            Box(Modifier.weight(0.39f)) {
                ConfiaNextCorrectionCard()
            }
            Box(Modifier.weight(0.19f)) {
                ConfiaHeroIllustration()
            }
        }
    } else {
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            ConfiaWelcomeCopy()
            ConfiaNextCorrectionCard()
        }
    }
  }
  item(span = { GridItemSpan(maxLineSpan) }) {
    if (width >= 700f) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Box(Modifier.weight(1f)) {
                ConfiaEngineCard(
                    "Avaliação estruturada",
                    "Questões e critérios definidos",
                    true
                )
            }
            Box(Modifier.weight(1f)) {
                ConfiaEngineCard(
                    "Avaliação personalizada",
                    "Preparação orientada pelo professor",
                    false
                )
            }
        }
    } else {
        Column(
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            ConfiaEngineCard(
                "Avaliação estruturada",
                "Questões e critérios definidos",
                true
            )
            ConfiaEngineCard(
                "Avaliação personalizada",
                "Preparação orientada pelo professor",
                false
            )
        }
    }
  }


   item(span = { GridItemSpan(maxLineSpan) }) {
    val actions = listOf(
     "Atividades, listas e provas" to "Organizar atividades da turma",
     "Correções e revisões" to "Acompanhar soluções e decisões",
     "Resultados e devolutivas" to "Consultar avaliações realizadas",
     "Soluções da turma" to "Receber e revisar envios"
    )

    val perRow = when {
     width >= 840f -> 4
     width >= 600f -> 2
     else -> 1
    }

    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
     actions.chunked(perRow).forEach { group ->
      Row(
       modifier = Modifier.fillMaxWidth(),
       horizontalArrangement = Arrangement.spacedBy(16.dp)
      ) {
       group.forEach { (title, description) ->
        Box(Modifier.weight(1f)) {
         ConfiaActionCard(title, description)
        }
       }
      }
     }
    }
   }
  item(span={GridItemSpan(maxLineSpan)}) {Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
   Text("Visão geral",style=MaterialTheme.typography.titleLarge,color=Navy)
   Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(8.dp)) {listOf("today" to "Hoje","7d" to "7 dias","30d" to "30 dias","all" to "Tudo").forEach {(key,label)->FilterChip(selected=state.period==key,onClick={refresh(key)},enabled=!state.busy,label={Text(label)})}}
   TextButton(onClick={refresh(state.period)},enabled=!state.busy){Text("Atualizar indicadores")}
  }}
  if(state.busy) item(span={GridItemSpan(maxLineSpan)}) {ConfiaLoadingState()}
  else if(state.error!=null) item(span={GridItemSpan(maxLineSpan)}) {ConfiaErrorState(state.error){refresh(state.period)}}
  else state.home?.let {home ->

    item(span = { GridItemSpan(maxLineSpan) }) {
     val metrics = listOf(
      "pending" to "Pendentes",
      "inconclusive" to "Inconclusivos",
      "finalized" to "Finalizados",
      "in_progress" to "Em andamento"
     )

     val perRow = when {
      width >= 840f -> 4
      width >= 520f -> 2
      else -> 1
     }

     Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
      metrics.chunked(perRow).forEach { group ->
       Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp)
       ) {
        group.forEach { (key, label) ->
         Box(Modifier.weight(1f)) {
          ConfiaMetricCard(label, home.counts.getValue(key))
         }
        }
       }
      }
     }
    }
   item(span={GridItemSpan(maxLineSpan)}) {Text("Fila prioritária",style=MaterialTheme.typography.titleLarge,color=Navy)}
   if(home.priority.isEmpty())item(span={GridItemSpan(maxLineSpan)}) {ConfiaCard {Text("Nenhum caso prioritário disponível.")}}
   items(home.priority) {case -> ConfiaCard {Text(case.question,style=MaterialTheme.typography.titleMedium);Text("Prova ${case.exam}",color=Muted);ConfiaStatusIndicator(case.status);if(case.demo)Text("Demonstração identificada pelo servidor",color=Muted)}}
   item(span={GridItemSpan(maxLineSpan)}) {Text("Progresso por prova",style=MaterialTheme.typography.titleLarge,color=Navy)}
   if(home.progress.isEmpty())item(span={GridItemSpan(maxLineSpan)}) {ConfiaCard {Text("Nenhuma prova disponível.")}}
   items(home.progress) {exam -> ConfiaCard {Text(exam.exam,style=MaterialTheme.typography.titleMedium);Text("${exam.completed} de ${exam.known} itens conhecidos");LinearProgressIndicator(progress={exam.percent/100f},modifier=Modifier.fillMaxWidth());Text("${exam.percent}% informado pelo servidor",style=MaterialTheme.typography.bodyMedium)}}
  }
 }
}
