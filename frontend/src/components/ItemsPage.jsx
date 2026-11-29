import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../lib/api.js";

const DEMO_CUSTOMER_ID = "30000000-0000-0000-0000-000000000001";
const LOW_STOCK_THRESHOLD = 10;

export default function ItemsPage({ notify, onOrderPlaced, searchTerm = "" }) {
  const [rows, setRows] = useState([]); // [{ item, stock, price }]
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [customerId, setCustomerId] = useState(DEMO_CUSTOMER_ID);
  const [formErrors, setFormErrors] = useState({});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [page, custPage] = await Promise.all([
        api.listItems(),
        api.listCustomers().catch(() => null),
      ]);
      const custList = custPage?.content ?? [];
      setCustomers(custList);
      if (custList.length > 0) {
        setCustomerId((prev) => (custList.some((c) => c.id === prev) ? prev : custList[0].id));
      }
      const items = page.content ?? [];
      const withDetails = await Promise.all(
        items.map(async (item) => {
          const [stock, price] = await Promise.all([
            api.getStock(item.id).catch(() => null),
            // A freshly created item may have no price set yet (a separate
            // call from create-item, in master-data-service) - that's a
            // valid state, not an error.
            api.getPrice(item.id).catch(() => null),
          ]);
          return { item, stock, price };
        })
      );
      setRows(withDetails);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to load items");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreateItem(e) {
    e.preventDefault();
    const form = e.target;
    const sku = form.sku.value.trim();
    const name = form.name.value.trim();
    const unitPriceRaw = form.unitPrice.value.trim();
    const unitPriceNum = Number(unitPriceRaw);
    const description = form.description.value.trim();

    const errors = {};
    if (!sku) errors.sku = "SKU is required.";
    if (!name) errors.name = "Name is required.";
    if (unitPriceRaw === "" || Number.isNaN(unitPriceNum) || unitPriceNum < 0) {
      errors.unitPrice = "Price must be 0 or greater.";
    }
    setFormErrors(errors);
    if (Object.keys(errors).length > 0) return;

    try {
      // Two calls behind one button: inventory-service owns the catalog
      // identity (sku/name), master-data-service owns the price. Keeping
      // them as separate services is the point of this phase - see README.
      const item = await api.createItem({ sku, name, description: description || null });
      await api.setPrice(item.id, unitPriceNum);
      notify("success", `Item ${sku} created`);
      form.reset();
      setFormErrors({});
      load();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to create item");
    }
  }

  async function handleAdjustStock(item, addQty) {
    const qtyNum = Number(addQty);
    if (!qtyNum || qtyNum <= 0) {
      notify("error", "Enter a positive quantity to receive into stock");
      return;
    }
    try {
      await api.receiveStock(item.id, qtyNum);
      notify("success", `Added ${qtyNum} units to ${item.sku}`);
      load();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to adjust stock");
    }
  }

  const filteredRows = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    if (!term) return rows;
    return rows.filter(
      ({ item }) => item.sku.toLowerCase().includes(term) || item.name.toLowerCase().includes(term)
    );
  }, [rows, searchTerm]);

  async function handlePlaceOrder(item, quantity) {
    if (!customerId.trim()) {
      notify("error", "Customer ID is required");
      return;
    }
    try {
      // No unitPrice here - sales-service resolves the authoritative price
      // itself from master-data-service.
      const order = await api.createOrder({
        customerId: customerId.trim(),
        lines: [{ itemId: item.id, quantity: Number(quantity) }],
      });
      notify("success", `Order ${order.id.slice(0, 8)} placed (${order.status})`);
      load();
      onOrderPlaced?.();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Order failed");
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-6 py-6 flex flex-col gap-6">
      <section className="card p-5">
        <h2 className="text-sm font-semibold mb-3">Create item</h2>
        <form onSubmit={handleCreateItem} noValidate className="flex flex-col gap-2">
          <div className="flex flex-wrap gap-2">
            <input name="sku" placeholder="SKU" required className="input flex-1 min-w-[100px]" />
            <input name="name" placeholder="Name" required className="input flex-1 min-w-[140px]" />
            <input
              name="unitPrice"
              type="number"
              step="0.01"
              min="0"
              placeholder="Unit price"
              required
              className="input w-32"
            />
            <input name="description" placeholder="Description (optional)" className="input flex-1 min-w-[140px]" />
            <button type="submit" className="btn-primary">
              Add item
            </button>
          </div>
          {(formErrors.sku || formErrors.name || formErrors.unitPrice) && (
            <div role="alert" className="text-xs text-bad-ink flex flex-wrap gap-3">
              {formErrors.sku && <span>{formErrors.sku}</span>}
              {formErrors.name && <span>{formErrors.name}</span>}
              {formErrors.unitPrice && <span>{formErrors.unitPrice}</span>}
            </div>
          )}
        </form>
      </section>

      <section className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold">Items</h2>
          <div className="flex items-center gap-2">
            <label className="text-xs text-slate-500">Ordering as customer</label>
            {customers.length > 0 ? (
              <select
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                className="input w-56 text-xs"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.id.slice(0, 8)}…)
                  </option>
                ))}
              </select>
            ) : (
              <input
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                className="input w-64 font-mono text-xs"
              />
            )}
            <button onClick={load} className="btn-secondary">
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <p className="text-sm text-slate-400 py-6 text-center">Loading…</p>
        ) : filteredRows.length === 0 ? (
          <p className="text-sm text-slate-400 py-6 text-center">
            {rows.length === 0 ? "No items yet — create one above." : "No items match your search."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-slate-400">
                  <th className="py-2 pr-2">SKU</th>
                  <th className="py-2 pr-2">Name</th>
                  <th className="py-2 pr-2">Price</th>
                  <th className="py-2 pr-2">On hand</th>
                  <th className="py-2 pr-2">Reserved</th>
                  <th className="py-2 pr-2">Available</th>
                  <th className="py-2 pr-2">Adjust stock</th>
                  <th className="py-2 pr-2">Order</th>
                </tr>
              </thead>
              <tbody>
                {filteredRows.map(({ item, stock, price }) => (
                  <ItemRow
                    key={item.id}
                    item={item}
                    stock={stock}
                    price={price}
                    onOrder={handlePlaceOrder}
                    onAdjustStock={handleAdjustStock}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function StockBadge({ available }) {
  if (available === null) return null;
  const qty = Number(available);
  if (qty <= 0) {
    return <span className="pill bg-bad-wash text-bad-ink ml-2">Out of stock</span>;
  }
  if (qty <= LOW_STOCK_THRESHOLD) {
    return <span className="pill bg-warn-wash text-warn-ink ml-2">Low stock</span>;
  }
  return <span className="pill bg-ok-wash text-ok-ink ml-2">In stock</span>;
}

function ItemRow({ item, stock, price, onOrder, onAdjustStock }) {
  const [qty, setQty] = useState(1);
  const [adjustQty, setAdjustQty] = useState(10);
  const available = stock?.quantityAvailable ?? null;
  const hasPrice = price !== null;

  return (
    <tr className="table-row">
      <td className="py-2 pr-2 font-mono text-xs">{item.sku}</td>
      <td className="py-2 pr-2">{item.name}</td>
      <td className="py-2 pr-2">
        {hasPrice ? `$${Number(price.unitPrice).toFixed(2)}` : <span className="text-amber-600">no price set</span>}
      </td>
      <td className="py-2 pr-2">{stock ? Number(stock.quantityOnHand) : "—"}</td>
      <td className="py-2 pr-2">{stock ? Number(stock.quantityReserved) : "—"}</td>
      <td className="py-2 pr-2 font-medium">
        {available !== null ? Number(available) : "—"}
        <StockBadge available={available} />
      </td>
      <td className="py-2 pr-2">
        <div className="flex items-center gap-1.5">
          <input
            type="number"
            min="1"
            value={adjustQty}
            onChange={(e) => setAdjustQty(e.target.value)}
            className="input w-16 py-1"
            aria-label={`Adjust stock quantity for ${item.name}`}
          />
          <button onClick={() => onAdjustStock(item, adjustQty)} className="btn-secondary py-1">
            + Stock
          </button>
        </div>
      </td>
      <td className="py-2 pr-2">
        <div className="flex items-center gap-1.5">
          <input
            type="number"
            min="1"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="input w-16 py-1"
          />
          <button onClick={() => onOrder(item, qty)} disabled={!hasPrice} className="btn-secondary py-1">
            Order
          </button>
        </div>
      </td>
    </tr>
  );
}
