export async function onRequest(context) {
  const url = new URL(context.request.url);
  const targetUrl = `https://pitlane-ai-backend.yashawachar101.workers.dev${url.pathname}${url.search}`;

  const init = {
    method: context.request.method,
    headers: { "Content-Type": "application/json" },
  };
  if (context.request.method !== "GET" && context.request.method !== "HEAD") {
    init.body = await context.request.text();
  }

  return fetch(targetUrl, init);
}
