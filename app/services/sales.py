import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.capabilities import Capability, has_capability
from app.models.business import Business
from app.models.enums import PaymentMethod, SaleStatus, StockMovementType
from app.models.inventory import Product
from app.models.sales import Sale, SaleItem
from app.models.services import Service
from app.models.user import User
from app.schemas.sales import SaleCreate
from app.services.accounting import (
    AccountingError,
    find_journal_entry,
    money,
    post_sale_journal,
    reverse_journal_entry,
)
from app.services.inventory import InventoryError, apply_stock_movement


class SaleError(ValueError):
    """Raised when a sale cannot be created or refunded."""


def _new_reference() -> str:
    return f"SALE-{uuid.uuid4().hex[:10].upper()}"


def create_sale(db: Session, *, business: Business, user: User, payload: SaleCreate) -> Sale:
    product_items = [item for item in payload.items if item.product_id is not None]
    service_items = [item for item in payload.items if item.service_id is not None]

    if product_items and not has_capability(business.business_model, Capability.inventory):
        raise SaleError("This business cannot sell products")
    if service_items and not has_capability(business.business_model, Capability.services):
        raise SaleError("This business cannot sell services")

    products_by_id: dict[uuid.UUID, Product] = {}
    if product_items:
        product_ids = [item.product_id for item in product_items]
        if len(product_ids) != len(set(product_ids)):
            raise SaleError("Each product may only appear once per sale")
        products = db.scalars(
            select(Product)
            .where(Product.business_id == business.id, Product.id.in_(product_ids))
            .with_for_update()
        ).all()
        products_by_id = {product.id: product for product in products}

        missing = [str(pid) for pid in product_ids if pid not in products_by_id]
        if missing:
            raise SaleError("One or more products do not exist in this business")
        for product in products:
            if not product.is_active:
                raise SaleError(f"Product {product.name} is inactive")

    services_by_id: dict[uuid.UUID, Service] = {}
    if service_items:
        service_ids = [item.service_id for item in service_items]
        if len(service_ids) != len(set(service_ids)):
            raise SaleError("Each service may only appear once per sale")
        services = db.scalars(
            select(Service)
            .where(Service.business_id == business.id, Service.id.in_(service_ids))
            .with_for_update()
        ).all()
        services_by_id = {service.id: service for service in services}

        missing = [str(sid) for sid in service_ids if sid not in services_by_id]
        if missing:
            raise SaleError("One or more services do not exist in this business")
        for service in services:
            if not service.is_active:
                raise SaleError(f"Service {service.name} is inactive")

    items: list[SaleItem] = []
    subtotal = Decimal("0")
    for item_data in payload.items:
        if item_data.product_id is not None:
            product = products_by_id[item_data.product_id]
            name, default_price, cost = product.name, product.unit_price, product.cost_price
            product_id, service_id = product.id, None
        else:
            service = services_by_id[item_data.service_id]
            name, default_price, cost = service.name, service.unit_price, Decimal("0")
            product_id, service_id = None, service.id

        quantity = Decimal(item_data.quantity)
        unit_price = (
            money(item_data.unit_price) if item_data.unit_price is not None else money(default_price)
        )
        line_total = money(quantity * unit_price)
        subtotal += line_total
        items.append(
            SaleItem(
                product_id=product_id,
                service_id=service_id,
                product_name=name,
                quantity=quantity,
                unit_price=unit_price,
                unit_cost=money(cost),
                line_total=line_total,
            )
        )

    subtotal = money(subtotal)
    discount = money(payload.discount_amount)
    if discount > subtotal:
        raise SaleError("Discount cannot be greater than the sale subtotal")

    taxable = money(subtotal - discount)
    tax_amount = money(taxable * Decimal(payload.tax_rate) / Decimal("100"))
    total = money(taxable + tax_amount)

    if payload.payment_method == PaymentMethod.cash:
        amount_paid = money(payload.amount_paid) if payload.amount_paid is not None else None
        if amount_paid is None or amount_paid < total:
            raise SaleError("Amount received is less than the total due")
        change_given = money(amount_paid - total)
    else:
        amount_paid = total
        change_given = Decimal("0")

    sale = Sale(
        business_id=business.id,
        reference=_new_reference(),
        customer_name=payload.customer_name,
        status=SaleStatus.completed,
        payment_method=payload.payment_method,
        subtotal=subtotal,
        discount_amount=discount,
        tax_rate=Decimal(payload.tax_rate),
        tax_amount=tax_amount,
        total=total,
        amount_paid=amount_paid,
        change_given=change_given,
        notes=payload.notes,
        created_by=user.id,
        items=items,
    )
    db.add(sale)
    db.flush()

    for item in sale.items:
        if item.product_id is None:
            continue
        product = products_by_id[item.product_id]
        try:
            apply_stock_movement(
                db,
                product=product,
                movement_type=StockMovementType.out,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
                reason=f"Sale {sale.reference}",
                reference_type="sale",
                reference_id=str(sale.id),
                created_by=user.id,
            )
        except InventoryError as exc:
            raise SaleError(str(exc)) from exc

    try:
        post_sale_journal(db, sale, created_by=user.id)
    except AccountingError as exc:
        raise SaleError(str(exc)) from exc

    db.flush()
    db.refresh(sale)
    return sale


def refund_sale(db: Session, *, sale: Sale, user: User) -> Sale:
    if sale.status != SaleStatus.completed:
        raise SaleError("Only completed sales can be refunded")

    sale.status = SaleStatus.refunded
    sale.refunded_at = datetime.now(timezone.utc)
    db.flush()

    product_ids = [item.product_id for item in sale.items if item.product_id is not None]
    products_by_id: dict[uuid.UUID, Product] = {}
    if product_ids:
        products = db.scalars(
            select(Product)
            .where(Product.business_id == sale.business_id, Product.id.in_(product_ids))
            .with_for_update()
        ).all()
        products_by_id = {product.id: product for product in products}

    for item in sale.items:
        if item.product_id is None:
            continue
        product = products_by_id.get(item.product_id)
        if product is None:
            raise SaleError("Cannot refund: a product on this sale no longer exists")
        apply_stock_movement(
            db,
            product=product,
            movement_type=StockMovementType.in_,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            reason=f"Refund {sale.reference}",
            reference_type="sale_refund",
            reference_id=str(sale.id),
            created_by=user.id,
        )

    original_entry = find_journal_entry(db, sale.business_id, "sale", str(sale.id))
    if original_entry is None:
        raise SaleError("Cannot refund: original journal entry was not found")
    reverse_journal_entry(
        db,
        original_entry,
        memo=f"Refund of sale {sale.reference}",
        created_by=user.id,
    )

    db.flush()
    db.refresh(sale)
    return sale
