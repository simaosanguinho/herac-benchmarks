package com.videoprocessing;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLConnection;
import java.util.Map;

import org.graalvm.word.UnsignedWord;
import org.graalvm.nativeimage.c.function.CEntryPoint;
import org.graalvm.nativeimage.IsolateThread;
import org.graalvm.nativeimage.c.type.CCharPointer;
import org.graalvm.nativeimage.c.type.CTypeConversion;

import com.oracle.svm.hydra.utils.JsonUtils;

import java.util.HashMap;
import java.nio.channels.ReadableByteChannel;
import java.nio.channels.FileChannel;
import java.nio.channels.Channels;

public class VideoProcessing {

    // Same work as Herac's video-processing (hyperlight-wasm/video-processing/src/transcode.rs): from the
    // first 5 s, an MPEG-4 video with the watermark in the centre, and a GIF of 320x180 at 10 frames/s.
    private static final String FILTER =
        "[0:v]split[a][b];"
        + "[a][1:v]overlay=x='max(0,(W-w)/2)':y='max(0,(H-h)/2)',format=yuv420p[v];"
        + "[b]fps=10,scale=320:180:flags=lanczos,split[s0][s1];"
        + "[s0]palettegen[p];[s1][p]paletteuse=dither=none[g]";

    public static void downloadURLIntoFile(String url, FileOutputStream fos) throws Exception {
        ReadableByteChannel readableByteChannel = Channels.newChannel(new URL(url).openStream());
        FileChannel fileChannel = fos.getChannel();
        fileChannel.transferFrom(readableByteChannel, 0, Long.MAX_VALUE);
    }

    public static void runFFmpegCommand(String[] command) throws IOException {
        try {
            System.out.println(String.format("running ffmpeg command: %s", java.lang.String.join(" ", command)));
            ProcessBuilder builder = new ProcessBuilder(command);
            builder.redirectErrorStream(true); // This merges the error stream with the standard output stream

            // Start the process
            Process process = builder.start();
            // Wait for the process to complete
            int exitCode = process.waitFor();
            if (exitCode != 0) {
                process.getInputStream().transferTo(System.out);
                throw new IOException(String.format("FFMpeg exited with error code %s", exitCode));
            }
        } catch (InterruptedException e) {
            throw new IOException(e);
        }
    }

    private static void ffmpeg(String ffmpegPath, String fileName, String watermarkPath) throws Exception{
        String[] ffmpegCommand = new String[]{
            ffmpegPath,
            "-y", "-loglevel", "error",
            // One thread, as in Herac.
            "-filter_complex_threads", "1", "-threads", "1",
            "-t", "5", "-i", fileName,
            "-i", watermarkPath,
            "-filter_complex", FILTER,
            "-map", "[v]", "-an", "-c:v", "mpeg4", "-b:v", "2M", "-g", "12", "-bf", "0", "-threads", "1",
            fileName + "-output.mp4",
            "-map", "[g]", "-loop", "0", "-threads", "1",
            fileName + "-output.gif"
        };
        runFFmpegCommand(ffmpegCommand);
    }


    public static HashMap<String, Object> main(Map<String, Object> args) {
        String tmpDir = (String) args.get("tmpDir");
        HashMap<String, Object> output = new HashMap<>();

        String ffmpegPath = tmpDir + "/ffmpeg";
        String videoPath = tmpDir + "/video.mp4";
        String watermarkPath = tmpDir + "/watermark.jpg";

        if (!new File(ffmpegPath).exists()) {
            File file = new File(ffmpegPath);
            try (FileOutputStream stream = new FileOutputStream(file)) {
                downloadURLIntoFile((String)args.get("ffmpeg"), stream);
                stream.flush();
            } catch (Exception e) {
                 output.put("output", e.getMessage());
                 e.printStackTrace();
            }
            file.setWritable(false);
            file.setReadable(true);
            file.setExecutable(true);
        }

        try (FileOutputStream stream = new FileOutputStream(videoPath);
             FileOutputStream watermark = new FileOutputStream(watermarkPath)) {
            downloadURLIntoFile((String)args.get("video"), stream);
            downloadURLIntoFile((String)args.get("watermark"), watermark);
        } catch (Exception e) {
             output.put("output", e.getMessage());
             e.printStackTrace();
         }

        try {
            ffmpeg(ffmpegPath, videoPath, watermarkPath);
            output.put("output", videoPath);
        } catch (Exception e) {
            output.put("output", e.getMessage());
            e.printStackTrace();
        }

        return output;
    }

    public static void main(String[] args) {
        HashMap<String, Object> output = new HashMap<>();
        output.put("ffmpeg", "http://127.0.0.1:8000/ffmpeg");
        output.put("video", "http://127.0.0.1:8000/video.mp4");
        output.put("watermark", "http://127.0.0.1:8000/watermark.jpg");
        output.put("tmpDir", "/tmp");
        output = main(output);
        System.out.println(output);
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
