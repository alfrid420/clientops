"""Knowledge base: searchable articles + runbooks. Public to any signed-in
user (customers included) — this is the self-service troubleshooting
library. Staff can create articles and mark them helpful."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import KBArticle, User
from ..schemas import KBCreate
from ..security import get_current_user, require_role
from ..serializers import kb_out

router = APIRouter(prefix="/api/kb", tags=["knowledge-base"])


def search_articles(db: Session, q: str):
    """Rank: title match first, then tag match, then body match."""
    needle = f"%{q.lower()}%"
    rows = db.query(KBArticle).filter(
        KBArticle.published.is_(True),
        or_(KBArticle.title.ilike(needle),
            KBArticle.tags.ilike(needle),
            KBArticle.body.ilike(needle))).all()

    def rank(a):
        t = a.title.lower()
        tags = (a.tags or "").lower()
        if q.lower() in t:
            return 0
        if q.lower() in tags:
            return 1
        return 2

    return sorted(rows, key=rank)


@router.get("")
def list_kb(category: str | None = Query(default=None),
            runbooks_only: bool = Query(default=False),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(KBArticle).filter(KBArticle.published.is_(True))
    if category:
        q = q.filter(KBArticle.category == category)
    if runbooks_only:
        q = q.filter(KBArticle.is_runbook.is_(True))
    return [kb_out(a) for a in q.order_by(KBArticle.is_runbook.desc(), KBArticle.id).all()]


@router.get("/search")
def search_kb(q: str = Query(min_length=2, max_length=100),
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [kb_out(a) for a in search_articles(db, q)]


@router.get("/{article_id}")
def get_article(article_id: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    from fastapi import HTTPException
    a = db.query(KBArticle).filter(KBArticle.id == article_id,
                                   KBArticle.published.is_(True)).first()
    if not a:
        raise HTTPException(status_code=404, detail="Article not found")
    return kb_out(a)


@router.post("", status_code=201)
def create_article(payload: KBCreate, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin", "implementer"))):
    a = KBArticle(title=payload.title, body=payload.body, category=payload.category,
                  tags=payload.tags, is_runbook=payload.is_runbook)
    db.add(a)
    db.commit()
    db.refresh(a)
    return kb_out(a)


@router.post("/{article_id}/helpful")
def mark_helpful(article_id: int, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    from fastapi import HTTPException
    a = db.query(KBArticle).filter(KBArticle.id == article_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Article not found")
    a.helpful_count += 1
    db.commit()
    return {"id": a.id, "helpful_count": a.helpful_count}
