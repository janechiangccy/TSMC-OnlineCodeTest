# 產生「上雲部署 Phase 1」投影片，沿用 TSMC 範本的母片/配色/字型。
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

PRIMARY = RGBColor(0x37, 0x62, 0x8D)
ACCENT  = RGBColor(0xD4, 0x78, 0x27)
INK     = RGBColor(0x09, 0x09, 0x09)
WHITE   = RGBColor(0xFF, 0xFF, 0xFF)
DARK    = RGBColor(0x1E, 0x29, 0x3B)
LIGHT   = RGBColor(0xE2, 0xE8, 0xF0)
ZEBRA   = RGBColor(0xEF, 0xF3, 0xF8)
F  = "たづがね角ゴシック Info"
FB = "たづがね角ゴシック Info Bold"
FH = "たづがね角ゴシック Info Ultra-Bold"
MONO = "Menlo"

# 用空白簡報為基底（範本母片只有 placeholder、無 logo/背景圖），
# 以萃取到的配色/字型/版面手工重現 TSMC 風格，避免複製 64 頁造成 part 衝突。
prs = Presentation()
prs.slide_width = Emu(int(20 * 914400))
prs.slide_height = Emu(int(11.25 * 914400))
BLANK = prs.slide_layouts[6]

def tb(s, l, t, w, h):
    return s.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))

def settext(tf, text, size, color, font=F, bold=False, align=PP_ALIGN.LEFT):
    tf.word_wrap = True
    p = tf.paragraphs[0]; p.alignment = align
    r = p.add_run(); r.text = text
    r.font.name = font; r.font.size = Pt(size); r.font.bold = bold; r.font.color.rgb = color
    return p

def hline(s, l, t, w, color=PRIMARY, ph=2.5):
    ln = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Pt(ph))
    ln.fill.solid(); ln.fill.fore_color.rgb = color; ln.line.fill.background()
    ln.shadow.inherit = False

def pageno(s, n):
    settext(tb(s, 18.4, 10.5, 1.2, 0.4).text_frame, str(n), 14, RGBColor(0, 0, 0), font=MONO, align=PP_ALIGN.RIGHT)

def title(s, text):
    settext(tb(s, 1.0, 0.7, 18, 1.1).text_frame, text, 34, PRIMARY, font=FH, bold=True)
    hline(s, 1.0, 1.95, 18.0)

def page(n, title_text=None):
    s = prs.slides.add_slide(BLANK); pageno(s, n)
    if title_text:
        title(s, title_text)
    return s

def bullets(s, items, top=2.4, size=23, left=1.4, width=17.2):
    box = tb(s, left, top, width, 11.0 - top - 0.8); tf = box.text_frame; tf.word_wrap = True
    for i, (txt, color, bold, sub) in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r = p.add_run(); r.text = ("    – " if sub else "• ") + txt
        r.font.name = FB if bold else F; r.font.size = Pt(size - (3 if sub else 0))
        r.font.bold = bold; r.font.color.rgb = color
        p.space_after = Pt(12)

def table(s, data, top=2.4, left=1.0, width=18.0, height=None, fontsize=15, col_ratio=None):
    rows, cols = len(data), len(data[0])
    height = height or (10.6 - top)
    gf = s.shapes.add_table(rows, cols, Inches(left), Inches(top), Inches(width), Inches(height))
    t = gf.table
    if col_ratio:
        tot = sum(col_ratio)
        for ci, cr in enumerate(col_ratio):
            t.columns[ci].width = Inches(width * cr / tot)
    for ri, row in enumerate(data):
        for ci, val in enumerate(row):
            c = t.cell(ri, ci)
            c.margin_left = Inches(0.12); c.margin_right = Inches(0.12)
            c.margin_top = Inches(0.03); c.margin_bottom = Inches(0.03)
            if ri == 0:
                c.fill.solid(); c.fill.fore_color.rgb = PRIMARY
                settext(c.text_frame, val, fontsize + 1, WHITE, font=FB, bold=True)
            else:
                c.fill.solid(); c.fill.fore_color.rgb = ZEBRA if ri % 2 else WHITE
                col = PRIMARY if ci == 0 else INK
                settext(c.text_frame, val, fontsize, col, font=FB if ci == 0 else F, bold=(ci == 0))

