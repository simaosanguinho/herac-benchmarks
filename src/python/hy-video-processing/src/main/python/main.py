import os
import stat
import subprocess
import requests

def call_ffmpeg(ffmpeg_path, args):
    ret = subprocess.run([ffmpeg_path, '-y'] + args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT
    )

    if ret.returncode != 0:
        print('Invocation of ffmpeg failed!')
        print('Out: ', ret.stdout.decode('utf-8'))
        raise RuntimeError()

# Same work as Herac's video-processing (hyperlight-wasm/video-processing/src/transcode.rs): from the
# first 5 s, an MPEG-4 video with the watermark in the centre, and a GIF of 320x180 at 10 frames/s.
FILTER = (
    "[0:v]split[a][b];"
    "[a][1:v]overlay=x='max(0,(W-w)/2)':y='max(0,(H-h)/2)',format=yuv420p[v];"
    "[b]fps=10,scale=320:180:flags=lanczos,split[s0][s1];"
    "[s0]palettegen[p];[s1][p]paletteuse=dither=none[g]"
)

def process(ffmpeg_path, video, watermark):
    output = video + "-output"
    call_ffmpeg(ffmpeg_path, ["-loglevel", "error",
        # One thread, as in Herac.
        "-filter_complex_threads", "1", "-threads", "1",
        "-t", "5", "-i", video,
        "-i", watermark,
        "-filter_complex", FILTER,
        "-map", "[v]", "-an", "-c:v", "mpeg4", "-b:v", "2M", "-g", "12", "-bf", "0", "-threads", "1",
        output + ".mp4",
        "-map", "[g]", "-loop", "0", "-threads", "1",
        output + ".gif"])
    return output + ".mp4"

def set_ffmpeg_executable(ffmpeg_path):
    try:
        os.chmod(ffmpeg_path, os.stat(ffmpeg_path).st_mode | stat.S_IEXEC)
    except OSError:
        pass

def videoprocessing(ffmpeg_url, video_url, watermark_url, tmp_dir):
    ffmpeg_path = tmp_dir + "/ffmpeg"
    video_path = tmp_dir + "/video.mp4"
    watermark_path = tmp_dir + "/watermark.jpg"

    if not os.path.exists(ffmpeg_path):
        with open(ffmpeg_path, 'wb') as ofile:
            response = requests.get(ffmpeg_url)
            ofile.write(response.content)
        set_ffmpeg_executable(ffmpeg_path)

    with open(video_path, 'wb') as ofile:
        response = requests.get(video_url)
        ofile.write(response.content)

    with open(watermark_path, 'wb') as ofile:
        response = requests.get(watermark_url)
        ofile.write(response.content)

    return process(ffmpeg_path, video_path, watermark_path)

def main(args):
    try:
        ffmpeg_url, video_url, watermark_url, tmp_dir = args.split(";")
        return {"result": videoprocessing(ffmpeg_url, video_url, watermark_url, tmp_dir)}
    except Exception as e:
        return {"result": str(e)}
