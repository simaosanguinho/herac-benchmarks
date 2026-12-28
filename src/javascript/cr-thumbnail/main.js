const sharp = require('sharp');
const fs = require('fs');
const http = require('http');
const { pipeline } = require('stream');

// Resolves when the thumbnail is written.
function thumbnail(input_url) {
    let iname = "img-thumbnail.png";
    return new Promise((resolve, reject) => {
        http.get(input_url, (response) => {
            if (response.statusCode !== 200) {
                response.resume();
                return reject(new Error("HTTP " + response.statusCode));
            }
            pipeline(response, sharp().resize(100, 100).png(), fs.createWriteStream(iname),
                (err) => err ? reject(err) : resolve(iname));
        }).on("error", reject);
    });
}

async function main(args) {
    try {
        return { "result": await thumbnail(args['url']) };
    }
    catch(err) {
        return { "error": err.name + ": " + err.message };
    }
}

exports.main = main;
