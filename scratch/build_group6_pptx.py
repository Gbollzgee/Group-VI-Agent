"""
Professional 8-Member PowerPoint Presentation Generator for Group 6 AI Project.
Saves to C:\\Users\\Laptop\\OneDrive\\Desktop\\Group_6_AI_Project_Presentation.pptx
"""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

# Palette: Deep Navy/Slate + Indigo + Cyan + White
BG_DARK = RGBColor(15, 23, 42)       # #0F172A
CARD_BG = RGBColor(30, 41, 59)       # #1E293B
ACCENT_CYAN = RGBColor(56, 189, 248) # #38BDF8
ACCENT_INDIGO = RGBColor(99, 102, 241) # #6366F1
TEXT_WHITE = RGBColor(248, 250, 252) # #F8FAFC
TEXT_MUTED = RGBColor(148, 163, 184) # #94A3B8

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank_layout = prs.slide_layouts[6]


def set_bg(slide):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = BG_DARK


def add_header(slide, title_text, subtitle_text, slide_num, presenter=None):
    # Top accent line
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(0.45), Inches(0.08), Inches(0.75))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT_CYAN
    bar.line.fill.background()

    # Title
    tb = slide.shapes.add_textbox(Inches(0.82), Inches(0.38), Inches(9.5), Inches(0.55))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title_text
    r.font.name = "Segoe UI"
    r.font.size = Pt(26)
    r.font.bold = True
    r.font.color.rgb = TEXT_WHITE

    # Subtitle
    sb = slide.shapes.add_textbox(Inches(0.82), Inches(0.92), Inches(9.5), Inches(0.35))
    stf = sb.text_frame
    sp = stf.paragraphs[0]
    sr = sp.add_run()
    sr.text = subtitle_text
    sr.font.name = "Segoe UI"
    sr.font.size = Pt(13)
    sr.font.color.rgb = ACCENT_CYAN

    # Presenter badge (top-right)
    if presenter:
        pb = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.6), Inches(0.42), Inches(3.15), Inches(0.52))
        pb.fill.solid()
        pb.fill.fore_color.rgb = CARD_BG
        pb.line.color.rgb = ACCENT_INDIGO
        pb.line.width = Pt(1.2)
        ptf = pb.text_frame
        ptf.word_wrap = True
        pp = ptf.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        pr = pp.add_run()
        pr.text = f"Presenter: {presenter}"
        pr.font.name = "Segoe UI"
        pr.font.size = Pt(10.5)
        pr.font.bold = True
        pr.font.color.rgb = TEXT_WHITE

    # Footer
    fb = slide.shapes.add_textbox(Inches(0.6), Inches(7.05), Inches(10.0), Inches(0.3))
    fp = fb.text_frame.paragraphs[0]
    fr = fp.add_run()
    fr.text = "Group 6 Autonomous AI Web Agent  |  CSC 309 Artificial Intelligence  |  Joseph Ayo Babalola University"
    fr.font.name = "Segoe UI"
    fr.font.size = Pt(10)
    fr.font.color.rgb = TEXT_MUTED

    nb = slide.shapes.add_textbox(Inches(12.0), Inches(7.05), Inches(0.75), Inches(0.3))
    np = nb.text_frame.paragraphs[0]
    np.alignment = PP_ALIGN.RIGHT
    nr = np.add_run()
    nr.text = str(slide_num)
    nr.font.name = "Segoe UI"
    nr.font.size = Pt(10.5)
    nr.font.bold = True
    nr.font.color.rgb = ACCENT_CYAN


