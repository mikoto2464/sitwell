package org.sitwell.companion;

import android.net.Uri;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import org.json.JSONObject;

final class LinkClient {
    final String host;
    final int port;
    final String fingerprint;
    final String code;
    final String token;
    private final SSLContext tls;

    LinkClient(String host, int port, String fingerprint, String code, String token) throws Exception {
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")
                || port < 1 || port > 65535 || !fingerprint.matches("[a-f0-9]{64}")) {
            throw new IllegalArgumentException("配对地址无效");
        }
        for (String part : host.split("\\.")) {
            if (Integer.parseInt(part) > 255) throw new IllegalArgumentException("配对地址无效");
        }
        this.host = host;
        this.port = port;
        this.fingerprint = fingerprint;
        this.code = code;
        this.token = token;
        byte[] expected = new byte[32];
        for (int i = 0; i < expected.length; i++) {
            expected[i] = (byte) Integer.parseInt(fingerprint.substring(2 * i, 2 * i + 2), 16);
        }
        X509TrustManager trust = new X509TrustManager() {
            @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            @Override public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
                throw new CertificateException("Unexpected client certificate");
            }
            @Override public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
                try {
                    if (chain == null || chain.length != 1) throw new CertificateException("Missing pairing certificate");
                    chain[0].checkValidity();
                    byte[] actual = MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                    if (!MessageDigest.isEqual(expected, actual)) throw new CertificateException("Pairing certificate changed");
                } catch (java.security.GeneralSecurityException ex) {
                    throw new CertificateException(ex);
                }
            }
        };
        tls = SSLContext.getInstance("TLS");
        tls.init(null, new TrustManager[]{trust}, new SecureRandom());
    }

    static LinkClient fromQr(String text) throws Exception {
        Uri uri = Uri.parse(text.trim());
        if (!"sitwell".equals(uri.getScheme()) || !"pair".equals(uri.getHost())
                || !"1".equals(uri.getQueryParameter("v"))) {
            throw new IllegalArgumentException("请扫描坐伴电脑端的二维码");
        }
        String code = uri.getQueryParameter("code");
        if (code == null || !code.matches("[A-Za-z0-9_-]{32}")) throw new IllegalArgumentException("配对码无效");
        return new LinkClient(uri.getQueryParameter("host"), Integer.parseInt(uri.getQueryParameter("port")),
                uri.getQueryParameter("pin"), code, null);
    }

    LinkClient pair(String clientId) throws Exception {
        String auth = request("/v1/pair", new JSONObject().put("code", code).put("client", clientId)).getString("token");
        return new LinkClient(host, port, fingerprint, null, auth);
    }

    JSONObject state() throws Exception {
        return request("/v1/state", null);
    }

    JSONObject complete(String id) throws Exception {
        return request("/v1/complete", new JSONObject().put("id", id)).getJSONObject("event");
    }

    private JSONObject request(String path, JSONObject body) throws Exception {
        HttpsURLConnection request = (HttpsURLConnection) new URL("https", host, port, path).openConnection(java.net.Proxy.NO_PROXY);
        request.setSSLSocketFactory(tls.getSocketFactory());
        request.setConnectTimeout(2500);
        request.setReadTimeout(2500);
        request.setInstanceFollowRedirects(false);
        if (token != null) request.setRequestProperty("Authorization", "Bearer " + token);
        try {
            if (body != null) {
                byte[] encoded = body.toString().getBytes(StandardCharsets.UTF_8);
                request.setRequestMethod("POST");
                request.setDoOutput(true);
                request.setRequestProperty("Content-Type", "application/json");
                request.setFixedLengthStreamingMode(encoded.length);
                try (OutputStream output = request.getOutputStream()) { output.write(encoded); }
            }
            int status = request.getResponseCode();
            if (status != 200) throw new LinkError(status);
            try (InputStream input = request.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[512];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (output.size() + count > 16384) throw new IOException("Response too large");
                    output.write(buffer, 0, count);
                }
                return new JSONObject(output.toString("UTF-8"));
            }
        } finally {
            request.disconnect();
        }
    }

    static final class LinkError extends IOException {
        final int status;
        LinkError(int status) { super("HTTP " + status); this.status = status; }
    }
}
