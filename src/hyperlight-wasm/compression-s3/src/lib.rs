//! The compression guest (compression/guest/src/lib.rs) with SeBS-style I/O, kept as close to the old
//! guest as possible: the input file comes from object storage (one GET, SeBS's download) and the
//! compressed bytes go back to it (one PUT, SeBS's upload). SeBS's 311.compression downloads a whole
//! directory and uploads a .zip of it; here one object (the old input, video.mp4) and one zstd frame
//! (the old compressor, level 9, unchanged), uploaded as <output>/<key>.zst.
//!
//! Request: {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K},
//!           "input_size": N}   (input_size: the old guest's output buffer size)
//! Storage: download = fs::read("s3get!<bucket>!<IN>/<K>")
//!          upload   = fs::write("s3put!<bucket>!<OUT>/<K>.zst")  (multipart over 5 MiB, as minio-py)
//! Result: the compressed size (the old guest's result); 1 for a bad request, 2 for a failed download,
//! 3 for a failed compression, 4 for a failed upload.

use serde::Deserialize;
use std::ffi::CStr;

#[derive(Deserialize)]
struct Bucket {
    bucket: String,
    input: String,
    output: String,
}

#[derive(Deserialize)]
struct Object {
    key: String,
}

#[derive(Deserialize)]
struct CompressionInput {
    bucket: Bucket,
    object: Object,
    input_size: Option<usize>,
}

/// SeBS's storage calls over the hosts' S3 client.
mod storage {
    use std::fs;
    use std::io;

    /// download (fget_object): the whole object.
    pub fn download(bucket: &str, key: &str) -> io::Result<Vec<u8>> {
        fs::read(format!("s3get!{bucket}!{key}"))
    }

    /// upload (put_object): `data` under `key` (the host adds SeBS's unique suffix).
    pub fn upload(bucket: &str, key: &str, data: &[u8]) -> io::Result<()> {
        fs::write(format!("s3put!{bucket}!{key}"), data)
    }
}

/// os.path.join of a prefix and a key.
fn join(prefix: &str, key: &str) -> String {
    if prefix.is_empty() {
        key.to_string()
    } else {
        format!("{}/{key}", prefix.trim_end_matches('/'))
    }
}

const ERR_INVALID_JSON: u32 = 1;
const ERR_DOWNLOAD: u32 = 2;
const ERR_COMPRESS: u32 = 3;
const ERR_UPLOAD: u32 = 4;

fn compress(data: &[u8], out_buf: &mut [u8]) -> usize {
    match zstd::bulk::compress_to_buffer(data, out_buf, 9) {
        Ok(size) => size,
        Err(_) => 0,
    }
}

#[no_mangle]
pub extern "C" fn run(input_json: *const i8) -> u32 {
    let input_str = unsafe {
        match CStr::from_ptr(input_json).to_str() {
            Ok(s) => s,
            Err(_) => return ERR_INVALID_JSON,
        }
    };

    let input: CompressionInput = match serde_json::from_str(input_str) {
        Ok(i) => i,
        Err(_) => return ERR_INVALID_JSON,
    };

    let input_size = input.input_size.unwrap_or(2 * 1024 * 1024);
    let bucket = &input.bucket.bucket;
    let key = &input.object.key;

    let data = match storage::download(bucket, &join(&input.bucket.input, key)) {
        Ok(d) if !d.is_empty() => d,
        _ => {
            eprintln!("Failed to download input.");
            return ERR_DOWNLOAD;
        }
    };

    let mut compressed_buf = vec![0u8; input_size];
    let compressed_size = compress(&data, &mut compressed_buf);
    if compressed_size == 0 {
        eprintln!("Compression failed");
        return ERR_COMPRESS;
    }

    let out_key = join(&input.bucket.output, &format!("{key}.zst"));
    if storage::upload(bucket, &out_key, &compressed_buf[..compressed_size]).is_err() {
        return ERR_UPLOAD;
    }

    compressed_size as u32
}
