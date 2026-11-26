"""App factory: সব অংশ (database, API blueprint) এখানে জোড়া লাগে।
নতুন feature = নতুন blueprint ফাইল + এখানে এক লাইন register।"""
import os

from flask import Flask, abort, jsonify, redirect, send_from_directory

from .config import Config
from .models import db


def _add_missing_columns():
    """db.create_all() never alters existing tables, so columns added later are created here (idempotent)."""
    from sqlalchemy import inspect, text
    try:
        insp = inspect(db.engine)
        for table in db.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have:
                    ddl = col.type.compile(dialect=db.engine.dialect)
                    with db.engine.begin() as conn:
                        conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}'))
    except Exception:
        pass


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    db.init_app(app)

    from . import auth, interactions, prescriptions, routes, schedule, seed
    app.register_blueprint(auth.bp)
    app.register_blueprint(routes.bp)
    app.register_blueprint(interactions.bp)
    app.register_blueprint(prescriptions.bp)
    app.register_blueprint(schedule.bp)
    app.cli.add_command(seed.import_command)
    app.cli.add_command(seed.check_live_apis_command)
    app.cli.add_command(seed.import_monographs_command)

    with app.app_context():
        from sqlalchemy import event
        @event.listens_for(db.engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            if "sqlite" not in db.engine.dialect.name:
                return
            try:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=30000")
                cursor.close()
            except Exception:
                pass

        try:
            db.create_all()
        except Exception:
            pass
        _add_missing_columns()
        # Model 1 (interaction risk) JSON থাকলে তবেই লাগানো হয়, তাই "connected" সবসময় সত্যি কথা বলে
        from .ai import interaction_adapter
        interactions.set_predictor(interaction_adapter.predict if interaction_adapter.available() else None)

    @app.errorhandler(404)
    def not_found(e):
        return jsonify(error="Not found"), 404

    @app.errorhandler(413)
    def too_large(e):
        return jsonify(error="File is larger than 10 MB"), 413

    # The frontend is served by this same server (same origin, so the session cookie just works).
    # New UI: the Next.js static export in web/out. Legacy UI (repo root) is only used if no build exists,
    # and then only .html files and assets/ are served, never backend files.
    front = app.config.get("FRONTEND_DIR")
    if front:
        static_export = os.path.exists(os.path.join(front, "_next"))

        def _page(path):
            """Resolve a URL path to an exported file: exact file, folder/index.html, or name.html."""
            path = path.strip("/")
            # "/"-joined on purpose: send_from_directory rejects Windows backslashes
            candidates = [f"{path}/index.html", path + ".html", path] if path else ["index.html"]
            for c in candidates:
                full = os.path.join(front, c)
                if os.path.isfile(full) and os.path.realpath(full).startswith(os.path.realpath(front)):
                    return c
            return None

        @app.get("/")
        def index():
            return send_from_directory(front, "index.html")

        @app.get("/<path:path>")
        def frontend(path):
            if path.startswith("api/"):
                abort(404)
            if static_export:
                found = _page(path)
                if found:
                    resp = send_from_directory(front, found)
                    if found.startswith("_next/static/"):
                        resp.cache_control.max_age = 31536000
                        resp.cache_control.immutable = True
                    return resp
                if not path.endswith("/") and _page(path + "/"):
                    return redirect("/" + path + "/", 308)
                if os.path.exists(os.path.join(front, "404.html")):
                    return send_from_directory(front, "404.html"), 404
                abort(404)
            if path == "favicon.ico":
                fav = os.path.join(front, "assets", "favicon.ico")
                return send_from_directory(os.path.join(front, "assets"), "favicon.ico") if os.path.exists(fav) else ("", 204)
            if path.endswith(".html") or path.startswith("assets/"):
                return send_from_directory(front, path)
            abort(404)

    return app