def add_card(slide, left, top, width, height, title, bullets, accent=ACCENT_CYAN):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.fill.solid()
    card.fill.fore_color.rgb = CARD_BG
    card.line.color.rgb = RGBColor(51, 65, 85)
    card.line.width = Pt(1)

    stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.07), Inches(height))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = accent
    stripe.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.22), Inches(top + 0.16), Inches(width - 0.35), Inches(height - 0.28))
    tf = tb.text_frame
    tf.word_wrap = True

    p0 = tf.paragraphs[0]
    r0 = p0.add_run()
    r0.text = title
    r0.font.name = "Segoe UI"
    r0.font.size = Pt(15)
    r0.font.bold = True
    r0.font.color.rgb = TEXT_WHITE
    p0.space_after = Pt(8)

    for b in bullets:
        p = tf.add_paragraph()
        r = p.add_run()
        r.text = f"•  {b}"
        r.font.name = "Segoe UI"
        r.font.size = Pt(12)
        r.font.color.rgb = TEXT_MUTED
        p.space_after = Pt(5)


# ============================================================
# SLIDE 1: TITLE SLIDE
# ============================================================
s1 = prs.slides.add_slide(blank_layout)
set_bg(s1)

accent_top = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.4), Inches(1.4), Inches(0.08))
accent_top.fill.solid()
accent_top.fill.fore_color.rgb = ACCENT_CYAN
accent_top.line.fill.background()

t_box = s1.shapes.add_textbox(Inches(0.8), Inches(1.65), Inches(11.7), Inches(1.8))
ttf = t_box.text_frame
ttf.word_wrap = True
tp = ttf.paragraphs[0]
tr = tp.add_run()
tr.text = "Goal-Oriented Autonomous AI Web Agent\nfor Intelligent Website Navigation & Task Execution"
tr.font.name = "Segoe UI"
tr.font.size = Pt(36)
tr.font.bold = True
tr.font.color.rgb = TEXT_WHITE

sub_box = s1.shapes.add_textbox(Inches(0.8), Inches(3.55), Inches(11.5), Inches(0.6))
sp = sub_box.text_frame.paragraphs[0]
sr = sp.add_run()
sr.text = "CSC 309: Artificial Intelligence  |  Department of Computer Science & Biochemistry  |  Joseph Ayo Babalola University"
sr.font.name = "Segoe UI"
sr.font.size = Pt(14)
sr.font.color.rgb = ACCENT_CYAN

# 8-Member Grid on Title Slide
members = [
    ("1. Olanrewaju Gbolahan Olamide", "2403030050"),
    ("2. Akinsanmi Cole Akintola", "2403030001"),
    ("3. Coker Michael Oluwamayomikun", "2403030030"),
    ("4. Adewale Marvellous Elizabeth", "2403010002"),
    ("5. Oluwanishola Samuel Olajide", "2303030070"),
    ("6. Israel Richard Oluwatoyin", "2403030035"),
    ("7. Amudipe Emmanuel Olayemi", "2403030022"),
    ("8. Akinwande Olatomiwa Emmanuel", "2403030071"),
]

for idx, (name, mat) in enumerate(members):
    col = idx % 2
    row = idx // 2
    x = 0.8 + col * 6.0
    y = 4.35 + row * 0.62
    card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(5.7), Inches(0.5))
    card.fill.solid()
    card.fill.fore_color.rgb = CARD_BG
    card.line.color.rgb = RGBColor(51, 65, 85)
    p = card.text_frame.paragraphs[0]
    r1 = p.add_run()
    r1.text = f"{name}   "
    r1.font.name = "Segoe UI"
    r1.font.size = Pt(11.5)
    r1.font.bold = True
    r1.font.color.rgb = TEXT_WHITE
    r2 = p.add_run()
    r2.text = f"({mat})"
    r2.font.name = "Segoe UI"
    r2.font.size = Pt(11)
    r2.font.color.rgb = ACCENT_CYAN

