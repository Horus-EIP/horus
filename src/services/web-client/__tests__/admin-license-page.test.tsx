import { MantineProvider } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import AdminLicensePage from "@/app/(protected)/admin/license/page";
import { licenseApi } from "@/lib/license/api";

vi.mock("@/lib/license/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/license/api")>()),
  licenseApi: {
    getLicenseInfo: vi.fn(),
    uploadLicense: vi.fn(),
  },
}));

describe("AdminLicensePage", () => {
  beforeAll(() => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      configurable: true,
      value: (query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: () => {},
        removeListener: () => {},
        addEventListener: () => {},
        removeEventListener: () => {},
        dispatchEvent: () => false,
      }),
    });
  });

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows installation identity and verified license details", async () => {
    vi.mocked(licenseApi.getLicenseInfo).mockResolvedValue({
      ok: true,
      status: 200,
      data: {
        site_id: "site-123",
        state: "valid",
        reason: null,
        license: {
          license_id: "license-123",
          license_type: "commercial",
          customer_id: "customer-123",
          customer_name: "Example Customer",
          site_ids: ["site-123"],
          tier: "team",
          user_cap: 100,
          issued_at: "2026-10-24T12:00:00Z",
          valid_from: "2026-01-01",
          valid_until: "2026-12-31",
          grace_days: 15,
          features: ["core"],
        },
      },
    });

    render(
      <MantineProvider>
        <AdminLicensePage />
      </MantineProvider>,
    );

    expect(
      await screen.findByText("Installation site ID: site-123"),
    ).toBeTruthy();
    expect(screen.getByText("Verified license details")).toBeTruthy();
    expect(screen.getByText("Example Customer")).toBeTruthy();
    expect(screen.getByText("license-123")).toBeTruthy();
    expect(screen.getByText("team")).toBeTruthy();
    expect(screen.getByText("2026-12-31")).toBeTruthy();
    expect(screen.getByText("100")).toBeTruthy();
  });

  it("does not show a claims summary when no verified license is present", async () => {
    vi.mocked(licenseApi.getLicenseInfo).mockResolvedValue({
      ok: true,
      status: 200,
      data: {
        site_id: "site-123",
        state: "missing",
        reason: null,
        license: null,
      },
    });

    render(
      <MantineProvider>
        <AdminLicensePage />
      </MantineProvider>,
    );

    expect(
      await screen.findByText("Installation site ID: site-123"),
    ).toBeTruthy();
    expect(screen.queryByText("Verified license details")).toBeNull();
    expect(
      screen.getByText("No verified license claims are currently available."),
    ).toBeTruthy();
  });

  it("shows the development badge and hides the upload in development mode", async () => {
    vi.mocked(licenseApi.getLicenseInfo).mockResolvedValue({
      ok: true,
      status: 200,
      data: {
        site_id: "site-123",
        state: "valid",
        reason:
          "Development / demo mode, not for production: licensing is not enforced.",
        mode: "development",
        active_user_count: 3,
        is_capped: false,
        license: {
          license_id: "00000000-0000-4000-8000-00000000de01",
          license_type: "development",
          customer_id: "00000000-0000-4000-8000-00000000de02",
          customer_name: "Development licence",
          site_ids: [],
          tier: "dev",
          user_cap: null,
          issued_at: "2026-01-01T00:00:00+00:00",
          valid_from: "2026-01-01",
          valid_until: "9999-12-31",
          grace_days: 0,
          features: ["core"],
        },
      },
    });

    render(
      <MantineProvider>
        <AdminLicensePage />
      </MantineProvider>,
    );

    const badge = await screen.findByTestId("license-development-badge");
    expect(badge.textContent).toContain(
      "Development / demo mode, not for production",
    );
    expect(screen.getByText("Development licence")).toBeTruthy();
    expect(screen.getByText("dev")).toBeTruthy();
    expect(screen.getByText("Unlimited")).toBeTruthy();
    expect(screen.getByText("No expiry")).toBeTruthy();
    expect(
      screen.getByText("Built-in development licence details"),
    ).toBeTruthy();
    expect(screen.getByTestId("license-upload-disabled")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: /Install license/ }),
    ).toBeNull();
  });

  it("does not show the development badge for a signed licence", async () => {
    vi.mocked(licenseApi.getLicenseInfo).mockResolvedValue({
      ok: true,
      status: 200,
      data: {
        site_id: "site-123",
        state: "missing",
        reason: null,
        license: null,
        mode: "production",
      },
    });

    render(
      <MantineProvider>
        <AdminLicensePage />
      </MantineProvider>,
    );

    expect(
      await screen.findByText("Installation site ID: site-123"),
    ).toBeTruthy();
    expect(screen.queryByTestId("license-development-badge")).toBeNull();
    expect(
      screen.getByRole("button", { name: /Install license/ }),
    ).toBeTruthy();
  });
});
