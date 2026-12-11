const archiveUrl =
  "https://github.com/Loungechill/autorusfeed/releases/latest/download/autorus-direct.xml.gz";

export default {
  async fetch(request) {
    const { pathname } = new URL(request.url);
    const serveXml = pathname === "/autorus-direct.xml";
    if (!serveXml && !["/", "/autorus-direct.xml.gz"].includes(pathname)) {
      return new Response("Not found", { status: 404 });
    }
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response("Method not allowed", {
        status: 405,
        headers: { Allow: "GET, HEAD" },
      });
    }

    const archive = await fetch(archiveUrl, {
      method: request.method,
      redirect: "follow",
    });
    if (!archive.ok) {
      return new Response("The feed archive is temporarily unavailable", {
        status: 503,
      });
    }

    const headers = new Headers({
      "Content-Type": serveXml ? "application/xml; charset=utf-8" : "application/gzip",
      "Cache-Control": "public, max-age=900",
    });
    const metadata = serveXml
      ? ["last-modified"]
      : ["content-length", "last-modified", "etag"];
    for (const name of metadata) {
      const value = archive.headers.get(name);
      if (value) headers.set(name, value);
    }

    let body = archive.body;
    if (serveXml && body) {
      body = body.pipeThrough(new DecompressionStream("gzip"));
    }
    return new Response(body, { headers });
  },
};