def codebox(s, text, top=2.4, left=1.0, width=18.0, height=None, size=15):
    height = height or (10.6 - top)
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    box.fill.solid(); box.fill.fore_color.rgb = DARK; box.line.fill.background(); box.shadow.inherit = False
    tf = box.text_frame; tf.word_wrap = False
    tf.margin_left = Inches(0.35); tf.margin_top = Inches(0.25)
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r = p.add_run(); r.text = line or " "
        r.font.name = MONO; r.font.size = Pt(size); r.font.color.rgb = LIGHT
    return box

# ---------- 封面 ----------
s = prs.slides.add_slide(BLANK)
hline(s, 2.0, 2.7, 16.0, ph=3)
settext(tb(s, 2.0, 3.1, 16, 2.2).text_frame, "ONLINE CODE TEST", 78, PRIMARY, font=FH, bold=True)
settext(tb(s, 2.0, 5.5, 16, 1.0).text_frame, "從 docker-compose 到雲端 — Phase 1", 34, PRIMARY, font=FB, bold=True)
hline(s, 2.0, 6.9, 16.0, ph=3)
settext(tb(s, 2.0, 7.2, 16, 0.8).text_frame,
        "k3s on AWS　｜　Cloudflare Pages · ECR · S3 · GitHub Actions CD · Terraform", 22, INK)
settext(tb(s, 2.0, 8.3, 16, 0.6).text_frame,
        "清華大學 第二十三組　資應所 江靜怡、資安所 何穎宣", 22, ACCENT, font=FB, bold=True)
pageno(s, 1)

# ---------- 2. 總覽 ----------
s = page(2, "一句話總覽")
settext(tb(s, 1.4, 2.3, 17.2, 0.9).text_frame,
        "把同一套服務，從單機 docker-compose 搬上雲端 Kubernetes（k3s on EC2）。", 25, INK, font=FB, bold=True)
bullets(s, [
    ("前端 → Cloudflare Pages（全球 CDN + 免費 HTTPS）", INK, False, False),
    ("/api → Pages Function 反代 → EC2 上的 k3s", INK, False, False),
    ("image → ECR；提交原始碼 / 備份 → AWS S3", INK, False, False),
    ("push main → GitHub Actions 自動部署", INK, False, False),
    ("應用程式碼幾乎不動，改變的是「怎麼跑、怎麼上線、怎麼對外」", ACCENT, True, False),
], top=3.5)

# ---------- 3. 核心差異表 ----------
s = page(3, "核心差異：docker-compose vs 雲端")
table(s, [
    ["面向", "本地 docker-compose", "雲端 Phase 1（k3s on AWS）"],
    ["編排", "docker-compose", "Kubernetes（k3s 單節點 / EC2）"],
    ["服務單位", "container", "Pod / Deployment / StatefulSet"],
    ["對外入口", "nginx :80（同機）", "CF Pages + Pages Function → EC2 NodePort"],
    ["前端托管", "nginx 靜態", "Cloudflare Pages（*.pages.dev）"],
    ["Image 來源", "本機 docker build", "ECR（push / pull）"],
    ["資料庫", "pg container + volume", "pg StatefulSet + local-path PVC"],
    ["物件儲存", "MinIO container", "AWS S3"],
    ["設定 / 機密", ".env 檔", "k8s Secret"],
    ["部署方式", "docker compose up", "GitHub Actions CD（push 自動）"],
    ["HTTPS", "無（http://localhost）", "Cloudflare（Pages + Tunnel）"],
    ["備份 / IaC", "無", "CronJob pg_dump→S3 · Terraform"],
], top=2.3, fontsize=15, col_ratio=[2, 4.2, 5.5])

# ---------- 4. 本地架構 ----------
s = page(4, "本地架構（docker-compose）")
codebox(s, """browser -> nginx -> backend (FastAPI) --+-- pg (PostgreSQL)
                                       |
                                       +-- redis queue -> judge-worker -> docker run sandbox
                                       |
                                       +-- MinIO (object storage)""", top=2.4, height=4.0, size=18)
