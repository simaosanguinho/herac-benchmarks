// uploader with its input and output in S3, the Knative JavaScript version of hyperlight-wasm/uploader-s3:
// one GET, one PUT, no computation. As there, the file stays in memory. The original app is ../kn-uploader.
// Same code as ../cr-uploader-s3 (OpenWhisk), only the request arrives in another way.
//
// Request (the fields of SeBS's storage events, plus its storage parameters):
//   {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
//    "MINIO_STORAGE_CONNECTION_URL": "host:port", "MINIO_STORAGE_ACCESS_KEY": A,
//    "MINIO_STORAGE_SECRET_KEY": S}
// Result: the size of the uploaded file.
const crypto = require('crypto');
const path = require('path');
const minio = require('minio'); // The same version as in ../cr-uploader-s3.

class Storage {
    constructor(address, accessKey, secretKey) {
        const [endPoint, port] = address.split(':');
        // With the region given, the client does not ask the server for it in every call.
        this.client = new minio.Client({ endPoint, port: Number(port), useSSL: false, accessKey, secretKey, region: 'us-east-1' });
    }

    async download(bucket, key) {
        const stream = await this.client.getObject(bucket, key);
        const chunks = [];
        for await (const chunk of stream) {
            chunks.push(chunk);
        }
        return Buffer.concat(chunks);
    }

    // One PUT, as in the Herac and Hydra versions (the client splits only objects over 64 MiB).
    async upload(bucket, key, data) {
        // SeBS's unique_name: <name>.<8 hex digits><extension>
        const { dir, name, ext } = path.parse(key);
        const unique = path.join(dir, name + '.' + crypto.randomBytes(4).toString('hex') + ext);
        await this.client.putObject(bucket, unique, data);
    }
}

async function uploader(event) {
    const { bucket, input, output } = event.bucket;
    const key = event.object.key;
    const storage = new Storage(event.MINIO_STORAGE_CONNECTION_URL, event.MINIO_STORAGE_ACCESS_KEY, event.MINIO_STORAGE_SECRET_KEY);

    const data = await storage.download(bucket, path.join(input, key));
    await storage.upload(bucket, path.join(output, key), data);
    return data.length;
}

// Errors are a normal answer, as in OpenWhisk: after an HTTP 500 the lambda manager would try again 10 times.
const handle = async (context, body) => {
    try {
        return { "result": await uploader(body) };
    } catch (err) {
        return { "error": err.name + ": " + err.message };
    }
};

module.exports = { handle };
