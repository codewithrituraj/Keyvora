"""SEO metadata, JSON-LD structured data, sitemap, and robots helpers."""

from dataclasses import dataclass, field
import json
from typing import Any


@dataclass(frozen=True)
class FAQItem:
    """Single FAQ entry rendered in HTML and FAQPage JSON-LD."""

    question: str
    answer: str


@dataclass(frozen=True)
class PageSEO:
    """SEO and page configuration for a server-rendered route."""

    path: str
    title: str
    description: str
    h1: str
    subtitle: str
    default_level: str = "beginner"
    default_duration: int = 60
    default_language: str = "python"
    custom_mode: bool = False
    is_test_page: bool = True
    faqs: tuple[FAQItem, ...] = field(default_factory=tuple)
    guide_heading: str = ""
    guide_paragraphs: tuple[str, ...] = field(default_factory=tuple)


COMMON_TEST_FAQS: tuple[FAQItem, ...] = (
    FAQItem(
        question="How does the Keyvora typing speed test work?",
        answer=(
            "Choose a duration between 60 and 300 seconds and pick Beginner, Learner, "
            "Master, or Custom text. The timer starts automatically on your first "
            "keystroke and calculates live WPM, raw WPM, accuracy, and consistency."
        ),
    ),
    FAQItem(
        question="How is WPM calculated on Keyvora?",
        answer=(
            "Net WPM uses the standard 5-character word formula: (correct characters / 5) "
            "divided by elapsed minutes. Raw WPM includes all typed characters."
        ),
    ),
    FAQItem(
        question="Do I need an account to save my personal best?",
        answer=(
            "No. Keyvora runs without any login or required database. Your personal bests "
            "for each level and duration combination are saved locally in your browser."
        ),
    ),
)

