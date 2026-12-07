from backend.db.models import AdminAudit


def record_change(db, actor, action, entity, entity_id, summary):
    db.add(AdminAudit(actor=actor.email, action=action, entity=entity, entity_id=entity_id,
                      summary=summary[:500]))
