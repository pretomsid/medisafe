"""App factory: সব অংশ (database, API blueprint) এখানে জোড়া লাগে।
নতুন feature = নতুন blueprint ফাইল + এখানে এক লাইন register।"""
import warnings
import os

from flask import Flask, abort, jsonify, send_from_directory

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
            for idx in table.indexes:           # indexes added to existing tables later (create_all skips them)
                try:
                    with warnings.catch_warnings():   # SQLite can't reflect expression indexes (lower(username))
                        warnings.simplefilter("ignore")
                        idx.create(db.engine, checkfirst=True)
                except Exception:
                    pass
    except Exception:
        pass


def _page_response(front, found):
    """A page (HTML / RSC .txt) with an ETag made from its CONTENT. The default tag is file time + size, and on
    Vercel every file has the same fixed time: a rebuilt page of the same size kept the old tag, browsers got
    "304 not modified", kept the old page and asked for CSS/JS from the previous build, which no longer exists
    (the page then shows without any styling)."""
    import hashlib
    from flask import request
    resp = send_from_directory(front, found, conditional=False, etag=False)
    resp.direct_passthrough = False
    data = resp.get_data()
    resp.headers.pop("Last-Modified", None)
    resp.set_etag(hashlib.sha256(data).hexdigest()[:32])
    resp.cache_control.no_cache = True
    return resp.make_conditional(request)


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    db.init_app(app)

    from . import admin, assistant, auth, interactions, prescriptions, prices, routes, schedule, seed
    app.register_blueprint(auth.bp)
    app.register_blueprint(routes.bp)
    app.register_blueprint(interactions.bp)
    app.register_blueprint(prescriptions.bp)
    app.register_blueprint(schedule.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(admin.public)
    app.register_blueprint(assistant.bp)
    app.register_blueprint(prices.bp)
    from . import knowledge
    app.register_blueprint(knowledge.bp)
    from . import ratelimit
    app.before_request(ratelimit.check)
    app.cli.add_command(admin.create_admin_command)
    app.cli.add_command(auth.confirm_registration_command)
    app.cli.add_command(seed.import_catalog_command)
    app.cli.add_command(seed.clear_legacy_data_command)
    app.cli.add_command(seed.demo_data_command)
    app.cli.add_command(seed.check_live_apis_command)
    from . import api_doc, schema_doc
    app.cli.add_command(schema_doc.export_schema_command)
    app.cli.add_command(api_doc.export_api_docs_command)
    from . import catalog_import
    app.cli.add_command(catalog_import.import_hf_catalog_command)
    from . import ddinter_import
    app.cli.add_command(ddinter_import.import_ddinter_command)
    app.cli.add_command(ddinter_import.map_ingredients_command)
    from .sources import oushodh as oushodh_source
    app.cli.add_command(oushodh_source.sync_oushodh_command)
    from .sources.medex import sync as medex_sync
    app.cli.add_command(medex_sync.sync_medex_command)
    from . import bddrugbank_import
    from .sources import dgda as dgda_source
    app.cli.add_command(bddrugbank_import.import_bddrugbank_command)
    app.cli.add_command(dgda_source.import_dgda_valueset_command)
    app.cli.add_command(dgda_source.match_dgda_command)
    from .sources import dgda_prices
    app.cli.add_command(dgda_prices.crawl_dgda_prices_command)
    app.cli.add_command(dgda_prices.import_dgda_prices_command)
    from . import coverage
    app.cli.add_command(coverage.coverage_report_command)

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
        try:   # accounts made before email verification existed keep working (legacy, agreed with the owner)
            from .models import User
            User.query.filter(User.email_verified.is_(None)).update({"email_verified": True})
            db.session.commit()
        except Exception:
            db.session.rollback()
        # No trained model is plugged in (the old ones were removed). New models register through ai.MODELS /
        # interactions.set_predictor; see docs/AI_INTEGRATION.md.
        interactions.set_predictor(None)

    @app.errorhandler(404)
    def not_found(e):
        return jsonify(error="Not found"), 404

    @app.errorhandler(413)
    def too_large(e):
        return jsonify(error="File is larger than 10 MB"), 413

    # The frontend (Next.js static export in web/out) is served by this same server: same origin, so the
    # session cookie just works. Only files inside that folder are ever served.
    front = app.config.get("FRONTEND_DIR")
    if front:
        def _page(path):
            """Resolve a URL path to an exported file: folder/index.html, name.html or the exact file."""
            path = path.strip("/")
            # "/"-joined on purpose: send_from_directory rejects Windows backslashes
            candidates = [f"{path}/index.html", path + ".html", path] if path else ["index.html"]
            # Next.js segment prefetch files are requested as "__next.app.upload.__PAGE__.txt" but exported
            # as "__next.app/upload/__PAGE__.txt"
            folder, _, name = path.rpartition("/")
            if name.startswith("__next.") and name.endswith(".txt") and name.count(".") > 2:
                head, rest = name[len("__next."):-len(".txt")].split(".", 1)
                nested = f"__next.{head}/" + rest.replace(".", "/") + ".txt"
                candidates.append(f"{folder}/{nested}" if folder else nested)
            for c in candidates:
                full = os.path.join(front, c)
                if os.path.isfile(full) and os.path.realpath(full).startswith(os.path.realpath(front)):
                    return c
            return None

        @app.get("/")
        @app.get("/<path:path>")
        def frontend(path=""):
            if path.startswith("api/"):
                abort(404)
            if not os.path.exists(os.path.join(front, "index.html")):
                return ("<h1>MediSafe API is running</h1><p>The web frontend has not been built. "
                        "Run <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>, then restart.</p>"), 503
            found = _page(path)
            if found:
                if found.startswith("_next/static/"):        # hashed file names: never change, cache for a year
                    resp = send_from_directory(front, found)
                    resp.cache_control.max_age = 31536000
                    resp.cache_control.immutable = True
                    return resp
                return _page_response(front, found)
            if os.path.exists(os.path.join(front, "404.html")):
                return send_from_directory(front, "404.html"), 404
            abort(404)

    return app
