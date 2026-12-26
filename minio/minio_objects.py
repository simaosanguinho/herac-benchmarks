#!/usr/bin/env python3
"""Inputs and outputs of the SeBS-style benchmarks in the local MinIO (settings: minio.env).

Usage:
  minio_objects.py load            Create the bucket and upload the inputs that are missing.
  minio_objects.py outputs [app]   List an app's uploaded results with size and MD5.
  minio_objects.py clean [app]     Delete an app's uploaded results (only <app>-0-output/).
  minio_objects.py autoclean       Until stopped: every 10 s, delete the results older than 60 s, so that
                                   no running request is touched. For recording a trace, not for measuring.

Without an app: all of them. Standard library only.
"""
import datetime
import hashlib
import hmac
import http.client
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

DIR = Path(__file__).resolve().parent
# app -> (file, MD5), the inputs of hl-eval. The FASTA is SeBS's own. 1.4.0.zip is SeBS's "small" uploader input
# (https://github.com/STEllAR-GROUP/hpx/archive/refs/tags/1.4.0.zip); SeBS downloads it from there, here it is in S3
# too. SeBS's compression input is a folder; video_x10m.mp4 is video.mp4 repeated up to 10 MiB (hl-eval's detach test).
INPUTS = {
    "504.dna-visualisation": [(DIR.parent / "data" / "bacillus_subtilis.fasta", "becd7c9fc4d8b32300777339945a2d87")],
    "311.compression": [(DIR.parent / "data" / "video_x10m.mp4", "4bfebd90e04a4bd0dd05ad5c3cb92467")],
    "120.uploader": [(DIR.parent / "data" / "1.4.0.zip", "baf7ea99128aa3e5c2d0c8b8f61cce1b")],
}
CFG = dict(line.split("=", 1) for line in (DIR / "minio.env").read_text().split() if "=" in line)
BUCKET = CFG["MINIO_BUCKET"]


def request(method, key="", query=None, body=b"", ok=(200, 204)):
    """One request signed with AWS Signature V4. Returns (status, body)."""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day, host = now[:8], CFG["MINIO_ADDRESS"]
    path = urllib.parse.quote("/" + BUCKET + ("/" + key if key else ""), safe="/-_.~")
    args = "&".join(
        urllib.parse.quote(k, safe="-_.~") + "=" + urllib.parse.quote(v, safe="-_.~")
        for k, v in sorted((query or {}).items()))
    digest = hashlib.sha256(body).hexdigest()
    names = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join([method, path, args, "host:" + host, "x-amz-content-sha256:" + digest,
                           "x-amz-date:" + now, "", names, digest])
    scope = day + "/us-east-1/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", now, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = ("AWS4" + CFG["MINIO_SECRET_KEY"]).encode()
    for part in (day, "us-east-1", "s3", "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    conn = http.client.HTTPConnection(host, timeout=60)
    try:
        conn.request(method, path + ("?" + args if args else ""), body=body, headers={
            "x-amz-date": now, "x-amz-content-sha256": digest,
            "Authorization": "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s"
                             % (CFG["MINIO_ACCESS_KEY"], scope, names, signature)})
        answer = conn.getresponse()
        data = answer.read()
    finally:
        conn.close()
    if answer.status not in ok:
        sys.exit("%s %s failed: HTTP %d %s" % (method, path, answer.status, data[:300].decode(errors="replace")))
    return answer.status, data


def keys(prefix, older_than=0):
    """Keys under the prefix, only those stored more than older_than seconds ago."""
    now = datetime.datetime.now(datetime.timezone.utc)
    found, token = [], None
    while True:
        query = {"list-type": "2", "prefix": prefix}
        if token:
            query["continuation-token"] = token
        root = ET.fromstring(request("GET", query=query)[1])
        ns = root.tag[:root.tag.index("}") + 1] if root.tag.startswith("{") else ""
        for c in root.findall(ns + "Contents"):
            stored = datetime.datetime.fromisoformat(c.find(ns + "LastModified").text.replace("Z", "+00:00"))
            if not older_than or (now - stored).total_seconds() > older_than:
                found.append(c.find(ns + "Key").text)
        token = root.findtext(ns + "NextContinuationToken")
        if not token:
            return found


def load():
    if request("HEAD", ok=(200, 404))[0] == 404:
        request("PUT")
        print("Created bucket " + BUCKET)
    for app, files in INPUTS.items():
        for path, md5 in files:
            key = "%s-0-input/%s" % (app, path.name)
            status, stored = request("GET", key, ok=(200, 404))
            if status == 200 and hashlib.md5(stored).hexdigest() == md5:
                print("Input ok:  " + key)
                continue
            data = path.read_bytes()
            if hashlib.md5(data).hexdigest() != md5:
                sys.exit("%s is not the expected file (wrong MD5)" % path)
            request("PUT", key, body=data)
            print("Uploaded:  %s (%d bytes)" % (key, len(data)))


def autoclean(age=60, every=10):
    while True:
        deleted = 0
        try:
            for app in INPUTS:
                for key in keys(app + "-0-output/", age):
                    request("DELETE", key)
                    deleted += 1
        except (OSError, http.client.HTTPException, ET.ParseError, SystemExit) as e:
            print("autoclean, trying again: %s" % e, flush=True)
        if deleted:
            print("%s %d result(s) deleted" % (time.strftime("%H:%M:%S"), deleted), flush=True)
        time.sleep(every)


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    apps = sys.argv[2:] or list(INPUTS)
    if command not in ("load", "outputs", "clean", "autoclean") or any(app not in INPUTS for app in apps):
        sys.exit(__doc__)
    if command == "load":
        return load()
    if command == "autoclean":
        return autoclean()
    found = [key for app in apps for key in keys(app + "-0-output/")]
    for key in found:
        if command == "clean":
            request("DELETE", key)
        else:
            data = request("GET", key)[1]
            print("%s  %d bytes  md5 %s" % (key, len(data), hashlib.md5(data).hexdigest()))
    print("%d result(s) %s" % (len(found), "deleted" if command == "clean" else "found"))


if __name__ == "__main__":
    main()
