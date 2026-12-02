import { ImageResponse } from "next/og";

export const alt = "MOLIPLY — Digital Subscriptions & Unified AI Compute Supply";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "56px 68px",
          background: "linear-gradient(135deg, #E6F4F9 0%, #D4EEF7 48%, #C4E6F3 100%)",
          color: "#062338",
          fontFamily: "sans-serif",
          border: "14px solid #FFFFFF",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
            <div
              style={{
                width: "44px",
                height: "44px",
                borderRadius: "14px",
                background: "#062338",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#7DD3FC",
                fontSize: "24px",
                fontWeight: 800,
              }}
            >
              /
            </div>
            <span style={{ fontSize: "28px", fontWeight: 800, letterSpacing: "0.08em" }}>
              MOLIPLY
            </span>
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              padding: "10px 22px",
              borderRadius: "999px",
              background: "rgba(255, 255, 255, 0.85)",
              border: "1px solid rgba(6, 35, 56, 0.12)",
              fontSize: "18px",
              fontWeight: 600,
              color: "#0284C7",
            }}
          >
            moliply.shop · moliply.com
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "18px", maxWidth: "960px" }}>
          <div
            style={{
              fontSize: "16px",
              fontWeight: 700,
              letterSpacing: "0.18em",
              color: "#0284C7",
            }}
          >
            24/7 AUTOMATED DIGITAL SUPPLY &amp; AI COMPUTE GATEWAY
          </div>
          <div
            style={{
              fontSize: "66px",
              fontWeight: 800,
              lineHeight: 1.08,
              letterSpacing: "-0.025em",
              color: "#062338",
            }}
          >
            AI Memberships, Dedicated Accounts &amp; Unified API Credits.
          </div>
          <div
            style={{
              fontSize: "26px",
              lineHeight: 1.4,
              color: "#2B536E",
            }}
          >
            ChatGPT Plus/Pro · Claude Pro · Gemini · Cursor · Instant MOLI Activation &amp; API Key Delivery
          </div>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            paddingTop: "24px",
            borderTop: "1px solid rgba(6, 35, 56, 0.12)",
          }}
        >
          <div style={{ display: "flex", gap: "14px" }}>
            {["24H Auto-Delivery", "Zero-Password Redeem", "WeChat · Alipay · Stripe · USDT"].map((pill) => (
              <div
                key={pill}
                style={{
                  padding: "10px 20px",
                  borderRadius: "999px",
                  background: "rgba(255, 255, 255, 0.78)",
                  fontSize: "18px",
                  fontWeight: 600,
                  color: "#062338",
                }}
              >
                {pill}
              </div>
            ))}
          </div>
          <div style={{ fontSize: "20px", fontWeight: 700, color: "#062338" }}>
            moliply.shop · Mosiken LLC
          </div>
        </div>
      </div>
    ),
    { ...size },
  );
}
