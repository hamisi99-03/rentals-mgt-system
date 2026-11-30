/* Dashboard charts. Colours are read from the active theme variables. */
(function () {
  "use strict";

  var incomeData = document.getElementById("income-expense-data");
  if (!incomeData || !window.Chart) return;

  var income = JSON.parse(incomeData.textContent || "[]");
  var charts = [];

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function palette() {
    return {
      income: css("--chart-income") || css("--ok"),
      expenses: css("--chart-expense") || css("--warn"),
      grid: css("--grid-line") || css("--border"),
      text: css("--text-2") || css("--text-1"),
      strong: css("--text-1") || css("--text-2"),
      font: css("--font-sans") || "sans-serif"
    };
  }

  function niceStep(maxValue) {
    if (!maxValue || maxValue <= 0) return 1;
    var rough = maxValue / 5;
    var magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
    var normalised = rough / magnitude;
    var step = normalised <= 1 ? 1 : normalised <= 2 ? 2 : normalised <= 5 ? 5 : 10;
    return step * magnitude;
  }

  function formatMoney(value, currency) {
    var number = Number(value || 0);
    return currency + " " + number.toLocaleString(undefined, {
      maximumFractionDigits: 0
    });
  }

  function destroyCharts() {
    charts.forEach(function (chart) {
      chart.destroy();
    });
    charts = [];
  }

  function draw() {
    destroyCharts();
    var colors = palette();
    Chart.defaults.color = colors.text;
    Chart.defaults.font.family = colors.font;
    Chart.defaults.font.size = 12;

    var incomeCanvas = document.getElementById("income-expense-chart");
    if (incomeCanvas) {
      var currency = incomeCanvas.dataset.currency || "";
      var maxValue = 0;
      income.forEach(function (row) {
        maxValue = Math.max(maxValue, Number(row.income) || 0, Number(row.expenses) || 0);
      });
      var step = niceStep(maxValue);

      charts.push(new Chart(incomeCanvas, {
        type: "bar",
        data: {
          labels: income.map(function (row) { return row.label; }),
          datasets: [
            {
              label: "Collected",
              data: income.map(function (row) { return row.income; }),
              backgroundColor: colors.income,
              borderRadius: 4
            },
            {
              label: "Expenses",
              data: income.map(function (row) { return row.expenses; }),
              backgroundColor: colors.expenses,
              borderRadius: 4
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { labels: { color: colors.text, boxWidth: 12 } },
            tooltip: {
              callbacks: {
                label: function (context) {
                  return context.dataset.label + ": " + formatMoney(context.parsed.y, currency);
                }
              }
            }
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: colors.text }
            },
            y: {
              beginAtZero: true,
              grid: { color: colors.grid },
              ticks: {
                color: colors.text,
                stepSize: step,
                precision: 0,
                maxTicksLimit: 6,
                callback: function (value) {
                  return formatMoney(value, currency);
                }
              }
            }
          }
        }
      }));
    }
  }

  draw();
  document.addEventListener("themechange", draw);
})();
