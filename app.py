# app.py
from dotenv import load_dotenv
from flask import Flask, render_template_string, request, redirect, url_for, session, jsonify
import sqlite3
import requests
import html
import os
import google.generativeai as genai
# improved langdetect imports
from langdetect import detect, detect_langs, LangDetectException

app = Flask(__name__)
app.secret_key = "chanakya_secret"

# ==== GEMINI API KEY: preferred from environment for safety ====
# Set environment variable GEMINI_API_KEY or replace below (not recommended)
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_API_KEY)

# ---- language setup ----
LANG_LABELS = {
    "en": "English", "hi": "हिन्दी", "te": "తెలుగు", "bn": "বাংলা", "mr": "मराठी"
}

# ---- translate helper (Google endpoint) ----
_cache = {}


def gtranslate(text, target="en"):
    key = (text, target)
    if key in _cache:
        return _cache[key]
    if target == "en":
        _cache[key] = text
        return text
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto",
                    "tl": target, "dt": "t", "q": text},
            timeout=6)
        result = r.json()[0][0][0]
    except Exception:
        result = text
    _cache[key] = result
    return result


# ---- CSS ----
STYLE = """
<style>
body{
  font-family:'Segoe UI',sans-serif;background:linear-gradient(135deg,#e3fdf5,#ffe6fa);
  margin:0;padding:0;display:flex;flex-direction:column;align-items:center;min-height:100vh;
}
.header{text-align:center;margin-top:30px;}
h1{color:#128c7e;font-size:2.4em;margin-bottom:4px;}
.subtitle{color:#555;font-size:1em;margin-top:0;}
.lang-bar{text-align:center;margin:20px;}
.lang-btn{
  background:#fff;border:2px solid #128c7e;color:#128c7e;border-radius:20px;
  padding:6px 14px;margin:3px;font-weight:600;cursor:pointer;transition:all .2s ease;
}
.lang-btn:hover{background:#128c7e;color:white;}
.card{
  background:white;padding:25px 40px;border-radius:16px;
  box-shadow:0 6px 18px rgba(0,0,0,0.1);width:360px;text-align:center;margin-top:20px;
}
input,select{
  width:100%;padding:10px;margin:8px 0;border:1px solid #ccc;border-radius:8px;font-size:14px;
}
button{
  background:#128c7e;color:white;border:none;padding:10px 15px;border-radius:8px;
  font-size:15px;cursor:pointer;transition:0.3s;
}
button:hover{background:#0f7a6e;}
.grid{
  display:flex;flex-wrap:wrap;justify-content:center;gap:20px;margin:40px auto;max-width:1000px;
}
.cat-card{
  background:white;border-radius:14px;padding:25px;width:200px;height:120px;
  box-shadow:0 6px 18px rgba(0,0,0,0.08);display:flex;align-items:center;justify-content:center;
  font-weight:600;color:#128c7e;transition:all .3s;cursor:pointer;font-size:1.1em;text-align:center;
}
.cat-card:hover{transform:translateY(-4px) scale(1.03);background:#eafff8;}
.scheme{
  background:white;margin:15px;padding:18px;border-radius:12px;
  box-shadow:0 4px 12px rgba(0,0,0,0.06);width:80%;max-width:800px;
}
.scheme h3{color:#128c7e;margin-bottom:6px;}
.chatbot-btn{
  position:fixed;bottom:25px;right:25px;background:#128c7e;color:white;
  border:none;border-radius:50%;width:60px;height:60px;font-size:28px;
  cursor:pointer;box-shadow:0 4px 10px rgba(0,0,0,0.3);z-index:999;
}
.chat-window{
  position:fixed;bottom:100px;right:25px;width:350px;max-height:500px;
  background:white;border-radius:12px;box-shadow:0 4px 14px rgba(0,0,0,0.2);
  display:none;flex-direction:column;overflow:hidden;z-index:999;
}
.chat-header{
  background:#128c7e;color:white;padding:10px;text-align:center;font-weight:600;
}
.chat-body{
  flex:1;padding:10px;overflow-y:auto;font-size:14px;background:#f8fffd;
}
.chat-msg{
  margin:8px 0;padding:8px;border-radius:8px;max-width:85%;
}
.chat-msg.user{background:#e6fff9;align-self:flex-end;}
.chat-msg.bot{background:#f1f6f5;align-self:flex-start;}
.chat-input{
  display:flex;border-top:1px solid #eee;padding:8px;
}
.chat-input input{
  flex:1;padding:8px;border:1px solid #ddd;border-radius:8px;margin-right:8px;
}
.chat-input button{
  background:#128c7e;color:white;border:none;padding:8px 12px;border-radius:8px;cursor:pointer;
}
</style>
"""

