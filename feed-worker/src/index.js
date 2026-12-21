// Сводка SVR store для настольной коробочки.
// PUT  /feed  — бот кладёт свежую сводку (заголовок Authorization: Bearer <FEED_PUSH_TOKEN>).
// GET  /feed  — коробочка читает сводку (Authorization: Bearer <токен устройства из DEVICE_TOKENS>).
// Ключей Ozon и Telegram здесь нет: только готовые цифры, без данных покупателей.
// Отозвать устройство — убрать его токен из секрета DEVICE_TOKENS и задеплоить заново.

const MAX_BODY = 16 * 1024;

function bearer(req) {
  const h = req.headers.get("authorization") || "";
  return h.startsWith("Bearer ") ? h.slice(7).trim() : "";
}

// сравнение без утечки по времени
async function same(a, b) {
  if (!a || !b) return false;
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([crypto.subtle.digest("SHA-256", enc.encode(a)), crypto.subtle.digest("SHA-256", enc.encode(b))]);
  return crypto.subtle.timingSafeEqual(x, y);
}

async function anyOf(tok, list) {
  let ok = false;
  for (const t of (list || "").split(",").map((s) => s.trim()).filter(Boolean)) ok = (await same(tok, t)) || ok;
  return ok;
}

const json = (obj, status = 200) =>
  new Response(typeof obj === "string" ? obj : JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" },
  });

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname !== "/feed") return json({ error: "not found" }, 404);
    const tok = bearer(req);

    if (req.method === "PUT") {
      if (!(await same(tok, env.FEED_PUSH_TOKEN))) return json({ error: "forbidden" }, 403);
      const len = Number(req.headers.get("content-length") || 0);
      if (len > MAX_BODY) return json({ error: "too large" }, 413);
      const body = await req.text();
      if (body.length > MAX_BODY) return json({ error: "too large" }, 413);
      let data;
      try { data = JSON.parse(body); } catch { return json({ error: "bad json" }, 400); }
      if (typeof data !== "object" || data === null || data.v !== 1) return json({ error: "bad format" }, 400);
      data.received = Math.floor(Date.now() / 1000);
      await env.KV.put("feed", JSON.stringify(data));
      return json({ ok: true });
    }

    if (req.method === "GET") {
      if (!(await anyOf(tok, env.DEVICE_TOKENS))) return json({ error: "forbidden" }, 403);
      const feed = await env.KV.get("feed");
      return feed ? json(feed) : json({ error: "no data yet" }, 503);
    }

    return json({ error: "method not allowed" }, 405);
  },
};
