package com.baghlava.reader;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int REQUEST_CAPTURE = 31;
    private static final int REQUEST_OVERLAY = 32;

    private SharedPreferences prefs;
    private boolean dark;
    private boolean pendingStart;
    private Intent projectionData;
    private int bg, surface, ink, muted, accent, border, soft;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("reader", MODE_PRIVATE);
        dark = prefs.getBoolean("dark", false);
        handleResultIntent(getIntent());
        render();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleResultIntent(intent);
        render();
    }

    private void handleResultIntent(Intent intent) {
        if (intent != null && intent.hasExtra("ocr_text")) {
            CaptureService.lastText = intent.getStringExtra("ocr_text");
        }
    }

    @Override protected void onResume() {
        super.onResume();
        render();
    }

    private void requestCapture(boolean thenStart) {
        pendingStart = thenStart;
        MediaProjectionManager manager = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        if (manager == null) { toast("ضبط صفحه در این دستگاه پشتیبانی نمی‌شود."); return; }
        try {
            startActivityForResult(manager.createScreenCaptureIntent(), REQUEST_CAPTURE);
        } catch (ActivityNotFoundException e) {
            toast("پنجرهٔ اجازهٔ ضبط صفحه پیدا نشد.");
        }
    }

    private void requestOverlay() {
        if (Settings.canDrawOverlays(this)) { toast("اجازهٔ دکمهٔ شناور قبلاً داده شده است."); return; }
        Intent intent = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName()));
        try { startActivityForResult(intent, REQUEST_OVERLAY); }
        catch (ActivityNotFoundException e) { toast("تنظیمات دکمهٔ شناور پیدا نشد."); }
    }

    private void startReader() {
        if (!Settings.canDrawOverlays(this)) { toast("اول اجازهٔ دکمهٔ شناور را بده."); return; }
        if (projectionData == null) { requestCapture(true); return; }
        Intent intent = new Intent(this, CaptureService.class);
        intent.putExtra("projection_data", projectionData);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(intent);
        else startService(intent);
        toast("دکمهٔ شناور فعال شد؛ به برنامهٔ موردنظر برو و آن را لمس کن.");
    }

    private void stopReader() {
        stopService(new Intent(this, CaptureService.class));
        projectionData = null;
        toast("دکمهٔ شناور متوقف شد.");
        render();
    }

    private void copyResult() {
        if (CaptureService.lastText == null) return;
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (clipboard != null) clipboard.setPrimaryClip(ClipData.newPlainText("متن خوانده‌شده", CaptureService.lastText));
        toast("متن کپی شد.");
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQUEST_CAPTURE) {
            if (resultCode == RESULT_OK && data != null) {
                projectionData = data;
                if (pendingStart) startReader();
                else toast("اجازهٔ ضبط صفحه ثبت شد؛ حالا «شروع» را بزن.");
            } else {
                toast("اجازهٔ ضبط صفحه داده نشد.");
            }
            pendingStart = false;
        } else if (requestCode == REQUEST_OVERLAY) {
            render();
        }
    }

    private int dp(float n) { return (int) (getResources().getDisplayMetrics().density * n + .5f); }

    private void colors() {
        bg = Color.parseColor(dark ? "#101C1C" : "#F8F8F2");
        surface = Color.parseColor(dark ? "#1B2B2A" : "#FFFFFF");
        ink = Color.parseColor(dark ? "#EDF3E9" : "#1B3430");
        muted = Color.parseColor(dark ? "#A6BBB2" : "#788C83");
        accent = Color.parseColor(dark ? "#A7D5B7" : "#346C57");
        soft = Color.parseColor(dark ? "#263D36" : "#E8F1E8");
        border = Color.parseColor(dark ? "#334940" : "#E4EBE3");
        getWindow().setStatusBarColor(bg);
        getWindow().setNavigationBarColor(bg);
        getWindow().getDecorView().setSystemUiVisibility(dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
    }

    private GradientDrawable shape(int color, int stroke, int radius) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radius));
        if (stroke != Color.TRANSPARENT) d.setStroke(dp(1), stroke);
        return d;
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        return l;
    }

    private LinearLayout row() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        t.setFontFeatureSettings("kern");
        if (bold) t.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return t;
    }

    private TextView action(String value, boolean filled, Runnable callback) {
        TextView t = text(value, 14, filled ? (dark ? bg : Color.WHITE) : accent, true);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(15), dp(10), dp(15), dp(10));
        t.setBackground(shape(filled ? accent : soft, Color.TRANSPARENT, 15));
        t.setOnClickListener(v -> callback.run());
        return t;
    }

    private TextView bigButton(String value, boolean filled, Runnable callback) {
        TextView t = text(value, 16, filled ? (dark ? bg : Color.WHITE) : accent, true);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(15), dp(16), dp(15), dp(16));
        t.setBackground(shape(filled ? accent : soft, Color.TRANSPARENT, 16));
        t.setOnClickListener(v -> callback.run());
        return t;
    }

    private void space(LinearLayout parent, int h) {
        View v = new View(this);
        parent.addView(v, new LinearLayout.LayoutParams(1, dp(h)));
    }

    private LinearLayout.LayoutParams widthWeight() {
        return new LinearLayout.LayoutParams(0, -2, 1);
    }

    private void gap(LinearLayout l) {
        l.addView(new View(this), new LinearLayout.LayoutParams(dp(7), 1));
    }

    private void toast(String value) {
        Toast.makeText(this, value, Toast.LENGTH_LONG).show();
    }

    private void render() {
        colors();
        LinearLayout root = column();
        root.setBackgroundColor(bg);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(0, insets.getSystemWindowInsetTop(), 0, insets.getSystemWindowInsetBottom());
            return insets;
        });
        setContentView(root);

        LinearLayout shell = column();
        shell.setPadding(dp(24), dp(18), dp(24), dp(24));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(shell);
        root.addView(scroll);

        LinearLayout top = row();
        LinearLayout brand = column();
        brand.addView(text("خوانندهٔ صفحه", 24, ink, true));
        brand.addView(text("خواندن متن انگلیسی از هر برنامه، روی خود دستگاه", 12, muted, false));
        top.addView(brand, widthWeight());
        top.addView(action(dark ? "☀  روز" : "☾  شب", false, () -> {
            dark = !dark;
            prefs.edit().putBoolean("dark", dark).apply();
            render();
        }));
        shell.addView(top);
        space(shell, 20);

        boolean overlayOk = Settings.canDrawOverlays(this);
        LinearLayout status = column();
        status.setPadding(dp(17), dp(15), dp(17), dp(15));
        status.setBackground(shape(surface, border, 18));
        status.addView(text("ضبط صفحه: " + (CaptureService.running ? "فعال است" : "غیرفعال"), 14, CaptureService.running ? accent : muted, true));
        space(status, 6);
        status.addView(text("دکمهٔ شناور: " + (overlayOk ? "اجازه داده شده" : "اجازه لازم است"), 14, overlayOk ? accent : muted, true));
        shell.addView(status);
        space(shell, 14);

        shell.addView(bigButton("۱) اجازهٔ ضبط صفحه", true, () -> requestCapture(false)));
        space(shell, 10);
        shell.addView(bigButton("۲) اجازهٔ دکمهٔ شناور", true, this::requestOverlay));
        space(shell, 10);
        shell.addView(bigButton("۳) شروع دکمهٔ شناور", true, this::startReader));
        space(shell, 10);
        shell.addView(bigButton("توقف دکمهٔ شناور", false, this::stopReader));
        space(shell, 18);

        LinearLayout how = column();
        how.setPadding(dp(17), dp(15), dp(17), dp(15));
        how.setBackground(shape(soft, Color.TRANSPARENT, 18));
        how.addView(text("روش کار", 15, ink, true));
        space(how, 8);
        how.addView(text("۱. «شروع» را بزن و اجازهٔ ضبط صفحه را بده.\n۲. به برنامه‌ای برو که متن انگلیسی دارد (مثلاً مرورگر).\n۳. دکمهٔ شناور «Aa» را لمس کن؛ متن خوانده و اینجا نمایش داده می‌شود.\n\nروی اندروید پنجرهٔ خاصی قابل انتخاب نیست و کل صفحه گرفته می‌شود؛ پس قبل از لمس دکمه، برنامهٔ موردنظر را جلو بیاور.", 13, ink, false));
        shell.addView(how);

        if (CaptureService.lastText != null && !CaptureService.lastText.isEmpty()) {
            space(shell, 16);
            LinearLayout result = column();
            result.setPadding(dp(17), dp(15), dp(17), dp(15));
            result.setBackground(shape(surface, border, 18));
            result.addView(text("متن خوانده‌شده", 15, ink, true));
            space(result, 10);
            if (CaptureService.lastBitmap != null && !CaptureService.lastBitmap.isRecycled()) {
                ImageView shot = new ImageView(this);
                shot.setImageBitmap(CaptureService.lastBitmap);
                shot.setScaleType(ImageView.ScaleType.FIT_CENTER);
                shot.setBackground(shape(soft, Color.TRANSPARENT, 12));
                shot.setPadding(dp(4), dp(4), dp(4), dp(4));
                result.addView(shot, new LinearLayout.LayoutParams(-1, dp(180)));
                space(result, 10);
            }
            TextView out = text(CaptureService.lastText, 15, ink, false);
            out.setTextDirection(View.TEXT_DIRECTION_LTR);
            out.setGravity(Gravity.LEFT | Gravity.TOP);
            out.setTextIsSelectable(true);
            out.setLineSpacing(0, 1.4f);
            result.addView(out);
            space(result, 12);
            LinearLayout buttons = row();
            buttons.addView(action("کپی متن", true, this::copyResult), widthWeight());
            gap(buttons);
            buttons.addView(action("پاک‌کردن", false, () -> {
                CaptureService.lastText = null;
                if (CaptureService.lastBitmap != null) {
                    CaptureService.lastBitmap.recycle();
                    CaptureService.lastBitmap = null;
                }
                render();
            }), widthWeight());
            result.addView(buttons);
            shell.addView(result);
        }
    }
}
