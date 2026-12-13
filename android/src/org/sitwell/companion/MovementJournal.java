package org.sitwell.companion;

import android.content.Context;
import android.content.SharedPreferences;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;

/** Local day totals. Confirmations are recorded only after the desktop accepts them. */
final class MovementJournal {
    private final SharedPreferences prefs;

    MovementJournal(Context context) {
        prefs = context.getSharedPreferences("movement", Context.MODE_PRIVATE);
    }

    boolean trackingEnabled() { return prefs.getBoolean("tracking", false); }
    boolean autoEnabled() { return prefs.getBoolean("auto", true); }
    void setTracking(boolean enabled) { prefs.edit().putBoolean("tracking", enabled).apply(); }
    void setAuto(boolean enabled) { prefs.edit().putBoolean("auto", enabled).apply(); }

    static String day(long millis) {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date(millis));
    }

    static String dayAgo(int offset) {
        Calendar date = Calendar.getInstance();
        date.add(Calendar.DAY_OF_YEAR, -offset);
        return day(date.getTimeInMillis());
    }

    int automatic(String day) { return prefs.getInt("auto." + day, 0); }
    int manual(String day) { return prefs.getInt("manual." + day, 0); }

    void record(String id, boolean automatic) {
        if (id.isEmpty()) return;
        JSONArray recent;
        try { recent = new JSONArray(prefs.getString("confirmed", "[]")); }
        catch (JSONException ignored) { recent = new JSONArray(); }
        for (int i = 0; i < recent.length(); i++) {
            if (id.equals(recent.optString(i))) return;
        }
        JSONArray updated = new JSONArray();
        for (int i = Math.max(0, recent.length()-63); i < recent.length(); i++) {
            updated.put(recent.optString(i));
        }
        updated.put(id);
        String date = dayAgo(0);
        String key = (automatic ? "auto." : "manual.") + date;
        prefs.edit().putString("confirmed", updated.toString())
                .putInt(key, prefs.getInt(key, 0) + 1).apply();
    }
}
