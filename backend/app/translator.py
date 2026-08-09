import os
import io
import pymupdf as fitz
import base64
from typing import TypedDict, Annotated, Sequence, List
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv
import asyncio

load_dotenv()

# We need gemini-flash-lite-latest, ensure API key is loaded
api_key = os.getenv("GOOGLE_API_KEY")
if not api_key:
    # Use the one provided by the user if it's missing in environment during init
    api_key = None

llm = ChatGoogleGenerativeAI(
    model="gemini-flash-lite-latest",
    api_key=api_key,
    temperature=0.3
)

class AgentState(TypedDict):
    job_id: str
    file_path: str
    target_language: str
    tone: str
    total_pages: int
    current_page: int
    translated_content: List[dict] # {page: int, text: str, images: list}
    status: str

def parse_pdf(state: AgentState):
    doc = fitz.open(state["file_path"])
    total_pages = len(doc)
    return {"total_pages": total_pages, "status": "parsing_done", "current_page": 0, "translated_content": []}

def translate_page(state: AgentState):
    doc = fitz.open(state["file_path"])
    page_num = state["current_page"]
    page = doc.load_page(page_num)

    # Render page to image
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2)) # Higher res
    img_data = pix.tobytes("png")
    b64_img = base64.b64encode(img_data).decode("utf-8")

    # Extract images to keep
    extracted_images = []
    for img in page.get_images(full=True):
        xref = img[0]
        base_image = doc.extract_image(xref)
        image_bytes = base_image["image"]
        image_ext = base_image["ext"]
        extracted_images.append({
            "ext": image_ext,
            "data": base64.b64encode(image_bytes).decode("utf-8")
        })

    # Prepare LangChain prompt
    lang_name = "Persian (Farsi)" if state["target_language"] == "fa" else "English"
    sys_msg = SystemMessage(content=f"You are an expert translator. Translate the text in the provided image into {lang_name}. The tone of the translation should be '{state['tone']}'. Ensure you translate all text visible in the image. Return ONLY the translated text, structured nicely. If there are no words, return an empty string.")

    msg = HumanMessage(content=[
        {"type": "text", "text": "Please translate the text in this image."},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_img}"}}
    ])

    try:
        response = llm.invoke([sys_msg, msg])
        translated_text = response.content
    except Exception as e:
        print(f"Error calling LLM: {e}")
        translated_text = "[Translation Error]"

    new_content = state.get("translated_content", []) + [{
        "page": page_num,
        "text": translated_text,
        "images": extracted_images
    }]

    return {
        "translated_content": new_content,
        "current_page": page_num + 1,
        "status": "translating"
    }

def should_continue(state: AgentState):
    if state["current_page"] < state["total_pages"]:
        return "translate_page"
    return "generate_pdf"

def generate_pdf(state: AgentState):
    output_path = generate_pdf_from_content(
        state["translated_content"],
        state["target_language"],
        state["job_id"]
    )
    return {"status": "completed", "output_pdf_path": output_path}

workflow = StateGraph(AgentState)
workflow.add_node("parse_pdf", parse_pdf)
workflow.add_node("translate_page", translate_page)
workflow.add_node("generate_pdf", generate_pdf)

workflow.set_entry_point("parse_pdf")
workflow.add_conditional_edges("parse_pdf", lambda x: "translate_page")
workflow.add_conditional_edges("translate_page", should_continue, {
    "translate_page": "translate_page",
    "generate_pdf": "generate_pdf"
})
workflow.add_edge("generate_pdf", END)

translator_app = workflow.compile()

async def process_translation_job(job_id: str, file_path: str, target_language: str, tone: str):
    from .database import SessionLocal, TranslationJob

    initial_state = {
        "job_id": job_id,
        "file_path": file_path,
        "target_language": target_language,
        "tone": tone,
        "total_pages": 0,
        "current_page": 0,
        "translated_content": [],
        "status": "started"
    }

    try:
        # We need to run sync code inside an async function safely if needed, but streaming LangGraph can be sync
        # So we iterate over it.
        # Wait, translator_app.stream is sync unless we use astream

        # We will use sync stream in a thread or just run it synchronously since BackgroundTasks run it in a threadpool anyway.
        for s in translator_app.stream(initial_state):
            # Update DB with current state
            node_name = list(s.keys())[0]
            current_state = s[node_name]

            # Re-fetch state dict for next iteration
            initial_state.update(current_state)

            db = SessionLocal()
            job = db.query(TranslationJob).filter(TranslationJob.id == job_id).first()
            if job:
                if current_state.get("status") == "completed":
                    job.status = "completed"
                    job.progress = 100.0
                    job.output_pdf_path = current_state.get("output_pdf_path")
                else:
                    job.status = "processing"
                    job.total_pages = initial_state.get("total_pages", job.total_pages)
                    job.current_page = initial_state.get("current_page", job.current_page)
                    if job.total_pages > 0:
                        job.progress = (job.current_page / job.total_pages) * 90.0
                db.commit()
            db.close()

    except Exception as e:
        print(f"Workflow error: {e}")
        db = SessionLocal()
        job = db.query(TranslationJob).filter(TranslationJob.id == job_id).first()
        if job:
            job.status = "error"
            job.error_message = str(e)
            db.commit()
        db.close()

from .pdf_generator import generate_pdf_from_content

# We need to update the generate_pdf function in translator.py