bullets(s, [
    ("全部跑在一台機器，一個 docker compose up 拉起所有服務", INK, False, False),
    ("對外靠 nginx；服務間用 compose 網路、以服務名互連", INK, False, False),
    ("開發時前端 /api 由 Vite dev proxy 轉給 backend", INK, False, False),
], top=6.8, size=22)

# ---------- 5. 雲端架構 ----------
s = page(5, "雲端架構（Phase 1 · k3s on AWS）")
codebox(s, """        GitHub Actions CD:  push main -> build -> SSH import to k3s -> rollout
                                          |
browser --HTTPS-->  Cloudflare Pages (*.pages.dev, frontend SPA)
                       |
                       +-- Pages Function (/api proxy) --HTTP-->  EC2 EIP:30080 (NodePort)
                                                                     |
   ===== k3s single node (EC2 / us-east-1) ==============================
     |  backend (FastAPI) --+-- pg (StatefulSet + local-path PVC)
     |                      +-- redis (queue)
     |                      +-- CronJob pg_dump  -->  AWS S3 (backup)
     |  cloudflared (Quick Tunnel, backend HTTPS entry: /health)
   =====================================================================
       backend image  <-  ECR          submission source  <->  AWS S3""", top=2.4, height=7.6, size=16)

# ---------- 6. 請求路徑差異 ----------
s = page(6, "關鍵差異：/api 請求怎麼到後端")
codebox(s, """Local (dev)    browser -> Vite dev proxy -> backend
               (proxy exists only in 'npm run dev')

Cloud          browser --HTTPS--> CF Pages --Pages Function proxy--> EC2 DNS:30080 -> backend""",
        top=2.4, height=3.0, size=17)
bullets(s, [
    ("npm run build 後 Vite proxy 消失 → 用 Pages Function 在雲端補回 proxy 角色", INK, False, False),
    ("瀏覽器只跟 *.pages.dev 同源 → 無 CORS", INK, False, False),
    ("CF Function 的 fetch 不能連裸 IP（error 1003）→ 改用 EC2 固定 public DNS（搭配固定 EIP）", ACCENT, True, False),
], top=5.8, size=22)

# ---------- 7. Trade-offs ----------
s = page(7, "Trade-offs（先求通、再求好）")
table(s, [
    ["取捨", "下一步"],
    ["反代段 HTTP 明文（裸 IP 1003 → 用 EC2 DNS）", "Named Tunnel → 全程 HTTPS"],
    ["NodePort 0.0.0.0/0 全開", "Named Tunnel 後關閉對外 port"],
    ["Quick Tunnel URL 會變", "Named Tunnel / ALB + ACM"],
    ["static SSH key 部署 · STS 憑證手動刷新", "GH OIDC · IRSA（Phase 2.5）"],
    ["pg in-cluster · k3s 單節點 · 無 HPA", "EKS 多節點 · EBS/RDS · HPA（Phase 2–3）"],
], top=2.4, fontsize=18, col_ratio=[5.5, 4.5], height=5.5)
settext(tb(s, 1.4, 8.4, 17, 0.6).text_frame,
        "每個 shortcut 都標明原因與下一步，而非隱藏", 20, ACCENT, font=FB, bold=True)

# ---------- 8. 小結 ----------
s = page(8, "小結")
bullets(s, [
    ("同一套程式，從 docker-compose 搬上 k3s on AWS", INK, False, False),
    ("差異集中在 編排、對外入口、image / 儲存、部署、TLS", INK, False, False),
    ("用 Cloudflare Pages + Pages Function 解決前端上雲與 /api 反代", INK, False, False),
    ("取捨透明、roadmap 清楚（Named Tunnel → EKS → IRSA）", INK, False, False),
    ("Phase 1：可公開存取 · 自動部署 · 有備份的雲端版本 ✅", ACCENT, True, False),
], top=2.8, size=24)

out = "docs/slides-cloud-migration-tsmc.pptx"
prs.save(out)
print("已存:", out, "頁數:", len(prs.slides._sldIdLst))
