"""
PersonaGuard Backend API Service
================================
FastAPI backend providing persistent database management, dynamic
exposure scoring, and deep learning face-matching.
"""

import json
import os
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import DemoMode, get_demo_mode
from backend.database import (
    Account,
    Alert,
    DismissedResult,
    DemoOutboxMessage,
    Finding,
    RemediationAction,
    ScanRecord,
    SessionLocal,
    UserProfile,
    calculate_exposure_score,
    get_db,
    init_db,
)
from face_matching import FaceMatchConfig, FaceMatchPipeline
from face_matching.face_detector import FaceDetector

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure database tables exist and baseline demo data is seeded."""
    init_db(seed_baseline=False)
    from backend.audit_log import AuditLog
    from backend.database import Base, engine
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="PersonaGuard Full API",
    description="Privacy-focused identity exposure audit and face-matching backend.",
    version="2.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def authenticate_request(request: Request, call_next):
    """Require a valid bearer token before any private route runs."""
    if request.method == "OPTIONS" or request.url.path in ("/api/health", "/api/auth/register", "/api/auth/login"):
        return await call_next(request)
    from backend.auth import account_from_token
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"detail": "Authentication required."})
    try:
        account = account_from_token(header[7:])
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    request.state.account_id = account.id
    return await call_next(request)

# CORS setup for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

# Directory configurations
BASE_DIR = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = BASE_DIR / "tests" / "test_images" / "candidates"
TEMP_UPLOAD_DIR = BASE_DIR / "temp_uploads"
TEMP_UPLOAD_DIR.mkdir(exist_ok=True)


def get_account_demo_mode(db: Optional[Session]) -> DemoMode:
    """Read the authenticated account's demo mode, falling back to env default."""
    if db is not None:
        profile = db.query(UserProfile).first()
        if profile and profile.demo_mode:
            try:
                return DemoMode(profile.demo_mode.lower())
            except ValueError:
                pass
    return get_demo_mode()


def candidate_dir(mode: Optional[DemoMode] = None):
    active_mode = mode or get_demo_mode()
    return BASE_DIR / "sandbox" / "gallery" if active_mode == DemoMode.SANDBOX else CANDIDATES_DIR


def candidate_files(mode: DemoMode):
    directory = candidate_dir(mode)
    if not directory.exists():
        return []
    if mode == DemoMode.SANDBOX:
        from sandbox.fixtures import matchable_gallery_paths
        return [path for relative in sorted(matchable_gallery_paths())
                if (path := directory / relative).is_file()
                and path.suffix.lower() in (".png", ".jpg", ".jpeg")]
    return [p for p in sorted(directory.iterdir()) if p.is_file()
            and p.suffix.lower() in (".png", ".jpg", ".jpeg")]


def candidate_name(path: Path, mode: DemoMode) -> str:
    return path.relative_to(candidate_dir(mode)).as_posix()

# Shared InsightFace Computer Vision models
cv_config = FaceMatchConfig(similarity_threshold=0.45)
detector = FaceDetector(cv_config)


# ── Pydantic Request Models ──────────────────────────────────────────

class ProfileUpdate(BaseModel):
    fullName: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    city: Optional[str] = None
    handles: Optional[Dict[str, str]] = None
    consentGiven: Optional[bool] = None
    consentDate: Optional[str] = None


class FindingStatusUpdate(BaseModel):
    status: str  # "Open", "Reviewing", "Resolved"


class FindingClassificationUpdate(BaseModel):
    severity: str
    label: Optional[str] = None


class TakedownDraftRequest(BaseModel):
    recipient: str


class TakedownRequest(BaseModel):
    findingId: int
    recipient: str
    subject: str
    body: str


class OutboxWrite(BaseModel):
    recipient: str
    subject: str
    body: str
    findingId: Optional[int] = None


class ScanRunRequest(BaseModel):
    simulateFailure: Optional[bool] = False
    subject: Optional[Dict[str, str]] = None


class LiveScanRequest(BaseModel):
    subject: Dict[str, str]


class AuthRequest(BaseModel):
    email: str
    password: str
    fullName: Optional[str] = None


@app.post("/api/auth/register")
def register(payload: AuthRequest):
    from backend.auth import _secret, create_account, token_for
    _secret()
    account = create_account(payload.email, payload.fullName or "", payload.password)
    return {"accessToken": token_for(account), "tokenType": "bearer", "expiresIn": 1800}


