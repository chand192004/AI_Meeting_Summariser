const http = require("http");
const fs = require("fs");
const path = require("path");

const port = Number(process.env.PORT || 3000);
const host = process.env.HOST || "0.0.0.0";
const root = path.resolve(__dirname, "build");

const mimeTypes = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".ico": "image/x-icon",
  ".jpeg": "image/jpeg",
  ".jpg": "image/jpeg",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".map": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
};

function sendFile(res, filePath) {
  fs.readFile(filePath, (error, data) => {
    if (error) {
      res.statusCode = 404;
      res.end("Not found");
      return;
    }

    const extension = path.extname(filePath).toLowerCase();
    res.setHeader("Content-Type", mimeTypes[extension] || "application/octet-stream");
    res.end(data);
  });
}

const server = http.createServer((req, res) => {
  const requestPath = decodeURIComponent((req.url || "/").split("?")[0] || "/");
  const normalizedPath = requestPath === "/" ? "/index.html" : requestPath;
  const requestedFile = path.resolve(root, `.${normalizedPath}`);

  if (!requestedFile.startsWith(root)) {
    res.statusCode = 403;
    res.end("Forbidden");
    return;
  }

  fs.stat(requestedFile, (error, stats) => {
    if (!error && stats.isFile()) {
      sendFile(res, requestedFile);
      return;
    }

    sendFile(res, path.join(root, "index.html"));
  });
});

server.listen(port, host, () => {
  console.log(`Static frontend available at http://${host}:${port}`);
});
