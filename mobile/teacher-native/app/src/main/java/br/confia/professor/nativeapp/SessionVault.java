package br.confia.professor.nativeapp;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONObject;

/** No plaintext fallback. NoBackupFilesDir excludes cloud backup and transfer. */
final class SessionVault {
    private static final String ALIAS="confia.mobile.session.v1";
    private final AtomicFile file;
    SessionVault(Context context) {file=new AtomicFile(new File(context.getNoBackupFilesDir(),"mobile-session.enc"));}
    private SecretKey key(boolean create) throws Exception {
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore"); ks.load(null);
        if(!ks.containsAlias(ALIAS)) {
            if(!create) throw new SecurityException();
            KeyGenerator gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).setRandomizedEncryptionRequired(true).build());gen.generateKey();
        }
        return (SecretKey)ks.getKey(ALIAS,null);
    }
    synchronized JSONObject read() throws Exception {
        if(!file.getBaseFile().exists()) return null;
        try {
            if(file.getBaseFile().length()>4096) throw new SecurityException();
            byte[] packed=file.readFully();if(packed.length<29 || packed[0]!=1) throw new SecurityException();
            Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Arrays.copyOfRange(packed,1,13)));
            cipher.updateAAD(ALIAS.getBytes(StandardCharsets.UTF_8));
            byte[] plain=cipher.doFinal(Arrays.copyOfRange(packed,13,packed.length));
            try {return new JSONObject(new String(plain,StandardCharsets.UTF_8));} finally {Arrays.fill(plain,(byte)0);}
        } catch(Exception e) {clear();throw new SecurityException("Sessão local indisponível. Entre novamente.");}
    }
    synchronized void write(JSONObject value) throws Exception {
        FileOutputStream output=null;
        byte[] plain=value.toString().getBytes(StandardCharsets.UTF_8);
        try {
            Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key(true));
            cipher.updateAAD(ALIAS.getBytes(StandardCharsets.UTF_8));
            byte[] encrypted=cipher.doFinal(plain);output=file.startWrite();output.write(1);output.write(cipher.getIV());output.write(encrypted);file.finishWrite(output);
        } catch(Exception e) {if(output!=null)file.failWrite(output);clear();throw e;}
        finally {Arrays.fill(plain,(byte)0);}
    }
    synchronized void clear() {
        file.delete();
        try {KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);ks.deleteEntry(ALIAS);}catch(Exception ignored){}
    }
}
