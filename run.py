"""
SHLOKA — run.py
Entry point. Run with: python run.py
"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    print("\n" + "="*50)
    print("  🙏  SHLOKA — Ancient words. Timeless practice.")
    print("="*50)
    print("  Running at:  http://localhost:5000")
    print("  Creator:     admin@shloka.app / admin123")
    print("  Learner:     demo@shloka.app  / demo123")
    print("="*50 + "\n")
    app.run(debug=True, host="0.0.0.0", port=5000)
