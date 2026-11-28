from datetime import datetime, timedelta, timezone
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from sqlalchemy import case, func, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..db import get_db
from ..models import User, AuditLog, LoginRateLimitBucket
from ..schemas import LoginRequest, RegisterRequest, AdminRoleUpdate, AdminActiveUpdate
from ..config import settings
from ..security import create_access_token, get_current_user, hash_password, verify_password, require_roles

router = APIRouter(prefix="/auth", tags=["Authentification"])


def _client_keys(request: Request, email: str) -> tuple[str, str]:
    """Hash identifiers so raw IP addresses and email addresses are not stored."""
    remote_ip = request.client.host if request.client else "unknown"
    if settings.trust_proxy_headers:
        remote_ip = request.headers.get("x-real-ip") or remote_ip
    secret = settings.jwt_secret_key.encode("utf-8")
    ip_key = hmac.new(secret, f"ip:{remote_ip}".encode("utf-8"), "sha256").hexdigest()
    account_key = hmac.new(secret, f"account:{email.strip().lower()}".encode("utf-8"), "sha256").hexdigest()
    return ip_key, account_key


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _consume_login_attempt(db: Session, keys: tuple[str, str]) -> None:
    """Atomically reserve an attempt in the shared DB before checking credentials.

    Successful authentication clears both buckets. Failed authentication keeps
    the reservation. The conditional UPSERT prevents parallel requests from
    racing past the configured threshold on PostgreSQL and SQLite.
    """
    now = datetime.now(timezone.utc)
    limit = max(1, settings.login_rate_limit)
    window = max(1, settings.login_rate_window_seconds)
    cutoff = now - timedelta(seconds=window)
    table = LoginRateLimitBucket
    dialect = db.get_bind().dialect.name

    for key in keys:
        values = {
            "client_key": key,
            "window_started_at": now,
            "failed_attempts": 1,
            "updated_at": now,
        }
        updates = {
            "window_started_at": case((table.window_started_at < cutoff, now), else_=table.window_started_at),
            "failed_attempts": case((table.window_started_at < cutoff, 1), else_=table.failed_attempts + 1),
            "updated_at": now,
        }
        if dialect == "postgresql":
            statement = pg_insert(table).values(**values).on_conflict_do_update(
                index_elements=[table.client_key],
                set_=updates,
                where=or_(table.window_started_at < cutoff, table.failed_attempts < limit),
            ).returning(table.client_key)
        elif dialect == "sqlite":
            statement = sqlite_insert(table).values(**values).on_conflict_do_update(
                index_elements=[table.client_key],
                set_=updates,
                where=or_(table.window_started_at < cutoff, table.failed_attempts < limit),
            ).returning(table.client_key)
        else:
            # Development fallback for SQL dialects without conditional UPSERT.
            bucket = db.get(table, key)
            if bucket and _utc(bucket.window_started_at) >= cutoff:
                if bucket.failed_attempts >= limit:
                    db.rollback()
                    raise HTTPException(status_code=429, detail="Trop de tentatives de connexion. Réessaie après quelques minutes.", headers={"Retry-After": str(window)})
                bucket.failed_attempts += 1
                bucket.updated_at = now
            else:
                db.merge(table(client_key=key, window_started_at=now, failed_attempts=1, updated_at=now))
            continue

        result = db.execute(statement).scalar_one_or_none()
        if result is None:
            bucket = db.get(table, key)
            retry_after = window
            if bucket:
                retry_after = max(1, int((timedelta(seconds=window) - (now - _utc(bucket.window_started_at))).total_seconds()))
            db.rollback()
            raise HTTPException(
                status_code=429,
                detail="Trop de tentatives de connexion. Réessaie après quelques minutes.",
                headers={"Retry-After": str(retry_after)},
            )

    db.commit()

    # Prevent abandoned identifiers from accumulating indefinitely.
    db.query(table).filter(table.updated_at < now - timedelta(days=2)).delete(synchronize_session=False)
    db.commit()


