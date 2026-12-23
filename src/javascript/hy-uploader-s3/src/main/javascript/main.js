// uploader with its input and output in S3, the Hydra JavaScript version of hyperlight-wasm/uploader-s3:
// one GET, one PUT, no computation. The original app is ../hy-uploader. As there, the transfers are done
// by the Java host (S3Storage.java).
//
// Request (the fields of SeBS's storage events, plus its storage parameters):
//   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
//    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
//    "MINIO_STORAGE_SECRET_KEY": S}
// Result: the size of the uploaded file.
const main = function (args) {
    const output = new Map()
    try {
        const event = JSON.parse(args);
        const bucket = event.bucket;
        const key = event.object.key;
        const storage = polyHostAccess.storage(event.MINIO_STORAGE_CONNECTION_URL, event.MINIO_STORAGE_ACCESS_KEY,
            event.MINIO_STORAGE_SECRET_KEY);
        const data = storage.download(bucket.bucket, bucket.input + "/" + key);
        storage.upload(bucket.bucket, bucket.output + "/" + key, data);
        output.set("result", data.length);
    } catch (e) {
        output.set("error", String(e));
    }
    return output
}
