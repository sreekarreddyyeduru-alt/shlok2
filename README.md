# 🙏 SHLOKA — Ancient words. Timeless practice.

A full-stack Flask web app for learning Sanskrit shlokas through video.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the app
python run.py

# 3. Open in browser
http://localhost:5000
```

## Demo Accounts

| Role    | Email                | Password  |
|---------|----------------------|-----------|
| Creator | admin@shloka.app     | admin123  |
| Learner | demo@shloka.app      | demo123   |

## File Structure

```
shloka/
├── run.py              # Entry point — run this
├── app.py              # Flask app + all routes
├── engine.py           # Database models + seed data
├── requirements.txt    # Python dependencies
├── static/
│   ├── css/main.css    # Dark theme stylesheet
│   └── uploads/        # Video + thumbnail uploads
│       ├── videos/
│       └── thumbnails/
└── templates/
    ├── base.html       # Navbar, footer, flash messages
    ├── index.html      # Home page
    ├── category.html   # Scripture browse page
    ├── watch.html      # Shloka watch page
    ├── search.html     # Search results
    ├── profile.html    # Learner profile + progress
    ├── auth.html       # Sign in / Sign up
    ├── error.html      # 403 / 404 pages
    ├── _shloka_card.html  # Reusable shloka card
    └── admin/
        ├── base.html       # Admin sidebar layout
        ├── dashboard.html  # Creator dashboard
        ├── shlokas.html    # Manage all shlokas
        ├── upload.html     # Upload / edit shloka
        ├── categories.html # Manage scriptures
        └── chapters.html   # Manage chapters

```

## Features

- 🎬 Video upload & playback with progress tracking
- 📖 Sanskrit text, transliteration, word-by-word breakdown
- 🙏 Reactions (Namaste, Love, Enlightened, Inspiring)
- 🔖 Bookmarks & watch history
- 💬 Comments with creator badge & pinning
- 📊 Creator dashboard with stats
- 🔍 Full-text search across Sanskrit, English, tags
- 🏆 Achievement badges for learners
- 📱 Responsive dark theme design
