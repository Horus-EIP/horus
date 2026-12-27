import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import Navbar from "@/components/ui/navbar";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

// next/link navigates on the client; the mock marks its anchors so the test
// can tell them from plain <a> tags, which reload the whole page.
vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    onClick,
    ...rest
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a
      href={href}
      data-next-link="true"
      {...rest}
      onClick={(e) => {
        e.preventDefault();
        onClick?.(e);
      }}
    >
      {children}
    </a>
  ),
}));

const openPalette = () => {
  render(<Navbar onToggleSidebar={() => {}} sidebarOpen />);
  fireEvent.click(screen.getByRole("button", { name: "Open command palette" }));
  return screen.getByRole("textbox", { name: "Search pages" });
};

const entryLabels = () =>
  screen.queryAllByRole("link").map((link) => link.textContent);

describe("Command palette (issue #153)", () => {
  it("shows an English heading and all entries when nothing is typed", () => {
    openPalette();

    expect(screen.getByText("Suggestions")).toBeInTheDocument();
    expect(screen.queryByText("Sugestões")).not.toBeInTheDocument();
    expect(entryLabels()).toEqual([
      "Go to Dashboard",
      "Open Chat",
      "Knowledge Store",
    ]);
  });

  it("filters the entries by the typed text, ignoring case", () => {
    const input = openPalette();

    fireEvent.change(input, { target: { value: "CHAT" } });

    expect(entryLabels()).toEqual(["Open Chat"]);
    expect(screen.queryByText("No results")).not.toBeInTheDocument();
  });

  it("shows No results when nothing matches", () => {
    const input = openPalette();

    fireEvent.change(input, { target: { value: "zzz" } });

    expect(entryLabels()).toEqual([]);
    expect(screen.getByText("No results")).toBeInTheDocument();
  });

  it("navigates on the client, like the sidebar links", () => {
    openPalette();

    const link = screen.getByRole("link", { name: "Knowledge Store" });
    expect(link).toHaveAttribute("href", "/knowledge-store");
    expect(link).toHaveAttribute("data-next-link", "true");
  });

  it("closes and clears the search when an entry is chosen", () => {
    const input = openPalette();
    fireEvent.change(input, { target: { value: "dash" } });

    const list = screen.getByRole("list");
    fireEvent.click(
      within(list).getByRole("link", { name: "Go to Dashboard" }),
    );

    expect(
      screen.queryByRole("textbox", { name: "Search pages" }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Open command palette" }),
    );
    expect(screen.getByRole("textbox", { name: "Search pages" })).toHaveValue(
      "",
    );
  });
});
