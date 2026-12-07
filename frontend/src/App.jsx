import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowDownRight,
  ArrowUpRight,
  BadgeCheck,
  Bell,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Clock3,
  Cloud,
  Database,
  Download,
  FileSpreadsheet,
  FileText,
  Filter,
  History,
  LayoutDashboard,
  Link2,
  LoaderCircle,
  LockKeyhole,
  Package,
  PackageCheck,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  ShoppingBag,
  Truck,
  Upload,
  X,
  XCircle,
} from "lucide-react";

const NAV = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "suppliers", label: "Suppliers", icon: Truck, group: "WORKSPACE" },
  { id: "products", label: "Products", icon: Package },
  {
    id: "exceptions",
    label: "Exceptions",
    icon: AlertTriangle,
    countKey: "open_exceptions",
  },
  {
    id: "approvals",
    label: "Approvals",
    icon: BadgeCheck,
    countKey: "pending_approvals",
  },
  { id: "orders", label: "Orders", icon: ShoppingBag },
  { id: "logs", label: "Activity log", icon: History, group: "SYSTEM" },
];

const EMPTY = {
  overview: null,
  suppliers: [],
  products: [],
  exceptions: [],
  approvals: [],
  approved: [],
  orders: [],
  logs: [],
};
const formBody = (data) =>
  new URLSearchParams(
    Object.entries(data).map(([key, value]) => [key, String(value ?? "")]),
  );
const money = (value, currency = "USD") =>
  value == null || value === ""
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency,
        maximumFractionDigits: 2,
      }).format(Number(value));
const timeAgo = (value) => {
  if (!value) return "Not yet";
  const date = new Date(value);
  const mins = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000));
  if (mins < 1) return "Just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
};
const humanize = (value = "") =>
  value.replaceAll("_", " ").replace(/\b\w/g, (m) => m.toUpperCase());

async function callApi(path, options = {}, credentials = {}) {
  const accessToken =
    credentials.token ?? sessionStorage.getItem("recon.apiToken") ?? "";
  const base = (
    credentials.base ??
    sessionStorage.getItem("recon.apiBase") ??
    ""
  ).replace(/\/$/, "");
  const headers = new Headers(options.headers || {});
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !(options.body instanceof Blob) &&
    !headers.has("Content-Type")
  ) {
    headers.set(
      "Content-Type",
      "application/x-www-form-urlencoded;charset=UTF-8",
    );
  }
  const response = await fetch(`${base}${path}`, { ...options, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      /* retain status */
    }
    throw new Error(message);
  }
  const type = response.headers.get("content-type") || "";
  return type.includes("application/json") ? response.json() : response.blob();
}