@app.post("/api/auth/login")
def login(payload: AuthRequest, request: Request):
    from backend.auth import check_login_rate, clear_login_rate, token_for, verify_password
    key = f"{request.client.host if request.client else 'local'}:{payload.email.lower()}"
    check_login_rate(key)
    db = SessionLocal()
    try:
        account = db.query(Account).filter(Account.email == payload.email.strip().lower()).first()
        if account is None or not verify_password(payload.password, account.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        token = token_for(account)
        clear_login_rate(key)
        return {"accessToken": token, "tokenType": "bearer", "expiresIn": 1800}
    finally:
        db.close()


def require_own_subject(subject, profile):
    if not subject or subject.get("fullName") != profile.full_name or subject.get("email") != profile.email:
        raise HTTPException(status_code=403, detail="Scan subject must match your registered profile.")


# ── Dashboard & Metrics Endpoints ────────────────────────────────────

@app.get("/api/dashboard")
def get_dashboard_data(db: Session = Depends(get_db)):
    """
    Returns aggregated metrics, dynamic exposure score,
    severity distributions, and recent findings.
    """
    findings = db.query(Finding).all()
    actions = db.query(RemediationAction).all()
    score = calculate_exposure_score(db)

    # Count by severity
    critical_count = sum(1 for f in findings if f.severity == "Critical")
    high_count = sum(1 for f in findings if f.severity == "High")
    medium_count = sum(1 for f in findings if f.severity == "Medium")
    low_count = sum(1 for f in findings if f.severity == "Low")

    # Count by status
    open_count = sum(1 for f in findings if f.status == "Open")
    reviewing_count = sum(1 for f in findings if f.status == "Reviewing")
    resolved_count = sum(1 for f in findings if f.status == "Resolved")

    # Dynamic trend history: past scans + current live score
    trend_history = [{"label": "Live Now", "score": score}]

    recent_findings = [f.to_dict() for f in findings[:6]]

    return {
        "exposureScore": score,
        "totalFindings": len(findings),
        "severityCounts": {
            "critical": critical_count,
            "high": high_count,
            "medium": medium_count,
            "low": low_count,
        },
        "statusCounts": {
            "open": open_count,
            "reviewing": reviewing_count,
            "resolved": resolved_count,
        },
        "completedActions": sum(1 for a in actions if a.status == "Completed"),
        "totalActions": len(actions),
        "trendHistory": trend_history,
        "recentFindings": recent_findings,
    }


# ── User Profile & Consent Endpoints ─────────────────────────────────

@app.get("/api/profile")
def get_profile(db: Session = Depends(get_db)):
    """Retrieve the user's active identity profile."""
    profile = db.query(UserProfile).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile.to_dict()


@app.put("/api/profile")
def update_profile(update_data: ProfileUpdate, request: Request, db: Session = Depends(get_db)):
    """Update profile identity details and consent records."""
    profile = db.query(UserProfile).first()
    if not profile:
        profile = UserProfile()
        db.add(profile)

    if update_data.fullName is not None:
        profile.full_name = update_data.fullName
    if update_data.email is not None:
        registry = SessionLocal()
        try:
            account = registry.query(Account).filter(Account.id == request.state.account_id).first()
            if account is None or update_data.email.strip().lower() != account.email:
                raise HTTPException(status_code=403, detail="Profile email must match your registered account.")
        finally:
            registry.close()
        profile.email = update_data.email.strip().lower()
    if update_data.phone is not None:
        profile.phone = update_data.phone
    if update_data.city is not None:
        profile.city = update_data.city
    if update_data.handles is not None:
        profile.handles_json = json.dumps(update_data.handles)
    previous_consent = profile.consent_given
    if update_data.consentGiven is not None:
        profile.consent_given = update_data.consentGiven
    if update_data.consentDate is not None:
        profile.consent_date = update_data.consentDate

    db.commit()
    if update_data.consentGiven is not None and update_data.consentGiven != previous_consent:
        from backend.audit_log import log_action
        log_action(db, "consent_changed", resource_type="profile", resource_id=str(profile.id),
                   details=json.dumps({"given": update_data.consentGiven}))
    db.refresh(profile)
    return profile.to_dict()


# ── Findings Endpoints ───────────────────────────────────────────────

@app.get("/api/findings")
def list_findings(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all findings with optional filtering."""
    query = db.query(Finding)
    if status and status != "All":
        query = query.filter(Finding.status == status)
    if severity and severity != "All":
        query = query.filter(Finding.severity == severity)
    if category and category != "All":
        query = query.filter(Finding.category == category)

    findings = query.all()
    return [f.to_dict() for f in findings]


@app.patch("/api/findings/{finding_id}")
def update_finding_status(
    finding_id: int,
    payload: FindingStatusUpdate,
    db: Session = Depends(get_db),
):
    """Update the resolution status of an individual finding."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")

    if payload.status not in ("Open", "Reviewing", "Resolved"):
        raise HTTPException(status_code=422, detail="Invalid status.")
    if finding.status == "needs_confirmation":
        raise HTTPException(status_code=409, detail="Confirm this finding first.")
    finding.status = payload.status
    db.commit()
    from backend.audit_log import log_action
    log_action(db, "finding_status_changed", resource_type="finding", resource_id=str(finding_id),
               details=json.dumps({"status": payload.status}))
    db.refresh(finding)

    # Return updated finding along with recalculated exposure score
    new_score = calculate_exposure_score(db)
    return {
        "finding": finding.to_dict(),
        "exposureScore": new_score,
    }


@app.patch("/api/findings/{finding_id}/classify")
def override_classification(finding_id: int, payload: FindingClassificationUpdate, db: Session = Depends(get_db)):
    from backend.audit_log import log_action
    if payload.severity not in ("Low", "Medium", "High", "Critical"):
        raise HTTPException(status_code=422, detail="Invalid severity.")
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")
    old_severity = finding.severity
    finding.severity = payload.severity
    finding.classification_reason = payload.label or "User override"
    finding.classification_confidence = None
    db.commit()
    log_action(db, "classification_overridden", resource_type="finding", resource_id=str(finding_id),
               details=json.dumps({"from": old_severity, "to": payload.severity}))
    return {"finding": finding.to_dict(), "exposureScore": calculate_exposure_score(db)}


# ── Remediation Endpoints ────────────────────────────────────────────

@app.get("/api/remediation")
def list_remediation_actions(db: Session = Depends(get_db)):
    """Fetch all remediation tasks and their score impact."""
    actions = db.query(RemediationAction).all()
    return [a.to_dict() for a in actions]


@app.post("/api/findings/{finding_id}/takedown-draft")
def takedown_draft(finding_id: int, payload: TakedownDraftRequest, db: Session = Depends(get_db)):
    from backend.audit_log import log_action
    from backend.takedown import generate_takedown_draft
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    profile = db.query(UserProfile).first()
    if not finding or not profile:
        raise HTTPException(status_code=404, detail="Finding or profile not found.")
    try:
        draft = generate_takedown_draft(finding, profile, payload.recipient)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    log_action(db, "takedown_draft_created", resource_type="finding", resource_id=str(finding_id))
    return draft


@app.post("/api/remediation/request-takedown")
def request_takedown(payload: TakedownRequest, db: Session = Depends(get_db)):
    from backend.audit_log import log_action
    from backend.takedown import validate_recipient
    finding = db.query(Finding).filter(Finding.id == payload.findingId).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")
    try:
        recipient = validate_recipient(payload.recipient)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    now = datetime.utcnow()
    action = RemediationAction(title=f"Follow up removal: {finding.title}", priority=finding.severity,
                               status="Requested", impact=0, finding_id=finding.id, recipient=recipient,
                               requested_at=now, follow_up_date=now + timedelta(days=14),
                               description=f"Follow up with {recipient} about {finding.url or 'the finding'}.",
                               template=payload.body)
    db.add(action)
    db.add(Alert(type="reminder", title="Follow up on removal request",
                 message=f"Follow up about finding #{finding.id}.",
                 time=(now + timedelta(days=14)).strftime("%Y-%m-%d %H:%M")))
    if get_account_demo_mode(db) != DemoMode.LIVE:
        from backend.takedown import DemoOutboxSender
        DemoOutboxSender().send(db, recipient, payload.subject, payload.body, finding.id)
    db.commit()
    log_action(db, "takedown_requested", resource_type="finding", resource_id=str(finding.id))
    db.refresh(action)
    return action.to_dict()


@app.get("/api/outbox")
def list_outbox(db: Session = Depends(get_db)):
    if get_account_demo_mode(db) == DemoMode.LIVE:
        raise HTTPException(status_code=403, detail="Demo outbox is unavailable in live mode.")
    return [m.to_dict() for m in db.query(DemoOutboxMessage).order_by(DemoOutboxMessage.id.desc()).all()]


@app.post("/api/outbox")
def write_outbox(payload: OutboxWrite, db: Session = Depends(get_db)):
    if get_account_demo_mode(db) == DemoMode.LIVE:
        raise HTTPException(status_code=403, detail="Demo outbox is unavailable in live mode.")
    from backend.audit_log import log_action
    from backend.takedown import DemoOutboxSender
    try:
        message = DemoOutboxSender().send(db, payload.recipient, payload.subject, payload.body, payload.findingId)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    log_action(db, "demo_outbox_written", resource_type="outbox", resource_id=str(message.id))
    return message.to_dict()


@app.post("/api/remediation/{action_id}/toggle")
def toggle_remediation_action(action_id: int, db: Session = Depends(get_db)):
    """
    Toggle a remediation task between Pending and Completed.
    Automatically resolves linked findings when marked Completed.
    """
    action = db.query(RemediationAction).filter(RemediationAction.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found.")

    new_status = "Pending" if action.status == "Completed" else "Completed"
    action.status = new_status

    # Update associated findings (supports both finding_ids_json and singular finding_id)
    linked_ids = list(json.loads(action.finding_ids_json or "[]"))
    if action.finding_id and action.finding_id not in linked_ids:
        linked_ids.append(action.finding_id)
    if linked_ids:
        for fid in linked_ids:
            finding = db.query(Finding).filter(Finding.id == fid).first()
            if finding:
                finding.status = "Resolved" if new_status == "Completed" else "Open"

    db.commit()
    from backend.audit_log import log_action
    log_action(db, "remediation_status_changed", resource_type="remediation", resource_id=str(action_id),
               details=json.dumps({"status": new_status}))
    db.refresh(action)

    new_score = calculate_exposure_score(db)
    return {
        "action": action.to_dict(),
        "exposureScore": new_score,
    }


# ── Scan Management Endpoints ────────────────────────────────────────

@app.get("/api/scans")
def list_scans(db: Session = Depends(get_db)):
    """Fetch chronological history of audit scans."""
    scans = db.query(ScanRecord).order_by(ScanRecord.id.desc()).all()
    return [s.to_dict() for s in scans]


@app.post("/api/scans/run")
def run_scan(request: ScanRunRequest, http_request: Request, db: Session = Depends(get_db)):
    """
    Record and execute an audit scan across sources.
    """
    profile = db.query(UserProfile).first()
    if not profile:
        raise HTTPException(status_code=400, detail="No profile found.")
    require_own_subject(request.subject, profile)
    if not profile.consent_given:
        raise HTTPException(status_code=403, detail="Consent required before scanning.")
    enforce_scan_limit(http_request.state.account_id)
    scan_number = db.query(ScanRecord).count() + 1
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    if request.simulateFailure:
        record = ScanRecord(
            scan_label=f"Scan {scan_number}b",
            date=now_str,
            status="Failed",
            findings_count=0,
            sources_count=3,
            error_message='Simulated failure: "Breach database" timed out. Nothing was changed.',
        )
    else:
        total_findings = db.query(Finding).count()
        record = ScanRecord(
            scan_label=f"Scan {scan_number}",
            date=now_str,
            status="Completed",
            findings_count=total_findings,
            sources_count=6,
            error_message=None,
        )

    db.add(record)
    db.commit()
    from backend.audit_log import log_action
    log_action(db, "scan_completed" if record.status == "Completed" else "scan_failed", resource_type="scan",
               resource_id=record.scan_label)
    db.refresh(record)

    return record.to_dict()


# ── Alerts Endpoints ─────────────────────────────────────────────────

@app.get("/api/alerts")
def list_alerts(db: Session = Depends(get_db)):
    """Fetch notifications and security alerts."""
    alerts = db.query(Alert).order_by(Alert.id.desc()).all()
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    return [a.to_dict() for a in alerts if a.type != "reminder" or a.time <= now]


@app.patch("/api/alerts/{alert_id}/read")
def mark_alert_read(alert_id: int, db: Session = Depends(get_db)):
    """Mark an alert as read."""
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.read = True
    db.commit()
    return alert.to_dict()


# ── Face Matching & Computer Vision Endpoints ────────────────────────

@app.get("/api/health")
def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "PersonaGuard Face Matching API",
        "model": cv_config.model_name,
        "similarity_threshold": cv_config.similarity_threshold,
    }


@app.post("/api/detect-face")
async def detect_face(file: UploadFile = File(...), consent_given: bool = Form(False), db: Session = Depends(get_db)):
    """
    Validate and detect faces in an uploaded reference portrait.
    Returns relative bounding box and confidence score.
    """
    from backend.audit_log import log_action
    if not consent_given:
        log_action(db, "biometric_consent", details='{"given": false, "operation": "detect"}')
        raise HTTPException(status_code=403, detail="Biometric consent required.")
    profile = db.query(UserProfile).first()
    if not profile or not profile.consent_given:
        log_action(db, "biometric_consent", details='{"given": true, "profile_consent": false, "operation": "detect"}')
        raise HTTPException(status_code=403, detail="Profile scan consent required.")
    log_action(db, "biometric_consent", details='{"given": true, "operation": "detect"}')
    try:
        contents = await file.read(10 * 1024 * 1024 + 1)
        if len(contents) > 10 * 1024 * 1024 or file.content_type not in ("image/png", "image/jpeg"):
            raise HTTPException(status_code=400, detail="Use a PNG or JPEG under 10 MB.")
        nparr = np.frombuffer(contents, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if img is None:
            raise HTTPException(status_code=400, detail="Invalid image file or format.")

        faces = detector.detect_faces(img)

        if not faces:
            return {
                "success": True,
                "face_detected": False,
                "num_faces": 0,
                "message": "No face detected in the image. Please upload a clear portrait.",
            }

        primary_face = faces[0]
        h, w = img.shape[:2]

        bbox = primary_face.bbox
        x1, y1, x2, y2 = bbox
        rel_box = {
            "x": round((x1 / w) * 100, 2),
            "y": round((y1 / h) * 100, 2),
            "width": round(((x2 - x1) / w) * 100, 2),
            "height": round(((y2 - y1) / h) * 100, 2),
        }

        return {
            "success": True,
            "face_detected": True,
            "num_faces": len(faces),
            "confidence": round(float(primary_face.detection_confidence), 4),
            "bbox": [round(float(v), 1) for v in bbox],
            "relative_bbox": rel_box,
            "image_dimensions": {"width": w, "height": h},
            "message": f"Successfully detected {len(faces)} face(s). Primary face confidence: {round(primary_face.detection_confidence * 100, 1)}%",
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Face detection unavailable.")
    finally:
        log_action(db, "raw_photo_deleted", resource_type="photo", details='{"operation": "detect"}')


@app.get("/api/candidates")
def list_candidates(db: Session = Depends(get_db)):
    """List all candidate images available in the candidate pool."""
    candidates = []
    mode = get_account_demo_mode(db)
    for idx, img_file in enumerate(candidate_files(mode), 1):
        name = candidate_name(img_file, mode)
        candidates.append({
            "id": idx,
            "filename": name,
            "source": "Local gallery fixture",
            "url": f"/api/candidates/image/{name}",
        })
    return candidates


@app.get("/api/candidates/image/{filename:path}")
def get_candidate_image(filename: str, db: Session = Depends(get_db)):
    """Serve a candidate image file for UI previews."""
    mode = get_account_demo_mode(db)
    directory = candidate_dir(mode)
    file_path = directory / filename
    if file_path not in candidate_files(mode):
        raise HTTPException(status_code=404, detail="Candidate image not found.")
    return FileResponse(file_path)


@app.post("/api/match-face")
async def match_face(
    reference: Optional[UploadFile] = File(None),
    threshold: Optional[float] = Form(0.45),
    consent_given: bool = Form(False),
    db: Session = Depends(get_db),
):
    """
    Compare the reference face against all candidate images using ArcFace.
    """
    from backend.audit_log import log_action
    if not consent_given:
        log_action(db, "biometric_consent", details='{"given": false, "operation": "match"}')
        raise HTTPException(status_code=403, detail="Biometric consent required.")
    profile = db.query(UserProfile).first()
    if not profile or not profile.consent_given:
        log_action(db, "biometric_consent", details='{"given": true, "profile_consent": false, "operation": "match"}')
        raise HTTPException(status_code=403, detail="Profile scan consent required.")
    if reference is None:
        raise HTTPException(status_code=400, detail="Upload a reference image you have permission to use.")
    if hasattr(threshold, "default"):
        threshold = threshold.default
    if threshold is None or not 0 <= threshold <= 1:
        raise HTTPException(status_code=422, detail="Threshold must be between 0 and 1.")
    log_action(db, "biometric_consent", details='{"given": true, "operation": "match"}')
    temp_ref_path = None
    try:
        if reference is not None:
            content = await reference.read(10 * 1024 * 1024 + 1)
            if len(content) > 10 * 1024 * 1024 or reference.content_type not in ("image/png", "image/jpeg"):
                raise HTTPException(status_code=400, detail="Use a PNG or JPEG under 10 MB.")
            if cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR) is None:
                raise HTTPException(status_code=400, detail="Invalid image file.")
            with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as temp_ref:
                temp_ref_path = temp_ref.name
                temp_ref.write(content)

        mode = get_account_demo_mode(db)
        candidate_paths = [str(f) for f in candidate_files(mode)]

        if not candidate_paths:
            return {
                "success": True,
                "total_candidates": 0,
                "positive_matches": 0,
                "matches": [],
                "message": "No candidate images found in candidate pool.",
            }

        # Run pipeline with requested threshold
        active_threshold = threshold if threshold is not None else cv_config.similarity_threshold
        run_config = FaceMatchConfig(similarity_threshold=active_threshold)
        run_pipeline = FaceMatchPipeline(run_config)
        result = run_pipeline.match_against_candidates(temp_ref_path, candidate_paths)

        matches_output = []
        for idx, match in enumerate(result.matches, 1):
            filename = candidate_name(Path(match.candidate_image_path), mode)
            sim_score = match.similarity_score if match.similarity_score is not None else 0.0
            sim_pct = round(max(0.0, sim_score) * 100, 1)

            finding_id = None
            if match.is_match:
                image_url = f"/api/candidates/image/{filename}"
                existing = db.query(Finding).filter(Finding.url == image_url).first()
                if not existing:
                    existing = Finding(title=f"Possible image match: {filename}", source="Candidate image pool",
                                       category="Image match", severity="High", date_found=datetime.utcnow().date().isoformat(),
                                       recommended_action="Confirm whether this is your image.", masked_value=f"{sim_pct}% similarity",
                                       status="needs_confirmation", confidence=int(sim_pct), url=image_url)
                    db.add(existing)
                    db.flush()
                finding_id = existing.id

            matches_output.append({
                "id": idx,
                "finding_id": finding_id,
                "filename": filename,
                "source": "Web Scan Discovery (Public media)",
                "image_url": f"/api/candidates/image/{filename}",
                "num_faces_detected": match.num_faces_detected,
                "similarity": sim_pct,
                "similarity_score": round(sim_score, 4),
                "is_match": match.is_match,
                "face_bbox": match.face_bbox,
                "assessment": (
                    "Likely match — possible image reuse found"
                    if match.is_match
                    else "Low similarity — not matching reference"
                ),
            })
        db.commit()

        return {
            "success": True,
            "reference_faces": result.reference_faces_detected,
            "threshold_used": result.config_summary.get("similarity_threshold", active_threshold),
            "total_candidates": len(result.matches),
            "positive_matches": len(result.get_positive_matches()),
            "matches": matches_output,
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Face matching unavailable.")
    finally:
        if temp_ref_path and os.path.exists(temp_ref_path):
            try:
                os.remove(temp_ref_path)
            except OSError:
                pass
        log_action(db, "raw_photo_deleted", resource_type="photo", details='{"operation": "match"}')


# ── Live Scan Engine Endpoints ───────────────────────────────────────

class DemoModeUpdate(BaseModel):
    mode: str  # "live", "cached", "hybrid"


class FindingConfirmation(BaseModel):
    decision: str  # yes | no | not_sure


# Rate limit tracking (in-process; replace with Redis in production)
_scan_timestamps: dict[int, list[float]] = {}
_last_connector_states: dict[str, str] = {}


def enforce_scan_limit(account_id: int):
    import time as _time
    from backend.config import SCAN_RATE_LIMIT_PER_HOUR
    now = _time.time()
    recent = [t for t in _scan_timestamps.get(account_id, []) if t > now - 3600]
    if len(recent) >= SCAN_RATE_LIMIT_PER_HOUR:
        raise HTTPException(status_code=429, detail="Scan rate limit reached. Try again later.")
    recent.append(now)
    _scan_timestamps[account_id] = recent


@app.get("/api/settings/demo-mode")
def get_current_demo_mode(db: Session = Depends(get_db)):
    """Return current DEMO_MODE setting for the authenticated account."""
    mode = get_account_demo_mode(db)
    return {"mode": mode.value}


@app.put("/api/settings/demo-mode")
def update_demo_mode(payload: DemoModeUpdate, db: Session = Depends(get_db)):
    """Switch DEMO_MODE for the authenticated account (live / cached / hybrid / sandbox)."""
    try:
        new_mode = DemoMode(payload.mode.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid mode. Use: live, cached, hybrid, sandbox")

    profile = db.query(UserProfile).first()
    if not profile:
        profile = UserProfile()
        db.add(profile)
    profile.demo_mode = new_mode.value
    db.commit()

    from backend.audit_log import log_action
    log_action(db, action="demo_mode_changed", details=json.dumps({"new_mode": new_mode.value}))

    return {"mode": new_mode.value}


@app.post("/api/scans/run-live")
async def run_live_scan(request: LiveScanRequest, http_request: Request, db: Session = Depends(get_db)):
    """
    Execute a real scan through the connector pool.
    Respects DEMO_MODE (live / cached / hybrid).
    Rate-limited per user.
    """
    from backend.audit_log import log_action
    from backend.scan_engine import run_scan

    # Verify profile exists and consent is given
    profile_row = db.query(UserProfile).first()
    if not profile_row:
        raise HTTPException(status_code=400, detail="No profile found. Set up your identity first.")
    require_own_subject(request.subject, profile_row)
    if not profile_row.consent_given:
        raise HTTPException(status_code=403, detail="Consent required before scanning.")
    enforce_scan_limit(http_request.state.account_id)
    import time as _time
    now = _time.time()

    profile_dict = profile_row.to_dict()
    active_mode = get_account_demo_mode(db)

    log_action(db, action="scan_started", resource_type="scan",
               details=json.dumps({"mode": active_mode.value}))

    # Run scan engine
    scan_result = await run_scan(profile_dict, scan_id=f"scan_{int(now)}", mode=active_mode)
    for source in scan_result.source_results:
        _last_connector_states[source.connector_id] = "failing" if source.status.value in ("failed", "skipped") else (
            "cached" if source.cached else "sandbox" if active_mode == DemoMode.SANDBOX else "configured")
    for source in scan_result.source_results:
        log_action(db, "connector_called", resource_type="scan", resource_id=scan_result.scan_id,
                   source=source.connector_name,
                   details=json.dumps({"status": source.status.value, "timestamp": datetime.utcnow().isoformat()}))

    # Persist new findings from live/hybrid sources
    scan_number = db.query(ScanRecord).count() + 1
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    new_finding_count = 0
    seen_scan_urls = set()

    # Load dismissed URLs to filter out
    dismissed_urls = {d.canonical_url for d in db.query(DismissedResult).all()}

    for rf in scan_result.findings:
        from backend.classifier import classify
        # De-duplicate: skip if a finding with the same title + source already exists
        from urllib.parse import urlparse
        canonical = ""
        if rf.url:
            parsed = urlparse(rf.url)
            canonical = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/").lower()

        if canonical and canonical in dismissed_urls:
            continue
        if canonical and canonical in seen_scan_urls:
            continue
        if canonical:
            seen_scan_urls.add(canonical)

        existing = db.query(Finding).filter(Finding.url == rf.url).first() if rf.url else None
        if existing is None:
            existing = db.query(Finding).filter(Finding.title == rf.title,
                                                Finding.source == rf.source).first()

        if not existing:
            classification = classify(" ".join((rf.title, rf.snippet, rf.masked_value)), profile_dict.get("fullName", ""))
            is_curated = bool(rf.raw_data.get("curated"))
            final_severity = rf.severity if is_curated else classification.severity
            if is_curated and classification.severity != rf.severity:
                reason = f"Curated {rf.severity} rule ({rf.category.lower()})"
                confidence = rf.confidence
            else:
                reason = classification.reason
                confidence = classification.confidence
            new_finding = Finding(
                title=rf.title,
                source=rf.source,
                category=rf.category,
                severity=final_severity,
                date_found=now_str[:10],
                recommended_action=rf.recommended_action,
                masked_value=rf.masked_value,
                status=rf.status,
                confidence=rf.confidence,
                url=rf.url,
                snippet=rf.snippet,
                matched_fields_json=json.dumps(rf.matched_fields),
                connector_id=scan_result.scan_id,
                is_cached=getattr(rf, '_cached', False) or active_mode == DemoMode.CACHED,
                classification_reason=reason,
                classification_confidence=confidence,
            )
            db.add(new_finding)
            new_finding_count += 1

    # Save scan record
    source_details = [
        {
            "id": sp.connector_id,
            "name": sp.connector_name,
            "status": sp.status.value if hasattr(sp.status, 'value') else sp.status,
            "findings": sp.findings_count,
            "cached": sp.cached,
            "error": sp.error,
            "durationMs": sp.duration_ms,
            "quotaReached": sp.quota_reached,
            "usedCache": sp.used_cache,
        }
        for sp in scan_result.source_results
    ]

    record = ScanRecord(
        scan_label=f"Scan {scan_number}",
        date=now_str,
        status="Completed" if scan_result.sources_live + scan_result.sources_cached else "Failed",
        findings_count=db.query(Finding).count() + new_finding_count,
        sources_count=scan_result.total_sources,
        error_message=None if scan_result.sources_live + scan_result.sources_cached else "All sources failed or were skipped.",
        mode=scan_result.mode,
        sources_live=scan_result.sources_live,
        sources_cached=scan_result.sources_cached,
        sources_skipped=scan_result.sources_skipped,
        duration_ms=scan_result.duration_ms,
        source_details_json=json.dumps(source_details),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log_action(db, action="scan_completed", resource_type="scan",
               resource_id=record.scan_label,
               details=json.dumps({
                   "mode": scan_result.mode,
                   "findings": scan_result.total_findings,
                   "sources_live": scan_result.sources_live,
                   "sources_cached": scan_result.sources_cached,
                   "duration_ms": scan_result.duration_ms,
               }))

    new_score = calculate_exposure_score(db)

    return {
        "scan": record.to_dict(),
        "newFindings": new_finding_count,
        "exposureScore": new_score,
        "sourceDetails": source_details,
    }


@app.get("/api/health/connectors")
def connector_health_check(db: Session = Depends(get_db)):
    """Report configuration and the last observed scan result without inventing success."""
    from backend.connectors import get_all_connectors
    from backend.connectors.sandbox import SOURCES, SandboxConnector, sandbox_base_url
    mode = get_account_demo_mode(db)
    sandbox_reachable = False
    if mode == DemoMode.SANDBOX:
        try:
            import httpx
            response = httpx.get(f"{sandbox_base_url()}/api/personas", timeout=0.7)
            sandbox_reachable = response.status_code == 200
        except (ValueError, OSError, httpx.HTTPError):
            sandbox_reachable = False

    statuses = []
    connectors = ([SandboxConnector(source) for source in SOURCES] if mode == DemoMode.SANDBOX
                  else [c for c in get_all_connectors() if mode == DemoMode.CACHED or c.id != "cached_demo"])
    for c in connectors:
        available = sandbox_reachable if mode == DemoMode.SANDBOX else c.is_available()
        if mode == DemoMode.CACHED:
            effective = "cached"
        elif mode == DemoMode.SANDBOX:
            effective = _last_connector_states.get(c.id, "sandbox") if sandbox_reachable else "failing"
        elif not available:
            effective = "unconfigured"
        else:
            effective = _last_connector_states.get(c.id, "configured")

        statuses.append({
            "id": c.id,
            "name": c.name,
            "available": available,
            "effective": effective,
        })

    return {
        "mode": mode.value,
        "connectors": statuses,
    }


@app.post("/api/findings/{finding_id}/confirm")
def confirm_finding(
    finding_id: int,
    payload: FindingConfirmation,
    db: Session = Depends(get_db),
):
    """
    Confirm or dismiss a needs_confirmation finding.
    'Yes' -> status becomes 'Open' (counts toward score).
    'No'  -> hidden and URL remembered so it doesn't return.
    """
    from backend.audit_log import log_action

    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")

    if finding.status != "needs_confirmation":
        raise HTTPException(status_code=409, detail="Finding does not need confirmation.")
    if payload.decision not in ("yes", "no", "not_sure"):
        raise HTTPException(status_code=422, detail="Use yes, no, or not_sure.")
    if payload.decision == "yes":
        finding.status = "Open"
        log_action(db, action="finding_confirmed", resource_type="finding",
                   resource_id=str(finding_id), details='{"decision": "yes"}')
    elif payload.decision == "no":
        # Dismiss: mark as resolved and remember the URL
        finding.status = "Resolved"
        if finding.url:
            from urllib.parse import urlparse
            parsed = urlparse(finding.url)
            canonical = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/").lower()
            existing = db.query(DismissedResult).filter(DismissedResult.canonical_url == canonical).first()
            if not existing:
                db.add(DismissedResult(canonical_url=canonical))

        log_action(db, action="finding_dismissed", resource_type="finding",
                   resource_id=str(finding_id), details='{"decision": "no"}')
    else:
        log_action(db, action="finding_confirmation_deferred", resource_type="finding",
                   resource_id=str(finding_id), details='{"decision": "not_sure"}')

    db.commit()
    db.refresh(finding)

    new_score = calculate_exposure_score(db)
    return {
        "finding": finding.to_dict(),
        "exposureScore": new_score,
    }


@app.get("/api/audit-log")
def get_audit_log(limit: int = 50, db: Session = Depends(get_db)):
    """Return recent audit log entries (most recent first)."""
    from backend.audit_log import AuditLog
    entries = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": e.id,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            "action": e.action,
            "actor": e.actor,
            "resourceType": e.resource_type,
            "resourceId": e.resource_id,
            "details": e.details,
            "source": e.source,
        }
        for e in entries
    ]


@app.post("/api/user/data/delete")
def delete_my_data(request: Request, db: Session = Depends(get_db)):
    """Erase this account's data and retain one audit tombstone."""
    from backend.audit_log import AuditLog
    from backend.connectors.name_search import _cache
    for model in (DemoOutboxMessage, DismissedResult, Alert, RemediationAction,
                  ScanRecord, Finding, UserProfile):
        db.query(model).delete(synchronize_session=False)
    db.query(AuditLog).delete(synchronize_session=False)
    db.add(AuditLog(action="data_deleted", resource_type="profile", details='{"scope": "all user data"}'))
    db.commit()
    _cache.clear()
    for path in TEMP_UPLOAD_DIR.glob("*"):
        if path.is_file():
            path.unlink()
    auth_db = SessionLocal()
    try:
        auth_db.query(Account).filter(Account.id == request.state.account_id).delete(synchronize_session=False)
        auth_db.commit()
    finally:
        auth_db.close()
    return {"deleted": True}
