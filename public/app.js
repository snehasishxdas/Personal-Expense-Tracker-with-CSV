const CATEGORY_STYLES = {
  Food: { color: "#0f766e", bg: "#ccfbf1" },
  Travel: { color: "#2563eb", bg: "#dbeafe" },
  Study: { color: "#7c3aed", bg: "#ede9fe" },
  Bills: { color: "#d97706", bg: "#fef3c7" },
  Fun: { color: "#db2777", bg: "#fce7f3" },
};

const EPHEMERAL_STORAGE_KEY = "pet_vercel_added_expenses_v1";

const state = {
  expenses: [],
  allExpenses: [],
  filteredSummary: null,
  overallSummary: null,
  months: [],
  storageMode: "local-csv",
};

const els = {
  form: document.getElementById("expenseForm"),
  dateInput: document.getElementById("dateInput"),
  categoryInput: document.getElementById("categoryInput"),
  descriptionInput: document.getElementById("descriptionInput"),
  amountInput: document.getElementById("amountInput"),
  feedback: document.getElementById("formFeedback"),
  submitBtn: document.getElementById("submitBtn"),
  storageBadge: document.getElementById("storageBadge"),
  storageBadgeText: document.getElementById("storageBadgeText"),
  downloadCsvBtn: document.getElementById("downloadCsvBtn"),
  filterCategory: document.getElementById("filterCategory"),
  filterMonth: document.getElementById("filterMonth"),
  searchInput: document.getElementById("searchInput"),
  clearFiltersBtn: document.getElementById("clearFiltersBtn"),
  tableBody: document.getElementById("expenseTableBody"),
  tableFooterLabel: document.getElementById("tableFooterLabel"),
  tableFooterTotal: document.getElementById("tableFooterTotal"),
  grandTotal: document.getElementById("grandTotal"),
  totalCount: document.getElementById("totalCount"),
  filteredTotal: document.getElementById("filteredTotal"),
  filteredCount: document.getElementById("filteredCount"),
  biggestAmount: document.getElementById("biggestAmount"),
  biggestMeta: document.getElementById("biggestMeta"),
  topCategory: document.getElementById("topCategory"),
  topCategoryShare: document.getElementById("topCategoryShare"),
  donutSegments: document.getElementById("donutSegments"),
  donutTotal: document.getElementById("donutTotal"),
  categoryBars: document.getElementById("categoryBars"),
  breakdownScope: document.getElementById("breakdownScope"),
};

