//! The uploader guest (../uploader) with its input and output in object storage: one GET, one PUT, no
//! computation. hl-eval's eval_runtime/guests/uploader-sebs with one change: the input is an S3 object
//! too (SeBS's 120.uploader, and hl-eval, download it from a URL).
//!
//! Request: {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K}}
//! Storage: download = fs::read("s3get!<bucket>!<IN>/<K>")
//!          upload   = fs::write("s3put!<bucket>!<OUT>/<K>")  (sent at close; the host names the object
//!                     as SeBS's unique_name: <stem>.<8 hex><ext>)
//! Result: the uploaded size in bytes; 1 for a bad request, 2 for a failed download, 3 for a failed
//! upload. The guest cannot see a failed PUT; the host reports it after the call.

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
struct UploaderInput {
    bucket: Bucket,
    object: Object,
}

const ERR_INVALID_JSON: i32 = 1;
const ERR_DOWNLOAD: i32 = 2;
const ERR_UPLOAD: i32 = 3;

/// SeBS's storage calls over the hosts' S3 client.
mod storage {
    use std::fs;
    use std::io;

    /// download: the whole object.
    pub fn download(bucket: &str, key: &str) -> io::Result<Vec<u8>> {
        fs::read(format!("s3get!{bucket}!{key}"))
    }

    /// upload (fput_object): `data` under `key` (the host adds SeBS's unique suffix).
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

fn run_uploader(input: &UploaderInput) -> i32 {
    let bucket = &input.bucket.bucket;
    let key = &input.object.key;

    // download
    let data = storage::download(bucket, &join(&input.bucket.input, key)).unwrap_or_default();
    if data.is_empty() {
        eprintln!("Failed to download input.");
        return ERR_DOWNLOAD;
    }

    // upload
    match storage::upload(bucket, &join(&input.bucket.output, key), &data) {
        Ok(_) => data.len() as i32,
        Err(e) => {
            eprintln!("Failed to upload: {}", e);
            ERR_UPLOAD
        }
    }
}

#[no_mangle]
pub extern "C" fn run(input_json: *const i8) -> i32 {
    let input_str = unsafe {
        match CStr::from_ptr(input_json).to_str() {
            Ok(s) => s,
            Err(_) => return ERR_INVALID_JSON,
        }
    };

    let input: UploaderInput = match serde_json::from_str(input_str) {
        Ok(i) => i,
        Err(_) => return ERR_INVALID_JSON,
    };

    let result = run_uploader(&input);
    if result > ERR_UPLOAD {
        println!("Success: Upload completed.");
    } else {
        eprintln!("Error: Upload failed with code {}.", result);
    }

    result
}
