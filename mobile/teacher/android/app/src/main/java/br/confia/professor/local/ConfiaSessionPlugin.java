package br.confia.professor.local;

import android.net.Uri;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.JSObject;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.*;
import okhttp3.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import org.json.*;

@CapacitorPlugin(name="ConfiaSession")
public class ConfiaSessionPlugin extends Plugin {
    private final ExecutorService executor=Executors.newFixedThreadPool(2);
    private final OkHttpClient http=NativeHttpClient.create();
    private final AtomicLong epoch=new AtomicLong();
    private final Object lock=new Object();
    private SessionVault vault;
    private JSONObject session;
    private NativePolicy policy;
    private File files;
    private int reservedFileBytes;

    @Override public void load() {
        vault=new SessionVault(getContext());files=new File(getContext().getCacheDir(),"mobile-files");files.mkdirs();
        try {
            JSONArray entries=new JSONArray(readPolicy());
            List<String[]> routes=new ArrayList<>();
            for(int i=0;i<entries.length();i++){JSONObject x=entries.getJSONObject(i);routes.add(new String[]{x.getString("method"),x.getString("regex")});}
            routes.add(new String[]{"POST","/auth/login"});routes.add(new String[]{"POST","/auth/logout"});routes.add(new String[]{"GET","/auth/me"});
            policy=new NativePolicy(BuildConfig.CONFIA_API_BASE_URL,BuildConfig.DEBUG,routes);
            session=vault.read();
            if(!BuildConfig.CONFIA_NATIVE_SESSION) clearLocal();
            if(session!=null && (!BuildConfig.CONFIA_API_BASE_URL.equals(session.optString("base")) || session.optLong("expires_at")<=System.currentTimeMillis()/1000 || !session.optString("token").matches("[A-Za-z0-9_-]{43}") || !session.optString("csrf").matches("[A-Za-z0-9_-]{43}"))) clearLocal();
        } catch(Exception ignored) {clearLocal();}
    }
    private String readPolicy() throws Exception {
        try(InputStream input=getContext().getAssets().open("confia-native-routes.json")) {
            ByteArrayOutputStream out=new ByteArrayOutputStream();copyLimited(input,out,65536);return out.toString("UTF-8");
        }
    }
    @Override public Boolean shouldOverrideLoad(Uri url) {return !NativePolicy.trustedPage(url.toString());}
    private void clearLocal() {
        synchronized(lock){session=null;if(vault!=null)vault.clear();if(files!=null){File[] list=files.listFiles();if(list!=null)for(File f:list)f.delete();}}
    }
    private void run(PluginCall call, Runnable task) {
        getActivity().runOnUiThread(()->{
            if(!BuildConfig.CONFIA_NATIVE_SESSION || policy==null || !NativePolicy.trustedPage(getBridge().getWebView().getUrl())) {call.reject("Transporte móvel indisponível.");return;}
            task.run();
        });
    }
    private JSONObject active() throws Exception {
        synchronized(lock){if(session==null || session.getLong("expires_at")<=System.currentTimeMillis()/1000){clearLocal();return null;}return session;}
    }
    private static JSObject response(int code,String body) {JSObject result=new JSObject();result.put("status",code);result.put("body",body);return result;}
    private JSObject exchange(String path,String method,String body,JSONObject credentials,long generation) throws Exception {
        Request.Builder request=new Request.Builder().url(policy.target(path,method).toURL())
            .header("Origin","https://localhost").header("X-Confia-Client","android");
        if(credentials!=null){request.header("Authorization","Bearer "+credentials.getString("token"));if(!method.equals("GET"))request.header("X-Confia-CSRF",credentials.getString("csrf"));}
        RequestBody payload=null;
        if(!method.equals("GET")) {
            byte[] bytes=(body==null?"":body).getBytes(StandardCharsets.UTF_8);
            if(bytes.length>16*1024*1024)throw new SecurityException();
            payload=RequestBody.create(MediaType.get("application/json; charset=utf-8"),bytes);
        }
        request.method(method,payload);
        try(okhttp3.Response response=http.newCall(request.build()).execute()) {
            int code=response.code();NativePolicy.checkResponse(code);
            String type=response.header("Content-Type","").split(";")[0];
            if(response.body()==null || code==204)return response(code,"");
            try(InputStream input=response.body().byteStream()) {
                if(code==200 && Arrays.asList("image/png","image/jpeg","application/pdf").contains(type)) {
                    synchronized(lock) {
                        long used=reservedFileBytes;File[] existing=files.listFiles();if(existing!=null)for(File f:existing)used+=f.length();
                        if(used+8*1024*1024>32*1024*1024)throw new IOException("Private file cache limit");
                        reservedFileBytes+=8*1024*1024;
                    }
                    File file=new File(files,UUID.randomUUID()+ (type.equals("application/pdf")?".pdf":type.equals("image/png")?".png":".jpg"));
                    try(OutputStream out=new FileOutputStream(file)){copyLimited(input,out,8*1024*1024);}
                    catch(Exception e){file.delete();throw e;}
                    finally{synchronized(lock){reservedFileBytes-=8*1024*1024;}}
                    if(generation!=epoch.get()){file.delete();throw new SecurityException();}
                    JSObject result=response(code,"");result.put("file",Uri.fromFile(file).toString());result.put("contentType",type);return result;
                }
                ByteArrayOutputStream output=new ByteArrayOutputStream();copyLimited(input,output,8*1024*1024);
                if(!type.equals("application/json") && code!=204)throw new SecurityException();
                return response(code,output.toString(StandardCharsets.UTF_8.name()));
            }
        }
    }
    private static void copyLimited(InputStream input,OutputStream out,int max) throws Exception {
        byte[] buffer=new byte[16384];int total=0,count;
        while((count=input.read(buffer))!=-1){total+=count;if(total>max)throw new SecurityException();out.write(buffer,0,count);}
    }
    @PluginMethod public void login(PluginCall call) {run(call,()->{
        final long generation=epoch.incrementAndGet();clearLocal();
        String login=call.getString("login"), password=call.getString("password");
        // Detach credentials from Capacitor's saved call as soon as they are read.
        call.getData().remove("password");call.getData().remove("login");
        executor.execute(()->{
            try {
                JSONObject body=new JSONObject();body.put("login",login);body.put("password",password);
                JSObject result=exchange("/auth/login","POST",body.toString(),null,generation);body.remove("password");
                if(result.getInteger("status")==200){
                    JSONObject received=new JSONObject(result.getString("body"));
                    if(!received.getString("token").matches("[A-Za-z0-9_-]{43}") || !received.getString("csrf").matches("[A-Za-z0-9_-]{43}") || received.getLong("expires_at")<=0)throw new SecurityException();
                    received.put("base",BuildConfig.CONFIA_API_BASE_URL);
                    boolean stale;
                    synchronized(lock){stale=generation!=epoch.get();if(!stale){vault.write(received);session=received;}}
                    if(stale){try{exchange("/auth/logout","POST",null,received,generation);}catch(Exception ignored){}call.reject("Solicitação cancelada.");return;}
                    result=response(200,received.getJSONObject("user").toString());
                }
                if(generation==epoch.get())call.resolve(result);else call.reject("Solicitação cancelada.");
            } catch(Exception ignored){if(generation==epoch.get())clearLocal();call.reject("Não foi possível entrar. Verifique a conexão e tente novamente.");}
        });
    });}
    @PluginMethod public void request(PluginCall call) {run(call,()->{
        final long generation=epoch.get();String path=call.getString("path"),method=call.getString("method","GET"),body=call.getString("body");
        if(path==null || path.startsWith("/auth/") && !path.equals("/auth/me")){call.reject("Operação não permitida.");return;}
        executor.execute(()->{
            try {
                JSONObject value=active();if(value==null){call.resolve(response(401,"{\"detail\":\"Entre novamente.\"}"));return;}
                JSObject result=exchange(path,method,body,value,generation);
                if(generation!=epoch.get()){call.reject("Solicitação cancelada.");return;}
                int status=result.getInteger("status");if(status==401 || (status==403 && path.equals("/auth/me"))){epoch.incrementAndGet();clearLocal();}
                if(path.equals("/auth/me") && status==200) result=response(200,new JSONObject(result.getString("body")).getJSONObject("user").toString());
                call.resolve(result);
            } catch(Exception ignored){call.reject("Não foi possível concluir a solicitação. Verifique a conexão.");}
        });
    });}
    @PluginMethod public void logout(PluginCall call) {run(call,()->{
        JSONObject previous; synchronized(lock){previous=session;epoch.incrementAndGet();clearLocal();}
        getBridge().getWebView().clearCache(true);
        executor.execute(()->{
            boolean confirmed=false;
            try{if(previous!=null){int status=exchange("/auth/logout","POST",null,previous,epoch.get()).getInteger("status");confirmed=status==204 || status==401;}}
            catch(Exception ignored){}
            JSObject result=new JSObject();result.put("remoteConfirmed",confirmed);call.resolve(result);
        });
    });}
    @Override protected void handleOnDestroy(){epoch.incrementAndGet();executor.shutdownNow();}
}