# ============================================================
# SLIDES 2–9: ONE DEDICATED SLIDE PER GROUP MEMBER (8 PEOPLE)
# ============================================================
member_slides = [
    {
        "title": "1. Introduction, Problem Statement & Project Vision",
        "sub": "Why traditional web automation fails and how an autonomous AI agent solves it",
        "presenter": "Olanrewaju Gbolahan Olamide (2403030050)",
        "cards": [
            ("The Problem", [
                "Manual web browsing and repetitive online tasks waste time.",
                "Traditional scripts break whenever a website layout changes.",
                "Users need natural voice or text commands, not rigid code."
            ]),
            ("Our Solution", [
                "A Goal-Oriented Autonomous AI Web Agent powered by Gemini.",
                "Understands natural English, remembers context, and acts live.",
                "Combines browser automation, deep research, and voice control."
            ]),
        ],
    },
    {
        "title": "2. System Architecture & 5-Stage Execution Pipeline",
        "sub": "End-to-end cognitive flow from user instruction to verified result",
        "presenter": "Akinsanmi Cole Akintola (2403030001)",
        "cards": [
            ("5-Stage Execution Feed", [
                "1. Working: Initializes session & Chrome CDP bridge.",
                "2. Processing: Classifies intent & plans the action.",
                "3. Analysing: Inspects live DOM & accessibility tree.",
                "4. Ready: Validates output & formats response.",
                "5. Display Result: Presents verified answer & speaks summary."
            ]),
            ("Modular Architecture", [
                "Frontend: Responsive Web UI + Voice Orb + System Control Hub.",
                "Backend: Python aiohttp + WebSocket real-time streaming.",
                "Engines: Intent Detector, CDP Browser, MCP, and Memory."
            ]),
        ],
    },
    {
        "title": "3. Smart Intent Routing & Conversational Intelligence",
        "sub": "Distinguishing casual chat, research, education, and live browser actions",
        "presenter": "Coker Michael Oluwamayomikun (2403030030)",
        "cards": [
            ("6-Pathway Intent Router", [
                "CONVERSATION: Greetings, jokes, identity, and casual chat.",
                "GENERAL_KNOWLEDGE: Direct, clear answers without robotic reports.",
                "DEEP_RESEARCH: Multi-source internet research with citations.",
                "EDUCATIONAL: Structured programming & academic guides.",
                "PRODUCT_SEARCH: Live Jumia Nigeria product & price extraction.",
                "BROWSER_ACTION: Real-time website navigation & clicking."
            ]),
            ("Natural Human-Centred Tone", [
                "Adapts response length to the user's actual question.",
                "Maintains Group 6 JABU identity without repeating introductions.",
                "Respects strict item counts (e.g., 'Find 3 laptops')."
            ]),
        ],
    },
    {
        "title": "4. Autonomous Browser Automation & Chrome CDP",
        "sub": "Interacting with live websites using DOM semantics and vision",
        "presenter": "Adewale Marvellous Elizabeth (2403010002)",
        "cards": [
            ("Chrome DevTools Protocol (CDP)", [
                "Navigates directly to target URLs (WhatsApp Web, YouTube, JABU).",
                "Extracts interactive elements from the live DOM tree.",
                "Supports clicking, typing, scrolling, and form interaction."
            ]),
            ("Safety & Verification", [
                "Verifies page load before reporting success.",
                "Pauses for user authorization on sensitive financial/data actions.",
                "Never fabricates completed navigation when a page fails to load."
            ]),
        ],
    },
    {
        "title": "5. Voice Engine: VAD, Echo Cancellation & Emoji-Free TTS",
        "sub": "Hands-free continuous voice interaction without self-listening loops",
        "presenter": "Oluwanishola Samuel Olajide (2303030070)",
        "cards": [
            ("Voice Input & Barge-In", [
                "1000ms Voice Activity Detection (VAD) waits for natural pauses.",
                "Echo cancellation, noise suppression & auto-gain enabled.",
                "Barge-in lets users interrupt AI speech naturally."
            ]),
            ("Clean Speech Output", [
                "Session IDs prevent duplicate or repeated TTS playback.",
                "Unicode emoji filter removes emojis from speech while keeping them in chat.",
                "Unique request_id prevents duplicate task execution."
            ]),
        ],
    },
    {
        "title": "6. MCP Integration, System Control Hub & Quick Navigator",
        "sub": "Extending agent capabilities dynamically via Model Context Protocol",
        "presenter": "Israel Richard Oluwatoyin (2403030035)",
        "cards": [
            ("External & Utility MCP Servers", [
                "group6-utility (stdio): Currency conversion, discounts, CSC 309 info, URL security.",
                "jumia-live (REST): Live Jumia Nigeria product & deal integration.",
                "API keys stored in .env and masked in /api/mcp/servers."
            ]),
            ("System Control Hub & Quick Navigator", [
                "Top-right toggle drawer with live '2 MCP Active' badge.",
                "1-click Quick Navigator cards (Jumia Deals, JABU e-Portal, Research).",
                "Real-time Diagnostics & Academic Info tabs."
            ]),
        ],
    },
    {
        "title": "7. Database, Backend Design & Persistent Memory",
        "sub": "SQLite-backed session recall, reference resolution, and real-time APIs",
        "presenter": "Amudipe Emmanuel Olayemi (2403030022)",
        "cards": [
            ("Aiohttp Backend & SQLite Store", [
                "web/server.py serves /ws WebSockets and /api/* REST endpoints.",
                "data/conversations.db stores sessions, messages, and task_records.",
                "Secret scrubbing redacts API keys before saving history."
            ]),
            ("Intelligent Reference Resolution", [
                "Resolves 'Open it', 'the second one', and 'What did we discuss?'.",
                "Maps known apps (WhatsApp -> web.whatsapp.com, YouTube, Jumia).",
                "Isolates separate chat sessions cleanly."
            ]),
        ],
    },
    {
        "title": "8. Testing, Live Deployment, Challenges & Conclusion",
        "sub": "Verified end-to-end execution, public Cloudflare tunnel, and future scope",
        "presenter": "Akinwande Olatomiwa Emmanuel (2403030071)",
        "cards": [
            ("Testing & Live Deployment", [
                "Verified Quick Navigator, System Hub, and MCP APIs in live browser.",
                "Verified WhatsApp follow-up ('Do you know WhatsApp?' -> 'Open it').",
                "One-click sharing via share_presentation.bat (Cloudflare HTTPS tunnel)."
            ]),
            ("Challenges & Conclusion", [
                "Solved TTS duplicate speech, self-listening, and URL intent routing.",
                "Delivered a stable, context-aware, voice-enabled AI web agent.",
                "Ready for live demonstration and Q&A."
            ]),
        ],
    },
]

