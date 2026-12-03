from fpdf import FPDF

pdf = FPDF()
pdf.add_page()
pdf.set_auto_page_break(auto=True, margin=15)

# Title
pdf.set_font("Helvetica", "B", 16)
pdf.cell(0, 10, "Group 6 AI Project - 2-Minute Presentation Script", ln=True, align="C")
pdf.set_font("Helvetica", "B", 12)
pdf.cell(0, 8, "Slide 8: 7. Database and Backend Design (Simple English Guide)", ln=True, align="C")
pdf.ln(5)

def add_section(timing, title, body):
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(20, 60, 120)
    pdf.cell(0, 7, f"[{timing}] {title}", ln=True)
    pdf.set_font("Helvetica", "", 10.5)
    pdf.set_text_color(30, 30, 30)
    pdf.multi_cell(0, 6, body)
    pdf.ln(3)

add_section(
    "0:00 - 0:20",
    "Opening (What the Backend Does)",
    '"Good day everyone. My part is Slide 8: Database and Backend Design. '
    'In simple terms, if the screen you see is the face of our AI, the backend is the brain and nervous system working behind the scenes. '
    'It receives your request, decides what to do, and sends the result back to you in real time."'
)

add_section(
    "0:20 - 1:10",
    "The 5 Core Parts (In Order on the Slide)",
    "1. Aiohttp & WebSocket Server: This is our main Python server (web/server.py). It keeps a live two-way connection open so the AI can stream progress to your screen immediately without refreshing the page.\n"
    "2. Task & Request Pipeline: Every command you give gets a unique request ID. This prevents the AI from running the same task twice by mistake, and it tracks the 5 stages from start to finish.\n"
    "3. Browser & CDP Engine: This is how our AI actually opens websites, reads the page, and clicks buttons using Chrome DevTools Protocol.\n"
    "4. Voice & Session State: This manages your microphone and speaker. It waits 1 second after you finish speaking before acting, ignores its own voice so it does not talk to itself, and lets you interrupt it anytime.\n"
    "5. MCP & Config Store: This is where we store our external tools in mcp_servers.json, like our Group 6 Utility tool and Jumia Live, while keeping API keys hidden safely in a .env file."
)

add_section(
    "1:10 - 1:45",
    "Real-Life Example (How It All Works Together)",
    '"Let me give a quick example. Suppose you click the Jumia card in the Quick Navigator or say: Find me 3 laptops on Jumia under 400,000 Naira.\n'
    'First, the WebSocket server receives your request and gives it a unique request ID. '
    'Next, the Task Pipeline sends it to the Browser Engine and Jumia MCP tool. '
    'The AI opens Jumia, reads the real prices, and sends the verified laptops back to your screen. '
    'Finally, the Voice Engine speaks the summary once and waits for your next command."'
)

add_section(
    "1:45 - 2:00",
    "Closing",
    '"So in summary, our backend and data design keeps everything fast, organized, secure, and reliable. Thank you."'
)

out = r"C:\Users\Laptop\OneDrive\Desktop\Database_and_Backend_Design_Presentation_Script.pdf"
pdf.output(out)
print("[OK] PDF saved to:", out)
