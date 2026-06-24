from sqlalchemy.orm import Session

from ..models.network_policy import NetworkPolicy


def find_policy(db: Session, configuration_domain: str | None, intent_type: str | None) -> NetworkPolicy | None:
    if not configuration_domain or not intent_type:
        return None
    return (
        db.query(NetworkPolicy)
        .filter(
            NetworkPolicy.configuration_domain == configuration_domain,
            NetworkPolicy.intent_type == intent_type,
            NetworkPolicy.is_active.is_(True),
        )
        .first()
    )

