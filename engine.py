"""
SHLOKA — engine.py
Database models, seed data, and core business logic.
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone
from slugify import slugify
import json

db = SQLAlchemy()


# ─── MODELS ───────────────────────────────────────────────────────────────────

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id            = db.Column(db.Integer, primary_key=True)
    email         = db.Column(db.String(255), unique=True, nullable=False)
    username      = db.Column(db.String(100), unique=True)
    display_name  = db.Column(db.String(200))
    avatar_initials = db.Column(db.String(4), default="U")
    bio           = db.Column(db.Text)
    password_hash = db.Column(db.String(256))
    is_admin      = db.Column(db.Boolean, default=False)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    comments      = db.relationship("Comment", backref="author", lazy=True, cascade="all, delete-orphan")
    reactions     = db.relationship("Reaction", backref="user", lazy=True, cascade="all, delete-orphan")
    progress_list = db.relationship("UserProgress", backref="user", lazy=True, cascade="all, delete-orphan")
    bookmarks     = db.relationship("Bookmark", backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def get_initials(self):
        name = self.display_name or self.username or self.email
        parts = name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return name[:2].upper()


class Category(db.Model):
    __tablename__ = "categories"
    id           = db.Column(db.Integer, primary_key=True)
    name         = db.Column(db.String(200), nullable=False)
    slug         = db.Column(db.String(200), unique=True, nullable=False)
    description  = db.Column(db.Text)
    color_accent = db.Column(db.String(7), default="#1B3A6B")
    color_bg     = db.Column(db.String(7), default="#EBF0F8")
    icon         = db.Column(db.String(10), default="📖")
    sort_order   = db.Column(db.Integer, default=0)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    chapters     = db.relationship("Chapter", backref="category", lazy=True,
                                   order_by="Chapter.chapter_number", cascade="all, delete-orphan")
    shlokas      = db.relationship("Shloka", backref="category", lazy=True)

    @property
    def total_shlokas(self):
        return Shloka.query.filter_by(category_id=self.id, is_published=True).count()

    @property
    def total_chapters(self):
        return len(self.chapters)


class Chapter(db.Model):
    __tablename__ = "chapters"
    id             = db.Column(db.Integer, primary_key=True)
    category_id    = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    title          = db.Column(db.String(300), nullable=False)
    slug           = db.Column(db.String(300), unique=True, nullable=False)
    description    = db.Column(db.Text)
    chapter_number = db.Column(db.Integer, default=1)
    created_at     = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    shlokas        = db.relationship("Shloka", backref="chapter", lazy=True,
                                     order_by="Shloka.sort_order", cascade="all, delete-orphan")

    @property
    def total_shlokas(self):
        return Shloka.query.filter_by(chapter_id=self.id, is_published=True).count()


class Shloka(db.Model):
    __tablename__ = "shlokas"
    id                  = db.Column(db.Integer, primary_key=True)
    title               = db.Column(db.String(500), nullable=False)
    slug                = db.Column(db.String(500), unique=True, nullable=False)
    category_id         = db.Column(db.Integer, db.ForeignKey("categories.id"))
    chapter_id          = db.Column(db.Integer, db.ForeignKey("chapters.id"))

    # Video
    video_filename      = db.Column(db.String(500))   # stored in uploads/videos/
    thumbnail_filename  = db.Column(db.String(500))   # stored in uploads/thumbnails/
    duration_seconds    = db.Column(db.Integer, default=0)

    # Content
    shloka_number       = db.Column(db.String(50))
    sanskrit_text       = db.Column(db.Text, nullable=False)
    transliteration     = db.Column(db.Text)
    word_by_word        = db.Column(db.Text)           # JSON string
    translation_english = db.Column(db.Text)
    translation_hindi   = db.Column(db.Text)
    commentary          = db.Column(db.Text)
    pronunciation_guide = db.Column(db.Text)

    # Meta
    difficulty_level    = db.Column(db.String(20), default="beginner")
    tags                = db.Column(db.String(500), default="")
    is_published        = db.Column(db.Boolean, default=False)
    is_featured         = db.Column(db.Boolean, default=False)
    published_at        = db.Column(db.DateTime)
    view_count          = db.Column(db.Integer, default=0)
    sort_order          = db.Column(db.Integer, default=0)
    created_at          = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at          = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                                    onupdate=lambda: datetime.now(timezone.utc))

    comments            = db.relationship("Comment", backref="shloka", lazy=True,
                                          order_by="Comment.created_at.desc()", cascade="all, delete-orphan")
    reactions           = db.relationship("Reaction", backref="shloka", lazy=True, cascade="all, delete-orphan")
    progress_entries    = db.relationship("UserProgress", backref="shloka", lazy=True, cascade="all, delete-orphan")
    bookmarks           = db.relationship("Bookmark", backref="shloka", lazy=True, cascade="all, delete-orphan")

    def get_word_by_word(self):
        if not self.word_by_word:
            return []
        try:
            return json.loads(self.word_by_word)
        except Exception:
            return []

    def get_tags(self):
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    def duration_str(self):
        s = self.duration_seconds or 0
        return f"{s//60}:{s%60:02d}"

    def reaction_count(self, rtype):
        return Reaction.query.filter_by(shloka_id=self.id, reaction_type=rtype).count()

    def total_reactions(self):
        return Reaction.query.filter_by(shloka_id=self.id).count()


class Comment(db.Model):
    __tablename__ = "comments"
    id                = db.Column(db.Integer, primary_key=True)
    shloka_id         = db.Column(db.Integer, db.ForeignKey("shlokas.id"), nullable=False)
    user_id           = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    content           = db.Column(db.Text, nullable=False)
    is_pinned         = db.Column(db.Boolean, default=False)
    parent_comment_id = db.Column(db.Integer, db.ForeignKey("comments.id"))
    like_count        = db.Column(db.Integer, default=0)
    created_at        = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    replies           = db.relationship("Comment", backref=db.backref("parent", remote_side=[id]),
                                        lazy=True, cascade="all, delete-orphan")


class Reaction(db.Model):
    __tablename__ = "reactions"
    id            = db.Column(db.Integer, primary_key=True)
    shloka_id     = db.Column(db.Integer, db.ForeignKey("shlokas.id"), nullable=False)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reaction_type = db.Column(db.String(50), nullable=False)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("shloka_id", "user_id", "reaction_type"),)


class UserProgress(db.Model):
    __tablename__ = "user_progress"
    id              = db.Column(db.Integer, primary_key=True)
    user_id         = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    shloka_id       = db.Column(db.Integer, db.ForeignKey("shlokas.id"), nullable=False)
    watch_percent   = db.Column(db.Integer, default=0)
    is_completed    = db.Column(db.Boolean, default=False)
    completed_at    = db.Column(db.DateTime)
    last_watched_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    watch_count     = db.Column(db.Integer, default=1)
    __table_args__ = (db.UniqueConstraint("user_id", "shloka_id"),)


class Bookmark(db.Model):
    __tablename__ = "bookmarks"
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    shloka_id  = db.Column(db.Integer, db.ForeignKey("shlokas.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "shloka_id"),)


# ─── SEED DATA ────────────────────────────────────────────────────────────────

def seed_database():
    """Populate the DB with sample data on first run."""
    if Category.query.first():
        return  # already seeded

    # Admin user
    admin = User(
        email="admin@shloka.app",
        username="creator",
        display_name="Shloka Creator",
        is_admin=True,
        avatar_initials="SC",
        bio="Sharing the wisdom of Sanskrit shlokas one verse at a time."
    )
    admin.set_password("admin123")
    db.session.add(admin)

    # Demo user
    demo = User(
        email="demo@shloka.app",
        username="sreekar",
        display_name="Sreekar",
        avatar_initials="SR",
        bio="Learning Sanskrit shlokas daily 🙏"
    )
    demo.set_password("demo123")
    db.session.add(demo)
    db.session.flush()

    # Categories
    cats_data = [
        ("Bhagavad Gita",   "bhagavad-gita",   "#C8956C", "#2A1F15", "📖",
         "The eternal dialogue between Arjuna and Lord Krishna on the battlefield of Kurukshetra — a timeless guide to dharma, karma, and liberation."),
        ("Hanuman Chalisa", "hanuman-chalisa",  "#D4700A", "#1F1508", "🙏",
         "Tulsidas's 40-verse devotional hymn in praise of Lord Hanuman — pure bhakti in every chaupai."),
        ("Ramayana",        "ramayana",         "#7B9E3E", "#121A09", "🌺",
         "Valmiki's immortal epic — the journey of Rama, Sita, and the eternal victory of dharma over adharma."),
        ("Upanishads",      "upanishads",       "#5B8ED6", "#0D1A2E", "🕉️",
         "Ancient philosophical dialogues exploring the ultimate nature of Brahman, Atman, and moksha."),
    ]
    categories = {}
    for name, slug, color, bg, icon, desc in cats_data:
        c = Category(name=name, slug=slug, color_accent=color, color_bg=bg, icon=icon, description=desc)
        db.session.add(c)
        categories[slug] = c
    db.session.flush()

    # Chapters for BG
    bg_chapters_data = [
        (1, "Arjuna's Dilemma",         "bg-ch-1",  "Arjuna surveys both armies and is overwhelmed with grief."),
        (2, "Sankhya Yoga",             "bg-ch-2",  "Krishna's first major discourse on the immortal soul and duty."),
        (3, "Karma Yoga",               "bg-ch-3",  "The path of selfless action and one's duty in the world."),
        (4, "Jnana Karma Sanyasa Yoga", "bg-ch-4",  "Knowledge combined with renunciation of fruits of action."),
        (18,"Liberation Through Renunciation","bg-ch-18","The final and most comprehensive chapter summarising all paths."),
    ]
    bg_chapters = {}
    for num, title, slug, desc in bg_chapters_data:
        ch = Chapter(category_id=categories["bhagavad-gita"].id,
                     title=title, slug=slug, chapter_number=num, description=desc)
        db.session.add(ch)
        bg_chapters[num] = ch
    db.session.flush()

    # Chapters for HC
    hc_ch = Chapter(category_id=categories["hanuman-chalisa"].id,
                    title="Hanuman Chalisa", slug="hc-ch-1", chapter_number=1,
                    description="All 40 chaupais and 2 dohas of the Hanuman Chalisa.")
    db.session.add(hc_ch)
    db.session.flush()

    # ── Shlokas ──────────────────────────────────────────────────────────────
    shlokas_data = [
        # (title, slug, chapter_key, shloka_num, sanskrit, translit, translation, commentary, difficulty, tags, duration, featured)
        (
            "BG 1.1 — Dhritarashtra's Question",
            "bg-1-1",
            ("bhagavad-gita", 1),
            "1.1",
            "धृतराष्ट्र उवाच।\nधर्मक्षेत्रे कुरुक्षेत्रे समवेता युयुत्सवः।\nमामकाः पाण्डवाश्चैव किमकुर्वत सञ्जय॥",
            "dhṛtarāṣṭra uvāca |\ndharma-kṣetre kuru-kṣetre samavetā yuyutsavaḥ |\nmāmakāḥ pāṇḍavāś caiva kim akurvata sañjaya ||",
            "Dhritarashtra said: O Sanjaya, after assembling in the place of pilgrimage at Kurukshetra, what did my sons and the sons of Pandu do, being desirous to fight?",
            "The Bhagavad Gita opens with the blind king Dhritarashtra asking his minister Sanjaya to narrate the events on the battlefield of Kurukshetra. The very first word — 'dharma-kshetra' — sets the stage. Though asking about a physical battlefield, the question is deeply metaphysical: what happens when duty (dharma) and desire (kama) clash? The 'my sons' versus 'sons of Pandu' framing reveals Dhritarashtra's partiality — a subtle but profound character note from the very opening verse.",
            "beginner",
            "opening,kurukshetra,dharma,chapter-1",
            252, False
        ),
        (
            "BG 2.47 — Nishkama Karma",
            "bg-2-47",
            ("bhagavad-gita", 2),
            "2.47",
            "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन।\nमा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि॥",
            "karmaṇy evādhikāras te mā phaleṣu kadācana |\nmā karma-phala-hetur bhūr mā te saṅgo'stv akarmaṇi ||",
            "You have a right to perform your prescribed duties, but you are not entitled to the fruits of your actions. Never consider yourself the cause of the results of your activities, and never be attached to not doing your duty.",
            "This is one of the most profound and frequently quoted verses of the Bhagavad Gita — the very heart of Karma Yoga. Krishna gives Arjuna (and humanity) three precise instructions: (1) Your authority extends only to action, never to its results. (2) Do not become the ego-driven cause of your actions' fruits. (3) Do not use the desire to avoid results as an excuse for inaction.\n\nThis teaching liberates the practitioner from anxiety, ego-identification, and attachment. When we act without craving outcomes, action becomes pure, focused, and sustainable. It is the antidote to both ambition and laziness.",
            "beginner",
            "karma,dharma,detachment,nishkama,yoga,chapter-2,famous",
            272, True
        ),
        (
            "BG 2.20 — The Eternal Soul",
            "bg-2-20",
            ("bhagavad-gita", 2),
            "2.20",
            "न जायते म्रियते वा कदाचिन्\nनायं भूत्वा भविता वा न भूयः।\nअजो नित्यः शाश्वतोऽयं पुराणो\nन हन्यते हन्यमाने शरीरे॥",
            "na jāyate mriyate vā kadācin\nnāyaṃ bhūtvā bhavitā vā na bhūyaḥ |\najo nityaḥ śāśvato'yaṃ purāṇo\nna hanyate hanyamāne śarīre ||",
            "The soul is never born nor does it die. It has not come into being, does not come into being, and will not come into being. It is unborn, eternal, ever-existing, and ancient. It is not slain when the body is slain.",
            "Krishna teaches the fundamental Vedantic truth about the Atman (soul). This verse directly addresses Arjuna's grief over killing his relatives in battle. If the soul is eternal and indestructible, then what is there to grieve? The soul cannot be cut by weapons, burned by fire, wetted by water, or dried by wind (as the subsequent verses state). This understanding — that we are not the body but the eternal soul within — is the foundation of all spiritual practice in the Gita.",
            "intermediate",
            "atman,soul,eternal,death,chapter-2,metaphysics",
            318, False
        ),
        (
            "BG 4.7 — Whenever Dharma Declines",
            "bg-4-7",
            ("bhagavad-gita", 4),
            "4.7",
            "यदा यदा हि धर्मस्य ग्लानिर्भवति भारत।\nअभ्युत्थानमधर्मस्य तदात्मानं सृजाम्यहम्॥",
            "yadā yadā hi dharmasya glānir bhavati bhārata |\nabhyutthānam adharmasya tadātmānaṃ sṛjāmy aham ||",
            "Whenever there is a decline in righteousness (dharma) and a rise in unrighteousness, O Bharata (Arjuna), at that time I manifest myself.",
            "This is Krishna's declaration of the divine principle of avatara — the descent of the Divine into material form whenever the cosmic balance between dharma (order) and adharma (chaos) tips dangerously. The verse implies that this is not a one-time event but a recurring cosmic law. Every age has its messengers, avatars, and reformers. The next verse (4.8) completes this: 'To deliver the pious, to annihilate the miscreants, and to reestablish dharma, I appear millennium after millennium.'",
            "beginner",
            "avatar,dharma,krishna,incarnation,chapter-4,famous",
            290, False
        ),
        (
            "BG 18.66 — The Final Teaching",
            "bg-18-66",
            ("bhagavad-gita", 18),
            "18.66",
            "सर्वधर्मान्परित्यज्य मामेकं शरणं व्रज।\nअहं त्वा सर्वपापेभ्यो मोक्षयिष्यामि मा शुचः॥",
            "sarva-dharmān parityajya mām ekaṃ śaraṇaṃ vraja |\nahaṃ tvā sarva-pāpebhyo mokṣayiṣyāmi mā śucaḥ ||",
            "Abandon all varieties of dharma and simply surrender unto Me. I shall deliver you from all sinful reactions; do not fear.",
            "This is the 'charamashloka' — the ultimate, final teaching of the Bhagavad Gita. After 18 chapters of elaborate philosophy covering karma yoga, jnana yoga, bhakti yoga, raja yoga, and sankhya, Krishna distills everything into a single instruction: surrender. Not to any rule, system, or ritual — but to the Divine itself. This verse is considered the most important by many schools of Vaishnavism, particularly the Sri Sampradaya of Ramanujacharya, who wrote extensive commentary on these words.",
            "advanced",
            "surrender,moksha,liberation,bhakti,chapter-18,charamashloka,famous",
            390, False
        ),
        (
            "HC 1 — Opening Doha",
            "hc-1",
            ("hanuman-chalisa", 1),
            "Doha 1",
            "श्रीगुरु चरन सरोज रज निज मनु मुकुरु सुधारि।\nबरनउँ रघुबर बिमल जसु जो दायकु फल चारि॥",
            "śrī guru carana saroja raja nija manu mukuru sudhāri |\nbaranauṃ raghubara bimala jasu jo dāyaku phala cāri ||",
            "After purifying the mirror of my mind with the pollen dust of the holy Guru's lotus feet, I narrate the pure glory of Raghuvara (Lord Rama), which bestows all four fruits of life.",
            "Tulsidas begins the Hanuman Chalisa with a traditional invocation — cleaning the mind (the mirror) with the grace of the Guru before singing divine praise. The 'four fruits' (phala chari) refers to the four goals of human life in Hindu philosophy: Dharma (righteousness), Artha (prosperity), Kama (desire), and Moksha (liberation). By meditating on Hanuman — who is the epitome of devotion to Rama — one can attain all four. This opening verse sets the devotional tone that permeates all 40 chaupais that follow.",
            "beginner",
            "hanuman,guru,rama,devotion,opening,bhakti",
            165, False
        ),
        (
            "HC 4 — Wisdom and Virtue",
            "hc-4",
            ("hanuman-chalisa", 1),
            "Chaupai 4",
            "बुद्धिहीन तनु जानिके सुमिरौं पवन-कुमार।\nबल बुधि बिद्या देहु मोहिं हरहु कलेस बिकार॥",
            "buddhihīna tanu jānike sumiraun pavana-kumāra |\nbala budhi bidyā dehu mohin harahu kalesa bikāra ||",
            "Knowing myself to be without intelligence, I remember you, O Son of the Wind (Hanuman). Grant me strength, wisdom, and knowledge, and remove my sorrows and faults.",
            "This verse represents one of the most honest and humble forms of prayer. The devotee acknowledges their own limitations openly — 'I am without intelligence' — and approaches Hanuman not with pride but with complete surrender. Hanuman is invoked in his form as 'Pavan Kumar' — Son of the Wind God Vayu — emphasizing his boundless energy and speed of thought. The request is threefold: bala (physical/mental strength), budhi (intelligence), and vidya (knowledge) — the three pillars of a complete human life.",
            "beginner",
            "hanuman,wisdom,prayer,devotion,strength,humility",
            195, False
        ),
    ]

    for (title, slug, (cat_slug, ch_num), shloka_num, sanskrit, translit,
         translation, commentary, difficulty, tags, duration, featured) in shlokas_data:

        cat = categories[cat_slug]
        if cat_slug == "bhagavad-gita":
            chapter = bg_chapters.get(ch_num)
        else:
            chapter = hc_ch

        # word-by-word for BG 2.47
        wbw = None
        if slug == "bg-2-47":
            wbw = json.dumps([
                {"word": "कर्मणि", "translit": "karmaṇi", "meaning": "in action / in duties"},
                {"word": "एव",    "translit": "eva",     "meaning": "certainly / indeed"},
                {"word": "अधिकारः","translit":"adhikāraḥ","meaning":"right / authority"},
                {"word": "ते",    "translit": "te",      "meaning": "your"},
                {"word": "मा",    "translit": "mā",      "meaning": "never / not"},
                {"word": "फलेषु", "translit": "phaleṣu", "meaning": "in the fruits / results"},
                {"word": "कदाचन","translit": "kadācana", "meaning": "at any time"},
            ])

        s = Shloka(
            title=title, slug=slug,
            category_id=cat.id,
            chapter_id=chapter.id if chapter else None,
            shloka_number=shloka_num,
            sanskrit_text=sanskrit,
            transliteration=translit,
            word_by_word=wbw,
            translation_english=translation,
            commentary=commentary,
            difficulty_level=difficulty,
            tags=tags,
            duration_seconds=duration,
            is_published=True,
            is_featured=featured,
            published_at=datetime.now(timezone.utc),
            view_count=0,
            sort_order=0,
        )
        db.session.add(s)

    db.session.flush()

    # Sample progress for demo user
    first_shloka = Shloka.query.filter_by(slug="bg-2-47").first()
    if first_shloka:
        p = UserProgress(user_id=demo.id, shloka_id=first_shloka.id,
                         watch_percent=100, is_completed=True,
                         completed_at=datetime.now(timezone.utc), watch_count=3)
        db.session.add(p)

    db.session.commit()
    print("✅  Database seeded with sample data.")
