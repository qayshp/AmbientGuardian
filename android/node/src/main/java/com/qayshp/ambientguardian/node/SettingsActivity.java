package com.qayshp.ambientguardian.node;

import android.Manifest;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.util.ArrayList;

public final class SettingsActivity extends Activity {
    private final Handler ui = new Handler(Looper.getMainLooper());
    private TextView status;
    private CheckBox hybrid;
    private CheckBox direct;
    private EditText bindAddress, peerAddress;
    private final Runnable refresh = new Runnable() {
        public void run() {
            status.setText(CaptureService.status()); ui.postDelayed(this, 1000);
        }
    };
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        setTitle("GuardianNode");
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL); panel.setPadding(32,32,32,32);
        TextView notice = new TextView(this);
        notice.setText("Start opens the room-facing camera and offers its latest image to a paired GuardianHub. Images stay in memory. The clock can remain on screen. Stop ends camera access.");
        panel.addView(notice);
        hybrid = new CheckBox(this);
        hybrid.setText("Hybrid sampling: check periodically, speed up on scene changes");
        panel.addView(hybrid);
        direct = new CheckBox(this);
        direct.setText("Direct Wi-Fi HTTPS for a paired GuardianHub");
        panel.addView(direct);
        bindAddress = new EditText(this);
        bindAddress.setHint("This node’s private Wi-Fi IPv4 address");
        peerAddress = new EditText(this);
        peerAddress.setHint("Allowed GuardianHub Wi-Fi IPv4 address");
        panel.addView(bindAddress);
        panel.addView(peerAddress);
        bindAddress.setVisibility(View.GONE);
        peerAddress.setVisibility(View.GONE);
        direct.setOnCheckedChangeListener((box, checked) -> {
            bindAddress.setVisibility(checked ? View.VISIBLE : View.GONE);
            peerAddress.setVisibility(checked ? View.VISIBLE : View.GONE);
        });
        Button start = new Button(this); start.setText("Start camera"); start.setOnClickListener(v -> authorize()); panel.addView(start);
        Button stop = new Button(this); stop.setText("Stop camera"); stop.setOnClickListener(v -> stopService(new Intent(this,CaptureService.class))); panel.addView(stop);
        status = new TextView(this); status.setTextIsSelectable(true); panel.addView(status);
        android.widget.ScrollView scroller = new android.widget.ScrollView(this);
        scroller.addView(panel); setContentView(scroller);
    }
    private void authorize() {
        if (direct.isChecked()) {
            try {
                com.qayshp.ambientguardian.transport.DirectLink.localV4(bindAddress.getText().toString().trim());
                com.qayshp.ambientguardian.transport.DirectLink.localV4(peerAddress.getText().toString().trim());
            } catch (java.io.IOException e) {
                Toast.makeText(this,"Enter both private Wi-Fi IPv4 addresses.",Toast.LENGTH_LONG).show();
                return;
            }
        }
        ArrayList<String> needed = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
            needed.add(Manifest.permission.CAMERA);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            needed.add(Manifest.permission.POST_NOTIFICATIONS);
        if (!needed.isEmpty()) requestPermissions(needed.toArray(new String[0]), 1); else begin();
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code,names,grants);
        if (code != 1 || grants.length == 0) return;
        for (int grant : grants) if (grant != PackageManager.PERMISSION_GRANTED) {
            Toast.makeText(this,"Camera and visible status are required to start.",Toast.LENGTH_LONG).show(); return;
        }
        begin();
    }
    private void begin() {
        Intent service = new Intent(this,CaptureService.class);
        service.putExtra("hybrid", hybrid.isChecked());
        if (direct.isChecked()) {
            service.putExtra("wifi_bind", bindAddress.getText().toString().trim());
            service.putExtra("wifi_allow", peerAddress.getText().toString().trim());
        }
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(service); else startService(service);
    }
    @Override protected void onResume() { super.onResume(); ui.post(refresh); }
    @Override protected void onPause() { ui.removeCallbacks(refresh); super.onPause(); }
}
