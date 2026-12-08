import os
import json
import time
import uuid
import threading
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
app = Flask(__name__)
CORS(app)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, 'users.txt')
POSTS_FILE = os.path.join(BASE_DIR, 'posts.json')
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
CATEGORIES = ['Dicas', 'Dúvidas', 'Teorias', 'Arte', 'Discussão']
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024 #imgs ate 5mb
os.makedirs(UPLOAD_DIR, exist_ok=True)
if not os.path.exists(DB_FILE): open(DB_FILE, 'w').close()
if not os.path.exists(POSTS_FILE) or os.path.getsize(POSTS_FILE) == 0:
    with open(POSTS_FILE, 'w', encoding='utf-8') as f: json.dump([], f)
lock = threading.Lock()
def load_posts():
    with open(POSTS_FILE, 'r', encoding='utf-8') as file:
        content = file.read().strip()
    return json.loads(content) if content else []
def save_posts(posts):
    tmp = POSTS_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as file: json.dump(posts, file, ensure_ascii=False, indent=2)
    os.replace(tmp, POSTS_FILE)
def user_exists(username):
    if not username: return False
    with open(DB_FILE, 'r', encoding='utf-8') as file:
        for line in file:
            if line.strip():
                saved_user = line.strip().split(';', 1)[0]
                if saved_user == username: return True
    return False
def serialize(post, viwer = None):
    return {
        'id': post['id'],
        'title': post['title'],
        'author': post['author'],
        'category': post['category'],
        'content': post['content'],
        'spoiler': post.get('spoiler', ''),
        'image': post.get('image', ''),
        'created_at': post['created_at'],
        'likes': len(post['liked_by']),
        'liked': bool(viwer) and viwer in post['liked_by'],
        'replies': post['replies'],
    }
@app.errorhandler(413)
def too_large(_):
    return jsonify({"success": False, "message": "Imagem muito grande (máx. 5 MB)"}), 413
@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.json
    user = data.get("user")
    password = data.get("password")
    if not user or not password:
        return jsonify({"success": False, "message": "Preencha todos os campos"}), 400
    with open(DB_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                saved_user, _ = line.strip().split(";", 1)
                if saved_user == user:
                    return jsonify({"success": False, "message": "Usuário já existe"}), 400
    with open(DB_FILE, "a", encoding="utf-8") as f:
        f.write(f"{user};{password}\n")
    return jsonify({"success": True, "message": "Conta criada com sucesso"})
@app.route("/api/login", methods=["POST"])
def login():
    data = request.json
    user = data.get("user")
    password = data.get("password")
    if not user or not password:
        return jsonify({"success": False, "message": "Preencha todos os campos"}), 400
    with open(DB_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                parts = line.strip().split(";", 1)
                if len(parts) == 2 and parts[0] == user and parts[1] == password:
                    return jsonify({"success": True, "message": "Login bem-sucedido"})
    return jsonify({"success": False, "message": "Usuário ou senha incorretos"}), 401
@app.route('/api/posts', methods=['GET'])
def get_posts():
    viwer = request.args.get('user', '')
    with lock: posts = load_posts()
    return jsonify([serialize(p, viwer) for p in posts])
@app.route('/api/posts', methods=['POST'])
def create_posts():
    author = request.form.get("author", "").strip()
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "").strip()
    content = request.form.get("content", "").strip()
    spoiler = request.form.get("spoiler", "").strip()
    if not user_exists(author):
        return jsonify({"success": False, "message": "Faça login para postar"}), 401
    if not title or not content:
        return jsonify({"success": False, "message": "Título e conteúdo são obrigatórios"}), 400
    if len(title) > 120 or len(content) > 5000 or len(spoiler) > 5000:
        return jsonify({"success": False, "message": "Texto muito longo"}), 400
    if category not in CATEGORIES:
        category = "Discussão"
    image_name = ''
    file = request.files.get('image')
    if file and file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in ALLOWED_EXT:
            return jsonify({"success": False, "message": "Formato de imagem inválido"}), 400
        image_name = f"{uuid.uuid4().hex}.{ext}"
        file.save(os.path.join(UPLOAD_DIR, image_name))
    post = {
        "id": f"post-{int(time.time() * 1000)}",
        "title": title,
        "author": author,
        "category": category,
        "content": content,
        "spoiler": spoiler,
        "image": image_name,
        "created_at": int(time.time()),
        "liked_by": [],
        "replies": [],
    }
    with lock:
        posts = load_posts()
        posts.insert(0, post)
        save_posts(posts)
    return jsonify({"success": True, "post": serialize(post, author)}), 201
@app.route("/api/posts/<post_id>/like", methods=["POST"])
def toggle_like(post_id):
    data = request.get_json(silent=True) or {}
    user = data.get("user", "")
    if not user_exists(user):
        return jsonify({"success": False, "message": "Faça login para curtir"}), 401
    with lock:
        posts = load_posts()
        post = next((p for p in posts if p["id"] == post_id), None)
        if post is None:
            return jsonify({"success": False, "message": "Post não encontrado"}), 404
        if user in post["liked_by"]:
            post["liked_by"].remove(user)
        else:
            post["liked_by"].append(user)
        save_posts(posts)
    return jsonify({
        "success": True,
        "likes": len(post["liked_by"]),
        "liked": user in post["liked_by"],
    })
@app.route("/api/posts/<post_id>/reply", methods=["POST"])
def add_reply(post_id):
    data = request.get_json(silent=True) or {}
    author = data.get("author", "")
    text = (data.get("text") or "").strip()
    if not user_exists(author):
        return jsonify({"success": False, "message": "Faça login para comentar"}), 401
    if not text or len(text) > 1000:
        return jsonify({"success": False, "message": "Comentário vazio ou muito longo"}), 400
    with lock:
        posts = load_posts()
        post = next((p for p in posts if p["id"] == post_id), None)
        if post is None:
            return jsonify({"success": False, "message": "Post não encontrado"}), 404
        post["replies"].append({
            "id": f"reply-{int(time.time() * 1000)}",
            "author": author,
            "text": text,
            "created_at": int(time.time()),
        })
        save_posts(posts)
    return jsonify({"success": True, "replies": post["replies"]})
@app.route("/uploads/<filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_DIR, filename)
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
