"""
Shared syllabus topic taxonomy used for ingestion and template deck seeding.
"""

TOPIC_RULES: list[tuple[str, str]] = [
    ("adavu", "Adavus"),
    ("aharya", "Aharya Abhinaya"),
    ("abhinaya", "Abhinaya"),
    ("bhagavatamela", "Bhagavatamela"),
    ("dasi attam", "Dasi Attam"),
    ("folk", "Folk Dances"),
    ("classical", "Classical Dances"),
    ("comparison", "Dance Forms"),
    ("tala", "Tala"),
    ("tandava", "Tandava Lasya"),
    ("lasya", "Tandava Lasya"),
    ("tanjavur", "Tanjavur Quartet"),
    ("music", "Music and Instruments"),
    ("instrument", "Music and Instruments"),
    ("sculpture", "Dance Sculptures"),
    ("dance item", "Dance Items"),
    ("preceptor", "Preceptors"),
    ("dancer", "Preceptors"),
    ("treatise", "Treatises"),
    ("exercise", "Exercises"),
    ("sabha", "Sabha"),
    ("mudra", "Mudras"),
    ("gesture", "Mudras"),
    ("viniyoga", "Mudras"),
    ("beda", "Bhedas"),
    ("bheda", "Bhedas"),
    ("bharatanatyam", "Bharatanatyam"),
]

SYLLABUS_TOPICS: list[str] = sorted({topic for _, topic in TOPIC_RULES})
TEMPLATE_LEVELS: list[str] = ["Junior", "Senior"]

try:
    from curriculum import infer_subtopic, load_hierarchy, topic_parent
except ImportError:
    infer_subtopic = None  # type: ignore
    load_hierarchy = None  # type: ignore
    topic_parent = None  # type: ignore


def syllabus_unit_for(topic: str) -> str:
    if topic_parent:
        parent = topic_parent(topic)
        if parent:
            return parent
    return topic or ""


def subtopic_for(text: str, topic: str) -> str:
    if infer_subtopic:
        return infer_subtopic(text, topic)
    return ""