PAGES: dict[str, PageSEO] = {
    "/": PageSEO(
        path="/",
        title="Keyvora — Free Minimal Typing Speed Test (60s to 5 Minutes)",
        description=(
            "Test and improve your typing speed with Keyvora. Zero-latency client-side "
            "typing engine with Beginner, Learner, Master, and Custom text modes from 60s to 5 minutes."
        ),
        h1="Keyvora Typing Speed Test",
        subtitle="Minimal, distraction-free WPM & accuracy test. Start typing to begin.",
        default_level="beginner",
        default_duration=60,
        faqs=COMMON_TEST_FAQS,
        guide_heading="Practice Smarter with Distraction-Free Typing",
        guide_paragraphs=(
            "Keyvora is built for speed and focus. Every keystroke is measured locally in your "
            "browser with zero network latency, so your rhythm is never interrupted.",
            "Choose durations from 60 seconds up to 5 minutes (300 seconds), switch between "
            "Beginner, Learner, and Master vocabularies, or paste your own custom passage.",
        ),
    ),
    "/typing-test": PageSEO(
        path="/typing-test",
        title="Online Typing Test — Measure WPM & Accuracy | Keyvora",
        description=(
            "Take a fast, accurate online typing test from 60 seconds to 5 minutes. "
            "Track net WPM, raw WPM, accuracy, consistency, and personal bests."
        ),
        h1="Online Typing Speed Test",
        subtitle="Measure your words per minute (WPM), accuracy, and typing consistency.",
        default_level="beginner",
        default_duration=60,
        faqs=COMMON_TEST_FAQS,
        guide_heading="Why Take a Timed Typing Test?",
        guide_paragraphs=(
            "Regular timed typing practice builds muscle memory and reduces subconscious "
            "hesitation between common letter combinations.",
            "Use the 60-second test for quick daily warmups, or step up to 180–300 seconds "
            "to measure endurance and sustained accuracy.",
        ),
    ),
    "/beginner-typing-test": PageSEO(
        path="/beginner-typing-test",
        title="Beginner Typing Test — Easy Lowercase Words | Keyvora",
        description=(
            "Practice typing with short, common 2–5 letter lowercase words and no "
            "punctuation. Ideal for building foundational speed and finger placement."
        ),
        h1="Beginner Typing Test",
        subtitle="Short, everyday lowercase words (2–5 letters) with no punctuation or numbers.",
        default_level="beginner",
        default_duration=60,
        faqs=(
            FAQItem(
                question="What words are included in the Beginner typing test?",
                answer=(
                    "The Beginner level uses over 500 common everyday English words between "
                    "2 and 5 letters, all lowercase, with no punctuation or numbers."
                ),
            ),
            FAQItem(
                question="What is a good beginner WPM?",
                answer=(
                    "Most new touch typists start around 25–35 WPM. With steady daily "
                    "practice focusing on accuracy first, reaching 45–60 WPM is a realistic milestone."
                ),
            ),
            COMMON_TEST_FAQS[2],
        ),
        guide_heading="Building Touch-Typing Fundamentals",
        guide_paragraphs=(
            "Focus on keeping your fingers on the home row (ASDF and JKL;) and avoiding "
            "looking down at the keyboard, even if your speed temporarily dips.",
            "Aim for 95%+ accuracy before pushing for higher WPM—clean keystrokes naturally "
            "compound into faster speeds.",
        ),
    ),
    "/learner-typing-test": PageSEO(
        path="/learner-typing-test",
        title="Learner Typing Test — Medium Words & Punctuation | Keyvora",
        description=(
            "Step up your typing skills with 4–8 letter words, occasional capital letters, "
            "commas, and full stops. Track your WPM and consistency on Keyvora."
        ),
        h1="Learner Typing Test",
        subtitle="Medium 4–8 letter words with occasional capitals, commas, and full stops.",
        default_level="learner",
        default_duration=90,
        faqs=(
            FAQItem(
                question="How is the Learner level different from Beginner?",
                answer=(
                    "Learner introduces longer 4–8 letter vocabulary along with occasional "
                    "capitalized words, commas, and periods to simulate real-world writing."
                ),
            ),
            FAQItem(
                question="Which Shift key should I use for capital letters?",
                answer=(
                    "Use the opposite-hand Shift key: left Shift for right-hand letters and "
                    "right Shift for left-hand letters to keep your wrists balanced."
                ),
            ),
            COMMON_TEST_FAQS[1],
        ),
        guide_heading="Bridging Speed and Real-World Punctuation",
        guide_paragraphs=(
            "Real writing requires smooth transitions to the Shift key, comma, and period "
            "without breaking your typing cadence.",
            "The Learner mode trains these transitions across 90-second and longer sessions "
            "so punctuation becomes second nature.",
        ),
    ),
    "/master-typing-test": PageSEO(
        path="/master-typing-test",
        title="Master Typing Test — Complex Words, Symbols & Numbers | Keyvora",
        description=(
            "Challenge your typing accuracy with uncommon words, quotes, hyphens, semicolons, "
            "brackets, numbers, and mixed capitalization on Keyvora."
        ),
        h1="Master Typing Test",
        subtitle="Uncommon vocabulary, full punctuation, numbers, and tricky letter combinations.",
        default_level="master",
        default_duration=120,
        faqs=(
            FAQItem(
                question="What makes the Master typing test challenging?",
                answer=(
                    "Master mode combines longer uncommon words with quotes, hyphens, "
                    "semicolons, brackets, numbers, and mixed capitalization."
                ),
            ),
            FAQItem(
                question="Who is Master mode designed for?",
                answer=(
                    "Software engineers, technical writers, and experienced typists who want "
                    "to sharpen accuracy across symbols, numbers, and complex spelling."
                ),
            ),
            COMMON_TEST_FAQS[1],
        ),
        guide_heading="Mastering Symbols, Numbers, and Complex Rhythm",
        guide_paragraphs=(
            "Typing code or technical prose demands precision on brackets, semicolons, "
            "hyphens, and number rows without glancing down.",
            "Use Master mode to identify which symbol reaches slow down your WPM and "
            "monitor your consistency score over time.",
        ),
    ),
    "/5-minute-typing-test": PageSEO(
        path="/5-minute-typing-test",
        title="5 Minute Typing Test (300 Seconds) — Endurance WPM | Keyvora",
        description=(
            "Take a full 5-minute (300-second) typing endurance test on Keyvora. Measure "
            "sustained WPM, accuracy, and consistency with live WPM-over-time charts."
        ),
        h1="5-Minute Typing Test",
        subtitle="300 seconds of continuous typing to measure true endurance and consistency.",
        default_level="learner",
        default_duration=300,
        faqs=(
            FAQItem(
                question="Why take a 5-minute typing test instead of 1 minute?",
                answer=(
                    "Short 60-second bursts can mask fatigue and inconsistency. A 300-second "
                    "test reveals your true sustainable WPM and accuracy over longer work."
                ),
            ),
            FAQItem(
                question="Will I run out of words during a 5-minute test?",
                answer=(
                    "No. Keyvora automatically appends fresh shuffled words as you approach "
                    "the end of the visible queue so you never run out of text."
                ),
            ),
            COMMON_TEST_FAQS[1],
        ),
        guide_heading="Endurance Typing and Consistency",
        guide_paragraphs=(
            "A 300-second session is the gold standard for administrative, transcription, "
            "and professional typing assessments.",
            "Watch your WPM-over-time chart after finishing to see whether your pace stays "
            "steady or dips in the final two minutes.",
        ),
    ),
    "/custom-text-typing-test": PageSEO(
        path="/custom-text-typing-test",
        title="Custom Text Typing Test — Practice Any Passage | Keyvora",
        description=(
            "Paste your own article, notes, or study material and practice typing it with "
            "live WPM, accuracy, and consistency tracking on Keyvora."
        ),
        h1="Custom Text Typing Test",
        subtitle="Paste any text below to practice with your own words, quotes, or study notes.",
        default_level="beginner",
        default_duration=120,
        custom_mode=True,
        faqs=(
            FAQItem(
                question="How does Custom Text mode handle formatting?",
                answer=(
                    "Keyvora trims leading and trailing spaces, collapses extra whitespace, "
                    "and sanitizes input safely in your browser before starting."
                ),
            ),
            FAQItem(
                question="When does a Custom Text test end?",
                answer=(
                    "The test ends automatically as soon as you finish typing the entire "
                    "passage or when the selected timer reaches zero."
                ),
            ),
            COMMON_TEST_FAQS[2],
        ),
        guide_heading="Practice What You Actually Type",
        guide_paragraphs=(
            "Custom text mode lets you rehearse domain-specific vocabulary, prose, or "
            "study material while still getting full WPM, accuracy, and chart feedback.",
        ),
    ),
    "/about": PageSEO(
        path="/about",
        title="About Keyvora — Fast, Minimal Typing Speed Test",
        description=(
            "Learn about Keyvora, a lightweight, privacy-friendly typing speed test "
            "built for zero keystroke latency and distraction-free practice."
        ),
        h1="About Keyvora",
        subtitle="A fast, minimal typing speed test designed for focus and zero latency.",
        is_test_page=False,
    ),
    "/how-wpm-is-calculated": PageSEO(
        path="/how-wpm-is-calculated",
        title="How WPM, Raw WPM, Accuracy & Consistency Are Calculated | Keyvora",
        description=(
            "Understand the exact formulas behind Keyvora's net WPM, raw WPM, accuracy "
            "percentage, and typing consistency score."
        ),
        h1="How WPM Is Calculated",
        subtitle="Transparent formulas for Net WPM, Raw WPM, Accuracy, and Consistency.",
        is_test_page=False,
    ),
    "/developer-typing-test": PageSEO(
        path="/developer-typing-test",
        title="Developer Typing Test — Practice Code, Brackets & Symbols | Keyvora",
        description=(
            "Practice typing real code snippets in Python, JavaScript, Java, C++, SQL, "
            "HTML/CSS, and Terminal commands. Track WPM, symbol accuracy, and key heatmaps."
        ),
        h1="Developer Typing Test",
        subtitle="Real code snippets with brackets, quotes, indentation, and symbol accuracy.",
        default_level="developer",
        default_duration=60,
        default_language="python",
        faqs=(
            FAQItem(
                question="What languages are supported in Developer Mode?",
                answer=(
                    "Keyvora Developer Mode supports Python, JavaScript, Java, C++, SQL, "
                    "HTML/CSS, and Terminal & Git commands."
                ),
            ),
            FAQItem(
                question="How does symbol accuracy work?",
                answer=(
                    "Symbol accuracy measures your accuracy specifically on non-alphanumeric "
                    "characters such as brackets, quotes, semicolons, and operators."
                ),
            ),
            COMMON_TEST_FAQS[2],
        ),
        guide_heading="Build Muscle Memory for Code & Symbols",
        guide_paragraphs=(
            "Coding speed depends heavily on clean reaches for brackets, quotes, operators, "
            "and indentation. Use Tab for indentation and Enter for newlines.",
        ),
    ),
    "/python-typing-test": PageSEO(
        path="/python-typing-test",
        title="Python Typing Test — Practice Python Syntax & Indentation | Keyvora",
        description=(
            "Improve your Python coding speed with realistic snippets, list comprehensions, "
            "type hints, and indentation practice on Keyvora."
        ),
        h1="Python Typing Test",
        subtitle="Practice Python functions, comprehensions, type hints, and indentation.",
        default_level="developer",
        default_duration=60,
        default_language="python",
        faqs=COMMON_TEST_FAQS,
        guide_heading="Faster Python Coding Through Muscle Memory",
        guide_paragraphs=(
            "Sharpen your accuracy on colons, underscores, brackets, and 4-space indentation "
            "with realistic Python snippets.",
        ),
    ),
    "/javascript-typing-test": PageSEO(
        path="/javascript-typing-test",
        title="JavaScript Typing Test — Arrow Functions, Async & Braces | Keyvora",
        description=(
            "Practice typing modern JavaScript snippets including arrow functions, async/await, "
            "destructuring, and template literals on Keyvora."
        ),
        h1="JavaScript Typing Test",
        subtitle="Practice modern JS syntax: arrow functions, async/await, and destructuring.",
        default_level="developer",
        default_duration=60,
        default_language="javascript",
        faqs=COMMON_TEST_FAQS,
        guide_heading="Master JavaScript Braces, Arrows, and Quotes",
        guide_paragraphs=(
            "JavaScript relies heavily on curly braces, parentheses, arrow operators (=>), "
            "and template literals. Track your symbol accuracy after every run.",
        ),
    ),
    "/cpp-typing-test": PageSEO(
        path="/cpp-typing-test",
        title="C++ Typing Test — Templates, Pointers & STL Syntax | Keyvora",
        description=(
            "Practice typing C++ code snippets with templates, namespaces, pointers, and "
            "STL containers while tracking WPM and symbol accuracy."
        ),
        h1="C++ Typing Test",
        subtitle="Practice C++ syntax: templates, scope resolution (::), pointers, and STL.",
        default_level="developer",
        default_duration=60,
        default_language="cpp",
        faqs=COMMON_TEST_FAQS,
        guide_heading="Precision Typing for C++ Symbols",
        guide_paragraphs=(
            "Build speed on angle brackets, colons, semicolons, and pointer operators "
            "without breaking your flow.",
        ),
    ),
    "/progress": PageSEO(
        path="/progress",
        title="My Progress — WPM Timeline, Heatmap, Streaks & Badges | Keyvora",
        description=(
            "View your Keyvora typing speed timeline, personal bests, activity calendar, "
            "cumulative QWERTY keyboard heatmap, XP level, and unlocked badges."
        ),
        h1="My Progress",
        subtitle="Your WPM timeline, personal bests, keyboard heatmap, streak, and badges.",
        is_test_page=False,
    ),
    "/typing-battle": PageSEO(
        path="/typing-battle",
        title="1v1 Typing Battle — Real-Time Private Typing Races | Keyvora",
        description=(
            "Challenge friends to a real-time 1v1 typing battle on Keyvora. Create a private "
            "room code, race head-to-head with live WPM progress bars, and earn XP and badges."
        ),
        h1="1v1 Typing Battle",
        subtitle="Challenge a friend in a private real-time typing race with live WPM progress.",
        is_test_page=False,
        faqs=(
            FAQItem(
                question="How does 1v1 Typing Battle work on Keyvora?",
                answer=(
                    "Create a private room, choose Beginner, Learner, Master, or Developer mode, "
                    "and pick Race to Finish or Timed (30s or 60s). Share the 6-character code or "
                    "invite link with a friend, ready up, and race after the 3-2-1 countdown."
                ),
            ),
            FAQItem(
                question="Do I need an account to play a 1v1 Typing Battle?",
                answer=(
                    "No. Guests can create and join rooms immediately with an editable display name. "
                    "Signed-in users also save their battle history, win rate, XP, and battle badges."
                ),
            ),
            FAQItem(
                question="How is the winner decided?",
                answer=(
                    "The server is authoritative. In Race mode, the first player to complete the passage "
                    "with at least 90% accuracy wins. In Timed mode, the highest WPM x accuracy score wins."
                ),
            ),
        ),
        guide_heading="Head-to-Head Real-Time Typing Races",
        guide_paragraphs=(
            "Keyvora 1v1 Typing Battle pairs two players in a private room over low-latency WebSockets. "
            "Both players receive the exact same server-generated passage simultaneously when the countdown ends.",
            "Track your opponent's live progress bar and WPM without visual distraction, rematch with fresh "
            "text in one click, and unlock First Blood, Battle Ready, and Undefeated badges when signed in.",
        ),
    ),
}

