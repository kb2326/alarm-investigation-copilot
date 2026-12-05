/** Status icons as inline SVG: glyphs like ✓ and ⚠ can render as colour emoji. Decorative only. */
const common = {
  width: 14,
  height: 14,
  viewBox: "0 0 16 16",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  focusable: false,
  style: { verticalAlign: "-2px", marginRight: 3 },
} as const;

export const CheckIcon = () => (
  <svg {...common}>
    <path d="M3 8.5l3.2 3L13 4.5" />
  </svg>
);

export const CrossIcon = () => (
  <svg {...common}>
    <path d="M4 4l8 8M12 4l-8 8" />
  </svg>
);

export const WarnIcon = () => (
  <svg {...common}>
    <path d="M8 2l6.5 11.5h-13z" />
    <path d="M8 6.5v3M8 11.6v.1" />
  </svg>
);