function formatCurrency(value) {
  return `₹${Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function setFeedback(type, message) {
  if (!message) {
    els.feedback.className = "form-feedback";
    els.feedback.textContent = "";
    return;
  }
  els.feedback.className = `form-feedback ${type}`;
  els.feedback.textContent = message;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function rowKey(row) {
  return `${row.date}|${row.category}|${row.description}|${Number(row.amount).toFixed(2)}`;
}

function loadBrowserAddedExpenses() {
  try {
    const raw = window.localStorage.getItem(EPHEMERAL_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveBrowserAddedExpense(expense) {
  try {
    const current = loadBrowserAddedExpenses();
    current.push(expense);
    window.localStorage.setItem(EPHEMERAL_STORAGE_KEY, JSON.stringify(current));
  } catch {
    // Ignore storage quota or private-browsing errors.
  }
}

function mergeEphemeralExpenses(serverRows, seedCount) {
  const safeSeedCount = Number.isFinite(seedCount) ? Math.max(0, seedCount) : serverRows.length;
  const serverAdded = serverRows.slice(safeSeedCount);
  const serverCounts = new Map();
  serverAdded.forEach((row) => {
    const key = rowKey(row);
    serverCounts.set(key, (serverCounts.get(key) || 0) + 1);
  });

  const merged = [...serverRows];
  loadBrowserAddedExpenses().forEach((row) => {
    const key = rowKey(row);
    const remaining = serverCounts.get(key) || 0;
    if (remaining > 0) {
      serverCounts.set(key, remaining - 1);
    } else {
      merged.push(row);
    }
  });
  return merged;
}

function summarizeExpensesClient(rows) {
  const categoryTotals = {};
  let grandTotal = 0;
  let biggest = null;

  rows.forEach((row) => {
    const amt = Number(row.amount) || 0;
    categoryTotals[row.category] = Math.round(((categoryTotals[row.category] || 0) + amt) * 100) / 100;
    grandTotal += amt;
    if (!biggest || amt > Number(biggest.amount)) {
      biggest = row;
    }
  });

  return {
    count: rows.length,
    category_totals: categoryTotals,
    grand_total: Math.round(grandTotal * 100) / 100,
    biggest_expense: biggest,
  };
}

function filterExpensesClient(rows, category, month) {
  return rows.filter((row) => {
    if (category && row.category.toLowerCase() !== category.toLowerCase()) {
      return false;
    }
    if (month && row.date.slice(0, 7) !== month) {
      return false;
    }
    return true;
  });
}

function escapeCsvCell(value) {
  const str = String(value ?? "");
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function buildCsvText(rows) {
  const header = "date,category,description,amount";
  const lines = rows.map((row) =>
    [row.date, row.category, row.description, Number(row.amount).toFixed(2)]
      .map(escapeCsvCell)
      .join(",")
  );
  return `${[header, ...lines].join("\n")}\n`;
}

function updateStorageBadge(mode) {
  if (!els.storageBadge || !els.storageBadgeText) return;
  if (mode === "ephemeral") {
    els.storageBadgeText.textContent = "Vercel CSV · browser synced";
    els.storageBadge.title =
      "Seeded from expenses.csv; new entries are saved to serverless /tmp and persisted in this browser.";
  } else {
    els.storageBadgeText.textContent = "expenses.csv synced";
    els.storageBadge.title = "Backed directly by expenses.csv";
  }
}

function populateMonthOptions(months) {
  const selected = els.filterMonth.value;
  els.filterMonth.innerHTML = '<option value="">All months</option>';
  months.forEach((month) => {
    const opt = document.createElement("option");
    opt.value = month;
    opt.textContent = month;
    els.filterMonth.appendChild(opt);
  });
  if (months.includes(selected)) {
    els.filterMonth.value = selected;
  }
}

function getSearchFilteredRows() {
  const query = els.searchInput.value.trim().toLowerCase();
  if (!query) {
    return state.expenses;
  }
  return state.expenses.filter((row) =>
    row.description.toLowerCase().includes(query)
  );
}

function renderKPIs(visibleRows) {
  const overall = state.overallSummary;
  const visibleTotal = visibleRows.reduce((sum, r) => sum + Number(r.amount), 0);

  els.grandTotal.textContent = formatCurrency(overall.grand_total);
  els.totalCount.textContent = `${overall.count} recorded expense${
    overall.count === 1 ? "" : "s"
  }`;

  els.filteredTotal.textContent = formatCurrency(visibleTotal);
  els.filteredCount.textContent = `Showing ${visibleRows.length} of ${overall.count} entries`;

  if (overall.biggest_expense) {
    const b = overall.biggest_expense;
    els.biggestAmount.textContent = formatCurrency(b.amount);
    els.biggestMeta.textContent = `${b.description} (${b.category} · ${b.date})`;
  } else {
    els.biggestAmount.textContent = "—";
    els.biggestMeta.textContent = "No entries yet";
  }

  const entries = Object.entries(overall.category_totals);
  if (entries.length > 0) {
    entries.sort((a, b) => b[1] - a[1]);
    const [topCat, topVal] = entries[0];
    const pct = overall.grand_total > 0 ? Math.round((topVal / overall.grand_total) * 100) : 0;
    els.topCategory.textContent = topCat;
    els.topCategoryShare.textContent = `${formatCurrency(topVal)} (${pct}% of total)`;
  } else {
    els.topCategory.textContent = "—";
    els.topCategoryShare.textContent = "No entries yet";
  }
}

function renderBreakdown(visibleRows) {
  const totals = {};
  visibleRows.forEach((row) => {
    totals[row.category] = (totals[row.category] || 0) + Number(row.amount);
  });

  const grand = Object.values(totals).reduce((a, b) => a + b, 0);
  const hasFilters =
    Boolean(els.filterCategory.value) ||
    Boolean(els.filterMonth.value) ||
    Boolean(els.searchInput.value.trim());

  els.breakdownScope.textContent = hasFilters ? "Filtered view" : "All time";
  els.donutTotal.textContent = formatCurrency(grand);

  const radius = 56;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  els.donutSegments.innerHTML = "";

  const categories = Object.keys(CATEGORY_STYLES);
  const sorted = categories
    .map((cat) => [cat, totals[cat] || 0])
    .sort((a, b) => b[1] - a[1]);

  if (grand > 0) {
    sorted.forEach(([cat, val]) => {
      if (val <= 0) return;
      const frac = val / grand;
      const dash = frac * circumference;
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("cx", "80");
      circle.setAttribute("cy", "80");
      circle.setAttribute("r", String(radius));
      circle.setAttribute("fill", "none");
      circle.setAttribute("stroke", CATEGORY_STYLES[cat].color);
      circle.setAttribute("stroke-width", "18");
      circle.setAttribute("stroke-dasharray", `${dash} ${circumference - dash}`);
      circle.setAttribute("stroke-dashoffset", String(-offset));
      els.donutSegments.appendChild(circle);
      offset += dash;
    });
  }

  els.categoryBars.innerHTML = sorted
    .map(([cat, val]) => {
      const pct = grand > 0 ? Math.round((val / grand) * 100) : 0;
      const color = CATEGORY_STYLES[cat].color;
      return `
        <div class="bar-item">
          <div class="bar-meta">
            <span class="bar-name">
              <span class="swatch" style="background:${color}"></span>
              ${cat}
            </span>
            <span>${formatCurrency(val)} (${pct}%)</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${pct}%; background:${color}"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderTable(visibleRows) {
  if (visibleRows.length === 0) {
    els.tableBody.innerHTML = `
      <tr>
        <td colspan="4" class="empty-state">
          No expenses match the current filter. Add a new expense or reset filters.
        </td>
      </tr>
    `;
    els.tableFooterLabel.textContent = "Total (0 items)";
    els.tableFooterTotal.textContent = formatCurrency(0);
    return;
  }

  const ordered = [...visibleRows].sort((a, b) => b.date.localeCompare(a.date));
  let total = 0;

  els.tableBody.innerHTML = ordered
    .map((row) => {
      const amt = Number(row.amount);
      total += amt;
      const style = CATEGORY_STYLES[row.category] || {
        color: "#334155",
        bg: "#e2e8f0",
      };
      return `
        <tr>
          <td>${escapeHtml(row.date)}</td>
          <td>
            <span class="cat-pill" style="color:${style.color}; background:${style.bg}">
              ${escapeHtml(row.category)}
            </span>
          </td>
          <td>${escapeHtml(row.description)}</td>
          <td class="num-col">${formatCurrency(amt)}</td>
        </tr>
      `;
    })
    .join("");

  els.tableFooterLabel.textContent = `Total (${ordered.length} item${
    ordered.length === 1 ? "" : "s"
  })`;
  els.tableFooterTotal.textContent = formatCurrency(total);
}

