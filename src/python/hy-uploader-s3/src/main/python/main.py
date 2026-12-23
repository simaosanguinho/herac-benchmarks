# uploader with its input and output in S3, the Hydra version of hyperlight-wasm/uploader-s3: one GET,
# one PUT, no computation. As there, the file stays in memory. The original app is ../hy-uploader.
#
# Request (the fields of SeBS's storage events, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded file.
import datetime
import hashlib
import hmac
import http.client
import json
import os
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


def uploader(event):
    bucket = event["bucket"]["bucket"]
    key = event["object"]["key"]
    storage = Storage(event["MINIO_STORAGE_CONNECTION_URL"], event["MINIO_STORAGE_ACCESS_KEY"],
                      event["MINIO_STORAGE_SECRET_KEY"])

    data = storage.download(bucket, os.path.join(event["bucket"]["input"], key))
    storage.upload(bucket, os.path.join(event["bucket"]["output"], key), data)
    return len(data)


def main(args):
    try:
        return {"result": uploader(json.loads(args))}
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
