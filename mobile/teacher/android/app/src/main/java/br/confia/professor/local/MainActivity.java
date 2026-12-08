package br.confia.professor.local;
import android.os.Bundle;
import com.getcapacitor.BridgeActivity;
public class MainActivity extends BridgeActivity {
    @Override public void onCreate(Bundle savedInstanceState) {
        registerPlugin(ConfiaSessionPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