# -------------------------
# Load scheme documents from /schemes folder
# -------------------------


def load_scheme_documents(folder_path="schemes"):
    all_text = ""
    if not os.path.exists(folder_path):
        # if folder missing, return empty context but don't crash
        return ""
    try:
        for filename in os.listdir(folder_path):
            if filename.lower().endswith(".txt"):
                path = os.path.join(folder_path, filename)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        content = f.read().strip()
                        if content:
                            all_text += f"\n\n--- {filename} ---\n" + content
                except Exception:
                    # skip files we can't read
                    continue
        return all_text.strip()
    except Exception:
        return ""


DOCUMENT_CONTEXT = load_scheme_documents()

# ---- DB Helpers ----


def get_categories():
    conn = sqlite3.connect("chanakya.db")
    cur = conn.cursor()
    cur.execute(
        "SELECT DISTINCT schemeCategory FROM schemes WHERE schemeCategory!='' AND schemeCategory IS NOT NULL")
    cats = [r[0] for r in cur.fetchall()]
    conn.close()
    return cats


def search_schemes(keyword, limit=5):
    conn = sqlite3.connect("chanakya.db")
    cur = conn.cursor()
    q = f"%{keyword.lower()}%"
    cur.execute("""SELECT scheme_name, benefits, eligibility 
                   FROM schemes 
                   WHERE lower(scheme_name) LIKE ? OR lower(benefits) LIKE ? 
                   OR lower(eligibility) LIKE ?
                   LIMIT ?""", (q, q, q, limit))
    rows = cur.fetchall()
    conn.close()
    return rows

# ---- Routes ----


@app.route("/", methods=["GET", "POST"])
def login():
    lang = request.args.get("lang", "en")
    if request.method == "POST":
        session["profile"] = {
            "name": request.form["name"],
            "caste": request.form["caste"],
            "age": request.form["age"],
            "gender": request.form["gender"],
            "location": request.form["location"]
        }
        return redirect(url_for("categories", lang=lang))

    def trans(t): return gtranslate(t, lang)
    html_content = f"""{STYLE}
    <div class='header'>
      <h1>{trans("CHANAKYA")}</h1>
      <p class='subtitle'>{trans("Your AI Companion for Government Schemes")}</p>
      <div class='lang-bar'>
        {''.join([f"<a href='/?lang={l}'><button class='lang-btn'>{lbl}</button></a>" for l, lbl in LANG_LABELS.items()])}
      </div>
    </div>
    <div class='card'>
      <form method='post'>
        <input name='name' placeholder='{trans("Full Name")}' required>
        <input name='caste' placeholder='{trans("Caste")}' required>
        <input name='age' placeholder='{trans("Age")}' required>
        <select name='gender'>
          <option>{trans("Gender")}</option>
          <option>{trans("Male")}</option>
          <option>{trans("Female")}</option>
        </select>
        <input name='location' placeholder='{trans("Location")}' required>
        <button type='submit'>{trans("Submit")}</button>
      </form>
    </div>
    """ + CHAT_WIDGET()
    return html_content


@app.route("/categories")
def categories():
    lang = request.args.get("lang", "en")
    cats = get_categories()
    def trans(t): return gtranslate(t, lang)
    # IMPORTANT: include lang in the href so next page receives desired language immediately
    cards = "".join(
        [f"<a href='/schemes?cat={html.escape(c)}&lang={lang}' style='text-decoration:none;'><div class='cat-card'>{html.escape(gtranslate(c, lang))}</div></a>" for c in cats])
    html_content = f"""{STYLE}
    <div class='header'>
      <h1>{trans("Choose a Category")}</h1>
      <div class='lang-bar'>
        {''.join([f"<a href='/categories?lang={l}'><button class='lang-btn'>{lbl}</button></a>" for l, lbl in LANG_LABELS.items()])}
      </div>
    </div>
    <div class='grid'>{cards}</div>""" + CHAT_WIDGET()
    return html_content


