"""MediSafe Application Runner (Flask).

Starts the MediSafe Clinical Decision Support web server on http://127.0.0.1:5000.
"""
import os

try:  # load backend/.env if python-dotenv is installed (see .env.example)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

from app import create_app  # noqa: E402  (after .env so config sees the variables)

app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG") == "1"
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "127.0.0.1")

    print("=" * 60)
    print("  MediSafe (Flask API + Next.js frontend from web/out)")
    print(f"  • Web app:   http://{host}:{port}")
    print(f"  • Database:  {app.config['SQLALCHEMY_DATABASE_URI'].split('@')[-1]}")
    if not os.path.exists(os.path.join(app.config.get("FRONTEND_DIR") or "", "index.html")):
        print("  ! Frontend not built yet: cd web && npm install && npm run build")
    print("=" * 60)

    app.run(host=host, port=port, debug=debug)