def _clear_login_failures(db: Session, keys: tuple[str, str]) -> None:
    db.query(LoginRateLimitBucket).filter(LoginRateLimitBucket.client_key.in_(keys)).delete(synchronize_session=False)
    db.commit()


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password), role="student")
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    keys = _client_keys(request, email)
    _consume_login_attempt(db, keys)
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash) or not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Identifiants incorrects.")

    # Transparently upgrade a valid imported Campus IA credential to SOCRA's
    # current PBKDF2 format after the first successful login.
    if user.password_hash.startswith(("scrypt$", "$2a$", "$2b$", "$2y$")):
        user.password_hash = hash_password(payload.password)
        db.commit()

    _clear_login_failures(db, keys)
    token = create_access_token(user)
    secure_cookie = settings.environment.lower() in {"production", "prod"}
    response.set_cookie(
        key="socra_access_token",
        value=token,
        httponly=True,
        secure=secure_cookie,
        samesite="strict",
        max_age=max(60, settings.jwt_expire_minutes * 60),
        path="/api/v1",
    )
    result = {"token_type": "cookie", "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}}
    # Optional compatibility for scripted clients; keep disabled in normal use.
    if settings.return_bearer_token:
        result["access_token"] = token
        result["token_type"] = "bearer"
    return result


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("socra_access_token", path="/api/v1", httponly=True, samesite="strict")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}


@router.get("/admin/summary")
def admin_summary(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    total = db.query(func.count(User.id)).scalar() or 0
    active = db.query(func.count(User.id)).filter(User.active.is_(True)).scalar() or 0
    roles = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    return {"users_total": int(total), "users_active": int(active), "users_inactive": int(total - active), "roles": roles}


@router.get("/admin/users")
def admin_users(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [{"id": item.id, "email": item.email, "full_name": item.full_name, "role": item.role, "active": item.active, "created_at": item.created_at.isoformat()} for item in users]


@router.get("/admin/audit-logs")
def admin_audit_logs(limit: int = 100, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    limit = max(1, min(limit, 200))
    rows = (
        db.query(AuditLog, User)
        .join(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [{
        "id": event.id,
        "actor": actor.full_name,
        "actor_email": actor.email,
        "action": event.action,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "details": event.details or {},
        "created_at": event.created_at.isoformat(),
    } for event, actor in rows]


@router.patch("/admin/users/{user_id}/role")
def admin_change_role(user_id: str, payload: AdminRoleUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Utilisateur introuvable.")
    if target.id == user.id and payload.role != "admin":
        raise HTTPException(409, "Tu ne peux pas retirer ton propre rôle administrateur.")
    if target.role == "admin" and payload.role != "admin":
        active_admins = db.query(User).filter(User.role == "admin", User.active.is_(True)).count()
        if target.active and active_admins <= 1:
            raise HTTPException(409, "Le dernier administrateur actif ne peut pas être rétrogradé.")
    previous = target.role
    target.role = payload.role
    db.add(AuditLog(actor_id=user.id, action="user.role_changed", entity_type="user", entity_id=target.id, details={"from": previous, "to": target.role}))
    db.commit()
    return {"id": target.id, "email": target.email, "role": target.role}


@router.patch("/admin/users/{user_id}/active")
def admin_change_active(user_id: str, payload: AdminActiveUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Utilisateur introuvable.")
    if target.id == user.id and not payload.active:
        raise HTTPException(409, "Tu ne peux pas désactiver ton propre compte administrateur.")
    if target.role == "admin" and target.active and not payload.active:
        active_admins = db.query(User).filter(User.role == "admin", User.active.is_(True)).count()
        if active_admins <= 1:
            raise HTTPException(409, "Le dernier administrateur actif ne peut pas être désactivé.")
    target.active = payload.active
    db.add(AuditLog(actor_id=user.id, action="user.active_changed", entity_type="user", entity_id=target.id, details={"active": target.active}))
    db.commit()
    return {"id": target.id, "email": target.email, "active": target.active}
