const sharp = require('sharp');
const fs = require('fs');
const http = require('http');
const { pipeline } = require('stream');

// Resolves when the thumbnail is written.
function thumbnail(input_url) {
  let iname = "img-" + (Math.random()).toString().substring(10) + ".png";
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

const handle = async (context, body) => {
  try {
    return { "result": await thumbnail(body["url"]) };
  }
  catch(err) {
    return { "error": err.name + ": " + err.message };
  }
}

// Export the function
module.exports = { handle };
