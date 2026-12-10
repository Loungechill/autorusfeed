const archiveUrl =
  "https://github.com/Loungechill/autorusfeed/releases/latest/download/autorus-direct.xml.gz";

export default {
  async fetch(request) {
    const { pathname } = new URL(request.url);
    if (!["/", "/autorus-direct.xml.gz"].includes(pathname)) {
      return new Response("Not found", { status: 404 });
    }
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response("Method not allowed", {
        status: 405,
        headers: { Allow: "GET, HEAD" },
      });
    }
    const archive = await fetch(archiveUrl, { method: request.method, redirect: "follow" });
    if (!archive.ok) {
      return new Response("The feed archive is temporarily unavailable", { status: 503 });
    }
    const headers = new Headers({
      "Content-Type": "application/gzip",
      "Cache-Control": "public, max-age=900",
    });
    for (const name of ["content-length", "last-modified", "etag"]) {
      const value = archive.headers.get(name);
      if (value) headers.set(name, value);
    }
    return new Response(archive.body, { headers });
  },
};
