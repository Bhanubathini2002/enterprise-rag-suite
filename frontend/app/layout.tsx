import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@copilotkit/react-core/v2/styles.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Enterprise RAG Suite — 10 aligned projects, one platform",
  description:
    "Per-project CopilotKit chatbots backed by enterprise RAG: citations, trace, abstention.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
