import os, sqlite3, secrets
from flask import Flask, request, redirect, url_for, flash, jsonify, render_template_string
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET", secrets.token_hex(32))
DB = os.environ.get("DATABASE_PATH", "fifa_penalty_ai.db")
UPLOADS = os.environ.get("UPLOAD_DIR", "uploads")
os.makedirs(UPLOADS, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
ALLOWED = {"png", "jpg", "jpeg", "webp"}

def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS results(
      id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      team_a TEXT NOT NULL, team_b TEXT NOT NULL, score_a INTEGER NOT NULL,
      score_b INTEGER NOT NULL)""")

BASE = """
<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FIFA PENALTY AI</title><style>
*{box-sizing:border-box}body{margin:0;background:#080e19;color:#f3f5fa;font:15px system-ui}header{padding:20px max(5vw,18px);background:#101a2b;border-bottom:1px solid #293951;font-weight:900;letter-spacing:1px}header span{color:#e9b84f}main{max-width:950px;margin:28px auto;padding:0 16px}.hero{padding:12px 0 22px}.eyebrow,small,.muted{color:#98a8c0}.eyebrow{font-size:12px;letter-spacing:2px;font-weight:800}h1{font-size:clamp(28px,5vw,42px);margin:5px 0}h2{font-size:20px;margin-top:0}.panel{background:#111c2d;border:1px solid #293a52;border-radius:16px;padding:20px;margin:0 0 17px}.stats,.predictions{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.stats strong{display:block;font-size:24px;margin-top:7px}.prediction{background:#0a1423;border:1px solid #34445e;border-radius:13px;padding:15px;display:flex;flex-direction:column;gap:8px}.prediction b{font-size:30px;color:#f0c66e}.prediction span{font-size:12px;color:#aebbd0}input{max-width:100%;padding:12px;background:#091321;color:#fff;border:1px solid #3a4b65;border-radius:9px}input[type=file]{width:100%}label{display:block;color:#bac6d8;margin:13px 0 6px}button{background:#d8a83f;color:#101827;border:0;border-radius:9px;padding:12px 17px;font-weight:800;margin-top:15px;cursor:pointer}.notice{background:#45361d;color:#ffdc8c;padding:12px;border-radius:9px;margin-bottom:15px}.tablewrap{overflow:auto}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:12px;border-bottom:1px solid #2a3a50}th{font-size:12px;color:#9eacc1}.scores{display:grid;grid-template-columns:1fr 1fr;gap:12px}.scores input{width:100%}.preview{max-width:100%;max-height:380px;display:block;margin:15px 0;border-radius:10px}footer{text-align:center;color:#74839a;font-size:12px;padding:24px}@media(max-width:650px){.stats,.predictions{grid-template-columns:1fr}.panel{padding:16px}}</style>
<header>⚽ FIFA <span>PENALTY AI</span></header><main>
{% with msgs=get_flashed_messages() %}{% for m in msgs %}<div class="notice">{{m}}</div>{% endfor %}{% endwith %}
{{body|safe}}</main><footer>Analyse statistique • Aucun score garanti • Aucun pari automatique</footer></html>
"""

def page(body, **ctx):
    return render_template_string(BASE, body=render_template_string(body, **ctx))

HOME = """
<section class="hero"><p class="eyebrow">ANALYSE FIFA22 PENALTY</p><h1>Ton assistant de pronostics</h1><p>Envoie tes captures, vérifie les scores lus et construis ton historique.</p></section>
<div class="stats"><div class="panel"><small>Résultats enregistrés</small><strong>{{total}}</strong></div><div class="panel"><small>Scores proposés</small><strong>3</strong></div><div class="panel"><small>Accès</small><strong>Public</strong></div></div>
<section class="panel"><h2>1. Envoyer une capture</h2><p class="muted">PNG, JPG ou WEBP • 8 Mo maximum. Masque les informations personnelles avant l'envoi.</p><form action="/upload" method="post" enctype="multipart/form-data"><input type="file" name="screenshot" accept="image/png,image/jpeg,image/webp" required><button>Envoyer la capture</button></form></section>
<section class="panel"><h2>2. Trois scores les plus fréquents</h2><p class="muted">Fréquences calculées sur l'historique saisi, pas probabilités fiables du prochain match.</p>
{% if preds %}<div class="predictions">{% for p in preds %}<div class="prediction"><small>Proposition {{loop.index}}</small><b>{{p[0]}}-{{p[1]}}</b><span>{{p[2]}} occurrence(s) • {{p[3]}}% de l'historique</span></div>{% endfor %}</div>{% else %}<p>Ajoute tes premiers résultats pour démarrer.</p>{% endif %}</section>
<section class="panel"><h2>3. Historique récent</h2>{% if rows %}<div class="tablewrap"><table><tr><th>Rencontre</th><th>Score</th><th>Date d'ajout</th></tr>{% for r in rows %}<tr><td>{{r.team_a}} – {{r.team_b}}</td><td><b>{{r.score_a}} – {{r.score_b}}</b></td><td>{{r.created_at}}</td></tr>{% endfor %}</table></div>{% else %}<p>Aucun résultat enregistré.</p>{% endif %}</section>
"""
REVIEW = """
<section class="panel"><h1>Vérifier la capture</h1><p>Confirme les noms et les scores visibles. La lecture automatique des caractères n'est pas encore activée.</p><img class="preview" src="/uploads/{{filename}}" alt="Capture envoyée">
<form method="post" action="/save"><input type="hidden" name="filename" value="{{filename}}">
<label>Équipe 1</label><input name="a" required><label>Équipe 2</label><input name="b" required>
<div class="scores"><div><label>Score équipe 1</label><input name="sa" type="number" min="0" max="30" required></div><div><label>Score équipe 2</label><input name="sb" type="number" min="0" max="30" required></div></div><button>Enregistrer le résultat</button></form><p><a href="/" style="color:#eac46f">Retour au tableau de bord</a></p></section>
"""

@app.route("/")
def home():
    with connect() as c:
        rows = c.execute("SELECT * FROM results ORDER BY id DESC LIMIT 50").fetchall()
        vals = c.execute("SELECT score_a,score_b FROM results").fetchall()
    freq = {}
    for r in vals:
        k=(r["score_a"],r["score_b"]); freq[k]=freq.get(k,0)+1
    total=len(vals)
    preds=[(a,b,n,round(n*100/total,1)) for (a,b),n in sorted(freq.items(),key=lambda x:(-x[1],x[0]))[:3]] if total else []
    return page(HOME, rows=rows, total=total, preds=preds)

@app.route("/upload", methods=["POST"])
def upload():
    f=request.files.get("screenshot")
    if not f or not f.filename or "." not in f.filename or f.filename.rsplit(".",1)[1].lower() not in ALLOWED:
        flash("Choisis une image PNG, JPG ou WEBP."); return redirect("/")
    name=secrets.token_hex(5)+"_"+secure_filename(f.filename)
    f.save(os.path.join(UPLOADS,name))
    return page(REVIEW, filename=name)

@app.route("/uploads/<path:name>")
def uploaded(name):
    from flask import send_from_directory
    return send_from_directory(UPLOADS,name)

@app.route("/save", methods=["POST"])
def save():
    try:
        a=request.form["a"].strip(); b=request.form["b"].strip()
        sa=int(request.form["sa"]); sb=int(request.form["sb"])
        if not a or not b or min(sa,sb)<0 or max(sa,sb)>30: raise ValueError()
        with connect() as c: c.execute("INSERT INTO results(team_a,team_b,score_a,score_b) VALUES(?,?,?,?)",(a,b,sa,sb))
        flash("Résultat ajouté à l'historique.")
    except (KeyError,ValueError): flash("Vérifie les équipes et les scores.")
    return redirect("/")

@app.route("/health")
def health():
    return jsonify({"status":"ok","name":"FIFA PENALTY AI","mode":"public","automatic_ocr":False})

@app.errorhandler(413)
def too_big(_):
    flash("Image trop volumineuse : maximum 8 Mo."); return redirect("/")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
