package com.qayshp.ambientguardian.transport;

import org.junit.Test;
import static org.junit.Assert.*;

public class SceneJournalTest {
    @Test public void leaseAppliesOnlyToFutureEventsAndRevocationErasesEvidence() {
        SceneJournal journal = new SceneJournal();
        byte[] exact = {23,42};
        journal.add(1,100,"movement",exact,100);
        journal.lease(true,200);
        journal.add(8,400,"dimmed",exact,405);
        assertEquals("1:1:100:movement,2:8:400:dimmed", journal.header(2000));
        assertNull(journal.evidence(1,2000));
        assertSame(exact,journal.evidence(2,2000).evidence);
        journal.lease(false,2100);
        assertNull(journal.evidence(2,2100));
        journal.lease(true,2200);
        assertNull(journal.evidence(2,2200));
    }
    @Test public void capsByCountBytesAgeAndLeaseAndKeepsIdsAcrossReset() {
        SceneJournal journal = new SceneJournal();
        journal.lease(true,100);
        byte[] sizeable = new byte[700000];
        for (int i=1;i<=17;i++) journal.add(i,100+i,"brightened",sizeable,100+i);
        assertEquals(16,journal.header(200).split(",").length);
        assertNull(journal.evidence(15,200));
        assertNotNull(journal.evidence(16,200));
        assertNotNull(journal.evidence(17,200));
        assertNull(journal.evidence(17,6100));
        assertEquals("none",journal.header(11000));
        journal.clear();
        journal.add(18,12000,"movement",new byte[5],12000);
        assertEquals("18:18:12000:movement",journal.header(12000));
        assertNull(journal.evidence(18,12000));
    }
}