function renderAll() {
  const visibleRows = getSearchFilteredRows();
  renderKPIs(visibleRows);
  renderBreakdown(visibleRows);
  renderTable(visibleRows);
}

async function fetchExpenses() {
  const params = new URLSearchParams();
  if (state.storageMode !== "ephemeral") {
    if (els.filterCategory.value) params.set("category", els.filterCategory.value);
    if (els.filterMonth.value) params.set("month", els.filterMonth.value);
  }

  const queryString = params.toString();
  const url = queryString ? `/api/expenses?${queryString}` : "/api/expenses";

  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Failed to load expenses.");
  }

  state.storageMode = data.storage || "local-csv";
  updateStorageBadge(state.storageMode);

  if (state.storageMode === "ephemeral") {
    if (queryString) {
      return fetchExpenses();
    }
    const mergedRows = mergeEphemeralExpenses(data.expenses, data.seed_count);
    const months = Array.from(
      new Set(mergedRows.map((row) => row.date.slice(0, 7)).filter((m) => m.length === 7))
    ).sort((a, b) => b.localeCompare(a));
    const filteredRows = filterExpensesClient(
      mergedRows,
      els.filterCategory.value,
      els.filterMonth.value
    );

    state.allExpenses = mergedRows;
    state.expenses = filteredRows;
    state.overallSummary = summarizeExpensesClient(mergedRows);
    state.filteredSummary = summarizeExpensesClient(filteredRows);
    state.months = months;
  } else {
    state.allExpenses = data.expenses;
    state.expenses = data.expenses;
    state.filteredSummary = data.filtered_summary;
    state.overallSummary = data.overall_summary;
    state.months = data.months;
  }

  populateMonthOptions(state.months);
  renderAll();
}

