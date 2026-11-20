import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getDemoDataset, registerDemoDataset, registerDemoProvider, resetDemoRegistryForTests } from "@/lib/demo/registry";
import { placeholderDataset } from "@/lib/demo/placeholder/dataset";
import { defaultQuestionMatcher } from "@/lib/demo/engine/matcher";
import { defaultUploadAnalyzer } from "@/lib/demo/engine/analyzer";
import { registerDemoPlugins } from "@/lib/demo/plugins";
import { render, screen } from "@testing-library/react";
import DemoTour, { clearTourStorage, filesStillToUpload } from "@/components/demo/demo-tour";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ refresh: vi.fn(async () => {}) }),
}));

describe("demo tour: test files to download", () => {
  beforeEach(() => {
    window.localStorage.clear();
    resetDemoRegistryForTests();
    registerDemoDataset((now) => placeholderDataset(now));
    registerDemoProvider("uploadAnalyzer", defaultUploadAnalyzer);
    registerDemoProvider("questionMatcher", defaultQuestionMatcher);
    registerDemoPlugins();
  });

  afterEach(() => resetDemoRegistryForTests());

  it("offers only the 2 ATP files that are not pre-loaded", () => {
    const dataset = getDemoDataset(0);
    // knownUploads also lists the pre-loaded files (re-upload after a delete).
    expect(Object.keys(dataset.knownUploads).length).toBeGreaterThan(2);
    expect(filesStillToUpload(dataset).map((f) => f.title).sort()).toEqual([
      "2_Employee_Handbook.md",
      "5_IT_Security_Policy.md",
    ]);
    expect(filesStillToUpload(dataset).every((f) => f.content.length > 0)).toBe(true);
  });
});

describe("demo tour: welcome after Reset demo", () => {
  beforeEach(() => window.localStorage.clear());

  it("shows the 3 scenarios again once the tour storage is cleared", () => {
    window.localStorage.setItem("horus-demo-welcome-seen", "true");
    window.localStorage.setItem("horus-demo-tour", JSON.stringify({ tourId: "user", index: 6 }));
    const seen = render(<DemoTour state={null} setState={() => {}} />);
    expect(screen.queryByRole("dialog", { name: "Welcome to the Horus demo" })).toBeNull();
    seen.unmount();

    clearTourStorage();
    expect(window.localStorage.getItem("horus-demo-welcome-seen")).toBeNull();
    expect(window.localStorage.getItem("horus-demo-tour")).toBeNull();
    render(<DemoTour state={null} setState={() => {}} />);
    expect(screen.getByRole("dialog", { name: "Welcome to the Horus demo" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^Scenario [123]:/ })).toHaveLength(3);
  });
});
