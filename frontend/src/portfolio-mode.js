import "./portfolio-mode.css";
if (import.meta.env.VITE_PORTFOLIO_MODE === "true") {
  document.documentElement.dataset.portfolio = "true";
}
