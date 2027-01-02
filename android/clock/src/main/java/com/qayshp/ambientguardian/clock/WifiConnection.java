package com.qayshp.ambientguardian.clock;

import java.util.Collection;
import java.util.HashSet;
import java.util.Set;

/**
 * Passive Wi-Fi presence state with a bounded loss grace period.
 *
 * Only the presence of a network with the Wi-Fi transport is evidence. The default
 * network may be a VPN, and local Wi-Fi may have no validated Internet access.
 * Unavailable evidence is UNKNOWN and never becomes DISCONNECTED.
 */
public final class WifiConnection {
    public enum Status { UNKNOWN, CONNECTED, DISCONNECTED }

    private final long graceMillis;
    private final Set<Object> networks = new HashSet<>();
    private boolean active, evidence, previouslyConnected;
    private long emptySince = -1;

    public WifiConnection(long graceMillis) {
        if (graceMillis < 0) throw new IllegalArgumentException("graceMillis");
        this.graceMillis = graceMillis;
    }

    /** Starts a fresh observation window from an initial passive snapshot. */
    public void begin(boolean evidenceAvailable, Collection<?> currentNetworks, long now) {
        active = true;
        evidence = evidenceAvailable;
        networks.clear();
        emptySince = -1;
        previouslyConnected = false;
        if (!evidenceAvailable) return;
        if (currentNetworks != null)
            for (Object network : currentNetworks) if (network != null) networks.add(network);
        if (networks.isEmpty()) emptySince = now;
        else previouslyConnected = true;
    }

    /** Stops observation; later callbacks are ignored until the next begin. */
    public void stop() {
        active = false;
        evidence = false;
        networks.clear();
        emptySince = -1;
        previouslyConnected = false;
    }

    public Status status(long now) {
        if (!active || !evidence) return Status.UNKNOWN;
        if (!networks.isEmpty()) return Status.CONNECTED;
        if (emptySince >= 0 && now - emptySince >= graceMillis) return Status.DISCONNECTED;
        return previouslyConnected ? Status.CONNECTED : Status.UNKNOWN;
    }

    /** Elapsed time when the current empty state will reach DISCONNECTED, or -1. */
    public long deadline(long now) {
        if (!active || !evidence || !networks.isEmpty() || emptySince < 0) return -1;
        long at = emptySince + graceMillis;
        return at > now ? at : -1;
    }

    /** Returns true when this adds a network handle. Duplicate callbacks are ignored. */
    public boolean onAvailable(Object network, long now) {
        if (!active || !evidence || network == null) return false;
        if (!networks.add(network)) return false;
        emptySince = -1;
        previouslyConnected = true;
        return true;
    }

    /** Returns true when this removes the last network handle. Unknown duplicates are ignored. */
    public boolean onLost(Object network, long now) {
        if (!active || !evidence || network == null) return false;
        if (!networks.remove(network)) return false;
        if (networks.isEmpty()) {
            emptySince = now;
            return true;
        }
        return false;
    }
}
