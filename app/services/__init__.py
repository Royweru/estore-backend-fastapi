"""Domain services package."""

from app.services.auth import (
    authenticate_user,
    create_refresh_token_record,
    create_user,
    get_refresh_token,
    get_user_by_email,
    get_user_by_id,
    revoke_refresh_token,
    revoke_user_refresh_tokens,
)
from app.services.cart import (
    add_cart_item,
    calculate_cart_total,
    clear_cart,
    get_or_create_cart,
    remove_cart_item,
    update_cart_item_quantity,
)
from app.services.catalog import (
    ProductListResult,
    get_product_by_id,
    list_categories,
    list_products,
    list_sizes,
)
from app.services.checkout import initialize_checkout, process_paystack_webhook
from app.services.orders import (
    get_order_admin,
    get_order_for_user,
    get_payment_for_user,
    list_orders_admin,
    list_orders_for_user,
    list_payments_admin,
)
from app.services.paystack import initialize_transaction, verify_paystack_signature

__all__ = [
    "ProductListResult",
    "authenticate_user",
    "create_refresh_token_record",
    "create_user",
    "get_product_by_id",
    "get_refresh_token",
    "get_user_by_email",
    "get_user_by_id",
    "get_or_create_cart",
    "get_order_admin",
    "get_order_for_user",
    "get_payment_for_user",
    "initialize_checkout",
    "initialize_transaction",
    "list_categories",
    "list_orders_admin",
    "list_orders_for_user",
    "list_payments_admin",
    "list_products",
    "list_sizes",
    "add_cart_item",
    "calculate_cart_total",
    "clear_cart",
    "process_paystack_webhook",
    "remove_cart_item",
    "revoke_refresh_token",
    "revoke_user_refresh_tokens",
    "update_cart_item_quantity",
    "verify_paystack_signature",
]
