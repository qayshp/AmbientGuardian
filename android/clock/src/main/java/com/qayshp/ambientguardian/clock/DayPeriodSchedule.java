package com.qayshp.ambientguardian.clock;

import java.util.Collections;
import java.util.List;

/**
 * Pure local-minute evaluator for household day-period labels.
 *
 * <p>Minutes run from 0 (00:00) through 1439 (23:59). Each period is a
 * half-open range [start, end). A range with start after end wraps across
 * midnight: 22:00–06:00 is 1320–360 and 22:00–00:00 is 1320–0. Equal start
 * and end is a zero-length range and is rejected.
 *
 * <p>A valid schedule has a base day that covers every minute without overlap.
 * Optional overrides must not overlap each other and replace the base label.
 * Any absent, incomplete or conflicting configuration is invalid and returns
 * the caller's fallback unchanged for every minute. The class does not read
 * the clock, locale or ICU; the caller supplies the localized fallback.
 */
public final class DayPeriodSchedule {
    public static final int MINUTES_PER_DAY = 1440;

    /** One half-open local-minute range [startMinute, endMinute) with a label. */
    public static final class Period {
        public final int startMinute;
        public final int endMinute;
        public final String label;

        public Period(int startMinute, int endMinute, String label) {
            this.startMinute = startMinute;
            this.endMinute = endMinute;
            this.label = label;
        }
    }

    private static final DayPeriodSchedule INVALID = new DayPeriodSchedule(null);
    private final String[] labels;

    private DayPeriodSchedule(String[] labels) {
        this.labels = labels;
    }

    /** Returns a schedule that always returns the caller's fallback. */
    public static DayPeriodSchedule invalid() {
        return INVALID;
    }

    /** Builds a schedule from a base day alone. */
    public static DayPeriodSchedule of(List<Period> base) {
        return of(base, Collections.<Period>emptyList());
    }

    /**
     * Builds a schedule from a complete base day and optional overrides.
     * Bad configuration never throws: check {@link #isValid()} and let
     * {@link #labelAt} return the fallback for the whole day.
     */
    public static DayPeriodSchedule of(List<Period> base, List<Period> overrides) {
        if (base == null || base.isEmpty()) return INVALID;
        String[] labels = new String[MINUTES_PER_DAY];
        if (!paint(base, labels)) return INVALID;
        for (String label : labels) if (label == null) return INVALID;
        if (overrides != null) {
            String[] overrideLabels = new String[MINUTES_PER_DAY];
            if (!paint(overrides, overrideLabels)) return INVALID;
            for (int minute = 0; minute < MINUTES_PER_DAY; minute++)
                if (overrideLabels[minute] != null) labels[minute] = overrideLabels[minute];
        }
        return new DayPeriodSchedule(labels);
    }

    private static boolean paint(List<Period> periods, String[] labels) {
        for (Period period : periods) {
            if (!valid(period)) return false;
            int minute = period.startMinute;
            while (minute != period.endMinute) {
                if (labels[minute] != null) return false;
                labels[minute] = period.label;
                minute = (minute + 1) % MINUTES_PER_DAY;
            }
        }
        return true;
    }

    private static boolean valid(Period period) {
        return period != null
                && period.startMinute >= 0 && period.startMinute < MINUTES_PER_DAY
                && period.endMinute >= 0 && period.endMinute < MINUTES_PER_DAY
                && period.startMinute != period.endMinute
                && !blank(period.label);
    }

    private static boolean blank(String text) {
        if (text == null) return true;
        for (int i = 0; i < text.length(); ) {
            int codePoint = text.codePointAt(i);
            if (!Character.isWhitespace(codePoint) && !Character.isSpaceChar(codePoint)) return false;
            i += Character.charCount(codePoint);
        }
        return true;
    }

    /** True when the base day is complete and every override is valid. */
    public boolean isValid() {
        return labels != null;
    }

    /**
     * Returns the label for a local minute from 0 to 1439. An invalid schedule
     * returns {@code fallback} unchanged.
     *
     * @throws IllegalArgumentException if {@code minuteOfDay} is outside 0–1439
     */
    public String labelAt(int minuteOfDay, String fallback) {
        if (minuteOfDay < 0 || minuteOfDay >= MINUTES_PER_DAY)
            throw new IllegalArgumentException("minuteOfDay must be 0-1439: " + minuteOfDay);
        return labels == null ? fallback : labels[minuteOfDay];
    }
}
