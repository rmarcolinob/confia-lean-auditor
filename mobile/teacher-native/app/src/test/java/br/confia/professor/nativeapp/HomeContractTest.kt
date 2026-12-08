package br.confia.professor.nativeapp
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONObject

class HomeContractTest {
 private fun data()=JSONObject("""{"counts":{"pending":0,"in_progress":2,"inconclusive":1,"finalized":3},"priority_cases":[],"exam_progress":[]}""")
 @Test fun zeroIsRealAndEmptyListsAreValid() {val home=HomeSummary.parse(data());assertEquals(0,home.counts["pending"]);assertTrue(home.priority.isEmpty());assertTrue(home.progress.isEmpty())}
 @Test(expected=Exception::class) fun missingCountIsNotInvented() {val d=data();d.getJSONObject("counts").remove("pending");HomeSummary.parse(d)}
 @Test(expected=Exception::class) fun nullCountIsNotZero() {val d=data();d.getJSONObject("counts").put("pending",JSONObject.NULL);HomeSummary.parse(d)}
 @Test(expected=Exception::class) fun negativeCountRejected() {val d=data();d.getJSONObject("counts").put("pending",-1);HomeSummary.parse(d)}
 @Test(expected=Exception::class) fun invalidProgressRejected() {val d=data();d.getJSONArray("exam_progress").put(JSONObject("""{"exam_code":"test","completed_items":4,"known_items":3,"percent":133}"""));HomeSummary.parse(d)}
 @Test fun preservesServerStatusAndDemoMarker() {val d=data();d.getJSONArray("priority_cases").put(JSONObject("""{"case_id":"x","exam_code":"test","question_label":"Q1","operational_status":"inconclusive","data_origin":"synthetic_demo"}"""));val p=HomeSummary.parse(d).priority.single();assertEquals("inconclusive",p.status);assertTrue(p.demo)}
 private fun policy()=NativePolicy("http://localhost:8891",true,listOf(arrayOf("GET","/tme/home-summary")))
 @Test fun fixedNamespaceAndPort() {assertEquals("http://localhost:8891/mobile-api/v1/tme/home-summary?period=today",policy().target("/tme/home-summary?period=today","GET").toString())}
 @Test(expected=SecurityException::class) fun rejectsForeignOrigin() {policy().target("https://example.org/tme/home-summary","GET")}
 @Test(expected=SecurityException::class) fun rejectsMutation() {policy().target("/tme/home-summary","POST")}
 @Test(expected=SecurityException::class) fun rejectsTraversal() {policy().target("/../tme/home-summary","GET")}
 @Test(expected=SecurityException::class) fun rejectsPlaintextProduction() {NativePolicy("http://example.org",false,emptyList())}
 @Test(expected=SecurityException::class) fun rejectsRedirect() {NativePolicy.checkResponse(302)}
}
