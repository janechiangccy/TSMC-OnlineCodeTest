// Cloudflare Pages Function — 反向代理所有 /api/* 請求到後端。
//
// 為什麼需要它：CF Pages 是純靜態主機，打包後就沒有 Vite dev proxy 了。
// 這支 Function 跑在 Cloudflare 邊緣的「伺服器端」，扮演雲端版的 proxy：
//   - 瀏覽器只跟 https://<站>.pages.dev 同源溝通 → 不會有 CORS 問題
//   - 伺服器端 fetch 不受瀏覽器 mixed-content 限制 → 可用 HTTP 連固定 EIP 的 NodePort
//
// 後端網址放在 Cloudflare 後台的環境變數 BACKEND_URL，不寫死在程式裡，
// 換後端時只要改後台變數、不用重新 build 前端。
//   例：BACKEND_URL = http://100.51.187.227:30080
export async function onRequest(context) {
  const { request, env } = context

  const backend = env.BACKEND_URL
  if (!backend) {
    return new Response('BACKEND_URL 環境變數尚未設定', { status: 500 })
  }

  const url = new URL(request.url)
  // 原樣保留路徑（含 /api 前綴）與 query string 一起轉發，後端才不會 404。
  const target = backend.replace(/\/$/, '') + url.pathname + url.search

  // 用原請求的 method / headers / body 建立指向後端的新請求，一次複製全部。
  const proxied = new Request(target, request)
  return fetch(proxied)
}
