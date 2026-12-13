package org.sitwell.companion;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.provider.Settings;
import java.util.UUID;
import org.sitwell.companion.BreakSuggestions.History;
import org.sitwell.companion.BreakSuggestions.Interest;
import org.sitwell.companion.BreakSuggestions.Mood;
import org.sitwell.companion.BreakSuggestions.Option;

/** One recoverable break and local feedback grouped by mood and activity. */
final class BreakJournal {
    private final SharedPreferences prefs;
    private final int boot;

    static final class Session {
        final String id;
        final Option option;
        final Mood mood;
        final long end;

        Session(String id, Option option, Mood mood, long end) {
            this.id = id;
            this.option = option;
            this.mood = mood;
            this.end = end;
        }

        long remainingMs() { return Math.max(0, end - SystemClock.elapsedRealtime()); }
    }

    BreakJournal(Context context) {
        prefs = context.getSharedPreferences("study_break", Context.MODE_PRIVATE);
        boot = Settings.Global.getInt(context.getContentResolver(), Settings.Global.BOOT_COUNT, -1);
    }

    Session session() {
        String id = prefs.getString("active.id", "");
        if (id.isEmpty()) return null;
        long end = prefs.getLong("active.end", 0);
        if (prefs.getInt("active.boot", -1) != boot || end - SystemClock.elapsedRealtime() > 180_000) {
            discard();
            return null;
        }
        return new Session(id, Option.valueOf(prefs.getString("active.option", Option.WALK.name())),
                Mood.valueOf(prefs.getString("active.mood", Mood.OK.name())), end);
    }

    void start(Option option, Mood mood, Interest interest, int minutes) {
        String id = UUID.randomUUID().toString();
        long end = SystemClock.elapsedRealtime() + option.minutes * 60_000L;
        prefs.edit().putString("active.id", id).putString("active.option", option.name())
                .putString("active.mood", mood.name()).putLong("active.end", end).putInt("active.boot", boot)
                .putString("interest", interest.name()).putInt("minutes", minutes).apply();
    }

    Interest interest() { return Interest.valueOf(prefs.getString("interest", Interest.QUIET.name())); }
    int minutes() { return prefs.getInt("minutes", 2); }

    History lookup(Mood mood, Option option) {
        String key = mood.name() + "." + option.name();
        return new History(prefs.getInt(key + ".tries", 0), prefs.getInt(key + ".total", 0));
    }

    void record(Session session, int value) {
        if (!session.id.equals(prefs.getString("active.id", "")) || session.remainingMs() > 0) return;
        String key = session.mood.name() + "." + session.option.name();
        History history = lookup(session.mood, session.option);
        prefs.edit().putInt(key + ".tries", history.attempts + 1)
                .putInt(key + ".total", history.total + value)
                .putString("last.activity", session.option.title)
                .putInt("last.value", value).putLong("last.time", System.currentTimeMillis())
                .remove("active.id").apply();
    }

    String lastActivity() { return prefs.getString("last.activity", ""); }
    int lastValue() { return prefs.getInt("last.value", 0); }
    long lastTime() { return prefs.getLong("last.time", 0); }
    boolean hasRecords() { return prefs.contains("interest"); }
    void discard() { prefs.edit().remove("active.id").apply(); }
    void clear() { prefs.edit().clear().apply(); }
}
