package com.qayshp.ambientguardian.clock;

import android.os.SystemClock;
import com.qayshp.ambientguardian.transport.FrameSource;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.Proxy;
import java.net.ServerSocket;
import java.net.URL;
import java.time.Duration;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowSystemClock;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public class SceneEndpointTest {
    private HttpURLConnection get(URL base, String path, String key, String lease) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(base,path).openConnection(Proxy.NO_PROXY);
        c.setConnectTimeout(2000);
        c.setReadTimeout(2000);
        c.setRequestProperty("Authorization", "Bearer "+key);
        if (lease!=null) c.setRequestProperty("X-AG-Evidence-Lease",lease);
        return c;
    }
    private byte[] fixture(String name) throws Exception {
        try (InputStream in = getClass().getResourceAsStream("/" + name)) {
            assertNotNull(in);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            for (int n; (n=in.read(buf))!=-1;) out.write(buf,0,n);
            return out.toByteArray();
        }
    }
    private byte[] bytes(HttpURLConnection c) throws Exception {
        int len = c.getContentLength();
        byte[] out = new byte[len];
        try (java.io.DataInputStream in = new java.io.DataInputStream(c.getInputStream())) { in.readFully(out); }
        return out;
    }
    @Test public void delayedPollRetrievesOnlyTheOriginalLeasedEventFrame() throws Exception {
        ServerSocket listener = new ServerSocket(0,2,InetAddress.getByName("127.0.0.1"));
        URL base = new URL("http://127.0.0.1:"+listener.getLocalPort());
        byte[] dark = fixture("chelsea.jpg"), bright = fixture("upright.jpg");
        try(FrameSource source = new FrameSource(listener,"test-key","fixture-production",null)) {
            long start = SystemClock.elapsedRealtime();
            source.updateScene(1,start,dark,null,null);
            HttpURLConnection first = get(base,"/v1/frame","test-key","1");
            assertEquals(200,first.getResponseCode());
            String session = first.getHeaderField("X-AG-Session");
            assertEquals("none",first.getHeaderField("X-AG-Scene-Events"));
            first.disconnect();
            ShadowSystemClock.advanceBy(Duration.ofMillis(250));
            long eventAt = SystemClock.elapsedRealtime();
            source.updateScene(2,eventAt,bright,null,"brightened");
            ShadowSystemClock.advanceBy(Duration.ofMillis(1750));
            source.updateScene(3,SystemClock.elapsedRealtime(),dark,null,null);
            HttpURLConnection poll = get(base,"/v1/frame","test-key","1");
            assertEquals("1:2:"+eventAt+":brightened",poll.getHeaderField("X-AG-Scene-Events"));
            assertArrayEquals(dark,bytes(poll));
            poll.disconnect();
            String path = "/v1/events/"+session+"/1/frame";
            HttpURLConnection read = get(base,path,"test-key",null);
            assertEquals("1",read.getHeaderField("X-AG-Event-Id"));
            assertEquals("2",read.getHeaderField("X-AG-Sequence"));
            assertEquals(Long.toString(eventAt),read.getHeaderField("X-AG-Capture-Ms"));
            assertArrayEquals(bright,bytes(read));
            read.disconnect();
            HttpURLConnection denied = get(base,path,"wrong",null);
            assertEquals(401,denied.getResponseCode());
            denied.disconnect();
            HttpURLConnection revoke = get(base,"/v1/frame","test-key","0");
            assertEquals(200,revoke.getResponseCode());
            revoke.disconnect();
            HttpURLConnection gone = get(base,path,"test-key",null);
            assertEquals(404,gone.getResponseCode());
            gone.disconnect();
        }
    }
}
