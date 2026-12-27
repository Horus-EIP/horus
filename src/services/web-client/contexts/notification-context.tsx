"use client";

import React, {
  createContext,
  useContext,
  useState,
  useCallback,
  useMemo,
  useSyncExternalStore,
  ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { getDefaultZIndex } from "@mantine/core";

type NotificationVariant = "success" | "error" | "warning" | "info";

export interface Notification {
  id: string;
  message: string;
  variant: NotificationVariant;
}

interface NotificationContextValue {
  notify: (message: string, variant?: NotificationVariant) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  warning: (message: string) => void;
  info: (message: string) => void;
}

const NotificationContext = createContext<NotificationContextValue | undefined>(
  undefined,
);

const AUTO_DISMISS_MS = 4000;

// Mantine dialogs are portalled to <body> above z-index 200, with a blurred
// overlay. Toasts go to <body> too, above every Mantine layer, so an error
// shown while a dialog is open stays readable (issue #154).
export const TOAST_Z_INDEX = getDefaultZIndex("max");

const subscribeToNothing = () => () => {};
const useIsClient = () =>
  useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false,
  );

export const NotificationProvider = ({ children }: { children: ReactNode }) => {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const isClient = useIsClient();

  const removeNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const createNotification = useCallback(
    (message: string, variant: NotificationVariant = "info") => {
      const id =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random()}`;

      const notification: Notification = { id, message, variant };

      setNotifications((prev) => {
        const isDuplicate = prev.some(
          (n) => n.message === message && n.variant === variant,
        );

        if (isDuplicate) {
          return prev;
        }

        return [...prev, notification];
      });

      setTimeout(() => removeNotification(id), AUTO_DISMISS_MS);
    },
    [removeNotification],
  );

  const success = useCallback(
    (message: string) => createNotification(message, "success"),
    [createNotification],
  );
  const error = useCallback(
    (message: string) => createNotification(message, "error"),
    [createNotification],
  );
  const warning = useCallback(
    (message: string) => createNotification(message, "warning"),
    [createNotification],
  );
  const info = useCallback(
    (message: string) => createNotification(message, "info"),
    [createNotification],
  );

  const value = useMemo<NotificationContextValue>(
    () => ({
      notify: createNotification,
      success,
      error,
      warning,
      info,
    }),
    [createNotification, success, error, warning, info],
  );

  return (
    <NotificationContext.Provider value={value}>
      {children}

      {isClient &&
        createPortal(
          <div
            data-testid="toast-stack"
            className="pointer-events-none fixed inset-x-0 top-4 flex flex-col items-center gap-2"
            style={{ zIndex: TOAST_Z_INDEX }}
          >
            {notifications.map((n) => (
              <div
                key={n.id}
                className={`
                  pointer-events-auto rounded-md px-4 py-3 shadow-lg text-sm text-white
                  ${n.variant === "success" ? "bg-green-600" : ""}
                  ${n.variant === "error" ? "bg-red-600" : ""}
                  ${n.variant === "warning" ? "bg-yellow-500" : ""}
                  ${n.variant === "info" ? "bg-blue-600" : ""}
                `}
              >
                {n.message}
              </div>
            ))}
          </div>,
          document.body,
        )}
    </NotificationContext.Provider>
  );
};

export const useNotification = (): NotificationContextValue => {
  const ctx = useContext(NotificationContext);
  if (!ctx) {
    throw new Error(
      "useNotification must be used within a NotificationProvider",
    );
  }
  return ctx;
};
