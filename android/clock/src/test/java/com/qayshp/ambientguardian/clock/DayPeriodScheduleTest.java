package com.qayshp.ambientguardian.clock;

import java.time.Instant;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;

public class DayPeriodScheduleTest {
    private static final String FALLBACK = "ICU fallback · après-midi";

    private static DayPeriodSchedule.Period period(
            int startHour, int startMinute, int endHour, int endMinute, String label) {
        return new DayPeriodSchedule.Period(
                startHour * 60 + startMinute, endHour * 60 + endMinute, label);
    }

    private static List<DayPeriodSchedule.Period> fixtureBase() {
        return Arrays.asList(
                period(0, 0, 6, 0, "Early hours"),
                period(6, 0, 12, 0, "Morning"),
                period(12, 0, 18, 0, "Afternoon"),
                period(18, 0, 22, 0, "Evening"),
                period(22, 0, 0, 0, "Night"));
    }

    private static List<DayPeriodSchedule.Period> wrappingNightBase() {
        return Arrays.asList(
                period(6, 0, 12, 0, "Morning"),
                period(12, 0, 18, 0, "Afternoon"),
                period(18, 0, 22, 0, "Evening"),
                period(22, 0, 6, 0, "Night"));
    }

    private static DayPeriodSchedule withOverrides(DayPeriodSchedule.Period... overrides) {
        return DayPeriodSchedule.of(fixtureBase(), Arrays.asList(overrides));
    }

    private static List<DayPeriodSchedule.Period> fixtureReplacing(
            int index, DayPeriodSchedule.Period replacement) {
        List<DayPeriodSchedule.Period> base = new ArrayList<>(fixtureBase());
        base.set(index, replacement);
        return base;
    }

    @Test public void fixtureCoversEveryMinuteAndUsesTeaTimeOverride() {
        DayPeriodSchedule schedule = withOverrides(period(15, 30, 16, 0, "Tea time"));
        assertTrue(schedule.isValid());
        assertEquals("Afternoon", schedule.labelAt(15 * 60 + 29, FALLBACK));
        assertEquals("Tea time", schedule.labelAt(15 * 60 + 30, FALLBACK));
        assertEquals("Afternoon", schedule.labelAt(16 * 60, FALLBACK));
        assertEquals("Early hours", schedule.labelAt(0, FALLBACK));
        assertEquals("Early hours", schedule.labelAt(6 * 60 - 1, FALLBACK));
        assertEquals("Morning", schedule.labelAt(6 * 60, FALLBACK));
        assertEquals("Morning", schedule.labelAt(12 * 60 - 1, FALLBACK));
        assertEquals("Afternoon", schedule.labelAt(12 * 60, FALLBACK));
        assertEquals("Evening", schedule.labelAt(18 * 60, FALLBACK));
        assertEquals("Evening", schedule.labelAt(22 * 60 - 1, FALLBACK));
        assertEquals("Night", schedule.labelAt(22 * 60, FALLBACK));
        assertEquals("Night", schedule.labelAt(23 * 60 + 59, FALLBACK));

        Map<String, Integer> counts = new HashMap<>();
        for (int minute = 0; minute < DayPeriodSchedule.MINUTES_PER_DAY; minute++) {
            String label = schedule.labelAt(minute, FALLBACK);
            assertNotNull("Missing label at minute " + minute, label);
            assertNotEquals("Unexpected fallback at minute " + minute, FALLBACK, label);
            Integer count = counts.get(label);
            counts.put(label, count == null ? 1 : count + 1);
        }
        assertEquals(Integer.valueOf(360), counts.get("Early hours"));
        assertEquals(Integer.valueOf(360), counts.get("Morning"));
        assertEquals(Integer.valueOf(330), counts.get("Afternoon"));
        assertEquals(Integer.valueOf(30), counts.get("Tea time"));
        assertEquals(Integer.valueOf(240), counts.get("Evening"));
        assertEquals(Integer.valueOf(120), counts.get("Night"));
        assertEquals(6, counts.size());
        int total = 0;
        for (int count : counts.values()) total += count;
        assertEquals(DayPeriodSchedule.MINUTES_PER_DAY, total);
    }

    @Test public void singleNightWrapsFromTenUntilSix() {
        DayPeriodSchedule schedule = DayPeriodSchedule.of(wrappingNightBase());
        assertTrue(schedule.isValid());
        assertEquals("Evening", schedule.labelAt(21 * 60 + 59, FALLBACK));
        assertEquals("Night", schedule.labelAt(22 * 60, FALLBACK));
        assertEquals("Night", schedule.labelAt(23 * 60 + 59, FALLBACK));
        assertEquals("Night", schedule.labelAt(0, FALLBACK));
        assertEquals("Night", schedule.labelAt(5 * 60 + 59, FALLBACK));
        assertEquals("Morning", schedule.labelAt(6 * 60, FALLBACK));
        int nightMinutes = 0;
        for (int minute = 0; minute < DayPeriodSchedule.MINUTES_PER_DAY; minute++)
            if ("Night".equals(schedule.labelAt(minute, FALLBACK))) nightMinutes++;
        assertEquals(480, nightMinutes);
    }

