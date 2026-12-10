// Static server for a build/ directory on a fixed port. CI only.
import http from "node:http";
import { createReadStream, existsSync, statSync } from "node:fs";
import path from "node:path";

const dir = path.resolve(process.argv[2], "build");
const port = Number(process.argv[3]);
const types = {
	".js": "text/javascript",
	".css": "text/css",
	".html": "text/html",
	".json": "application/json",
	".svg": "image/svg+xml",
	".png": "image/png",
	".ico": "image/x-icon",
	".woff": "font/woff",
	".woff2": "font/woff2",
	".webmanifest": "application/manifest+json",
	".map": "application/json",
	".gif": "image/gif",
	".jpg": "image/jpeg",
	".gz": "application/gzip",
};
http
	.createServer((req, res) => {
		const { pathname } = new URL(req.url, "http://x");
		if (pathname === "/sw.js") {
			res.writeHead(404);
			res.end();
			return;
		}
		let file = path.resolve(dir, `.${decodeURIComponent(pathname)}`);
		if (!file.startsWith(dir) || !existsSync(file) || statSync(file).isDirectory()) {
			file = path.join(dir, "index.html");
		}
		res.writeHead(200, {
			"Content-Type": types[path.extname(file)] ?? "application/octet-stream",
			"Cache-Control": "no-cache",
		});
		createReadStream(file).pipe(res);
	})
	.listen(port, "127.0.0.1", () => console.log(`serving ${dir} on ${port}`));
