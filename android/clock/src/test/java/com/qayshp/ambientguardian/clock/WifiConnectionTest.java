package com.qayshp.ambientguardian.clock;

import java.util.Collections;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class WifiConnectionTest {
    private static final long GRACE = 5000;
    private final WifiConnection wifi = new WifiConnection(GRACE);

    @Test public void coldStartConnectedIsQuiet() {
        wifi.begin(true, List.of("wifi-a"), 1000);
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(1000));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(60000));
        assertEquals(-1, wifi.deadline(1000));
    }

    @Test public void coldStartWithoutAssociationWarnsOnlyAfterGrace() {
        wifi.begin(true, Collections.emptyList(), 1000);
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(1000));
        assertEquals(6000, wifi.deadline(1000));
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(5999));
        assertEquals(WifiConnection.Status.DISCONNECTED, wifi.status(6000));
        assertEquals(-1, wifi.deadline(6000));
    }

    @Test public void radioOffOrFailedJoinAfterLossWarnsAfterGrace() {
        wifi.begin(true, List.of("wifi-a"), 0);
        assertTrue(wifi.onLost("wifi-a", 1000));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(1000));
        assertEquals(6000, wifi.deadline(1000));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(5999));
        assertEquals(WifiConnection.Status.DISCONNECTED, wifi.status(6000));
    }

    @Test public void reconnectWithinGraceCancelsWarning() {
        wifi.begin(true, List.of("wifi-a"), 0);
        assertTrue(wifi.onLost("wifi-a", 1000));
        assertTrue(wifi.onAvailable("wifi-b", 4000));
        assertEquals(-1, wifi.deadline(4000));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(4000));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(10000));
    }

    @Test public void reconnectAfterWarningClearsPromptly() {
        wifi.begin(true, Collections.emptyList(), 0);
        assertEquals(WifiConnection.Status.DISCONNECTED, wifi.status(GRACE));
        assertTrue(wifi.onAvailable("wifi-b", GRACE + 1));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(GRACE + 1));
        assertEquals(-1, wifi.deadline(GRACE + 1));
    }

    @Test public void replacementWifiBeforeOldLossCallbackKeepsConnection() {
        wifi.begin(true, List.of("wifi-a"), 0);
        assertTrue(wifi.onAvailable("wifi-b", 100));
        assertFalse(wifi.onLost("wifi-a", 200));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(200));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(10000));
        assertEquals(-1, wifi.deadline(10000));
    }

    @Test public void rapidDisconnectReconnectCyclesNeverWarn() {
        wifi.begin(true, List.of("wifi-a"), 0);
        for (int i = 0; i < 20; i++) {
            long lost = 100 + i * 1000;
            assertTrue(wifi.onLost("wifi-a", lost));
            assertEquals(WifiConnection.Status.CONNECTED, wifi.status(lost + 4000));
            assertTrue(wifi.onAvailable("wifi-a", lost + 4500));
            assertEquals(WifiConnection.Status.CONNECTED, wifi.status(lost + 4500));
            assertEquals(-1, wifi.deadline(lost + 4500));
        }
    }

    @Test public void duplicateAndUnknownCallbacksAreIgnored() {
        wifi.begin(true, List.of("wifi-a"), 0);
        assertFalse(wifi.onAvailable("wifi-a", 10));
        assertFalse(wifi.onLost("unknown", 20));
        assertTrue(wifi.onLost("wifi-a", 30));
        assertFalse(wifi.onLost("wifi-a", 4000));
        assertEquals(5030, wifi.deadline(4000));
        assertEquals(WifiConnection.Status.DISCONNECTED, wifi.status(5030));
    }

    @Test public void vpnDefaultAndOfflineLanPresenceStayConnected() {
        // The model counts only Wi-Fi transport presence, never default status or Internet validation.
        wifi.begin(true, List.of("offline-lan", "vpn"), 0);
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(0));
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(60000));
        assertEquals(-1, wifi.deadline(60000));
    }

    @Test public void unavailableEvidenceStaysUnknownAndNeverWarns() {
        wifi.begin(false, Collections.emptyList(), 0);
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(0));
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(60000));
        assertEquals(-1, wifi.deadline(60000));
        assertFalse(wifi.onAvailable("wifi-a", 70000));
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(70000));
    }

    @Test public void stopIgnoresStaleCallbacksUntilFreshBegin() {
        wifi.begin(true, List.of("wifi-a"), 0);
        wifi.stop();
        assertFalse(wifi.onLost("wifi-a", 100));
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(100));
        wifi.begin(true, Collections.emptyList(), 200);
        assertFalse(wifi.onLost("wifi-a", 300));
        assertEquals(WifiConnection.Status.UNKNOWN, wifi.status(300));
        assertEquals(5200, wifi.deadline(300));
        assertEquals(WifiConnection.Status.DISCONNECTED, wifi.status(5200));
    }

    @Test public void resumeWithWifiPresentClearsOldLossGrace() {
        wifi.begin(true, List.of("wifi-a"), 0);
        assertTrue(wifi.onLost("wifi-a", 1000));
        wifi.stop();
        wifi.begin(true, List.of("wifi-b"), 2000);
        assertEquals(WifiConnection.Status.CONNECTED, wifi.status(2000));
        assertEquals(-1, wifi.deadline(2000));
    }
}
