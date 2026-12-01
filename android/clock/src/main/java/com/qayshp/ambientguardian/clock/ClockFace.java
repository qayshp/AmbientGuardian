package com.qayshp.ambientguardian.clock;

import android.icu.text.DateFormat;
import android.icu.text.DisplayContext;
import android.icu.text.SimpleDateFormat;
import android.icu.util.TimeZone;
import java.text.FieldPosition;
import java.util.Date;
import java.util.Locale;

/** Each line uses the user's locale, calendar and current device time zone. */
final class ClockFace {
    final DateFormat time;
    final DateFormat weekday;
    final DateFormat date;
    private final DateFormat periodWithMinutes;

    ClockFace(Locale locale, String zoneId) {
        time = DateFormat.getInstanceForSkeleton("hm", locale);
        weekday = new SimpleDateFormat("EEEE", locale);
        date = DateFormat.getInstanceForSkeleton("yMMMMd", locale);
        // ICU uses the fields present in the pattern to distinguish 12:00 from 12:01.
        periodWithMinutes = new SimpleDateFormat("BBBB HH:mm", locale);
        TimeZone zone = TimeZone.getTimeZone(zoneId);
        for (DateFormat format : new DateFormat[]{time, weekday, date, periodWithMinutes}) {
            format.setTimeZone(zone);
            format.setContext(DisplayContext.CAPITALIZATION_FOR_STANDALONE);
        }
    }

    String daypart(Date now) {
        FieldPosition period = new FieldPosition(DateFormat.FLEXIBLE_DAY_PERIOD_FIELD);
        StringBuffer formatted = periodWithMinutes.format(now, new StringBuffer(), period);
        return formatted.substring(period.getBeginIndex(), period.getEndIndex());
    }
}