@app.route("/schemes")
def schemes():
    # Respect explicit lang from query param first; fallback to session
    lang = request.args.get("lang")
    if lang and lang in LANG_LABELS:
        session["lang"] = lang
    else:
        lang = session.get("lang", "en")

    # get category key from query
    cat = request.args.get("cat", "")
    profile = session.get("profile", {})

    # helper that translates with fallback
    def trans(t):
        try:
            return gtranslate(t, lang)
        except Exception:
            return t

    # fetch rows from DB (increase limit if you want more)
    rows = search_schemes(cat, 50)

    # Server-translate every piece of DB content so page is fully localized on first paint
    translated_cards = []
    for r in rows:
        name_en = r[0] or ""
        benefits_en = r[1] or ""
        eligibility_en = r[2] or ""

        # translate each field (uses your cache)
        name_tr = trans(name_en)
        benefits_tr = trans(benefits_en)
        eligibility_tr = trans(eligibility_en)

        card_html = (
            f"<div class='scheme'>"
            f"<h3>{html.escape(name_tr)}</h3>"
            f"<p><b>{html.escape(trans('Benefits'))}:</b> {html.escape(benefits_tr)}</p>"
            f"<p><b>{html.escape(trans('Eligibility'))}:</b> {html.escape(eligibility_tr)}</p>"
            f"</div>"
        )
        translated_cards.append(card_html)

    rows_html = "".join(translated_cards)

    # if no results show translated fallback
    if not rows_html:
        rows_html = f"<div class='card'>{trans('No schemes found.')}</div>"

    # include language buttons here so the schemes page has the same lang tabs on top
    lang_buttons = "".join(
        [f"<a href='/schemes?cat={html.escape(cat)}&lang={l}'><button class='lang-btn'>{lbl}</button></a>" for l, lbl in LANG_LABELS.items()])

    # page title uses translated category + translated "Schemes"
    cat_tr = trans(cat) if cat else ""
    page_title = f"{html.escape(cat_tr)} {trans('Schemes')}" if cat else trans(
        "Schemes")

    html_content = f"""{STYLE}
    <div class='header'>
      <h1>{page_title}</h1>
      <div class='lang-bar'>
        {lang_buttons}
      </div>
    </div>
    <div>{rows_html}</div>
    """ + CHAT_WIDGET()
    return html_content

# ---- Chat Route ----


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    user_query = data.get("message", "").strip()

    # ---- smarter language detection with fallbacks ----
    _greetings = {"hi", "hello", "hey", "hii", "namaste",
                  "vanakkam", "hola", "bonjour", "hey!", "hi!"}

    def detect_user_language(text):
        # if empty or tiny: prefer session UI language
        if not text or len(text.strip()) <= 3:
            return session.get("lang", "en")

        txt = text.strip().lower()
        # treat single-word greetings as session language (prevents wrong guesses for "hi")
        if txt in _greetings:
            return session.get("lang", "en")

        # try probabilistic detection — only trust if confidence is high
        try:
            langs = detect_langs(txt)
            if langs:
                top = langs[0]
                prob = getattr(top, "prob", 0)
                lang_code = getattr(top, "lang", None)
                if prob >= 0.60 and lang_code:
                    return lang_code
        except LangDetectException:
            pass
        except Exception:
            pass

        # fallback to session language
        return session.get("lang", "en")

    try:
        user_lang = detect_user_language(user_query)
    except Exception:
        user_lang = session.get("lang", "en")

    # search DB for matches (same behavior as before)
    matches = search_schemes(user_query, limit=10)
    db_context = "\n".join(
        [f"{m[0]} - Benefits: {m[1]}, Eligibility: {m[2]}" for m in matches]
    ) or "No matching schemes found in the database."

    # include scheme documents context (if any)
    doc_context = DOCUMENT_CONTEXT or "No scheme documents available."

    # prepare combined prompt for Gemini - instruct to respond in user's language
    prompt = f"""
You are Chanakya, an assistant that helps Indian citizens understand government welfare schemes.

Use the following information to answer clearly, simply, and in the same language as the user's question.

The user has asked their question in **{user_lang}**, so respond ONLY in **{user_lang}**, using natural expressions in that language. Do not switch languages mid-answer.

DATABASE CONTEXT:
{db_context}

DOCUMENT CONTEXT (from /schemes folder):
{doc_context}

User question:
{user_query}

Answer:
"""

    # Try a small list of likely available model ids (fallbacks) so new projects work out of the box
    model_candidates = ["gemini-2.0-flash", "gemini-2.1-flash",
                        "gemini-2.0-pro", "gemini-1.5-flash", "text-bison-001"]

    reply = None
    last_error = None
    for model_id in model_candidates:
        try:
            model = genai.GenerativeModel(model_id)
            response = model.generate_content(prompt)
            if response and getattr(response, "text", None):
                reply = response.text.strip()
                break
        except Exception as e:
            last_error = e
            # try next model
            continue

    if not reply:
        # fallback: if we have DB matches, provide a short fallback summary from DB
        if matches:
            reply = "I couldn’t connect to the AI service, but here are some related schemes:\n\n" + "\n".join(
                [f"• {m[0]} — Benefits: {m[1][:150]}..." for m in matches[:5]]
            )
        else:
            reply = f"Sorry, I couldn’t reach Gemini API right now. Last error: {last_error}"

    return jsonify({"reply": reply})

