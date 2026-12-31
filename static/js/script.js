document.addEventListener("DOMContentLoaded", function () {
    // Bootstrap client-side form validation
    const forms = document.querySelectorAll(".needs-validation");
    Array.from(forms).forEach((form) => {
        form.addEventListener(
            "submit",
            (event) => {
                if (!form.checkValidity()) {
                    event.preventDefault();
                    event.stopPropagation();
                }
                form.classList.add("was-validated");
            },
            false
        );
    });

    // Password visibility toggle
    document.querySelectorAll(".toggle-password").forEach((btn) => {
        btn.addEventListener("click", function () {
            const targetId = this.getAttribute("data-target");
            const input = document.getElementById(targetId);
            if (!input) return;
            const isPassword = input.type === "password";
            input.type = isPassword ? "text" : "password";
            const icon = this.querySelector("i");
            if (icon) {
                icon.className = isPassword ? "bi bi-eye-slash" : "bi bi-eye";
            }
        });
    });

    // Shared Delete Confirmation Modal wiring
    const deleteModalEl = document.getElementById("confirmDeleteModal");
    if (deleteModalEl && typeof bootstrap !== "undefined") {
        const deleteModal = new bootstrap.Modal(deleteModalEl);
        const deleteForm = document.getElementById("confirmDeleteForm");
        const deleteMsg = document.getElementById("confirmDeleteMessage");
        const deleteNext = document.getElementById("confirmDeleteNext");
        const deleteMonth = document.getElementById("confirmDeleteMonth");

        document.querySelectorAll(".confirm-delete-btn").forEach((btn) => {
            btn.addEventListener("click", function () {
                deleteForm.setAttribute("action", this.getAttribute("data-action") || "");
                deleteMsg.textContent =
                    this.getAttribute("data-message") || "Are you sure you want to delete this item?";
                if (deleteNext) {
                    deleteNext.value = this.getAttribute("data-next") || "";
                }
                if (deleteMonth) {
                    deleteMonth.value = this.getAttribute("data-month") || "";
                }
                deleteModal.show();
            });
        });
    }

    // Quick populate budget editor from configured budgets table
    document.querySelectorAll(".edit-budget-btn").forEach((btn) => {
        btn.addEventListener("click", function () {
            const monthInput = document.getElementById("budgetMonthInput");
            const amountInput = document.getElementById("budgetAmountInput");
            if (monthInput && amountInput) {
                monthInput.value = this.getAttribute("data-month") || "";
                amountInput.value = this.getAttribute("data-amount") || "";
                amountInput.focus();
                amountInput.select();
            }
        });
    });
});

// Dashboard Chart.js Initializer
window.initDashboardCharts = function (analytics) {
    if (typeof Chart === "undefined" || !analytics) return;

    const currencyFormatter = (val) => {
        const num = Math.round((Number(val || 0) + Number.EPSILON) * 100) / 100;
        const sign = num < 0 ? "-" : "";
        const absNum = Math.abs(num);
        const hasDecimals = Math.round(absNum * 100) % 100 !== 0;
        return (
            sign +
            "₹" +
            absNum.toLocaleString("en-IN", {
                minimumFractionDigits: hasDecimals ? 2 : 0,
                maximumFractionDigits: 2,
            })
        );
    };

    // 1. Category-wise Pie/Doughnut Chart
    const pieCanvas = document.getElementById("categoryPieChart");
    if (pieCanvas && analytics.category_chart && analytics.category_chart.labels.length > 0) {
        new Chart(pieCanvas, {
            type: "doughnut",
            data: {
                labels: analytics.category_chart.labels,
                datasets: [
                    {
                        data: analytics.category_chart.values,
                        backgroundColor: analytics.category_chart.colors,
                        borderWidth: 2,
                        borderColor: "#ffffff",
                        hoverOffset: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "60%",
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { usePointStyle: true, padding: 14, font: { size: 12 } },
                    },
                    tooltip: {
                        callbacks: {
                            label: function (ctx) {
                                const total = ctx.dataset.data.reduce((a, b) => a + b, 0);
                                const pct = total > 0 ? ((ctx.parsed / total) * 100).toFixed(1) : "0.0";
                                return `${ctx.label}: ${currencyFormatter(ctx.parsed)} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        });
    }

    // 2. Monthly Expense Bar Chart (Expenses vs Budget)
    const barCanvas = document.getElementById("monthlyBarChart");
    if (barCanvas && analytics.monthly_chart) {
        new Chart(barCanvas, {
            type: "bar",
            data: {
                labels: analytics.monthly_chart.labels,
                datasets: [
                    {
                        label: "Expenses (₹)",
                        data: analytics.monthly_chart.expenses,
                        backgroundColor: "#2563eb",
                        borderRadius: 6,
                        barPercentage: 0.65,
                    },
                    {
                        label: "Budget (₹)",
                        data: analytics.monthly_chart.budgets,
                        backgroundColor: "rgba(22, 163, 74, 0.28)",
                        borderColor: "#16a34a",
                        borderWidth: 1.5,
                        borderRadius: 6,
                        barPercentage: 0.65,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: (value) => "₹" + Number(value).toLocaleString("en-IN"),
                        },
                        grid: { color: "rgba(148, 163, 184, 0.15)" },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
                plugins: {
                    legend: {
                        position: "top",
                        labels: { usePointStyle: true },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${currencyFormatter(ctx.parsed.y)}`,
                        },
                    },
                },
            },
        });
    }

    // 3. Spending Trend Chart (Daily & Cumulative)
    const trendCanvas = document.getElementById("spendingTrendChart");
    if (trendCanvas && analytics.trend_chart) {
        new Chart(trendCanvas, {
            type: "line",
            data: {
                labels: analytics.trend_chart.labels.map((d) => "Day " + d),
                datasets: [
                    {
                        label: "Cumulative Spend (₹)",
                        data: analytics.trend_chart.cumulative_values,
                        borderColor: "#2563eb",
                        backgroundColor: "rgba(37, 99, 235, 0.1)",
                        fill: true,
                        tension: 0.3,
                        borderWidth: 2.5,
                        pointRadius: 2.5,
                        pointHoverRadius: 5,
                    },
                    {
                        label: "Daily Spend (₹)",
                        data: analytics.trend_chart.daily_values,
                        borderColor: "#f59e0b",
                        backgroundColor: "rgba(245, 158, 11, 0.15)",
                        fill: false,
                        tension: 0.25,
                        borderWidth: 2,
                        borderDash: [4, 4],
                        pointRadius: 2.5,
                        pointHoverRadius: 5,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: (value) => "₹" + Number(value).toLocaleString("en-IN"),
                        },
                        grid: { color: "rgba(148, 163, 184, 0.15)" },
                    },
                    x: {
                        ticks: { maxTicksLimit: 12 },
                        grid: { display: false },
                    },
                },
                plugins: {
                    legend: {
                        position: "top",
                        labels: { usePointStyle: true },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${currencyFormatter(ctx.parsed.y)}`,
                        },
                    },
                },
            },
        });
    }
};