    @Test public void wrappingOverrideReplacesBaseLabelsAcrossMidnight() {
        DayPeriodSchedule schedule = DayPeriodSchedule.of(wrappingNightBase(),
                Collections.singletonList(period(23, 30, 0, 30, "Late night")));
        assertTrue(schedule.isValid());
        assertEquals("Night", schedule.labelAt(23 * 60 + 29, FALLBACK));
        assertEquals("Late night", schedule.labelAt(23 * 60 + 30, FALLBACK));
        assertEquals("Late night", schedule.labelAt(0, FALLBACK));
        assertEquals("Late night", schedule.labelAt(29, FALLBACK));
        assertEquals("Night", schedule.labelAt(30, FALLBACK));
    }

    @Test public void overrideWinsAcrossABaseBoundary() {
        DayPeriodSchedule schedule = withOverrides(period(5, 30, 6, 30, "Wake-up"));
        assertTrue(schedule.isValid());
        assertEquals("Early hours", schedule.labelAt(5 * 60 + 29, FALLBACK));
        assertEquals("Wake-up", schedule.labelAt(5 * 60 + 30, FALLBACK));
        assertEquals("Wake-up", schedule.labelAt(6 * 60, FALLBACK));
        assertEquals("Wake-up", schedule.labelAt(6 * 60 + 29, FALLBACK));
        assertEquals("Morning", schedule.labelAt(6 * 60 + 30, FALLBACK));
    }

    @Test public void scheduleDoesNotChangeWhenInputListsAreMutated() {
        List<DayPeriodSchedule.Period> base = new ArrayList<>(fixtureBase());
        List<DayPeriodSchedule.Period> overrides = new ArrayList<>(
                Collections.singletonList(period(15, 30, 16, 0, "Tea time")));
        DayPeriodSchedule schedule = DayPeriodSchedule.of(base, overrides);
        base.clear();
        overrides.clear();
        overrides.add(period(0, 0, 23, 0, "Changed"));
        assertTrue(schedule.isValid());
        assertEquals("Morning", schedule.labelAt(6 * 60, FALLBACK));
        assertEquals("Tea time", schedule.labelAt(15 * 60 + 30, FALLBACK));
        assertEquals("Night", schedule.labelAt(22 * 60, FALLBACK));
    }

    @Test public void nullOverridesMeanNoOverrides() {
        DayPeriodSchedule schedule = DayPeriodSchedule.of(fixtureBase(), null);
        assertTrue(schedule.isValid());
        assertEquals("Afternoon", schedule.labelAt(15 * 60 + 30, FALLBACK));
    }

    private static void assertInvalid(DayPeriodSchedule schedule) {
        assertNotNull(schedule);
        assertFalse(schedule.isValid());
        for (int minute = 0; minute < DayPeriodSchedule.MINUTES_PER_DAY; minute++)
            assertEquals("Minute " + minute, FALLBACK, schedule.labelAt(minute, FALLBACK));
    }

    @Test public void absentOrEmptyConfigurationReturnsFallback() {
        assertInvalid(DayPeriodSchedule.invalid());
        assertInvalid(DayPeriodSchedule.of(null));
        assertInvalid(DayPeriodSchedule.of(Collections.<DayPeriodSchedule.Period>emptyList()));
        assertInvalid(DayPeriodSchedule.of(null,
                Collections.singletonList(period(0, 0, 6, 0, "Night"))));
    }

    @Test public void gapInBaseDayIsInvalid() {
        assertInvalid(DayPeriodSchedule.of(fixtureReplacing(1, period(6, 1, 12, 0, "Morning"))));
    }

    @Test public void overlappingBasePeriodsAreInvalid() {
        assertInvalid(DayPeriodSchedule.of(fixtureReplacing(1, period(6, 0, 12, 1, "Morning"))));
        assertInvalid(DayPeriodSchedule.of(fixtureReplacing(4, period(22, 0, 6, 0, "Night"))));
    }

    @Test public void blankLabelsAreInvalid() {
        for (String blank : new String[]{"", "   ", "\t\n", "\u00A0", null})
            assertInvalid(DayPeriodSchedule.of(fixtureReplacing(1, period(6, 0, 12, 0, blank))));
        assertInvalid(withOverrides(period(15, 30, 16, 0, "  ")));
    }

