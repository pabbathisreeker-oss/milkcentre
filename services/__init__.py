"""Service layer wrapping all 18 PostgreSQL stored procedures."""

from services.advance_service import (
    cancel_advance,
    issue_advance,
    list_advance_balances,
    list_refund_states,
    record_adjustment,
)
from services.animal_service import get_animals_by_farmer, upsert_animals
from services.base import ServiceResult
from services.collection_service import (
    correct_collection,
    intake_collection,
    list_collections,
    void_collection,
)
from services.farmer_service import list_farmers, register_farmer, update_farmer
from services.payment_service import (
    close_cycle,
    create_cycle,
    delete_draft,
    finalize_statement,
    generate_statement,
    list_cycles,
    list_statement_payments,
    list_statements,
    recalculate_draft,
    record_payment,
    reverse_payment,
    settle_cycle,
)

__all__ = [
    "ServiceResult",
    "cancel_advance",
    "close_cycle",
    "correct_collection",
    "create_cycle",
    "delete_draft",
    "finalize_statement",
    "generate_statement",
    "get_animals_by_farmer",
    "intake_collection",
    "issue_advance",
    "list_advance_balances",
    "list_collections",
    "list_cycles",
    "list_farmers",
    "list_refund_states",
    "list_statement_payments",
    "list_statements",
    "recalculate_draft",
    "record_adjustment",
    "record_payment",
    "register_farmer",
    "reverse_payment",
    "settle_cycle",
    "update_farmer",
    "upsert_animals",
    "void_collection",
]
