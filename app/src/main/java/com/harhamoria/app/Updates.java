package com.harhamoria.app;

import android.app.AlertDialog;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.widget.*;
import java.io.*;
import java.net.URL;
import java.security.MessageDigest;
import java.util.*;
import javax.net.ssl.HttpsURLConnection;
import com.google.firebase.firestore.*;

final class Updates {
    private static final long LIMIT=100L*1024*1024;
    private static final String RELEASE_PATH="/IsaacFarache/HarHamoria-Releases/releases/download/";
    private static final Set<String> HOSTS=new HashSet<>(Arrays.asList("github.com","release-assets.githubusercontent.com","objects.githubusercontent.com","github-releases.githubusercontent.com"));
    private static boolean downloading;
    static long installedCode(MainActivity a) {
        try { PackageInfo p=a.getPackageManager().getPackageInfo(a.getPackageName(),0); return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode; }
        catch(Exception e){return Long.MAX_VALUE;}
    }
    static String installedLabel(MainActivity a){
        try {PackageInfo p=a.getPackageManager().getPackageInfo(a.getPackageName(),0);return p.versionName+" · compilación "+installedCode(a);}
        catch(Exception e){return "Versión no disponible";}
    }
    private static boolean visible(MainActivity a){return !a.isDestroyed()&&!a.isFinishing()&&!MainActivity.isLocked();}
    private static String safeError(Throwable e){
        String m=e.getMessage();if(m==null||m.isEmpty())return e.getClass().getSimpleName();
        // Never expose signed CDN query strings or request URLs in copied diagnostics.
        return m.replaceAll("https?://\\S+","[URL omitida]");
    }
    private static void error(MainActivity a,String stage,Throwable e,Runnable retry){
        if(!visible(a))return;
        String message=stage+"\n"+safeError(e)+"\n\nVersión instalada: "+installedLabel(a);
        AlertDialog.Builder b=new AlertDialog.Builder(a).setTitle("Error de actualización").setMessage(message).setNegativeButton("Cerrar",null).setNeutralButton("Copiar error",(d,w)->{android.content.ClipboardManager cm=(android.content.ClipboardManager)a.getSystemService(Context.CLIPBOARD_SERVICE);if(cm!=null)cm.setPrimaryClip(ClipData.newPlainText("Actualización",message));});
        if(retry!=null)b.setPositiveButton("Reintentar",(d,w)->retry.run());a.show(b.create());
    }
    static void check(MainActivity a,boolean manual){
        if(!visible(a)||downloading)return;
        FirebaseFirestore.getInstance().document("public/update").get(Source.SERVER).addOnSuccessListener(d->{
            if(!visible(a)||downloading)return;
            try{
                if(!d.exists()){if(manual)a.toast("No hay una actualización publicada");return;}
                Long code=d.getLong("versionCode");String url=d.getString("url"),hash=d.getString("sha256");
                if(code==null||code<=0)throw new IOException("El registro de actualización no contiene un VersionCode válido");
                if(code<=installedCode(a)){if(manual)a.toast("Ya tenés la última versión disponible");return;}
                if(url==null||hash==null||!hash.matches("(?i)[0-9a-f]{64}"))throw new IOException("La publicación no tiene una descarga verificable");
                validate(new URL(url),true);
                String name=d.getString("versionName"),notes=d.getString("notes");
                a.show(new AlertDialog.Builder(a).setTitle("Nueva actualización disponible").setMessage((name==null?"Compilación "+code:name)+(notes==null?"":"\n\n"+notes)).setNegativeButton("Más tarde",null).setPositiveButton("Descargar e instalar",(x,y)->download(a,code,url,hash)).create());
            }catch(Exception e){if(manual)error(a,"Registro de actualización",e,()->check(a,true));}
        }).addOnFailureListener(e->{if(manual)error(a,"Consulta a Firestore",e,()->check(a,true));});
    }
    private static void validate(URL u,boolean initial)throws IOException{
        String host=u.getHost().toLowerCase(Locale.ROOT);
        if(!"https".equalsIgnoreCase(u.getProtocol())||u.getUserInfo()!=null||(u.getPort()!=-1&&u.getPort()!=443)||!HOSTS.contains(host))throw new IOException("Destino HTTPS no autorizado: "+host);
        if(initial&&(!"github.com".equals(host)||!u.getPath().startsWith(RELEASE_PATH)||!u.getPath().endsWith(".apk")))throw new IOException("El enlace no pertenece a HarHamoria-Releases");
    }
    private static final class Job {
        volatile boolean canceled;
        volatile HttpsURLConnection connection;
        void cancel(){canceled=true; HttpsURLConnection c=connection;if(c!=null)new Thread(c::disconnect).start();}
        void check(MainActivity a)throws IOException{if(canceled||a.isDestroyed()||a.isFinishing())throw new InterruptedIOException("Descarga cancelada");if(MainActivity.isLocked())throw new InterruptedIOException("Descarga interrumpida por Shabbat / Iom Tov");}
    }
    private static HttpsURLConnection openApk(MainActivity a,Job job,String url)throws IOException{
        URL u=new URL(url);
        for(int i=0;i<10;i++){
            job.check(a);validate(u,i==0);
            HttpsURLConnection c=(HttpsURLConnection)u.openConnection();job.connection=c;
            c.setConnectTimeout(20000);c.setReadTimeout(45000);c.setInstanceFollowRedirects(false);c.setUseCaches(false);
            c.setRequestProperty("User-Agent","HarHamoria-Android-Updater/1.0");c.setRequestProperty("Accept","application/octet-stream, application/vnd.android.package-archive, */*");c.setRequestProperty("Accept-Encoding","identity");
            boolean keep=false;
            try{
                int status=c.getResponseCode();
                if(status==200){keep=true;return c;}
                if(status==301||status==302||status==303||status==307||status==308){String location=c.getHeaderField("Location");if(location==null||location.isEmpty())throw new IOException("HTTP "+status+" sin destino en "+u.getHost());u=new URL(u,location);}
                else throw new IOException("HTTP "+status+" en "+u.getHost()+" (redirecciones: "+i+")");
            }finally{if(!keep){c.disconnect();job.connection=null;}}
        }
        throw new IOException("Demasiadas redirecciones HTTPS (10)");
    }
    static void download(MainActivity a,long version,String url,String hash){
        if(!visible(a)||downloading)return;
        if(!a.getPackageManager().canRequestPackageInstalls()){
            a.show(new AlertDialog.Builder(a).setTitle("Permitir instalar actualizaciones").setMessage("Android requiere autorización para instalar un APK desde Har Hamoria. Después de habilitarla, volvé a Buscar actualizaciones.").setNegativeButton("Cancelar",null).setPositiveButton("Abrir ajustes",(x,y)->a.startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+a.getPackageName())))).create());return;
        }
        downloading=true;Job job=new Job();
        LinearLayout layout=a.form();TextView label=new TextView(a);label.setText("Conectando con GitHub…");label.setTextColor(a.ink);layout.addView(label);
        ProgressBar progress=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setIndeterminate(true);layout.addView(progress,new LinearLayout.LayoutParams(-1,-2));
        AlertDialog dialog=new AlertDialog.Builder(a).setTitle("Descargando actualización").setView(layout).setNegativeButton("Cancelar",(x,y)->job.cancel()).setCancelable(false).create();
        dialog.setOnDismissListener(d->{if(MainActivity.isLocked()||a.isFinishing()||a.isDestroyed())job.cancel();});a.show(dialog);
        new Thread(()->{
            File target=null;boolean success=false;String stage="Conexión y descarga";
            try{
                job.check(a);File dir=new File(a.getCacheDir(),"pdfs");if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("No se pudo crear la carpeta de descarga");
                target=File.createTempFile("HarHamoria-update-",".apk",dir);
                MessageDigest sha=MessageDigest.getInstance("SHA-256");
                HttpsURLConnection conn=openApk(a,job,url);
                try{
                    long expected=conn.getContentLengthLong();String type=conn.getContentType();
                    if(expected>LIMIT)throw new IOException("APK demasiado grande");
                    if(type!=null&&(type.toLowerCase(Locale.ROOT).startsWith("text/")||type.toLowerCase(Locale.ROOT).contains("json")))throw new IOException("El servidor devolvió "+type+" en lugar del APK ("+conn.getURL().getHost()+")");
                    try(InputStream in=conn.getInputStream();FileOutputStream out=new FileOutputStream(target)){
                        byte[] b=new byte[32768];int n;long total=0,last=0;
                        while((n=in.read(b))!=-1){job.check(a);total+=n;if(total>LIMIT)throw new IOException("APK demasiado grande");sha.update(b,0,n);out.write(b,0,n);
                            long now=android.os.SystemClock.elapsedRealtime();if(now-last>=200){last=now;final long count=total;final int pct=expected>0?(int)Math.min(100,total*100/expected):-1;a.runOnUiThread(()->{if(dialog.isShowing()&&!job.canceled){progress.setIndeterminate(pct<0);if(pct>=0)progress.setProgress(pct);label.setText(String.format(Locale.US,pct>=0?"%d%% · %.1f MB":"%.1f MB descargados",pct>=0?new Object[]{pct,count/1048576.0}:new Object[]{count/1048576.0}));}});}
                        }
                        if(expected>=0&&expected!=total)throw new IOException("Descarga incompleta: "+total+" de "+expected+" bytes");
                        if(total==0)throw new IOException("El APK está vacío");
                    }
                }finally{conn.disconnect();job.connection=null;}
                job.check(a);stage="Verificación del APK";a.runOnUiThread(()->{if(dialog.isShowing()){progress.setIndeterminate(true);label.setText("Verificando integridad, versión y firma…");}});
                StringBuilder actual=new StringBuilder();for(byte b:sha.digest())actual.append(String.format(Locale.ROOT,"%02x",b&255));if(!hash.equalsIgnoreCase(actual.toString()))throw new SecurityException("El archivo no coincide con su SHA-256");
                PackageManager pm=a.getPackageManager();int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
                PackageInfo archive=pm.getPackageArchiveInfo(target.getAbsolutePath(),flags),installed=pm.getPackageInfo(a.getPackageName(),flags);
                if(archive==null||!a.getPackageName().equals(archive.packageName))throw new SecurityException("Paquete incorrecto");
                long ver=Build.VERSION.SDK_INT>=28?archive.getLongVersionCode():archive.versionCode;
                android.content.pm.Signature[] incoming=Build.VERSION.SDK_INT>=28?(archive.signingInfo==null?null:archive.signingInfo.getApkContentsSigners()):archive.signatures,old=Build.VERSION.SDK_INT>=28?(installed.signingInfo==null?null:installed.signingInfo.getApkContentsSigners()):installed.signatures;
                if(ver!=version||ver<=installedCode(a)||incoming==null||old==null||incoming.length==0||old.length==0||!new HashSet<>(Arrays.asList(incoming)).equals(new HashSet<>(Arrays.asList(old))))throw new SecurityException("Versión o firma incorrecta");
                job.check(a);final File file=target;success=true;
                a.runOnUiThread(()->{downloading=false;dialog.dismiss();if(!visible(a)||job.canceled){file.delete();return;}try{Uri uri=androidx.core.content.FileProvider.getUriForFile(a,a.getPackageName()+".pdfs",file);a.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));}catch(Exception e){file.delete();error(a,"Abrir instalador",e,()->download(a,version,url,hash));}});
            }catch(Exception e){final String failedStage=stage;a.runOnUiThread(()->{downloading=false;dialog.dismiss();if(!job.canceled)error(a,failedStage,e,()->download(a,version,url,hash));});}
            finally{if(!success&&target!=null)target.delete();}
        },"HarHamoria-Update").start();
    }
}