    @Test public void zeroLengthRangesAreInvalid() {
        List<DayPeriodSchedule.Period> base = new ArrayList<>(fixtureBase());
        base.add(new DayPeriodSchedule.Period(15 * 60, 15 * 60, "Tea time"));
        assertInvalid(DayPeriodSchedule.of(base));

        assertInvalid(withOverrides(new DayPeriodSchedule.Period(15 * 60, 15 * 60, "Tea time")));
        assertInvalid(DayPeriodSchedule.of(Collections.singletonList(
                new DayPeriodSchedule.Period(0, 0, "All day"))));
    }

    @Test public void overlappingOverridesAreInvalid() {
        assertInvalid(withOverrides(
                period(15, 30, 16, 0, "Tea time"),
                period(15, 45, 16, 15, "Tea time")));
        assertInvalid(withOverrides(
                period(23, 30, 0, 30, "Late night"),
                period(0, 15, 1, 0, "Still night")));
    }

    @Test public void outOfRangeMinutesAndNullPeriodsAreInvalid() {
        assertInvalid(withOverrides(new DayPeriodSchedule.Period(-1, 60, "Before")));
        assertInvalid(withOverrides(new DayPeriodSchedule.Period(1439, 1440, "Last")));
        assertInvalid(DayPeriodSchedule.of(Collections.singletonList(
                new DayPeriodSchedule.Period(1440, 0, "All day"))));

        List<DayPeriodSchedule.Period> withNull = new ArrayList<>(fixtureBase());
        withNull.add(null);
        assertInvalid(DayPeriodSchedule.of(withNull));
    }

    @Test public void lookupOutsideTheDayIsRejected() {
        DayPeriodSchedule schedule = DayPeriodSchedule.of(fixtureBase());
        assertThrows(IllegalArgumentException.class, () -> schedule.labelAt(-1, FALLBACK));
        assertThrows(IllegalArgumentException.class, () -> schedule.labelAt(1440, FALLBACK));
        assertThrows(IllegalArgumentException.class, () -> DayPeriodSchedule.invalid().labelAt(1440, FALLBACK));
    }

    private static int localMinute(Instant instant, ZoneId zone) {
        LocalTime time = instant.atZone(zone).toLocalTime();
        return time.getHour() * 60 + time.getMinute();
    }

    @Test public void repeatedLocalHourGetsOneLabel() {
        ZoneId zone = ZoneId.of("America/New_York");
        Instant first = Instant.parse("2027-11-07T05:30:00Z");
        Instant second = Instant.parse("2027-11-07T06:30:00Z");
        ZonedDateTime firstLocal = first.atZone(zone);
        ZonedDateTime secondLocal = second.atZone(zone);
        assertEquals(LocalTime.of(1, 30), firstLocal.toLocalTime());
        assertEquals(LocalTime.of(1, 30), secondLocal.toLocalTime());
        assertNotEquals(firstLocal.getOffset(), secondLocal.getOffset());
        int firstMinute = localMinute(first, zone);
        int secondMinute = localMinute(second, zone);
        assertEquals(90, firstMinute);
        assertEquals(90, secondMinute);

        DayPeriodSchedule schedule = DayPeriodSchedule.of(wrappingNightBase());
        assertEquals("Night", schedule.labelAt(firstMinute, FALLBACK));
        assertEquals("Night", schedule.labelAt(secondMinute, FALLBACK));
    }

    @Test public void skippedLocalHourStillGivesOneSensibleLabel() {
        ZoneId zone = ZoneId.of("America/New_York");
        Instant beforeJump = Instant.parse("2027-03-14T06:59:00Z");
        Instant afterJump = Instant.parse("2027-03-14T07:00:00Z");
        ZonedDateTime beforeLocal = beforeJump.atZone(zone);
        ZonedDateTime afterLocal = afterJump.atZone(zone);
        assertEquals(LocalTime.of(1, 59), beforeLocal.toLocalTime());
        assertEquals(LocalTime.of(3, 0), afterLocal.toLocalTime());
        assertNotEquals(beforeLocal.getOffset(), afterLocal.getOffset());
        int beforeMinute = localMinute(beforeJump, zone);
        int afterMinute = localMinute(afterJump, zone);
        assertEquals(119, beforeMinute);
        assertEquals(180, afterMinute);

        DayPeriodSchedule schedule = DayPeriodSchedule.of(Arrays.asList(
                period(0, 0, 2, 0, "Early hours"),
                period(2, 0, 12, 0, "Morning"),
                period(12, 0, 18, 0, "Afternoon"),
                period(18, 0, 22, 0, "Evening"),
                period(22, 0, 0, 0, "Night")));
        assertTrue(schedule.isValid());
        assertEquals("Early hours", schedule.labelAt(beforeMinute, FALLBACK));
        assertEquals("Morning", schedule.labelAt(afterMinute, FALLBACK));
        assertEquals("Morning", schedule.labelAt(2 * 60 + 30, FALLBACK));
    }
}
