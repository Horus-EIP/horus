'use client';

import type { ReactNode } from "react";
import { MantineProvider } from "@mantine/core";
import { Toaster } from "react-hot-toast";

import { AiModeBanner } from "@/components/ai-mode-banner";
import { AuthProvider } from "@/components/auth/auth-provider";
import { DemoChrome, DemoGate } from "@/components/demo/demo-gate";
import { NotificationProvider } from "@/contexts/notification-context";
import { IS_DEMO } from "@/lib/demo/flag";
import { withBasePath } from "@/utils/base-path";

import "@/styles/globals.css";
import "@mantine/core/styles.css";
import "@mantine/charts/styles.css";

export default function RootLayout({ children }: { children: ReactNode }) {
  const app = (
    <>
      <AiModeBanner />
      <NotificationProvider>
        <AuthProvider>
          {IS_DEMO && <DemoChrome />}
          {children}
        </AuthProvider>
      </NotificationProvider>
    </>
  );
  return (
    <html lang="en" className="dark">
      {IS_DEMO && (
        <head>
          {/* Under a base path the browser's default /favicon.ico is outside the site. */}
          <link rel="icon" href={withBasePath("/favicon.ico")} />
        </head>
      )}
      <body className="antialiased bg-[var(--bg)]">
        <MantineProvider defaultColorScheme="dark">
          {IS_DEMO ? <DemoGate>{app}</DemoGate> : app}
        </MantineProvider>
        <Toaster position="top-center" />
      </body>
    </html>
  );
}
