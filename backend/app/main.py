from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session
import uuid
import os
import asyncio
from .database import get_db, TranslationJob
from .translator import process_translation_job

app = FastAPI(title="AI PDF Translator")

# Allow CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
OUTPUT_DIR = "outputs"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

@app.post("/translate")
async def start_translation(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    target_language: str = Form(...),
    tone: str = Form(...),
    db: Session = Depends(get_db)
):
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{job_id}_{file.filename}")

    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    new_job = TranslationJob(
        id=job_id,
        filename=file.filename,
        target_language=target_language,
        tone=tone,
        status="pending"
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)

    background_tasks.add_task(process_translation_job, job_id, file_path, target_language, tone)

    return {"job_id": job_id, "status": "pending"}

@app.get("/jobs")
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.query(TranslationJob).order_by(TranslationJob.created_at.desc()).all()
    return jobs

@app.get("/jobs/{job_id}/stream")
async def stream_job_progress(job_id: str, db: Session = Depends(get_db)):
    job = db.query(TranslationJob).filter(TranslationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        last_progress = -1
        last_status = None
        while True:
            # Re-fetch job to get latest state in separate session to avoid locking issues
            from .database import SessionLocal
            db_local = SessionLocal()
            current_job = db_local.query(TranslationJob).filter(TranslationJob.id == job_id).first()
            db_local.close()

            if not current_job:
                break

            if current_job.progress != last_progress or current_job.status != last_status:
                last_progress = current_job.progress
                last_status = current_job.status
                yield {
                    "event": "message",
                    "data": f'{{"progress": {current_job.progress}, "status": "{current_job.status}", "current_page": {current_job.current_page}, "total_pages": {current_job.total_pages}}}'
                }

            if current_job.status in ["completed", "error"]:
                break

            await asyncio.sleep(1)

    return EventSourceResponse(event_generator())

@app.get("/download/{job_id}")
def download_pdf(job_id: str, db: Session = Depends(get_db)):
    job = db.query(TranslationJob).filter(TranslationJob.id == job_id).first()
    if not job or job.status != "completed" or not job.output_pdf_path:
        raise HTTPException(status_code=404, detail="PDF not found or job not completed")

    if not os.path.exists(job.output_pdf_path):
        raise HTTPException(status_code=404, detail="File missing on disk")

    return FileResponse(
        path=job.output_pdf_path,
        filename=f"translated_{job.filename}",
        media_type="application/pdf"
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
