import json
from app.models import AuditLog

def record(db, action: str, entity_type="", entity_id="", details=None, actor="system"):
    entry = AuditLog(actor=actor, action=action, entity_type=entity_type, entity_id=str(entity_id),
                     details_json=json.dumps(details or {}, default=str))
    db.add(entry)
    return entry