# ---- Chatbot UI ----


def CHAT_WIDGET():
    return """
    <!-- CHAT WIDGET: compact floating button + modal overlay with fullscreen toggle -->
    <style>
    /* Floating compact button */
    #chanakya-btn {
      position: fixed;
      bottom: 22px;
      right: 22px;
      width: 56px;
      height: 56px;
      background: #128c7e;
      color: white;
      border-radius: 50%;
      display:flex;
      align-items:center;
      justify-content:center;
      font-size:28px;
      cursor:pointer;
      box-shadow: 0 6px 18px rgba(0,0,0,0.2);
      z-index: 9999;
    }
    #chanakya-btn:hover { background:#0f7a6e; }

    /* Overlay modal (initially hidden) */
    #chanakya-overlay {
      position: fixed;
      bottom: 0;
      right: 20px;
      width: 420px;
      height: 560px;
      max-height: calc(100vh - 48px);
      background: white;
      border-radius: 12px;
      box-shadow: 0 18px 40px rgba(0,0,0,0.25);
      display: none;
      flex-direction: column;
      overflow: hidden;
      z-index: 10000;
      transition: all 0.22s ease;
    }

    /* "fullscreen" state */
    #chanakya-overlay.fullscreen {
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      width: 100vw;
      height: 100vh;
      max-height: none;
      border-radius: 0;
    }

    /* Header */
    #chanakya-header {
      background: linear-gradient(90deg,#128c7e,#0f7a6e);
      color: white;
      padding: 12px 14px;
      display:flex;
      align-items:center;
      justify-content:space-between;
      gap:12px;
    }
    #chanakya-header .title {font-weight:700; font-size:15px;}
    #chanakya-header .subtitle {font-size:12px; opacity:0.9;}

    /* header buttons */
    .chan-btn {
      background: transparent;
      border: none;
      color: white;
      font-size:18px;
      cursor: pointer;
      padding:6px;
      border-radius:6px;
    }
    .chan-btn:hover{ background: rgba(255,255,255,0.06); }

    /* Body layout: sidebar + chat area */
    #chanakya-body { display:flex; flex:1; min-height:0; } /* min-height for flex overflow */
    #chanakya-sidebar {
      width: 230px;
      background:#f6fffa;
      border-right:1px solid #eee;
      padding:12px;
      overflow-y:auto;
    }
    #chanakya-chat {
      flex:1;
      display:flex;
      flex-direction:column;
      padding:12px;
    }

    /* Tips and examples in sidebar */
    .chan-tip { margin-bottom:10px; font-size:13px; color:#234; line-height:1.3; }
    .chan-tip h4 { margin:0 0 6px 0; color:#128c7e; font-size:14px; }

    /* messages area */
    #chanakya-messages { flex:1; overflow-y:auto; padding-right:8px; }
    .chan-msg { margin:6px 0; padding:8px 10px; border-radius:10px; max-width:82%; white-space:pre-wrap; line-height:1.35; }
    .chan-msg.user { margin-left:auto; background:#dcf8c6; color:#054740; border-radius:12px 12px 4px 12px; }
    .chan-msg.bot { margin-right:auto; background:#fff; color:#222; border-radius:12px 12px 12px 4px; box-shadow:0 1px 2px rgba(0,0,0,0.04); }

    /* input area */
    #chanakya-input-area { display:flex; gap:8px; padding:10px; border-top:1px solid #eee; background:#fff; }
    #chanakya-input { flex:1; padding:10px 12px; border-radius:18px; border:1px solid #dfeee8; outline:none; font-size:14px; }
    #chanakya-send { background:#128c7e; color:white; border:none; padding:8px 12px; border-radius:12px; cursor:pointer; }
    #chanakya-send:hover{ background:#0f7a6e; }

    /* responsive: hide sidebar on small screens */
    @media (max-width:900px) {
      #chanakya-overlay { width:100vw; right:0; left:0; bottom:0; top: auto; height:72vh; border-radius:12px 12px 0 0; }
      #chanakya-sidebar { display:none; }
      #chanakya-overlay.fullscreen { height:100vh; border-radius:0; }
    }
    </style>

    <!-- floating compact button -->
    <div id="chanakya-btn" title="Open Chanakya Chat">💬</div>

    <!-- overlay -->
    <div id="chanakya-overlay" role="dialog" aria-label="Chanakya chatbot">
      <div id="chanakya-header">
        <div>
          <div class="title">Chanakya — Govt Schemes</div>
          <div class="subtitle" id="chanakya-sub">Ask about eligibility, benefits, application</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <button class="chan-btn" id="chanakya-full" title="Fullscreen">⤢</button>
          <button class="chan-btn" id="chanakya-close" title="Close">✕</button>
        </div>
      </div>

      <div id="chanakya-body">
        <div id="chanakya-sidebar">
          <div class="chan-tip"><h4>Quick tips</h4>
            <div>• Be specific (age, income, location)</div>
            <div>• Ask: Eligibility, Benefits, How to apply</div>
            <div>• Try typing in Hindi / Telugu</div>
          </div>
          <div class="chan-tip"><h4>Example questions</h4>
            <div>• My father is 67 — pension eligibility?</div>
            <div>• Benefits of PM-KISAN?</div>
            <div>• How to apply for Ayushman Bharat?</div>
          </div>
        </div>

        <div id="chanakya-chat">
          <div id="chanakya-messages" aria-live="polite"></div>

          <div id="chanakya-input-area">
            <input id="chanakya-input" placeholder="Type your question..." aria-label="Chat input" />
            <button id="chanakya-send">Send</button>
          </div>
        </div>
      </div>
    </div>

    <!-- marked.js for markdown rendering -->
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>

    <script>
    (function(){
      const openBtn = document.getElementById('chanakya-btn');
      const overlay = document.getElementById('chanakya-overlay');
      const closeBtn = document.getElementById('chanakya-close');
      const fullBtn = document.getElementById('chanakya-full');
      const sendBtn = document.getElementById('chanakya-send');
      const input = document.getElementById('chanakya-input');
      const messages = document.getElementById('chanakya-messages');

      let history = [];

      function renderMessage(who, text){
        const div = document.createElement('div');
        div.className = 'chan-msg ' + (who === 'user' ? 'user' : 'bot');
        if(who === 'bot'){
          div.innerHTML = marked.parse(text || '');
        } else {
          div.textContent = text;
        }
        messages.appendChild(div);
        messages.scrollTop = messages.scrollHeight;
      }

      function setThinking(){
        const thinking = document.createElement('div');
        thinking.className = 'chan-msg bot';
        thinking.id = 'chanakya-thinking';
        thinking.textContent = '🤖 Typing...';
        messages.appendChild(thinking);
        messages.scrollTop = messages.scrollHeight;
      }
      function clearThinking(){
        const t = document.getElementById('chanakya-thinking');
        if(t) t.remove();
      }

      openBtn.addEventListener('click', () => {
        overlay.style.display = 'flex';
        messages.innerHTML = '';
        history.forEach(item => renderMessage(item.who, item.text));
        input.focus();
      });

      closeBtn.addEventListener('click', () => {
        overlay.style.display = 'none';
      });

      let isFull=false;
      fullBtn.addEventListener('click', ()=> {
        isFull = !isFull;
        overlay.classList.toggle('fullscreen', isFull);
      });

      async function sendQuery(){
        const txt = input.value.trim();
        if(!txt) return;
        history.push({who:'user', text: txt});
        renderMessage('user', txt);
        input.value = '';
        input.disabled = true;
        sendBtn.disabled = true;

        setThinking();

        try{
          const resp = await fetch('/chat', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({message: txt})
          });
          const data = await resp.json();
          const reply = (data && data.reply) ? data.reply : (data.answer || 'Sorry, no response.');
          history.push({who:'bot', text: reply});
          clearThinking();
          renderMessage('bot', reply);
        } catch(err){
          clearThinking();
          const errMsg = 'Sorry, something went wrong. Try again.';
          history.push({who:'bot', text: errMsg});
          renderMessage('bot', errMsg);
          console.error('Chat error', err);
        } finally {
          input.disabled = false;
          sendBtn.disabled = false;
          input.focus();
        }
      }

      sendBtn.addEventListener('click', sendQuery);
      input.addEventListener('keydown', (e)=>{
        if(e.key === 'Enter' && !e.shiftKey){
          e.preventDefault();
          sendQuery();
        }
      });

      window.addEventListener('beforeunload', () => {
        try { sessionStorage.setItem('chanakya_history', JSON.stringify(history)); }catch(e){}
      });
      try{
        const saved = sessionStorage.getItem('chanakya_history');
        if(saved){
          history = JSON.parse(saved);
        }
      }catch(e){ history = []; }

    })();
    </script>
    """


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8501, debug=True)
