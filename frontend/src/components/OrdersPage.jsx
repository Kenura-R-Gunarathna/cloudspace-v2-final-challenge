import { useCallback, useEffect, useImperativeHandle, useMemo, useState, forwardRef } from "react";
import { api, ApiError } from "../lib/api.js";
import OrderModal, { StatusPill } from "./OrderModal.jsx";

const OrdersPage = forwardRef(function OrdersPage({ notify, searchTerm = "" }, ref) {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [showNewOrder, setShowNewOrder] = useState(false);
  const [customers, setCustomers] = useState([]);
  const [catalog, setCatalog] = useState([]); // [{ item, price, stock }]
  const [customerId, setCustomerId] = useState("");
  const [lines, setLines] = useState([{ itemId: "", quantity: 1 }]);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const page = await api.listOrders();
      setOrders(page.content ?? []);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  const loadFormOptions = useCallback(async () => {
    try {
      const [custPage, itemPage] = await Promise.all([api.listCustomers(), api.listItems()]);
      const custs = custPage.content ?? [];
      const items = itemPage.content ?? [];
      setCustomers(custs);
      if (custs.length > 0) {
        setCustomerId((prev) => prev || custs[0].id);
      }
      const enriched = await Promise.all(
        items.map(async (item) => {
          const [price, stock] = await Promise.all([
            api.getPrice(item.id).catch(() => null),
            api.getStock(item.id).catch(() => null),
          ]);
          return { item, price, stock };
        })
      );
      setCatalog(enriched);
      if (enriched.length > 0) {
        setLines((prev) =>
          prev.map((l, idx) => (idx === 0 && !l.itemId ? { ...l, itemId: enriched[0].item.id } : l))
        );
      }
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to load customers or items");
    }
  }, [notify]);

  useImperativeHandle(ref, () => ({ reload: load }), [load]);

  useEffect(() => {
    load();
  }, [load]);

  function toggleNewOrder() {
    const next = !showNewOrder;
    setShowNewOrder(next);
    if (next) {
      loadFormOptions();
    }
  }

  function updateLine(index, patch) {
    setLines((prev) => prev.map((l, i) => (i === index ? { ...l, ...patch } : l)));
  }

  function addLine() {
    const defaultItemId = catalog[0]?.item.id ?? "";
    setLines((prev) => [...prev, { itemId: defaultItemId, quantity: 1 }]);
  }

  function removeLine(index) {
    setLines((prev) => (prev.length <= 1 ? prev : prev.filter((_, i) => i !== index)));
  }

  const priceById = useMemo(() => {
    const map = new Map();
    catalog.forEach(({ item, price }) => {
      if (price?.unitPrice != null) map.set(item.id, Number(price.unitPrice));
    });
    return map;
  }, [catalog]);

  const liveTotal = useMemo(() => {
    return lines.reduce((sum, l) => {
      const unit = priceById.get(l.itemId) ?? 0;
      const qty = Math.max(0, Number(l.quantity) || 0);
      return sum + unit * qty;
    }, 0);
  }, [lines, priceById]);

  async function handleCreateOrder(e) {
    e.preventDefault();
    if (!customerId) {
      notify("error", "Please select a customer");
      return;
    }
    const validLines = lines
      .filter((l) => l.itemId && Number(l.quantity) >= 1)
      .map((l) => ({ itemId: l.itemId, quantity: Number(l.quantity) }));
    if (validLines.length === 0) {
      notify("error", "Add at least one line with quantity >= 1");
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createOrder({ customerId, lines: validLines });
      notify("success", `Order ${created.id.slice(0, 8)} placed (${created.status})`);
      setShowNewOrder(false);
      await load();
      setSelectedOrder(created);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Order failed");
      load();
    } finally {
      setSubmitting(false);
    }
  }

  async function viewOrder(orderId) {
    try {
      const order = await api.getOrder(orderId);
      setSelectedOrder(order);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.message : "Failed to load order");
    }
  }

  const filteredOrders = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    if (!term) return orders;
    return orders.filter((o) => o.id.toLowerCase().includes(term) || o.status.toLowerCase().includes(term));
  }, [orders, searchTerm]);

  return (
    <div className="max-w-4xl mx-auto px-6 py-6 flex flex-col gap-6">
      {showNewOrder && (
        <section className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">New sales order</h2>
            <button type="button" onClick={() => setShowNewOrder(false)} className="btn-secondary py-1">
              Cancel
            </button>
          </div>
          {customers.length === 0 ? (
            <p className="text-sm text-slate-500">No customers found — create a customer on the Customers tab first.</p>
          ) : catalog.length === 0 ? (
            <p className="text-sm text-slate-500">No items found — create an item on the Inventory tab first.</p>
          ) : (
            <form onSubmit={handleCreateOrder} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Customer</label>
                <select
                  value={customerId}
                  onChange={(e) => setCustomerId(e.target.value)}
                  required
                  className="input w-full max-w-md"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} {c.email ? `(${c.email})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-600">Product lines</span>
                  <button type="button" onClick={addLine} className="btn-secondary h-7 px-2.5 text-xs">
                    + Add line
                  </button>
                </div>
                {lines.map((line, idx) => {
                  const unitPrice = priceById.get(line.itemId);
                  const lineTotal = (unitPrice ?? 0) * (Math.max(0, Number(line.quantity)) || 0);
                  return (
                    <div key={idx} className="flex flex-wrap items-center gap-2">
                      <select
                        value={line.itemId}
                        onChange={(e) => updateLine(idx, { itemId: e.target.value })}
                        required
                        className="input flex-1 min-w-[200px]"
                      >
                        {catalog.map(({ item, price, stock }) => (
                          <option key={item.id} value={item.id}>
                            {item.sku} — {item.name}{" "}
                            {price ? `($${Number(price.unitPrice).toFixed(2)})` : "(no price)"}{" "}
                            {stock ? `[Avail: ${Number(stock.quantityAvailable)}]` : ""}
                          </option>
                        ))}
                      </select>
                      <input
                        type="number"
                        min="1"
                        required
                        value={line.quantity}
                        onChange={(e) => updateLine(idx, { quantity: e.target.value })}
                        className="input w-24"
                        aria-label="Quantity"
                      />
                      <span className="num text-xs text-slate-600 w-24 text-right">
                        {unitPrice != null ? `$${lineTotal.toFixed(2)}` : "No price"}
                      </span>
                      {lines.length > 1 && (
                        <button
                          type="button"
                          onClick={() => removeLine(idx)}
                          className="btn-secondary h-9 px-2.5 text-xs"
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center justify-between border-t border-[var(--rule-soft)] pt-3">
                <div className="text-sm">
                  <span className="text-slate-500">Order total: </span>
                  <span className="num font-semibold text-ink-900">${liveTotal.toFixed(2)}</span>
                </div>
                <button type="submit" disabled={submitting} className="btn-primary">
                  {submitting ? "Placing order…" : "Submit order"}
                </button>
              </div>
            </form>
          )}
        </section>
      )}

      <section className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold">Orders</h2>
          <div className="flex items-center gap-2">
            <button onClick={toggleNewOrder} className="btn-primary">
              {showNewOrder ? "Hide form" : "New Order"}
            </button>
            <button onClick={load} className="btn-secondary">
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <p className="text-sm text-slate-400 py-6 text-center">Loading…</p>
        ) : filteredOrders.length === 0 ? (
          <p className="text-sm text-slate-400 py-6 text-center">
            {orders.length === 0 ? "No orders yet — place one from the Inventory tab." : "No orders match your search."}
          </p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="py-2 pr-2">Order</th>
                <th className="py-2 pr-2">Status</th>
                <th className="py-2 pr-2">Total</th>
                <th className="py-2 pr-2">Created</th>
                <th className="py-2 pr-2"></th>
              </tr>
            </thead>
            <tbody>
              {filteredOrders.map((o) => (
                <tr key={o.id} className="table-row">
                  <td className="py-2 pr-2 font-mono text-xs">{o.id.slice(0, 8)}…</td>
                  <td className="py-2 pr-2">
                    <StatusPill status={o.status} />
                  </td>
                  <td className="py-2 pr-2">${Number(o.totalAmount).toFixed(2)}</td>
                  <td className="py-2 pr-2 text-xs text-slate-500">{new Date(o.createdAt).toLocaleString()}</td>
                  <td className="py-2 pr-2">
                    <button onClick={() => viewOrder(o.id)} className="btn-secondary py-1">
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <OrderModal order={selectedOrder} onClose={() => setSelectedOrder(null)} />
    </div>
  );
});

export default OrdersPage;
