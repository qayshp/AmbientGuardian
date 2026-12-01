package com.qayshp.ambientguardian.clock;

import android.icu.text.DateFormat;
import android.icu.text.DisplayContext;
import android.icu.text.SimpleDateFormat;
import android.icu.util.TimeZone;
import java.util.Locale;

/** Each line uses the user's locale, calendar and current device time zone. */
final class ClockFace {
    final DateFormat time;
    final DateFormat weekday;
    final DateFormat date;
    final DateFormat daypart;

    ClockFace(Locale locale, String zoneId) {
        time = DateFormat.getInstanceForSkeleton("hm", locale);
        weekday = new SimpleDateFormat("EEEE", locale);
        date = DateFormat.getInstanceForSkeleton("yMMMMd", locale);
        daypart = new SimpleDateFormat("BBBB", locale);
        TimeZone zone = TimeZone.getTimeZone(zoneId);
        for (DateFormat format : new DateFormat[]{time, weekday, date, daypart}) {
            format.setTimeZone(zone);
            format.setContext(DisplayContext.CAPITALIZATION_FOR_STANDALONE);
        }
    }
}
