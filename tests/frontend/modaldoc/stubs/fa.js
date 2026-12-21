import { createElement as h } from "./react.js";
const icon = (d) => (p) => h("svg", { width: p.size || 14, height: p.size || 14, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "2.4", "stroke-linecap": "round", "stroke-linejoin": "round" }, h("path", { d }));
export const FaCheck = icon("M4 12l5 5L20 6");
export const FaChevronDown = icon("M6 9l6 6 6-6");
export const FaExclamationTriangle = icon("M12 3L2 20h20L12 3zM12 10v4M12 17v.5");
export const FaInfoCircle = icon("M12 2a10 10 0 100 20 10 10 0 000-20zM12 11v6M12 7v.5");
export const FaFlask = icon("M9 3h6M10 3v6L4 20h16L14 9V3");
export const FaUndo = icon("M9 14L4 9l5-5M4 9h11a5 5 0 010 10h-3");
