import React from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { AuthLayout } from "@/components/auth/auth-layout";

// Issue #156: the login and register pages said "a network of intelligent
// agent the learn".
describe("AuthLayout tagline", () => {
  it("reads correctly", () => {
    render(
      <AuthLayout title="Sign in">
        <div />
      </AuthLayout>,
    );

    expect(
      screen.getByText(
        /a network of intelligent agents that learn, collaborate, and evolve\./,
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/intelligent agent the learn/),
    ).not.toBeInTheDocument();
  });
});
