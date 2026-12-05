package com.moon.lingualive;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.text.Editable;
import android.text.Html;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int INK = Color.rgb(31, 35, 61), MUTED = Color.rgb(122, 128, 150), PURPLE = Color.rgb(93, 80, 218), BG = Color.rgb(246, 247, 251);
    private static final String[] NAMES = {"Español", "Inglés", "Francés", "Portugués", "Italiano", "Alemán", "Japonés", "Coreano", "Chino simplificado", "Árabe", "Hindi", "Ruso", "Turco", "Neerlandés", "Polaco", "Ucraniano", "Griego", "Sueco", "Indonesio", "Vietnamita", "Tailandés", "Hebreo", "Catalán", "Rumano", "Checo", "Danés", "Finés", "Noruego", "Húngaro"};
    private static final String[] CODES = {"es", "en", "fr", "pt", "it", "de", "ja", "ko", "zh-CN", "ar", "hi", "ru", "tr", "nl", "pl", "uk", "el", "sv", "id", "vi", "th", "he", "ca", "ro", "cs", "da", "fi", "no", "hu"};
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newFixedThreadPool(2);
    private int source = 0, target = 1, generation = 0;
    private boolean listening = false, ttsReady = false, autoSpeak = true, changingText = false, destroyed = false;
    private String translated = "";
    private EditText input;
    private TextView output, status, count, sourceButton, targetButton, mic, autoButton;
    private SpeechRecognizer recognizer;
    private TextToSpeech tts;
    private Runnable pending;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG); getWindow().setNavigationBarColor(BG);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        source = getPreferences(MODE_PRIVATE).getInt("source", 0); target = getPreferences(MODE_PRIVATE).getInt("target", 1);
        if (source < 0 || source >= NAMES.length || target < 0 || target >= NAMES.length) { source = 0; target = 1; }
        autoSpeak = getPreferences(MODE_PRIVATE).getBoolean("auto", true);
        createUi();
        tts = new TextToSpeech(this, result -> { ttsReady = result == TextToSpeech.SUCCESS; });
    }

    private int dp(float n) { return (int)(n * getResources().getDisplayMetrics().density + .5f); }
    private GradientDrawable shape(int color, float radius) { GradientDrawable d = new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); return d; }
    private TextView text(String value, float size, int color, boolean bold) { TextView t = new TextView(this); t.setText(value); t.setTextSize(size); t.setTextColor(color); if (bold) t.setTypeface(Typeface.DEFAULT, Typeface.BOLD); t.setGravity(Gravity.CENTER_VERTICAL); return t; }
    private LinearLayout vertical() { LinearLayout l = new LinearLayout(this); l.setOrientation(LinearLayout.VERTICAL); return l; }
    private LinearLayout horizontal() { LinearLayout l = new LinearLayout(this); l.setOrientation(LinearLayout.HORIZONTAL); l.setGravity(Gravity.CENTER_VERTICAL); return l; }
    private LinearLayout.LayoutParams lp(int w, int h) { return new LinearLayout.LayoutParams(w < 0 ? w : dp(w), h < 0 ? h : dp(h)); }
    private void addGap(LinearLayout parent, int height) { parent.addView(new View(this), lp(1, height)); }
    private TextView pill(String label, int color, int background) { TextView v = text(label, 14, color, true); v.setGravity(Gravity.CENTER); v.setPadding(dp(12), 0, dp(12), 0); v.setBackground(shape(background, 15)); return v; }
    private LinearLayout card(int color) { LinearLayout c = vertical(); c.setPadding(dp(20), dp(18), dp(20), dp(18)); c.setBackground(shape(color, 24)); return c; }
    private void createUi() {
        ScrollView scroll = new ScrollView(this); scroll.setFillViewport(true); scroll.setBackgroundColor(BG);
        LinearLayout root = vertical(); root.setPadding(dp(22), dp(18), dp(22), dp(26)); scroll.addView(root); setContentView(scroll);
        LinearLayout top = horizontal(); TextView logo = pill("✦", Color.WHITE, PURPLE); top.addView(logo, lp(42, 42));
        LinearLayout brand = vertical(); LinearLayout.LayoutParams bp = lp(0, -2); bp.weight = 1; bp.leftMargin = dp(11); top.addView(brand, bp);
        brand.addView(text("lingua live", 20, INK, true)); brand.addView(text("TU VOZ, SIN FRONTERAS", 9, MUTED, true));
        TextView history = pill("◷", INK, Color.WHITE); history.setContentDescription("Historial"); history.setOnClickListener(v -> showHistory()); top.addView(history, lp(44, 44)); root.addView(top);
        addGap(root, 29);
        root.addView(text("Conecta con", 30, INK, true)); root.addView(text("el mundo.", 30, PURPLE, true)); addGap(root, 6);
        root.addView(text("Traduce tus palabras, comparte tu voz.", 14, MUTED, false)); addGap(root, 23);
        LinearLayout langs = horizontal();
        sourceButton = pill("", INK, Color.WHITE); targetButton = pill("", INK, Color.WHITE);
        LinearLayout.LayoutParams equal = lp(0, 55); equal.weight = 1; langs.addView(sourceButton, equal);
        TextView swap = pill("⇄", PURPLE, 0xFFEAE8FC); LinearLayout.LayoutParams swp = lp(46, 46); swp.setMargins(dp(8), 0, dp(8), 0); langs.addView(swap, swp);
        LinearLayout.LayoutParams equal2 = lp(0, 55); equal2.weight = 1; langs.addView(targetButton, equal2); root.addView(langs);
        sourceButton.setOnClickListener(v -> chooseLanguage(true)); targetButton.setOnClickListener(v -> chooseLanguage(false)); swap.setOnClickListener(v -> swap()); updateLanguages();
        addGap(root, 15);
        LinearLayout original = card(Color.WHITE); LinearLayout header = horizontal(); TextView label = text("TEXTO ORIGINAL", 11, MUTED, true); LinearLayout.LayoutParams fill = lp(0, -2); fill.weight = 1; header.addView(label, fill);
        TextView clear = text("Borrar  ×", 12, MUTED, true); clear.setOnClickListener(v -> input.setText("")); header.addView(clear); original.addView(header); addGap(original, 8);
        input = new EditText(this); input.setTextSize(19); input.setTextColor(INK); input.setHintTextColor(0xFFADB1C1); input.setHint("Escribe o toca el micrófono..."); input.setBackgroundColor(Color.TRANSPARENT); input.setGravity(Gravity.TOP | Gravity.START); input.setMinLines(3); input.setMaxLines(7); input.setPadding(0, dp(5), 0, dp(5)); original.addView(input, lp(-1, -2));
        LinearLayout bottom = horizontal(); count = text("0 / 500 bytes", 11, MUTED, false); LinearLayout.LayoutParams grow = lp(0, -2); grow.weight = 1; bottom.addView(count, grow);
        TextView translate = pill("Traducir  →", PURPLE, 0xFFF0EEFF); translate.setOnClickListener(v -> requestTranslation(true, false)); bottom.addView(translate, lp(-2, 40)); original.addView(bottom); root.addView(original);
        input.addTextChangedListener(new TextWatcher() { public void beforeTextChanged(CharSequence s, int start, int c, int a) {} public void onTextChanged(CharSequence s, int start, int before, int c) { count.setText(s.toString().getBytes(StandardCharsets.UTF_8).length + " / 500 bytes"); if (!changingText) schedule(false); } public void afterTextChanged(Editable e) {} });
        addGap(root, 14);
        LinearLayout result = card(0xFFEEECFF); LinearLayout resultHead = horizontal(); TextView rl = text("TRADUCCIÓN", 11, PURPLE, true); LinearLayout.LayoutParams rh = lp(0, -2); rh.weight = 1; resultHead.addView(rl, rh);
        TextView copy = text("Copiar", 12, PURPLE, true); copy.setOnClickListener(v -> copyResult()); resultHead.addView(copy); result.addView(resultHead); addGap(result, 12);
        output = text("Tu traducción aparecerá aquí.", 20, 0xFF9994BB, false); output.setMinHeight(dp(92)); output.setGravity(Gravity.TOP); output.setTextIsSelectable(true); result.addView(output, lp(-1, -2));
        LinearLayout actions = horizontal(); TextView speak = pill("▷  Escuchar", PURPLE, Color.WHITE); speak.setOnClickListener(v -> speak()); actions.addView(speak, lp(-2, 40)); TextView share = pill("Compartir ↗", PURPLE, Color.WHITE); LinearLayout.LayoutParams sp = lp(-2, 40); sp.leftMargin = dp(8); actions.addView(share, sp); share.setOnClickListener(v -> shareResult()); result.addView(actions); root.addView(result);
        addGap(root, 14); status = text("●  Lista para traducir", 12, MUTED, false); root.addView(status);
        addGap(root, 20);
        LinearLayout micRow = horizontal(); micRow.setGravity(Gravity.CENTER); mic = pill("🎙  Hablar para traducir", Color.WHITE, PURPLE); mic.setOnClickListener(v -> toggleMic()); micRow.addView(mic, lp(-1, 58)); root.addView(micRow);
        addGap(root, 13); autoButton = text("", 13, MUTED, true); autoButton.setGravity(Gravity.CENTER); autoButton.setOnClickListener(v -> { autoSpeak = !autoSpeak; getPreferences(MODE_PRIVATE).edit().putBoolean("auto", autoSpeak).apply(); updateAuto(); }); root.addView(autoButton, lp(-1, 34)); updateAuto();
        TextView info = text("ℹ  Cómo funciona y privacidad", 12, MUTED, false); info.setGravity(Gravity.CENTER); info.setOnClickListener(v -> showInfo()); root.addView(info, lp(-1, 36));
    }
    private void updateAuto() { autoButton.setText("Audio automático al terminar: " + (autoSpeak ? "ACTIVADO" : "DESACTIVADO")); }
    private void updateLanguages() { sourceButton.setText(NAMES[source] + "  ▾"); targetButton.setText(NAMES[target] + "  ▾"); getPreferences(MODE_PRIVATE).edit().putInt("source", source).putInt("target", target).apply(); }
    private void chooseLanguage(boolean isSource) { new AlertDialog.Builder(this).setTitle(isSource ? "Idioma original" : "Traducir a").setSingleChoiceItems(NAMES, isSource ? source : target, (dialog, which) -> { if (isSource) source = which; else target = which; dialog.dismiss(); stopListening(); updateLanguages(); schedule(false); }).setNegativeButton("Cancelar", null).show(); }
    private void swap() { stopListening(); int old = source; source = target; target = old; String previous = translated; updateLanguages(); if (!previous.isEmpty()) input.setText(previous); else schedule(false); }
    private void schedule(boolean finalVoice) {
        generation++; if (pending != null) handler.removeCallbacks(pending);
        translated = ""; output.setText("Tu traducción aparecerá aquí."); output.setTextColor(0xFF9994BB);
        String s = input.getText().toString().trim(); if (s.isEmpty()) { status.setText("●  Lista para traducir"); return; }
        status.setText("●  Preparando traducción...");
        pending = () -> requestTranslation(finalVoice, finalVoice);
        handler.postDelayed(pending, finalVoice ? 0 : 1100);
    }
    private void requestTranslation(boolean save, boolean speakAfter) {
        if (pending != null) handler.removeCallbacks(pending); pending = null;
        final String original = input.getText().toString().trim(); final String from = CODES[source], to = CODES[target]; final int ticket = ++generation;
        if (original.isEmpty()) { status.setText("Escribe algo para traducir."); return; }
        if (original.getBytes(StandardCharsets.UTF_8).length > 500) { status.setText("El texto supera el límite de 500 bytes."); return; }
        status.setText("●  Traduciendo...");
        if (from.equals(to)) { deliver(ticket, original, original, from, to, save, speakAfter, null); return; }
        executor.execute(() -> {
            String result = null, error = null; HttpURLConnection conn = null;
            try {
                String address = "https://api.mymemory.translated.net/get?q=" + URLEncoder.encode(original, "UTF-8") + "&langpair=" + URLEncoder.encode(from + "|" + to, "UTF-8");
                conn = (HttpURLConnection)new URL(address).openConnection(); conn.setConnectTimeout(10000); conn.setReadTimeout(12000); conn.setRequestProperty("Accept", "application/json");
                if (conn.getResponseCode() != 200) throw new Exception("Servicio temporalmente no disponible.");
                ByteArrayOutputStream bytes = new ByteArrayOutputStream(); try (InputStream stream = conn.getInputStream()) { byte[] buffer = new byte[4096]; int n; while ((n = stream.read(buffer)) != -1) { bytes.write(buffer, 0, n); if (bytes.size() > 200000) throw new Exception("Respuesta demasiado grande."); } }
                JSONObject json = new JSONObject(bytes.toString("UTF-8")); if (json.optInt("responseStatus") != 200) throw new Exception("El servicio rechazó la solicitud o alcanzó su límite.");
                result = Html.fromHtml(json.getJSONObject("responseData").getString("translatedText"), Html.FROM_HTML_MODE_LEGACY).toString().trim();
                if (result.isEmpty()) throw new Exception("No se recibió una traducción.");
            } catch (Exception e) { error = "No se pudo traducir. Revisa Internet o inténtalo más tarde."; }
            finally { if (conn != null) conn.disconnect(); }
            final String r = result, failure = error; handler.post(() -> deliver(ticket, original, r, from, to, save, speakAfter, failure));
        });
    }
    private void deliver(int ticket, String original, String result, String from, String to, boolean save, boolean speakAfter, String error) {
        if (destroyed || ticket != generation) return;
        if (error != null) { translated = ""; output.setText("No se pudo obtener la traducción."); output.setTextColor(MUTED); status.setText(error); return; }
        translated = result; output.setText(result); output.setTextColor(INK); status.setText("●  Traducción lista");
        if (save) saveHistory(original, result, from, to); if (speakAfter && autoSpeak) speak();
    }
    private void toggleMic() {
        if (listening) { stopListening(); return; }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 42); return; }
        startListening();
    }
    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) { super.onRequestPermissionsResult(requestCode, permissions, results); if (requestCode == 42) { if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) startListening(); else status.setText("Permite el micrófono para usar la voz."); } }
    private void startListening() {
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { status.setText("No hay reconocimiento de voz instalado en este dispositivo."); return; }
        if (recognizer != null) { recognizer.destroy(); recognizer = null; }
        ((InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(input.getWindowToken(), 0);
        recognizer = SpeechRecognizer.createSpeechRecognizer(this); recognizer.setRecognitionListener(new RecognitionListener() {
            public void onReadyForSpeech(Bundle params) { status.setText("●  Escuchando... habla ahora"); }
            public void onBeginningOfSpeech() {} public void onRmsChanged(float rms) {} public void onBufferReceived(byte[] buffer) {} public void onEndOfSpeech() { status.setText("●  Procesando voz..."); }
            public void onError(int error) { listening = false; mic.setText("🎙  Hablar para traducir"); status.setText(error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT ? "No se detectó voz. Inténtalo de nuevo." : "No se pudo reconocer la voz. Revisa el servicio y la conexión."); }
            public void onResults(Bundle results) { listening = false; mic.setText("🎙  Hablar para traducir"); setRecognized(results, true); }
            public void onPartialResults(Bundle results) { setRecognized(results, false); }
            public void onEvent(int eventType, Bundle params) {}
        });
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH); intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM); intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, CODES[source]); intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true); intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        try { listening = true; mic.setText("■  Detener escucha"); recognizer.startListening(intent); } catch (RuntimeException e) { listening = false; mic.setText("🎙  Hablar para traducir"); status.setText("No se pudo iniciar el reconocimiento de voz."); }
    }
    private void setRecognized(Bundle bundle, boolean isFinal) {
        if (!listening && !isFinal) return; ArrayList<String> list = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION); if (list == null || list.isEmpty()) { if (isFinal) status.setText("No se detectó voz. Inténtalo de nuevo."); return; }
        changingText = true; input.setText(list.get(0)); input.setSelection(input.length()); changingText = false; schedule(isFinal);
    }
    private void stopListening() { if (recognizer != null) { recognizer.cancel(); recognizer.destroy(); recognizer = null; } listening = false; if (mic != null) mic.setText("🎙  Hablar para traducir"); }
    private void speak() {
        if (translated.isEmpty()) { toast("Primero realiza una traducción."); return; }
        if (!ttsReady || tts == null) { toast("El motor de voz aún no está disponible."); return; }
        int supported = tts.setLanguage(Locale.forLanguageTag(CODES[target])); if (supported == TextToSpeech.LANG_MISSING_DATA || supported == TextToSpeech.LANG_NOT_SUPPORTED) { toast("Instala una voz para este idioma en los ajustes de Android."); return; }
        tts.setSpeechRate(0.95f); if (tts.speak(translated, TextToSpeech.QUEUE_FLUSH, null, "translation") == TextToSpeech.ERROR) toast("No se pudo reproducir el audio.");
    }
    private void copyResult() { if (translated.isEmpty()) { toast("Primero realiza una traducción."); return; } ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Traducción", translated)); toast("Traducción copiada"); }
    private void shareResult() { if (translated.isEmpty()) { toast("Primero realiza una traducción."); return; } Intent i = new Intent(Intent.ACTION_SEND); i.setType("text/plain"); i.putExtra(Intent.EXTRA_TEXT, translated); startActivity(Intent.createChooser(i, "Compartir traducción")); }
    private void toast(String value) { Toast.makeText(this, value, Toast.LENGTH_SHORT).show(); }
    private void saveHistory(String original, String result, String from, String to) {
        try { JSONArray items = new JSONArray(getPreferences(MODE_PRIVATE).getString("history", "[]")); JSONArray next = new JSONArray(); JSONObject item = new JSONObject(); item.put("original", original); item.put("result", result); item.put("from", from); item.put("to", to); next.put(item); for (int i=0; i<items.length() && i<29; i++) next.put(items.getJSONObject(i)); getPreferences(MODE_PRIVATE).edit().putString("history", next.toString()).apply(); } catch (Exception ignored) { }
    }
    private void showHistory() {
        try { JSONArray items = new JSONArray(getPreferences(MODE_PRIVATE).getString("history", "[]")); if (items.length() == 0) { new AlertDialog.Builder(this).setTitle("Historial").setMessage("Tus traducciones guardadas aparecerán aquí. Pulsa Traducir o termina una frase por voz para guardarlas.").setPositiveButton("Entendido", null).show(); return; }
            String[] labels = new String[items.length()]; for (int i=0;i<items.length();i++) { JSONObject it = items.getJSONObject(i); labels[i] = it.optString("from") + " → " + it.optString("to") + "   " + it.optString("original"); }
            new AlertDialog.Builder(this).setTitle("Historial · guardado en este dispositivo").setItems(labels, (dialog, which) -> { JSONObject it = items.optJSONObject(which); if (it == null) return; for (int i=0;i<CODES.length;i++) { if (CODES[i].equals(it.optString("from"))) source=i; if (CODES[i].equals(it.optString("to"))) target=i; } updateLanguages(); stopListening(); generation++; if (pending != null) handler.removeCallbacks(pending); changingText=true; input.setText(it.optString("original")); changingText=false; translated=it.optString("result"); output.setText(translated); output.setTextColor(INK); status.setText("●  Traducción del historial"); }).setNeutralButton("Borrar todo", (dialog, which) -> new AlertDialog.Builder(this).setMessage("¿Borrar todo el historial de este dispositivo?").setPositiveButton("Borrar", (d,w) -> getPreferences(MODE_PRIVATE).edit().remove("history").apply()).setNegativeButton("Cancelar", null).show()).setNegativeButton("Cerrar", null).show();
        } catch (Exception e) { toast("No se pudo abrir el historial."); }
    }
    private void showInfo() { new AlertDialog.Builder(this).setTitle("Cómo funciona") .setMessage("La traducción se realiza por Internet mediante MyMemory. El texto se envía a ese servicio; no introduzcas información sensible. Tiene límites de uso y de 500 bytes por solicitud.\n\nEl reconocimiento de voz y la lectura dependen de los servicios y voces instalados en Android. La voz se traduce por frases; los resultados parciales dependen del dispositivo. La calidad y disponibilidad varían según el idioma.\n\nEl historial se guarda solo en este dispositivo y puedes borrarlo desde el botón superior.").setPositiveButton("Entendido", null).show(); }
    @Override protected void onDestroy() { destroyed = true; generation++; if (pending != null) handler.removeCallbacks(pending); stopListening(); if (tts != null) { tts.stop(); tts.shutdown(); } executor.shutdownNow(); super.onDestroy(); }
}
