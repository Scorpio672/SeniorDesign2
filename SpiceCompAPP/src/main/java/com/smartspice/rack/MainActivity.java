package com.smartspice.rack;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.net.Uri;
import android.webkit.*;
import android.widget.Toast;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
public class MainActivity extends Activity {
 private ValueCallback<Uri[]> chooser;
 private String pending;
 @Override public void onCreate(Bundle b){super.onCreate(b); WebView w=new WebView(this); setContentView(w);
 w.getSettings().setJavaScriptEnabled(true); w.getSettings().setDomStorageEnabled(true); w.getSettings().setAllowFileAccess(false); w.getSettings().setAllowContentAccess(true);
 w.addJavascriptInterface(new Object(){ @JavascriptInterface public void exportJson(String json){runOnUiThread(()->{pending=json; Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/json").putExtra(Intent.EXTRA_TITLE,"spice-companion-backup.json"); startActivityForResult(i,2);});}},"AndroidBackup");
 w.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}});
 w.setWebChromeClient(new WebChromeClient(){@Override public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams p){if(chooser!=null)chooser.onReceiveValue(null); chooser=cb; Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"); startActivityForResult(i,1);return true;}});
 w.loadUrl("file:///android_asset/index.html"); }
 @Override protected void onActivityResult(int req,int result,Intent data){super.onActivityResult(req,result,data); if(req==1&&chooser!=null){chooser.onReceiveValue(result==RESULT_OK&&data!=null&&data.getData()!=null?new Uri[]{data.getData()}:null);chooser=null;} if(req==2){if(result==RESULT_OK&&data!=null&&pending!=null){try(OutputStream out=getContentResolver().openOutputStream(data.getData())){out.write(pending.getBytes(StandardCharsets.UTF_8));Toast.makeText(this,"Backup saved",Toast.LENGTH_SHORT).show();}catch(Exception e){Toast.makeText(this,"Backup failed",Toast.LENGTH_LONG).show();}}pending=null;}}
}