els.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setFeedback("", "");

  const payload = {
    date: els.dateInput.value,
    category: els.categoryInput.value,
    description: els.descriptionInput.value.trim(),
    amount: els.amountInput.value,
  };

  if (!payload.date) {
    setFeedback("error", "Please enter a valid date (YYYY-MM-DD).");
    return;
  }
  if (!payload.description) {
    setFeedback("error", "Description cannot be empty.");
    return;
  }
  const numericAmount = Number(payload.amount);
  if (!Number.isFinite(numericAmount) || numericAmount <= 0) {
    setFeedback("error", "Amount must be a positive number greater than 0.");
    return;
  }

  els.submitBtn.disabled = true;
  try {
    const response = await fetch("/api/expenses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      setFeedback("error", data.error || "Could not save expense.");
      return;
    }

    if (state.storageMode === "ephemeral") {
      saveBrowserAddedExpense(data.expense);
    }

    els.descriptionInput.value = "";
    els.amountInput.value = "";
    setFeedback(
      "success",
      `Saved ${data.expense.category} expense (${formatCurrency(data.expense.amount)}) to expenses.csv.`
    );
    await fetchExpenses();
  } catch (err) {
    setFeedback("error", err.message || "Network error while saving expense.");
  } finally {
    els.submitBtn.disabled = false;
  }
});

els.filterCategory.addEventListener("change", () => {
  fetchExpenses().catch((err) => setFeedback("error", err.message));
});

els.filterMonth.addEventListener("change", () => {
  fetchExpenses().catch((err) => setFeedback("error", err.message));
});

els.searchInput.addEventListener("input", () => {
  renderAll();
});

els.clearFiltersBtn.addEventListener("click", () => {
  els.filterCategory.value = "";
  els.filterMonth.value = "";
  els.searchInput.value = "";
  fetchExpenses().catch((err) => setFeedback("error", err.message));
});

if (els.downloadCsvBtn) {
  els.downloadCsvBtn.addEventListener("click", (event) => {
    if (state.storageMode !== "ephemeral") {
      return;
    }
    event.preventDefault();
    const csvText = buildCsvText(state.allExpenses);
    const blob = new Blob([csvText], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const tempLink = document.createElement("a");
    tempLink.href = url;
    tempLink.download = "expenses.csv";
    document.body.appendChild(tempLink);
    tempLink.click();
    tempLink.remove();
    URL.revokeObjectURL(url);
  });
}

function init() {
  const today = new Date();
  const yyyy = today.getFullYear();
  const mm = String(today.getMonth() + 1).padStart(2, "0");
  const dd = String(today.getDate()).padStart(2, "0");
  els.dateInput.value = `${yyyy}-${mm}-${dd}`;

  fetchExpenses().catch((err) => {
    els.tableBody.innerHTML = `
      <tr><td colspan="4" class="empty-state">${escapeHtml(err.message)}</td></tr>
    `;
  });
}

init();
