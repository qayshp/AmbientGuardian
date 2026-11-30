package com.qayshp.ambientguardian.transport;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Calendar;
import java.util.Date;
import javax.net.ssl.*;
import javax.security.auth.x500.X500Principal;

/** Direct Wi-Fi TLS for privately paired devices. Pin the device key across DHCP changes. */
public final class DirectLink {
    private static final String ALIAS = "ambientguardian-wifi";
    private final InetAddress node;
    private final X509Certificate peer;
    private final SSLSocketFactory sockets;

    public static InetAddress localV4(String literal) throws IOException {
        if (!literal.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) throw new IOException("expected_private_ipv4");
        InetAddress address = InetAddress.getByName(literal);
        if (!(address instanceof Inet4Address) || !address.isSiteLocalAddress()
                || !literal.equals(address.getHostAddress())) throw new IOException("expected_private_ipv4");
        return address;
    }

    public static SSLServerSocket listener(Context ctx, String literal, int port) throws Exception {
        InetAddress local = localV4(literal);
        NetworkInterface nic = NetworkInterface.getByInetAddress(local);
        if (nic == null || !nic.isUp() || !nic.getName().startsWith("wlan"))
            throw new IOException("address_not_on_wifi");
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        if (!keys.containsAlias(ALIAS)) {
            Calendar until = Calendar.getInstance();
            until.add(Calendar.YEAR, 2);
            KeyPairGenerator gen = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_RSA, "AndroidKeyStore");
            gen.initialize(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY)
                    .setKeySize(2048).setDigests(KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_SHA384,
                            KeyProperties.DIGEST_SHA512, KeyProperties.DIGEST_NONE)
                    .setSignaturePaddings(KeyProperties.SIGNATURE_PADDING_RSA_PKCS1, KeyProperties.SIGNATURE_PADDING_RSA_PSS)
                    .setCertificateSubject(new X500Principal("CN=GuardianNode"))
                    .setCertificateNotBefore(new Date(System.currentTimeMillis()-86400000L))
                    .setCertificateNotAfter(until.getTime()).build());
            gen.generateKeyPair();
        }
        KeyManagerFactory km = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        km.init(keys, null);
        SSLContext tls = SSLContext.getInstance("TLS");
        tls.init(km.getKeyManagers(), null, null);
        try (OutputStream out = ctx.openFileOutput("node-public.der", Context.MODE_PRIVATE)) {
            out.write(keys.getCertificate(ALIAS).getEncoded());
        }
        SSLServerSocket socket = (SSLServerSocket)tls.getServerSocketFactory().createServerSocket(port, 2, local);
        socket.setEnabledProtocols(new String[]{"TLSv1.2"});
        return socket;
    }

    public DirectLink(Context ctx, String address) throws Exception {
        node = localV4(address);
        try (InputStream in = ctx.openFileInput("remote-public.der")) {
            peer = (X509Certificate)CertificateFactory.getInstance("X.509").generateCertificate(in);
        }
        X509TrustManager pinned = new X509TrustManager() {
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[]{peer}; }
            public void checkClientTrusted(X509Certificate[] chain, String auth) throws CertificateException {
                throw new CertificateException("not_a_client_trust_store");
            }
            public void checkServerTrusted(X509Certificate[] chain, String auth) throws CertificateException {
                if (chain == null || chain.length == 0 || !peer.equals(chain[0]))
                    throw new CertificateException("unpaired_node");
                chain[0].checkValidity();
            }
        };
        SSLContext tls = SSLContext.getInstance("TLS");
        tls.init(null, new TrustManager[]{pinned}, null);
        sockets = tls.getSocketFactory();
    }

    public HttpsURLConnection open(int port) throws IOException {
        URL url = new URL("https", node.getHostAddress(), port, "/v1/frame");
        HttpsURLConnection conn = (HttpsURLConnection)url.openConnection(Proxy.NO_PROXY);
        conn.setSSLSocketFactory(sockets);
        // Identity is the exact out-of-band certificate. The private IP is just its current location.
        conn.setHostnameVerifier((host, session) -> {
            try { return host.equals(node.getHostAddress()) && peer.equals(session.getPeerCertificates()[0]); }
            catch (SSLPeerUnverifiedException e) { return false; }
        });
        return conn;
    }
}
