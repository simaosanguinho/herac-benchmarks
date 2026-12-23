package com.uploaders3;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.HexFormat;
import java.util.concurrent.ThreadLocalRandom;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

import org.graalvm.polyglot.HostAccess;

/**
 * S3 requests signed with AWS Signature V4, as the Storage class of the Python apps (python/hy-dna-s3).
 * Every object goes up in one PUT, as in the Herac version.
 */
public class S3Storage {

    private static final String REGION = "us-east-1";

    private final String address;
    private final String accessKey;
    private final String secretKey;

    public S3Storage(String address, String accessKey, String secretKey) {
        this.address = address;
        this.accessKey = accessKey;
        this.secretKey = secretKey;
    }

    @HostAccess.Export
    public byte[] download(String bucket, String key) throws IOException, GeneralSecurityException {
        return request("GET", bucket, key, new byte[0]);
    }

    @HostAccess.Export
    public void upload(String bucket, String key, byte[] data) throws IOException, GeneralSecurityException {
        // SeBS's unique_name: <name>.<8 hex digits><extension>
        int dot = key.lastIndexOf('.');
        int end = dot > key.lastIndexOf('/') + 1 ? dot : key.length();
        String unique = String.format("%s.%08x%s", key.substring(0, end), ThreadLocalRandom.current().nextInt(), key.substring(end));
        request("PUT", bucket, unique, data);
    }

    private byte[] request(String method, String bucket, String key, byte[] body) throws IOException, GeneralSecurityException {
        String now = ZonedDateTime.now(ZoneOffset.UTC).format(DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss'Z'"));
        String day = now.substring(0, 8);
        String path = "/" + encode(bucket) + "/" + encode(key);
        String digest = sha256(body);
        String names = "host;x-amz-content-sha256;x-amz-date";
        String canonical = String.join("\n", method, path, "", "host:" + address, "x-amz-content-sha256:" + digest,
                "x-amz-date:" + now, "", names, digest);
        String scope = day + "/" + REGION + "/s3/aws4_request";
        String toSign = String.join("\n", "AWS4-HMAC-SHA256", now, scope, sha256(canonical.getBytes(StandardCharsets.UTF_8)));
        byte[] signature = ("AWS4" + secretKey).getBytes(StandardCharsets.UTF_8);
        for (String part : new String[]{day, REGION, "s3", "aws4_request", toSign}) {
            signature = hmac(signature, part);
        }

        HttpURLConnection connection = (HttpURLConnection) new URL("http://" + address + path).openConnection();
        connection.setRequestMethod(method);
        connection.setConnectTimeout(300_000);
        connection.setReadTimeout(300_000);
        connection.setRequestProperty("x-amz-content-sha256", digest);
        connection.setRequestProperty("x-amz-date", now);
        connection.setRequestProperty("Authorization", String.format("AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s",
                accessKey, scope, names, HexFormat.of().formatHex(signature)));
        if (method.equals("PUT")) {
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/octet-stream");
            connection.setFixedLengthStreamingMode(body.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(body);
            }
        }
        int status = connection.getResponseCode();
        if (status != 200) {
            connection.disconnect();
            throw new IOException("S3 " + method + " of " + key + " failed: HTTP " + status);
        }
        try (InputStream input = connection.getInputStream()) {
            return input.readAllBytes();
        }
    }

    private static String encode(String text) {
        return URLEncoder.encode(text, StandardCharsets.UTF_8).replace("+", "%20").replace("*", "%2A").replace("%7E", "~").replace("%2F", "/");
    }

    private static String sha256(byte[] data) throws GeneralSecurityException {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(data));
    }

    private static byte[] hmac(byte[] key, String data) throws GeneralSecurityException {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(data.getBytes(StandardCharsets.UTF_8));
    }
}