for idx, ms in enumerate(member_slides, start=2):
    slide = prs.slides.add_slide(blank_layout)
    set_bg(slide)
    add_header(slide, ms["title"], ms["sub"], idx, presenter=ms["presenter"])
    c1, c2 = ms["cards"]
    add_card(slide, 0.7, 1.65, 5.8, 4.9, c1[0], c1[1], accent=ACCENT_CYAN)
    add_card(slide, 6.8, 1.65, 5.8, 4.9, c2[0], c2[1], accent=ACCENT_INDIGO)

# ============================================================
# SLIDE 10: THANK YOU / Q&A
# ============================================================
s10 = prs.slides.add_slide(blank_layout)
set_bg(s10)
tb = s10.shapes.add_textbox(Inches(1.0), Inches(2.6), Inches(11.333), Inches(1.8))
p = tb.text_frame.paragraphs[0]
p.alignment = PP_ALIGN.CENTER
r = p.add_run()
r.text = "Thank You!\nQuestions & Live Demonstration"
r.font.name = "Segoe UI"
r.font.size = Pt(40)
r.font.bold = True
r.font.color.rgb = TEXT_WHITE

sb = s10.shapes.add_textbox(Inches(1.0), Inches(4.5), Inches(11.333), Inches(0.6))
sp = sb.text_frame.paragraphs[0]
sp.alignment = PP_ALIGN.CENTER
sr = sp.add_run()
sr.text = "Group 6 AI Project  •  CSC 309 Artificial Intelligence  •  Joseph Ayo Babalola University"
sr.font.name = "Segoe UI"
sr.font.size = Pt(15)
sr.font.color.rgb = ACCENT_CYAN

out_path = r"C:\Users\Laptop\OneDrive\Desktop\Group_6_AI_Project_Presentation.pptx"
prs.save(out_path)
print("[OK] Saved presentation to:", out_path)