INTERNAL_LINKS: tuple[tuple[str, str], ...] = (
    ("/typing-test", "Typing Test"),
    ("/typing-battle", "1v1 Typing Battle"),
    ("/beginner-typing-test", "Beginner Test"),
    ("/learner-typing-test", "Learner Test"),
    ("/master-typing-test", "Master Test"),
    ("/developer-typing-test", "Developer Mode"),
    ("/python-typing-test", "Python Test"),
    ("/javascript-typing-test", "JavaScript Test"),
    ("/cpp-typing-test", "C++ Test"),
    ("/5-minute-typing-test", "5-Minute Test"),
    ("/custom-text-typing-test", "Custom Text"),
    ("/progress", "My Progress"),
    ("/how-wpm-is-calculated", "How WPM Works"),
    ("/about", "About"),
)


def build_json_ld(page: PageSEO, base_url: str) -> str:
    """Build JSON-LD structured data script content for the given page."""
    base = base_url.rstrip("/")
    canonical = f"{base}{page.path}"
    items: list[dict[str, Any]] = [
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Keyvora",
            "url": f"{base}/",
            "description": "Fast, minimal typing speed test inspired by Monkeytype.",
        }
    ]

    if page.is_test_page:
        items.append(
            {
                "@context": "https://schema.org",
                "@type": "WebApplication",
                "name": page.h1,
                "url": canonical,
                "applicationCategory": "EducationalApplication",
                "operatingSystem": "Any",
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": "USD",
                },
                "description": page.description,
            }
        )

    if page.faqs:
        items.append(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": faq.question,
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": faq.answer,
                        },
                    }
                    for faq in page.faqs
                ],
            }
        )

    return json.dumps(items, ensure_ascii=False)


def build_sitemap_xml(base_url: str) -> str:
    """Generate XML sitemap for all public Keyvora pages."""
    base = base_url.rstrip("/")
    urls = []
    for path in PAGES:
        priority = "1.0" if path == "/" else ("0.9" if PAGES[path].is_test_page else "0.7")
        urls.append(
            f"  <url>\n"
            f"    <loc>{base}{path}</loc>\n"
            f"    <changefreq>weekly</changefreq>\n"
            f"    <priority>{priority}</priority>\n"
            f"  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def build_robots_txt(base_url: str) -> str:
    """Generate robots.txt pointing crawlers to sitemap.xml."""
    base = base_url.rstrip("/")
    return f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n"
