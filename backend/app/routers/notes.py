from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Course, LearnerNote, User
from ..schemas import LearnerNoteCreate
from ..security import get_current_user

router = APIRouter(prefix="/courses", tags=["Notes personnelles de l'apprenant"])

@router.get("/{course_id}/notes")
def list_notes(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Course, course_id):
        raise HTTPException(404, "Cours introuvable")
    rows = db.query(LearnerNote).filter(LearnerNote.course_id == course_id, LearnerNote.student_id == user.id).order_by(LearnerNote.updated_at.desc()).all()
    return [{"id": n.id, "title": n.title, "content": n.content, "updated_at": n.updated_at.isoformat()} for n in rows]

@router.post("/{course_id}/notes", status_code=201)
def create_note(course_id: str, payload: LearnerNoteCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Course, course_id):
        raise HTTPException(404, "Cours introuvable")
    note = LearnerNote(course_id=course_id, student_id=user.id, title=payload.title.strip(), content=payload.content.strip())
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "title": note.title, "content": note.content, "updated_at": note.updated_at.isoformat()}

@router.delete("/{course_id}/notes/{note_id}")
def delete_note(course_id: str, note_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    note = db.query(LearnerNote).filter(LearnerNote.id == note_id, LearnerNote.course_id == course_id, LearnerNote.student_id == user.id).first()
    if not note:
        raise HTTPException(404, "Note introuvable")
    db.delete(note)
    db.commit()
    return {"deleted": True}
