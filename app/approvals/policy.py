import hashlib

def is_live_write_allowed(approval_status: str, request_dry_run: bool, global_dry_run: bool) -> bool:
    return approval_status == "approved" and not request_dry_run and not global_dry_run

def update_idempotency_key(supplier_id: int, variant_gid: str, location_gid: str, quantity: int, feed_sha256: str) -> str:
    payload = f"{supplier_id}:{variant_gid}:{location_gid}:{quantity}:{feed_sha256}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
