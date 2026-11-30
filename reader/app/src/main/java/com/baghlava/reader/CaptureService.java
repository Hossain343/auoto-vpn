package com.baghlava.reader;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.TextView;
import android.widget.Toast;

import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;

import java.nio.ByteBuffer;

public class CaptureService extends Service {
    public static String lastText;
    public static Bitmap lastBitmap;
    public static boolean running;

    private MediaProjection projection;
    private ImageReader imageReader;
    private VirtualDisplay display;
    private WindowManager windowManager;
    private TextView floatButton;
    private WindowManager.LayoutParams floatParams;
    private boolean capturing;
    private int width, height;
    private TextRecognizer recognizer;

    @Override public void onCreate() {
        super.onCreate();
        running = true;
        startForegroundWithNotification();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && intent.hasExtra("projection_data")) {
            Intent data;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                data = intent.getParcelableExtra("projection_data", Intent.class);
            } else {
                data = intent.getParcelableExtra("projection_data");
            }
            if (data != null) setupProjection(data);
        }
        if (floatButton == null) showFloatButton();
        return START_STICKY;
    }

    @Override public void onDestroy() {
        running = false;
        if (recognizer != null) { try { recognizer.close(); } catch (Exception ignored) {} recognizer = null; }
        cleanup();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    private void startForegroundWithNotification() {
        NotificationManager manager = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel("reader", "خوانندهٔ صفحه", NotificationManager.IMPORTANCE_LOW);
            if (manager != null) manager.createNotificationChannel(channel);
            builder = new Notification.Builder(this, "reader");
        } else {
            builder = new Notification.Builder(this);
        }
        builder.setContentTitle("خوانندهٔ صفحه فعال است")
                .setContentText("برای خواندن متن انگلیسی، دکمهٔ شناور «Aa» را بزن.")
                .setSmallIcon(android.R.drawable.ic_menu_search);
        Notification notification = builder.build();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        } else {
            startForeground(1, notification);
        }
    }

    private void setupProjection(Intent data) {
        MediaProjectionManager manager = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        if (manager == null) return;
        cleanupCapture();
        projection = manager.getMediaProjection(Activity.RESULT_OK, data);
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        width = metrics.widthPixels;
        height = metrics.heightPixels;
        imageReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2);
        display = projection.createVirtualDisplay("reader", width, height, metrics.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, imageReader.getSurface(), null, null);
        final MediaProjection current = projection;
        projection.registerCallback(new MediaProjection.Callback() {
            @Override public void onStop() {
                if (projection != current) return;
                running = false;
                cleanup();
                stopSelf();
            }
        }, null);
    }

    private void showFloatButton() {
        if (windowManager != null || !Settings.canDrawOverlays(this)) return;
        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (windowManager == null) return;
        floatButton = new TextView(this);
        floatButton.setText("Aa");
        floatButton.setTextSize(18);
        floatButton.setTextColor(Color.WHITE);
        floatButton.setGravity(Gravity.CENTER);
        GradientDrawable background = new GradientDrawable();
        background.setColor(Color.parseColor("#346C57"));
        background.setCornerRadius(dp(30));
        floatButton.setBackground(background);
        floatButton.setElevation(dp(6));
        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                : WindowManager.LayoutParams.TYPE_PHONE;
        floatParams = new WindowManager.LayoutParams(dp(60), dp(60), type,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT);
        floatParams.gravity = Gravity.TOP | Gravity.LEFT;
        floatParams.x = dp(24);
        floatParams.y = dp(160);
        floatButton.setOnTouchListener(new View.OnTouchListener() {
            private float downX, downY, startX, startY;
            private boolean moved;
            @Override public boolean onTouch(View view, MotionEvent event) {
                switch (event.getAction()) {
                    case MotionEvent.ACTION_DOWN:
                        downX = event.getRawX();
                        downY = event.getRawY();
                        startX = floatParams.x;
                        startY = floatParams.y;
                        moved = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        int dx = (int) (event.getRawX() - downX);
                        int dy = (int) (event.getRawY() - downY);
                        if (Math.abs(dx) + Math.abs(dy) > 12) moved = true;
                        floatParams.x = (int) startX + dx;
                        floatParams.y = (int) startY + dy;
                        windowManager.updateViewLayout(floatButton, floatParams);
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!moved) capture();
                        return true;
                }
                return false;
            }
        });
        try {
            windowManager.addView(floatButton, floatParams);
        } catch (Exception e) {
            floatButton = null;
            windowManager = null;
        }
    }

    private void capture() {
        if (capturing || imageReader == null) return;
        capturing = true;
        runOnMain(() -> { if (floatButton != null) floatButton.setVisibility(View.GONE); });
        new Thread(() -> {
            Bitmap bitmap = null;
            try {
                Thread.sleep(300);
                Image image = null;
                for (int i = 0; i < 10 && image == null; i++) {
                    image = imageReader.acquireLatestImage();
                    if (image == null) Thread.sleep(100);
                }
                if (image == null) {
                    postToast("قاب صفحه آماده نبود؛ دوباره تلاش کن.");
                    finishCapture();
                    return;
                }
                try { bitmap = imageToBitmap(image); }
                finally { image.close(); }
                runOcr(bitmap);
            } catch (Exception e) {
                if (bitmap != null && !bitmap.isRecycled()) bitmap.recycle();
                postToast("خواندن صفحه ممکن نشد.");
                finishCapture();
            }
        }).start();
    }

    private void runOcr(Bitmap bitmap) {
        if (recognizer == null) recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        recognizer.process(InputImage.fromBitmap(bitmap, 0))
                .addOnSuccessListener(text -> {
                    String value = text.getText();
                    if (value == null || value.trim().isEmpty()) {
                        bitmap.recycle();
                        postToast("متن انگلیسی‌ای در این صفحه پیدا نشد.");
                    } else {
                        lastText = value;
                        if (lastBitmap != null && !lastBitmap.isRecycled()) lastBitmap.recycle();
                        lastBitmap = bitmap;
                        openResult();
                    }
                    finishCapture();
                })
                .addOnFailureListener(e -> {
                    bitmap.recycle();
                    postToast("خطا در خواندن متن؛ دوباره تلاش کن.");
                    finishCapture();
                });
    }

    private Bitmap imageToBitmap(Image image) {
        Image.Plane plane = image.getPlanes()[0];
        ByteBuffer buffer = plane.getBuffer();
        int pixelStride = plane.getPixelStride();
        int rowStride = plane.getRowStride();
        int rowPadding = rowStride - pixelStride * width;
        Bitmap bitmap = Bitmap.createBitmap(width + (pixelStride > 0 ? rowPadding / pixelStride : 0), height, Bitmap.Config.ARGB_8888);
        bitmap.copyPixelsFromBuffer(buffer);
        if (rowPadding != 0) {
            Bitmap cropped = Bitmap.createBitmap(bitmap, 0, 0, width, height);
            bitmap.recycle();
            return cropped;
        }
        return bitmap;
    }

    private void openResult() {
        Intent intent = new Intent(this, MainActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        intent.putExtra("ocr_text", lastText);
        startActivity(intent);
    }

    private void finishCapture() {
        capturing = false;
        runOnMain(() -> {
            if (floatButton != null) {
                floatButton.setVisibility(View.VISIBLE);
                floatButton.setText("Aa");
            }
        });
    }

    private void cleanup() {
        cleanupCapture();
        if (windowManager != null && floatButton != null) {
            try { windowManager.removeView(floatButton); } catch (Exception ignored) {}
            floatButton = null;
            windowManager = null;
        }
    }

    private void cleanupCapture() {
        if (display != null) { try { display.release(); } catch (Exception ignored) {} display = null; }
        if (imageReader != null) { try { imageReader.close(); } catch (Exception ignored) {} imageReader = null; }
        if (projection != null) {
            MediaProjection current = projection;
            projection = null;
            try { current.stop(); } catch (Exception ignored) {}
        }
    }

    private void runOnMain(Runnable runnable) {
        new Handler(Looper.getMainLooper()).post(runnable);
    }

    private void postToast(String message) {
        runOnMain(() -> Toast.makeText(this, message, Toast.LENGTH_LONG).show());
    }

    private int dp(float n) {
        return (int) (getResources().getDisplayMetrics().density * n + .5f);
    }
}
