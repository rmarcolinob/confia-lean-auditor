package br.confia.professor.nativeapp;

import java.net.URI;
import java.util.List;
import java.util.Arrays;
import java.util.regex.Pattern;

/** Pure Java boundary, also tested on the host JVM (not an Android runtime test). */
public final class NativePolicy {
    private final URI base;
    private final List<String[]> routes;
    public NativePolicy(String address, boolean debug, List<String[]> routes) throws Exception {
        base = new URI(address);
        if (base.getUserInfo()!=null || base.getQuery()!=null || base.getFragment()!=null ||
            base.getHost()==null || !(base.getPath().isEmpty() || base.getPath().equals("/"))) throw new SecurityException();
        boolean local = debug && address.equals("http://localhost:8891");
        if (!local && !"https".equals(base.getScheme())) throw new SecurityException();
        this.routes = routes;
    }
    public static boolean trustedPage(String address) {
        try {
            URI uri = new URI(address);
            return "https".equals(uri.getScheme()) && "localhost".equals(uri.getHost()) && uri.getPort()==-1 &&
                uri.getUserInfo()==null && Arrays.asList("/index.html", "/", "/mobile/index.html", "/mobile/workspace.html", "/mobile/institutional.html").contains(uri.getPath());
        } catch (Exception e) { return false; }
    }
    public URI target(String path, String method) throws Exception {
        if (path==null || path.length()>2048 || path.contains("\\") || path.contains("//")) throw new SecurityException();
        URI relative = new URI(path);
        String raw = relative.getRawPath();
        if (relative.isAbsolute() || relative.getRawAuthority()!=null || relative.getFragment()!=null || raw==null || !raw.startsWith("/") || raw.contains("%")) throw new SecurityException();
        for (String part: raw.split("/")) if (part.equals(".") || part.equals("..")) throw new SecurityException();
        if (relative.getRawQuery()!=null) for (String query:relative.getRawQuery().split("&")) {
            String name=query.split("=",2)[0];
            if (!Arrays.asList("period","exam","limit","offset","status","source_mode","problem_id","assessment_id","school_id","classroom_id","academic_year").contains(name)) throw new SecurityException();
        }
        boolean found=false;
        for(String[] route:routes) if(route[0].equals(method) && Pattern.matches(route[1],raw)) {found=true;break;}
        if(!found) throw new SecurityException();
        return new URI(base.getScheme()+"://"+base.getRawAuthority()+"/mobile-api/v1"+path);
    }
    public static void checkResponse(int status) {
        // Never follow even same-origin redirects carrying credentials.
        if(status>=300 && status<400) throw new SecurityException();
    }
}
