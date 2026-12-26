import java.io.File;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import java.util.Locale;

/** Validate the dedicated GuardianClock Home signing key without printing passwords. */
public final class HomeKeyCheck {
    private HomeKeyCheck() {}

    private static final class UserError extends Exception {
        UserError(String message) {
            super(message);
        }
    }

    public static void main(String[] args) {
        try {
            run();
        } catch (UserError error) {
            System.err.println("error: " + error.getMessage());
            System.exit(1);
        } catch (Exception error) {
            System.err.println("error: Could not validate the Home signing key.");
            System.exit(1);
        }
    }

    private static String required(String name) throws UserError {
        String value = System.getenv(name);
        if (value == null || value.isEmpty()) {
            throw new UserError(name + " is missing or empty.");
        }
        return value;
    }

    private static String normalize(String value) {
        String cleaned = value.trim().replaceFirst("(?i)^sha-?256:\\s*", "");
        return cleaned.replaceAll("[\\s:]", "").toLowerCase(Locale.ROOT);
    }

    private static void run() throws Exception {
        String keystorePath = required("AG_HOME_KEYSTORE");
        String alias = required("AG_HOME_KEY_ALIAS");
        char[] storePassword = required("AG_HOME_STORE_PASSWORD").toCharArray();
        char[] keyPassword = required("AG_HOME_KEY_PASSWORD").toCharArray();
        String expectedFingerprint = normalize(required("AG_HOME_CERT_SHA256"));
        if (!expectedFingerprint.matches("[0-9a-f]{64}")) {
            throw new UserError("AG_HOME_CERT_SHA256 must be the SHA-256 certificate fingerprint in hex.");
        }

        KeyStore keyStore;
        try {
            keyStore = KeyStore.getInstance(new File(keystorePath), storePassword);
        } catch (Exception error) {
            throw new UserError("Could not open AG_HOME_KEYSTORE with AG_HOME_STORE_PASSWORD.");
        }
        if (!keyStore.containsAlias(alias)) {
            throw new UserError("AG_HOME_KEY_ALIAS does not name a private key in AG_HOME_KEYSTORE.");
        }
        if (!keyStore.entryInstanceOf(alias, KeyStore.PrivateKeyEntry.class)) {
            throw new UserError("AG_HOME_KEY_ALIAS must name a private key entry in AG_HOME_KEYSTORE.");
        }
        KeyStore.Entry entry;
        try {
            entry = keyStore.getEntry(alias, new KeyStore.PasswordProtection(keyPassword));
        } catch (Exception error) {
            throw new UserError("Could not unlock AG_HOME_KEY_ALIAS with AG_HOME_KEY_PASSWORD.");
        }
        if (!(entry instanceof KeyStore.PrivateKeyEntry)) {
            throw new UserError("AG_HOME_KEY_ALIAS must name a private key entry in AG_HOME_KEYSTORE.");
        }
        Certificate certificate = ((KeyStore.PrivateKeyEntry) entry).getCertificate();
        if (!(certificate instanceof X509Certificate)) {
            throw new UserError("AG_HOME_KEY_ALIAS has no X.509 certificate.");
        }
        X509Certificate x509 = (X509Certificate) certificate;
        String subject = x509.getSubjectX500Principal().getName().toLowerCase(Locale.ROOT)
                .replace("\"", "");
        if (subject.replaceAll("\\s+", " ").contains("cn=android debug")) {
            throw new UserError("AG_HOME_KEYSTORE must not use the Android debug certificate.");
        }
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(x509.getEncoded());
        StringBuilder hex = new StringBuilder(digest.length * 2);
        for (byte value : digest) {
            hex.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        }
        if (!hex.toString().equals(expectedFingerprint)) {
            throw new UserError("The Home keystore certificate does not match AG_HOME_CERT_SHA256.");
        }
    }
}