function Badge({ children, tone = "neutral", dot = false }) {
  return (
    <span className={`badge badge-${tone}`}>
      {dot && <i />} {children}
    </span>
  );
}
function EmptyState({ icon: Icon = Package, title, note, action }) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <Icon size={22} />
      </span>
      <strong>{title}</strong>
      <p>{note}</p>
      {action}
    </div>
  );
}
function DataTable({
  columns,
  rows,
  emptyTitle = "Nothing to show yet",
  emptyNote = "Records will appear here when data is available.",
}) {
  if (!rows?.length) return <EmptyState title={emptyTitle} note={emptyNote} />;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key}>{col.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr
              key={
                row.id ??
                row.sku ??
                row.order_number ??
                `${row.entity}-${index}`
              }
            >
              {columns.map((col) => (
                <td key={col.key}>
                  {col.render ? col.render(row) : (row[col.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function SectionTitle({ eyebrow, title, description, actions }) {
  return (
    <div className="section-title">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {actions && <div className="section-actions">{actions}</div>}
    </div>
  );
}
function StatCard({ label, value, note, icon: Icon, tone = "blue", trend }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon stat-${tone}`}>
        <Icon size={19} />
      </div>
      <div className="stat-copy">
        <span>{label}</span>
        <strong>{value ?? "—"}</strong>
        <small>
          {trend && (
            <em className={trend.direction}>
              {trend.direction === "up" ? (
                <ArrowUpRight size={13} />
              ) : (
                <ArrowDownRight size={13} />
              )}
              {trend.label}
            </em>
          )}
          {note}
        </small>
      </div>
    </article>
  );
}
function Modal({ title, subtitle, onClose, children, wide = false }) {
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <section
        className={`modal ${wide ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
      >
        <div className="modal-heading">
          <div>
            <h2>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button className="icon-button" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState("overview");
  const [token, setToken] = useState(
    sessionStorage.getItem("recon.apiToken") || "",
  );
  const [apiBase, setApiBase] = useState(
    sessionStorage.getItem("recon.apiBase") || "",
  );
  const [draftToken, setDraftToken] = useState(
    sessionStorage.getItem("recon.apiToken") || "",
  );
  const [draftBase, setDraftBase] = useState(
    sessionStorage.getItem("recon.apiBase") || "",
  );
  const [connected, setConnected] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(
    !sessionStorage.getItem("recon.apiToken"),
  );
  const [data, setData] = useState(EMPTY);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState(null);
  const [modal, setModal] = useState("");
  const [search, setSearch] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [liveConfirmed, setLiveConfirmed] = useState(false);
  const [connectionError, setConnectionError] = useState("");

  const notify = useCallback((message, kind = "success") => {
    setToast({ message, kind });
    window.clearTimeout(window.__reconToastTimer);
    window.__reconToastTimer = window.setTimeout(() => setToast(null), 4200);
  }, []);

  const loadData = useCallback(
    async (credentials = {}) => {
      if (!(credentials.token ?? token)) return;
      setLoading(true);
      try {
        const [
          overview,
          suppliers,
          products,
          exceptions,
          approvals,
          approved,
          orders,
          logs,
        ] = await Promise.all([
          callApi("/api/overview", {}, credentials),
          callApi("/api/suppliers", {}, credentials),
          callApi("/api/products", {}, credentials),
          callApi("/api/exceptions", {}, credentials),
          callApi("/api/approvals", {}, credentials),
          callApi("/api/approvals?status=approved", {}, credentials),
          callApi("/api/orders", {}, credentials),
          callApi("/api/logs", {}, credentials),
        ]);
        setData({
          overview,
          suppliers,
          products,
          exceptions,
          approvals,
          approved,
          orders,
          logs,
        });
        setSupplierId((current) => current || String(suppliers[0]?.id || ""));
        setConnected(true);
        setConnectionError("");
      } catch (error) {
        setConnectionError(error.message);
        setConnected(false);
      } finally {
        setLoading(false);
      }
    },
    [token],
  );

  const connect = useCallback(
    async (tokenValue, baseValue, save = true) => {
      const cleanBase = baseValue.trim().replace(/\/$/, "");
      setConnectionError("");
      setLoading(true);
      try {
        await callApi("/health", {}, { token: tokenValue, base: cleanBase });
        await callApi(
          "/api/overview",
          {},
          { token: tokenValue, base: cleanBase },
        );
        if (save) {
          sessionStorage.setItem("recon.apiToken", tokenValue);
          sessionStorage.setItem("recon.apiBase", cleanBase);
        }
        setToken(tokenValue);
        setApiBase(cleanBase);
        setDraftToken(tokenValue);
        setDraftBase(cleanBase);
        setConnected(true);
        setSettingsOpen(false);
        setConnectionError("");
        await loadData({ token: tokenValue, base: cleanBase });
        notify("Connected to the reconciliation API.");
      } catch (error) {
        setConnected(false);
        setConnectionError(error.message);
      } finally {
        setLoading(false);
      }
    },
    [loadData, notify],
  );

  useEffect(() => {
    const saved = sessionStorage.getItem("recon.apiToken");
    if (saved)
      connect(saved, sessionStorage.getItem("recon.apiBase") || "", false);
    // Restore the local session once on mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const mutate = async (operation, successMessage, shouldRefresh = true) => {
    setBusy(true);
    try {
      const result = await operation();
      if (successMessage) notify(successMessage);
      if (shouldRefresh) await loadData();
      return result;
    } catch (error) {
      notify(error.message, "error");
      return null;
    } finally {
      setBusy(false);
    }
  };
  const runReconciliation = (id = supplierId) =>
    mutate(
      () => callApi(`/api/suppliers/${id}/reconcile`, { method: "POST" }),
      "Reconciliation finished. Review new findings and approvals.",
    );
  const runDecision = (id, decision) =>
    mutate(
      () =>
        callApi(`/api/approvals/${id}/decide`, {
          method: "POST",
          body: formBody({ decision, actor: "dashboard-operator" }),
        }),
      `Approval ${decision === "approve" ? "approved" : "rejected"}.`,
    );
  const downloadReport = async (format) => {
    try {
      const blob = await callApi(`/api/reports/products.${format}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `product-reconciliation.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      notify(error.message, "error");
    }
  };
  const currentNav = NAV.find((item) => item.id === page) || NAV[0];
  const pageTitle = currentNav.label;
  const filteredProducts = useMemo(
    () =>
      data.products.filter((item) =>
        `${item.sku} ${item.title} ${item.supplier || ""}`
          .toLowerCase()
          .includes(search.toLowerCase()),
      ),
    [data.products, search],
  );

  const handleCreateSupplier = async (event) => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const payload = {
      ...fields,
      price_increase_threshold: Number(fields.increase_threshold_percent) / 100,
      price_decrease_threshold: Number(fields.decrease_threshold_percent) / 100,
    };
    delete payload.increase_threshold_percent;
    delete payload.decrease_threshold_percent;
    const result = await mutate(
      () =>
        callApi("/api/suppliers", { method: "POST", body: formBody(payload) }),
      "Supplier profile created.",
    );
    if (!result) return;
    setSupplierId(String(result.id));
    setModal("");
  };
  const handleImport = async () => {
    if (!selectedFile || !supplierId) return;
    const body = new FormData();
    body.append("file", selectedFile);
    const result = await mutate(
      () =>
        callApi(`/api/suppliers/${supplierId}/import`, {
          method: "POST",
          body,
        }),
      "Supplier file imported.",
    );
    if (!result) return;
    notify(
      `Import ${result.status}: ${result.valid_rows ?? result.rows} valid rows, ${result.errors ?? 0} errors.`,
      result.errors ? "warning" : "success",
    );
    setSelectedFile(null);
  };
  const handleMapping = async (event) => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const result = await mutate(
      () =>
        callApi(`/api/suppliers/${supplierId}/mappings`, {
          method: "POST",
          body: formBody(fields),
        }),
      "Explicit SKU mapping saved.",
    );
    if (result) event.currentTarget.reset();
  };
  const handlePrice = async (event) => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const result = await mutate(
      () =>
        callApi("/api/prices/propose", {
          method: "POST",
          body: formBody(fields),
        }),
      "Selling-price proposal sent for approval.",
    );
    if (result) setModal("");
  };

  const renderOverview = () => {
    const overview = data.overview || {};
    const maxStock = Math.max(
      1,
      ...data.products.map((p) => Number(p.shopify_stock || 0)),
      ...data.products.map((p) => Number(p.supplier_stock || 0)),
    );
    const highlights = data.products.slice(0, 4);
    const openExceptions = data.exceptions.slice(0, 4);
    return (
      <>
        <SectionTitle
          eyebrow="YOUR OPERATIONS AT A GLANCE"
          title="Good to see you"
          description="Here's what is happening across supplier feeds and inventory today."
          actions={
            <>
              <button
                className="button button-soft"
                onClick={() => loadData()}
                disabled={loading}
              >
                <RefreshCw size={15} className={loading ? "spin" : ""} />{" "}
                Refresh
              </button>
              <button
                className="button button-primary"
                onClick={() =>
                  supplierId ? runReconciliation() : setPage("suppliers")
                }
                disabled={busy || !data.suppliers.length}
              >
                <Activity size={16} /> Run reconciliation
              </button>
            </>
          }
        />
        <div className="stat-grid">
          <StatCard
            label="Suppliers"
            value={overview.suppliers ?? 0}
            note="Active feed partners"
            icon={Truck}
            tone="teal"
          />
          <StatCard
            label="Products monitored"
            value={overview.products_monitored ?? 0}
            note={`${overview.products_checked_last_run || 0} checked in last run`}
            icon={Package}
            tone="blue"
          />
          <StatCard
            label="Open exceptions"
            value={overview.open_exceptions ?? 0}
            note={`${overview.unfulfillable_paid_orders || 0} paid order risks`}
            icon={AlertTriangle}
            tone="amber"
          />
          <StatCard
            label="Pending approvals"
            value={overview.pending_approvals ?? 0}
            note="Changes waiting for review"
            icon={BadgeCheck}
            tone="violet"
          />
        </div>
        <div className="overview-grid">
          <section className="panel inventory-panel">
            <div className="panel-heading">
              <div>
                <h2>Inventory snapshot</h2>
                <p>Supplier availability vs current Shopify quantity</p>
              </div>
              <button
                className="text-button"
                onClick={() => setPage("products")}
              >
                View products <ArrowUpRight size={14} />
              </button>
            </div>
            {highlights.length ? (
              <div className="inventory-list">
                {highlights.map((product) => (
                  <div className="inventory-row" key={product.sku}>
                    <div className="product-mark">
                      {(product.title || product.sku || "P")
                        .slice(0, 1)
                        .toUpperCase()}
                    </div>
                    <div className="product-ident">
                      <strong>{product.title || product.sku}</strong>
                      <small>
                        {product.sku} <span>·</span>{" "}
                        {product.supplier || "No supplier mapped"}
                      </small>
                    </div>
                    <div className="stock-compare">
                      <div className="stock-bar-row">
                        <span>Supplier</span>
                        <div className="stock-track">
                          <i
                            className="bar-supplier"
                            style={{
                              width: `${Math.max(4, (Number(product.supplier_stock || 0) / maxStock) * 100)}%`,
                            }}
                          />
                        </div>
                        <b>{product.supplier_stock ?? "—"}</b>
                      </div>
                      <div className="stock-bar-row">
                        <span>Shopify</span>
                        <div className="stock-track">
                          <i
                            className="bar-shopify"
                            style={{
                              width: `${Math.max(4, (Number(product.shopify_stock || 0) / maxStock) * 100)}%`,
                            }}
                          />
                        </div>
                        <b>{product.shopify_stock ?? "—"}</b>
                      </div>
                    </div>
                    <span className="product-price">
                      {money(product.supplier_cost)} <small>cost</small>
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                title="No product snapshot yet"
                note="Seed local demo data or sync products from Shopify to start comparing stock."
                action={
                  <button
                    className="button button-soft"
                    onClick={() => setPage("suppliers")}
                  >
                    Open suppliers
                  </button>
                }
              />
            )}
            <div className="chart-legend">
              <span>
                <i className="legend-dot supplier-dot" /> Supplier availability
              </span>
              <span>
                <i className="legend-dot shopify-dot" /> Shopify inventory
              </span>
            </div>
          </section>
          <section className="panel exception-panel">
            <div className="panel-heading">
              <div>
                <h2>Needs attention</h2>
                <p>Recent open exceptions from reconciliation</p>
              </div>
              <button
                className="round-link"
                onClick={() => setPage("exceptions")}
                aria-label="View exceptions"
              >
                <ArrowUpRight size={16} />
              </button>
            </div>
            {openExceptions.length ? (
              <div className="exception-list">
                {openExceptions.map((item) => (
                  <button
                    className="exception-item"
                    key={item.id}
                    onClick={() => setPage("exceptions")}
                  >
                    <span className={`severity-icon severity-${item.severity}`}>
                      <AlertCircle size={15} />
                    </span>
                    <span className="exception-text">
                      <strong>{item.sku || humanize(item.type)}</strong>
                      <small>{item.description}</small>
                    </span>
                    <Badge
                      tone={
                        item.severity === "critical" || item.severity === "high"
                          ? "red"
                          : "amber"
                      }
                    >
                      {humanize(item.severity)}
                    </Badge>
                  </button>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={CheckCircle2}
                title="All clear for now"
                note="No open exceptions. Run a reconciliation after your next supplier import."
              />
            )}
          </section>
        </div>
        <div className="lower-grid">
          <section className="panel activity-panel">
            <div className="panel-heading">
              <div>
                <h2>Latest activity</h2>
                <p>Recent actions recorded for this workspace</p>
              </div>
              <button className="text-button" onClick={() => setPage("logs")}>
                Full activity <ArrowUpRight size={14} />
              </button>
            </div>
            {data.logs.slice(0, 4).length ? (
              data.logs.slice(0, 4).map((item, index) => (
                <div className="activity-row" key={`${item.entity}-${index}`}>
                  <span className="activity-icon">
                    <Activity size={15} />
                  </span>
                  <div>
                    <strong>{humanize(item.action)}</strong>
                    <small>
                      {item.entity} · {timeAgo(item.time)}
                    </small>
                  </div>
                  <Badge
                    tone={
                      item.kind === "shopify_update" && item.action === "failed"
                        ? "red"
                        : "neutral"
                    }
                  >
                    {humanize(item.kind)}
                  </Badge>
                </div>
              ))
            ) : (
              <div className="quiet-note">
                Your audit trail will appear here as the team works.
              </div>
            )}
          </section>
          <section className="sync-card">
            <div className="sync-orb">
              <Database size={21} />
            </div>
            <div className="sync-text">
              <span className="eyebrow">LATEST FEED</span>
              <h2>
                {overview.last_sync
                  ? timeAgo(overview.last_sync)
                  : "Ready when you are"}
              </h2>
              <p>
                {overview.successful_imports
                  ? `${overview.successful_imports} accepted supplier file${overview.successful_imports === 1 ? "" : "s"} in this workspace.`
                  : "Import a supplier CSV or XLSX to begin a reconciliation."}
              </p>
            </div>
            <div className="sync-foot">
              <span>
                <i
                  className={`live-dot ${overview.shopify_configured ? "live" : ""}`}
                />
                {overview.shopify_configured
                  ? "Shopify connected"
                  : "Local snapshot mode"}
              </span>
              <button
                className="button button-light"
                onClick={() => setPage("suppliers")}
              >
                Manage feeds <ArrowUpRight size={14} />
              </button>
            </div>
          </section>
        </div>
      </>
    );
  };

  const renderSuppliers = () => (
    <>
      <SectionTitle
        eyebrow="FEED MANAGEMENT"
        title="Suppliers"
        description="Bring partner inventory files into one consistent review workflow."
        actions={
          <button
            className="button button-primary"
            onClick={() => setModal("supplier")}
          >
            <Plus size={16} /> Add supplier
          </button>
        }
      />
      <div className="supplier-layout">
        <section className="panel supplier-table-panel">
          <div className="panel-heading">
            <div>
              <h2>Your suppliers</h2>
              <p>{data.suppliers.length} supplier profiles</p>
            </div>
            <Badge tone="green" dot>
              {data.suppliers.length} active
            </Badge>
          </div>
          <DataTable
            rows={data.suppliers}
            emptyTitle="No suppliers added"
            emptyNote="Create a supplier profile to start importing inventory."
            columns={[
              {
                key: "name",
                label: "Supplier",
                render: (r) => (
                  <div className="table-product">
                    <span className="table-avatar">
                      <Truck size={16} />
                    </span>
                    <span>
                      <strong>{r.name}</strong>
                      <small>Supplier #{r.id}</small>
                    </span>
                  </div>
                ),
              },
              {
                key: "currency",
                label: "Currency",
                render: (r) => <Badge>{r.currency}</Badge>,
              },
              {
                key: "safety_stock",
                label: "Safety buffer",
                render: (r) => <span>{r.safety_stock ?? 0} units</span>,
              },
              {
                key: "reserved_stock",
                label: "Reserved",
                render: (r) => <span>{r.reserved_stock ?? 0} units</span>,
              },
              {
                key: "enabled",
                label: "Status",
                render: (r) => (
                  <Badge tone={r.enabled ? "green" : "neutral"} dot>
                    {r.enabled ? "Active" : "Paused"}
                  </Badge>
                ),
              },
            ]}
          />
        </section>
        <section className="panel import-panel">
          <div className="panel-heading">
            <div>
              <h2>Import a feed</h2>
              <p>CSV or Excel, up to your configured size limit</p>
            </div>
            <span className="upload-icon">
              <Upload size={17} />
            </span>
          </div>
          <label className="field-label" htmlFor="feed-supplier">
            Supplier
          </label>
          <select
            id="feed-supplier"
            className="field"
            value={supplierId}
            onChange={(e) => setSupplierId(e.target.value)}
          >
            {data.suppliers.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <label className="dropzone" htmlFor="feed-file">
            <input
              id="feed-file"
              type="file"
              accept=".csv,.xlsx,.xlsm"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            />
            <span className="drop-icon">
              <FileSpreadsheet size={22} />
            </span>
            <strong>
              {selectedFile
                ? selectedFile.name
                : "Choose a file or drop it here"}
            </strong>
            <small>CSV or XLSX · validated row by row</small>
          </label>
          <button
            className="button button-primary button-full"
            onClick={handleImport}
            disabled={!selectedFile || !supplierId || busy}
          >
            <Upload size={15} /> {busy ? "Importing…" : "Import supplier file"}
          </button>
          <div className="import-separator">
            <span>THEN</span>
          </div>
          <button
            className="button button-outline button-full"
            onClick={() => runReconciliation()}
            disabled={!supplierId || busy}
          >
            <Activity size={15} /> Run reconciliation
          </button>
          <p className="helper-note">
            <ShieldCheck size={14} /> Duplicate files, repeated SKUs and invalid
            rows are flagged for review.
          </p>
        </section>
      </div>
      <section className="panel mapping-panel">
        <div className="panel-heading">
          <div>
            <h2>Explicit SKU mapping</h2>
            <p>
              Manually map supplier identifiers to exact Shopify SKUs. Product
              names are never fuzzy matched.
            </p>
          </div>
          <Link2 size={18} className="subtle-icon" />
        </div>
        <form className="mapping-form" onSubmit={handleMapping}>
          <div>
            <label className="field-label">Supplier SKU</label>
            <input
              className="field"
              name="supplier_sku"
              required
              placeholder="e.g. OAK-CHAIR-01"
            />
          </div>
          <span className="mapping-arrow">
            <ArrowUpRight size={17} />
          </span>
          <div>
            <label className="field-label">Exact Shopify SKU</label>
            <input
              className="field"
              name="shopify_sku"
              required
              placeholder="e.g. CHAIR-001"
            />
          </div>
          <button className="button button-soft" disabled={!supplierId || busy}>
            <Link2 size={15} /> Save mapping
          </button>
        </form>
      </section>
    </>
  );

  const renderProducts = () => (
    <>
      <SectionTitle
        eyebrow="CATALOG RECONCILIATION"
        title="Products"
        description="Compare supplier availability and cost with your Shopify inventory and selling price."
        actions={
          <>
            <button
              className="button button-outline"
              onClick={() => downloadReport("csv")}
            >
              <Download size={15} /> CSV
            </button>
            <button
              className="button button-outline"
              onClick={() => downloadReport("xlsx")}
            >
              <Download size={15} /> Excel
            </button>
            <button
              className="button button-primary"
              onClick={() => setModal("price")}
            >
              <Plus size={16} /> Propose price
            </button>
          </>
        }
      />
      <div className="toolbar">
        <div className="search-box">
          <Search size={16} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search SKU, product or supplier"
          />
        </div>
        <div className="toolbar-meta">
          <span>
            <Package size={14} /> {filteredProducts.length} products
          </span>
          <button className="button button-soft" onClick={() => loadData()}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>
      <section className="panel product-table-panel">
        <DataTable
          rows={filteredProducts}
          emptyTitle="No Shopify product snapshot"
          emptyNote="Run the local demo seed or connect and sync a Shopify catalog before reconciling products."
          columns={[
            {
              key: "sku",
              label: "Product",
              render: (r) => (
                <div className="table-product">
                  <span className="product-mark product-mark-small">
                    {(r.title || r.sku || "P").slice(0, 1).toUpperCase()}
                  </span>
                  <span>
                    <strong>{r.title || "Untitled product"}</strong>
                    <small>{r.sku}</small>
                  </span>
                </div>
              ),
            },
            {
              key: "supplier",
              label: "Supplier",
              render: (r) => (
                <span className={r.supplier ? "" : "muted"}>
                  {r.supplier || "Not mapped"}
                </span>
              ),
            },
            {
              key: "supplier_stock",
              label: "Supplier stock",
              render: (r) => <strong>{r.supplier_stock ?? "—"}</strong>,
            },
            {
              key: "shopify_stock",
              label: "Shopify available",
              render: (r) => <strong>{r.shopify_stock ?? "—"}</strong>,
            },
            {
              key: "supplier_cost",
              label: "Supplier cost",
              render: (r) => <span>{money(r.supplier_cost)}</span>,
            },
            {
              key: "shopify_price",
              label: "Shopify price",
              render: (r) => <span>{money(r.shopify_price)}</span>,
            },
            {
              key: "supplier_updated_at",
              label: "Feed updated",
              render: (r) => (
                <span className="muted">{timeAgo(r.supplier_updated_at)}</span>
              ),
            },
          ]}
        />
      </section>
      <div className="policy-banner">
        <span className="policy-icon">
          <ShieldCheck size={17} />
        </span>
        <div>
          <strong>Cost and retail price are kept separate</strong>
          <p>
            Supplier cost is never copied to Shopify selling price. Price
            proposals require ALLOW_PRICE_UPDATES=true and an approval.
          </p>
        </div>
        <CircleHelp size={16} className="subtle-icon" />
      </div>
    </>
  );

  const renderExceptions = () => (
    <>
      <SectionTitle
        eyebrow="REVIEW QUEUE"
        title="Exceptions"
        description="Issues that need an operator's attention before inventory decisions are made."
        actions={
          <button className="button button-soft" onClick={() => loadData()}>
            <RefreshCw size={15} /> Refresh
          </button>
        }
      />
      <div className="exception-summary">
        <div className="exception-summary-main">
          <span className="summary-icon">
            <AlertTriangle size={19} />
          </span>
          <div>
            <strong>
              {data.exceptions.length} open finding
              {data.exceptions.length === 1 ? "" : "s"}
            </strong>
            <small>
              Generated from the latest imports and reconciliation checks
            </small>
          </div>
        </div>
        <div className="severity-counts">
          <span>
            <i className="sev-dot critical" />
            {
              data.exceptions.filter((x) => x.severity === "critical").length
            }{" "}
            critical
          </span>
          <span>
            <i className="sev-dot high" />
            {data.exceptions.filter((x) => x.severity === "high").length} high
          </span>
          <span>
            <i className="sev-dot medium" />
            {data.exceptions.filter((x) => x.severity === "medium").length}{" "}
            medium
          </span>
        </div>
      </div>
      <section className="panel">
        <DataTable
          rows={data.exceptions}
          emptyTitle="No open exceptions"
          emptyNote="Nice work. New issues will appear here after a supplier file is reconciled."
          columns={[
            {
              key: "severity",
              label: "Severity",
              render: (r) => (
                <Badge
                  tone={
                    r.severity === "critical"
                      ? "red"
                      : r.severity === "high"
                        ? "amber"
                        : "blue"
                  }
                  dot
                >
                  {humanize(r.severity)}
                </Badge>
              ),
            },
            {
              key: "type",
              label: "Finding",
              render: (r) => (
                <div className="table-product">
                  <span className="finding-symbol">
                    <AlertCircle size={16} />
                  </span>
                  <span>
                    <strong>{humanize(r.type)}</strong>
                    <small>{r.sku || "Supplier feed"}</small>
                  </span>
                </div>
              ),
            },
            {
              key: "description",
              label: "What happened",
              render: (r) => (
                <span className="description-cell">{r.description}</span>
              ),
            },
            {
              key: "recommended_action",
              label: "Suggested next step",
              render: (r) => (
                <span className="description-cell muted">
                  {r.recommended_action || "Review with your supplier."}
                </span>
              ),
            },
            {
              key: "created_at",
              label: "Reported",
              render: (r) => (
                <span className="muted">{timeAgo(r.created_at)}</span>
              ),
            },
          ]}
        />
      </section>
      <div className="safety-note">
        <ShieldCheck size={17} />
        <span>
          <strong>Exceptions do not trigger automatic order changes.</strong>{" "}
          Paid orders are only flagged for review; they are never cancelled,
          refunded or edited.
        </span>
      </div>
    </>
  );

  const renderApprovals = () => (
    <>
      <SectionTitle
        eyebrow="SAFE CHANGE MANAGEMENT"
        title="Approvals"
        description="Review proposed inventory changes before any Shopify write is considered."
        actions={
          <button className="button button-soft" onClick={() => loadData()}>
            <RefreshCw size={15} /> Refresh
          </button>
        }
      />
      <div className="approval-callout">
        <span className="approval-shield">
          <LockKeyhole size={20} />
        </span>
        <div>
          <strong>
            Nothing changes in Shopify until an operator approves it.
          </strong>
          <p>
            Start with a dry-run preview. Live writes require explicit
            confirmation and all server-side safeguards.
          </p>
        </div>
        <Badge tone="green" dot>
          Approval gated
        </Badge>
      </div>
      <div className="approval-content">
        <section className="panel approvals-panel">
          <div className="panel-heading">
            <div>
              <h2>Waiting for your review</h2>
              <p>
                {data.approvals.length} pending request
                {data.approvals.length === 1 ? "" : "s"}
              </p>
            </div>
            <Badge tone="violet">{data.approvals.length} pending</Badge>
          </div>
          {data.approvals.length ? (
            <div className="approval-list">
              {data.approvals.map((item) => (
                <article className="approval-card" key={item.id}>
                  <div className="approval-card-top">
                    <div className="approval-sku">
                      <span className="table-avatar">
                        <PackageCheck size={17} />
                      </span>
                      <div>
                        <strong>{item.sku}</strong>
                        <small>
                          {item.action === "set_price"
                            ? "Selling price change"
                            : "Inventory quantity change"}{" "}
                          · Request #{item.id}
                        </small>
                      </div>
                    </div>
                    <Badge tone="amber" dot>
                      Review needed
                    </Badge>
                  </div>
                  <div className="approval-values">
                    <div>
                      <small>Current</small>
                      <strong>{item.previous_value}</strong>
                    </div>
                    <span className="value-arrow">
                      <ArrowUpRight size={18} />
                    </span>
                    <div>
                      <small>Proposed</small>
                      <strong>{item.proposed_value}</strong>
                    </div>
                  </div>
                  <p className="approval-reason">{item.reason}</p>
                  <div className="approval-actions">
                    <button
                      className="button button-outline danger-outline"
                      onClick={() => runDecision(item.id, "reject")}
                      disabled={busy}
                    >
                      <X size={15} /> Reject
                    </button>
                    <button
                      className="button button-approve"
                      onClick={() => runDecision(item.id, "approve")}
                      disabled={busy}
                    >
                      <Check size={15} /> Approve request
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={CheckCircle2}
              title="You're all caught up"
              note="Reconcile a supplier feed to generate proposals for review."
              action={
                <button
                  className="button button-soft"
                  onClick={() => setPage("suppliers")}
                >
                  Go to suppliers
                </button>
              }
            />
          )}
        </section>
        <aside className="panel execution-panel">
          <div className="panel-heading">
            <div>
              <h2>Apply approved changes</h2>
              <p>
                Run a preview or, only if fully configured, an explicit live
                update.
              </p>
            </div>
          </div>
          <div className="execution-mode">
            <span className="dryrun-icon">
              <ShieldCheck size={18} />
            </span>
            <div>
              <strong>Dry-run preview</strong>
              <small>
                {data.approved.length
                  ? `${data.approved.length} approved request${data.approved.length === 1 ? "" : "s"} · no Shopify write`
                  : "No approved requests yet"}
              </small>
            </div>
            <Badge tone="green">Safe</Badge>
          </div>
          <button
            className="button button-primary button-full"
            onClick={() =>
              mutate(
                () =>
                  callApi("/api/approvals/apply?dry_run=true", {
                    method: "POST",
                  }),
                "Dry-run preview recorded.",
              )
            }
            disabled={busy || !data.approved.length}
          >
            <Search size={15} /> Preview approved actions
          </button>
          <div className="live-divider">
            <span>LIVE MODE</span>
          </div>
          <label className="confirm-check">
            <input
              type="checkbox"
              checked={liveConfirmed}
              onChange={(e) => setLiveConfirmed(e.target.checked)}
            />
            <span>
              I understand this will write approved quantities to Shopify.
            </span>
          </label>
          <button
            className="button button-danger button-full"
            disabled={!liveConfirmed || busy || !data.approved.length}
            onClick={async () => {
              if (
                window.confirm(
                  "Submit approved changes to Shopify? The server still enforces DRY_RUN=false, credentials, approval and idempotency controls.",
                )
              )
                await mutate(
                  () =>
                    callApi("/api/approvals/apply?dry_run=false", {
                      method: "POST",
                    }),
                  "Live update request completed.",
                );
            }}
          >
            <Cloud size={15} /> Apply live changes
          </button>
          <div className="execution-foot">
            <LockKeyhole size={14} />
            <span>
              Backend safeguards remain authoritative. Requires DRY_RUN=false
              and configured Shopify credentials.
            </span>
          </div>
        </aside>
      </div>
    </>
  );

  const renderOrders = () => {
    const risks = data.exceptions.filter(
      (item) => item.type === "paid_order_stock_shortage",
    );
    return (
      <>
        <SectionTitle
          eyebrow="CUSTOMER COMMITMENTS"
          title="Orders"
          description="Track stored Shopify order snapshots and surface potential supplier shortages."
          actions={
            <button className="button button-soft" onClick={() => loadData()}>
              <RefreshCw size={15} /> Refresh
            </button>
          }
        />
        <div className="order-risk-banner">
          <span>
            <ShoppingBag size={18} />
          </span>
          <div>
            <strong>
              {risks.length} potential paid-order risk
              {risks.length === 1 ? "" : "s"}
            </strong>
            <small>
              Shortages are flagged for human review only. No order is changed
              automatically.
            </small>
          </div>
          <Badge tone={risks.length ? "amber" : "green"} dot>
            {risks.length ? "Review" : "No risks"}
          </Badge>
        </div>
        {risks.length > 0 && (
          <section className="panel risk-panel">
            <div className="panel-heading">
              <div>
                <h2>Potential sourcing issues</h2>
                <p>
                  Open paid, unfulfilled order shortages from supplier checks
                </p>
              </div>
            </div>
            <DataTable
              rows={risks}
              columns={[
                {
                  key: "severity",
                  label: "Priority",
                  render: (r) => (
                    <Badge tone="red" dot>
                      {humanize(r.severity)}
                    </Badge>
                  ),
                },
                {
                  key: "sku",
                  label: "SKU",
                  render: (r) => <strong>{r.sku || "—"}</strong>,
                },
                {
                  key: "description",
                  label: "Risk detail",
                  render: (r) => <span>{r.description}</span>,
                },
                {
                  key: "recommended_action",
                  label: "Suggested next step",
                  render: (r) => (
                    <span className="muted">{r.recommended_action}</span>
                  ),
                },
              ]}
            />
          </section>
        )}
        <section className="panel orders-panel">
          <div className="panel-heading">
            <div>
              <h2>Order snapshot</h2>
              <p>Order identifiers and fulfilment statuses only</p>
            </div>
            <Badge>{data.orders.length} stored</Badge>
          </div>
          <DataTable
            rows={data.orders}
            emptyTitle="No order snapshot available"
            emptyNote="Order checks run when Shopify is connected and reconciliation is executed."
            columns={[
              {
                key: "order_number",
                label: "Order",
                render: (r) => (
                  <div className="table-product">
                    <span className="order-symbol">
                      <ShoppingBag size={15} />
                    </span>
                    <span>
                      <strong>{r.order_number}</strong>
                      <small>{timeAgo(r.created_at)}</small>
                    </span>
                  </div>
                ),
              },
              {
                key: "payment_status",
                label: "Payment",
                render: (r) => (
                  <Badge
                    tone={r.payment_status === "paid" ? "green" : "neutral"}
                    dot
                  >
                    {humanize(r.payment_status)}
                  </Badge>
                ),
              },
              {
                key: "fulfillment_status",
                label: "Fulfillment",
                render: (r) => (
                  <Badge tone="blue">{humanize(r.fulfillment_status)}</Badge>
                ),
              },
              {
                key: "line_items",
                label: "Items",
                render: (r) => (
                  <span>
                    {Array.isArray(r.line_items)
                      ? r.line_items
                          .map((x) => `${x.sku || "item"} × ${x.quantity}`)
                          .join(", ")
                      : "—"}
                  </span>
                ),
              },
            ]}
          />
        </section>
        <div className="safety-note">
          <ShieldCheck size={17} />
          <span>
            <strong>
              Orders are never cancelled, refunded or modified by this MVP.
            </strong>{" "}
            Staff make the final customer-service and fulfilment decisions.
          </span>
        </div>
      </>
    );
  };

  const renderLogs = () => (
    <>
      <SectionTitle
        eyebrow="TRACEABILITY"
        title="Activity log"
        description="A record of supplier imports, reconciliation decisions and update attempts."
        actions={
          <button className="button button-soft" onClick={() => loadData()}>
            <RefreshCw size={15} /> Refresh
          </button>
        }
      />
      <section className="panel logs-panel">
        <DataTable
          rows={data.logs}
          emptyTitle="The audit trail is quiet"
          emptyNote="Imports, reviews and Shopify update outcomes will show up here."
          columns={[
            {
              key: "time",
              label: "Time",
              render: (r) => (
                <span className="log-time">
                  <Clock3 size={14} />
                  {new Date(r.time).toLocaleString()}
                </span>
              ),
            },
            {
              key: "kind",
              label: "Type",
              render: (r) => (
                <Badge tone={r.kind === "shopify_update" ? "blue" : "neutral"}>
                  {humanize(r.kind)}
                </Badge>
              ),
            },
            {
              key: "action",
              label: "Event",
              render: (r) => <strong>{humanize(r.action)}</strong>,
            },
            {
              key: "entity",
              label: "Record",
              render: (r) => <code>{r.entity}</code>,
            },
            {
              key: "details",
              label: "Details",
              render: (r) => (
                <span className="description-cell muted">{r.details}</span>
              ),
            },
          ]}
        />
      </section>
    </>
  );

  const content = {
    overview: renderOverview,
    suppliers: renderSuppliers,
    products: renderProducts,
    exceptions: renderExceptions,
    approvals: renderApprovals,
    orders: renderOrders,
    logs: renderLogs,
  }[page]();

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <PackageCheck size={19} />
          </span>
          <span>
            <strong>stockroom</strong>
            <small>RECONCILIATION</small>
          </span>
        </div>
        <div className="workspace-switch">
          <span className="workspace-avatar">N</span>
          <span>
            <strong>Northstar Store</strong>
            <small>Operations workspace</small>
          </span>
          <ChevronDown size={14} />
        </div>
        <nav className="main-nav" aria-label="Main navigation">
          {NAV.map((item, index) => (
            <div key={item.id}>
              {item.group && (
                <div className="nav-group-label">{item.group}</div>
              )}
              <button
                className={`nav-item ${page === item.id ? "active" : ""}`}
                onClick={() => setPage(item.id)}
                aria-label={item.label}
                title={item.label}
              >
                <item.icon size={17} />
                <span>{item.label}</span>
                {item.countKey && data.overview?.[item.countKey] > 0 && (
                  <em>{data.overview[item.countKey]}</em>
                )}
              </button>
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="security-card">
            <span className="security-shield">
              <ShieldCheck size={16} />
            </span>
            <strong>Changes stay gated</strong>
            <small>Review first. Preview safely.</small>
            <button onClick={() => setPage("approvals")}>
              Review policy <ArrowUpRight size={13} />
            </button>
          </div>
          <button
            className="profile-button"
            onClick={() => {
              setDraftToken(token);
              setDraftBase(apiBase);
              setSettingsOpen(true);
            }}
          >
            <span className="profile-avatar">A</span>
            <span>
              <strong>Workspace admin</strong>
              <small>{connected ? "Connected" : "API setup needed"}</small>
            </span>
            <Settings2 size={16} />
          </button>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="crumb-sep">/</span>
            <strong>{pageTitle}</strong>
          </div>
          <div className="topbar-actions">
            <div
              className={`connection-status ${connected ? "connected" : ""}`}
            >
              <i />
              {connected ? "API connected" : "Not connected"}
            </div>
            <button
              className="icon-button notification-button"
              aria-label="Notifications"
              onClick={() => setPage("exceptions")}
            >
              <Bell size={17} />
              {data.exceptions.length > 0 && <i />}
            </button>
            <button
              className="top-avatar"
              onClick={() => {
                setDraftToken(token);
                setDraftBase(apiBase);
                setSettingsOpen(true);
              }}
            >
              A
            </button>
          </div>
        </header>
        <div className="page-content">
          {connectionError && !settingsOpen && (
            <div className="inline-error">
              <AlertCircle size={16} />
              <span>{connectionError}</span>
              <button onClick={() => setSettingsOpen(true)}>
                Connection settings
              </button>
            </div>
          )}
          {connected ? (
            content
          ) : (
            <div className="connect-placeholder">
              <span className="connect-icon">
                <LockKeyhole size={24} />
              </span>
              <h2>Connect your operations API</h2>
              <p>
                Enter the bearer token configured in your local{" "}
                <code>.env</code> file. It is kept in this browser tab only.
              </p>
              <button
                className="button button-primary"
                onClick={() => setSettingsOpen(true)}
              >
                Set up connection <ArrowUpRight size={15} />
              </button>
            </div>
          )}
        </div>
        <footer className="page-footer">
          <span>
            STOCKROOM <i /> SUPPLIER RECONCILIATION
          </span>
          <span>
            <ShieldCheck size={13} /> Fictional demo data · Shopify{" "}
            {data.overview?.shopify_configured ? "connected" : "not connected"}
          </span>
        </footer>
      </main>
      {settingsOpen && (
        <Modal
          title="Connect to your API"
          subtitle="Your bearer token stays in this browser tab and is never written to the project."
          onClose={() => connected && setSettingsOpen(false)}
        >
          <form
            className="modal-form"
            onSubmit={(event) => {
              event.preventDefault();
              connect(draftToken, draftBase);
            }}
          >
            <label className="field-label">
              API base URL{" "}
              <small>(leave blank for same-origin / local proxy)</small>
            </label>
            <input
              className="field"
              value={draftBase}
              onChange={(e) => setDraftBase(e.target.value)}
              placeholder="http://localhost:8000"
            />
            <label className="field-label">API bearer token</label>
            <input
              className="field"
              value={draftToken}
              onChange={(e) => setDraftToken(e.target.value)}
              type="password"
              autoComplete="current-password"
              placeholder="Paste API_AUTH_TOKEN"
              required
            />
            <div className="modal-note">
              <LockKeyhole size={15} />
              <span>
                For local development, this value should match{" "}
                <code>API_AUTH_TOKEN</code> in the API's <code>.env</code> file.
              </span>
            </div>
            {connectionError && (
              <div className="form-error">
                <AlertCircle size={15} />
                {connectionError}
              </div>
            )}
            <button
              className="button button-primary button-full"
              disabled={loading || !draftToken}
            >
              {loading ? (
                <LoaderCircle className="spin" size={16} />
              ) : (
                <Link2 size={16} />
              )}{" "}
              {loading ? "Connecting…" : "Connect securely"}
            </button>
          </form>
        </Modal>
      )}
      {modal === "supplier" && (
        <Modal
          title="Add a supplier"
          subtitle="Set your feed partner's stock buffers and alert preferences."
          onClose={() => setModal("")}
        >
          <form className="modal-form" onSubmit={handleCreateSupplier}>
            <label className="field-label">Supplier name</label>
            <input
              className="field"
              name="name"
              placeholder="e.g. Northstar Furnishings"
              required
            />
            <div className="form-two">
              <div>
                <label className="field-label">Currency</label>
                <input
                  className="field"
                  name="currency"
                  defaultValue="USD"
                  maxLength="3"
                  required
                />
              </div>
              <div>
                <label className="field-label">Safety stock buffer</label>
                <input
                  className="field"
                  type="number"
                  min="0"
                  name="safety_stock"
                  defaultValue="0"
                  required
                />
              </div>
            </div>
            <div className="form-two">
              <div>
                <label className="field-label">Reserved units</label>
                <input
                  className="field"
                  type="number"
                  min="0"
                  name="reserved_stock"
                  defaultValue="0"
                  required
                />
              </div>
              <div>
                <label className="field-label">Cost increase alert (%)</label>
                <input
                  className="field"
                  type="number"
                  min="0"
                  max="1000"
                  step="0.1"
                  name="increase_threshold_percent"
                  defaultValue="10"
                  required
                />
              </div>
              <div>
                <label className="field-label">Cost decrease alert (%)</label>
                <input
                  className="field"
                  type="number"
                  min="0"
                  max="1000"
                  step="0.1"
                  name="decrease_threshold_percent"
                  defaultValue="10"
                  required
                />
              </div>
            </div>
            <p className="form-hint">
              Alerts are saved as ratios; 10% is stored as 0.10.
            </p>
            <button
              className="button button-primary button-full"
              disabled={busy}
            >
              <Plus size={15} /> Create supplier
            </button>
          </form>
        </Modal>
      )}
      {modal === "price" && (
        <Modal
          title="Propose a selling-price change"
          subtitle="This is a separate retail price proposal; supplier cost is never copied into Shopify."
          onClose={() => setModal("")}
        >
          <form className="modal-form" onSubmit={handlePrice}>
            <label className="field-label">Exact Shopify SKU</label>
            <input
              className="field"
              name="sku"
              placeholder="e.g. CHAIR-001"
              required
            />
            <label className="field-label">Proposed selling price</label>
            <input
              className="field"
              name="price"
              type="number"
              min="0"
              step="0.01"
              placeholder="0.00"
              required
            />
            <div className="modal-note">
              <ShieldCheck size={15} />
              <span>
                Requires <code>ALLOW_PRICE_UPDATES=true</code>, an approval and
                the live-write policy controls.
              </span>
            </div>
            <button
              className="button button-primary button-full"
              disabled={busy}
            >
              <BadgeCheck size={15} /> Submit for approval
            </button>
          </form>
        </Modal>
      )}
      {toast && (
        <div className={`toast toast-${toast.kind}`}>
          <span>
            {toast.kind === "error" ? (
              <AlertCircle size={17} />
            ) : toast.kind === "warning" ? (
              <AlertTriangle size={17} />
            ) : (
              <CheckCircle2 size={17} />
            )}
          </span>
          {toast.message}
          <button onClick={() => setToast(null)} aria-label="Dismiss">
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
