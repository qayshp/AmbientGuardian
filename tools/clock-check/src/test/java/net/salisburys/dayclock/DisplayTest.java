package net.salisburys.dayclock;

import android.os.Looper;
import android.os.SystemClock;
import android.preference.PreferenceManager;
import android.widget.TextView;
import java.time.Duration;
import java.time.Instant;
import java.util.TimeZone;
import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.android.controller.ActivityController;
import static org.junit.Assert.assertEquals;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, qualifiers = "en-rUS", instrumentedPackages = {"net.salisburys.dayclock"})
public class DisplayTest {
    private final TimeZone original = TimeZone.getDefault();

    @After public void restoreZone() {
        TimeZone.setDefault(original);
    }

    private ActivityController<MainActivity> start(String instant, String zone) {
        TimeZone.setDefault(TimeZone.getTimeZone(zone));
        SystemClock.setCurrentTimeMillis(Instant.parse(instant).toEpochMilli());
        PreferenceManager.getDefaultSharedPreferences(RuntimeEnvironment.getApplication())
                .edit().putString("dateTIMFormat", "CUSTOM")
                .putString("dateTIMFormatCust", "MMMM d, yyyy h:mm a").commit();
        return Robolectric.buildActivity(MainActivity.class).setup();
    }

    private void check(MainActivity clock, String day, String dateAndTime) {
        assertEquals(day, ((TextView)clock.findViewById(R.id.dateDOW)).getText().toString());
        assertEquals(dateAndTime, ((TextView)clock.findViewById(R.id.dateTIM)).getText().toString());
    }

    @Test public void nextScheduledTickCrossesMidnightAndYear() {
        MainActivity clock = start("2027-01-01T07:59:58Z", "America/Los_Angeles").get();
        check(clock, "Thursday", "December 31, 2026 11:59 PM");
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(4));
        check(clock, "Friday", "January 1, 2027 12:00 AM");
    }

    @Test public void nextScheduledTickUsesChangedTimeZone() {
        MainActivity clock = start("2027-01-01T02:15:00Z", "America/Los_Angeles").get();
        check(clock, "Thursday", "December 31, 2026 6:15 PM");
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Tokyo"));
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(4));
        check(clock, "Friday", "January 1, 2027 11:15 AM");
    }

    @Test public void resumesWithCurrentTimeAfterClockWasHidden() {
        ActivityController<MainActivity> activity = start("2027-04-05T09:01:00Z", "UTC");
        check(activity.get(), "Monday", "April 5, 2027 9:01 AM");
        activity.pause().stop();
        SystemClock.setCurrentTimeMillis(Instant.parse("2027-04-06T17:41:00Z").toEpochMilli());
        activity.restart().start().resume();
        check(activity.get(), "Tuesday", "April 6, 2027 5:41 PM");
    }
}
