# compression with its input and output in S3, the Hydra version of hyperlight-wasm/compression-s3. The
# compression is that of the original app, ../hy-compression, and of SeBS: a .zip made by shutil.make_archive (the
# Herac version uses zstd, as its original does).
#
# Request (the fields of SeBS's 311.compression event, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded .zip.
import datetime
import hashlib
import hmac
import http.client
import json
import os
import shutil
import urllib.parse


# S3 requests as SeBS's minio-py client signs them (AWS Signature V4), with the standard library only:
# minio-py depends on native packages. Every object goes up in one PUT, as in the Herac version.
class Storage:
    REGION = "us-east-1"

    def __init__(self, address, access_key, secret_key):
        self.address = address
        self.access_key = access_key
        self.secret_key = secret_key

    def request(self, method, bucket, key, body=b""):
        now = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        path = urllib.parse.quote("/%s/%s" % (bucket, key), safe="/-_.~")
        digest = hashlib.sha256(body).hexdigest()
        names = "host;x-amz-content-sha256;x-amz-date"
        canonical = "\n".join([method, path, "", "host:" + self.address, "x-amz-content-sha256:" + digest,
                               "x-amz-date:" + now, "", names, digest])
        scope = "%s/%s/s3/aws4_request" % (now[:8], self.REGION)
        to_sign = "\n".join(["AWS4-HMAC-SHA256", now, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        signature = ("AWS4" + self.secret_key).encode()
        for part in (now[:8], self.REGION, "s3", "aws4_request", to_sign):
            signature = hmac.new(signature, part.encode(), hashlib.sha256).digest()
        connection = http.client.HTTPConnection(self.address, timeout=300)
        try:
            connection.request(method, path, body=body, headers={
                "x-amz-content-sha256": digest,
                "x-amz-date": now,
                "Authorization": "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s"
                                 % (self.access_key, scope, names, signature.hex()),
            })
            response = connection.getresponse()
            data = response.read()
        finally:
            connection.close()
        if response.status != 200:
            raise RuntimeError("S3 %s of %s failed: HTTP %d" % (method, key, response.status))
        return data

    def download(self, bucket, key):
        return self.request("GET", bucket, key)

    def upload(self, bucket, key, data):
        # SeBS's unique_name: <name>.<8 hex digits><extension>
        name, extension = os.path.splitext(key)
        self.request("PUT", bucket, "%s.%s%s" % (name, os.urandom(4).hex(), extension), data)


def compression(event, tmp_dir):
    bucket = event["bucket"]["bucket"]
    key = event["object"]["key"]
    storage = Storage(event["MINIO_STORAGE_CONNECTION_URL"], event["MINIO_STORAGE_ACCESS_KEY"],
                      event["MINIO_STORAGE_SECRET_KEY"])

    # A folder per call: calls can run at the same time in one sandbox.
    work_dir = os.path.join(tmp_dir, "compression-" + os.urandom(8).hex())
    input_dir = os.path.join(work_dir, "input")
    os.makedirs(input_dir)
    try:
        with open(os.path.join(input_dir, os.path.basename(key)), "wb") as ofile:
            ofile.write(storage.download(bucket, os.path.join(event["bucket"]["input"], key)))
        archive = shutil.make_archive(os.path.join(work_dir, "archive"), "zip", input_dir)
        with open(archive, "rb") as ifile:
            result = ifile.read()
        storage.upload(bucket, os.path.join(event["bucket"]["output"], key + ".zip"), result)
        return len(result)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def main(args):
    try:
        event = json.loads(args)
        return {"result": compression(event, event["tmpDir"])}
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
