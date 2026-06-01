"""
SHLOKA — app.py
Main Flask application factory and route definitions.
"""

import os, json
from datetime import datetime, timezone
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, jsonify, abort, send_from_directory)
from flask_login import (LoginManager, login_user, logout_user,
                          current_user, login_required)
from werkzeug.utils import secure_filename
from slugify import slugify

from engine import (db, User, Category, Chapter, Shloka,
                    Comment, Reaction, UserProgress, Bookmark, seed_database)

# ─── APP FACTORY ──────────────────────────────────────────────────────────────

def create_app():
    app = Flask(__name__, instance_relative_config=True)

    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "shloka-dev-secret-key-change-in-prod"),
        SQLALCHEMY_DATABASE_URI="sqlite:///shloka.db",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=500 * 1024 * 1024,   # 500 MB upload limit
        UPLOAD_VIDEO_FOLDER=os.path.join(app.root_path, "static", "uploads", "videos"),
        UPLOAD_THUMB_FOLDER=os.path.join(app.root_path, "static", "uploads", "thumbnails"),
        ALLOWED_VIDEO_EXT={"mp4", "mov", "webm", "avi", "mkv"},
        ALLOWED_IMAGE_EXT={"jpg", "jpeg", "png", "webp"},
    )

    os.makedirs(app.config["UPLOAD_VIDEO_FOLDER"], exist_ok=True)
    os.makedirs(app.config["UPLOAD_THUMB_FOLDER"], exist_ok=True)

    db.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = "signin"
    login_manager.login_message = "Please sign in to continue."

    @login_manager.user_loader
    def load_user(uid):
        return db.session.get(User, int(uid))

    with app.app_context():
        db.create_all()
        seed_database()

    # ── HELPERS ───────────────────────────────────────────────────────────────

    def allowed_video(filename):
        return ("." in filename and
                filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_VIDEO_EXT"])

    def allowed_image(filename):
        return ("." in filename and
                filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_IMAGE_EXT"])

    def unique_slug(base, model, existing_id=None):
        base_slug = slugify(base)
        s = base_slug; n = 1
        while True:
            q = model.query.filter_by(slug=s)
            if existing_id:
                q = q.filter(model.id != existing_id)
            if not q.first():
                return s
            s = f"{base_slug}-{n}"; n += 1

    # ── CONTEXT PROCESSOR ─────────────────────────────────────────────────────
    @app.context_processor
    def inject_globals():
        categories = Category.query.order_by(Category.sort_order).all()
        return dict(categories=categories, now=datetime.now(timezone.utc))

    # ═══════════════════════════════════════════════════════════════════════════
    # PUBLIC ROUTES
    # ═══════════════════════════════════════════════════════════════════════════

    @app.route("/")
    def index():
        featured   = Shloka.query.filter_by(is_published=True, is_featured=True).first()
        if not featured:
            featured = Shloka.query.filter_by(is_published=True).order_by(Shloka.view_count.desc()).first()
        recent     = Shloka.query.filter_by(is_published=True).order_by(Shloka.published_at.desc()).limit(8).all()
        popular    = Shloka.query.filter_by(is_published=True).order_by(Shloka.view_count.desc()).limit(8).all()
        categories = Category.query.order_by(Category.sort_order).all()
        return render_template("index.html",
                               featured=featured, recent=recent,
                               popular=popular, categories=categories)

    @app.route("/category/<slug>")
    def category(slug):
        cat = Category.query.filter_by(slug=slug).first_or_404()
        chapters = Chapter.query.filter_by(category_id=cat.id).order_by(Chapter.chapter_number).all()
        progress = {}
        if current_user.is_authenticated:
            for ch in chapters:
                ids = [s.id for s in ch.shlokas if s.is_published]
                if ids:
                    done = UserProgress.query.filter(
                        UserProgress.user_id == current_user.id,
                        UserProgress.shloka_id.in_(ids),
                        UserProgress.is_completed == True
                    ).count()
                    progress[ch.id] = {"done": done, "total": len(ids)}
        return render_template("category.html", cat=cat, chapters=chapters, progress=progress)

    @app.route("/watch/<slug>")
    def watch(slug):
        shloka = Shloka.query.filter_by(slug=slug, is_published=True).first_or_404()
        # increment view
        shloka.view_count += 1
        db.session.commit()

        # related
        related = Shloka.query.filter(
            Shloka.chapter_id == shloka.chapter_id,
            Shloka.id != shloka.id,
            Shloka.is_published == True
        ).order_by(Shloka.sort_order).limit(10).all()
        if len(related) < 5:
            more = Shloka.query.filter(
                Shloka.category_id == shloka.category_id,
                Shloka.id != shloka.id,
                Shloka.is_published == True
            ).order_by(Shloka.view_count.desc()).limit(10 - len(related)).all()
            related += [s for s in more if s.id not in [r.id for r in related]]

        # user state
        user_progress = None
        user_bookmarked = False
        user_reaction = None
        if current_user.is_authenticated:
            user_progress = UserProgress.query.filter_by(
                user_id=current_user.id, shloka_id=shloka.id).first()
            user_bookmarked = Bookmark.query.filter_by(
                user_id=current_user.id, shloka_id=shloka.id).first() is not None
            user_reaction = Reaction.query.filter_by(
                user_id=current_user.id, shloka_id=shloka.id).first()

        comments = Comment.query.filter_by(
            shloka_id=shloka.id, parent_comment_id=None
        ).order_by(Comment.is_pinned.desc(), Comment.created_at.desc()).all()

        reactions = {
            "namaste":    shloka.reaction_count("namaste"),
            "love":       shloka.reaction_count("love"),
            "enlightened":shloka.reaction_count("enlightened"),
            "inspiring":  shloka.reaction_count("inspiring"),
        }

        return render_template("watch.html",
                               shloka=shloka, related=related,
                               comments=comments, reactions=reactions,
                               user_progress=user_progress,
                               user_bookmarked=user_bookmarked,
                               user_reaction=user_reaction)

    @app.route("/search")
    def search():
        q = request.args.get("q", "").strip()
        results = []
        if q:
            like = f"%{q}%"
            results = Shloka.query.filter(
                Shloka.is_published == True,
                db.or_(
                    Shloka.title.ilike(like),
                    Shloka.sanskrit_text.ilike(like),
                    Shloka.translation_english.ilike(like),
                    Shloka.tags.ilike(like),
                    Shloka.transliteration.ilike(like),
                )
            ).order_by(Shloka.view_count.desc()).limit(30).all()
        return render_template("search.html", query=q, results=results)

    # ═══════════════════════════════════════════════════════════════════════════
    # AUTH ROUTES
    # ═══════════════════════════════════════════════════════════════════════════

    @app.route("/signin", methods=["GET", "POST"])
    def signin():
        if current_user.is_authenticated:
            return redirect(url_for("index"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            pw    = request.form.get("password", "")
            user  = User.query.filter_by(email=email).first()
            if user and user.check_password(pw):
                login_user(user, remember=True)
                nxt = request.args.get("next") or url_for("index")
                return redirect(nxt)
            flash("Invalid email or password.", "error")
        return render_template("auth.html", mode="signin")

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if current_user.is_authenticated:
            return redirect(url_for("index"))
        if request.method == "POST":
            name  = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            pw    = request.form.get("password", "")
            if User.query.filter_by(email=email).first():
                flash("An account with that email already exists.", "error")
            elif len(pw) < 6:
                flash("Password must be at least 6 characters.", "error")
            else:
                uname = slugify(name)[:20] or email.split("@")[0]
                # ensure unique username
                base = uname; n = 1
                while User.query.filter_by(username=uname).first():
                    uname = f"{base}{n}"; n += 1
                parts = name.split()
                initials = ((parts[0][0] + parts[-1][0]) if len(parts) >= 2 else name[:2]).upper()
                user = User(email=email, username=uname,
                            display_name=name, avatar_initials=initials)
                user.set_password(pw)
                db.session.add(user)
                db.session.commit()
                login_user(user)
                flash("Welcome to SHLOKA! 🙏", "success")
                return redirect(url_for("index"))
        return render_template("auth.html", mode="signup")

    @app.route("/signout")
    @login_required
    def signout():
        logout_user()
        return redirect(url_for("index"))

    # ═══════════════════════════════════════════════════════════════════════════
    # USER PROFILE
    # ═══════════════════════════════════════════════════════════════════════════

    @app.route("/profile")
    @login_required
    def profile():
        progress_entries = UserProgress.query.filter_by(user_id=current_user.id).all()
        bookmarks = Bookmark.query.filter_by(user_id=current_user.id)\
                            .order_by(Bookmark.created_at.desc()).all()
        completed_count  = sum(1 for p in progress_entries if p.is_completed)
        watched_shlokas  = [p.shloka for p in progress_entries]
        categories = Category.query.all()
        cat_progress = {}
        for cat in categories:
            ids = [s.id for s in Shloka.query.filter_by(category_id=cat.id, is_published=True).all()]
            if ids:
                done = sum(1 for p in progress_entries
                           if p.shloka_id in ids and p.is_completed)
                cat_progress[cat.id] = {"done": done, "total": len(ids)}
        return render_template("profile.html",
                               progress_entries=progress_entries,
                               completed_count=completed_count,
                               watched_shlokas=watched_shlokas,
                               bookmarks=bookmarks,
                               cat_progress=cat_progress,
                               categories=categories)

    # ═══════════════════════════════════════════════════════════════════════════
    # AJAX / JSON ENDPOINTS
    # ═══════════════════════════════════════════════════════════════════════════

    @app.route("/api/react/<int:shloka_id>", methods=["POST"])
    @login_required
    def react(shloka_id):
        shloka = db.session.get(Shloka, shloka_id)
        if not shloka:
            return jsonify({"ok": False}), 404
        rtype = request.json.get("type", "namaste")
        existing = Reaction.query.filter_by(
            shloka_id=shloka_id, user_id=current_user.id, reaction_type=rtype).first()
        if existing:
            db.session.delete(existing)
            active = False
        else:
            # remove any other reaction by this user on this shloka first
            Reaction.query.filter_by(shloka_id=shloka_id, user_id=current_user.id).delete()
            db.session.add(Reaction(shloka_id=shloka_id,
                                    user_id=current_user.id, reaction_type=rtype))
            active = True
        db.session.commit()
        counts = {
            rt: Reaction.query.filter_by(shloka_id=shloka_id, reaction_type=rt).count()
            for rt in ["namaste", "love", "enlightened", "inspiring"]
        }
        return jsonify({"ok": True, "active": active, "type": rtype, "counts": counts})

    @app.route("/api/bookmark/<int:shloka_id>", methods=["POST"])
    @login_required
    def bookmark(shloka_id):
        shloka = db.session.get(Shloka, shloka_id)
        if not shloka:
            return jsonify({"ok": False}), 404
        existing = Bookmark.query.filter_by(
            user_id=current_user.id, shloka_id=shloka_id).first()
        if existing:
            db.session.delete(existing)
            bookmarked = False
        else:
            db.session.add(Bookmark(user_id=current_user.id, shloka_id=shloka_id))
            bookmarked = True
        db.session.commit()
        return jsonify({"ok": True, "bookmarked": bookmarked})

    @app.route("/api/progress/<int:shloka_id>", methods=["POST"])
    @login_required
    def update_progress(shloka_id):
        data = request.json or {}
        pct  = int(data.get("percent", 0))
        entry = UserProgress.query.filter_by(
            user_id=current_user.id, shloka_id=shloka_id).first()
        if entry:
            entry.watch_percent = max(entry.watch_percent, pct)
            entry.last_watched_at = datetime.now(timezone.utc)
            entry.watch_count += 1
            if pct >= 80 and not entry.is_completed:
                entry.is_completed = True
                entry.completed_at = datetime.now(timezone.utc)
        else:
            entry = UserProgress(user_id=current_user.id, shloka_id=shloka_id,
                                 watch_percent=pct,
                                 is_completed=(pct >= 80),
                                 completed_at=datetime.now(timezone.utc) if pct >= 80 else None)
            db.session.add(entry)
        db.session.commit()
        return jsonify({"ok": True, "completed": entry.is_completed})

    @app.route("/api/comment/<int:shloka_id>", methods=["POST"])
    @login_required
    def post_comment(shloka_id):
        content = request.json.get("content", "").strip()
        if not content:
            return jsonify({"ok": False, "error": "Empty comment"}), 400
        parent_id = request.json.get("parent_id")
        comment = Comment(shloka_id=shloka_id, user_id=current_user.id,
                          content=content, parent_comment_id=parent_id)
        db.session.add(comment)
        db.session.commit()
        return jsonify({
            "ok": True,
            "id": comment.id,
            "content": comment.content,
            "author": current_user.display_name or current_user.username,
            "initials": current_user.get_initials(),
            "is_admin": current_user.is_admin,
            "time": "Just now"
        })

    # ═══════════════════════════════════════════════════════════════════════════
    # ADMIN ROUTES
    # ═══════════════════════════════════════════════════════════════════════════

    def admin_required(f):
        from functools import wraps
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated or not current_user.is_admin:
                abort(403)
            return f(*args, **kwargs)
        return decorated

    @app.route("/admin")
    @login_required
    @admin_required
    def admin_dashboard():
        total_shlokas   = Shloka.query.count()
        published       = Shloka.query.filter_by(is_published=True).count()
        total_views     = db.session.query(db.func.sum(Shloka.view_count)).scalar() or 0
        total_users     = User.query.filter_by(is_admin=False).count()
        total_comments  = Comment.query.count()
        recent_shlokas  = Shloka.query.order_by(Shloka.created_at.desc()).limit(10).all()
        recent_comments = Comment.query.order_by(Comment.created_at.desc()).limit(10).all()
        top_shlokas     = Shloka.query.filter_by(is_published=True)\
                                 .order_by(Shloka.view_count.desc()).limit(5).all()
        return render_template("admin/dashboard.html",
                               total_shlokas=total_shlokas, published=published,
                               total_views=total_views, total_users=total_users,
                               total_comments=total_comments,
                               recent_shlokas=recent_shlokas,
                               recent_comments=recent_comments,
                               top_shlokas=top_shlokas)

    @app.route("/admin/shlokas")
    @login_required
    @admin_required
    def admin_shlokas():
        shlokas = Shloka.query.order_by(Shloka.created_at.desc()).all()
        return render_template("admin/shlokas.html", shlokas=shlokas)

    @app.route("/admin/upload", methods=["GET", "POST"])
    @login_required
    @admin_required
    def admin_upload():
        categories = Category.query.order_by(Category.sort_order).all()
        chapters   = Chapter.query.order_by(Chapter.chapter_number).all()

        if request.method == "POST":
            title     = request.form.get("title", "").strip()
            slug_base = request.form.get("slug", title)
            cat_id    = request.form.get("category_id")
            ch_id     = request.form.get("chapter_id")
            shloka_num = request.form.get("shloka_number", "")
            sanskrit   = request.form.get("sanskrit_text", "")
            translit   = request.form.get("transliteration", "")
            translation = request.form.get("translation_english", "")
            commentary = request.form.get("commentary", "")
            difficulty = request.form.get("difficulty_level", "beginner")
            tags       = request.form.get("tags", "")
            publish    = request.form.get("publish") == "1"
            featured   = request.form.get("featured") == "1"
            duration   = int(request.form.get("duration_seconds", 0) or 0)

            if not title or not sanskrit:
                flash("Title and Sanskrit text are required.", "error")
                return render_template("admin/upload.html",
                                       categories=categories, chapters=chapters)

            slug = unique_slug(slug_base or title, Shloka)

            # Handle video upload
            video_filename = None
            video_file = request.files.get("video")
            if video_file and video_file.filename and allowed_video(video_file.filename):
                vname = secure_filename(f"{slug}.{video_file.filename.rsplit('.',1)[1].lower()}")
                video_file.save(os.path.join(app.config["UPLOAD_VIDEO_FOLDER"], vname))
                video_filename = vname

            # Handle thumbnail upload
            thumb_filename = None
            thumb_file = request.files.get("thumbnail")
            if thumb_file and thumb_file.filename and allowed_image(thumb_file.filename):
                tname = secure_filename(f"{slug}_thumb.{thumb_file.filename.rsplit('.',1)[1].lower()}")
                thumb_file.save(os.path.join(app.config["UPLOAD_THUMB_FOLDER"], tname))
                thumb_filename = tname

            shloka = Shloka(
                title=title, slug=slug,
                category_id=int(cat_id) if cat_id else None,
                chapter_id=int(ch_id) if ch_id else None,
                shloka_number=shloka_num,
                sanskrit_text=sanskrit,
                transliteration=translit,
                translation_english=translation,
                commentary=commentary,
                difficulty_level=difficulty,
                tags=tags,
                video_filename=video_filename,
                thumbnail_filename=thumb_filename,
                duration_seconds=duration,
                is_published=publish,
                is_featured=featured,
                published_at=datetime.now(timezone.utc) if publish else None,
            )
            db.session.add(shloka)
            db.session.commit()
            flash(f"Shloka '{title}' {'published' if publish else 'saved as draft'}! 🎉", "success")
            return redirect(url_for("watch", slug=shloka.slug) if publish
                            else url_for("admin_shlokas"))

        return render_template("admin/upload.html",
                               categories=categories, chapters=chapters)

    @app.route("/admin/shlokas/<int:sid>/edit", methods=["GET", "POST"])
    @login_required
    @admin_required
    def admin_edit(sid):
        shloka    = db.session.get(Shloka, sid)
        if not shloka:
            abort(404)
        categories = Category.query.order_by(Category.sort_order).all()
        chapters   = Chapter.query.order_by(Chapter.chapter_number).all()

        if request.method == "POST":
            shloka.title              = request.form.get("title", shloka.title).strip()
            shloka.shloka_number      = request.form.get("shloka_number", "")
            shloka.category_id        = int(request.form.get("category_id") or shloka.category_id)
            shloka.chapter_id         = int(request.form.get("chapter_id") or 0) or None
            shloka.sanskrit_text      = request.form.get("sanskrit_text", "")
            shloka.transliteration    = request.form.get("transliteration", "")
            shloka.translation_english= request.form.get("translation_english", "")
            shloka.commentary         = request.form.get("commentary", "")
            shloka.difficulty_level   = request.form.get("difficulty_level", "beginner")
            shloka.tags               = request.form.get("tags", "")
            shloka.duration_seconds   = int(request.form.get("duration_seconds", 0) or 0)
            shloka.is_featured        = request.form.get("featured") == "1"
            publish = request.form.get("publish") == "1"
            if publish and not shloka.is_published:
                shloka.published_at = datetime.now(timezone.utc)
            shloka.is_published = publish

            # video replacement
            video_file = request.files.get("video")
            if video_file and video_file.filename and allowed_video(video_file.filename):
                vname = secure_filename(f"{shloka.slug}.{video_file.filename.rsplit('.',1)[1].lower()}")
                video_file.save(os.path.join(app.config["UPLOAD_VIDEO_FOLDER"], vname))
                shloka.video_filename = vname

            # thumbnail replacement
            thumb_file = request.files.get("thumbnail")
            if thumb_file and thumb_file.filename and allowed_image(thumb_file.filename):
                tname = secure_filename(f"{shloka.slug}_thumb.{thumb_file.filename.rsplit('.',1)[1].lower()}")
                thumb_file.save(os.path.join(app.config["UPLOAD_THUMB_FOLDER"], tname))
                shloka.thumbnail_filename = tname

            db.session.commit()
            flash("Shloka updated successfully! ✓", "success")
            return redirect(url_for("watch", slug=shloka.slug))

        return render_template("admin/upload.html",
                               shloka=shloka, categories=categories, chapters=chapters,
                               editing=True)

    @app.route("/admin/shlokas/<int:sid>/delete", methods=["POST"])
    @login_required
    @admin_required
    def admin_delete(sid):
        shloka = db.session.get(Shloka, sid)
        if shloka:
            title = shloka.title
            db.session.delete(shloka)
            db.session.commit()
            flash(f"Deleted '{title}'.", "success")
        return redirect(url_for("admin_shlokas"))

    @app.route("/admin/shlokas/<int:sid>/toggle", methods=["POST"])
    @login_required
    @admin_required
    def admin_toggle_publish(sid):
        shloka = db.session.get(Shloka, sid)
        if shloka:
            shloka.is_published = not shloka.is_published
            if shloka.is_published:
                shloka.published_at = datetime.now(timezone.utc)
            db.session.commit()
        return redirect(url_for("admin_shlokas"))

    @app.route("/admin/categories", methods=["GET", "POST"])
    @login_required
    @admin_required
    def admin_categories():
        if request.method == "POST":
            name  = request.form.get("name", "").strip()
            desc  = request.form.get("description", "")
            color = request.form.get("color_accent", "#C8956C")
            color_bg = request.form.get("color_bg", "#1A1208")
            icon  = request.form.get("icon", "📖")
            if name:
                slug = unique_slug(name, Category)
                cat  = Category(name=name, slug=slug, description=desc,
                                color_accent=color, color_bg=color_bg, icon=icon)
                db.session.add(cat)
                db.session.commit()
                flash(f"Category '{name}' created.", "success")
        categories = Category.query.order_by(Category.sort_order).all()
        return render_template("admin/categories.html", categories=categories)

    @app.route("/admin/chapters/<int:cat_id>", methods=["GET", "POST"])
    @login_required
    @admin_required
    def admin_chapters(cat_id):
        cat = db.session.get(Category, cat_id)
        if not cat:
            abort(404)
        if request.method == "POST":
            num   = int(request.form.get("chapter_number", 1))
            title = request.form.get("title", "").strip()
            desc  = request.form.get("description", "")
            if title:
                slug = unique_slug(f"{cat.slug}-ch-{num}", Chapter)
                ch   = Chapter(category_id=cat_id, chapter_number=num,
                               title=title, slug=slug, description=desc)
                db.session.add(ch)
                db.session.commit()
                flash(f"Chapter '{title}' added.", "success")
        chapters = Chapter.query.filter_by(category_id=cat_id)\
                          .order_by(Chapter.chapter_number).all()
        return render_template("admin/chapters.html", cat=cat, chapters=chapters)

    # ── COMMENT MODERATION ────────────────────────────────────────────────────
    @app.route("/admin/comments/<int:cid>/pin", methods=["POST"])
    @login_required
    @admin_required
    def admin_pin_comment(cid):
        comment = db.session.get(Comment, cid)
        if comment:
            comment.is_pinned = not comment.is_pinned
            db.session.commit()
        return redirect(request.referrer or url_for("admin_dashboard"))

    @app.route("/admin/comments/<int:cid>/delete", methods=["POST"])
    @login_required
    def delete_comment(cid):
        comment = db.session.get(Comment, cid)
        if comment and (current_user.is_admin or comment.user_id == current_user.id):
            shloka_slug = comment.shloka.slug
            db.session.delete(comment)
            db.session.commit()
            flash("Comment deleted.", "success")
            return redirect(url_for("watch", slug=shloka_slug))
        abort(403)

    # ── STATIC VIDEO SERVING ──────────────────────────────────────────────────
    @app.route("/uploads/videos/<filename>")
    def serve_video(filename):
        return send_from_directory(app.config["UPLOAD_VIDEO_FOLDER"], filename)

    @app.route("/uploads/thumbnails/<filename>")
    def serve_thumb(filename):
        return send_from_directory(app.config["UPLOAD_THUMB_FOLDER"], filename)

    # ── 403 / 404 ─────────────────────────────────────────────────────────────
    @app.errorhandler(403)
    def err403(e):
        return render_template("error.html", code=403, msg="Access Denied"), 403

    @app.errorhandler(404)
    def err404(e):
        return render_template("error.html", code=404, msg="Page Not Found"), 404

    return app


# ─── ENTRY POINT ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="0.0.0.0", port=5000)
