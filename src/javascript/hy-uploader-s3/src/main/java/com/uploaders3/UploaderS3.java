package com.uploaders3;

import java.util.Map;

import com.oracle.svm.hydra.polyglot.PolyglotEngine;
import com.oracle.svm.hydra.polyglot.PolyglotHostAccess;
import com.oracle.svm.hydra.utils.JsonUtils;
import org.graalvm.polyglot.Context;
import org.graalvm.polyglot.HostAccess;

import org.graalvm.word.UnsignedWord;
import org.graalvm.nativeimage.c.function.CEntryPoint;
import org.graalvm.nativeimage.IsolateThread;
import org.graalvm.nativeimage.c.type.CCharPointer;
import org.graalvm.nativeimage.c.type.CTypeConversion;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.HashMap;

public class UploaderS3 extends PolyglotHostAccess {

    private static PolyglotEngine engine;
    private static String language;
    private static String source;
    private static String entrypoint;

    static {
        try {
            language = System.getProperty("com.oracle.svm.hydra.polyglotengine.language");
            source = Files.readString(Paths.get(System.getProperty("com.oracle.svm.hydra.polyglotengine.source")));
            entrypoint = System.getProperty("com.oracle.svm.hydra.polyglotengine.entrypoint");
        } catch (IOException e) {
            e.printStackTrace();
        }
    }

    @HostAccess.Export
    public S3Storage storage(String address, String accessKey, String secretKey) {
        return new S3Storage(address, accessKey, secretKey);
    }

    static class UploaderEngine extends PolyglotEngine {

        public void addBindings(String language, Context context) {
            context.getBindings(language).putMember("polyHostAccess", new UploaderS3());
        }
    }

    private static PolyglotEngine getEngine() {
        if (engine == null) {
            engine = new UploaderEngine();
        }
        return engine;
    }

    /* For Hydra invocations. */
    public static HashMap<String, Object> main(Map<String, Object> args) {
        HashMap<String, Object> output = new HashMap<>();
        PolyglotEngine engine = getEngine();
        try {
            // The whole request, as JSON (see main.js).
            String request = JsonUtils.json.asString(args);
            output.put("output", engine.invoke(language, source, entrypoint, request));
        } catch (IOException e) {
            output.put("output", "{'error': '" + e.getMessage() + "'}");
        }
        return output;
    }

    /* For local testing: the request is the first argument. */
    public static void main(String[] args) {
        System.out.println(main(JsonUtils.jsonToMap(args[0])));
    }

    /* For c-API invocations. */
    @CEntryPoint(name = "entrypoint")
    public static void main(IsolateThread thread, CCharPointer fin, CCharPointer fout, UnsignedWord foutLen) {
        String input = CTypeConversion.toJavaString(fin);
        Map<String, Object> map = JsonUtils.jsonToMap(input);
        String output = main(map).toString();
        if (foutLen.rawValue() > 0) {
            if (output.length() > (int) foutLen.rawValue()) {
                CTypeConversion.toCString(output.substring(0, (int) foutLen.rawValue() - 1), fout, foutLen);
            } else {
                CTypeConversion.toCString(output, fout, foutLen);
            }
        }
    }
}
