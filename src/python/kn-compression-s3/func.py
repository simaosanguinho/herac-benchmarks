# compression with its input and output in S3, the Knative version of hyperlight-wasm/compression-s3. The
# compression is that of the original app, ../kn-compression, and of SeBS: a .zip made by shutil.make_archive (the
# Herac version uses zstd, as its original does). Same code as ../cr-compression-s3 (OpenWhisk), only the request
# arrives in another way.
#
# Request (the fields of SeBS's 311.compression event, plus its storage parameters):
#   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
#    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
#    "MINIO_STORAGE_SECRET_KEY": S}
# Result: the size of the uploaded .zip.
import io
import os
import shutil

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


def main(context: Context):
    # Errors are a normal answer, as in OpenWhisk: after an HTTP 500 the lambda manager would try again 10 times.
    try:
        return {"result": compression(context.request.json, "/tmp")}, 200
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}, 200
