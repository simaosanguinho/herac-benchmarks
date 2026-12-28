# dna with its input and output in S3, the Knative version of hyperlight-wasm/dna-s3. Same work and,
# byte for byte, the same uploaded file. The original app is ../kn-dna.
# Same code as ../cr-dna-s3 (OpenWhisk), only the request arrives in another way.
#
# Request (SeBS's 504.dna-visualisation event, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded JSON.
import io
import json
import os

from minio import Minio
from parliament import Context


class Storage:
    # Larger than any result, so that it goes up in one PUT, as in the Herac and Hydra versions.
    PART_SIZE = 1024 * 1024 * 1024

    def __init__(self, address, access_key, secret_key):
        self.client = Minio(address, access_key=access_key, secret_key=secret_key, secure=False)

    def download(self, bucket, key):
        response = self.client.get_object(bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def upload(self, bucket, key, data):
        # SeBS's unique_name: <name>.<8 hex digits><extension>
        name, extension = os.path.splitext(key)
        self.client.put_object(bucket, "%s.%s%s" % (name, os.urandom(4).hex(), extension), io.BytesIO(data),
                               len(data), part_size=self.PART_SIZE)


# The same function as in ../hy-dna-s3.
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


def main(context: Context):
    # Errors are a normal answer, as in OpenWhisk: after an HTTP 500 the lambda manager would try again 10 times.
    try:
        return {"result": dna(context.request.json)}, 200
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}, 200
