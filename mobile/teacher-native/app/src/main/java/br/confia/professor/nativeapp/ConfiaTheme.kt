package br.confia.professor.nativeapp

import androidx.compose.runtime.Composable
import androidx.compose.material3.*
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.*
import androidx.compose.ui.unit.sp

val Navy=Color(0xFF0A1F69)
val Blue=Color(0xFF0870D9)
val Muted=Color(0xFF465979)
val Page=Color(0xFFF5F8FE)
val Border=Color(0xFFD9E2EF)
val Inter=FontFamily(Font(R.font.inter_regular),Font(R.font.inter_semibold,FontWeight.SemiBold),Font(R.font.inter_bold,FontWeight.Bold))
val Manrope=FontFamily(Font(R.font.manrope_regular),Font(R.font.manrope_semibold,FontWeight.SemiBold),Font(R.font.manrope_bold,FontWeight.Bold))
@Composable fun ConfiaTheme(content:@Composable ()->Unit) {
 MaterialTheme(colorScheme=lightColorScheme(primary=Blue,onPrimary=Color.White,secondary=Navy,secondaryContainer=Color(0xFFE8F3FF),onSecondaryContainer=Navy,primaryContainer=Color(0xFFE8F3FF),onPrimaryContainer=Navy,background=Page,surface=Color.White,onSurface=Color(0xFF18284A),outline=Border),
  typography=Typography(
   headlineLarge=TextStyle(fontFamily=Manrope,fontWeight=FontWeight.Bold,fontSize=30.sp,lineHeight=38.sp),
   headlineSmall=TextStyle(fontFamily=Manrope,fontWeight=FontWeight.Bold,fontSize=24.sp,lineHeight=32.sp),
   titleLarge=TextStyle(fontFamily=Manrope,fontWeight=FontWeight.Bold,fontSize=20.sp,lineHeight=28.sp),
   titleMedium=TextStyle(fontFamily=Manrope,fontWeight=FontWeight.SemiBold,fontSize=16.sp,lineHeight=24.sp),
   bodyLarge=TextStyle(fontFamily=Inter,fontSize=16.sp,lineHeight=24.sp),
   bodyMedium=TextStyle(fontFamily=Inter,fontSize=14.sp,lineHeight=22.sp),
   labelLarge=TextStyle(fontFamily=Inter,fontWeight=FontWeight.SemiBold,fontSize=14.sp),
   labelSmall=TextStyle(fontFamily=Inter,fontSize=11.sp,lineHeight=16.sp)
  ),content=content)
}
