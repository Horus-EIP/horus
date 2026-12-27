"use client";

import type { ReactNode } from "react";
import { Text } from "@mantine/core";
import { modals } from "@mantine/modals";

type ConfirmDangerOptions = {
  title: string;
  message: ReactNode;
  confirmLabel: string;
  cancelLabel?: string;
  onConfirm: () => void | Promise<void>;
};

/**
 * Ask before a destructive action, with the same dialog as deleting a user
 * or an agent. Nothing happens until the user confirms (issue #155).
 * Needs the ModalsProvider of the protected layout.
 */
export function confirmDanger({
  title,
  message,
  confirmLabel,
  cancelLabel = "Cancel",
  onConfirm,
}: ConfirmDangerOptions) {
  modals.openConfirmModal({
    title: (
      <span className="font-semibold text-[var(--text)] text-lg">{title}</span>
    ),
    centered: true,
    children: (
      <Text size="md" p={6} component="div" className="text-[var(--textSoft)]">
        {message}
      </Text>
    ),
    labels: { confirm: confirmLabel, cancel: cancelLabel },
    confirmProps: { color: "red" },
    cancelProps: {
      variant: "default",
      className:
        "text-[var(--text)] bg-white/5 border-white/10 hover:bg-white/10",
    },
    overlayProps: { backgroundOpacity: 0.55, blur: 3 },
    styles: {
      content: {
        backgroundColor: "var(--bgSoft)",
        border: "1px solid rgba(255,255,255,0.1)",
      },
      header: { backgroundColor: "var(--bgSoft)" },
      body: { backgroundColor: "var(--bgSoft)" },
      title: { color: "var(--text)" },
    },
    onConfirm: () => {
      void onConfirm();
    },
  });
}
