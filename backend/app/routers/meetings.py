import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..config import settings
from ..models import Course, Meeting, User, CourseMember
from ..schemas import MeetingCreateRequest, MeetingJoinRequest
from ..security import get_current_user, require_roles
from ..services.bigbluebutton import BigBlueButtonClient, BigBlueButtonError
from ..services.secret_storage import encrypt_secret, decrypt_secret

router = APIRouter(prefix="/courses", tags=["Classes virtuelles BigBlueButton"])


@router.post("/{course_id}/meetings", status_code=201)
def create_meeting(course_id: str, payload: MeetingCreateRequest, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role != "admin" and course.created_by != user.id:
        member = db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id, CourseMember.role == "editor").first()
        if not member:
            raise HTTPException(403, "Seul un responsable éditeur du cours peut créer une salle.")
    client = BigBlueButtonClient()
    if settings.environment.lower() in {"production", "prod"} and not settings.bbb_encryption_key:
        raise HTTPException(503, "Configure BBB_ENCRYPTION_KEY avant de créer des salles en production.")
    meeting_id = f"socra-{uuid.uuid4().hex}"
    try:
        credentials = client.create_meeting(payload.title, meeting_id, payload.duration)
    except BigBlueButtonError as exc:
        raise HTTPException(503, str(exc))
    meeting = Meeting(
        course_id=course_id,
        title=payload.title,
        bbb_meeting_id=credentials["meeting_id"],
        attendee_password=encrypt_secret(credentials["attendee_password"]),
        moderator_password=encrypt_secret(credentials["moderator_password"]),
        created_by=user.id,
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)
    moderator_url = client.join_url(meeting.bbb_meeting_id, user.full_name, "MODERATOR", decrypt_secret(meeting.moderator_password))
    return {"id": meeting.id, "title": meeting.title, "meeting_id": meeting.bbb_meeting_id, "moderator_join_url": moderator_url, "created_at": meeting.created_at.isoformat()}


@router.get("/{course_id}/meetings")
def list_meetings(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    meetings = db.query(Meeting).filter(Meeting.course_id == course_id).order_by(Meeting.created_at.desc()).all()
    return [{"id": m.id, "title": m.title, "meeting_id": m.bbb_meeting_id, "created_at": m.created_at.isoformat()} for m in meetings]


@router.post("/{course_id}/meetings/{meeting_id}/join")
def join_meeting(course_id: str, meeting_id: str, payload: MeetingJoinRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id, Meeting.course_id == course_id).first()
    if not meeting:
        raise HTTPException(404, "Salle virtuelle introuvable")
    course = db.get(Course, course_id)
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    role = payload.role
    if role == "MODERATOR" and user.role not in {"admin", "teacher"}:
        raise HTTPException(403, "Seuls un enseignant ou un administrateur peut rejoindre comme modérateur.")
    encrypted_password = meeting.moderator_password if role == "MODERATOR" else meeting.attendee_password
    try:
        password = decrypt_secret(encrypted_password)
        url = BigBlueButtonClient().join_url(meeting.bbb_meeting_id, payload.full_name, role, password)
    except (BigBlueButtonError, ValueError) as exc:
        raise HTTPException(503, str(exc))
    return {"join_url": url}
