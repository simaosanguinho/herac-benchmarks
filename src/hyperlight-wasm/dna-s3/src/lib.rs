//! The dna guest (dna/guest/src/lib.rs) with SeBS's I/O: the request is the event of SeBS's
//! 504.dna-visualisation/input.py, the FASTA is read from object storage and the squiggle's JSON written
//! back through SeBS's storage calls (benchmarks/wrappers/local/python/storage.py download /
//! upload_stream), served by the hosts' S3 client (common/host_io.rs). The transform and its JSON are
//! the old guest's, unchanged (serde's {"x":[..],"y":[..]}, not SeBS's json.dumps of a tuple: same
//! work, different bytes).
//!
//! Request: {"bucket": {"bucket": B, "input": IN, "output": OUT}, "object": {"key": K}}
//! Storage: download      = fs::read("s3get!<bucket>!<IN>/<K>")   (GetObject, the whole object)
//!          upload_stream = fs::write("s3put!<bucket>!<OUT>/<K>")  (at close: multipart over 5 MiB, as
//!                          minio-py; the host names the object as SeBS's unique_name)
//! Result: the bytes uploaded (the JSON's length, the old guest's result); 2 for a bad request, 3 for
//! a failed download, 4 for a failed transform, 5 for a failed upload. A failed PUT is not seen here
//! (the runtimes' fd_close always answers 0): the host prints it.

use serde::{Deserialize, Serialize};
use std::ffi::CStr;
use std::io::Cursor;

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
struct DnaInput {
    bucket: Bucket,
    object: Object,
}

/// SeBS's storage calls over the hosts' S3 client.
mod storage {
    use std::fs;
    use std::io;

    /// download (fget_object): the whole object.
    pub fn download(bucket: &str, key: &str) -> io::Result<Vec<u8>> {
        fs::read(format!("s3get!{bucket}!{key}"))
    }

    /// upload_stream (put_object): `data` under `key` (the host adds SeBS's unique suffix).
    pub fn upload_stream(bucket: &str, key: &str, data: &[u8]) -> io::Result<()> {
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

#[derive(Serialize)]
struct SquiggleOutput {
    x: Vec<f64>,
    y: Vec<f64>,
}

// --- Business Logic: Full squiggle 2D coordinate transform ---
fn squiggle_transform(fasta_data: &[u8], out_buf: &mut [u8]) -> usize {
    let fasta_str = std::str::from_utf8(fasta_data).unwrap_or("");

    let estimated_capacity = fasta_str.len() * 2;
    let mut x_coords = Vec::with_capacity(estimated_capacity);
    let mut y_coords = Vec::with_capacity(estimated_capacity);

    let mut cur_x = 0.0;
    let mut cur_y = 0.0;

    x_coords.push(cur_x);
    y_coords.push(cur_y);

    for line in fasta_str.lines() {
        if line.starts_with('>') { continue; }
        for b in line.bytes() {
            match b {
                b'A' | b'a' => {
                    x_coords.push(cur_x + 0.5); y_coords.push(cur_y + 0.5);
                    cur_x += 1.0;
                    x_coords.push(cur_x);       y_coords.push(cur_y);
                }
                b'C' | b'c' => {
                    x_coords.push(cur_x + 0.5); y_coords.push(cur_y - 0.5);
                    cur_x += 1.0;
                    x_coords.push(cur_x);       y_coords.push(cur_y);
                }
                b'G' | b'g' => {
                    x_coords.push(cur_x + 0.5); y_coords.push(cur_y + 0.5);
                    cur_x += 1.0;               cur_y += 1.0;
                    x_coords.push(cur_x);       y_coords.push(cur_y);
                }
                b'T' | b't' | b'U' | b'u' => {
                    x_coords.push(cur_x + 0.5); y_coords.push(cur_y - 0.5);
                    cur_x += 1.0;               cur_y -= 1.0;
                    x_coords.push(cur_x);       y_coords.push(cur_y);
                }
                _ => {}
            }
        }
    }

    let result = SquiggleOutput { x: x_coords, y: y_coords };
    let mut cursor = Cursor::new(out_buf);
    match serde_json::to_writer(&mut cursor, &result) {
        Ok(_) => cursor.position() as usize,
        Err(_) => 0,
    }
}

const MAX_JSON_SIZE: usize = 158 * 1024 * 1024;

// --- Error codes ---
const ERR_INVALID_JSON_INPUT: u32 = 2;
const ERR_FILE_READ: u32 = 3;
const ERR_TRANSFORM: u32 = 4;
const ERR_UPLOAD: u32 = 5;

// --- Main Handler ---
#[no_mangle]
pub extern "C" fn run(input_json: *const i8) -> u32 {
    let input_str = unsafe {
        CStr::from_ptr(input_json).to_str().unwrap_or("")
    };

    let input: DnaInput = match serde_json::from_str(input_str) {
        Ok(i) => i,
        Err(_) => return ERR_INVALID_JSON_INPUT,
    };

    // download (SeBS: client.download(bucket, os.path.join(input_prefix, key), download_path))
    let bucket = &input.bucket.bucket;
    let key = &input.object.key;
    let file_data = match storage::download(bucket, &join(&input.bucket.input, key)) {
        Ok(data) => data,
        Err(_) => return ERR_FILE_READ,
    };

    let mut json_buf = vec![0u8; MAX_JSON_SIZE];
    let bytes_written = squiggle_transform(&file_data, &mut json_buf);

    if bytes_written == 0 {
        return ERR_TRANSFORM;
    }

    // upload (SeBS: client.upload_stream(bucket, os.path.join(output_prefix, key), json bytes))
    if storage::upload_stream(bucket, &join(&input.bucket.output, key), &json_buf[..bytes_written]).is_err() {
        return ERR_UPLOAD;
    }

    bytes_written as u32
}