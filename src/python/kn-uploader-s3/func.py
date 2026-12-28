# uploader with its input and output in S3, the Knative version of hyperlight-wasm/uploader-s3: one GET,
# one PUT, no computation. As there, the file stays in memory. The original app is ../kn-uploader. Same code as
# ../cr-uploader-s3 (OpenWhisk), only the request arrives in another way.
#
# Request (the fields of SeBS's storage events, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded file.
import io
import os

from minio import Minio
from parliament import Context


class Storage:
    # Larger than any result, so that it goes up in one PUT, as in the Herac and Hydra versions.
    PART_SIZE = 1024 * 1024 * 1024

    def __init__(self, address, access_key, secret_key):
        # With the region given, the client does not ask the server for it in every call.
        self.client = Minio(address, access_key=access_key, secret_key=secret_key, secure=False, region="us-east-1")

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


def uploader(event):
    bucket = event["bucket"]["bucket"]
    key = event["object"]["key"]
    storage = Storage(event["MINIO_STORAGE_CONNECTION_URL"], event["MINIO_STORAGE_ACCESS_KEY"],
                      event["MINIO_STORAGE_SECRET_KEY"])

    data = storage.download(bucket, os.path.join(event["bucket"]["input"], key))
    storage.upload(bucket, os.path.join(event["bucket"]["output"], key), data)
    return len(data)


def main(context: Context):
    # Errors are a normal answer, as in OpenWhisk: after an HTTP 500 the lambda manager would try again 10 times.
    try:
        return {"result": uploader(context.request.json)}, 200
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}, 200
