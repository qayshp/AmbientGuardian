package com.qayshp.ambientguardian.clock;

import java.time.Instant;
import java.util.Date;
import java.util.Locale;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public class ClockFaceTest {
    @Test public void midnightRollsDayMonthYearAndDaypartInDeviceZone() {
        ClockFace face = new ClockFace(Locale.US, "America/Los_Angeles");
        Date before = Date.from(Instant.parse("2027-01-01T07:59:00Z"));
        Date after = Date.from(Instant.parse("2027-01-01T08:00:00Z"));
        assertEquals("11:59PM", compact(face.time.format(before)));
        assertEquals("12:00AM", compact(face.time.format(after)));
        assertEquals("Thursday", face.weekday.format(before));
        assertEquals("Friday", face.weekday.format(after));
        assertEquals("December 31, 2026", face.date.format(before));
        assertEquals("January 1, 2027", face.date.format(after));
        assertTrue(face.daypart(after).toLowerCase(Locale.US).contains("night"));
    }

    @Test public void noonAndLocalizedDateUseTheActiveLocale() {
        Date morning = Date.from(Instant.parse("2026-12-01T11:59:00Z"));
        Date noon = Date.from(Instant.parse("2026-12-01T12:00:00Z"));
        ClockFace us = new ClockFace(Locale.US, "UTC");
        assertEquals("11:59AM", compact(us.time.format(morning)));
        assertEquals("12:00PM", compact(us.time.format(noon)));
        assertTrue(us.daypart(morning).toLowerCase(Locale.US).contains("morning"));
        assertNotEquals(us.daypart(morning), us.daypart(noon));
        ClockFace french = new ClockFace(Locale.FRANCE, "Europe/Paris");
        assertEquals("mardi", french.weekday.format(noon).toLowerCase(Locale.FRANCE));
        assertTrue(french.date.format(noon).contains("décembre"));
        assertFalse(french.daypart(noon).isEmpty());
    }

    @Test public void noonAndMidnightDoNotLabelTheRestOfTheirHours() {
        ClockFace face = new ClockFace(Locale.US, "UTC");
        for (String minute : new String[]{"01", "50"}) {
            Date afternoon = Date.from(Instant.parse("2026-12-01T12:" + minute + ":00Z"));
            Date night = Date.from(Instant.parse("2026-12-01T00:" + minute + ":00Z"));
            assertTrue(face.daypart(afternoon), face.daypart(afternoon).toLowerCase(Locale.US).contains("afternoon"));
            String period = face.daypart(night).toLowerCase(Locale.US);
            assertTrue(period, period.contains("night") && !period.contains("midnight"));
        }
    }

    private static String compact(String time) { return time.replaceAll("[\\s\\p{Z}]", ""); }
}
