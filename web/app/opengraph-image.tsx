import { ImageResponse } from "next/og";

export const alt = "Zooffer — хорошо, когда свои рядом";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpengraphImage() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        padding: 72,
        background: "#244c3c",
        color: "#f4f2dc",
        flexDirection: "column",
        justifyContent: "space-between",
        fontFamily: "sans-serif",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
        <svg width="82" height="82" viewBox="0 0 64 64">
          <rect width="64" height="64" rx="18" fill="#dce8b9" />
          <path
            d="M12 30V12Q12 8 16 11L27 20Q33 18 39 20L47 10Q50 7 52 12L55 29C57 45 45 55 31 55H26L15 60L17 49Q8 43 12 30Z"
            fill="#244c3c"
          />
          <circle cx="25" cy="33" r="2.8" fill="#dce8b9" />
          <circle cx="43" cy="33" r="2.8" fill="#dce8b9" />
          <path
            d="M30 41Q34 45 38 41"
            fill="none"
            stroke="#dce8b9"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
        </svg>
        <span style={{ fontSize: 52, fontWeight: 800, letterSpacing: -3 }}>zooffer.</span>
      </div>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          fontSize: 90,
          fontWeight: 800,
          lineHeight: 1.04,
          letterSpacing: -4,
        }}
      >
        <span>Хорошо, когда</span>
        <span style={{ color: "#dce8b9" }}>свои рядом.</span>
      </div>
      <div style={{ fontSize: 30 }}>Истории · потеряшки · полезные места · знакомства</div>
    </div>,
    size,
  );
}
