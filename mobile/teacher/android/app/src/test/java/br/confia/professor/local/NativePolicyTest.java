package br.confia.professor.local;
import static org.junit.Assert.*;
import org.junit.Test;
import java.net.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.io.*;
import java.nio.charset.StandardCharsets;
import okhttp3.*;

/** Host JVM only. Does not claim WebView, Keystore or execution on Android. */
public class NativePolicyTest {
    private NativePolicy policy() throws Exception {
        return new NativePolicy("http://localhost:8891",true,Arrays.asList(new String[][]{{"GET","/tme/cases/[A-Za-z0-9_:-]+"}}));
    }
    @Test public void destinationsAndQueriesAreConfined() throws Exception {
        NativePolicy p=policy();
        assertEquals("http://localhost:8891/mobile-api/v1/tme/cases/case_1?exam=a%26b",p.target("/tme/cases/case_1?exam=a%26b","GET").toString());
        for(String path:Arrays.asList("https://evil.invalid/tme/cases/case_1","//evil.invalid/x","/tme/cases/../auth/me","/tme/cases/%2e%2e","/tme/cases/case_1#x","/tme/cases/case_1?token=secret","/auth/login","/tme/cases/case_1\\x")) {
            try{p.target(path,"GET");fail("Unexpected destination allowed");}catch(Exception expected){}
        }
        try{p.target("/tme/cases/case_1","POST");fail();}catch(SecurityException expected){}
        for(String base:Arrays.asList("http://localhost:8890","http://127.0.0.1:8891","http://evil.invalid","https://u:p@host.invalid","https://host.invalid/path")) {
            try{new NativePolicy(base,true,Collections.emptyList());fail();}catch(SecurityException expected){}
        }
        try{new NativePolicy("http://localhost:8891",false,Collections.emptyList());fail();}catch(SecurityException expected){}
    }
    @Test public void onlyPackagedPagesCanUseBridge() {
        assertTrue(NativePolicy.trustedPage("https://localhost/mobile/workspace.html?view=queue"));
        for(String url:Arrays.asList("https://localhost:8891/index.html","http://localhost/index.html","https://evil.invalid/index.html","https://localhost/_capacitor_file_/cache/file.html","https://localhost/mobile/../index.html","file:///index.html","https://u@localhost/index.html"))assertFalse(NativePolicy.trustedPage(url));
    }
    @Test public void redirectResponsesAreNeverFollowedOrAccepted() throws Exception {
        for(int code:Arrays.asList(301,302,303,307,308)) {try{NativePolicy.checkResponse(code);fail();}catch(SecurityException expected){}}
        NativePolicy.checkResponse(200);NativePolicy.checkResponse(401);
        try(LoopbackServer server=new LoopbackServer();Response response=NativeHttpClient.create().newCall(new Request.Builder().url(server.url("/redirect")).build()).execute()) {
            assertEquals(302,response.code());assertEquals(0,server.destinationCalls.get());
        }
    }
    @Test public void ambientCookiesAreNotSent() throws Exception {
        CookieHandler previous=CookieHandler.getDefault();
        CookieHandler.setDefault(new CookieHandler(){
            public Map<String,List<String>> get(URI uri,Map<String,List<String>> headers){return Collections.singletonMap("Cookie",Arrays.asList("ambient=test-only"));}
            public void put(URI uri,Map<String,List<String>> headers){}
        });
        try(LoopbackServer server=new LoopbackServer();Response response=NativeHttpClient.create().newCall(new Request.Builder().url(server.url("/")).build()).execute()) {
            assertEquals(204,response.code());assertEquals(0,server.cookies.get());
        } finally {CookieHandler.setDefault(previous);}

    }

    private static final class LoopbackServer implements AutoCloseable {
        final ServerSocket server;
        final AtomicInteger cookies=new AtomicInteger(), destinationCalls=new AtomicInteger();
        final Thread thread;
        LoopbackServer() throws Exception {
            server=new ServerSocket(0,8,InetAddress.getByName("127.0.0.1"));
            thread=new Thread(()->{while(!server.isClosed())try(Socket socket=server.accept()){
                socket.setSoTimeout(3000);
                BufferedReader reader=new BufferedReader(new InputStreamReader(socket.getInputStream(),StandardCharsets.US_ASCII));
                String first=reader.readLine(),line;
                while((line=reader.readLine())!=null && !line.isEmpty())if(line.toLowerCase(Locale.ROOT).startsWith("cookie:"))cookies.incrementAndGet();
                boolean redirect=first!=null && first.contains(" /redirect ");
                if(first!=null && first.contains(" /destination "))destinationCalls.incrementAndGet();
                String answer=redirect?"HTTP/1.1 302 Found\r\nLocation: /destination\r\n":"HTTP/1.1 204 No Content\r\n";
                socket.getOutputStream().write((answer+"Content-Length: 0\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            }catch(IOException ignored){}});
            thread.setDaemon(true);thread.start();
        }
        String url(String path){return "http://127.0.0.1:"+server.getLocalPort()+path;}
        public void close() throws Exception {server.close();thread.join(1000);}
    }
}
