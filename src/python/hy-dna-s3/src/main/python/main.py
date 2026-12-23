# dna with its input and output in S3, the Hydra version of hyperlight-wasm/dna-s3. Same work and,
# byte for byte, the same uploaded file. The original app is ../hy-dna.
#
# Request (SeBS's 504.dna-visualisation event, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded JSON.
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


def transform(sequence):
    """squiggle's transform with float coordinates; characters other than bases are skipped, as in the
    Herac version."""
    x, y = [0.0], [0.0]
    position, value = 0.0, 0.0
    for character in sequence.upper():
        if character == "A":
            y.extend([value + 0.5, value])
        elif character == "C":
            y.extend([value - 0.5, value])
        elif character == "T" or character == "U":
            y.extend([value - 0.5, value - 1])
            value -= 1
        elif character == "G":
            y.extend([value + 0.5, value + 1])
            value += 1
        else:
            continue
        x.extend([position + 0.5, position + 1])
        position += 1
    return x, y


def dna(event):
    bucket = event["bucket"]["bucket"]
    key = event["object"]["key"]
    storage = Storage(event["MINIO_STORAGE_CONNECTION_URL"], event["MINIO_STORAGE_ACCESS_KEY"],
                      event["MINIO_STORAGE_SECRET_KEY"])

    fasta = storage.download(bucket, os.path.join(event["bucket"]["input"], key)).decode()
    x, y = transform("".join(line for line in fasta.splitlines() if not line.startswith(">")))
    result = json.dumps({"x": x, "y": y}, separators=(",", ":")).encode()
    storage.upload(bucket, os.path.join(event["bucket"]["output"], key), result)
    return len(result)


def main(args):
    try:
        return {"result": dna(json.loads(args))}
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
